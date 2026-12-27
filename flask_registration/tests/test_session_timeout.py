"""
Sessions (decision Gerhard, 17 December 2026; app/sessions.py): a member is
signed out after 24 hours without activity, whoever can moderate (a moderator,
a senior moderator, an admin) after 2 hours, everyone 7 days after signing in.
Background requests of the page are no activity. After the limit a page for
visitors is shown as a visitor, without a message (27 December 2026); a page
that needs signing in and a POST go to the login page with the page to come
back to, and only there a line says why.

The clock is app.sessions._now, set by the test; nothing sleeps.
"""
from urllib.parse import parse_qs, urlparse

import pytest

from app import sessions
from app.models import User
from tests.test_delete_issue import _clean_session  # noqa: F401  (autouse fixture)
from tests.test_issue_polish import _req, make_user  # noqa: F401  (fixture)

HOUR = 3600.0
DAY = 24 * HOUR
T0 = 1_900_000_000.0
EXPIRED_NL = 'Je bent uitgelogd omdat je een tijd niet actief was. Log opnieuw in om verder te gaan.'
OLD_NL = 'Je sessie is verlopen'


class Clock:
    def __init__(self, monkeypatch):
        self.now = T0
        monkeypatch.setattr(sessions, '_now', lambda: self.now)

    def advance(self, seconds):
        self.now += seconds


@pytest.fixture()
def clock(monkeypatch):
    return Clock(monkeypatch)


def _signed_in(app, user, lang='nl'):
    """A client as right after signing in at the time of the clock."""
    client = app.test_client()
    with client.session_transaction() as s:
        s['lang'] = lang
        s['_user_id'] = str(user.id)
        s['_fresh'] = True
        s[sessions.LOGIN_AT] = sessions._now()
        s[sessions.LAST_ACTIVE] = sessions._now()
    return client


def _user_id(client):
    with client.session_transaction() as s:
        return s.get('_user_id')


def _last_active(client):
    with client.session_transaction() as s:
        return s.get(sessions.LAST_ACTIVE)


def _still_in(client, user):
    resp = _req(client, 'GET', '/profile')
    return resp.status_code == 200 and _user_id(client) == str(user.id)


def _login_redirect(resp):
    assert resp.status_code == 302
    url = urlparse(resp.headers['Location'])
    assert url.path == '/login'
    return parse_qs(url.query).get('next', [None])[0]


def test_the_limits_come_from_the_config(app):
    assert app.config['SESSION_IDLE_HOURS_MEMBER'] == 24
    assert app.config['SESSION_IDLE_HOURS_MODERATOR'] == 2
    assert app.config['SESSION_MAX_DAYS'] == 7
    assert app.config['PERMANENT_SESSION_LIFETIME'].days == 7


def test_a_member_stays_23_hours_and_goes_after_25(app, make_user, clock):
    member = make_user()
    client = _signed_in(app, member)
    clock.advance(23 * HOUR)
    assert _still_in(client, member)
    clock.advance(25 * HOUR)
    assert _login_redirect(_req(client, 'GET', '/profile')) == '/profile'
    assert _user_id(client) is None


@pytest.mark.parametrize('kind', ['moderator', 'senior_moderator', 'admin'])
def test_moderators_and_admins_stay_1h50_and_go_after_2h10(app, make_user, clock, kind):
    user = make_user(admin=True) if kind == 'admin' else make_user(role=kind)
    assert user.can_moderate()
    client = _signed_in(app, user)
    clock.advance(110 * 60)
    assert _still_in(client, user)
    clock.advance(130 * 60)
    _login_redirect(_req(client, 'GET', '/profile'))
    assert _user_id(client) is None


def test_everyone_goes_after_7_days_also_when_active(app, make_user, clock):
    member = make_user()
    client = _signed_in(app, member)
    for _ in range(8):   # active every 20 hours: 160 hours
        clock.advance(20 * HOUR)
        assert _still_in(client, member)
    clock.advance(9 * HOUR)   # 169 hours after signing in
    _login_redirect(_req(client, 'GET', '/profile'))
    assert _user_id(client) is None


def test_background_requests_do_not_count_as_activity(app, make_user, clock):
    member = make_user()
    client = _signed_in(app, member)
    started = _last_active(client)
    clock.advance(HOUR)
    _req(client, 'GET', '/live')   # the bell (profile.live; 404 with NEW_MARKERS off, the check runs first)
    _req(client, 'GET', '/forum/1/live')   # the live discussion
    _req(client, 'GET', '/', headers={'X-GU-Background': '1'})   # an automatic translation sends this header
    assert _last_active(client) == started
    clock.advance(23.5 * HOUR)   # 24.5 hours after the last real activity
    _req(client, 'GET', '/live')
    assert _user_id(client) is None
    # The background request had nothing to show, and the next page for visitors says nothing either.
    page = _req(client, 'GET', '/').get_data(as_text=True)
    assert EXPIRED_NL not in page and OLD_NL not in page


def test_after_a_background_request_a_protected_page_gives_the_line(app, make_user, clock):
    member = make_user()
    client = _signed_in(app, member)
    clock.advance(25 * HOUR)
    _req(client, 'GET', '/live')
    assert _user_id(client) is None
    assert _login_redirect(_req(client, 'GET', '/profile')) == '/profile'
    with client.session_transaction() as s:
        assert [m for _, m in s.get('_flashes', [])] == [EXPIRED_NL]


