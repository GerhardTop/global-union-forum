"""31 December 2026: a judgement of the AI never gets lost (app/judge_queue.py),
the tick turns red without credit or a working key (ai_usage.check), and the
queue of the outage of that day."""
import uuid
from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest

from app import ai_usage, conduct, judge_queue, quality, tenants
from app.models import (AppSetting, ConductCase, IssueReport, JudgeQueue, Notification, Post, QualityAward)
from tests.conftest import ORIGINALS
from tests.test_forum_conduct import (DOUBT, VIOLATION, _reply, _verdict, fake_ai,  # noqa: F401  (fixtures)
                                      make_thread, make_user, thread)
from tests.test_forum_conduct import _fresh_rate_limits  # noqa: F401
from tests.test_issue_polish import make_user as make_member  # noqa: F401  (removes the events too)

SECRET = 'tik-geheim-oordelen'
AUTH = {'Authorization': f'Bearer {SECRET}'}
LATER = timedelta(hours=1)


class _Refused(Exception):
    def __init__(self, status, code=None):
        super().__init__('Your credit balance is too low to access the Anthropic API.')
        self.status_code = status
        self.body = {'type': 'error', 'error': {'type': 'x', 'message': 'm', 'details': {'error_code': code}}}


@pytest.fixture(autouse=True)
def empty_queue(db):
    JudgeQueue.query.delete()
    db.session.commit()
    yield
    with tenants.activate('gu'):
        db.session.rollback()
        JudgeQueue.query.delete()
        db.session.commit()


@pytest.fixture
def tick(app, monkeypatch):
    monkeypatch.setenv('TICK_SECRET', SECRET)
    return lambda path='/intern/tik', **kw: app.test_client().post(path, headers=AUTH, **kw)


def _missed(app, db, make_user, thread, fake_ai, body=None):  # noqa: F811
    """A contribution made while the AI failed."""
    fake_ai['fail'] = _Refused(400)
    post = _reply(app, make_user(), thread, body or f'Een bijdrage {uuid.uuid4().hex[:8]}.')
    fake_ai['fail'] = None
    return post


def _later():
    return datetime.utcnow() + LATER


def test_a_judged_contribution_leaves_no_row(app, db, make_user, thread, fake_ai):  # noqa: F811
    post = _reply(app, make_user(), thread, 'Een gewone bijdrage.')
    assert post.quality_award is not None and JudgeQueue.query.count() == 0


def test_a_missed_one_is_done_once_by_the_tick(app, db, make_user, thread, fake_ai):  # noqa: F811
    post = _missed(app, db, make_user, thread, fake_ai)
    fake_ai['verdict'] = _verdict(**VIOLATION)
    assert QualityAward.query.filter_by(post_id=post.id).count() == 0 and judge_queue.waiting() == 1
    # The background thread has its quarter of an hour, and half an hour for its claim.
    assert judge_queue.catch_up()['judgements'] == 0
    calls = len(fake_ai['judge'])
    assert judge_queue.catch_up(now=_later()) == {'judgements': 1, 'judgements_failed': 0,
                                                  'judgements_given_up': 0, 'judgements_waiting': 0}
    assert judge_queue.catch_up(now=_later())['judgements'] == 0
    assert len(fake_ai['judge']) == calls + 1
    db.session.expire_all()
    assert ConductCase.query.filter_by(post_id=post.id).one().action == 'verplaatst'


def test_two_runs_never_take_the_same_one(app, db, make_user, thread, fake_ai):  # noqa: F811
    post = _missed(app, db, make_user, thread, fake_ai)
    JudgeQueue.query.update({JudgeQueue.claimed_at: None})
    db.session.commit()
    token = JudgeQueue.query.one().queued_at
    assert judge_queue._claim('post', post.id, token, datetime.utcnow())
    calls = len(fake_ai['judge'])
    assert judge_queue.run('post', post.id, token) is None and len(fake_ai['judge']) == calls


def test_an_edit_replaces_the_row(app, db, make_user, thread, fake_ai):  # noqa: F811
    post = _missed(app, db, make_user, thread, fake_ai)
    old = JudgeQueue.query.one().queued_at
    new = judge_queue.add('post', post.id)
    assert new != old and JudgeQueue.query.count() == 1
    assert judge_queue.run('post', post.id, old) is None          # the run of the old text does nothing
    judge_queue._done('post', post.id, old)
    assert JudgeQueue.query.count() == 1                          # and cannot take the new row away


