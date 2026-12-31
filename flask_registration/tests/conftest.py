"""
conftest.py — gedeelde fixtures voor de GUF auth-testsuite.

Vereisten (pip install):
    pytest>=8.0
    pytest-mock>=3.12
    Flask-Limiter gebruikt memory-storage in tests (geen Redis nodig).

Gebruikt een losse SQLite-bestandsdatabase per testsessie, zodat de echte
(lokale of Neon-)database onaangeroerd blijft.

BELANGRIJK — waarom een bestand i.p.v. ':memory:' of een naderhand
overschreven config: create_app() doet zelf al app.config.from_object(Config)
+ db.init_app(app) + db.create_all()/_migrate_columns()/_ensure_admin_user()/
_seed_forum() binnen zijn eigen functie-body, vóórdat een latere
flask_app.config.from_object(TestConfig)-override kan aangrijpen. Flask-
SQLAlchemy cachet de Engine bij dat eerste gebruik, dus een override ns
create_app() verandert de config-dict wel, maar niet de al-gebonden
database-verbinding — create_app() migreert/seedt dan alsnog tegen de
echte, in .env geconfigureerde database (lokaal: MySQL). DATABASE_URL moet
daarom vóór de allereerste import van config.py al naar een sqlite-pad
wijzen, zodat Config.SQLALCHEMY_DATABASE_URI dat direct oppikt.
"""
import os
import tempfile
import pytest
from itsdangerous import URLSafeTimedSerializer

# One database per process: with pytest-xdist every worker (PYTEST_XDIST_WORKER,
# gw0, gw1, ...) imports this file itself and gets its own file.
_WORKER = os.environ.get("PYTEST_XDIST_WORKER", "main")
_TEST_DB_PATH = tempfile.mktemp(suffix=".sqlite3", prefix=f"guf-test-{_WORKER}-")

# The switch GUF_TEST_DATABASE_URL (a PostgreSQL server, for example
# postgresql://postgres:postgres@127.0.0.1:5432/postgres; the second job of
# .github/workflows/tests.yml): every worker gets a database of its own on
# that server, made here and dropped when the session ends, with the same
# set-up as with SQLite. Without the switch: a SQLite file per worker.
_PG_SERVER_URL = os.environ.get("GUF_TEST_DATABASE_URL", "").strip()
_PG_DB_NAME = None


def _pg_admin(sql):
    """Run one statement on the server's own database (no transaction:
    CREATE and DROP DATABASE cannot run inside one)."""
    import psycopg2
    conn = psycopg2.connect(_PG_SERVER_URL)
    try:
        conn.autocommit = True
        with conn.cursor() as cur:
            cur.execute(sql)
    finally:
        conn.close()


def _pg_database_url():
    global _PG_DB_NAME
    import re
    from urllib.parse import urlsplit, urlunsplit
    _PG_DB_NAME = re.sub(r"\W", "_", f"guf_test_{_WORKER}_{os.getpid()}").lower()
    _pg_admin(f'DROP DATABASE IF EXISTS "{_PG_DB_NAME}"')
    _pg_admin(f'CREATE DATABASE "{_PG_DB_NAME}"')
    parts = urlsplit(_PG_SERVER_URL.replace("postgres://", "postgresql://", 1))
    return urlunsplit(parts._replace(path=f"/{_PG_DB_NAME}"))


def _drop_pg_database():
    if _PG_DB_NAME:
        _pg_admin(f'DROP DATABASE IF EXISTS "{_PG_DB_NAME}" WITH (FORCE)')

# Stel testomgeving in vóór de import van de app — DATABASE_URL wijst al
# hier naar het sqlite-testbestand (leeg zou terugvallen op de MySQL-branch
# in config._build_db_url()).
os.environ.setdefault("SECRET_KEY", "test-secret-do-not-use-in-prod")
os.environ["GUF_ENV"] = "test"   # not production, also on PostgreSQL (app/__init__.py)
os.environ["DATABASE_URL"] = _pg_database_url() if _PG_SERVER_URL else f"sqlite:///{_TEST_DB_PATH}"
os.environ.setdefault("RESEND_API_KEY", "fake")
os.environ.setdefault("ANTHROPIC_API_KEY", "fake")
os.environ.setdefault("GOOGLE_CLIENT_ID", "fake-client-id")
os.environ.setdefault("GOOGLE_CLIENT_SECRET", "fake-client-secret")