def test_a_real_request_counts(app, make_user, clock):
    member = make_user()
    client = _signed_in(app, member)
    clock.advance(20 * HOUR)
    _req(client, 'GET', '/')
    assert _last_active(client) == clock.now
    clock.advance(20 * HOUR)
    assert _still_in(client, member)


@pytest.mark.parametrize('method', ['GET', 'HEAD'])
def test_after_the_limit_a_get_shows_no_message(app, make_user, clock, method):
    member = make_user()
    client = _signed_in(app, member)
    clock.advance(25 * HOUR)
    resp = _req(client, method, '/forum')
    assert resp.status_code == 200 and _user_id(client) is None
    page = resp.get_data(as_text=True)
    assert EXPIRED_NL not in page and OLD_NL not in page
    with client.session_transaction() as s:
        assert not s.get('_flashes')            # nothing waits for the next page either
    page = _req(client, 'GET', '/forum').get_data(as_text=True)
    assert EXPIRED_NL not in page and OLD_NL not in page


def test_after_the_limit_a_page_for_visitors_shows_as_a_visitor(app, make_user, clock):
    member = make_user()
    client = _signed_in(app, member)
    clock.advance(25 * HOUR)
    resp = _req(client, 'GET', '/forum')
    assert resp.status_code == 200
    page = resp.get_data(as_text=True)
    assert EXPIRED_NL not in page and 'Inloggen' in page
    assert 'data-draft-user=""' in page and 'data-draft-keep' in page   # the drafts stay for signing in again
    assert _user_id(client) is None
    # The next page for a visitor removes the drafts.
    assert 'data-draft-keep' not in _req(client, 'GET', '/forum').get_data(as_text=True)


def test_after_the_limit_a_protected_page_goes_to_login_and_back(app, make_user, clock):
    member = make_user()
    client = _signed_in(app, member)
    clock.advance(25 * HOUR)
    resp = _req(client, 'GET', '/profiel/meldingen?x=1')
    back = _login_redirect(resp)
    assert back == '/profiel/meldingen?x=1'
    with client.session_transaction() as s:
        assert s.get('return_to') == back            # also for signing in with Google
        flashes = [m for _, m in s.get('_flashes', [])]
    assert flashes == [EXPIRED_NL]                   # not also "Log in om deze pagina te bekijken."
    login = _req(client, 'GET', f'/login?next={back}')
    assert 'data-draft-keep' in login.get_data(as_text=True)
    resp = _req(client, 'POST', f'/login?next={back}', data={'email': member.email, 'password': 'Sterk1!ww'})
    assert resp.status_code == 302 and resp.headers['Location'].endswith(back)
    assert _user_id(client) == str(member.id)
    with client.session_transaction() as s:
        assert s[sessions.LOGIN_AT] == clock.now and 'return_to' not in s


def test_after_the_limit_a_post_goes_to_login_for_the_page_of_the_form(app, make_user, clock, db):
    member = make_user()
    client = _signed_in(app, member)
    clock.advance(25 * HOUR)
    resp = _req(client, 'POST', '/profile', data={'first_name': 'Nietopgeslagen'},
                headers={'Referer': 'http://localhost/profile?tab=1'})
    assert _login_redirect(resp) == '/profile?tab=1'
    with client.session_transaction() as s:
        assert [m for _, m in s.get('_flashes', [])] == [EXPIRED_NL]   # the line on the login page
    db.session.expire_all()
    assert db.session.get(User, member.id).first_name != 'Nietopgeslagen'   # the POST did not happen
    # A POST from elsewhere (no Referer of this site): to the login page without next.
    client = _signed_in(app, member)
    clock.advance(25 * HOUR)
    resp = _req(client, 'POST', '/profile', data={}, headers={'Referer': 'https://example.org/x'})
    assert _login_redirect(resp) is None


def test_signing_in_notes_the_time(app, make_user, clock):
    member = make_user()
    client = app.test_client()
    resp = _req(client, 'POST', '/login', data={'email': member.email, 'password': 'Sterk1!ww'})
    assert resp.status_code == 302
    with client.session_transaction() as s:
        assert s[sessions.LOGIN_AT] == T0 and s[sessions.LAST_ACTIVE] == T0 and s['_user_id'] == str(member.id)


def test_a_session_from_before_these_rules_counts_from_now(app, make_user, clock):
    member = make_user()
    client = app.test_client()
    with client.session_transaction() as s:
        s['_user_id'] = str(member.id)
        s['_fresh'] = True
    assert _still_in(client, member)
    with client.session_transaction() as s:
        assert s[sessions.LOGIN_AT] == T0 and s.permanent


def test_every_sign_in_goes_through_sessions_login():
    import os
    import re
    root = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'app')
    for folder, _dirs, files in os.walk(root):
        for name in files:
            if name.endswith('.py') and name != 'sessions.py':
                with open(os.path.join(folder, name), encoding='utf-8') as f:
                    assert not re.search(r'\blogin_user\(', f.read()), name
