"""Monthly figures and the admin overview (/admin/cijfers).

Every figure is defined here, once (METRICS): its key, its block on the
overview, its unit, and how it is computed from the database for one month.
A figure that cannot be derived from dates in the database (page views) has
no compute function: for months before it was counted it stays empty, not 0.

Storage: monthly_metrics, one row per figure per month per tenant (key and
value), so a new figure needs no migration. The hourly tick closes the
previous month on its first run in a new month (close_previous); the current
month is computed live and not stored. `flask maandcijfers-vullen` fills the
months since the start with every figure that can be derived (fill).

Page views are counted on the server, without cookies and without storing an
IP address or a user: only a number per month. Counted are GET requests for
an HTML page that answer 200, not by bots, not under /admin or /intern, not
the requests a page makes by itself. Each process counts in memory and adds
its count to the row of the month at most once an hour (and when it stops).

Fixed costs (hosting, database, mail, domains, other) are entered by the
admin per month in euro (FixedCost); the AI costs come from ai_usage, in US
dollars. No personal data anywhere in these tables.
"""
import atexit
import os
import logging
import re
import threading
import time
from dataclasses import dataclass
from datetime import datetime
from typing import Callable, Optional

from flask import request
from sqlalchemy import select as sa_select

from app import tenants
from app import db

log = logging.getLogger(__name__)


REACH, ACTIVITY, QUALITY, COSTS = 'reach', 'activity', 'quality', 'costs'
BLOCKS = (REACH, ACTIVITY, QUALITY, COSTS)

COUNT, PERCENT, USD, EUR = 'count', 'percent', 'usd', 'eur'

FIXED_COST_KINDS = ('hosting', 'database', 'email', 'domains', 'other')

FLUSH_SECONDS = 3600


# ── Months ───────────────────────────────────────────────────────────────

def month_of(moment):
    return f'{moment.year:04d}-{moment.month:02d}'


def bounds(month):
    """The first moment of the month and of the next one (UTC, naive)."""
    year, mon = int(month[:4]), int(month[5:7])
    start = datetime(year, mon, 1)
    end = datetime(year + (mon == 12), mon % 12 + 1, 1)
    return start, end


def previous(month):
    year, mon = int(month[:4]), int(month[5:7])
    return f'{year - (mon == 1):04d}-{(mon - 2) % 12 + 1:02d}'


def following(month):
    year, mon = int(month[:4]), int(month[5:7])
    return f'{year + (mon == 12):04d}-{mon % 12 + 1:02d}'


def current_month(now=None):
    return month_of(now or datetime.utcnow())


def months_between(first, last):
    out, month = [], first
    while month <= last:
        out.append(month)
        month = following(month)
    return out


MONTH_RE = re.compile(r'^\d{4}-(0[1-9]|1[0-2])$')


# ── Who counts ───────────────────────────────────────────────────────────

def _excluded_user_ids():
    """The demo characters and the system account: their content is not
    activity of the platform."""
    from app.models import User, system_username
    from app.routes.forum import DEMO_USER_EMAILS
    emails = [e.lower() for e in DEMO_USER_EMAILS.values()]
    from app.brand_demo import DEMO_DOMAIN
    rows = db.session.query(User.id).filter(
        db.or_(db.func.lower(User.email).in_(emails), User.username == system_username(),
               db.func.lower(User.email).like('%@' + DEMO_DOMAIN))).all()
    return {uid for (uid,) in rows}


def _in(column, start, end):
    return db.and_(column >= start, column < end)


def _not_excluded(column, excluded):
    """A row of a real person: no user (an anonymised account) counts too."""
    return db.or_(column.is_(None), column.notin_(excluded)) if excluded else db.true()


def _count(query):
    return int(query.scalar() or 0)


def _real_posts(start, end, excluded):
    from app.models import SYSTEM_ROLE, Post
    return (db.session.query(db.func.count(Post.id))
            .filter(_in(Post.created_at, start, end), Post.is_demo.is_(False),
                    Post.is_op.isnot(True), Post.author_role != SYSTEM_ROLE,
                    _not_excluded(Post.user_id, excluded)))


