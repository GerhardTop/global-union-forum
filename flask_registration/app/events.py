"""
Events (docs/events.md): a gathering with its own space, one or more issues.

Step 1b: the data model, the code of the link, and the transition from the
event issues of before (the event data on the issue itself). Until the form
"New event" exists (step 1c), the issue form stays the source:
attach_legacy(issue) gives every event issue without an event an event with
the same data and the defaults of K12. The switch EVENTS (enabled) changes
nothing yet; it is there for steps 1c to 1f.
"""
import logging
import secrets
from datetime import datetime, timezone as _utc_tz
from functools import lru_cache
from zoneinfo import ZoneInfo

from flask import current_app

from app import db

log = logging.getLogger(__name__)
log.setLevel(logging.INFO)

# K2: 8 characters without the ones that look alike (no 0, O, 1, I, L).
CODE_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"
CODE_LENGTH = 8
NAME_MAX = 200
# The phases in which voting has begun (K7: the setting is then locked).
_VOTING_BEGUN = ('stemmen', 'samenvatten', 'vervolg')


def enabled(app=None):
    return bool((app or current_app).config.get('EVENTS'))


# Step 1i (K2): the event page is /<code>, read by this converter: exactly 8
# characters of the code, upper or lower case (no I, L, O, 0 or 1, so no
# ordinary words). Fixed addresses of the site always win (Werkzeug sorts
# rules without a converter first); new_code never makes a code that is the
# first part of an address of the site.
CODE_PATTERN = '[A-HJKMNP-Za-hjkmnp-z2-9]{%d}' % CODE_LENGTH


def _first_parts(url_map):
    """The fixed first parts of the rules of `url_map`, in upper case (cached on the map)."""
    cached = getattr(url_map, '_guf_first_parts', None)
    if cached is None or cached[0] != len(url_map._rules):
        parts = set()
        for rule in url_map.iter_rules():
            first = rule.rule.lstrip('/').split('/', 1)[0]
            if first and '<' not in first:
                parts.add(first.upper())
        cached = (len(url_map._rules), frozenset(parts))
        url_map._guf_first_parts = cached
    return cached[1]


def _code_converter():
    from werkzeug.routing import BaseConverter, ValidationError

    class EventCodeConverter(BaseConverter):
        """/<eventcode:code>: 8 characters of the code. A fixed address of the
        site is never a code, also when its rule does not take this method
        (GET /feedback stays a 405, it does not become an event code)."""
        regex = CODE_PATTERN
        part_isolating = True

        def to_python(self, value):
            if value.upper() in _first_parts(self.map):
                raise ValidationError()
            return value
    return EventCodeConverter


def register_converter(app):
    app.url_map.converters['eventcode'] = _code_converter()


def reserved_codes(app=None):
    """The first parts of the addresses of the site, in upper case: a code
    may never be one of them (/feedback is FEEDBACK)."""
    return _first_parts((app or current_app).url_map)


def new_code():
    """A code nobody can guess, unique among the events, and never the first
    part of an address of the site (step 1i)."""
    from app.models import Event
    reserved = reserved_codes()
    while True:
        code = ''.join(secrets.choice(CODE_ALPHABET) for _ in range(CODE_LENGTH))
        if code in reserved:
            continue
        if not db.session.query(Event.id).filter_by(code=code).first():
            return code


def normalize_code(text):
    """What someone typed as an event code: upper case, without spaces and
    hyphens (step 1d)."""
    return ''.join(ch for ch in (text or '').upper() if not ch.isspace() and ch != '-')


def attach_legacy(issue, now=None):
    """Give an event issue without an event its own event, with the data of
    the issue and the defaults of K12: everyone may vote off, shared, locked
    when voting already began. Copies the days. Does not commit; returns the
    event (None when there is nothing to do)."""
    from app.models import Event, EventDay
    if issue.kind != 'event' or issue.event_id is not None:
        return None
    now = now or datetime.utcnow()
    voting_begun = issue.is_closed or issue.phase in _VOTING_BEGUN
    event = Event(
        code=new_code(),
        name=(issue.event_name or issue.title or '')[:NAME_MAX],
        note=issue.event_note,
        location=issue.event_location,
        format='location' if issue.event_location else 'online',
        online_url=None,
        online_between=bool(issue.event_online_between),
        everyone_votes=False,
        everyone_votes_locked_at=now if voting_begun else None,
        open_for_issues=False,
        shared_at=issue.created_at or now,
        shared_by_id=None,
        created_by_id=issue.created_by_id,
        created_at=issue.created_at or now,
        lang=issue.lang,
    )
    for day in issue.event_days:
        event.days.append(EventDay(starts_at=day.starts_at, ends_at=day.ends_at))
    db.session.add(event)
    db.session.flush()
    issue.event_id = event.id
    issue.event_position = 1
    return event