def test_what_a_moderator_or_the_author_settled_is_left_alone(app, db, make_user, thread, fake_ai):  # noqa: F811
    hidden, deleted = (_missed(app, db, make_user, thread, fake_ai) for _ in range(2))
    conduct.hide(hidden, 'Reclame.', 'nl', actor=make_user('moderator'))
    deleted.body = Post.DELETED_BODY
    db.session.commit()
    calls = len(fake_ai['judge'])
    assert judge_queue.catch_up(now=_later())['judgements'] == 2
    assert len(fake_ai['judge']) == calls and judge_queue.waiting() == 0


def test_the_maximum_per_tick_and_stopping_when_the_ai_is_down(app, db, make_user, thread, fake_ai,  # noqa: F811
                                                               monkeypatch):
    for _ in range(5):
        _missed(app, db, make_user, thread, fake_ai)
    assert judge_queue.catch_up(limit=2, now=_later())['judgements'] == 2
    assert judge_queue.waiting() == 3
    monkeypatch.setattr(judge_queue, 'MAX_FAILED_IN_A_ROW', 2)
    fake_ai['fail'] = RuntimeError('overloaded')
    result = judge_queue.catch_up(now=_later())
    assert (result['judgements'], result['judgements_failed'], result['judgements_waiting']) == (0, 2, 3)


def test_one_that_never_works_is_given_up(app, db, make_user, thread, fake_ai, caplog):  # noqa: F811
    post = _missed(app, db, make_user, thread, fake_ai)
    JudgeQueue.query.update({JudgeQueue.attempts: judge_queue.MAX_ATTEMPTS - 1})
    db.session.commit()
    fake_ai['fail'] = RuntimeError('broken')
    assert judge_queue.catch_up(now=_later())['judgements_given_up'] == 1
    assert judge_queue.waiting() == 0 and f'given up on post {post.id}' in caplog.text


def _issue(db, author, **over):
    from app import issues
    issue = issues.create({'title': f'Vraag {uuid.uuid4().hex[:8]}', 'intro': 'Uitleg.', 'kind': 'online'},
                          author, lang='nl')
    db.session.flush()
    for key, value in over.items():
        setattr(issue, key, value)
    db.session.commit()
    return issue


def test_an_issue_that_was_missed(app, db, make_user, fake_ai):  # noqa: F811
    from app import issues
    issue = _issue(db, make_user())
    try:
        fake_ai['verdict'] = {'conduct_verdict': 'doubt', 'conduct_rule': 'on_topic', 'conduct_explanation': 'Twijfel.'}
        judge_queue.add('issue', issue.id, now=datetime.utcnow() - LATER)
        assert judge_queue.catch_up()['judgements'] == 1
        assert judge_queue.catch_up(now=_later())['judgements'] == 0
        assert IssueReport.query.filter_by(issue_id=issue.id, source='ai').count() == 1
    finally:
        issues.purge(issue)


def test_an_event_that_is_not_public(app, db, make_member, fake_ai, monkeypatch):  # noqa: F811
    """The queue does not look at who may see an issue: a private event is judged too,
    and its organiser hears about a doubt."""
    from tests.test_step_1q import _post
    from tests.test_step_1q2 import _world
    monkeypatch.setitem(app.config, 'EVENTS', True)
    event, issue, organiser, member = _world(app, make_member)
    assert event.shared_at is None
    post = _post(issue, member, f'Bijdrage {uuid.uuid4().hex[:8]}')
    judge_queue.add('post', post.id, now=datetime.utcnow() - LATER)
    fake_ai['verdict'] = _verdict(**DOUBT)
    assert judge_queue.catch_up()['judgements'] == 1
    assert ConductCase.query.filter_by(post_id=post.id).one().action == 'twijfel'
    assert Notification.query.filter_by(user_id=organiser.id, category='eventmelding', post_id=post.id).count() == 1


# ── The outage of 31 December 2026 ───────────────────────────────────────────

