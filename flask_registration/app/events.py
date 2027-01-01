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
from datetime import datetime, timedelta, timezone as _utc_tz
from functools import lru_cache
from zoneinfo import ZoneInfo

from flask import current_app

from app import db
from app import tenants
from app.phases import ALL as phases_all, FINAL

log = logging.getLogger(__name__)
log.setLevel(logging.INFO)

# K2: 8 characters without the ones that look alike (no 0, O, 1, I, L).
CODE_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"
CODE_LENGTH = 8
NAME_MAX = 200
# The phases in which voting has begun (K7: the setting is then locked).
_VOTING_BEGUN = ('stemmen', 'samenvatten', 'eindstemming', 'vervolg')
_PHASES_ALL = phases_all
# Step 1j (K19): the voting rules of the event, copied to each of its issues.
RULE_FIELDS = ('support_threshold', 'proposal_threshold_pct', 'show_interim', 'final_vote')
# Step 1r (K27): what happens to the issues after the event, chosen beforehand.
AFTER_END = ('public', 'private', 'later')



def _site_names():
    """The short name of the platform for a text (short)."""
    return {'short': tenants.setting('SITE_SHORT_NAME')}

def enabled(app=None):
    return bool(tenants.setting('EVENTS', app))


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
        phase_set=issue.phase_set,   # step 3b (E)
        # Step 1j (K19): the event has the rules and the phase of its issue.
        phase=issue.phase if issue.phase in _PHASES_ALL else 'feiten',
        **{field: getattr(issue, field) for field in RULE_FIELDS if getattr(issue, field) is not None},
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
    from app.models import Issue
    event_ids = {i for i in event_ids if i is not None}
    if not event_ids:
        return
    used = {i for (i,) in db.session.query(Issue.event_id).filter(Issue.event_id.in_(event_ids))}
    _remove(list(event_ids - used))


def _remove(event_ids):
    """The events themselves with their days, followers, translations and the
    notifications about them (event_key event:<id>:...). Their issues must be
    gone already. A bulk delete; does not commit."""
    from app import content_i18n
    from app.models import Event, EventDay, EventFollow, EventParticipant, Notification
    if not event_ids:
        return
    EventDay.query.filter(EventDay.event_id.in_(event_ids)).delete(synchronize_session=False)
    EventFollow.query.filter(EventFollow.event_id.in_(event_ids)).delete(synchronize_session=False)
    EventParticipant.query.filter(EventParticipant.event_id.in_(event_ids)).delete(synchronize_session=False)
    for event_id in event_ids:
        Notification.query.filter(Notification.event_key.like(f'event:{event_id}:%')) \
            .delete(synchronize_session=False)
    content_i18n.delete_for('events', event_ids)
    Event.query.filter(Event.id.in_(event_ids)).delete(synchronize_session=False)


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
    return _contributor(user) and has_right(user)


def has_right(user):
    """The right "May organise events" itself (moderators and admins have it anyway)."""
    return _active(user) and bool(user.can_moderate() or user.is_admin or user.can_organise_events)


def can_manage(event, user):
    """The organiser, with moderators as the fallback. A former account
    manages nothing."""
    if event is None or not _active(user):
        return False
    return event.created_by_id == user.id or user.can_moderate()


def organiser_moderates(user, issue):
    """Step 1q (F, K26): the organiser moderates the content of their own event:
    True when the issue belongs to an event, the user is its organiser, active
    and not suspended, and the event is not public (shared_at empty) and not
    archived. After "Make public" only the moderators of the site decide (K21)."""
    if (not enabled() or issue is None or issue.event_id is None or not _active(user)
            or getattr(user, 'is_suspended', False)):
        return False
    event = issue.event
    return (event is not None and event.created_by_id is not None and event.created_by_id == user.id
            and event.shared_at is None and event.archived_at is None)


def can_delete(event, user, senior_setting=None):
    """Events step 1m (K21): the organiser until the event is made public;
    after that an admin, and a senior moderator when the setting "senior
    moderator may also delete issues" is on (senior_setting: that setting,
    read once for a list). An archived event: only an admin. A moderator
    without senior: never."""
    from app import issues
    if event is None or not _active(user) or getattr(user, 'is_suspended', False):
        return False
    if user.is_admin:
        return True
    if event.archived_at is not None:
        return False
    if event.created_by_id == user.id and event.shared_at is None:
        return True
    if user.is_senior_moderator:
        if senior_setting is None:
            senior_setting = issues.delete_setting('delete.senior_can_delete_issues')
        return bool(senior_setting)
    return False


def delete_role(event, user):
    """Which right the deleting uses, for the label: 'organiser', 'admin' or 'senior'."""
    if event.created_by_id == user.id and event.shared_at is None and event.archived_at is None:
        return 'organiser'
    return 'admin' if user.is_admin else 'senior'


def delete_counts(event):
    """What delete(event) removes, for the confirmation: [(key, count)] in
    display order, in a fixed number of queries. Read-only."""
    from app.models import (FACT_KIND, EventParticipant, Issue, IssueProposal, IssueProposalVote, Post)
    rows = db.session.query(Issue.id, Issue.thread_id).filter(Issue.event_id == event.id).all()
    issue_ids = [i for i, _t in rows]
    thread_ids = [t for _i, t in rows if t is not None]
    proposals = votes = facts = messages = 0
    if issue_ids:
        proposals = db.session.query(db.func.count(IssueProposal.id)) \
            .filter(IssueProposal.issue_id.in_(issue_ids)).scalar()
        votes = db.session.query(db.func.count(IssueProposalVote.id)) \
            .join(IssueProposal, IssueProposalVote.proposal_id == IssueProposal.id) \
            .filter(IssueProposal.issue_id.in_(issue_ids)).scalar()
    if thread_ids:
        is_fact = db.case((Post.kind == FACT_KIND, 1), else_=0)
        total, facts = db.session.query(db.func.count(Post.id), db.func.coalesce(db.func.sum(is_fact), 0)) \
            .filter(Post.thread_id.in_(thread_ids)).one()
        messages = total - facts
    # Step 1o3: the participants (the organiser counts too) instead of the followers.
    participants = db.session.query(db.func.count(EventParticipant.id)) \
        .filter(EventParticipant.event_id == event.id).scalar()
    return [('issues', len(issue_ids)), ('proposals', proposals), ('facts', facts), ('messages', messages),
            ('votes', votes), ('participants', participants)]


