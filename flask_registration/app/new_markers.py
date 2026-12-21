"""Step 1q (D, docs/design/nieuw.html): the blue dot before what is new.

Behind the switch NEW_MARKERS. For a signed in user:

- an issue is new when you never opened it, it started after the moment the
  switch first went on (kept once in app_settings) and after your account was
  made, and you did not make it yourself;
- an issue has new contributions when, since your last visit, a proposal, a
  fact or a contribution of someone else came in, or it went to a next phase
  (issues.last_activity_at; your own contribution moves your own visit along);
- on the issue page a fact, a contribution or a proposal is new when it is of
  someone else and made after your previous visit to the issue.

issue_reads keeps when you last opened an issue (personal data, in the privacy
statement with the notifications you read). Every list costs a fixed number of
queries: one for the reads of the user, the rest is on the issue rows.
"""
from datetime import datetime, timezone

from flask import current_app, has_app_context, has_request_context, request
from sqlalchemy import event as sa_event

from app import tenants
from app import db

SINCE_KEY = 'new_markers.since'

NEW = 'new'               # never opened
CONTRIBUTIONS = 'contrib'  # new contributions since your last visit


def enabled(app=None):
    if app is None and not has_app_context():
        return False
    return bool(tenants.setting('NEW_MARKERS', app))


def _signed_in(user):
    return bool(getattr(user, 'is_authenticated', False)) and not getattr(user, 'is_deleted', False)


def on_for(user):
    """The dots are shown: the switch is on and the user is signed in."""
    return enabled() and _signed_in(user)


# ── The moment the switch first went on (app_settings, once) ───────────────

# The moment, once known, for the whole process (it never changes once kept).
_SINCE = tenants.PerTenant()   # per brand (multi-tenant step 1)


def since_known():
    return 'value' in _SINCE


def ensure_since(now=None):
    """With the switch on: keep the first moment once (an integer, seconds
    since 1970, as app_settings holds integers). Idempotent; called before the
    first request with the switch on."""
    from app.models import AppSetting
    if not enabled():
        return
    if db.session.get(AppSetting, SINCE_KEY) is None:
        moment = now or datetime.utcnow()
        db.session.add(AppSetting(key=SINCE_KEY, value=int(moment.replace(tzinfo=timezone.utc).timestamp())))
        db.session.commit()
    since()


def since():
    """The first moment the switch was on (UTC, naive), or None."""
    if 'value' in _SINCE:
        return _SINCE['value']
    from app.models import AppSetting
    row = db.session.get(AppSetting, SINCE_KEY)
    if row is None:
        return None
    _SINCE['value'] = datetime.fromtimestamp(row.value, tz=timezone.utc).replace(tzinfo=None)
    return _SINCE['value']


def forget_since():
    """For the tests: read the moment again (after changing app_settings)."""
    _SINCE.clear()


# ── Reads ──────────────────────────────────────────────────────────────────

def mark_seen(issue, user, now=None):
    """Opening the issue page: returns the previous visit (for the dots on the
    page, or None), then keeps this visit. Does not commit. Nothing with the
    switch off or for a visitor."""
    if not on_for(user):
        return None
    from app.models import IssueRead
    now = now or datetime.utcnow()
    row = IssueRead.query.filter_by(user_id=user.id, issue_id=issue.id).first()
    if row is None:
        db.session.add(IssueRead(user_id=user.id, issue_id=issue.id, last_seen_at=now))
        return None
    previous, row.last_seen_at = row.last_seen_at, now
    return previous


def reads(issue_ids, user):
    """{issue_id: last_seen_at} of this user, one query."""
    issue_ids = [i for i in issue_ids if i is not None]
    if not issue_ids or not _signed_in(user):
        return {}
    from app.models import IssueRead
    return dict(db.session.query(IssueRead.issue_id, IssueRead.last_seen_at)
                .filter(IssueRead.user_id == user.id, IssueRead.issue_id.in_(issue_ids)))


def _started(issue):
    return issue.starts_at or issue.created_at


def state(issue, seen, user, first=None):
    """NEW, CONTRIBUTIONS or None for one issue, given the user's last visit (seen)."""
    if seen is None:
        if issue.created_by_id == getattr(user, 'id', None):
            return None
        first = first if first is not None else since()
        started = _started(issue)
        joined = getattr(user, 'created_at', None)
        if first is None or started is None or started <= first or (joined is not None and started <= joined):
            return None
        return NEW
    if issue.last_activity_at is not None and issue.last_activity_at > seen:
        return CONTRIBUTIONS
    return None


def states(issues, user):
    """{issue_id: NEW or CONTRIBUTIONS} for a list (empty with the switch off).
    Two queries at most: the reads and, once per request, the first moment."""
    if not on_for(user) or not issues:
        return {}
    seen = reads([i.id for i in issues], user)
    first = since()
    out = {}
    for issue in issues:
        found = state(issue, seen.get(issue.id), user, first)
        if found:
            out[issue.id] = found
    return out