# No test reaches the network: the suite runs the same on a Mac and on a
# GitHub runner, and never calls a real service (Anthropic, Resend, Google,
# OWID, Eurostat). A connection to anything but this machine is refused, and
# the test that made it fails (_no_network below), also when the code under
# test catches the error. The demo servers of the browser tests run on
# 127.0.0.1 in processes of their own.
import socket as _socket

_REAL_CONNECT = _socket.socket.connect
_NETWORK_ATTEMPTS = []


def _local(address):
    host = address[0] if isinstance(address, tuple) else address
    return not isinstance(host, str) or host in ("localhost", "::1") or host.startswith("127.")


def _guarded_connect(sock, address):
    if sock.family == getattr(_socket, "AF_UNIX", None) or _local(address):
        return _REAL_CONNECT(sock, address)
    _NETWORK_ATTEMPTS.append(address)
    raise OSError(f"tests may not use the network (connection to {address!r})")


_socket.socket.connect = _guarded_connect


@pytest.fixture(autouse=True)
def _no_network(monkeypatch):
    """Resend is never called: with RESEND_API_KEY=fake a mail used to go to
    api.resend.com and come back refused. The stand-in fails the same way, so
    send_email still returns False. A test that wants a mail to succeed mocks
    app.mail.send_email, as before."""
    import resend

    def _refused(params):
        raise RuntimeError("Resend is not called in tests")
    monkeypatch.setattr(resend.Emails, "send", staticmethod(_refused))
    del _NETWORK_ATTEMPTS[:]
    yield
    if _NETWORK_ATTEMPTS:
        attempts = list(_NETWORK_ATTEMPTS)
        del _NETWORK_ATTEMPTS[:]
        pytest.fail(f"the test tried to reach the network: {attempts}")


# The functions the autouse fixtures below replace, for a test that needs the real one.
ORIGINALS = {}


@pytest.fixture(autouse=True)
def _no_background_translations(monkeypatch):
    """Multilingual phase 2a: the suite runs with ANTHROPIC_API_KEY=fake, so
    without this every new issue or proposal would start a background thread
    that calls the real AI, and the tick's safety net would too. Off for every
    test; tests/test_content_jobs.py runs the jobs itself with a fake client."""
    from app import content_jobs
    ORIGINALS.setdefault('content_jobs._start', content_jobs._start)
    monkeypatch.setattr(content_jobs, '_start', lambda app, keys: None)
    monkeypatch.setattr(content_jobs, 'ai_available', lambda app=None: False)


@pytest.fixture(autouse=True)
def _ai_answers(monkeypatch):
    """The hourly check whether the AI answers (ai_usage.check, one call per
    tick) says yes without calling; tests/test_judge_queue.py runs the real one."""
    from app import ai_usage
    ORIGINALS.setdefault('ai_usage.check', ai_usage.check)
    monkeypatch.setattr(ai_usage, 'check', lambda client=None: ai_usage.OK)


@pytest.fixture(autouse=True)
def _no_country_step(request, monkeypatch):
    """The one-time step "Which country do you live in?" (app/user_country.py)
    is off in every test, so a member of Wikipolitics made by a test goes
    straight to the page it asks for. A test of the step itself is marked
    @pytest.mark.country_step and gets the real one."""
    if request.node.get_closest_marker('country_step'):
        return
    from app import user_country
    monkeypatch.setattr(user_country, 'needs_step', lambda user: False)


def pytest_configure(config):
    config.addinivalue_line('markers', 'country_step: the test runs with the real one-time country step')


@pytest.fixture(autouse=True)
def _no_rejected_charts():
    """Background figures (step 1i): the memory of charts no issue can use
    (owid_rejected_slugs) is shared by every issue, so a chart one test
    rejected would be left out of the next test's search. Every test starts
    with it empty."""
    from flask import has_app_context
    if has_app_context():
        from app import db
        from app.models import OwidRejectedSlug
        try:
            if OwidRejectedSlug.query.first() is not None:
                OwidRejectedSlug.query.delete()
                db.session.commit()
        except Exception:   # a test with its own app and database
            db.session.rollback()
    yield