# ── The figures ──────────────────────────────────────────────────────────

def _new_accounts(start, end, excluded):
    from app.models import User
    return _count(db.session.query(db.func.count(User.id))
                  .filter(_in(User.created_at, start, end), _not_excluded(User.id, excluded)))


def _active_participants(start, end, excluded):
    """Accounts with at least one contribution, fact, proposal, vote,
    agree or disagree, or support in the month."""
    from app.models import (IssueProposal, IssueProposalSupport, IssueProposalVote, Post, PostLike,
                            ProposalVote, RoundVote)
    sources = ((Post.user_id, Post.created_at), (IssueProposal.created_by_id, IssueProposal.created_at),
               (IssueProposalVote.user_id, IssueProposalVote.created_at),
               (ProposalVote.user_id, ProposalVote.created_at), (RoundVote.user_id, RoundVote.created_at),
               (PostLike.user_id, PostLike.created_at),
               (IssueProposalSupport.user_id, IssueProposalSupport.created_at))
    people = set()
    for user_col, at in sources:
        people.update(uid for (uid,) in db.session.query(user_col).filter(_in(at, start, end),
                                                                          user_col.isnot(None)).distinct())
    return len(people - excluded)


def _new_issues(start, end, excluded):
    from app.models import Issue
    return _count(db.session.query(db.func.count(Issue.id))
                  .filter(_in(Issue.created_at, start, end), _not_excluded(Issue.created_by_id, excluded)))


def _contributions(start, end, excluded):
    from app.models import FACT_KIND, Post
    return _count(_real_posts(start, end, excluded).filter(db.or_(Post.kind.is_(None), Post.kind != FACT_KIND)))


def _facts(start, end, excluded):
    from app.models import FACT_KIND, Post
    return _count(_real_posts(start, end, excluded).filter(Post.kind == FACT_KIND))


def _proposals(start, end, excluded):
    from app.models import IssueProposal, Proposal
    return (_count(db.session.query(db.func.count(IssueProposal.id))
                   .filter(_in(IssueProposal.created_at, start, end),
                           _not_excluded(IssueProposal.created_by_id, excluded)))
            + _count(db.session.query(db.func.count(Proposal.id)).filter(_in(Proposal.created_at, start, end))))


def _votes(start, end, excluded):
    from app.models import IssueProposalVote, ProposalVote, RoundVote
    return sum(_count(db.session.query(db.func.count(model.id))
                      .filter(_in(model.created_at, start, end), _not_excluded(model.user_id, excluded)))
               for model in (IssueProposalVote, ProposalVote, RoundVote))


def _events(start, end, excluded):
    from app.models import Event
    return _count(db.session.query(db.func.count(Event.id))
                  .filter(_in(Event.created_at, start, end), _not_excluded(Event.created_by_id, excluded)))


def _followups(start, end, excluded):
    """The follow-up updates of issues (media, politics, implementation)."""
    from app.models import IssueFollowup
    return _count(db.session.query(db.func.count(IssueFollowup.id))
                  .filter(_in(IssueFollowup.created_at, start, end),
                          _not_excluded(IssueFollowup.author_id, excluded)))


def _representativeness(start, end, excluded):
    """Voters of the month who answered the questions about who takes part
    (docs/representativiteit.md): only the number, never who. Answers given in
    the profile without a vote do not count (December 2026)."""
    from app.models import IssueProposalVote, ParticipantProfile, ProposalVote, RoundVote
    voters = set()
    for model in (IssueProposalVote, ProposalVote, RoundVote):
        voters.update(uid for (uid,) in db.session.query(model.user_id).filter(
            _in(model.created_at, start, end), model.user_id.isnot(None),
            _not_excluded(model.user_id, excluded)).distinct())
    if not voters:
        return 0
    return _count(db.session.query(db.func.count(ParticipantProfile.id))
                  .filter(ParticipantProfile.user_id.in_(voters), ParticipantProfile.answered_at.isnot(None),
                          ParticipantProfile.answered_at < end))