def attach_all_legacy():
    """attach_legacy for every event issue without an event, by id; commits
    once. Returns the number of events made (a second call makes none)."""
    from app.models import Issue
    todo = Issue.query.filter(Issue.kind == 'event', Issue.event_id.is_(None)).order_by(Issue.id).all()
    made = sum(1 for issue in todo if attach_legacy(issue) is not None)
    db.session.commit()
    return made


def delete_empty(event_ids):
    """Delete the events among `event_ids` that no issue belongs to any more,
    with their days and translations (a bulk delete). Does not commit."""
    from app import content_i18n
    from app.models import Event, EventDay, Issue
    event_ids = {i for i in event_ids if i is not None}
    if not event_ids:
        return
    used = {i for (i,) in db.session.query(Issue.event_id).filter(Issue.event_id.in_(event_ids))}
    empty = list(event_ids - used)
    if not empty:
        return
    EventDay.query.filter(EventDay.event_id.in_(empty)).delete(synchronize_session=False)
    content_i18n.delete_for('events', empty)
    Event.query.filter(Event.id.in_(empty)).delete(synchronize_session=False)


# ── Rights (step 1c, K4) ─────────────────────────────────────────────────

def _active(user):
    return (user is not None and getattr(user, 'is_authenticated', False)
            and not getattr(user, 'is_deleted', False))


def _contributor(user):
    """Logged in, conduct rules accepted, not suspended."""
    return _active(user) and user.can_contribute()


def can_create(user):
    """Step 1g (K14): who may make a new event: whoever may contribute and
    has the right "May organise events", which moderators and admins have
    anyway. Existing organisers keep managing their events (can_manage)."""
    return _contributor(user) and bool(user.can_moderate() or user.is_admin or user.can_organise_events)


def can_manage(event, user):
    """The organiser, with moderators as the fallback. A former account
    manages nothing."""
    if event is None or not _active(user):
        return False
    return event.created_by_id == user.id or user.can_moderate()


def can_add_issue(event, user):
    """Who may add an issue to the event: whoever manages it, or, with
    "Participants may add issues" on, anyone who may contribute. Nobody for
    an archived event."""
    if event is None or event.archived_at is not None:
        return False
    return can_manage(event, user) or (bool(event.open_for_issues) and _contributor(user))


def votes_locked(event):
    """K7: "Everyone may vote" is fixed once voting began (set in step 1f;
    now only on migrated events)."""
    return event is not None and event.everyone_votes_locked_at is not None


def by_code(code):
    """The event with this code (normalised), or None."""
    from app.models import Event
    code = normalize_code(code)
    if len(code) != CODE_LENGTH:
        return None
    return Event.query.filter_by(code=code).first()


# ── The form "New event" and the settings (step 1c, K13) ─────────────────

LOCATION_MAX = 200
FORM_FIELDS = ('name', 'note', 'format', 'location', 'timezone', 'online_between', 'open_for_issues',
               'everyone_votes')
FORM_LISTS = ('event_day', 'event_from', 'event_to')


def parse_form(form):
    """The fields of the form: (values, errors). Codes, not labels: the
    format is stored as location, online or hybrid. Step 1h: no link to the
    video call any more (K13); the days in the time zone of the event (K16);
    "open between the days" only with two or more days."""
    from app import issues
    from app.models import EVENT_FORMATS
    values, errors = {}, {}
    name = (form.get('name') or '').strip()
    if not name or len(name) > NAME_MAX:
        errors['name'] = 'invalid'
    values['name'] = name[:NAME_MAX]
    values['note'] = (form.get('note') or '').strip() or None
    fmt = form.get('format')
    if fmt not in EVENT_FORMATS:
        errors['format'] = 'invalid'
    values['format'] = fmt if fmt in EVENT_FORMATS else 'location'
    location = (form.get('location') or '').strip()
    if fmt in ('location', 'hybrid'):
        if not location or len(location) > LOCATION_MAX:
            errors['location'] = 'invalid'
        values['location'] = location[:LOCATION_MAX] or None
    else:
        values['location'] = None
    # A form without the field (an old page) is Amsterdam; an unknown name is an error at the field.
    tz = (form.get('timezone') or DEFAULT_TIMEZONE).strip()
    if not valid_timezone(tz):
        errors['timezone'] = 'invalid'
        tz = DEFAULT_TIMEZONE
    values['timezone'] = tz
    values['days'] = issues.parse_event_days(form, errors, tz=ZoneInfo(tz))
    values['online_between'] = form.get('online_between') == '1' and len(values['days']) >= 2
    values['open_for_issues'] = form.get('open_for_issues') == '1'
    values['everyone_votes'] = form.get('everyone_votes') == '1'
    return values, errors


