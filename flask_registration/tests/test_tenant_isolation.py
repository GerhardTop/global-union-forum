"""Multi-tenant step 1, part F: the proof that two brands are apart.

Two brands, gu and test2 (only in the tests, tests/conftest.py), each with a
database of its own and MULTITENANT on. What one brand makes (a user, an
issue, a proposal, an event, a notification, a translation, an AI row, a
page view) is not in the other, in its database or on its pages (lists,
search, admin). The same email address can sign up on both. A session of
one brand is not valid on the other. A thread started on a brand writes in
that brand. Requests alternate and run at the same time without leaking. A
broken database of test2 leaves gu working. The guards at the end keep
threads and brand settings in one place.
"""
import ast
import pathlib
import re
import threading
import uuid
from datetime import datetime

import pytest
import sqlalchemy as sa
from flask import g

from app import tenants

APP_DIR = pathlib.Path(__file__).resolve().parent.parent / 'app'
TEST2 = 'http://test2.example'
GU = 'http://localhost'


def _uid():
    return uuid.uuid4().hex[:10]


def _get(client, path, base=GU, **kw):
    """A request as a new one would be: the shared app context of the tests
    keeps flask.g between requests (in production every request has its own)."""
    for key in list(vars(g)):
        g.pop(key, None)
    return client.get(path, base_url=base, **kw)


def _login(app, user_id, base):
    client = app.test_client()
    brand = 'test2' if base == TEST2 else 'gu'
    with client.session_transaction(base_url=base, environ_overrides={tenants.ENVIRON_KEY: brand}) as s:
        s['lang'] = 'nl'
        s['_user_id'] = str(user_id)
        s['_fresh'] = True
    return client


def _user(db, name=None, email=None, admin=False, password='Sterk1!ww'):
    from app import bcrypt
    from app.models import User
    name = name or f'i_{_uid()}'
    user = User(username=name, email=email or f'{name}@example.org', verified=True, is_admin=admin,
                password_hash=bcrypt.generate_password_hash(password).decode('utf-8'))
    user.set_role('contributor')
    user.accept_rules()
    db.session.add(user)
    db.session.commit()
    return user


def _world(db, marker):
    """In the active brand: a user with everything the brief names, each
    carrying `marker` so a page or a query can look for it."""
    from app import ai_usage, content_i18n, events, issues, metrics
    from app.models import IssueProposal, Notification
    from types import SimpleNamespace
    from tests.test_events_manage import _FakeForm, _form
    user = _user(db, name=f'u{marker}', email=f'{marker}@example.org')
    issue = issues.create({'title': f'Vraagstuk {marker}', 'intro': f'Inleiding {marker}', 'kind': 'online',
                           'support_threshold': 2}, user)
    db.session.flush()
    proposal = IssueProposal(issue_id=issue.id, statement=f'Voorstel {marker}', created_by_id=user.id, lang='nl')
    db.session.add(proposal)
    values, errors = events.parse_form(_FakeForm(_form(name=f'Event {marker}')))
    assert not errors, errors
    event = events.create(values, user, lang='nl')
    db.session.add(Notification(user_id=user.id, category='reply', event_key=f'k{marker}', in_app=True))
    db.session.flush()
    content_i18n.set_translation(issue, 'title', 'de', f'Titel {marker}', is_machine=True)
    db.session.commit()
    ai_usage.record(f'p{marker}', 'model', SimpleNamespace(usage=SimpleNamespace(input_tokens=1, output_tokens=1)))
    month = metrics.current_month()
    metrics._pending.setdefault(tenants.slug(), {})[month] = 3
    metrics.flush()
    return {'user': user.id, 'email': user.email, 'issue': issue.id, 'event': event.code, 'marker': marker}