@pytest.fixture(autouse=True)
def _fresh_request_state():
    """Every test starts as a new request would: an empty flask.g and an empty
    database session.

    The whole session runs in one app context (the app fixture), and a test
    client request reuses it, so flask.g and the scoped database session
    outlive requests and tests:
    - g: what a request leaves there (Flask-Login's user in g._login_user,
      Flask-Babel's locale, the translation cache of content_i18n) leaked into
      the next test; a user that test deleted or expunged then broke it
      (DetachedInstanceError), a cached locale or translation was stale.
    - the identity map: bulk deletes (synchronize_session=False, raw SQL in
      purge and cleanup) leave the objects of deleted rows in it, and SQLite
      hands their ids out again: a new QualityAward or User then collides
      with a stale one ("Identity map already had an identity", followed by a
      DetachedInstanceError). Some files cleared it themselves
      (test_delete_issue._clean_session); now every test does."""
    from flask import g, has_app_context
    if has_app_context():
        for key in list(vars(g)):
            g.pop(key, None)
        from app import db as _db
        _db.session.rollback()
        _db.session.expunge_all()
    yield


# The limiter as the session app left it (set by the app fixture).
_LIMITER_STATE = {}


@pytest.fixture(autouse=True)
def _fresh_rate_limits_for_every_test(request):
    """Every test starts with the session's limiter and empty counters.

    - The limiter is one object for the whole process, and create_app()
      binds it to the new app's storage. Tests that build an app of their
      own (test_auth, test_verify_bypass, test_rate_limit_storage and
      others) left it pointing at their database, deleted afterwards: later
      tests failed with "no such table: rate_limit_counters". For a test on
      the session app it is put back as it was after that app was built
      (_LIMITER_STATE); a test with its own app keeps the limiter its app set.
    - The counters count per IP (every test request comes from 127.0.0.1)
      or per user, across tests: a test that adds a sixth fact within a
      minute of other tests got the 429 handler's flash and redirect instead
      of its action. Several files reset them themselves; now every test does.
    Only for tests that use the app (no app is built for the others)."""
    if 'app' in request.fixturenames:
        test_app = request.getfixturevalue('app')
        from sqlalchemy.exc import OperationalError
        from app import limiter
        if _LIMITER_STATE and test_app is _LIMITER_STATE.get('_session_app'):
            state = {k: v for k, v in _LIMITER_STATE.items() if k != '_session_app'}
            vars(limiter).clear()
            vars(limiter).update(state)
        try:
            limiter.reset()
        except (AssertionError, OperationalError):
            pass   # a limiter without storage (RATELIMIT_ENABLED off): nothing to reset
        # The counters of the other brands (test2) are in their own database: empty them too.
        from sqlalchemy.exc import DBAPIError
        storage = getattr(limiter, '_storage', None)
        for slug, engine in list(getattr(storage, '_engines', {}).items()):
            if slug is None:
                continue
            try:
                with engine.begin() as conn:
                    conn.execute(storage._table.delete())
            except DBAPIError:
                pass   # its database is gone (a test with a brand of its own)
    yield


def _forget_deleted_users():
    """A safety net for the tests: many cleanups delete a User straight away
    (db.session.delete), without the app's own route (quality.detach_user).
    SQLite does not enforce the foreign keys and reuses ids, so a user's
    notifications, proposal read stamps and voluntary answers were left behind and a later user
    with the same id got them (seen with pytest-xdist, where every worker has
    its own order). Postgres would refuse such a delete; here those rows go
    with the user."""
    from sqlalchemy import event
    from app.models import IssueProposalRead, IssueRead, Notification, ParticipantProfile, User

    @event.listens_for(User, 'before_delete')
    def _before_delete(_mapper, connection, target):
        for table in (Notification.__table__, IssueProposalRead.__table__, IssueRead.__table__,
                      ParticipantProfile.__table__):
            connection.execute(table.delete().where(table.c.user_id == target.id))