def _set_days(event, days):
    from app.models import EventDay
    event.days = [EventDay(starts_at=begin, ends_at=end) for begin, end in days]


def create(values, user, lang=None):
    """A new event of `user`, with a fresh code; translated into the other
    languages after the commit. Does not commit."""
    from app import content_jobs, i18n
    from app.models import Event
    values = dict(values)
    days = values.pop('days', None) or []
    event = Event(code=new_code(), lang=lang or i18n.current(), created_by_id=user.id,
                  created_at=datetime.utcnow(), **values)
    _set_days(event, days)
    db.session.add(event)
    db.session.flush()
    content_jobs.schedule(event)
    return event


def update(event, values):
    """Save the settings. A locked "Everyone may vote" stays as it is, also
    with a forged POST. A new name or note: translations again. Does not commit."""
    from app import content_i18n, content_jobs
    values = dict(values)
    days = values.pop('days', None)
    if votes_locked(event):
        values.pop('everyone_votes', None)
    changed = [field for field in ('name', 'note') if field in values and values[field] != getattr(event, field)]
    for key, value in values.items():
        setattr(event, key, value)
    if days is not None:
        _set_days(event, days)
    if changed:
        for field in changed:
            content_i18n.invalidate(event, field)
        content_jobs.schedule(event)


def renumber(event):
    """event_position 1 to n, in the current order."""
    for position, issue in enumerate(_ordered(event), start=1):
        issue.event_position = position


def _ordered(event):
    return sorted(event.issues, key=lambda i: (i.event_position is None, i.event_position or 0, i.id))


def move(event, issue_id, direction):
    """Move an issue one place up or down; the ends do nothing. Does not commit."""
    issues = _ordered(event)
    index = next((n for n, issue in enumerate(issues) if issue.id == issue_id), None)
    if index is None:
        return False
    other = index - 1 if direction == 'up' else index + 1 if direction == 'down' else None
    if other is not None and 0 <= other < len(issues):
        issues[index], issues[other] = issues[other], issues[index]
    for position, issue in enumerate(issues, start=1):
        issue.event_position = position
    return True


def next_position(event):
    """The place of a new issue: at the bottom of the list."""
    from app.models import Issue
    highest = db.session.query(db.func.max(Issue.event_position)).filter(Issue.event_id == event.id).scalar()
    return (highest or 0) + 1


def choices_for(user, code=None):
    """The events an issue of `user` can be added to in the issue form: own
    events that are not archived, and the event of ?event=<code> when user
    may add to it (open_for_issues, or managing it)."""
    from app.models import Event
    if not _active(user):
        return []
    own = Event.query.filter(Event.created_by_id == user.id, Event.archived_at.is_(None)) \
        .order_by(Event.created_at.desc(), Event.id.desc()).all()
    extra = by_code(code) if code else None
    if extra is not None and extra not in own and can_add_issue(extra, user):
        own.insert(0, extra)
    return [event for event in own if can_add_issue(event, user)]


# ── Step 1d: the event page, access, sharing, Your events ────────────────

ACCESS_KEY = 'event_access'
ACCESS_MAX = 20


def grant(event, sess=None):
    """Opening /<code> gives this session access to the issues of the
    event (K2b); at most ACCESS_MAX events, the oldest drop off."""
    from flask import session
    sess = session if sess is None else sess
    ids = [i for i in (sess.get(ACCESS_KEY) or []) if i != event.id]
    ids.append(event.id)
    sess[ACCESS_KEY] = ids[-ACCESS_MAX:]


def has_access(event, sess=None):
    from flask import session
    sess = session if sess is None else sess
    return event.id in (sess.get(ACCESS_KEY) or [])


def is_shared(event):
    return event is not None and event.shared_at is not None


def can_view(issue, user, sess=None):
    """K2b: may this reader open the issue (or anything under it)? Yes without
    an event, for a shared event, or with EVENTS off. Otherwise: the link of
    the event was opened in this session, or the reader took part in or
    follows the issue, or manages the event."""
    if issue is None or issue.event_id is None or not enabled():
        return True
    event = issue.event
    if event is None or is_shared(event):
        return True
    if has_access(event, sess) or can_manage(event, user):
        return True
    if not _active(user):
        return False
    from app import issue_lifecycle
    return user.id in issue_lifecycle.participants(issue) or issue_lifecycle.is_following(issue, user)


