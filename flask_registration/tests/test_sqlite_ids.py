"""A deleted id is never handed out again, on SQLite (app.models.
never_reuse_ids: AUTOINCREMENT) as on PostgreSQL in production (sequences):
a reused id made a flush crash on an object the session still knew under
that id, an order-dependent failure of the suite (seen in test_step_1q2,
December 2026). Runs on both (GUF_TEST_DATABASE_URL for PostgreSQL)."""
import sqlalchemy as sa

from app import db
from app.models import ModerationAction


def _single_integer_keys():
    for table in db.Model.metadata.tables.values():
        pk = list(table.primary_key.columns)
        if len(pk) == 1 and isinstance(pk[0].type, sa.Integer) and pk[0].autoincrement in (True, 'auto'):
            yield table, pk[0]


def test_every_table_with_one_integer_key_counts_on(app):
    if db.engine.dialect.name == 'sqlite':
        rows = db.session.execute(sa.text("SELECT name, sql FROM sqlite_master WHERE type = 'table'")).all()
        sql = {name: text or '' for name, text in rows}
        for table, _pk in _single_integer_keys():
            assert 'AUTOINCREMENT' in sql[table.name], table.name
    else:
        rows = db.session.execute(sa.text(
            "SELECT table_name, column_name, column_default, is_identity FROM information_schema.columns "
            "WHERE table_schema = current_schema()")).all()
        info = {(t, c): (default or '', identity) for t, c, default, identity in rows}
        for table, pk in _single_integer_keys():
            default, identity = info[(table.name, pk.name)]
            assert default.startswith('nextval(') or identity == 'YES', table.name


def test_a_deleted_id_is_not_handed_out_again(app):
    table = ModerationAction.__table__
    row = dict(action='test', target_type='issue', target_id=0, created_at=sa.func.now())
    with db.engine.begin() as conn:
        first = conn.execute(table.insert().values(**row)).inserted_primary_key[0]
        conn.execute(table.delete().where(table.c.id == first))
        second = conn.execute(table.insert().values(**row)).inserted_primary_key[0]
        conn.execute(table.delete().where(table.c.id == second))
    assert second > first
