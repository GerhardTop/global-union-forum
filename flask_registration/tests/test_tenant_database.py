"""Multi-tenant step 1, part D: a database of its own per brand.

gu keeps the database of the configuration with its own pool; test2 (only
in the tests, tests/conftest.py) has a database of its own with a small
pool. db.session, Model.query, db.engine and db.create_all follow the brand;
so do the rate limit counters. The start prepares every brand; a failure of
another brand than gu gives only that brand a 503. /health checks only the
brand's own database, and on an unknown domain only says that the app runs.
"""
import dataclasses
import importlib.util
import pathlib
import sys
import types
import uuid

import pytest
import sqlalchemy as sa
from werkzeug.test import create_environ

from app import tenants

ROOT = pathlib.Path(__file__).resolve().parent.parent


def _uid():
    return uuid.uuid4().hex[:10]


def test_each_brand_has_its_own_engine_and_gu_keeps_its_own(app, db, two_brands):
    gu_base = db._app_engines[app][None]
    with tenants.activate('gu'):
        assert db.engine is gu_base
    with tenants.activate('test2'):
        test2 = db.engine
    assert test2 is not gu_base
    assert str(test2.url) != str(gu_base.url)
    if test2.dialect.name == 'postgresql':
        assert test2.pool.size() == tenants.TENANT_POOL['pool_size']
        assert test2.pool._max_overflow == tenants.TENANT_POOL['max_overflow']
        assert gu_base.pool.size() == app.config['SQLALCHEMY_ENGINE_OPTIONS'].get('pool_size', 5)


def test_without_multitenant_the_engine_is_gus(app, db):
    assert db.engine is db._app_engines[app][None]


def test_the_session_and_queries_follow_the_brand(app, db, two_brands):
    from app.models import User
    name = f't2_{_uid()}'
    with tenants.activate('test2'):
        user = User(email=f'{name}@example.org', first_name='T', last_name='Two', username=name,
                    password_hash='x')
        db.session.add(user)
        db.session.commit()
        assert User.query.filter_by(username=name).count() == 1
        assert db.session.execute(sa.select(User.id).where(User.username == name)).scalar() is not None
    with tenants.activate('gu'):
        assert User.query.filter_by(username=name).count() == 0
    with tenants.activate('test2'):
        db.session.delete(User.query.filter_by(username=name).one())
        db.session.commit()


def test_create_all_made_every_table_in_the_brands_database(app, db, two_brands):
    with tenants.activate('test2'):
        tables = set(sa.inspect(db.engine).get_table_names())
    assert set(db.metadata.tables) <= tables


def test_no_database_without_a_brand(app, db, two_brands):
    with pytest.raises(tenants.NoTenant):
        db.session.execute(sa.text('SELECT 1'))
    with pytest.raises(tenants.NoTenant):
        db.engine


def test_one_app_context_has_a_session_per_brand_and_teardown_removes_them_all(app, db, two_brands):
    from flask_sqlalchemy.session import _app_ctx_id
    with app.app_context():
        inner = _app_ctx_id()
        with tenants.activate('gu'):
            gu_session = db.session()
        with tenants.activate('test2'):
            test2_session = db.session()
        assert gu_session is not test2_session
        registry = db.session.registry.registry
        ctx_keys = [k for k in registry if isinstance(k, tuple) and k[0] == inner]
        assert sorted(k[1] for k in ctx_keys) == ['gu', 'test2']
    # Leaving the app context removed the sessions of both brands.
    assert not any(k in db.session.registry.registry for k in ctx_keys)


def test_demo_content_only_where_the_brand_has_it(app, db, two_brands):
    from app.models import Thread
    with tenants.activate('gu'):
        assert Thread.query.filter_by(is_demo=True).count() > 0
    with tenants.activate('test2'):
        assert Thread.query.filter_by(is_demo=True).count() == 0


# ── rate limit counters ─────────────────────────────────────────────────────

def test_rate_limit_counters_live_in_the_brands_database(app, db, two_brands, tmp_path):
    from app.rate_limit_storage import SQLStorage
    storage = SQLStorage(f'sqlite:///{tmp_path / "gu-limits.sqlite3"}')
    key = f'test-{_uid()}'
    with app.test_request_context('/', environ_overrides={tenants.ENVIRON_KEY: 'gu'}):
        assert storage.incr(key, 60) == 1
        assert storage.incr(key, 60) == 2
    with app.test_request_context('/', environ_overrides={tenants.ENVIRON_KEY: 'test2'}):
        assert storage.get(key) == 0
        assert storage.incr(key, 60) == 1
        assert storage._engine is not storage._engines[None]
        assert storage._engine.url.render_as_string(hide_password=False) == tenants.database_url(two_brands)
    with app.test_request_context('/', environ_overrides={tenants.ENVIRON_KEY: 'gu'}):
        assert storage.get(key) == 2
    with app.test_request_context('/', environ_overrides={tenants.ENVIRON_KEY: 'test2'}):
        storage.clear(key)
    for engine in storage.all_engines():
        engine.dispose()