def _quality_share(start, end, excluded):
    """Percentage of the contributions of the month with a quality mark;
    empty in a month without contributions."""
    from app.models import FACT_KIND, Post, QualityAward
    total = _contributions(start, end, excluded)
    if not total:
        return None
    marked = _count(_real_posts(start, end, excluded)
                    .filter(db.or_(Post.kind.is_(None), Post.kind != FACT_KIND))
                    .join(QualityAward, QualityAward.post_id == Post.id)
                    .filter(QualityAward.status == 'toegekend', QualityAward.criterion.isnot(None)))
    return round(100.0 * marked / total, 1)


def _reports(start, end, excluded):
    """Reports by people (the doubts the AI reports itself are enforcement work, not reports)."""
    from app.models import IssueReport, PostReport, ProposalReport, QualityReport
    total = sum(_count(db.session.query(db.func.count(m.id)).filter(_in(m.created_at, start, end)))
                for m in (PostReport, QualityReport))
    for model in (ProposalReport, IssueReport):
        total += _count(db.session.query(db.func.count(model.id))
                        .filter(_in(model.created_at, start, end),
                                db.or_(model.source.is_(None), model.source != 'ai')))
    return total


ENFORCING_MODERATION = ('hide', 'delete_proposal', 'delete_issue')


def _enforcements(start, end, excluded):
    """Contributions moved or hidden under the conduct rules, issues and
    proposals hidden or deleted, warnings and suspensions."""
    from app.models import REMOVING_ACTIONS, ConductCase, ModerationAction, Suspension, Warning
    return (_count(db.session.query(db.func.count(ConductCase.id))
                   .filter(_in(ConductCase.acted_at, start, end), ConductCase.action.in_(REMOVING_ACTIONS)))
            + _count(db.session.query(db.func.count(ModerationAction.id))
                     .filter(_in(ModerationAction.created_at, start, end),
                             ModerationAction.action.in_(ENFORCING_MODERATION)))
            + sum(_count(db.session.query(db.func.count(m.id)).filter(_in(m.created_at, start, end)))
                  for m in (Warning, Suspension)))


def _ai_costs(start, end, excluded):
    """The estimated price of the AI calls (app/ai_usage.py); empty for the
    months before the AI usage was recorded."""
    from app import ai_usage
    from app.models import AiUsage
    first = db.session.query(db.func.min(AiUsage.created_at)).filter(AiUsage.tenant == tenants.slug()).scalar()
    if first is None or end <= datetime(first.year, first.month, 1):
        return None
    rows = (db.session.query(AiUsage.model, db.func.sum(AiUsage.input_tokens), db.func.sum(AiUsage.output_tokens))
            .filter(_in(AiUsage.created_at, start, end), AiUsage.tenant == tenants.slug())
            .group_by(AiUsage.model).all())
    return round(sum(ai_usage.price(model, tin or 0, tout or 0) for model, tin, tout in rows), 2)


def _fixed_costs(start, end, excluded):
    from app.models import FixedCost
    month = month_of(start)
    total = (db.session.query(db.func.sum(FixedCost.amount))
             .filter(FixedCost.tenant == tenants.slug(), FixedCost.month == month).scalar())
    return round(float(total), 2) if total is not None else 0.0


@dataclass(frozen=True)
class Metric:
    key: str
    block: str
    unit: str
    compute: Optional[Callable]     # (start, end, excluded) -> number or None; None: not derivable


