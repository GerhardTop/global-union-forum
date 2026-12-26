"""Step 4, part A: Wikipolitics in the register of the code, safely.

- With MULTITENANT off only gu is on: `migreren --alle` does gu alone (so a
  missing DATABASE_URL_WP never stops the deploy), a command with
  `--tenant wp` refuses, and wikipolitics.nl gets a bare 404 (never gu's
  site), also with the emergency brake; /health answers.
- The hourly tick and the uptime check reach every brand that is on, each on
  its own: GET /intern/merken lists them, POST /intern/tik?merk=<slug> does
  one, GET /health/all checks every database.
- With MULTITENANT on and a broken database of wp, gu keeps working and only
  wp answers 503.
"""
import pytest

from app import db as _db, migrations, tenants
from tests.conftest import WP

SECRET = 'tik-geheim-merken'
GU = 'https://globalunionforum.org'
AUTH = {'Authorization': f'Bearer {SECRET}'}


@pytest.fixture()
def code_register():
    """The register of the code, as in production."""
    tenants.set_source(None)
    yield
    tenants.set_source(None)


def test_wp_is_in_the_register_of_the_code(code_register):
    brands = tenants._code_source()
    assert [t.slug for t in brands] == ['gu', 'wp']
    wp = brands[1]
    assert wp.primary_domain == 'wikipolitics.nl' and wp.other_domains == ('www.wikipolitics.nl',)
    assert (wp.database_env, wp.secret_env) == ('DATABASE_URL_WP', 'SECRET_KEY_WP')


def test_with_multitenant_off_only_gu_is_on(app, code_register):
    assert not app.config.get('MULTITENANT')
    assert [t.slug for t in tenants.started(app)] == ['gu']
    with app.app_context():
        assert tenants.is_on('gu') and not tenants.is_on('wp')


def test_migrate_all_does_only_gu_with_multitenant_off(app, code_register, monkeypatch):
    monkeypatch.delenv('DATABASE_URL_WP', raising=False)
    done = []
    monkeypatch.setattr(migrations, 'migrate_current', lambda: done.append(tenants.slug()))
    result = app.test_cli_runner().invoke(args=['migreren', '--alle'])
    assert result.exit_code == 0, result.output
    assert done == ['gu'] and 'gu: migrated' in result.output and 'wp' not in result.output


def test_a_command_for_wp_refuses_with_multitenant_off(app, code_register, monkeypatch):
    done = []
    monkeypatch.setattr(migrations, 'migrate_current', lambda: done.append(tenants.slug()))
    result = app.test_cli_runner().invoke(args=['migreren', '--tenant', 'wp'])
    assert result.exit_code != 0 and 'not on' in result.output and done == []
    result = app.test_cli_runner().invoke(args=['tenants', 'list', '--tenant', 'wp'])
    assert result.exit_code != 0


@pytest.mark.parametrize('base', ['https://wikipolitics.nl', 'https://www.wikipolitics.nl'])
def test_wikipolitics_nl_never_shows_gu_with_multitenant_off(app, code_register, base):
    client = app.test_client()
    for path in ('/', '/inloggen', '/faq', '/intern/tik'):
        resp = client.get(path, base_url=base)
        assert resp.status_code == 404 and resp.data == b'Not Found', path
        assert 'Set-Cookie' not in resp.headers
    assert client.post('/inloggen', base_url=base).status_code == 404
    health = client.get('/health', base_url=base)
    assert health.status_code == 200 and health.get_json() == {'status': 'ok'}
    # gu itself is unchanged.
    assert client.get('/faq', base_url=GU).status_code == 200


def test_the_emergency_brake_never_shows_gu_on_wikipolitics_nl(app, code_register):
    layer = app.wsgi_app.app
    assert isinstance(layer, tenants.HostCheck)
    layer.enabled = False
    try:
        resp = app.test_client().get('/', base_url='https://wikipolitics.nl')
        assert resp.status_code == 404 and resp.data == b'Not Found'
    finally:
        layer.enabled = True


