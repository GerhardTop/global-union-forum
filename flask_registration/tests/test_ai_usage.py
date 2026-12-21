"""AI usage (app/ai_usage.py): every kind of AI call leaves one row, the
monthly limit skips only the tasks that can wait, a failed recording breaks
nothing, old rows go at the tick, and the admin page shows it all."""
import json
import pathlib
import re
import uuid
from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest

from app import ai_usage, areas, background_figures, quality
from app import db as _db
from app.models import AiUsage
from tests.test_forum_quality import _reply, fake_ai, make_user, thread  # noqa: F401  (fixtures)
from tests.test_step_1q import _FakeClient as _ConductClient


class _Client:
    """A fake Anthropic client whose answers carry token counts."""

    def __init__(self, text='{}', input_tokens=120, output_tokens=30):
        self.calls = []
        self.text, self.tokens = text, (input_tokens, output_tokens)
        self.messages = SimpleNamespace(create=self._create)

    def _create(self, **kw):
        self.calls.append(kw)
        return SimpleNamespace(stop_reason='end_turn', content=[SimpleNamespace(type='text', text=self.text)],
                               usage=SimpleNamespace(input_tokens=self.tokens[0], output_tokens=self.tokens[1]))


@pytest.fixture
def rows(app):
    """The rows written during the test (and they go afterwards)."""
    start = _db.session.query(_db.func.max(AiUsage.id)).scalar() or 0

    def _new():
        _db.session.expire_all()
        return AiUsage.query.filter(AiUsage.id > start).order_by(AiUsage.id).all()
    yield _new
    with _db.engine.begin() as conn:
        conn.execute(AiUsage.__table__.delete().where(AiUsage.__table__.c.id > start))


@pytest.fixture
def no_limit(app, monkeypatch):
    monkeypatch.setitem(app.config, 'AI_MONTHLY_TOKEN_LIMIT', None)


def test_only_ai_usage_calls_the_ai():
    root = pathlib.Path(__file__).resolve().parent.parent / 'app'
    callers = sorted(str(p.relative_to(root)) for p in root.rglob('*.py')
                     if re.search(r'messages\s*\.\s*create\s*\(', p.read_text(encoding='utf-8')))
    assert callers == ['ai_usage.py']


def test_a_translation_leaves_one_row(app, rows, no_limit):
    client = _Client(text='Hallo wereld')
    quality.translate_text('Hello world', 'nl', client=client, kind='text')
    [row] = rows()
    assert (row.purpose, row.model, row.input_tokens, row.output_tokens, row.tenant) == (
        'translation', client.calls[0]['model'], 120, 30, 'gu')


def test_the_quality_assessment_of_a_contribution_leaves_a_row(app, db, make_user, thread, fake_ai, rows,
                                                               no_limit):
    _reply(app, make_user(), thread, f'Een nieuw argument over handel {uuid.uuid4().hex[:6]}.')
    purposes = [r.purpose for r in rows()]
    assert 'quality' in purposes and purposes.count('quality') == 1
    assert set(purposes) <= {'quality', 'translation'}


def test_the_conduct_check_leaves_a_row(app, rows, no_limit):
    from app import issues
    from tests.test_step_1q import _uid
    from tests.conftest import remove_users
    from app.models import User
    name = f'u_{uuid.uuid4().hex[:8]}'
    author = User(username=name, email=f'{name}@example.com', verified=True, password_hash='x')
    _db.session.add(author)
    _db.session.commit()
    issue = issues.create({'title': f'Vraag {_uid()}', 'intro': 'Uitleg.', 'kind': 'online'}, author, lang='nl')
    _db.session.commit()
    try:
        assert quality.judge_item('issue', issue.id, client=_ConductClient('none')) == 'none'
        assert [r.purpose for r in rows()] == ['enforcement']
    finally:
        remove_users([author.id])


def test_the_area_and_background_figures_leave_a_row(app, rows, no_limit):
    issue = SimpleNamespace(title='Haven', intro='Wat doen we met de haven?')
    areas.determine(issue, _Client(text=json.dumps({'scope': 'world'})))
    background_figures._ask(_Client(text='ok'), background_figures.SELECTION_MODEL, 'system', 'vraag', 100)
    assert [(r.purpose, r.model) for r in rows()] == [
        ('area', quality.JUDGE_MODEL), ('background_figures', background_figures.SELECTION_MODEL)]


def test_the_limit_skips_only_what_can_wait(app, rows, monkeypatch):
    client = _Client(input_tokens=600, output_tokens=400)
    monkeypatch.setitem(app.config, 'AI_MONTHLY_TOKEN_LIMIT', ai_usage.tokens_this_month() + 1000)
    assert not ai_usage.over_limit()
    quality.translate_text('Hello', 'nl', client=client)          # 1000 tokens: the limit is reached
    assert ai_usage.over_limit()
    with pytest.raises(ai_usage.LimitReached):
        background_figures._ask(client, 'claude-opus-5-5', 's', 'u', 10)
    assert areas.determine(SimpleNamespace(title='T', intro='I'), client) is None
    assert len(client.calls) == 1                                   # neither reached the AI
    quality.translate_text('Hello again', 'nl', client=client)    # essential: goes on
    assert quality.judge_item('issue', 0, client=client) is None    # (no such issue) never raises
    assert len(client.calls) == 2
    assert [r.purpose for r in rows()] == ['translation', 'translation']
    # The selection round waits (stays pending) instead of failing.
    monkeypatch.setitem(app.config, 'BACKGROUND_FIGURES', True)
    assert background_figures.run(10 ** 9, client=client) is None
    assert len(client.calls) == 2


