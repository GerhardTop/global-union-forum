"""Fixed domains (multi-tenant step 1, part A; app/tenants.py): an unknown
domain gets a bare 404, also through X-Forwarded-Host; another domain of the
brand is sent on to its primary domain (308, path and query kept), except
/health and /intern/tik; /health answers on every domain; HOST_CHECK=0 is the
emergency brake; and every link in a mail uses the primary domain of the
brand in production, also from the tick."""
import ast
import pathlib
import re
import uuid

import pytest

from app import db as _db
from tests.test_forum_digest import make_proposal, make_user  # noqa: F401  (fixtures)
from app import tenants
from app.models import User

SECRET = 'tik-geheim-domeinen'
APP_DIR = pathlib.Path(__file__).resolve().parent.parent / 'app'


def _host_check(app):
    layer = app.wsgi_app.app        # ProxyFix wraps the brand layer
    assert isinstance(layer, tenants.HostCheck)
    return layer


def test_an_unknown_domain_gets_a_bare_404(app):
    resp = app.test_client().get('/', base_url='https://unknown.example')
    assert resp.status_code == 404 and resp.data == b'Not Found'
    assert resp.mimetype == 'text/plain' and 'Set-Cookie' not in resp.headers
    # Also for a page that would need the database, and for a POST.
    assert app.test_client().get('/forum', base_url='https://unknown.example').status_code == 404
    assert app.test_client().post('/inloggen', base_url='https://unknown.example').status_code == 404


def test_an_unknown_domain_through_x_forwarded_host(app):
    resp = app.test_client().get('/', headers={'X-Forwarded-Host': 'evil.example'})
    assert resp.status_code == 404 and resp.data == b'Not Found' and 'Set-Cookie' not in resp.headers


@pytest.mark.parametrize('base,via_header', [
    ('https://www.globalunionforum.org', False),
    ('https://WWW.GlobalUnionForum.org:8443', False),              # port and capitals do not matter
    ('https://localhost', 'global-union-forum-1.onrender.com'),     # the old address, through the proxy
])
def test_another_domain_is_sent_on_with_path_and_query(app, base, via_header):
    headers = {'X-Forwarded-Host': via_header} if via_header else {}
    resp = app.test_client().get('/forum/12?pagina=2&x=%C3%A9', base_url=base, headers=headers)
    assert resp.status_code == 308
    assert resp.headers['Location'] == 'https://globalunionforum.org/forum/12?pagina=2&x=%C3%A9'
    assert 'Set-Cookie' not in resp.headers
    post = app.test_client().post('/inloggen', base_url=base, headers=headers)
    assert post.status_code == 308 and post.headers['Location'] == 'https://globalunionforum.org/inloggen'


def test_the_primary_domain_serves_the_site(app):
    assert app.test_client().get('/faq', base_url='https://globalunionforum.org').status_code == 200
    assert app.test_client().get('/faq', base_url='https://GlobalUnionForum.org:8443').status_code == 200


@pytest.mark.parametrize('base', ['https://unknown.example', 'https://www.globalunionforum.org',
                                  'https://globalunionforum.org'])
def test_health_answers_on_every_domain(app, base):
    resp = app.test_client().get('/health', base_url=base)
    assert resp.status_code == 200 and resp.get_json() == {'status': 'ok'}


def test_the_tick_works_on_another_domain_without_redirect(app, monkeypatch):
    monkeypatch.setenv('TICK_SECRET', SECRET)
    base = 'https://global-union-forum-1.onrender.com'
    assert app.test_client().post('/intern/tik', base_url=base).status_code == 403
    resp = app.test_client().post('/intern/tik', base_url=base, headers={'Authorization': f'Bearer {SECRET}'})
    assert resp.status_code == 200 and 'digests' in resp.get_json()
    assert app.test_client().post('/intern/tik', base_url='https://unknown.example').status_code == 404


def test_the_emergency_brake(app, monkeypatch):
    monkeypatch.setattr(_host_check(app), 'enabled', False)
    assert app.test_client().get('/faq', base_url='https://unknown.example').status_code == 200
    assert app.test_client().get('/faq', base_url='https://www.globalunionforum.org').status_code == 200


