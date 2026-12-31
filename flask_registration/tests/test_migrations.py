"""Multi-tenant step 2, part B: migrations out of the start.

`flask --app run migreren --alle` / `--tenant <slug>` migrates the database
of a brand: tables, columns, backfills, demo content where the brand has it,
the rate limit table; exit code 0, or another on a failure. MIGRATE_AT_START
(default on) keeps migrating at the start; off, the start only checks the
schema: a brand whose schema is not complete gets a 503, and for gu the start
stops. On PostgreSQL an advisory lock per brand makes two runs at once safe.
"""
import dataclasses
import pathlib
import subprocess
import sys
import threading
import time

import pytest
import sqlalchemy as sa

from app import migrations, tenants

ROOT = pathlib.Path(__file__).resolve().parent.parent


@pytest.fixture
def test3(app, db, two_brands, monkeypatch, tmp_path):
    """A brand test3 with an empty database of its own (a SQLite file)."""
    brand = dataclasses.replace(two_brands, slug='test3', primary_domain='test3.example', other_domains=(),
                                database_env='TEST3_DATABASE_URL', secret_env='TEST3_SECRET_KEY')
    gu, test2 = tenants.get('gu'), tenants.get('test2')
    tenants.set_source(lambda: (gu, test2, brand))
    monkeypatch.setenv('TEST3_DATABASE_URL', f'sqlite:///{tmp_path}/test3.sqlite3')
    monkeypatch.setenv('TEST3_SECRET_KEY', 'test3-secret-do-not-use-in-prod')
    yield brand
    tenants._broken.pop('test3', None)
    with tenants.activate('test3'):
        db.session.rollback()
    for engine in db._tenant_engines.get(app, {}).pop('test3', {}).values():
        engine.dispose()


def _tables(db, slug):
    with tenants.activate(slug):
        return set(sa.inspect(db.engine).get_table_names())


def _cli(app, *args):
    return app.test_cli_runner().invoke(args=['migreren', *args])


def test_migrate_one_brand_makes_its_whole_schema(app, db, test3):
    assert _tables(db, 'test3') == set()
    result = _cli(app, '--tenant', 'test3')
    assert result.exit_code == 0, result.output
    assert 'test3: migrated' in result.output
    tables = _tables(db, 'test3')
    assert set(db.metadata.tables) <= tables and 'rate_limit_counters' in tables
    with tenants.activate('test3'):
        assert migrations.schema_problems() == []
        from app.models import Thread
        assert Thread.query.filter_by(is_demo=True).count() == 0     # test3 has no demo content
    # Again: nothing left to do, still exit code 0.
    assert _cli(app, '--tenant', 'test3').exit_code == 0


def test_migrate_all_brands(app, db, test3):
    result = _cli(app, '--alle')
    assert result.exit_code == 0, result.output
    assert [line.split(':')[0] for line in result.output.splitlines()
            if line.endswith(': migrated')] == ['gu', 'test2', 'test3']
    with tenants.activate('test3'):
        assert migrations.schema_problems() == []


def test_a_failure_gives_an_exit_code_other_than_0(app, db, test3, monkeypatch, tmp_path):
    monkeypatch.setenv('TEST3_DATABASE_URL', f'sqlite:///{tmp_path}/missing/dir/x.sqlite3')
    result = _cli(app, '--alle')
    assert result.exit_code != 0
    assert 'test3: FAILED' in result.output and 'gu: migrated' in result.output


# ── the start ───────────────────────────────────────────────────────────────

def test_with_migrate_at_start_off_the_start_only_checks(app, db, test3, monkeypatch, caplog):
    monkeypatch.setitem(app.config, 'MIGRATE_AT_START', False)
    monkeypatch.setattr(migrations, 'command_running', lambda argv=None: False)
    caplog.set_level('ERROR')
    migrations.start(app)
    assert _tables(db, 'test3') == set()             # nothing migrated
    assert tenants.is_broken('test3')
    assert not tenants.is_broken('gu') and not tenants.is_broken('test2')
    assert any('test3' in r.getMessage() and 'migreren --tenant test3' in r.getMessage()
               for r in caplog.records)
    client = app.test_client()
    assert client.get('/', base_url='http://test3.example').status_code == 503
    assert client.get('/health').status_code == 200


def test_with_migrate_at_start_off_an_incomplete_gu_stops_the_start(app, db, two_brands, monkeypatch):
    monkeypatch.setitem(app.config, 'MIGRATE_AT_START', False)
    monkeypatch.setattr(migrations, 'command_running', lambda argv=None: False)
    monkeypatch.setattr(migrations, 'schema_problems',
                        lambda: ['users.missing_column'] if tenants.slug() == 'gu' else [])
    with pytest.raises(migrations.SchemaIncomplete):
        migrations.start(app)


def test_the_schema_check_finds_a_missing_column(app, db, test3):
    assert _cli(app, '--tenant', 'test3').exit_code == 0
    with tenants.activate('test3'):
        with db.engine.begin() as conn:
            conn.execute(sa.text('ALTER TABLE users DROP COLUMN lang'))
        db.engine.dispose()
        assert migrations.schema_problems() == ['users.lang']


def test_with_migrate_at_start_on_the_start_migrates(app, db, test3):
    migrations.start(app)
    with tenants.activate('test3'):
        assert migrations.schema_problems() == []


def test_the_migrate_command_itself_is_not_stopped_by_the_check():
    assert migrations.command_running(['/venv/bin/flask', '--app', 'run', 'migreren', '--alle'])
    assert not migrations.command_running(['/venv/bin/flask', '--app', 'run', 'tenants', 'list'])
    assert not migrations.command_running(['/venv/bin/gunicorn', 'run:app'])