def refuse():
    """Abort with 404 and the message of K2b (an issue of an event that is
    not shared, without access)."""
    from flask import abort, make_response, render_template, request
    from flask_babel import gettext
    # TRANSLATORS: shown instead of an issue of an event that is not shared, to someone without its link.
    message = gettext('This issue belongs to an event. Open the link of the event to take part.')
    if request.is_json or request.accept_mimetypes.best == 'application/json':
        abort(make_response({'error': 'event', 'message': message}, 404))
    abort(make_response(render_template('events/notice.html', message=message), 404))


def check_view(issue, user):
    """can_view, else refuse(); marks the page noindex for an event that is
    not shared. Step 1e: such an event becomes the current event of the
    session, with the bar on the page. The event is loaded with its days in
    one query (the only extra query of an issue page)."""
    if issue is not None and issue.event_id is not None and enabled():
        from sqlalchemy.orm import joinedload
        from sqlalchemy.orm.attributes import set_committed_value
        from app.models import Event
        event = db.session.query(Event).options(joinedload(Event.days)) \
            .filter(Event.id == issue.event_id).one_or_none()
        set_committed_value(issue, 'event', event)   # no lazy load later, no change to flush
    if not can_view(issue, user):
        refuse()
    if noindex(issue):
        mark_noindex()
        enter(issue.event)


def mark_noindex():
    """meta robots noindex on this response (base.html), per request."""
    from flask import request
    request.environ['guf.noindex'] = True


def noindex(issue):
    """Pages of an issue of an event that is not shared stay out of search engines."""
    return enabled() and issue is not None and issue.event_id is not None and not is_shared(issue.event)


def listed_filter(query):
    """The one filter for every public list of issues (K10): no issues of an
    event that is not shared, or archived. Only with EVENTS on."""
    from app.models import Event, Issue
    if not enabled():
        return query
    listed = db.session.query(Event.id).filter(Event.shared_at.isnot(None), Event.archived_at.is_(None))
    return query.filter(db.or_(Issue.event_id.is_(None), Issue.event_id.in_(listed)))


def hidden_thread_ids():
    """The conversations of issues that are not listed (for /forum)."""
    from app.models import Event, Issue
    if not enabled():
        return set()
    hidden = db.session.query(Event.id).filter(db.or_(Event.shared_at.is_(None), Event.archived_at.isnot(None)))
    return {t for (t,) in db.session.query(Issue.thread_id).filter(Issue.event_id.in_(hidden),
                                                                   Issue.thread_id.isnot(None))}


def open_now(event, now=None):
    """Is the platform open for contributions to this event now: during a
    day, between the first and the last day when that is on; without days always."""
    now = now or datetime.utcnow()
    days = list(event.days)
    if not days:
        return True
    if event.online_between and days[0].starts_at <= now <= days[-1].ends_at:
        return True
    return any(day.starts_at <= now <= day.ends_at for day in days)


def first_start(event):
    return event.days[0].starts_at if event.days else None


def last_end(event):
    return max(day.ends_at for day in event.days) if event.days else None


def state(event, issues=None, now=None):
    """'planned', 'running' or 'finished' (derived, never stored). Planned:
    the first day has not begun. Finished: the last day is over, or without
    days every issue is finished. Otherwise running."""
    from app import issues as issues_mod
    now = now or datetime.utcnow()
    if event.days:
        if now < first_start(event):
            return 'planned'
        if now > last_end(event):
            return 'finished'
        return 'running'
    rows = event.issues if issues is None else issues
    if rows and all(issues_mod.is_finished(i) for i in rows):
        return 'finished'
    return 'running'


def can_share(event, user):
    """Sharing and undoing it: only the organiser (no moderator)."""
    return _active(user) and event.created_by_id == user.id and event.archived_at is None


def share_card(event, user, now=None):
    """The card "The event is over" for the organiser: not shared, not
    dismissed, the last day over."""
    now = now or datetime.utcnow()
    return (can_share(event, user) and event.shared_at is None and event.share_dismissed_at is None
            and event.days and now > last_end(event))


def _log(event, user, action):
    from app import issues
    for issue in event.issues:
        issues.log_action(user, action, 'event', event.id, snapshot=event.name, issue_id=issue.id)


def share(event, user, now=None):
    event.shared_at = now or datetime.utcnow()
    event.shared_by_id = user.id
    _log(event, user, 'share_event')


def unshare(event, user):
    event.shared_at = None
    event.shared_by_id = None
    _log(event, user, 'unshare_event')


def dismiss_share(event, now=None):
    event.share_dismissed_at = now or datetime.utcnow()


def renew_code(event, user):
    """Nieuwe link maken (K2): a new code; the old one is not kept, so it
    gives the message for an unknown code."""
    event.code = new_code()
    _log(event, user, 'event_new_link')
    return event.code