def test_the_brake_comes_from_host_check_in_the_config(app):
    """HOST_CHECK (config.py, default on) switches the layer; "0" is off."""
    import config
    source = pathlib.Path(config.__file__).read_text(encoding='utf-8')
    assert 'HOST_CHECK = os.environ.get("HOST_CHECK", "1").strip() != "0"' in source
    assert app.config['HOST_CHECK'] is True and _host_check(app).enabled is True


def _wsgi(layer, host, path='/'):
    seen = {}

    def start_response(status, headers):
        seen['status'] = status
        seen['headers'] = dict(headers)
    environ = {'REQUEST_METHOD': 'GET', 'PATH_INFO': path, 'QUERY_STRING': '', 'HTTP_HOST': host,
               'SERVER_NAME': host, 'SERVER_PORT': '443', 'wsgi.url_scheme': 'https'}
    body = b''.join(layer(environ, start_response))
    return seen['status'], seen['headers'], body, environ


def _inner(environ, start_response):
    start_response('200 OK', [('Content-Type', 'text/plain')])
    return [b'app']


def test_localhost_only_outside_production():
    assert _wsgi(tenants.HostCheck(_inner, production=False), 'localhost:5000')[0] == '200 OK'
    assert _wsgi(tenants.HostCheck(_inner, production=False), '127.0.0.1:8080')[0] == '200 OK'
    assert _wsgi(tenants.HostCheck(_inner, production=True), 'localhost:5000')[0].startswith('404')
    assert _wsgi(tenants.HostCheck(_inner, production=True), '127.0.0.1')[0].startswith('404')
    status, headers, _body, environ = _wsgi(tenants.HostCheck(_inner, production=True), 'globalunionforum.org')
    assert status == '200 OK' and environ[tenants.ENVIRON_KEY] == 'gu'
    status, headers, _body, _env = _wsgi(tenants.HostCheck(_inner, production=True), 'www.globalunionforum.org',
                                         '/over-ons')
    assert status.startswith('308') and headers['Location'] == 'https://globalunionforum.org/over-ons'


def test_the_render_hostname_is_another_domain(monkeypatch):
    monkeypatch.setenv('RENDER_EXTERNAL_HOSTNAME', 'Guf-Preview.onrender.com')
    tenants.set_source()
    try:
        tenant, primary = tenants.by_domain('guf-preview.onrender.com:443')
        assert tenant.slug == 'gu' and primary is False
    finally:
        monkeypatch.delenv('RENDER_EXTERNAL_HOSTNAME')
        tenants.set_source()
    assert tenants.by_domain('guf-preview.onrender.com') == (None, False)


def test_a_brand_is_immutable():
    gu = tenants.get('gu')
    with pytest.raises(Exception):
        gu.primary_domain = 'example.org'
    with pytest.raises(TypeError):
        gu.settings['x'] = 1


# ── Links in mails ────────────────────────────────────────────────────────

@pytest.fixture
def production_urls(app):
    app.config['TENANT_URLS'] = True
    yield
    app.config['TENANT_URLS'] = False


@pytest.fixture
def sent(monkeypatch):
    import resend
    mails = []

    def _capture(params):
        mails.append(params)
        return {'id': 'test'}
    monkeypatch.setattr(resend.Emails, 'send', staticmethod(_capture))
    monkeypatch.setattr(resend, 'api_key', 'test-key', raising=False)
    return mails


@pytest.fixture
def made(app):
    ids = []
    yield ids
    from tests.conftest import remove_users
    remove_users(ids)


def _links(html):
    return re.findall(r'href="([^"]+)"', html)


def _only_primary(html):
    links = [link for link in _links(html) if link.startswith('http')]
    assert links, html[:500]
    for link in links:
        assert link.startswith('https://globalunionforum.org/'), link