def delete(event, user):
    """Events step 1m (K21): delete the event with all its issues and
    everything attached to them (issues.purge for each, so it never differs
    from deleting one issue), then the event with its days, followers,
    translations and notifications. One transaction: commits once at the
    end, after the log row (which stays, without the content)."""
    from app import issues
    from app.models import Issue
    event_id, name = event.id, event.name
    issue_ids = [i for (i,) in db.session.query(Issue.id).filter(Issue.event_id == event_id)]
    for issue_id in issue_ids:
        issues.purge(db.session.get(Issue, issue_id), commit=False)
    _remove([event_id])
    issues.log_action(user, 'delete_event', 'event', event_id, name, amount=len(issue_ids))
    db.session.commit()
    return len(issue_ids)


def deleted_log(limit=10):
    """The latest deleted events (the log rows), newest first."""
    from app.models import ModerationAction
    return (ModerationAction.query.filter_by(action='delete_event')
            .order_by(ModerationAction.created_at.desc(), ModerationAction.id.desc()).limit(limit).all())


def can_add_issue(event, user):
    """Who may add an issue to the event: whoever manages it, or, with
    "Participants may add issues" on, anyone who may contribute. Nobody for
    an archived event, and nobody once the event has ended (step 1o). Step
    1o3: before the first day only whoever manages it (they prepare the
    issues); participants only read."""
    if event is None or event.archived_at is not None or has_ended(event):
        return False
    if can_manage(event, user):
        return True
    return bool(event.open_for_issues) and _contributor(user) and not has_not_begun(event)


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
               'everyone_votes') + RULE_FIELDS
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
    if manual_close():
        values.pop('online_between')   # K28: not in the form; the stored value stays as it was
    values['open_for_issues'] = form.get('open_for_issues') == '1'
    from app import phases as _phases
    # Step 3b (E): without voting there is nothing to allow everyone; the summary only with its phase.
    values['everyone_votes'] = form.get('everyone_votes') == '1' and _phases.brand_has('stemmen')
    # Step 1j (K19): the voting rules of the event, with the bounds of the issue form.
    values['support_threshold'] = issues._int(form.get('support_threshold'), issues.SUPPORT_MIN,
                                              issues.SUPPORT_MAX, 5)
    if values['support_threshold'] is None:
        errors['support_threshold'] = 'invalid'
    values['proposal_threshold_pct'] = issues._int(form.get('proposal_threshold_pct'), issues.THRESHOLD_MIN,
                                                   issues.THRESHOLD_MAX, 50)
    if values['proposal_threshold_pct'] is None:
        errors['proposal_threshold_pct'] = 'invalid'
    values['show_interim'] = form.get('show_interim') == '1'
    values['final_vote'] = form.get('final_vote') == '1' and _phases.brand_has('samenvatten')
    # Step 1r (K27): a form without the choice (an old page) leaves it as it is.
    after = form.get('after_end')
    if after in AFTER_END:
        values['after_end'] = after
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
    values['after_end'] = values.get('after_end') or 'later'
    from app import phases as _phases
    values.setdefault('phase_set', _phases.encode(_phases.of_brand()))   # step 3b (E)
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
    # Step 1r (K27): the choice "After the event" only as after_end_allowed says,
    # judged on the stored days (before this save changes them).
    after = values.pop('after_end', None)
    if after is not None and after != event.after_end and after_end_allowed(event, after):
        event.after_end = after
    if votes_locked(event):
        values.pop('everyone_votes', None)
        for field in RULE_FIELDS:   # step 1j (K19): the rules are fixed too
            values.pop(field, None)
    changed = [field for field in ('name', 'note') if field in values and values[field] != getattr(event, field)]
    for key, value in values.items():
        setattr(event, key, value)
    if not votes_locked(event):
        sync_rules(event)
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

# Step 1d kept the opened events in the session (event_access); step 1j
# (K20) keeps them in a signed, functional cookie for 90 days, so Your events
# and the access of K2b survive a new session. Nothing is stored on the
# server. The old session key is still read (and folded into the cookie).
ACCESS_KEY = 'event_access'
COOKIE = 'guf_events'
REMEMBER_DAYS = 90
REMEMBER_MAX = 50
_REMEMBERED = 'guf.remembered_events'
_PENDING = '_guf_events_cookie'


def _serializer():
    from itsdangerous import URLSafeTimedSerializer
    return URLSafeTimedSerializer(tenants.secret(), salt='guf-events')


def pack(ids):
    """The value of the cookie for these event ids (signed, with a time)."""
    return _serializer().dumps([int(i) for i in ids][-REMEMBER_MAX:])


def unpack(value):
    """The event ids in a cookie value; [] for a value that is not ours, changed or older than 90 days."""
    if not value:
        return []
    try:
        ids = _serializer().loads(value, max_age=REMEMBER_DAYS * 86400)
    except Exception:   # a bad or expired signature: nothing remembered
        return []
    if not isinstance(ids, list):
        return []
    return [i for i in ids if isinstance(i, int)][-REMEMBER_MAX:]


def remembered_ids():
    """The events opened via their link or code in this browser (the cookie,
    and the session key of before step 1j), newest last. Once per request."""
    from flask import has_request_context, request, session
    if not has_request_context():
        return []
    if _REMEMBERED not in request.environ:
        ids = unpack(request.cookies.get(COOKIE))
        ids += [i for i in (session.get(ACCESS_KEY) or []) if isinstance(i, int) and i not in ids]
        request.environ[_REMEMBERED] = ids[-REMEMBER_MAX:]
    return request.environ[_REMEMBERED]


def grant(event):
    """Opening /<code> remembers the event in this browser (K2b, K20): at
    most REMEMBER_MAX events, the oldest drop off. The cookie is written
    after the request (write_cookie)."""
    from flask import g, request
    ids = [i for i in remembered_ids() if i != event.id] + [event.id]
    ids = ids[-REMEMBER_MAX:]
    request.environ[_REMEMBERED] = ids
    setattr(g, _PENDING, ids)


def write_cookie(response):
    """after_request: the cookie of grant(), 90 days, HttpOnly, SameSite=Lax,
    Secure in production; the old session key goes."""
    from flask import g, session
    ids = g.pop(_PENDING, None)
    if ids is None:
        return response
    response.set_cookie(COOKIE, pack(ids), max_age=REMEMBER_DAYS * 86400, path='/', samesite='Lax',
                        secure=bool(current_app.config.get('LANG_COOKIE_SECURE')), httponly=True)
    session.pop(ACCESS_KEY, None)
    return response


def has_access(event):
    return event.id in remembered_ids()


def is_shared(event):
    return event is not None and event.shared_at is not None