def where(event):
    """Where, short, in the reader's language: the location, ", and online"
    for hybrid, "online" for online. The location itself is not translated."""
    from flask_babel import gettext
    if event.format == 'online':
        # TRANSLATORS: where an online event takes place, in a short label ("Event · 9 Jan 2027 14:00 · online").
        return gettext('online')
    if event.format == 'hybrid':
        # TRANSLATORS: where a hybrid event takes place: the location, then "and online" ("Forum, Groningen, and online").
        return gettext('%(place)s, and online', place=event.location or '')
    return event.location or ''


def issue_rows(issues_list):
    """[(issue, proposals, participants)] for a list of issues, in a fixed
    number of queries (as issues.overview)."""
    from app import issues
    return issues.with_counts(issues_list)


def your_events(user, sess=None, now=None):
    """Your events (K10) for the overview: planned and running events you
    take part in (logged in and took part or follow, or opened the link in
    this session) and the events you organise that are not shared. Returns
    [(event, organiser, was_there, state, n_issues)], in a fixed number of
    queries."""
    from flask import session
    from sqlalchemy.orm import selectinload
    from app.models import (Event, Issue, IssueFollow, IssueProposal, IssueProposalSupport, IssueProposalVote,
                            Post)
    sess = session if sess is None else sess
    seen = set(sess.get(ACCESS_KEY) or [])
    took_part, own = set(), set()
    if _active(user):
        uid = user.id
        posts = db.session.query(Post.thread_id).filter(Post.user_id == uid)
        proposals = db.session.query(IssueProposal.issue_id).filter(IssueProposal.created_by_id == uid)
        supports = db.session.query(IssueProposal.issue_id).join(
            IssueProposalSupport, IssueProposalSupport.proposal_id == IssueProposal.id).filter(
            IssueProposalSupport.user_id == uid)
        votes = db.session.query(IssueProposal.issue_id).join(
            IssueProposalVote, IssueProposalVote.proposal_id == IssueProposal.id).filter(
            IssueProposalVote.user_id == uid)
        follows = db.session.query(IssueFollow.issue_id).filter(IssueFollow.user_id == uid)
        took_part = {e for (e,) in db.session.query(Issue.event_id).filter(
            Issue.event_id.isnot(None),
            db.or_(Issue.created_by_id == uid, Issue.thread_id.in_(posts), Issue.id.in_(proposals),
                   Issue.id.in_(supports), Issue.id.in_(votes), Issue.id.in_(follows))).distinct()}
        own = {e for (e,) in db.session.query(Event.id).filter(
            Event.created_by_id == uid, Event.shared_at.is_(None), Event.archived_at.is_(None))}
    ids = (seen | took_part | own)
    if not ids:
        return []
    found = Event.query.options(selectinload(Event.days), selectinload(Event.issues)) \
        .filter(Event.id.in_(ids), Event.archived_at.is_(None)).all()
    from app import content_i18n
    content_i18n.preload(found, 'name')
    out = []
    for event in found:
        organiser = event.id in own
        st = state(event, now=now)
        if not organiser and st == 'finished':
            continue
        out.append((event, organiser, event.id in seen or organiser, st, len(event.issues)))
    out.sort(key=lambda row: (first_start(row[0]) is None, first_start(row[0]) or datetime.max, -row[0].id))
    return out


def qr(url, kind):
    """The QR code of `url` made here (segno, no network): SVG or PNG bytes."""
    import io
    import segno
    code = segno.make(url, error='m')
    out = io.BytesIO()
    if kind == 'svg':
        code.save(out, kind='svg', scale=6, border=2, xmldecl=False, svgns=True)
    else:
        code.save(out, kind='png', scale=10, border=2)
    return out.getvalue()


# ── Step 1e: the current event of the session and the bar (K9) ──────────

CURRENT_KEY = 'current_event'
_BAR = 'guf.event_bar'
_CURRENT = 'guf.current_event'


def enter(event):
    """The event becomes the current one of this session and gets the bar on
    this page. Not for a shared or archived event (K10): no bar, no session."""
    from flask import request, session
    if not enabled() or event is None or is_shared(event) or event.archived_at is not None:
        return
    session[CURRENT_KEY] = event.id
    request.environ[_BAR] = event
    request.environ[_CURRENT] = event


def leave():
    """"See the issues outside this event": the session forgets the current
    event; the access of K2b (event_access) stays."""
    from flask import session
    session.pop(CURRENT_KEY, None)


def current_event():
    """The current event of the session, only when it exists, is not shared
    and not archived; otherwise None (and the key goes). Once per request."""
    from flask import has_request_context, request, session
    if not enabled() or not has_request_context():
        return None
    if _CURRENT in request.environ:
        return request.environ[_CURRENT]
    event = None
    event_id = session.get(CURRENT_KEY)
    if event_id is not None:
        from app.models import Event
        event = db.session.get(Event, event_id)
        if event is None or is_shared(event) or event.archived_at is not None:
            session.pop(CURRENT_KEY, None)
            event = None
    request.environ[_CURRENT] = event
    return event