METRICS = (
    Metric('page_views', REACH, COUNT, None),
    Metric('new_accounts', REACH, COUNT, _new_accounts),
    Metric('active_participants', REACH, COUNT, _active_participants),
    Metric('new_issues', ACTIVITY, COUNT, _new_issues),
    Metric('contributions', ACTIVITY, COUNT, _contributions),
    Metric('facts', ACTIVITY, COUNT, _facts),
    Metric('proposals', ACTIVITY, COUNT, _proposals),
    Metric('votes', ACTIVITY, COUNT, _votes),
    Metric('events', ACTIVITY, COUNT, _events),
    Metric('followups', ACTIVITY, COUNT, _followups),
    Metric('representativeness', ACTIVITY, COUNT, _representativeness),
    Metric('quality_share', QUALITY, PERCENT, _quality_share),
    Metric('reports', QUALITY, COUNT, _reports),
    Metric('enforcements', QUALITY, COUNT, _enforcements),
    Metric('ai_costs', COSTS, USD, _ai_costs),
    Metric('fixed_costs', COSTS, EUR, _fixed_costs),
)
BY_KEY = {m.key: m for m in METRICS}

# The key whose row marks a month as closed (every closed month has it: it
# can always be derived).
CLOSED_KEY = 'new_accounts'


# ── Storage ──────────────────────────────────────────────────────────────

def _table():
    from app.models import MonthlyMetric
    return MonthlyMetric.__table__


def stored(months=None, tenant=None):
    """{month: {key: value}} of the stored rows."""
    tenant = tenant or tenants.slug()
    t = _table()
    query = db.select(t.c.month, t.c.key, t.c.value).where(t.c.tenant == tenant)
    if months is not None:
        query = query.where(t.c.month.in_(list(months)))
    out = {}
    for month, key, value in db.session.execute(query):
        out.setdefault(month, {})[key] = value
    return out


def is_closed(month, tenant=None):
    tenant = tenant or tenants.slug()
    t = _table()
    return db.session.execute(db.select(t.c.id).where(t.c.tenant == tenant, t.c.month == month,
                                                      t.c.key == CLOSED_KEY)).first() is not None


def compute(month, excluded=None):
    """Every derivable figure of one month: {key: value or None}."""
    start, end = bounds(month)
    excluded = _excluded_user_ids() if excluded is None else excluded
    return {m.key: m.compute(start, end, excluded) for m in METRICS if m.compute}


def _store_missing(month, values, tenant=None):
    """Insert the figures of the month that have no row yet. A figure
    without a value (None) gets no row: empty, not 0."""
    tenant = tenant or tenants.slug()
    t = _table()
    have = set(stored([month], tenant).get(month, {}))
    now = datetime.utcnow()
    added = 0
    for key, value in values.items():
        if value is None or key in have:
            continue
        db.session.execute(t.insert().values(tenant=tenant, month=month, key=key, value=float(value),
                                             computed_at=now))
        added += 1
    return added


# Figures whose definition changed after months were stored: the stored rows
# computed before that moment are computed again, once (at the start).
REDEFINED = {'representativeness': datetime(2026, 12, 21, 20, 0)}   # UTC: only voters count


def recompute_redefined(tenant=None):
    """Compute again the stored rows of a figure whose definition changed
    (REDEFINED); idempotent, as a recomputed row is newer than the change.
    Returns the number of rows changed."""
    tenant = tenant or tenants.slug()
    t = _table()
    excluded = None
    changed = 0
    for key, since in REDEFINED.items():
        rows = db.session.execute(sa_select(t.c.id, t.c.month).where(
            t.c.tenant == tenant, t.c.key == key, t.c.computed_at < since)).all()
        if rows and excluded is None:
            excluded = _excluded_user_ids()
        metric = next(m for m in METRICS if m.key == key)
        for row_id, month in rows:
            start, end = bounds(month)
            value = metric.compute(start, end, excluded)
            if value is None:
                db.session.execute(t.delete().where(t.c.id == row_id))
            else:
                # Never before the change, so a second start finds nothing to do.
                db.session.execute(t.update().where(t.c.id == row_id).values(
                    value=float(value), computed_at=max(datetime.utcnow(), since)))
            changed += 1
    if changed:
        db.session.commit()
        log.info('Monthly figures: %d rows computed again after a new definition', changed)
    return changed