def can_view(issue, user):
    """K2b: may this reader open the issue (or anything under it)? Yes without
    an event, for a shared event, or with EVENTS off. Otherwise: the link of
    the event was opened in this session, or the reader took part in or
    follows the issue, or manages the event."""
    if issue is None or issue.event_id is None or not enabled():
        return True
    event = issue.event
    if event is None or is_shared(event):
        return True
    if has_access(event) or can_manage(event, user):
        return True
    if not _active(user):
        return False
    # Step 1o3: a participant of the event too.
    if is_participant(event, user):
        return True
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
    not shared. Step 1o3: such a page belongs to its event in the menu (no bar
    any more). The event is loaded with its days in one query (the only extra
    query of an issue page)."""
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
        mark_event_context(issue.event)


def mark_noindex():
    """meta robots noindex on this response (base.html), per request."""
    from flask import request
    request.environ['guf.noindex'] = True


def noindex(issue):
    """Pages of an issue of an event that is not shared stay out of search engines."""
    return enabled() and issue is not None and issue.event_id is not None and not is_shared(issue.event)


def listed_filter(query):
    """The one filter for every public list of issues (K10): no issues of an
    event that is not shared, or archived. Only with EVENTS on. Step 1o3:
    for everyone, also for its participants (K22 is gone); those issues are
    listed on the event page only."""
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


# ── K28 (EVENT_MANUAL_CLOSE): the organiser closes the event by hand ─────

# In app_settings, per brand: the moment of the transition (seconds since
# 1970, UTC). Its presence is what turns the switch on: until the migration
# ran, every event keeps the days of before (no gap where an ended event is
# open again).
MANUAL_CLOSE_KEY = 'events_k28_manual_close'
_MANUAL_CACHE = 'guf_events_manual_close'


def _transition_moment():
    """The moment of the transition of this brand, or None (once per request)."""
    from flask import g, has_app_context
    from app.models import AppSetting
    if has_app_context() and _MANUAL_CACHE in g:
        return g.get(_MANUAL_CACHE)
    row = db.session.get(AppSetting, MANUAL_CLOSE_KEY)
    moment = datetime.utcfromtimestamp(row.value) if row is not None else None
    if has_app_context():
        setattr(g, _MANUAL_CACHE, moment)
    return moment


def manual_close():
    """K28: is closing by hand on for this brand (the switch, and the
    transition done)? Off: the days decide, as before."""
    if not tenants.setting('EVENT_MANUAL_CLOSE'):
        return False
    return _transition_moment() is not None


def before_transition(moment):
    """Was `moment` before the transition of this brand (a summary vote that
    keeps its own end date)? False without a transition."""
    done = _transition_moment()
    return done is not None and moment is not None and moment < done


def migrate_manual_close(now=None):
    """K28, once per brand and only with EVENT_MANUAL_CLOSE on: every event
    whose last day is over is closed at the end of that day; a planned or
    running event stays open (until its organiser closes it). A running
    summary vote keeps its own end date (no vote_stopped_at). Remembered in
    app_settings, so a second run, or an event that ends after it, changes
    nothing. Returns the number closed, or None when it did not run."""
    from flask import g, has_app_context
    from sqlalchemy.orm import selectinload
    from app.models import AppSetting, Event
    if not tenants.setting('EVENT_MANUAL_CLOSE'):
        return None
    if db.session.get(AppSetting, MANUAL_CLOSE_KEY) is not None:
        return None
    now = (now or datetime.utcnow()).replace(microsecond=0)
    closed = 0
    for event in Event.query.options(selectinload(Event.days)).filter(Event.closed_at.is_(None)).all():
        end = last_end(event)
        if end is not None and end < now:
            event.closed_at = end
            closed += 1
    db.session.add(AppSetting(key=MANUAL_CLOSE_KEY, value=int(now.replace(tzinfo=_utc_tz.utc).timestamp())))
    db.session.commit()
    if has_app_context():
        g.pop(_MANUAL_CACHE, None)
    return closed


def _vote_running(issue, now):
    """Is a vote running on this issue now: the phase Voting, or the vote on
    its summary proposal (the phase Summarising with that proposal made)."""
    from app import issue_proposals as ip
    if issue.phase == 'stemmen':
        return not ip.vote_stopped(issue)
    if issue.phase == 'samenvatten':
        final = ip.final_proposal(issue)
        return final is not None and ip.voting_open(final, now=now)
    if issue.phase == FINAL:
        # Also with the summary proposal hidden since: the stop then counts when it comes back.
        return not ip.vote_stopped(issue)
    return False


def closing_stops_vote(event, now=None):
    """Does closing the event now stop a vote (for the confirmation)?"""
    now = now or datetime.utcnow()
    return any(_movable(i) and _vote_running(i, now) for i in event.issues)


def can_close(event, user, now=None):
    """K28: "Close event": whoever manages it, not archived, open, from the
    start of the first day."""
    return (manual_close() and event is not None and event.archived_at is None and event.closed_at is None
            and can_manage(event, user) and not has_not_begun(event, now))


def can_reopen(event, user):
    """K28: "Open again": whoever manages it, closed, not archived, never once public."""
    return (manual_close() and event is not None and event.archived_at is None and event.closed_at is not None
            and event.shared_at is None and can_manage(event, user))


def close(event, user, now=None):
    """Close the event: no more contributions, new issues or next phase. A
    running vote stops (vote_stopped_at): the result is fixed, also after
    opening again; in the phase Voting "Who voted" is frozen now (once).
    Logged. Returns False when user may not (a second click). Does not commit."""
    from app import participants
    if not can_close(event, user, now):
        return False
    now = now or datetime.utcnow()
    for issue in event.issues:
        if _movable(issue) and _vote_running(issue, now):
            issue.vote_stopped_at = now
            if issue.phase == 'stemmen':
                participants.freeze_for_issue(issue, now=now)
    event.closed_at = now
    _log(event, user, 'event_close')
    return True


def reopen(event, user):
    """Open the event again, in the same phase; a stopped vote stays stopped.
    Returns False when user may not. Does not commit."""
    if not can_reopen(event, user):
        return False
    event.closed_at = None
    _log(event, user, 'event_reopen')
    return True


def is_closed(event):
    """K28: closed by hand (only with the switch on)."""
    return event is not None and event.closed_at is not None and manual_close()


def end_moment(event):
    """When the event ended: with K28 the moment it was closed (None while
    open), otherwise the end of its last day (None without days)."""
    if manual_close():
        return event.closed_at
    return last_end(event)


def open_now(event, now=None):
    """Is the platform open for contributions to this event now: during a
    day, between the first and the last day when that is on; without days always.
    K28: from the start of the first day until it is closed."""
    now = now or datetime.utcnow()
    days = list(event.days)
    if manual_close():
        return event.closed_at is None and (not days or now >= days[0].starts_at)
    if not days:
        return True
    if event.online_between and days[0].starts_at <= now <= days[-1].ends_at:
        return True
    return any(day.starts_at <= now <= day.ends_at for day in days)


def first_start(event):
    return event.days[0].starts_at if event.days else None


def last_end(event):
    return max(day.ends_at for day in event.days) if event.days else None


def has_not_begun(event, now=None):
    """Step 1o3: is the first day of the event still to come? Without days never."""
    start = first_start(event) if event is not None and event.days else None
    return start is not None and (now or datetime.utcnow()) < start


def has_ended(event, now=None):
    """Step 1o: is the last day of the event over? The days are stored in
    UTC, so this is the end in the time zone of the event. Without days
    never. K28: it is closed."""
    if event is not None and manual_close():
        return event.closed_at is not None
    end = last_end(event) if event is not None else None
    return end is not None and (now or datetime.utcnow()) > end


def state(event, issues=None, now=None):
    """'planned', 'running' or 'finished' (derived, never stored). Planned:
    the first day has not begun. Finished: the last day is over, or without
    days every issue is finished. Otherwise running."""
    from app import issues as issues_mod
    now = now or datetime.utcnow()
    if manual_close():
        # K28: planned before the first day, finished once closed.
        if event.closed_at is not None:
            return 'finished'
        if event.days and now < first_start(event):
            return 'planned'
        if event.days:
            return 'running'
    elif event.days:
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
    dismissed, the last day over. Step 1r (K27): never when the organiser chose
    "Only for participants" beforehand."""
    now = now or datetime.utcnow()
    return (can_share(event, user) and event.shared_at is None and event.share_dismissed_at is None
            and event.after_end != 'private' and has_ended(event, now) and bool(event.days or manual_close()))