def bar_event():
    """The event of the bar on this page, or None. Step 1h (K9): never on
    the event page itself (the title says where you are); the session still
    remembers the event, so the pages of its issues keep the bar."""
    from flask import has_request_context, request
    if not has_request_context() or request.endpoint == 'events.page':
        return None
    return request.environ.get(_BAR)


def inside(issue):
    """An issue of an event that is not shared, with EVENTS on: no breadcrumb
    from Have your say; the bar takes its place."""
    return (enabled() and issue is not None and issue.event_id is not None
            and issue.event is not None and not is_shared(issue.event))


# ── Step 1f: Everyone may vote (K6, K7) ──────────────────────────────────

def has_vote_right(issue, user):
    """The one rule for the right to vote on an issue. Not logged in,
    suspended or a former account: no. The earned or granted right
    (user.can_vote()): yes. With EVENTS on and an issue of an event with
    "Everyone may vote" on: whoever may contribute. Otherwise no. With EVENTS
    off exactly user.can_vote()."""
    if not _active(user) or getattr(user, 'is_suspended', False):
        return False
    if user.can_vote():
        return True
    if not enabled() or issue is None or issue.event_id is None:
        return False
    event = issue.event
    return event is not None and bool(event.everyone_votes) and user.can_contribute()


def lock_votes(issue, start):
    """K7: the first time an issue of the event reaches the vote, "Everyone
    may vote" is fixed for the whole event. Not again on a reopen."""
    if not enabled() or issue.event_id is None:
        return
    event = issue.event
    if event is not None and event.everyone_votes_locked_at is None:
        event.everyone_votes_locked_at = start


# ── Step 1g: the right to organise events, on request (K14) ──────────────

def can_request(user):
    """Who may ask for the right: whoever may contribute and does not have it."""
    return _contributor(user) and not can_create(user)


def open_request(user):
    """The user's open request to organise events, or None."""
    from app.models import EventOrganiserRequest
    if not _active(user):
        return None
    return (EventOrganiserRequest.query.filter_by(user_id=user.id, status='open')
            .order_by(EventOrganiserRequest.id.desc()).first())


def last_request(user):
    """The user's latest request that is not withdrawn (open, granted or
    rejected), for the block "Organise an event yourself?"; None if none."""
    from app.models import EventOrganiserRequest
    if not _active(user):
        return None
    return (EventOrganiserRequest.query.filter(EventOrganiserRequest.user_id == user.id,
                                               EventOrganiserRequest.status != 'withdrawn')
            .order_by(EventOrganiserRequest.id.desc()).first())


def parse_request(text):
    """(text, error): the explanation of a request, 1 to 500 characters
    after stripping. error is 'empty' or 'long', or None."""
    from app.models import ORGANISER_REQUEST_MAX
    text = (text or '').strip()
    if not text:
        return text, 'empty'
    if len(text) > ORGANISER_REQUEST_MAX:
        return text, 'long'
    return text, None


def submit_request(user, text, lang=None):
    """A new open request; None when the user already has one open. The
    moderators get a notification (category melding). Does not commit."""
    from app import notifications
    from app.models import EventOrganiserRequest
    if open_request(user) is not None:
        return None
    req = EventOrganiserRequest(user_id=user.id, text=text, status='open', lang=lang)
    db.session.add(req)
    db.session.flush()
    notifications.emit('melding', notifications.moderators(), actor_id=user.id, organiser_request_id=req.id)
    return req


def withdraw_request(req, now=None):
    req.status = 'withdrawn'
    req.decided_at = now or datetime.utcnow()


def _log_user(actor, action, user):
    from app import issues
    issues.log_action(actor, action, 'user', user.id, snapshot=user.username)


def grant_right(user, actor, now=None, action='grant_organise'):
    """Give the right "May organise events" and log it. Does not commit."""
    user.can_organise_events = True
    user.organise_granted_by_id = actor.id
    user.organise_granted_at = now or datetime.utcnow()
    _log_user(actor, action, user)


def revoke_right(user, actor):
    """Take the right away again; existing events stay. Does not commit."""
    user.can_organise_events = False
    user.organise_granted_by_id = None
    user.organise_granted_at = None
    _log_user(actor, 'revoke_organise', user)


