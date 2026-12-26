"""GET /livez: Render's health check, "the process runs" (app/tenants.py,
HostCheck). It answers first of all, before the brand, the session, the rate
limit and any database connection, on every address and in every state, so
Render's constant calls never keep the database (Neon) awake. /health, with
the database, stays for the uptime check (tests/test_health.py).
"""
import pytest
from sqlalchemy import event
from sqlalchemy.engine import Engine
from sqlalchemy.pool import Pool

from app import tenants

HOSTS = ['localhost', 'globalunionforum.org', 'www.globalunionforum.org', 'global-union-forum.onrender.com',
         'unknown.example', 'wikipolitics.nl', 'www.wikipolitics.nl']


def _assert_live(resp, head=False):
    assert resp.status_code == 200
    assert resp.headers['Cache-Control'] == 'no-store'
    assert resp.headers['Content-Type'] == 'application/json'
    assert 'Set-Cookie' not in resp.headers and 'Location' not in resp.headers
    assert resp.get_data() == (b'' if head else b'{"status":"ok"}')


@pytest.fixture
def no_database():
    """Every new connection, checkout and query fails, and is counted."""
    used = []

    def refuse(*args):
        used.append(args)
        raise RuntimeError('the database is unreachable')
    hooks = ((Pool, 'checkout'), (Pool, 'connect'), (Engine, 'before_cursor_execute'), (Engine, 'engine_connect'))
    for target, name in hooks:
        event.listen(target, name, refuse)
    try:
        yield used
    finally:
        for target, name in hooks:
            event.remove(target, name, refuse)


@pytest.mark.parametrize('host', HOSTS)
def test_live_on_every_address_without_the_database(app, host, no_database):
    client = app.test_client()
    _assert_live(client.get('/livez', base_url=f'https://{host}'))
    _assert_live(client.head('/livez', base_url=f'http://{host}'), head=True)
    assert no_database == []


@pytest.mark.parametrize('host', HOSTS)
def test_live_with_multitenant_on_and_a_broken_brand(app, wikipolitics, host, monkeypatch, no_database):
    client = app.test_client()
    _assert_live(client.get('/livez', base_url=f'https://{host}'))
    monkeypatch.setitem(tenants._broken, 'wp', 'RuntimeError')
    monkeypatch.setitem(tenants._broken, 'gu', 'RuntimeError')
    _assert_live(client.get('/livez', base_url=f'https://{host}'))
    assert no_database == []


@pytest.mark.parametrize('production, enabled, multitenant', [
    (True, True, False), (True, False, False), (True, True, True), (True, False, True), (False, True, False)])
def test_live_in_every_state_of_the_host_check(production, enabled, multitenant):
    """HOST_CHECK=0 (enabled False), production or not, MULTITENANT on or off:
    the app behind it is never called."""
    def app_behind(environ, start_response):
        raise AssertionError('the app was called for /livez')
    check = tenants.HostCheck(app_behind, production=production, enabled=enabled, multitenant=lambda: multitenant)
    for host in HOSTS:
        seen = {}
        body = check({'PATH_INFO': '/livez', 'REQUEST_METHOD': 'GET', 'HTTP_HOST': host, 'wsgi.url_scheme': 'http'},
                     lambda status, headers: seen.update(status=status, headers=dict(headers)))
        assert seen['status'] == '200 OK' and b''.join(body) == b'{"status":"ok"}', host
        assert seen['headers']['Cache-Control'] == 'no-store'


def test_live_with_a_signed_in_browser_sets_no_cookie(client, no_database):
    client.set_cookie('session', 'anything', domain='localhost')
    resp = client.get('/livez')
    _assert_live(resp)
    assert no_database == []


def test_only_get_and_head_on_exactly_live():
    """POST /livez, /livez/... and /live (the bell) get the usual treatment: the app behind."""
    called = []

    def app_behind(environ, start_response):
        called.append((environ['REQUEST_METHOD'], environ['PATH_INFO']))
        start_response('404 Not Found', [('Content-Type', 'text/plain')])
        return [b'app']
    check = tenants.HostCheck(app_behind, production=True, multitenant=lambda: False)
    for method, path in (('POST', '/livez'), ('GET', '/livez/iets'), ('GET', '/livez/'), ('PUT', '/livez'),
                         ('GET', '/Livez'), ('GET', '/live')):
        body = check({'PATH_INFO': path, 'REQUEST_METHOD': method, 'HTTP_HOST': 'globalunionforum.org',
                      'wsgi.url_scheme': 'https'}, lambda status, headers: None)
        assert b''.join(body) == b'app', (method, path)
    assert len(called) == 6


def test_post_live_and_a_longer_path_are_ordinary_requests(client):
    assert client.post('/livez').status_code in (404, 405)
    assert client.get('/livez/iets').status_code == 404


def test_live_without_z_stays_the_bell(client):
    """/live is the background request of the bell and the event page
    (tests/test_step_1q.py): the app answers it, not the layer for Render."""
    resp = client.get('/live')
    assert resp.get_data() != b'{"status":"ok"}' and resp.status_code in (204, 404)


def test_the_fixture_notices_a_database_connection(client, no_database):
    """The check above means something: /health does use the database."""
    assert client.get('/health').status_code == 503
    assert no_database != []