def may_be_shared(event):
    """Step 1r (K27): "Make public" is refused when the organiser promised
    "Only for participants" beforehand."""
    return event is not None and event.after_end != 'private'


def after_end_open(event, now=None):
    """Step 1r (K27): every choice of "After the event" may still change: a new
    event, or the first day has not begun (in UTC, so in the time zone of the
    event). Not once the event is public."""
    if event is None:
        return True
    return event.shared_at is None and has_not_begun(event, now)


def after_end_allowed(event, value, now=None):
    """May the choice become `value`? Before the start every choice; after it
    only "Only for participants" (whoever may open the settings: the organiser
    or a moderator). Never once the event is public."""
    if value not in AFTER_END:
        return False
    if event is None:
        return True
    if event.shared_at is not None:
        return False
    return after_end_open(event, now) or value == 'private' or value == event.after_end


def after_end_label(event):
    """Step 1r (K27): the choice small after the organiser on the event page;
    None once the event is public."""
    from flask_babel import gettext
    if event is None or event.shared_at is not None:
        return None
    if event.after_end == 'public':
        # TRANSLATORS: small state on the event page after "Organiser: <name>": the issues become public after the event.
        return gettext('Public after the event')
    if event.after_end == 'private':
        # TRANSLATORS: small state on the event page, and a choice in the event form: the issues stay only for the participants.
        return gettext('Only for participants')
    # TRANSLATORS: small state on the event page: the organiser decides after the event whether the issues become public.
    return gettext('Possibly public after the event')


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
    """Where, short, in the reader's language: the location and "and online"
    (no comma before it, step 1n) for hybrid, "online" for online. The location itself is not translated."""
    from flask_babel import gettext
    if event.format == 'online':
        # TRANSLATORS: where an online event takes place, in a short label ("Event · 9 Jan 2027 14:00 · online").
        return gettext('online')
    if event.format == 'hybrid':
        # TRANSLATORS: where a hybrid event takes place: the location, then "and online", without a comma before "and" ("Forum, Groningen and online"; a comma inside the location stays).
        return gettext('%(place)s and online', place=event.location or '')
    return event.location or ''


def place(event):
    """Step 1o3 (K24): the place on its own line: the location (it may be
    long, with an address), with "and online" for hybrid, or "Online"."""
    from flask_babel import gettext
    if event.format == 'online':
        return gettext('Online')
    return where(event)


def issue_rows(issues_list):
    """[(issue, proposals, participants)] for a list of issues, in a fixed
    number of queries (as issues.overview)."""
    from app import issues
    return issues.with_counts(issues_list)


def your_events(user, now=None):
    """Step 1o3 (docs/events.md K24): the list on /events. Logged in: the
    events you organise or take part in; without an account: the events
    opened in this browser (the cookie of K20). Not archived. Returns
    [(event, organiser, state, n_issues)], upcoming first, in a fixed number
    of queries."""
    from sqlalchemy.orm import selectinload
    from app.models import Event, EventParticipant
    if _active(user):
        joined = db.session.query(EventParticipant.event_id).filter(EventParticipant.user_id == user.id)
        which = db.or_(Event.created_by_id == user.id, Event.id.in_(joined))
    else:
        seen = remembered_ids()
        if not seen:
            return []
        which = Event.id.in_(seen)
    found = Event.query.options(selectinload(Event.days), selectinload(Event.issues)) \
        .filter(which, Event.archived_at.is_(None)).all()
    from app import content_i18n
    content_i18n.preload(found, 'name')
    uid = user.id if _active(user) else None
    out = [(event, event.created_by_id == uid, state(event, now=now), len(event.issues)) for event in found]
    out.sort(key=lambda row: (row[2] == 'finished', first_start(row[0]) is None,
                              first_start(row[0]) or datetime.max, -row[0].id))
    return out


def dates_short(event, lang=None):
    """Step 1o3 (K24): the first line on /events: one day "12 Dec 2026, 19:00
    to 22:00", more days only the dates "9 to 10 Jan 2027", in the time zone
    of the event; None without days."""
    from flask_babel import gettext
    from app.i18n import format_date, format_datetime
    days = list(event.days)
    if not days:
        return None
    first, last = to_event_time(event, days[0].starts_at), to_event_time(event, days[-1].ends_at)
    if len(days) == 1:
        # TRANSLATORS: one day of an event on /events: "12 Dec 2026, 19:00 to 22:00".
        return gettext('%(day)s, %(start)s to %(end)s', day=format_date(first, 'd MMM y'),
                       start=format_datetime(first, 'HH:mm'), end=format_datetime(last, 'HH:mm'))
    if first.year != last.year:
        start = format_date(first, 'd MMM y')
    elif first.month != last.month:
        start = format_date(first, 'd MMM')
    else:
        start = format_date(first, 'd')
    # TRANSLATORS: the days of an event of more days on /events: "9 to 10 Jan 2027".
    return gettext('%(first)s to %(last)s', first=start, last=format_date(last, 'd MMM y'))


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