@pytest.fixture(scope="session")
def app():
    """Maak één Flask-app voor de hele testsessie, met een losse SQLite-file."""
    from config import Config

    class TestConfig(Config):
        TESTING = True
        WTF_CSRF_ENABLED = False          # CSRF uitschakelen in tests
        RATELIMIT_ENABLED = False          # Flask-Limiter uitschakelen
        SECRET_KEY = "test-secret-do-not-use-in-prod"
        SERVER_NAME = "localhost"
        BACKGROUND_FIGURES = False         # tests of that track switch it on themselves
        EUROSTAT_FIGURES = False           # idem (step 3b)

    flask_app = create_app_for_tests(TestConfig)
    _forget_deleted_users()
    from app import limiter
    _LIMITER_STATE.update(vars(limiter), _session_app=flask_app)

    with flask_app.app_context():
        yield flask_app
        from app import db as _db
        _db.session.remove()
        _db.drop_all()
        _db.engine.dispose()   # no open connection left: PostgreSQL drops the database below

    # Opruimen: het sqlite-bestand (of de PostgreSQL-database) weggooien na afloop van de testsessie.
    if os.path.exists(_TEST_DB_PATH):
        os.remove(_TEST_DB_PATH)
    _drop_pg_database()


def create_app_for_tests(test_config_cls):
    """
    create_app() zelf doet al db.create_all()/_migrate_columns()/
    _ensure_admin_user()/_seed_forum() vóórdat wij enige kans hebben iets te
    overschrijven — met DATABASE_URL al goedgezet (zie boven) gebeurt dat nu
    correct tegen het sqlite-testbestand, dus we hoeven hier alleen nog de
    overige TestConfig-vlaggen (CSRF, rate-limiting) na te zetten.
    """
    from app import create_app, limiter
    # The limiter is one object for the process, and init_app keeps its
    # previous `enabled` when the app's config does not say
    # (config.setdefault(ENABLED, self.enabled)). A test with an app of its
    # own and RATELIMIT_ENABLED False (test_auth, test_verify_bypass,
    # test_username) that ran before this one left it disabled, without
    # storage: limiter.reset() then failed in every later test. The session
    # app starts from the constructor's default.
    limiter.enabled = True
    flask_app = create_app()
    flask_app.config.from_object(test_config_cls)
    return flask_app


# ── A second brand, test2 (multi-tenant step 1) ─────────────────────────────
# Only in the tests: a brand with a database of its own (a SQLite file per
# worker, or a database of its own on the PostgreSQL server) and a secret of
# its own. The database is made once per worker; `two_brands` switches
# MULTITENANT on for one test, with gu and test2 in the register.
TEST2_SECRET = "test2-secret-do-not-use-in-prod"
_TEST2_DB_PATH = tempfile.mktemp(suffix=".sqlite3", prefix=f"guf-test2-{_WORKER}-")


def _test2_brand():
    from types import MappingProxyType
    from app import tenants
    return tenants.Tenant(slug="test2", primary_domain="test2.example",
                          other_domains=("www.test2.example",),
                          database_env="TEST2_DATABASE_URL", secret_env="TEST2_SECRET_KEY",
                          settings=MappingProxyType({
                              "EVENTS": True, "SITE_NAME": "Test Two", "SITE_SHORT_NAME": "Test Two",
                              "COLORS": {"primary": "#2f6f4f", "accent": "#c0582a", "accent2": "#6b4c9a"},
                              "STYLE_ELEMENT": {"shape": "dots", "colors": ("#2f6f4f", "#c0582a", "#6b4c9a")}}))


def _use_two_brands():
    from app import tenants
    tenants.set_source(lambda: (tenants._code_source()[0], _test2_brand()))


def _brand_database(app, slug, suffix, db_env, secret_env, secret, path, source):
    """Make the database of a brand of the tests, with every table, as
    `flask migreren --tenant <slug>`; returns how to throw it away."""
    from app import tenants
    pg_name = None
    if _PG_SERVER_URL:
        from urllib.parse import urlsplit, urlunsplit
        pg_name = f"{_PG_DB_NAME}_{suffix}"
        _pg_admin(f'DROP DATABASE IF EXISTS "{pg_name}"')
        _pg_admin(f'CREATE DATABASE "{pg_name}"')
        parts = urlsplit(_PG_SERVER_URL.replace("postgres://", "postgresql://", 1))
        url = urlunsplit(parts._replace(path=f"/{pg_name}"))
    else:
        url = f"sqlite:///{path}"
    os.environ[db_env] = url
    os.environ[secret_env] = secret
    tenants.set_source(source)
    app.config["MULTITENANT"] = True
    try:
        from app import migrations
        with tenants.activate(slug):
            migrations.migrate_current()
    finally:
        app.config["MULTITENANT"] = False
        tenants.set_source(None)

    def drop():
        from app import db as _db
        for engine in _db._tenant_engines.get(app, {}).get(slug, {}).values():
            engine.dispose()
        if os.path.exists(path):
            os.remove(path)
        if pg_name:
            _pg_admin(f'DROP DATABASE IF EXISTS "{pg_name}" WITH (FORCE)')
    return url, drop