def _counts(db, marker):
    """How much of `marker` the active brand's database holds, per kind."""
    from app.models import ContentTranslation, Event, Issue, IssueProposal, Notification, User
    from app import metrics
    ai = sa.table('ai_usage', sa.column('purpose'))
    t = metrics._table()
    return {
        'user': User.query.filter_by(email=f'{marker}@example.org').count(),
        'issue': Issue.query.filter_by(title=f'Vraagstuk {marker}').count(),
        'proposal': IssueProposal.query.filter_by(statement=f'Voorstel {marker}').count(),
        'event': Event.query.filter_by(name=f'Event {marker}').count(),
        'notification': Notification.query.filter_by(event_key=f'k{marker}').count(),
        'translation': ContentTranslation.query.filter_by(text=f'Titel {marker}').count(),
        'ai': db.session.execute(sa.select(sa.func.count()).select_from(ai)
                                 .where(ai.c.purpose == f'p{marker}')).scalar(),
        'page_views': db.session.execute(sa.select(sa.func.count()).select_from(t)
                                         .where(t.c.tenant == tenants.slug(),
                                                t.c.key == 'page_views')).scalar() > 0,
    }


@pytest.fixture
def worlds(app, db, two_brands):
    """A world in each brand, each with its own marker; removed afterwards."""
    from tests.conftest import remove_users
    made = {}
    for brand in ('gu', 'test2'):
        with tenants.activate(brand):
            made[brand] = _world(db, f'{brand}{_uid()}')
    yield made
    for brand in ('gu', 'test2'):
        with tenants.activate(brand):
            db.session.rollback()
            remove_users([made[brand]['user']])
            ai = sa.table('ai_usage', sa.column('purpose'))
            db.session.execute(ai.delete().where(ai.c.purpose == f"p{made[brand]['marker']}"))
            db.session.commit()


# ── 1. nothing of one brand in the other ────────────────────────────────────

def test_what_a_brand_makes_is_only_in_its_own_database(app, db, worlds):
    for brand, other in (('gu', 'test2'), ('test2', 'gu')):
        marker = worlds[brand]['marker']
        with tenants.activate(brand):
            own = _counts(db, marker)
        with tenants.activate(other):
            theirs = _counts(db, marker)
        assert own == {'user': 1, 'issue': 1, 'proposal': 1, 'event': 1, 'notification': 1,
                       'translation': 1, 'ai': 1, 'page_views': True}, (brand, own)
        assert {k: v for k, v in theirs.items() if k != 'page_views'} == dict.fromkeys(
            ['user', 'issue', 'proposal', 'event', 'notification', 'translation', 'ai'], 0), (other, theirs)


def test_what_a_brand_makes_is_not_on_the_pages_of_the_other(app, db, worlds):
    client = app.test_client()
    for brand, base, other_base in (('gu', GU, TEST2), ('test2', TEST2, GU)):
        marker = worlds[brand]['marker']
        # Lists and search.
        own = _get(client, f'/gesprekken?q={marker}', base)
        assert own.status_code == 200 and f'Vraagstuk {marker}' in own.get_data(as_text=True)
        other = _get(client, f'/gesprekken?q={marker}', other_base)
        # The search field repeats the query; the issue itself is not there.
        assert other.status_code == 200 and f'Vraagstuk {marker}' not in other.get_data(as_text=True)
        assert marker not in _get(client, '/gesprekken', other_base).get_data(as_text=True)
        # The event by its code: only on its own brand.
        assert _get(client, f"/{worlds[brand]['event']}", other_base).status_code == 404


def test_the_admin_of_a_brand_sees_only_its_own(app, db, worlds):
    with tenants.activate('gu'):
        gu_admin = _user(db, admin=True).id
    with tenants.activate('test2'):
        test2_admin = _user(db, admin=True).id
    try:
        for admin, base, own, other in ((gu_admin, GU, 'gu', 'test2'), (test2_admin, TEST2, 'test2', 'gu')):
            client = _login(app, admin, base)
            for path in ('/admin', '/moderator?alle=1', '/admin/ai-gebruik'):
                page = _get(client, path, base)
                assert page.status_code == 200, (path, base, page.status_code)
                body = page.get_data(as_text=True)
                assert worlds[other]['marker'] not in body, (path, base)
            assert worlds[own]['email'] in _get(client, '/admin', base).get_data(as_text=True)
    finally:
        from tests.conftest import remove_users
        for brand, admin in (('gu', gu_admin), ('test2', test2_admin)):
            with tenants.activate(brand):
                remove_users([admin])