def close_month(month, tenant=None):
    """Store the figures of a finished month, once: a second call adds
    nothing. Returns the number of rows added."""
    tenant = tenant or tenants.slug()
    if month >= current_month():
        raise ValueError('only a finished month can be closed')
    added = _store_missing(month, compute(month), tenant)
    db.session.commit()
    return added


def close_previous(now=None):
    """The hourly tick: the previous month, if it is not closed yet."""
    month = previous(current_month(now))
    if is_closed(month):
        return 0
    return close_month(month)


def first_month():
    """The month of the first account, issue or contribution."""
    from app.models import Issue, Post, User
    firsts = [db.session.query(db.func.min(col)).scalar()
              for col in (User.created_at, Issue.created_at, Post.created_at)]
    firsts = [f for f in firsts if f is not None]
    return month_of(min(firsts)) if firsts else None


def fill():
    """Every finished month since the start: each figure that can be derived
    from dates in the database and has no row yet. Figures that cannot be
    derived (page views) stay empty. Returns {month: rows added}."""
    start = first_month()
    last = previous(current_month())
    if start is None or start > last:
        return {}
    excluded = _excluded_user_ids()
    out = {}
    for month in months_between(start, last):
        out[month] = _store_missing(month, compute(month, excluded))
    db.session.commit()
    return out


def refresh_fixed_costs(month, tenant=None):
    """After a change in the fixed costs: the stored figure of a closed month follows."""
    tenant = tenant or tenants.slug()
    if not is_closed(month, tenant):
        return
    t = _table()
    value = _fixed_costs(*bounds(month), set())
    db.session.execute(t.delete().where(t.c.tenant == tenant, t.c.month == month, t.c.key == 'fixed_costs'))
    db.session.execute(t.insert().values(tenant=tenant, month=month, key='fixed_costs', value=value,
                                         computed_at=datetime.utcnow()))


# ── Page views ───────────────────────────────────────────────────────────

_BOT = re.compile(r'bot|crawl|spider|slurp|scrap|curl|wget|python|httpx|requests|go-http|java/|okhttp|'
                  r'headless|phantom|lighthouse|pingdom|uptime|monitor|preview|facebookexternalhit|'
                  r'embedly|feedfetcher|validator|check', re.I)
_SKIP_PREFIXES = ('/admin', '/intern', '/static')

_lock = threading.Lock()
# Per brand (multi-tenant step 1): the views not yet written and when they
# were last written, {slug: {month: views}} and {slug: monotonic time}.
_pending = {}
_last_flush = {}
_app = [None]


def is_bot(user_agent):
    return not user_agent or bool(_BOT.search(user_agent))


def counts(response):
    """Whether this answer is a page view."""
    from app.sessions import BACKGROUND_ENDPOINTS, BACKGROUND_HEADER
    return (request.method == 'GET' and response.status_code == 200 and response.mimetype == 'text/html'
            and not request.path.startswith(_SKIP_PREFIXES)
            and request.endpoint not in BACKGROUND_ENDPOINTS
            and request.headers.get(BACKGROUND_HEADER) != '1'
            and not is_bot(request.headers.get('User-Agent', '')))


def count_view(response):
    """after_request: count the view in memory, per brand; at most once an
    hour the count of the brand goes to its database. Never breaks the answer."""
    try:
        brand = tenants.slug()
        if counts(response):
            with _lock:
                month = current_month()
                views = _pending.setdefault(brand, {})
                views[month] = views.get(month, 0) + 1
        if time.monotonic() - _last_flush.setdefault(brand, time.monotonic()) >= FLUSH_SECONDS:
            flush(brand)
    except Exception:
        log.warning('Page views: counting failed', exc_info=True)
    return response


def pending(month, tenant=None):
    tenant = tenant or tenants.slug()
    with _lock:
        return _pending.get(tenant, {}).get(month, 0)