def test_the_outage_is_queued_once(app, db, make_user, thread, fake_ai):  # noqa: F811
    from app import issues
    db.session.query(AppSetting).filter_by(key=judge_queue.OUTAGE_MARKER).delete()
    db.session.commit()
    at = judge_queue.OUTAGE[0] + timedelta(minutes=5)
    missed, outside, judged = (_missed(app, db, make_user, thread, fake_ai) for _ in range(3))
    JudgeQueue.query.delete()
    missed.created_at, outside.created_at, judged.created_at = at, at - timedelta(days=1), at
    db.session.add(QualityAward(post_id=judged.id, status='afgewezen', source='ai'))
    db.session.commit()
    issue = _issue(db, make_user(), created_at=at)
    try:
        assert judge_queue.queue_outage_once() >= 2
        rows = {(r.kind, r.item_id): r.queued_at for r in JudgeQueue.query}
        assert rows['post', missed.id] == at and rows['issue', issue.id] == at
        assert ('post', outside.id) not in rows and ('post', judged.id) not in rows
        JudgeQueue.query.delete()
        db.session.commit()
        assert judge_queue.queue_outage_once() == 0 and judge_queue.waiting() == 0
    finally:
        issues.purge(issue)


# ── The check of the tick ────────────────────────────────────────────────────

@pytest.mark.parametrize('status, code, expected', [
    (400, None, ai_usage.ACCOUNT), (401, None, ai_usage.ACCOUNT), (402, None, ai_usage.ACCOUNT),
    (403, None, ai_usage.ACCOUNT), (429, 'enforced_spend_limit_reached', ai_usage.ACCOUNT),
    (429, None, ai_usage.TEMPORARY), (500, None, ai_usage.TEMPORARY), (529, None, ai_usage.TEMPORARY)])
def test_what_the_check_says(app, status, code, expected):
    def create(**kw):
        raise _Refused(status, code)
    client = SimpleNamespace(messages=SimpleNamespace(create=create))
    assert ORIGINALS['ai_usage.check'](client) == expected


def test_the_check_sends_one_token_and_no_text(app, monkeypatch):
    calls = []
    monkeypatch.setattr(ai_usage, 'record', lambda *a, **k: None)
    client = SimpleNamespace(messages=SimpleNamespace(create=lambda **kw: calls.append(kw)))
    assert ORIGINALS['ai_usage.check'](client) == ai_usage.OK
    assert calls == [{'model': quality.JUDGE_MODEL, 'max_tokens': 1, 'messages': [{'role': 'user', 'content': 'ok'}]}]
    monkeypatch.setitem(app.config, 'ANTHROPIC_API_KEY', '')
    assert ORIGINALS['ai_usage.check']() == ai_usage.ACCOUNT       # no key at all


def test_the_tick_is_red_without_credit_and_does_the_rest(app, db, make_user, thread, fake_ai, tick,  # noqa: F811
                                                          monkeypatch):
    from app import digest
    _missed(app, db, make_user, thread, fake_ai)
    JudgeQueue.query.update({JudgeQueue.queued_at: datetime.utcnow() - LATER, JudgeQueue.claimed_at: None})
    db.session.commit()
    ticked = []
    real = digest.tick
    monkeypatch.setattr(digest, 'tick', lambda: ticked.append(1) or real())
    monkeypatch.setattr(ai_usage, 'check', lambda client=None: ai_usage.ACCOUNT)
    calls = len(fake_ai['judge'])
    resp = tick()
    data = resp.get_json()
    assert resp.status_code == 503 and data['ai'] == ai_usage.ACCOUNT and ticked == [1]
    assert data['judgements'] == 0 and data['judgements_waiting'] == 1 and len(fake_ai['judge']) == calls
    assert 'monthly_metrics' in data and 'ai_usage_removed' in data       # the rest of the hour is done
    # The credit is back: green, and the missed one is done.
    monkeypatch.setattr(ai_usage, 'check', lambda client=None: ai_usage.OK)
    resp = tick()
    assert resp.status_code == 200 and resp.get_json()['judgements'] == 1


def test_a_temporary_fault_is_not_red(app, tick, monkeypatch):
    monkeypatch.setattr(ai_usage, 'check', lambda client=None: ai_usage.TEMPORARY)
    assert tick().status_code == 200


def test_the_tick_of_the_other_brand_is_red_too(app, wikipolitics, tick, monkeypatch):
    monkeypatch.setattr(ai_usage, 'check', lambda client=None: ai_usage.ACCOUNT)
    resp = tick('/intern/tik?merk=wp', base_url='https://globalunionforum.org')
    assert resp.status_code == 503 and resp.get_json()['ai'] == ai_usage.ACCOUNT