def decide_request(req, actor, allow, reason=None, now=None):
    """Allow or reject an open request: allowing gives the right. Logs it.
    The caller commits and then notifies the user (notify_system)."""
    now = now or datetime.utcnow()
    req.status = 'granted' if allow else 'rejected'
    req.decided_by_id = actor.id
    req.decided_at = now
    req.reason = None if allow else ((reason or '').strip() or None)
    if allow:
        grant_right(req.user, actor, now=now, action='allow_request')
    else:
        _log_user(actor, 'reject_request', req.user)


def open_requests():
    """The open requests, oldest first, with their users (one query)."""
    from sqlalchemy.orm import joinedload
    from app.models import EventOrganiserRequest
    return (EventOrganiserRequest.query.options(joinedload(EventOrganiserRequest.user))
            .filter_by(status='open').order_by(EventOrganiserRequest.created_at, EventOrganiserRequest.id).all())


def open_request_count():
    from app.models import EventOrganiserRequest
    return EventOrganiserRequest.query.filter_by(status='open').count()


def all_events():
    """Every event for the moderators' overview, newest first: [(event,
    first_day, n_issues)] in a fixed number of queries."""
    from sqlalchemy.orm import joinedload, selectinload
    from app import content_i18n
    from app.models import Event, Issue
    found = (Event.query.options(selectinload(Event.days), joinedload(Event.created_by))
             .order_by(Event.created_at.desc(), Event.id.desc()).all())
    counts = dict(db.session.query(Issue.event_id, db.func.count(Issue.id))
                  .filter(Issue.event_id.isnot(None)).group_by(Issue.event_id).all())
    content_i18n.preload(found, 'name')
    return [(e, first_start(e), counts.get(e.id, 0)) for e in found]


def delete_requests_for(user_id):
    """An account that is deleted: its requests go (with the notifications
    that point at them); requests it decided keep no name. Does not commit."""
    from app.models import EventOrganiserRequest, Notification, User
    ids = [i for (i,) in db.session.query(EventOrganiserRequest.id).filter_by(user_id=user_id)]
    if ids:
        Notification.query.filter(Notification.organiser_request_id.in_(ids)).delete(synchronize_session=False)
        EventOrganiserRequest.query.filter(EventOrganiserRequest.id.in_(ids)).delete(synchronize_session=False)
    EventOrganiserRequest.query.filter_by(decided_by_id=user_id).update(
        {EventOrganiserRequest.decided_by_id: None}, synchronize_session=False)
    User.query.filter_by(organise_granted_by_id=user_id).update(
        {User.organise_granted_by_id: None}, synchronize_session=False)


def return_path():
    """Step 1g (K15): the path to come back to after logging in or signing up
    from an event page or a page of an issue of an event; None elsewhere."""
    from flask import request
    from app.models import Issue
    endpoint = request.endpoint or ''
    if endpoint == 'events.page':
        return request.full_path.rstrip('?')
    if endpoint.startswith('issues.'):
        issue_id = (request.view_args or {}).get('issue_id')
        issue = db.session.get(Issue, issue_id) if issue_id else None
        if issue is not None and issue.event_id is not None:
            return request.full_path.rstrip('?')
    return None


# ── Step 1h: the time zone of an event (K16) and the invitation (K17) ────

DEFAULT_TIMEZONE = 'Europe/Amsterdam'
_TZ_REGIONS = ('Africa', 'America', 'Asia', 'Atlantic', 'Australia', 'Europe', 'Indian', 'Pacific')


@lru_cache(maxsize=1)
def _zone_names():
    """The time zones to choose from: the IANA names on this system with a
    region in front, without the old aliases (Babel's CLDR data names them,
    such as Europe/Kiev for Europe/Kyiv)."""
    import zoneinfo
    from babel.core import get_global
    aliases = get_global('zone_aliases')
    return frozenset(z for z in zoneinfo.available_timezones()
                     if z.split('/', 1)[0] in _TZ_REGIONS and '/' in z and z not in aliases)


def valid_timezone(name):
    return bool(name) and name in _zone_names()


def zone_of(event):
    """The ZoneInfo of the event; an unknown name (never stored by the form) is Amsterdam."""
    name = getattr(event, 'timezone', None) or DEFAULT_TIMEZONE
    try:
        return ZoneInfo(name)
    except Exception:   # an unknown name: the default
        return ZoneInfo(DEFAULT_TIMEZONE)


@lru_cache(maxsize=4096)
def timezone_city(name, lang):
    """The city of a time zone in `lang`, via Babel ("Brüssel" for
    Europe/Brussels in German); the last part of the name when Babel has no
    city ("Indiana/Indianapolis" becomes "Indianapolis")."""
    from babel.dates import get_timezone_location
    try:
        city = get_timezone_location(name, locale=lang, return_city=True)
    except Exception:   # a zone Babel does not know
        city = None
    city = (city or name).split('/')[-1]
    return city.replace('_', ' ')