def test_the_verification_mail(app, production_urls, sent, made):
    name = f'd_{uuid.uuid4().hex[:8]}'
    resp = app.test_client().post('/aanmelden', data={
        'username': name, 'email': f'{name}@example.com', 'password': 'ValidPassword123!',
        'password_confirm': 'ValidPassword123!', 'accept_rules': '1', 'confirm_age': '1'})
    assert resp.status_code in (302, 303)
    made.append(User.query.filter_by(username=name).one().id)
    mail = next(m for m in sent if m['to'] == f'{name}@example.com' or m['to'] == [f'{name}@example.com'])
    _only_primary(mail['html'])
    assert '/verify' in mail['html'] or 'bevestig' in mail['html'].lower()


def test_the_password_reset_mail(app, production_urls, sent, made):
    name = f'r_{uuid.uuid4().hex[:8]}'
    user = User(username=name, email=f'{name}@example.com', verified=True, password_hash='x')
    _db.session.add(user)
    _db.session.commit()
    made.append(user.id)
    resp = app.test_client().post('/wachtwoord-vergeten', data={'email': user.email},
                                  headers={'X-Forwarded-Host': 'localhost'})
    assert resp.status_code in (200, 302, 303)
    mail = next(m for m in sent if user.email in (m['to'] if isinstance(m['to'], list) else [m['to']]))
    _only_primary(mail['html'])


def test_the_summary_from_the_tick_on_another_domain(app, db, make_user, make_proposal, production_urls,
                                                     monkeypatch):
    """The tick, called on the old address on onrender.com: the links in the
    summary point to the primary domain."""
    from tests.test_forum_digest import TestDigest, _reply_as
    monkeypatch.setenv('TICK_SECRET', SECRET)
    mails = []
    from app import mail as app_mail
    monkeypatch.setattr(app_mail, 'send_email',
                        lambda to, subject, html: mails.append({'to': to, 'html': html}) or True)
    anna, t = TestDigest()._setup(db, make_user, make_proposal, minutes_ago=150, lang='nl')
    _reply_as(app, make_user(), t, 'Een nieuwe reactie.')
    resp = app.test_client().post('/intern/tik', base_url='https://global-union-forum-1.onrender.com',
                                  headers={'Authorization': f'Bearer {SECRET}'})
    assert resp.status_code == 200
    mail = next(m for m in mails if m['to'] == anna.email)
    _only_primary(mail['html'])
    assert f'https://globalunionforum.org/forum/{t.id}' in mail['html']


def test_the_links_of_notifications_events_and_invitations(app, production_urls):
    """The short link and the settings link of a notification mail, the link
    of an event (invitation text, QR code) and of an invitation: on the
    primary domain, whatever domain the request came in on."""
    from app import notifications
    from app.models import Digest
    for base in ('https://global-union-forum-1.onrender.com', 'https://evil.example'):
        with app.test_request_context(base_url=base):
            assert notifications.open_url(digest=Digest(id=987654)).startswith('https://globalunionforum.org/')
            assert tenants.external_url('profile.notificaties') == 'https://globalunionforum.org/profiel/notificaties' \
                or tenants.external_url('profile.notificaties').startswith('https://globalunionforum.org/')
            assert tenants.external_url('events.page', code='ABCD2345', _scheme='https') == \
                'https://globalunionforum.org/ABCD2345'
            assert tenants.external_url('social.aanmelden', _anchor='x') == 'https://globalunionforum.org/aanmelden#x'
            assert tenants.external_url('main.index') == 'https://globalunionforum.org/'


def test_no_link_in_the_app_takes_the_domain_of_the_request():
    """Every absolute link goes through tenants.external_url; only the
    return address of Google follows the request (the browser must come back
    on the domain it signed in on)."""
    allowed = {('routes/auth.py', 'auth.auth_google_callback')}
    found = set()
    for path in APP_DIR.rglob('*.py'):
        rel = str(path.relative_to(APP_DIR))
        if rel == 'tenants.py':
            continue
        tree = ast.parse(path.read_text(encoding='utf-8'))
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and any(k.arg == '_external' for k in node.keywords):
                endpoint = node.args[0].value if node.args and isinstance(node.args[0], ast.Constant) else '?'
                found.add((rel, endpoint))
    assert found <= allowed, found - allowed
    for path in (APP_DIR / 'templates').rglob('*.html'):
        assert '_external' not in path.read_text(encoding='utf-8'), path
