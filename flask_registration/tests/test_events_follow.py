"""
Events step 1j (docs/events.md, K20, K18): the events opened via their link
or code remembered for 90 days in a signed, functional cookie (also the
access of K2b), "Follow this event" with its notifications, anonymising,
and the light blue block "Take part in this event". With EVENTS off nothing.

Shared conftest app (CSRF off); every test makes its own data with unique
texts. make_user removes the users with their issues and events.
"""
import html
import os

import pytest

from app import db as _db, events, notifications, users
from app.models import EventFollow, Notification, User
from tests.test_delete_issue import _clean_session  # noqa: F401  (autouse fixture)
from tests.test_events_manage import _event, _issue_in
from tests.test_issue_polish import _client, _req, make_user  # noqa: F401  (fixture)


@pytest.fixture
def on(app, monkeypatch):
    monkeypatch.setitem(app.config, 'EVENTS', True)


def _get(client, path):
    resp = _req(client, 'GET', path)
    return resp.status_code, html.unescape(resp.get_data(as_text=True))


def _with_cookie(app, user, value):
    """A new client (a new session) with only the cookie guf_events."""
    client = _client(app, user)
    client.set_cookie('guf_events', value)
    return client


# ── Remembering (K20) ────────────────────────────────────────────────────

def test_the_cookie_remembers_the_event_also_in_a_new_session(app, make_user, on):
    organiser, member = make_user(organise=True), make_user()
    event = _event(organiser)
    issue = _issue_in(event, organiser)
    # Without the link: no access to the issue (K2b), not in Your events.
    status, page = _get(_client(app, member), f'/vraagstuk/{issue.id}')
    assert status == 404 and 'Dit vraagstuk hoort bij een event' in page
    first = _client(app, member)
    resp = _req(first, 'GET', f'/{event.code}')
    header = next(h for h in resp.headers.getlist('Set-Cookie') if h.startswith('guf_events='))
    assert 'HttpOnly' in header and 'SameSite=Lax' in header and f'Max-Age={90 * 86400}' in header
    value = first.get_cookie('guf_events').value
    with first.session_transaction() as sess:
        assert 'event_access' not in sess
    again = _with_cookie(app, member, value)
    assert _get(again, f'/vraagstuk/{issue.id}')[0] == 200
    assert event.name in _get(again, '/events')[1]
    # A forged cookie gives nothing.
    forged = _with_cookie(app, member, value[:-3] + 'abc')
    assert _get(forged, f'/vraagstuk/{issue.id}')[0] == 404


def test_the_cookie_takes_over_the_old_session_key(app, make_user, on):
    organiser = make_user(organise=True)
    event = _event(organiser)
    issue = _issue_in(event, organiser)
    client = _client(app)
    with client.session_transaction() as sess:
        sess['event_access'] = [event.id]
    assert _get(client, f'/vraagstuk/{issue.id}')[0] == 200


def test_at_most_fifty_events_the_newest_last(app, on):
    with app.test_request_context():
        ids = list(range(1, 80))
        assert events.unpack(events.pack(ids)) == ids[-50:]


# ── Follow this event (K20) ──────────────────────────────────────────────

def _button(page):
    return page.split('class="gu-eventpage__followform"')[1].split('</form>')[0] \
        if 'gu-eventpage__followform' in page else None


def test_follow_on_and_off(app, make_user, on):
    organiser, member = make_user(organise=True), make_user()
    event = _event(organiser)
    client = _client(app, member)
    button = _button(_get(client, f'/{event.code}')[1])
    assert 'aria-pressed="false"' in button and 'Volg dit event' in button and 'gu-btn gu-btn--ghost gu-btn--sm' in button
    resp = _req(client, 'POST', f'/events/{event.code}/volgen')
    assert resp.status_code == 303 and f'/{event.code}' in resp.location
    assert events.is_following(event, member)
    button = _button(_get(client, f'/{event.code}')[1])
    assert 'aria-pressed="true"' in button and 'Je volgt dit event' in button
    _req(client, 'POST', f'/events/{event.code}/volgen')
    assert not events.is_following(event, member)


def test_no_follow_button_for_the_organiser_or_a_visitor(app, make_user, on):
    organiser = make_user(organise=True)
    event = _event(organiser)
    assert _button(_get(_client(app, organiser), f'/{event.code}')[1]) is None
    assert _req(_client(app, organiser), 'POST', f'/events/{event.code}/volgen').status_code == 403
    assert _button(_get(_client(app), f'/{event.code}')[1]) is None
    resp = _req(_client(app), 'POST', f'/events/{event.code}/volgen')
    assert resp.status_code == 302 and '/login' in resp.location