def flush(tenant=None):
    """Add the counts of this process for the brand to the rows of their
    months, in the database of the brand, over a connection of its own
    (apart from the request's session)."""
    tenant = tenant or tenants.slug()
    with _lock:
        todo = dict(_pending.pop(tenant, {}))
        _last_flush[tenant] = time.monotonic()
    if not todo:
        return 0
    t = _table()
    try:
        with db.engine.begin() as conn:
            for month, views in todo.items():
                where = db.and_(t.c.tenant == tenant, t.c.month == month, t.c.key == 'page_views')
                done = conn.execute(t.update().where(where).values(value=t.c.value + views,
                                                                   computed_at=datetime.utcnow())).rowcount
                if not done:
                    conn.execute(t.insert().values(tenant=tenant, month=month, key='page_views',
                                                   value=float(views), computed_at=datetime.utcnow()))
    except Exception:
        with _lock:                 # keep them for the next try
            views = _pending.setdefault(tenant, {})
            for month, count in todo.items():
                views[month] = views.get(month, 0) + count
        log.warning('Page views: writing failed', exc_info=True)
        return 0
    return sum(todo.values())


def _flush_at_exit():
    """Write what is left of every brand, each in its own database."""
    app = _app[0]
    if app is None:
        return
    with _lock:
        brands = [brand for brand, views in _pending.items() if views]
    for brand in brands:
        try:
            with tenants.activate(brand), app.app_context():
                flush(brand)
        except Exception:
            pass


def init_app(app):
    """Count on every request; write what is left when the process ends
    (once per process, not in the tests, whose databases are gone by then)."""
    app.after_request(count_view)
    if app.testing or os.environ.get('GUF_ENV') == 'test':
        return
    if _app[0] is None:
        atexit.register(_flush_at_exit)
    _app[0] = app


# ── The overview ─────────────────────────────────────────────────────────

def series(months, tenant=None):
    """{key: [value or None per month]} for these months: the stored rows of
    closed months, the live figures of the current month (page views: what
    is written plus what this process still holds)."""
    tenant = tenant or tenants.slug()
    rows = stored(months, tenant)
    now = current_month()
    live = compute(now) if now in months else {}
    out = {m.key: [] for m in METRICS}
    for month in months:
        values = rows.get(month, {})
        for m in METRICS:
            if month == now:
                if m.key == 'page_views':
                    value = (values.get('page_views') or 0) + pending(now)
                    value = value if (value or 'page_views' in values) else None
                else:
                    value = live.get(m.key)
            elif m.key == 'fixed_costs' and month not in rows:
                value = None
            else:
                value = values.get(m.key)
            out[m.key].append(value)
    return out


def start_month(tenant=None):
    """The first month with figures: the first account, issue or
    contribution, or an earlier stored row (such as a fixed cost)."""
    tenant = tenant or tenants.slug()
    start = first_month()
    t = _table()
    stored_first = db.session.query(db.func.min(t.c.month)).filter(t.c.tenant == tenant).scalar()
    if stored_first and (start is None or stored_first < start):
        start = stored_first
    return start


def overview_months(all_months=False):
    """The months of the overview: the last 12 (with the current one), or
    every month since the start; never a month before the start."""
    now = current_month()
    start = min(start_month() or now, now)
    if all_months:
        return months_between(start, now)
    out, month = [], now
    for _ in range(12):
        if month < start:
            break
        out.insert(0, month)
        month = previous(month)
    return out


def csv_text(tenant=None):
    """Every month since the start and every figure: a column per figure, a
    point as the decimal sign, an empty cell where there is no figure."""
    tenant = tenant or tenants.slug()
    import csv
    import io
    months = overview_months(all_months=True)
    data = series(months, tenant)
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator='\n')
    writer.writerow(['month'] + [m.key for m in METRICS])
    for i, month in enumerate(months):
        row = [month]
        for m in METRICS:
            value = data[m.key][i]
            if value is None:
                row.append('')
            elif m.unit == COUNT:
                row.append(str(int(round(value))))
            else:
                row.append(f'{value:.2f}' if m.unit in (USD, EUR) else f'{value:.1f}')
        writer.writerow(row)
    return buffer.getvalue()