# ── 2. the same email address on both brands ────────────────────────────────

def test_the_same_email_address_on_both_brands(app, db, two_brands):
    from app.models import User
    from tests.conftest import remove_users
    email = f'same_{_uid()}@example.org'
    made = {}
    for brand, password in (('gu', 'Gu-wachtwoord-1!'), ('test2', 'Test2-wachtwoord-1!')):
        with tenants.activate(brand):
            made[brand] = _user(db, email=email, password=password).id
    try:
        for brand in ('gu', 'test2'):
            with tenants.activate(brand):
                assert User.query.filter_by(email=email).count() == 1
        # Each brand knows only its own password for the address.
        client = app.test_client()
        g.pop('_login_user', None)
        wrong = client.post('/login', base_url=TEST2, data={'email': email, 'password': 'Gu-wachtwoord-1!'})
        assert wrong.status_code != 302 or '/login' in wrong.headers.get('Location', '')
        g.pop('_login_user', None)
        right = client.post('/login', base_url=TEST2, data={'email': email, 'password': 'Test2-wachtwoord-1!'})
        assert right.status_code in (302, 303) and '/login' not in right.headers['Location']
    finally:
        for brand in ('gu', 'test2'):
            with tenants.activate(brand):
                remove_users([made[brand]])


# ── 3. a session of one brand is not valid on the other ─────────────────────

def test_a_session_cookie_of_gu_logs_nobody_in_on_test2(app, db, two_brands):
    from tests.conftest import remove_users
    with tenants.activate('gu'):
        user = _user(db).id
    try:
        client = _login(app, user, GU)
        assert _get(client, '/profile', GU).status_code == 200
        cookie = client.get_cookie(app.config['SESSION_COOKIE_NAME'], domain='localhost')
        other = app.test_client()
        other.set_cookie(app.config['SESSION_COOKIE_NAME'], cookie.value, domain='test2.example')
        page = _get(other, '/profile', TEST2)
        assert page.status_code in (302, 303) and '/login' in page.headers['Location']
    finally:
        with tenants.activate('gu'):
            remove_users([user])


# ── 5. a thread writes in the brand that started it ─────────────────────────

def test_a_thread_started_on_a_brand_writes_in_that_brand(app, db, two_brands):
    from app import ai_usage
    from types import SimpleNamespace
    purpose = f'thread{_uid()}'
    response = SimpleNamespace(usage=SimpleNamespace(input_tokens=2, output_tokens=2))

    def work():
        with app.app_context():
            ai_usage.record(purpose, 'model', response)

    with tenants.activate('test2'):
        tenants.spawn(work, name='test-thread').join(10)
    ai = sa.table('ai_usage', sa.column('purpose'), sa.column('tenant'))
    found = {}
    for brand in ('gu', 'test2'):
        with tenants.activate(brand):
            found[brand] = db.session.execute(sa.select(ai.c.tenant).where(ai.c.purpose == purpose)).scalars().all()
            db.session.execute(ai.delete().where(ai.c.purpose == purpose))
            db.session.commit()
    assert found == {'gu': [], 'test2': ['test2']}


# ── 6. alternately and at the same time ─────────────────────────────────────

def test_alternating_requests_do_not_leak(app, db, worlds):
    client = app.test_client()
    gu, t2 = worlds['gu']['marker'], worlds['test2']['marker']
    for _ in range(10):
        for base, own, other in ((GU, gu, t2), (TEST2, t2, gu)):
            body = _get(client, '/gesprekken', base).get_data(as_text=True)
            assert own in body and other not in body