# ── Step 1o3: the event of this page, for the menu (no bar, K9 is gone) ──

_CONTEXT = 'guf.event_context'


def mark_event_context(event):
    """An issue page of an event that is not public belongs to that event:
    the menu item for events is active there, not Have your say."""
    from flask import has_request_context, request
    if has_request_context() and event is not None:
        request.environ[_CONTEXT] = event


def page_event():
    """The event this page belongs to (its event page or a page of one of its
    issues), or None."""
    from flask import has_request_context, request
    if not has_request_context():
        return None
    return request.environ.get(_CONTEXT)


def inside(issue):
    """An issue of an event that is not shared, with EVENTS on: the link back
    goes to the event, not to Have your say."""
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


# ── Step 1g: the right to organise events (K14; the request flow went in step 1o3) ──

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
    """An account that is deleted: its old requests go (with the notifications
    that point at them); requests it decided keep no name. The request flow
    went in step 1o3, the table stays until step 1p. Does not commit."""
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


# Step 1o6 (T12): the time zone of the platform (issues.LOCAL_TZ), for a clock time outside an event.
PLATFORM_TIMEZONE = 'Europe/Amsterdam'


def tz_next_id():
    """Step 1o6: a new id for a time zone icon, unique on the page (one counter per request)."""
    from flask import g
    g.tz_icons = getattr(g, 'tz_icons', 0) + 1
    return f'tzi{g.tz_icons}'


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
    from babel.core import get_global
    from app.sources import countries
    territories = get_global('zone_territories')
    out = []
    for name in _zone_names():
        city = timezone_city(name, lang)
        iso2 = territories.get(name)
        country = countries.display_name(iso2, lang) if iso2 and len(iso2) == 2 else None
        label = f'{country} ({city})' if country else city
        out.append((countries.sort_key(country or city, lang, iso2 if country else None),
                    countries.sort_key(city, lang), name, label))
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
    # TRANSLATORS: after the times of an event, in brackets: the time zone, named by its city ("19:00 to 22:00 (time in Amsterdam)"). fr: %(city)s brings its own "de" or "d'" (i18n.fr_of), so write "heure %(city)s".
    lang = lang or i18n.current()
    return gettext('time in %(city)s', city=i18n.fr_of(timezone_city(event.timezone or DEFAULT_TIMEZONE, lang), lang))


def _day_line(event, day, lang, zone=True):
    """One day; with zone "(time in <city>)" after it (the invitation, T12); without it
    the page shows the time zone as an icon."""
    from flask_babel import gettext
    from app.i18n import format_datetime
    start = format_datetime(to_event_time(event, day.starts_at), 'EEEE d MMMM y, HH:mm')
    end = format_datetime(to_event_time(event, day.ends_at), 'HH:mm')
    line = f"{start[:1].upper()}{start[1:]} {gettext('to')} {end}"
    return f"{line} ({time_in(event, lang)})" if zone else line


def city(event, lang=None):
    """Step 1o3 (T12): the city of the event's time zone in the reader's language, for the time zone icon."""
    from app import i18n
    return timezone_city(event.timezone or DEFAULT_TIMEZONE, lang or i18n.current())


def when_lines(event, lang=None, zone=True):
    """Per day "Saturday 12 December 2026, 19:00 to 22:00 (time in
    Amsterdam)", in the time zone of the event (K16); without zone the part
    in brackets goes (the page shows the icon, step 1o3)."""
    return [_day_line(event, day, lang, zone) for day in event.days]


def when_short(event, lang=None):
    """The first day, short, for labels and lists: "12 Dec 2026 19:00" in the
    time zone of the event (step 1o6, T12: the template puts the time zone
    icon after it, not the zone in words); None without days."""
    from app.i18n import format_datetime
    if not event.days:
        return None
    return format_datetime(to_event_time(event, event.days[0].starts_at), 'd MMM y HH:mm')


def local_days(event):
    """For "At yours" (K16): [(start, end)] in UTC, ISO with a Z, for the script."""
    return [(d.starts_at.strftime('%Y-%m-%dT%H:%M:%SZ'), d.ends_at.strftime('%Y-%m-%dT%H:%M:%SZ'))
            for d in event.days]


def invitation_text(event, lang=None, link=None):
    """The invitation (K17): plain text in the language of the page, to paste
    into an invitation of Teams or Zoom, a mail or an app."""
    from flask import url_for
    from flask_babel import gettext
    from app import content_i18n, i18n
    lang = lang or i18n.current()
    link = link or tenants.external_url('events.page', code=event.code, _scheme='https')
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
    # Step 1r (K27): what happens after the event, one line (none for "Only for participants").
    if event.after_end == 'public' and event.shared_at is None:
        # TRANSLATORS: line in the invitation text when the organiser chose "Make public" for after the event. %(short)s is the short name of the platform; it may be followed by "forum" or "Forum".
        lines += [gettext('After the event the issues become public in the %(short)s forum.', **_site_names()), '']
    elif event.after_end == 'later' and event.shared_at is None:
        # TRANSLATORS: line in the invitation text when the organiser decides after the event. %(short)s is the short name of the platform; it may be followed by "forum" or "Forum".
        lines += [gettext('After the event the organiser can make the issues public in the %(short)s forum.',
                          **_site_names()), '']
    # TRANSLATORS: in the invitation text, followed on the next line by the full link to the event.
    lines += [gettext('Join via this link:'), link, '']
    # TRANSLATORS: in the invitation text; %(code)s is the event code (step 1o3: no reference to a page).
    lines += [gettext('Event code: %(code)s', code=event.code), '']
    # TRANSLATORS: in the invitation text, for people without an account.
    lines += [gettext('No account yet? You create one via the link.'), '']
    if event.created_by:
        # TRANSLATORS: last line of the invitation text: who organises the event.
        lines.append(gettext('Organiser: %(name)s', name=event.created_by.public_name))
    return '\n'.join(lines).rstrip('\n')


# ── Step 1j: one set of rules and one phase per event (K19) ──────────────

def _voting_begun(issue):
    return bool(issue.is_closed) or issue.phase in _VOTING_BEGUN