def test_a_failed_recording_breaks_nothing(app, rows, monkeypatch, no_limit):
    def _broken():
        raise RuntimeError('the table is gone')
    monkeypatch.setattr(ai_usage, '_table', _broken)
    assert quality.translate_text('Hello', 'nl', client=_Client(text='Hallo')) == 'Hallo'
    monkeypatch.setitem(app.config, 'AI_MONTHLY_TOKEN_LIMIT', 10)
    assert ai_usage.over_limit() is False                           # a failing count never blocks
    monkeypatch.undo()
    assert rows() == []


def test_a_rollback_of_the_caller_keeps_the_row(app, rows, no_limit):
    quality.translate_text('Hello', 'nl', client=_Client(text='Hallo'))
    _db.session.rollback()
    assert len(rows()) == 1


def test_the_tick_removes_rows_older_than_24_months(app, rows, monkeypatch):
    now = datetime.utcnow()
    old, recent = now - timedelta(days=800), now - timedelta(days=600)   # 24 months: about 730 days
    with _db.engine.begin() as conn:
        for when in (old, recent):
            conn.execute(AiUsage.__table__.insert().values(created_at=when, purpose='translation', model='m',
                                                           input_tokens=1, output_tokens=1, tenant='gu'))
    monkeypatch.setenv('TICK_SECRET', 'tik-geheim')
    from app import content_jobs
    monkeypatch.setattr(content_jobs, 'backfill', lambda **kw: 0)
    monkeypatch.setattr(background_figures, 'backfill', lambda: (0, 0))
    monkeypatch.setattr(background_figures, 'refresh_eurostat_catalog', lambda: None)
    from app import digest
    monkeypatch.setattr(digest, 'tick', lambda: {})
    resp = app.test_client().post('/intern/tik', headers={'Authorization': 'Bearer tik-geheim'})
    assert resp.status_code == 200 and resp.get_json()['ai_usage_removed'] >= 1
    assert [r.created_at for r in rows()] == [recent]


def test_the_price_estimate():
    assert ai_usage.price('claude-opus-5-5', 1_000_000, 1_000_000) == pytest.approx(24.0)
    assert ai_usage.price('claude-haiku-4-5', 2_000_000, 0) == pytest.approx(2.0)
    assert ai_usage.price('unknown', 1_000_000, 0) == pytest.approx(4.0)   # counted at the Opus price


def _admin_page(app, role, made, lang='en'):
    from flask import g
    from flask_babel import refresh
    from app.models import User
    name = f'a_{uuid.uuid4().hex[:8]}'
    user = User(username=name, email=f'{name}@example.com', verified=True, password_hash='x')
    if role == 'admin':
        user.is_admin = True
    else:
        user.set_role(role)
    _db.session.add(user)
    _db.session.commit()
    made.append(user.id)
    c = app.test_client()
    with c.session_transaction() as s:
        s['lang'] = lang
        s['_user_id'] = str(user.id)
        s['_fresh'] = True
    g.pop('_login_user', None)
    refresh()
    return user, c.get('/admin/ai-gebruik')


def test_the_admin_page(app, rows, monkeypatch):
    from tests.conftest import remove_users
    monkeypatch.setitem(app.config, 'AI_MONTHLY_TOKEN_LIMIT', None)
    quality.translate_text('Hello', 'nl', client=_Client(text='Hallo', input_tokens=1_000_000, output_tokens=0))
    made = []
    try:
        _, resp = _admin_page(app, 'admin', made)
        html = resp.get_data(as_text=True)
        assert resp.status_code == 200
        assert 'data-ai-row="translation"' in html and 'Translation' in html
        assert 'data-ai-limit="none"' in html
        monkeypatch.setitem(app.config, 'AI_MONTHLY_TOKEN_LIMIT', 10)
        _, resp = _admin_page(app, 'admin', made, lang='nl')
        html = resp.get_data(as_text=True)
        assert 'data-ai-limit="reached"' in html and 'Limiet bereikt' in html and 'AI-gebruik' in html
        _, resp = _admin_page(app, 'moderator', made)
        assert resp.status_code == 403
    finally:
        remove_users(made)


def test_a_write_lock_of_the_caller_costs_no_waiting(app, rows, no_limit):
    """SQLite locks the whole file: while the caller's own transaction is
    writing (a selection round claims its row before asking the AI), the
    row goes into that transaction instead of waiting five seconds for the
    lock. On PostgreSQL the row has its own connection."""
    import time
    from app.models import AppSetting
    key = f'ai-usage-lock-{uuid.uuid4().hex[:6]}'
    _db.session.add(AppSetting(key=key, value=1))
    _db.session.flush()                                   # the caller now holds the write lock
    started = time.monotonic()
    quality.translate_text('Hello', 'nl', client=_Client(text='Hallo'))
    assert time.monotonic() - started < 2
    _db.session.commit()
    assert [r.purpose for r in rows()] == ['translation']
    AppSetting.query.filter_by(key=key).delete()
    _db.session.commit()