@pytest.fixture(scope="session")
def test2_database(app):
    """The database of test2, with every table, once per worker."""
    from app import tenants
    url, drop = _brand_database(app, "test2", "t2", "TEST2_DATABASE_URL", "TEST2_SECRET_KEY", TEST2_SECRET,
                                _TEST2_DB_PATH, lambda: (tenants._code_source()[0], _test2_brand()))
    yield url
    drop()


# ── Wikipolitics (step 3b) ──────────────────────────────────────────────────
# The entry of tenants.wikipolitics(), with a database of its own per worker.
# `wikipolitics` switches MULTITENANT on for one test, with gu and wp.
WP_SECRET = "wp-secret-do-not-use-in-prod"
_WP_DB_PATH = tempfile.mktemp(suffix=".sqlite3", prefix=f"guf-wp-{_WORKER}-")
WP = "http://wikipolitics.nl"


def _use_wikipolitics():
    from app import tenants
    tenants.set_source(lambda: (tenants._code_source()[0], tenants.wikipolitics()))


@pytest.fixture(scope="session")
def wp_database(app):
    """The database of Wikipolitics, with every table, once per worker."""
    from app import tenants
    url, drop = _brand_database(app, "wp", "wp", "DATABASE_URL_WP", "SECRET_KEY_WP", WP_SECRET,
                                _WP_DB_PATH, lambda: (tenants._code_source()[0], tenants.wikipolitics()))
    yield url
    drop()


@pytest.fixture()
def wikipolitics(app, wp_database, monkeypatch):
    """MULTITENANT on for this test, with gu and Wikipolitics in the register."""
    from app import db as _db, tenants
    _use_wikipolitics()
    monkeypatch.setitem(app.config, "MULTITENANT", True)
    yield tenants.wikipolitics()
    _use_wikipolitics()
    tenants._broken.clear()
    for brand in ("gu", "wp"):
        with tenants.activate(brand):
            _db.session.rollback()
            _db.session.expunge_all()
    tenants.set_source(None)


@pytest.fixture()
def two_brands(app, test2_database, monkeypatch):
    """MULTITENANT on for this test, with gu and test2 in the register."""
    from app import db as _db, tenants
    _use_two_brands()
    monkeypatch.setitem(app.config, "MULTITENANT", True)
    yield _test2_brand()
    _use_two_brands()      # a test may have changed the register
    tenants._broken.clear()
    for brand in ("gu", "test2"):
        with tenants.activate(brand):
            _db.session.rollback()
            _db.session.expunge_all()
    tenants.set_source(None)


@pytest.fixture()
def client(app):
    """Geeft een Flask-testclient terug."""
    return app.test_client()


@pytest.fixture()
def db(app):
    """Geeft de SQLAlchemy-db terug en rolt elke test terug."""
    from app import db as _db
    yield _db
    _db.session.rollback()


@pytest.fixture()
def new_user(db):
    """
    Helperfixture: maak een niet-geverifieerde gebruiker aan en verwijder hem
    na de test.  Gebruik deze fixture als bouwsteen in individuele tests.
    """
    from app import bcrypt
    from app.models import User

    user = User(
        username="test_gebruiker",
        first_name="Test",
        last_name="Gebruiker",
        email="test@example.com",
        password_hash=bcrypt.generate_password_hash("Sterk1!ww").decode("utf-8"),
        linkedin_url="https://www.linkedin.com/in/testgebruiker",
        verified=False,
    )
    db.session.add(user)
    db.session.commit()
    yield user

    # Teardown — verwijder als de test de user nog niet verwijderd heeft
    existing = db.session.get(User, user.id)
    if existing:
        db.session.delete(existing)
        db.session.commit()


