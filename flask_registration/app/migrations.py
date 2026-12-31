"""Migrations per brand (multi-tenant step 2).

`flask --app run migreren --alle` (or `--tenant <slug>`) does for each brand
what the start used to do: create_all, _migrate_columns, the backfills, the
demo content for brands with DEMO_CONTENT, and the table of the rate limit.
On PostgreSQL an advisory lock per brand makes two runs at the same time
safe: the second waits (at most LOCK_WAIT_SECONDS), then finds nothing left to do.

MIGRATE_AT_START (default on) keeps migrating at the start. Off, the start
only checks that the schema of every brand is complete: a brand whose schema
is not gets a 503 (gu: the start stops), with a clear line in the log.
"""
import contextlib
import hashlib
import logging
import sys
import threading

import sqlalchemy as sa

from app import tenants

log = logging.getLogger(__name__)

# The name of the command; the start does not check the schema while it runs.
COMMAND = 'migreren'


class SchemaIncomplete(RuntimeError):
    """The database of a brand misses tables or columns: run `flask migreren`."""


def lock_key(slug):
    """A stable 64-bit key for the advisory lock of a brand."""
    digest = hashlib.sha256(f'guf-migrate:{slug}'.encode()).digest()
    return int.from_bytes(digest[:8], 'big', signed=True)


# Within one process the runs of a brand also wait for each other (SQLite
# has no advisory lock).
_process_locks = {}
_process_locks_guard = threading.Lock()


@contextlib.contextmanager
def brand_lock(engine, slug):
    """Hold the lock of the brand while migrating: across processes the
    advisory lock of PostgreSQL, within this process a lock of its own."""
    with _process_locks_guard:
        local = _process_locks.setdefault(slug, threading.Lock())
    with local:
        if engine.dialect.name != 'postgresql':
            yield
            return
        with _advisory_lock(engine, slug):
            yield


class MigrationBlocked(RuntimeError):
    """Another connection kept a lock longer than LOCK_WAIT_SECONDS."""


# How long a migration waits for any lock (that of the brand, or a table that
# another connection holds). After that it stops with a clear error, instead
# of hanging until the host breaks off the deploy (31 December 2026).
LOCK_WAIT_SECONDS = 60
_LOCK_NOT_AVAILABLE = '55P03'   # the code of PostgreSQL for a lock_timeout


def _is_lock_timeout(exc):
    return getattr(getattr(exc, 'orig', None), 'pgcode', None) == _LOCK_NOT_AVAILABLE


def _limit_lock_wait(conn):
    """At the start of a transaction. SET LOCAL: only for this transaction, so
    nothing stays behind on a connection that a pooler gives to another."""
    conn.exec_driver_sql(f"SET LOCAL lock_timeout = '{int(LOCK_WAIT_SECONDS * 1000)}ms'")


@contextlib.contextmanager
def _advisory_lock(engine, slug):
    """The lock lives in one open transaction (pg_advisory_xact_lock), not in
    the session: PostgreSQL releases it when the transaction ends, also when
    the process is killed. A session lock can stay behind on a connection of a
    pooler (Neon, transaction mode), where the unlock may arrive on another."""
    sa.event.listen(engine, 'begin', _limit_lock_wait)
    try:
        with engine.connect() as conn, conn.begin():
            # This transaction only waits while the migration runs on other connections.
            conn.exec_driver_sql('SET LOCAL idle_in_transaction_session_timeout = 0')
            conn.execute(sa.text('SELECT pg_advisory_xact_lock(:key)'), {'key': lock_key(slug)})
            yield
    except sa.exc.DBAPIError as exc:
        if not _is_lock_timeout(exc):
            raise
        raise MigrationBlocked(
            f'brand {slug}: another connection kept a lock on the database for more than '
            f'{LOCK_WAIT_SECONDS} seconds (another migration, or an open transaction); '
            'this migration stopped and can run again') from exc
    finally:
        sa.event.remove(engine, 'begin', _limit_lock_wait)


def migrate_current():
    """Migrate the database of the current brand (inside tenants.activate)."""
    import app as app_module
    from app import db, rate_limit_storage
    with brand_lock(db.engine, tenants.slug()):
        app_module._prepare_database()
        db.session.commit()
        rate_limit_storage.create_table(db.engine)
        # Step 4 (F): the demo of a brand with app/brands/<slug>/demo.json, once; and the texts of
        # a language switched on later (30 December 2026), at every migration.
        from app import brand_demo
        brand_demo.seed_once()
        brand_demo.add_languages()
        from app import judge_queue   # what the AI missed on 31 December 2026, once
        judge_queue.queue_outage_once()
        from app import old_deleted_texts   # once; to be removed after it has run on every brand
        old_deleted_texts.run_once()


def schema_problems():
    """What the database of the current brand misses: tables and columns of
    the models, and the table of the rate limit."""
    from app import db, rate_limit_storage
    inspector = sa.inspect(db.engine)
    existing = set(inspector.get_table_names())
    missing = []
    for table in list(db.metadata.sorted_tables) + [rate_limit_storage.make_table()]:
        if table.name not in existing:
            missing.append(table.name)
            continue
        columns = {c['name'] for c in inspector.get_columns(table.name)}
        missing += [f'{table.name}.{c.name}' for c in table.columns if c.name not in columns]
    return missing


def command_running(argv=None):
    """Whether this process runs `flask ... migreren` (the start then does not
    check the schema it is about to complete)."""
    argv = sys.argv if argv is None else argv
    return bool(argv) and argv[0].endswith('flask') and COMMAND in argv[1:]


def start(app):
    """At the start: migrate every brand (MIGRATE_AT_START on), or only check
    the schema. A failure of gu stops the start; another brand gets a 503."""
    from app import db
    migrate = app.config.get('MIGRATE_AT_START', True)
    if not migrate and command_running():
        return
    for brand in tenants.started(app):
        if tenants.is_broken(brand.slug):
            continue        # no database or secret in the environment: already reported
        with tenants.activate(brand.slug):
            try:
                if migrate:
                    migrate_current()
                else:
                    problems = schema_problems()
                    if problems:
                        shown = ', '.join(problems[:10]) + (' ...' if len(problems) > 10 else '')
                        log.error('Brand %s: the database schema is not complete (%s); run '
                                  '`flask --app run migreren --tenant %s`', brand.slug, shown, brand.slug)
                        raise SchemaIncomplete(f'brand {brand.slug}: {len(problems)} tables or columns missing')
            except Exception as exc:
                if brand.slug == tenants.DEFAULT:
                    raise
                try:
                    db.session.rollback()
                except Exception:  # noqa: BLE001  the database itself may be the problem
                    pass
                tenants.mark_broken(brand.slug, exc)


def run(slugs, echo=print):
    """`flask migreren`: migrate these brands; returns the slugs that failed."""
    from app import db
    failed = []
    for slug_ in slugs:
        with tenants.activate(slug_):
            try:
                migrate_current()
                echo(f'{slug_}: migrated')
            except Exception as exc:  # noqa: BLE001  report it and go on with the next brand
                db.session.rollback()
                log.exception('Brand %s: migrating failed', slug_)
                reason = str(exc) if isinstance(exc, MigrationBlocked) else type(exc).__name__
                echo(f'{slug_}: FAILED ({reason})')
                failed.append(slug_)
    return failed