def copy_rules(event, issue):
    """The voting rules of the event on one issue (the rest of the code reads them from the issue)."""
    for field in RULE_FIELDS:
        setattr(issue, field, getattr(event, field))
    if event.phase_set:
        issue.phase_set = event.phase_set   # step 3b (E): the phases of the event


def sync_rules(event):
    """The rules of the event on every issue of it whose voting has not begun
    (in the normal flow all of them: the rules are fixed from the first vote,
    K7). Does not commit."""
    for issue in event.issues:
        if not _voting_begun(issue):
            copy_rules(event, issue)


def current_phase(event):
    return event.phase if event.phase in event.phases else 'feiten'


def next_phase(event):
    """The phase after the event's, or None (the last one)."""
    phases = event.phases
    index = phases.index(current_phase(event))
    return phases[index + 1] if index + 1 < len(phases) else None


def _movable(issue):
    from app import issue_lifecycle
    return not issue.is_closed and issue.archived_at is None and not issue_lifecycle.is_wrapper(issue)


def start_issue(issue, event, now=None):
    """A new issue of the event: the rules of the event, and the phase the
    event is in now (via set_phase, so K7 and the notifications work).
    Does not commit."""
    from app import issue_lifecycle
    copy_rules(event, issue)
    phase = current_phase(event)
    if phase != issue.phase and phase in issue.phases:
        issue_lifecycle.set_phase(issue, phase, now or datetime.utcnow())


def can_step(event, user):
    """The button "All issues to <next phase>": whoever manages the event,
    not archived, with a next phase and at least one issue."""
    return (event is not None and event.archived_at is None and can_manage(event, user)
            and next_phase(event) is not None and bool(event.issues)
            and not (event.closed_at is not None and manual_close()))   # K28: not while closed


def without_summary(event):
    """How many issues go to the follow-up instead of the final vote: no visible summary proposal."""
    from app import issue_proposals as ip
    ids = [i.id for i in event.issues if not i.is_closed and i.archived_at is None and i.has_final_phase
           and i.phase != 'vervolg']
    return len(ids) - len(ip.with_summary(ids))


def step_forward(event, user, now=None):
    """All issues of the event to the next phase at once (K19): the event's
    phase, and set_phase for every issue that is not closed, archived or an
    old wrapped proposal. Logged; the followers of the event get a
    notification. An issue without a visible summary proposal goes on to the
    follow-up at the step to the final vote, and stays there at the next step.
    Returns the new phase, or None when user may not. Does not
    commit (the caller commits once: one transaction)."""
    from app import issue_lifecycle
    if not can_step(event, user):
        return None
    now = now or datetime.utcnow()
    new = next_phase(event)
    event.phase = new
    for issue in event.issues:
        if _movable(issue) and new in issue.phases and not (issue.phase == new == 'vervolg'):
            issue_lifecycle.set_phase(issue, new, now)
    _log(event, user, 'event_next_phase')
    notify_phase(event, new, now, actor_id=user.id)
    return new


def migrate_rules(now=None):
    """Idempotent, at the start: every event without a phase (made before
    step 1j) takes the rules and the phase of its first issue (lowest
    event_position), else the defaults; then the rules go to its issues and
    its open issues move to the phase of the event. An issue whose voting has
    begun keeps its rules and its phase, so no result changes. Commits;
    returns the number of events."""
    from app.models import Event
    now = now or datetime.utcnow()
    todo = Event.query.filter(Event.phase.is_(None)).order_by(Event.id).all()
    for event in todo:
        rows = _ordered(event)
        first = rows[0] if rows else None
        if first is not None:
            for field in RULE_FIELDS:
                value = getattr(first, field)
                if value is not None:
                    setattr(event, field, value)
            event.phase = first.phase if first.phase in event.phases else 'feiten'
        else:
            event.phase = 'feiten'
        sync_rules(event)
        from app import issue_lifecycle
        for issue in rows:
            if (_movable(issue) and not _voting_begun(issue) and issue.phase != event.phase
                    and event.phase in issue.phases):
                issue_lifecycle.set_phase(issue, event.phase, now)
    if todo:
        db.session.commit()
    return len(todo)


# ── Step 1o5 (T13): the state of the event, small under the title of an issue ──

class State(str):
    """Step 1o6: a state after the maker, as its text, with the name of the
    time zone of the clock time in it (`zone`, None without a time) for the
    time zone icon (T12), and a sentence after the icon (`after`, the event
    page between two days)."""

    def __new__(cls, text, zone=None, after=None):
        state = str.__new__(cls, text)
        state.zone, state.after = zone, after
        return state

    @property
    def text(self):
        return str(self)


@lru_cache(maxsize=32)
def _date_pattern(kind, lang):
    """Step 1o6: Babel's own date pattern of the language without the year:
    'full' gives a weekday and a date ("Freitag, 15. Januar", "Friday
    15 January", "vrijdag 15 januari"), 'long' a date ("15. Januar")."""
    import re
    from babel.dates import get_date_format
    pattern = get_date_format(kind, locale=lang).pattern
    if lang == 'en_GB':
        pattern = pattern.replace('EEEE, ', 'EEEE ')   # step 1o8 (B): "Friday 15 January", no comma
    return re.sub(r"(?:[\s,]|'[^']*')*\by+\b", '', pattern).strip(' ,')


def day_and_date(local):
    """A weekday and a date in the reader's language, as Babel writes it ("Freitag, 15. Januar")."""
    from flask_babel import get_locale
    from app.i18n import format_datetime
    return format_datetime(local, _date_pattern('full', str(get_locale())))


def date_only(local):
    """A date without the year in the reader's language ("15. Januar")."""
    from flask_babel import get_locale
    from app.i18n import format_datetime
    return format_datetime(local, _date_pattern('long', str(get_locale())))


def opens_from(local, zone):
    """Step 1o6: "Open from Friday 15 January at 19:00", for an event before its
    first day and an issue for everyone before its start (in `zone`)."""
    from flask_babel import gettext
    from app.i18n import format_datetime
    # TRANSLATORS: small, after the maker under the title of an issue before it opens; %(day)s such as "Friday 15 January", %(time)s a time (a globe icon follows it).
    return State(gettext('Open from %(day)s at %(time)s', day=day_and_date(local),
                         time=format_datetime(local, 'HH:mm')), zone)


