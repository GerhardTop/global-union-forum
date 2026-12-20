"""SQLite never hands out the id of a deleted row again (app.models.
never_reuse_ids), like Postgres in production: a reused id made a flush
crash on an object the session still knew under that id, an order-dependent
failure of the suite (seen in test_step_1q2, December 2026)."""
import sqlalchemy as sa

from app import db
from app.models import PostReport


def test_every_table_with_one_integer_key_has_autoincrement(app):
    rows = db.session.execute(sa.text("SELECT name, sql FROM sqlite_master WHERE type = 'table'")).all()
    sql = {name: text or '' for name, text in rows}
    for table in db.Model.metadata.tables.values():
        pk = list(table.primary_key.columns)
        if len(pk) == 1 and isinstance(pk[0].type, sa.Integer) and pk[0].autoincrement in (True, 'auto'):
            assert 'AUTOINCREMENT' in sql[table.name], table.name


def test_a_deleted_id_is_not_handed_out_again(app):
    table = PostReport.__table__
    with db.engine.begin() as conn:
        conn.execute(sa.text('PRAGMA foreign_keys = OFF'))
        first = conn.execute(table.insert().values(post_id=1, reason='x')).inserted_primary_key[0]
        conn.execute(table.delete().where(table.c.id == first))
        second = conn.execute(table.insert().values(post_id=1, reason='y')).inserted_primary_key[0]
        conn.execute(table.delete().where(table.c.id == second))
    assert second > first