def is_new_item(created_at, author_id, previous, user):
    """On the issue page: a fact, a contribution or a proposal of someone else,
    made after the previous visit to this issue."""
    return (previous is not None and created_at is not None and created_at > previous
            and author_id is not None and author_id != getattr(user, 'id', None))


def menu_dot(user):
    """The dot after the menu item Event or Events: in an event you take part in
    (the events of the menu item) an issue is new or has new contributions.
    Once per request, two queries."""
    if not on_for(user):
        return False
    cache = request.environ if has_request_context() else {}
    if 'guf.new_markers_menu' in cache:
        return cache['guf.new_markers_menu']
    from app import events
    from app.models import EventParticipant, Event, Issue
    found = False
    if events.enabled():
        joined = db.session.query(EventParticipant.event_id).filter(EventParticipant.user_id == user.id)
        rows = (Issue.query.join(Event, Event.id == Issue.event_id)
                .filter(Event.archived_at.is_(None), Issue.archived_at.is_(None),
                        db.or_(Event.created_by_id == user.id, Event.id.in_(joined))).all())
        found = bool(states(rows, user))
    cache['guf.new_markers_menu'] = found
    return found


def delete_reads(issue_ids=None, user_id=None):
    """Before deleting issues or a user: their reads go."""
    from app.models import IssueRead
    q = IssueRead.query
    if issue_ids is not None:
        issue_ids = list(issue_ids)
        if not issue_ids:
            return
        q = q.filter(IssueRead.issue_id.in_(issue_ids))
    if user_id is not None:
        q = q.filter(IssueRead.user_id == user_id)
    q.delete(synchronize_session=False)


# ── The last activity of an issue ─────────────────────────────────────────

def _actor_id():
    """The signed in user of this request (who made the change), or None."""
    if not has_request_context():
        return None
    from flask_login import current_user
    return current_user.id if getattr(current_user, 'is_authenticated', False) else None


def _bump_read(session, user_id, issue_id, now):
    """Your own change is not new to you: your visit moves along."""
    from app.models import IssueRead
    with session.no_autoflush:
        row = session.query(IssueRead).filter_by(user_id=user_id, issue_id=issue_id).first()
        if row is None:
            session.add(IssueRead(user_id=user_id, issue_id=issue_id, last_seen_at=now))
        elif row.last_seen_at is None or row.last_seen_at < now:
            row.last_seen_at = now


def touch(issue, now=None):
    """A next phase (issue_lifecycle.set_phase): new contributions for the
    others. Step 1q2 (B): never a moment in the future (a planned start), and
    whoever moved the phase (the organiser on the event page) does not get a
    dot for their own step."""
    moment = datetime.utcnow()
    issue.last_activity_at = min(now, moment) if now is not None else moment
    actor = _actor_id()
    if actor is not None and issue.id is not None and enabled():
        _bump_read(db.session, actor, issue.id, moment)


def _before_flush(session, _context, _instances):
    """A new post in the conversation of an issue (a fact, a contribution, a
    reaction) or a new proposal: the issue's last activity is now, and the
    author's own visit moves along (your own contribution is not new to you)."""
    from app.models import Issue, IssueProposal, Post
    found = []
    for obj in list(session.new):
        # Step 1q2 (B): a post without an author (the background figures of
        # the AI, right after an issue starts) is nothing someone else did.
        if isinstance(obj, Post) and not obj.is_op and obj.thread_id is not None and obj.user_id is not None:
            found.append(('thread', obj.thread_id, obj.user_id))
        elif isinstance(obj, IssueProposal) and obj.issue_id is not None:
            found.append(('issue', obj.issue_id, obj.created_by_id))
    if not found:
        return
    now = datetime.utcnow()
    with session.no_autoflush:
        for kind, key, author_id in found:
            issue = (session.get(Issue, key) if kind == 'issue'
                     else session.query(Issue).filter(Issue.thread_id == key).first())
            if issue is None:
                continue
            issue.last_activity_at = now
            if author_id is None or not enabled():
                continue
            _bump_read(session, author_id, issue.id, now)


def backfill_activity():
    """Migration (additive, idempotent): an issue without a last activity gets
    the latest existing moment: its start, its phase change, its latest post or
    proposal."""
    from sqlalchemy import text
    with db.engine.connect() as conn:
        conn.execute(text(
            "UPDATE issues SET last_activity_at = (SELECT MAX(m) FROM ("
            " SELECT issues.created_at AS m"
            " UNION ALL SELECT issues.phase_started_at"
            " UNION ALL SELECT MAX(posts.created_at) FROM posts WHERE posts.thread_id = issues.thread_id"
            " UNION ALL SELECT MAX(issue_proposals.created_at) FROM issue_proposals"
            "  WHERE issue_proposals.issue_id = issues.id) AS moments)"
            " WHERE last_activity_at IS NULL"))
        conn.commit()


def _register():
    sa_event.listen(db.session, 'before_flush', _before_flush)


_register()