# ── after the fork ──────────────────────────────────────────────────────────

def test_after_the_fork_every_engine_is_disposed(app, db, two_brands, monkeypatch, tmp_path):
    from app import limiter
    from app.rate_limit_storage import SQLStorage
    storage = SQLStorage(f'sqlite:///{tmp_path / "fork-limits.sqlite3"}')
    with app.test_request_context('/', environ_overrides={tenants.ENVIRON_KEY: 'test2'}):
        storage.get('x')     # makes the engine of test2
        test2_engine = db.engine
    monkeypatch.setattr(limiter, '_storage', storage)
    monkeypatch.setattr(limiter, 'enabled', True)
    monkeypatch.setitem(sys.modules, 'run', types.SimpleNamespace(app=app))
    spec = importlib.util.spec_from_file_location('gunicorn_conf_test', ROOT / 'gunicorn.conf.py')
    conf = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(conf)
    disposed = []
    for engine in db.all_engines(app) + storage.all_engines():
        monkeypatch.setattr(engine, 'dispose', lambda close=True, _e=engine: disposed.append(_e))
    conf.post_fork(None, None)
    assert db._app_engines[app][None] in disposed
    assert test2_engine in disposed
    assert all(engine in disposed for engine in storage.all_engines())
    assert len(storage.all_engines()) == 2


# ── the start ───────────────────────────────────────────────────────────────

@pytest.fixture
def broken_brand(app, two_brands, monkeypatch, tmp_path):
    """A brand test3 whose database cannot be opened."""
    test3 = dataclasses.replace(two_brands, slug='test3', primary_domain='test3.example', other_domains=(),
                                database_env='TEST3_DATABASE_URL', secret_env='TEST3_SECRET_KEY')
    gu, test2 = tenants.get('gu'), tenants.get('test2')
    tenants.set_source(lambda: (gu, test2, test3))
    monkeypatch.setenv('TEST3_DATABASE_URL', f'sqlite:///{tmp_path}/missing/dir/x.sqlite3')
    monkeypatch.setenv('TEST3_SECRET_KEY', 'test3-secret-do-not-use-in-prod')
    yield test3
    tenants._broken.pop('test3', None)
    import app as app_module
    app_module.db._tenant_engines.get(app, {}).pop('test3', None)


def test_a_broken_brand_gets_503_and_gu_goes_on(app, client, db, broken_brand, monkeypatch):
    import app as app_module
    from app import mail as app_mail
    reported = []
    monkeypatch.setattr(app_mail, 'report_error', lambda exc, task=None: reported.append((tenants.slug(), task)))
    app_module._prepare_brands(app)
    assert tenants.is_broken('test3')
    assert not tenants.is_broken('gu') and not tenants.is_broken('test2')
    assert reported == [('test3', 'start of brand test3')]
    assert client.get('/', base_url='http://test3.example').status_code == 503
    assert client.get('/health', base_url='http://test3.example').status_code == 503
    assert client.get('/').status_code == 200
    assert client.get('/health').status_code == 200
    assert client.get('/health', base_url='http://test2.example').status_code == 200


def test_a_failure_of_gu_stops_the_start(app, two_brands, monkeypatch):
    import app as app_module

    def boom():
        if tenants.slug() == 'gu':
            raise RuntimeError('gu failed')

    monkeypatch.setattr(app_module, '_prepare_database', boom)
    with pytest.raises(RuntimeError):
        app_module._prepare_brands(app)


def test_the_start_prepares_only_gu_without_multitenant(app):
    assert [b.slug for b in tenants.started(app)] == ['gu']


# ── /health ─────────────────────────────────────────────────────────────────

def test_health_checks_only_the_brands_own_database(app, client, db, two_brands, monkeypatch):
    broken = sa.create_engine('sqlite:////nonexistent-dir/never/x.sqlite3')
    monkeypatch.setitem(db._tenant_engines[app], 'test2', {None: broken})
    try:
        assert client.get('/health', base_url='http://test2.example').status_code == 503
        assert client.get('/health').status_code == 200
    finally:
        with tenants.activate('test2'):
            db.session.rollback()


def test_health_on_an_unknown_domain_only_says_the_app_runs():
    def inner(environ, start_response):     # the app with its database: never reached
        raise AssertionError('the app was called')

    check = tenants.HostCheck(inner, production=True)
    status = []
    body = b''.join(check(create_environ('/health', base_url='https://unknown.example'),
                          lambda s, h: status.append(s)))
    assert status == ['200 OK'] and body == b'{"status":"ok"}'