def test_with_multitenant_off_the_tick_and_the_uptime_check_do_gu(app, code_register, monkeypatch):
    monkeypatch.setenv('TICK_SECRET', SECRET)
    client = app.test_client()
    assert client.get('/intern/merken', base_url=GU).status_code == 403
    assert client.get('/intern/merken', base_url=GU, headers=AUTH).get_json() == {'brands': ['gu'], 'broken': []}
    assert client.post('/intern/tik?merk=wp', base_url=GU, headers=AUTH).status_code == 404
    resp = client.get('/health/all', base_url=GU)
    assert resp.status_code == 200 and 'Set-Cookie' not in resp.headers
    assert resp.get_json()['brands'] == [{'slug': 'gu', 'domain': 'globalunionforum.org', 'status': 'ok'}]


def _record_ticks(monkeypatch, fail=()):
    """digest.tick records the brand and its database, and fails for `fail`."""
    from app import digest
    seen = []

    def tick(now=None):
        seen.append((tenants.slug(), str(_db.engine.url)))
        if tenants.slug() in fail:
            raise RuntimeError('boom')
        return {'moved': 0}
    monkeypatch.setattr(digest, 'tick', tick)
    return seen


def test_the_tick_reaches_every_brand_on_its_own(app, wikipolitics, monkeypatch):
    monkeypatch.setenv('TICK_SECRET', SECRET)
    seen = _record_ticks(monkeypatch)
    client = app.test_client()
    assert client.get('/intern/merken', base_url=GU, headers=AUTH).get_json() == {'brands': ['gu', 'wp'],
                                                                                  'broken': []}
    for brand in ('gu', 'wp'):
        resp = client.post(f'/intern/tik?merk={brand}', base_url=GU, headers=AUTH)
        assert resp.status_code == 200, resp.data
    assert [s for s, _u in seen] == ['gu', 'wp']
    assert seen[1][1] != seen[0][1]      # each brand its own database
    # Without ?merk: the brand of the domain, as before step 4.
    seen.clear()
    assert client.post('/intern/tik', base_url=WP, headers=AUTH).status_code == 200
    assert [s for s, _u in seen] == ['wp']


def test_a_failing_tick_of_one_brand_does_not_stop_another(app, wikipolitics, monkeypatch):
    monkeypatch.setenv('TICK_SECRET', SECRET)
    seen = _record_ticks(monkeypatch, fail=('wp',))
    app.config['PROPAGATE_EXCEPTIONS'], before = False, app.config.get('PROPAGATE_EXCEPTIONS')
    try:
        client = app.test_client()
        assert client.post('/intern/tik?merk=wp', base_url=GU, headers=AUTH).status_code == 500
        assert client.post('/intern/tik?merk=gu', base_url=GU, headers=AUTH).status_code == 200
    finally:
        app.config['PROPAGATE_EXCEPTIONS'] = before
    assert [s for s, _u in seen] == ['wp', 'gu']


def test_the_uptime_check_covers_every_brand(app, wikipolitics):
    resp = app.test_client().get('/health/all', base_url=GU)
    assert resp.status_code == 200
    assert resp.get_json()['brands'] == [{'slug': 'gu', 'domain': 'globalunionforum.org', 'status': 'ok'},
                                         {'slug': 'wp', 'domain': 'wikipolitics.nl', 'status': 'ok'}]
    assert app.test_client().get('/health', base_url=WP).status_code == 200
    # Another brand never names the others.
    assert app.test_client().get('/health/all', base_url=WP).status_code == 404