def issue_state(event, now=None):
    """The state of the event after the maker under the title of one of its
    issues, in the reader's language and the time zone of the event (a State,
    with the zone when it has a clock time); None without days. During a day
    (or between days when the platform stays open): "Open until 16:00", with
    the day when it closes on another day. Between two days: "Open again on
    Saturday at 10:00" (the date when it is more than six days away). Before
    the first day: "Open from Saturday 12 December at 19:00". After the last
    day: "The event has ended"."""
    from flask_babel import gettext, pgettext
    from app.i18n import format_datetime
    if event is None or not event.days:
        if event is not None and event.closed_at is not None and manual_close():
            return State(gettext('The event has ended'))
        return None
    now = now or datetime.utcnow()
    days = list(event.days)
    here = to_event_time(event, now)
    zone = event.timezone or DEFAULT_TIMEZONE

    def day_of(local):
        if (local.date() - here.date()).days <= 6:
            return format_datetime(local, 'EEEE')
        return date_only(local)

    if manual_close():
        # K28: before the first day "Open from ...", then "Open" until it is closed.
        if event.closed_at is not None:
            # TRANSLATORS: small, after the maker under the title of an issue of an event, after its last day.
            return State(gettext('The event has ended'))
        if now < days[0].starts_at:
            return opens_from(to_event_time(event, days[0].starts_at), zone)
        # TRANSLATORS: small, after the maker under the title of an issue of an event that is open until its organiser closes it (EVENT_MANUAL_CLOSE).
        return State(pgettext('event state', 'Open'))
    if now < days[0].starts_at:
        return opens_from(to_event_time(event, days[0].starts_at), zone)
    if now > last_end(event):
        # TRANSLATORS: small, after the maker under the title of an issue of an event, after its last day.
        return State(gettext('The event has ended'))
    if open_now(event, now):
        current = next((d for d in days if d.starts_at <= now <= d.ends_at), None)
        closes = last_end(event) if event.online_between or current is None else current.ends_at
        until = to_event_time(event, closes)
        if until.date() == here.date():
            # TRANSLATORS: small, after the maker under the title of an issue of an event, while it is open; %(time)s the time it closes (a globe icon follows it).
            return State(gettext('Open until %(time)s', time=format_datetime(until, 'HH:mm')), zone)
        # TRANSLATORS: small, after the maker under the title of an issue of an event, while it is open until another day; %(day)s a weekday (or a date), %(time)s a time (a globe icon follows it).
        return State(gettext('Open until %(day)s at %(time)s', day=day_of(until),
                             time=format_datetime(until, 'HH:mm')), zone)
    coming = to_event_time(event, next(d for d in days if d.starts_at > now).starts_at)
    # TRANSLATORS: small, after the maker under the title of an issue of an event, between two days; %(day)s a weekday such as "Saturday" (or a date such as "12 December" when it is more than six days away), %(time)s a time (a globe icon follows it).
    return State(gettext('Open again on %(day)s at %(time)s', day=day_of(coming),
                         time=format_datetime(coming, 'HH:mm')), zone)


def cockpit_state(issue, now=None):
    """Step 1o6 (T13): the state after the maker under the title of an issue:
    "Archived" (not also "Closed"), "Closed", the state of its event, or for an
    issue for everyone before its start "Open from ..." in the time zone of
    the platform; None when there is nothing to say."""
    from flask_babel import gettext
    from app import issues as _issues
    if issue.is_archived:
        # TRANSLATORS: small, after the maker under the title of an archived issue or event.
        return State(gettext('Archived'))
    if issue.is_closed:
        # TRANSLATORS: small, after the maker under the title of a closed issue.
        return State(gettext('Closed'))
    if issue.event_id is not None and issue.event is not None:
        return issue_state(issue.event, now)
    now = now or datetime.utcnow()
    if issue.kind == 'online' and issue.starts_at is not None and now < issue.starts_at:
        return opens_from(_issues.to_local(issue.starts_at), PLATFORM_TIMEZONE)
    return None


# ── Step 1j: the line per state of the event (K20) ───────────────────────

def state_line(event, now=None):
    """Step 1o3 (F-3): the line under the explanation on the event page, in
    the reader's language and the time zone of the event (a State; step 1o6:
    with the zone when it has a clock time, for the icon); None without days.
    Before the first day, running, between two days (the next day), finished."""
    from flask_babel import gettext
    from app.i18n import format_datetime
    if manual_close() and event.closed_at is not None:
        # TRANSLATORS: on the event page after the last day of the event.
        return State(gettext('This event is over.'))
    if not event.days:
        return None
    now = now or datetime.utcnow()
    days = list(event.days)
    if manual_close():
        # K28: the event runs from the start of the first day until it is closed.
        if now < days[0].starts_at:
            return State(gettext('You can take part from the start of the event.'))
        return State(gettext('The event is running.'))
    if now < days[0].starts_at:
        # TRANSLATORS: on the event page before the first day; participants can only read until then.
        return State(gettext('You can take part from the start of the event.'))
    if now > last_end(event):
        # TRANSLATORS: on the event page after the last day of the event.
        return State(gettext('This event is over.'))
    if any(d.starts_at <= now <= d.ends_at for d in days):
        # TRANSLATORS: on the event page during a day of the event.
        return State(gettext('The event is running.'))
    coming = next(d for d in days if d.starts_at > now)
    when = to_event_time(event, coming.starts_at)
    # TRANSLATORS: on the event page between two days of the event; %(day)s is a day such as "Sunday 13 December", %(time)s a time. A globe icon for the time zone and a full stop follow.
    line = gettext('The event continues on %(day)s at %(time)s', day=day_and_date(when),
                   time=format_datetime(when, 'HH:mm'))
    # TRANSLATORS: on the event page between two days, when the platform stays open between the days.
    after = gettext('Until then you can continue online.') if event.online_between else None
    return State(line, event.timezone or DEFAULT_TIMEZONE, after)


# ── Step 1o3: taking part in an event (replaces following, K20) ───────────

def is_participant(event, user):
    """The organiser always; otherwise a row in event_participants."""
    from app.models import EventParticipant
    if event is None or not _active(user):
        return False
    if event.created_by_id == user.id:
        return True
    return db.session.query(EventParticipant.id).filter_by(event_id=event.id, user_id=user.id).first() is not None


def can_stop(event, user):
    """"Stop taking part": a participant who is not the organiser."""
    return event is not None and _active(user) and event.created_by_id != user.id and is_participant(event, user)


def _staff(user):
    """A moderator or an admin (also while suspended)."""
    return bool(getattr(user, 'is_admin', False) or getattr(user, 'is_moderator', False)
                or getattr(user, 'role', None) in ('moderator', 'senior_moderator'))