def test_requests_at_the_same_time_do_not_leak(app, db, worlds):
    gu, t2 = worlds['gu']['marker'], worlds['test2']['marker']
    errors = []

    def visit(base, own, other):
        client = app.test_client()      # its own thread: its own app context per request
        try:
            for _ in range(5):
                body = client.get('/gesprekken', base_url=base).get_data(as_text=True)
                if own not in body or other in body:
                    errors.append((base, own in body, other in body))
        except Exception as exc:  # noqa: BLE001  reported below
            errors.append((base, repr(exc)))

    threads = [threading.Thread(target=visit, args=args)
               for args in [(GU, gu, t2), (TEST2, t2, gu)] * 3]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(60)
    assert errors == []


# ── 7. a broken test2 database: gu works on ─────────────────────────────────

def test_a_broken_test2_database_leaves_gu_working(app, db, worlds):
    broken = sa.create_engine('sqlite:////nonexistent-dir/never/x.sqlite3')
    engines = db._tenant_engines[app]
    working = engines['test2']
    engines['test2'] = {None: broken}
    client = app.test_client()
    try:
        assert _get(client, '/health', TEST2).status_code == 503
        gu_page = _get(client, '/gesprekken', GU)
        assert gu_page.status_code == 200 and worlds['gu']['marker'] in gu_page.get_data(as_text=True)
        assert _get(client, '/health', GU).status_code == 200
    finally:
        engines['test2'] = working
        with tenants.activate('test2'):
            db.session.rollback()


# ── 8. guards ───────────────────────────────────────────────────────────────

def _app_sources():
    for path in sorted(APP_DIR.rglob('*.py')):
        yield path, path.read_text(encoding='utf-8')


def test_no_thread_is_started_outside_tenants():
    """Every thread goes through tenants.spawn, which gives it its brand."""
    found = []
    for path, text in _app_sources():
        if path.name == 'tenants.py':
            continue
        for node in ast.walk(ast.parse(text)):
            if isinstance(node, ast.Attribute) and node.attr in ('Thread', 'Timer') \
                    and isinstance(node.value, ast.Name) and node.value.id == 'threading':
                found.append(f'{path.relative_to(APP_DIR)}:{node.lineno}')
            if isinstance(node, ast.ImportFrom) and node.module in ('threading', 'concurrent.futures', '_thread'):
                names = {a.name for a in node.names}
                if names & {'Thread', 'Timer', 'ThreadPoolExecutor', 'start_new_thread'}:
                    found.append(f'{path.relative_to(APP_DIR)}:{node.lineno}')
    assert found == []


BRAND_NAMES = set(tenants.SETTINGS) | {'SECRET_KEY', 'MULTITENANT'}


def test_no_loose_environment_reads_for_settings_of_a_brand():
    """The settings of a brand come from tenants.setting (and the secret and
    database from app/tenants.py), never from os.environ in the app."""
    found = []
    for path, text in _app_sources():
        if path.name == 'tenants.py':
            continue
        for node in ast.walk(ast.parse(text)):
            key = None
            if isinstance(node, ast.Call):
                func = ast.unparse(node.func)
                if func in ('os.environ.get', 'os.getenv', 'environ.get', 'getenv') and node.args:
                    key = node.args[0]
            elif isinstance(node, ast.Subscript) and ast.unparse(node.value) in ('os.environ', 'environ'):
                key = node.slice
            if isinstance(key, ast.Constant) and key.value in BRAND_NAMES:
                found.append(f'{path.relative_to(APP_DIR)}:{node.lineno} {key.value}')
    assert found == []


def test_no_loose_configuration_reads_for_settings_of_a_brand():
    """config.get('EVENTS') and the like only in app/tenants.py; templates
    neither (config.EVENTS)."""
    names = '|'.join(sorted(tenants.SETTINGS))
    code = re.compile(rf"config(\.get\(|\[)\s*['\"]({names})['\"]")
    template = re.compile(rf"\bconfig\.({names})\b|config\[['\"]({names})['\"]")
    found = [f'{p.relative_to(APP_DIR)}' for p, text in _app_sources()
             if p.name != 'tenants.py' and code.search(text)]
    found += [f'{p.relative_to(APP_DIR)}' for p in (APP_DIR / 'templates').rglob('*.html')
              if template.search(p.read_text(encoding='utf-8'))]
    assert found == []