@pytest.fixture()
def verified_user(db):
    """Geverifieerde gebruiker zonder Google-koppeling."""
    from app import bcrypt
    from app.models import User

    user = User(
        username="vera_verified",
        first_name="Vera",
        last_name="Verified",
        email="vera@example.com",
        password_hash=bcrypt.generate_password_hash("Sterk1!ww").decode("utf-8"),
        linkedin_url="https://www.linkedin.com/in/veraverified",
        verified=True,
    )
    db.session.add(user)
    db.session.commit()
    yield user

    existing = db.session.get(User, user.id)
    if existing:
        db.session.delete(existing)
        db.session.commit()


def make_verify_token(email: str, secret_key: str = "test-secret-do-not-use-in-prod") -> str:
    """Genereer een geldig e-mailverificatietoken (zelfde logica als utils.py)."""
    s = URLSafeTimedSerializer(secret_key)
    return s.dumps(email, salt="email-verify")


def make_reset_token(email: str, secret_key: str = "test-secret-do-not-use-in-prod") -> str:
    """Genereer een geldig wachtwoordresettoken."""
    s = URLSafeTimedSerializer(secret_key)
    return s.dumps(email, salt="password-reset")


def remove_events_of(user_ids):
    """The events these users made, with their issues, fully (events step 1m).
    For make_user fixtures: SQLite reuses ids, so a later user with the same
    id would otherwise inherit the event (and see the choice Event)."""
    from app import db, events, issues
    from app.models import Event, Issue
    left = [e for (e,) in db.session.query(Event.id).filter(Event.created_by_id.in_(list(user_ids)))]
    if not left:
        return
    for issue in Issue.query.filter(Issue.event_id.in_(left)).all():
        issues.purge(issue, commit=False)
    events._remove(left)
    db.session.commit()


def remove_users(made):
    """Remove these test users and everything they made, with the app's own
    delete functions (issues.purge, the forum's _delete_thread), in the order
    the foreign keys need: PostgreSQL enforces them (GUF_TEST_DATABASE_URL),
    and SQLite reuses ids, so nothing may be left for a later user."""
    from app import db, issues
    from app.models import Issue, IssueFollow, Post, Thread, User
    made = list(made)
    if not made:
        return
    from app import quality
    from app.routes.forum import _delete_thread
    db.session.rollback()
    # The issues of these users go with the app's own full delete
    # (issues.purge: proposals, posts, notifications, read stamps, reports),
    # in the order PostgreSQL's foreign keys need.
    from app.models import Event
    event_ids = {e for (e,) in db.session.query(Event.id).filter(Event.created_by_id.in_(made))}
    for issue in Issue.query.filter(Issue.created_by_id.in_(made)).all():
        event_ids.add(issue.event_id)
        issues.purge(issue, commit=False)
    db.session.commit()
    for tid in [t.id for t in Thread.query.join(Post).filter(Post.user_id.in_(made)).distinct()]:
        _delete_thread(db.session.get(Thread, tid))
    IssueFollow.query.filter(IssueFollow.user_id.in_(made)).delete(synchronize_session=False)
    from app import events as _events
    _events.delete_empty([e for e in event_ids if e])
    db.session.commit()
    # An event of these users that still has issues of someone else: delete it
    # fully (events step 1m), or a later user with the same id inherits it.
    from app import issues as _issues
    left = [e for (e,) in db.session.query(Event.id).filter(Event.created_by_id.in_(made))]
    for issue in Issue.query.filter(Issue.event_id.in_(left)).all() if left else []:
        _issues.purge(issue, commit=False)
    _events._remove(left)
    db.session.commit()
    from app import issue_proposals as _ip
    for uid in made:
        _events.delete_requests_for(uid)   # events step 1g: requests to organise events
    from app.models import ModerationAction
    ModerationAction.query.filter(ModerationAction.target_type == 'user', ModerationAction.target_id.in_(made)) \
        .delete(synchronize_session=False)
    for uid in made:
        user = db.session.get(User, uid)
        if user is None:
            continue   # the test removed it itself
        quality.detach_user(uid)
        _ip.delete_reads(user_id=uid)     # what they read of other proposals
        db.session.delete(user)
    db.session.commit()
    db.session.expunge_all()  # SQLite hergebruikt id's; geen achtergebleven objecten