def join(event, user, by_code=False):
    """The user takes part from now on (opening the link, the QR code or the
    code). Nothing for a visitor without an account, the organiser, an
    archived event or someone who already takes part. Step 1o4 (K24): a
    moderator or admin takes part only by typing the event code on /events
    (by_code), not by opening a page of the event. Does not commit."""
    from app.models import EventParticipant
    if event is None or not _active(user) or event.created_by_id == user.id or event.archived_at is not None:
        return False
    if _staff(user) and not by_code:
        return False
    if is_participant(event, user):
        return False
    db.session.add(EventParticipant(event_id=event.id, user_id=user.id))
    return True


def stop(event, user):
    """"Stop taking part": the row goes (not for the organiser). Step 1o4:
    an old follow of step 1j goes too, else migrate_participants would make
    it a participation again at the next start. Does not commit."""
    from app.models import EventFollow, EventParticipant
    if not can_stop(event, user):
        return False
    EventParticipant.query.filter_by(event_id=event.id, user_id=user.id).delete(synchronize_session=False)
    EventFollow.query.filter_by(event_id=event.id, user_id=user.id).delete(synchronize_session=False)
    return True


def join_remembered(user):
    """At login: the events opened in this browser without an account (the
    cookie of K20) become participations. Does not commit."""
    from app.models import Event
    ids = remembered_ids()
    if not enabled() or not ids or not _active(user):
        return 0
    found = Event.query.filter(Event.id.in_(ids), Event.archived_at.is_(None)).all()
    return sum(1 for event in found if join(event, user))


def delete_participations_for(user_id):
    """An account that is deleted takes part in no event any more (also the
    old follows of step 1j). Does not commit."""
    from app.models import EventFollow, EventParticipant
    EventParticipant.query.filter_by(user_id=user_id).delete(synchronize_session=False)
    EventFollow.query.filter_by(user_id=user_id).delete(synchronize_session=False)


def participants(event):
    """Everyone who takes part: the organiser and the rows, for the notifications."""
    from app.models import EventParticipant, User
    found = (User.query.join(EventParticipant, EventParticipant.user_id == User.id)
             .filter(EventParticipant.event_id == event.id).order_by(User.id).all())
    if event.created_by is not None and all(u.id != event.created_by_id for u in found):
        found.insert(0, event.created_by)
    return found


STAFF_CLEANUP_KEY = 'events_1o4_staff_participations'


def remove_staff_participations():
    """Step 1o4 (K24): in step 1o3 a moderator or admin who opened an event
    page became a participant. Those participations go: the rows of
    moderators and admins who are not the organiser and did not follow the
    event in step 1j. Once (a mark in app_settings), so a participation by
    the event code after this step stays. Returns the number removed."""
    from app.models import AppSetting, Event, EventFollow, EventParticipant, User
    if db.session.get(AppSetting, STAFF_CLEANUP_KEY) is not None:
        return 0
    staff = db.or_(User.is_admin.is_(True), User.is_moderator.is_(True),
                   User.role.in_(('moderator', 'senior_moderator')))
    followed = {(e, u) for e, u in db.session.query(EventFollow.event_id, EventFollow.user_id)}
    rows = (db.session.query(EventParticipant)
            .join(User, User.id == EventParticipant.user_id)
            .join(Event, Event.id == EventParticipant.event_id)
            .filter(staff, Event.created_by_id != EventParticipant.user_id).all())
    gone = [row for row in rows if (row.event_id, row.user_id) not in followed]
    for row in gone:
        db.session.delete(row)
    db.session.add(AppSetting(key=STAFF_CLEANUP_KEY, value=len(gone)))
    db.session.commit()
    return len(gone)


def migrate_participants():
    """Step 1o3: every follow of step 1j becomes a participation (idempotent:
    only the pairs that are not there yet). Returns the number added."""
    from app.models import EventFollow, EventParticipant
    have = {(e, u) for e, u in db.session.query(EventParticipant.event_id, EventParticipant.user_id)}
    added = 0
    for event_id, user_id in db.session.query(EventFollow.event_id, EventFollow.user_id):
        if (event_id, user_id) not in have:
            db.session.add(EventParticipant(event_id=event_id, user_id=user_id))
            have.add((event_id, user_id))
            added += 1
    if added:
        db.session.commit()
    return added


MENU_DAYS = 30
_MENU = 'guf.event_menu'


def menu_entry(user, now=None):
    """Step 1o3: the item for events in the main menu, after Have your say:
    None, or (label key, url). Only for whoever takes part in at least one
    event whose last day is at most 30 days over, or may organise events.
    With exactly one such event 'event' and its page; otherwise 'events' and
    /events. Once per request, a fixed number of queries."""
    from flask import has_request_context, request, url_for
    from app.models import Event, EventParticipant
    if not enabled() or not _active(user):
        return None
    if has_request_context() and _MENU in request.environ:
        return request.environ[_MENU]
    now = now or datetime.utcnow()
    from sqlalchemy.orm import selectinload
    joined = db.session.query(EventParticipant.event_id).filter(EventParticipant.user_id == user.id)
    found = (Event.query.options(selectinload(Event.days))
             .filter(Event.archived_at.is_(None), db.or_(Event.created_by_id == user.id, Event.id.in_(joined))).all())
    # K28: the 30 days count from closing; an open event stays.
    recent = [e for e in found if end_moment(e) is None or end_moment(e) >= now - timedelta(days=MENU_DAYS)]
    entry = None
    if len(recent) == 1:
        entry = ('event', url_for('events.page', code=recent[0].code), recent[0].id)
    elif recent or has_right(user):
        entry = ('events', url_for('events.lookup'), None)
    if has_request_context():
        request.environ[_MENU] = entry
    return entry


def notify_new_issue(issue, actor_id=None):
    """The participants of the event of `issue` (not who added it): a new
    issue in the event. Only with EVENTS on. Does not commit."""
    from app import notifications
    if not enabled() or issue.event_id is None:
        return
    from app.models import Event
    event = db.session.get(Event, issue.event_id)
    if event is None:
        return
    notifications.emit('event', participants(event), actor_id=actor_id, issue_id=issue.id,
                       event_key=f'event:{event.id}:issue:{issue.id}')


def notify_phase(event, phase, start, actor_id=None):
    """The participants of the event (not who moved it): the event is in a new phase. Does not commit."""
    from app import notifications
    notifications.emit('event', participants(event), actor_id=actor_id,
                       event_key=f'event:{event.id}:phase:{phase}:{start.isoformat(timespec="seconds")}')