def test_migrate_at_start_is_on_by_default():
    text = (ROOT / 'config.py').read_text()
    assert 'MIGRATE_AT_START = os.environ.get("MIGRATE_AT_START", "1").strip() != "0"' in text


# ── the lock ────────────────────────────────────────────────────────────────

def test_two_runs_at_the_same_time_are_safe(app, db, test3):
    results = []

    def run():
        with app.app_context():
            results.append(migrations.run(['test3'], echo=lambda line: None))

    threads = [threading.Thread(target=run) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(120)
    assert results == [[], []]
    with tenants.activate('test3'):
        assert migrations.schema_problems() == []


def test_postgresql_holds_an_advisory_lock_per_brand_while_migrating(app, db, two_brands, monkeypatch):
    import app as app_module
    with tenants.activate('test2'):
        engine = db.engine
    if engine.dialect.name != 'postgresql':
        assert migrations.lock_key('test2') != migrations.lock_key('gu')
        return   # SQLite has one writer; the lock is for PostgreSQL (the second job on GitHub)
    seen = []

    def prepare():
        with engine.connect() as other:
            seen.append(other.execute(sa.text('SELECT pg_try_advisory_lock(:k)'),
                                      {'k': migrations.lock_key('test2')}).scalar())

    monkeypatch.setattr(app_module, '_prepare_database', prepare)
    with tenants.activate('test2'):
        migrations.migrate_current()
    assert seen == [False]
    with engine.connect() as conn:
        got = conn.execute(sa.text('SELECT pg_try_advisory_lock(:k)'), {'k': migrations.lock_key('test2')}).scalar()
        conn.execute(sa.text('SELECT pg_advisory_unlock(:k)'), {'k': migrations.lock_key('test2')})
        conn.commit()
    assert got is True


# ── a lock of another connection (31 December 2026: a deploy hung until it was broken off) ──

@pytest.fixture
def pg_engine(app, db, two_brands, monkeypatch):
    """The engine of test2 on PostgreSQL, with a short wait; None on SQLite, which has no such
    locks (the second job on GitHub runs these tests on PostgreSQL)."""
    monkeypatch.setattr(migrations, 'LOCK_WAIT_SECONDS', 0.5)
    with tenants.activate('test2'):
        engine = db.engine
    return engine if engine.dialect.name == 'postgresql' else None


def _blocked_run(app):
    """migreren for test2: (exit code, output, seconds)."""
    start = time.monotonic()
    result = _cli(app, '--tenant', 'test2')
    return result.exit_code, result.output, time.monotonic() - start


@pytest.mark.parametrize('statement', ['SELECT pg_advisory_lock({key})', 'SELECT pg_advisory_xact_lock({key})'])
def test_waiting_for_the_lock_of_a_brand_stops_soon_with_a_clear_error(app, pg_engine, statement):
    if pg_engine is None:
        return
    other = sa.create_engine(pg_engine.url, poolclass=sa.pool.NullPool)
    with other.connect() as conn:
        conn.execute(sa.text(statement.format(key=migrations.lock_key('test2'))))
        code, output, seconds = _blocked_run(app)
        assert code != 0 and 'test2: FAILED (brand test2: another connection kept a lock' in output
        assert seconds < 20
    assert _blocked_run(app)[0] == 0   # released: the next run succeeds


def test_waiting_for_a_table_stops_soon_too(app, pg_engine, monkeypatch):
    if pg_engine is None:
        return
    import app as app_module

    def prepare():
        with pg_engine.begin() as conn:
            conn.execute(sa.text('ALTER TABLE users ALTER COLUMN lang DROP DEFAULT'))

    monkeypatch.setattr(app_module, '_prepare_database', prepare)
    other = sa.create_engine(pg_engine.url, poolclass=sa.pool.NullPool)
    with other.connect() as conn:
        conn.execute(sa.text('SELECT COUNT(*) FROM users'))   # an open transaction
        code, output, seconds = _blocked_run(app)
    assert code != 0 and 'another connection kept a lock' in output and seconds < 20


def test_a_killed_migration_leaves_no_lock(app, pg_engine):
    """The deploy is broken off while it migrates: the lock goes with the process."""
    if pg_engine is None:
        return
    script = ('import sys, time, sqlalchemy as sa\nfrom app import migrations\n'
              'engine = sa.create_engine(sys.argv[1])\n'
              'with migrations.brand_lock(engine, "test2"):\n'
              '    print("locked", flush=True)\n    time.sleep(60)\n')
    url = pg_engine.url.render_as_string(hide_password=False)
    process = subprocess.Popen([sys.executable, '-c', script, url], cwd=ROOT, stdout=subprocess.PIPE, text=True)
    try:
        assert process.stdout.readline().strip() == 'locked'
        assert _blocked_run(app)[0] != 0
    finally:
        process.kill()
        process.wait(10)
        process.stdout.close()
    assert _blocked_run(app)[0] == 0


def test_the_limit_stays_within_the_transactions_of_the_migration(app, pg_engine):
    """Nothing stays behind on a connection, which a pooler can give to another; and the lock
    is one of a transaction, not of a session (pg_advisory_unlock finds nothing)."""
    if pg_engine is None:
        return
    with pg_engine.connect() as conn:
        before = conn.execute(sa.text('SHOW lock_timeout')).scalar()
    with migrations.brand_lock(pg_engine, 'test2'):
        with pg_engine.connect() as conn:
            assert conn.execute(sa.text('SHOW lock_timeout')).scalar() == '500ms'
    with pg_engine.connect() as conn:
        assert conn.execute(sa.text('SHOW lock_timeout')).scalar() == before
        held = conn.execute(sa.text("SELECT COUNT(*) FROM pg_locks WHERE locktype = 'advisory' AND pid = "
                                    'pg_backend_pid()')).scalar()
    assert held == 0