@lru_cache(maxsize=16)
def _choices(lang):
    import unicodedata
    from babel.core import get_global
    from app.sources import countries
    territories = get_global('zone_territories')

    def key(text):
        return unicodedata.normalize('NFKD', text).encode('ascii', 'ignore').decode().casefold()
    out = []
    for name in _zone_names():
        city = timezone_city(name, lang)
        iso2 = territories.get(name)
        country = countries.display_name(iso2, lang) if iso2 and len(iso2) == 2 else None
        label = f'{country} ({city})' if country else city
        out.append((key(country or city), key(city), name, label))
    out.sort()
    return tuple((name, label) for _k1, _k2, name, label in out)


def timezone_choices(lang=None):
    """[(name, label)] for the list "Time zone": "<country> (<city>)" in the
    reader's language, sorted by country, then city; only the city where
    Babel knows no country."""
    from app import i18n
    return _choices(lang or i18n.current())


def to_event_time(event, moment):
    """A naive UTC time as a naive time in the time zone of the event."""
    if moment is None:
        return None
    return moment.replace(tzinfo=_utc_tz.utc).astimezone(zone_of(event)).replace(tzinfo=None)


def time_in(event, lang=None):
    """"time in Amsterdam": the city of the event's time zone in the reader's language."""
    from flask_babel import gettext
    from app import i18n
    # TRANSLATORS: after the times of an event, in brackets: the time zone, named by its city ("19:00 to 22:00 (time in Amsterdam)").
    return gettext('time in %(city)s', city=timezone_city(event.timezone or DEFAULT_TIMEZONE, lang or i18n.current()))


def _day_line(event, day, lang):
    from flask_babel import format_datetime, gettext
    start = format_datetime(to_event_time(event, day.starts_at), 'EEEE d MMMM y, HH:mm')
    end = format_datetime(to_event_time(event, day.ends_at), 'HH:mm')
    return f"{start[:1].upper()}{start[1:]} {gettext('to')} {end} ({time_in(event, lang)})"


def when_lines(event, lang=None):
    """Per day "Saturday 12 December 2026, 19:00 to 22:00 (time in
    Amsterdam)", in the time zone of the event (K16)."""
    return [_day_line(event, day, lang) for day in event.days]


def when_short(event, lang=None):
    """The first day, short, for labels and lists: "12 Dec 2026 19:00 (time
    in Amsterdam)"; None without days."""
    from flask_babel import format_datetime
    if not event.days:
        return None
    first = format_datetime(to_event_time(event, event.days[0].starts_at), 'd MMM y HH:mm')
    return f'{first} ({time_in(event, lang)})'


def local_days(event):
    """For "At yours" (K16): [(start, end)] in UTC, ISO with a Z, for the script."""
    return [(d.starts_at.strftime('%Y-%m-%dT%H:%M:%SZ'), d.ends_at.strftime('%Y-%m-%dT%H:%M:%SZ'))
            for d in event.days]


def invitation_text(event, lang=None, link=None):
    """The invitation (K17): plain text in the language of the page, to paste
    into an invitation of Teams or Zoom, a mail or an app."""
    from urllib.parse import urlsplit
    from flask import url_for
    from flask_babel import gettext
    from app import content_i18n, i18n
    lang = lang or i18n.current()
    link = link or url_for('events.page', code=event.code, _external=True, _scheme='https')
    host = urlsplit(link).netloc
    name = content_i18n.text_for(event, 'name', lang) or event.name
    note = (content_i18n.text_for(event, 'note', lang) or event.note or '').strip()
    # TRANSLATORS: first line of the invitation text an organiser copies; %(name)s is the name of the event.
    lines = [gettext('Invitation: %(name)s', name=name), '']
    lines += when_lines(event, lang)
    place = where(event)
    if place:
        lines.append(place)
    lines.append('')
    if note:
        lines += ['\n'.join(line.rstrip() for line in note.splitlines()), '']
    # TRANSLATORS: in the invitation text, followed on the next line by the full link to the event.
    lines += [gettext('Join via this link:'), link, '']
    # TRANSLATORS: in the invitation text; %(site)s is the address of the site, %(code)s the event code.
    lines += [gettext('Or go to %(site)s/events and enter the event code: %(code)s', site=host, code=event.code), '']
    # TRANSLATORS: in the invitation text, for people without an account.
    lines += [gettext('No account yet? Create one via the link. It takes a few minutes.'), '']
    if event.created_by:
        # TRANSLATORS: last line of the invitation text: who organises the event.
        lines.append(gettext('Organiser: %(name)s', name=event.created_by.public_name))
    return '\n'.join(lines).rstrip('\n')