def test_a_followed_event_is_in_your_events(app, make_user, on):
    organiser, member = make_user(organise=True), make_user()
    event = _event(organiser)
    assert event.name not in _get(_client(app, member), '/events')[1]
    events.toggle_follow(event, member)
    _db.session.commit()
    assert event.name in _get(_client(app, member), '/events')[1]


def _rows(user):
    return Notification.query.filter(Notification.user_id == user.id,
                                     Notification.event_key.like('event:%')).all()


def test_notifications_for_a_new_issue_and_the_next_phase(app, make_user, on):
    organiser, follower, other = make_user(organise=True), make_user(), make_user()
    event = _event(organiser, open_for_issues='1')
    events.toggle_follow(event, follower)
    _db.session.commit()
    issue = _issue_in(event, organiser)
    rows = _rows(follower)
    assert len(rows) == 1 and rows[0].issue_id == issue.id and _rows(other) == []
    text, url = notifications.notification_line(rows[0], 'nl')
    assert text == f'Een nieuw vraagstuk bij het event ‘{event.name}’: ‘{issue.title}’.'
    assert url.endswith(f'/vraagstuk/{issue.id}')
    # Not to whoever added it.
    _issue_in(event, follower)
    assert len(_rows(follower)) == 1
    # The next phase: to the follower, not to who moved it.
    events.toggle_follow(event, _db.session.get(User, other.id))
    _db.session.commit()
    _req(_client(app, organiser), 'POST', f'/events/{event.code}/volgende-fase')
    phase_rows = [n for n in _rows(follower) if ':phase:' in n.event_key]
    assert len(phase_rows) == 1 and len([n for n in _rows(organiser) if ':phase:' in n.event_key]) == 0
    text, url = notifications.notification_line(phase_rows[0], 'en')
    assert text == f'All issues of the event ‘{event.name}’ have moved to a new phase: Adjusting.'
    assert url.endswith(f'/{event.code}')
    with app.test_request_context():
        subject, _html = notifications.email_for(_db.session.get(User, follower.id), phase_rows[0])
    assert subject == 'Nieuws over een event dat je volgt'


def test_anonymising_removes_the_follows(app, make_user, on):
    organiser, member, moderator = make_user(organise=True), make_user(), make_user('moderator')
    event = _event(organiser)
    events.toggle_follow(event, member)
    _db.session.commit()
    users.anonymise(_db.session.get(User, member.id), _db.session.get(User, moderator.id), 'test')
    _db.session.commit()
    assert EventFollow.query.filter_by(user_id=member.id).count() == 0


def test_the_privacy_statement_names_the_cookie_and_following(app, on):
    page = _get(_client(app), '/privacy')[1]
    assert '<code>guf_events</code>' in page and 'Als je kiest voor Volg dit event' in page
    assert '4 december 2026' in page


# ── The block of K18 ─────────────────────────────────────────────────────

def test_the_join_block_is_light_blue(app, make_user, on):
    event = _event(make_user(organise=True))
    page = _get(_client(app), f'/{event.code}')[1]
    assert '<section class="gu-eventpage__join"' in page
    css_dir = os.path.join(app.root_path, 'static', 'css')
    with open(os.path.join(css_dir, 'colors_and_type.css'), encoding='utf-8') as f:
        tokens = f.read()
    assert '--gu-bg-invite:     #eaf2fb;' in tokens and '--gu-border-invite: #c5dcf4;' in tokens
    with open(os.path.join(css_dir, 'kit.css'), encoding='utf-8') as f:
        kit = f.read()
    rule = kit.split('.gu-eventpage__join {')[1].split('}')[0]
    assert 'border: 1px solid var(--gu-border-invite)' in rule and 'background: var(--gu-bg-invite)' in rule


# ── With EVENTS off ──────────────────────────────────────────────────────

def test_with_events_off_nothing_of_this(app, make_user):
    organiser, member = make_user(organise=True), make_user()
    event = _event(organiser)
    client = _client(app, member)
    assert _req(client, 'POST', f'/events/{event.code}/volgen').status_code == 404
    resp = _req(client, 'GET', f'/{event.code}')
    assert resp.status_code == 404 and 'guf_events' not in ' '.join(resp.headers.getlist('Set-Cookie'))
    page = _get(_client(app), '/privacy')[1]
    assert 'guf_events' not in page and 'Volg dit event' not in page