def test_a_broken_database_of_wp_leaves_gu_working(app, wikipolitics, monkeypatch):
    """The start fails for wp (its database does not answer): wp answers 503,
    gu keeps working, the uptime check goes red, the tick skips wp."""
    monkeypatch.setenv('TICK_SECRET', SECRET)
    monkeypatch.setattr('app.mail.report_error', lambda *a, **k: None)

    def migrate():
        if tenants.slug() == 'wp':
            raise ConnectionError('the database of wp does not answer')
    monkeypatch.setattr(migrations, 'migrate_current', migrate)
    migrations.start(app)
    assert tenants.is_broken('wp') and not tenants.is_broken('gu')

    client = app.test_client()
    assert client.get('/faq', base_url=GU).status_code == 200
    assert client.get('/health', base_url=GU).status_code == 200
    wp = client.get('/', base_url=WP)
    assert wp.status_code == 503 and b'Global Union' not in wp.data
    assert client.get('/health', base_url=WP).status_code == 503
    resp = client.get('/health/all', base_url=GU)
    assert resp.status_code == 503
    assert {b['slug']: b['status'] for b in resp.get_json()['brands']} == {'gu': 'ok', 'wp': 'unavailable'}
    assert client.get('/intern/merken', base_url=GU, headers=AUTH).get_json() == {'brands': ['gu'],
                                                                                  'broken': ['wp']}
    assert client.post('/intern/tik?merk=wp', base_url=GU, headers=AUTH).status_code == 503


def test_a_database_of_wp_that_fails_later_leaves_gu_working(app, wikipolitics, monkeypatch):
    """After the start the database of wp stops answering: /health of wp and
    the uptime check say so; gu is untouched."""
    from sqlalchemy.exc import OperationalError
    real_execute = _db.session.execute

    def execute(*args, **kwargs):
        if tenants.slug() == 'wp':
            raise OperationalError('SELECT 1', {}, ConnectionError('gone'))
        return real_execute(*args, **kwargs)
    monkeypatch.setattr(_db.session, 'execute', execute)
    client = app.test_client()
    assert client.get('/health', base_url=WP).status_code == 503
    assert client.get('/health', base_url=GU).status_code == 200
    resp = client.get('/health/all', base_url=GU)
    assert resp.status_code == 503
    assert {b['slug']: b['status'] for b in resp.get_json()['brands']} == {'gu': 'ok', 'wp': 'unavailable'}


def test_the_workflows_ask_the_app_for_the_brands():
    import pathlib
    root = pathlib.Path(__file__).resolve().parents[2] / '.github' / 'workflows'
    tick = (root / 'tik.yml').read_text()
    assert '/intern/merken' in tick and '?merk=$brand' in tick and 'globalunionforum.org' in tick
    assert 'wikipolitics' not in tick
    uptime = (root / 'uptime.yml').read_text()
    assert 'wikipolitics' not in uptime
    # Since 27 December 2026 the scripts ask the app for the domains (/intern/domeinen, no database).
    scripts = root.parents[1] / 'flask_registration' / 'scripts' / 'ci'
    shared = (scripts / 'checks.sh').read_text()
    assert '/intern/domeinen' in shared and 'globalunionforum.org' in shared
    for name in ('checks.sh', 'uptime_check.sh', 'health_check.sh'):
        assert 'wikipolitics' not in (scripts / name).read_text(), name
    assert '/health/all' in (scripts / 'health_check.sh').read_text()


def test_a_brand_without_its_database_in_the_environment_answers_503(app, wikipolitics, monkeypatch):
    """MULTITENANT on before DATABASE_URL_WP is set: gu starts, wp answers 503."""
    monkeypatch.setattr('app.mail.report_error', lambda *a, **k: None)
    monkeypatch.delenv('DATABASE_URL_WP')
    tenants.check_databases(app)
    assert tenants.is_broken('wp') and not tenants.is_broken('gu')
    done = []
    monkeypatch.setattr(migrations, 'migrate_current', lambda: done.append(tenants.slug()))
    migrations.start(app)
    assert done == ['gu']          # the start skips the broken brand
    assert app.test_client().get('/', base_url=WP).status_code == 503
    assert app.test_client().get('/faq', base_url=GU).status_code == 200
