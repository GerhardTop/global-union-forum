"""app/old_deleted_texts.py: the one run that wipes the stored texts of
contributions their authors deleted earlier. Made-up texts only. Goes with the module."""
import logging
import uuid
from datetime import datetime, timedelta

import pytest

from app import content_i18n, issues, old_deleted_texts as old, quality
from app.models import (AppSetting, ConductCase, ConductObjection, ContentTranslation, ModerationAction, Post,
                        QualityAward, Thread)
from tests.test_deleted_text import _everywhere

NEW, OLD = datetime(2026, 12, 1), datetime(2026, 10, 1)


def _prompt(text, earlier=()):
    block = '\n\n'.join(f'<post>{t[:quality._MAX_CHARS]}</post>' for t in earlier) or '(none)'
    return (f'[system]\nS\n\n[user]\nConversation title: T\n\nEarlier contributions, oldest first:\n<earlier>\n{block}\n'
            f'</earlier>\n\nNew contribution to assess:\n<contribution>\n{text}\n</contribution>\n\nAssess it.')


@pytest.fixture
def make(db):
    """Contributions in one conversation, each with its texts in every place; the marker is off."""
    _unmark(db)
    thread = Thread(eyebrow='T', title_prefix='Oude teksten')
    db.session.add(thread)
    db.session.commit()

    def _make(text, earlier=(), at=NEW, deleted=False, action=None):
        post = Post(thread_id=thread.id, author_name='', author_username='deleted_user' if deleted else 'iemand',
                    body=text, source_lang='nl', created_at=at)
        db.session.add(post)
        db.session.flush()
        content_i18n.set_translation(post, 'body', 'en', f'EN {text}', is_machine=True)
        db.session.add(QualityAward(post_id=post.id, status='toegekend', criterion='K1', ai_criterion='K1', source='ai',
                                    explanation=f'Over {text}', conduct_explanation=f'Regel {text}',
                                    prompt_text=_prompt(f'EN {text}', [f'EN {t}' for t in earlier])))
        case = ConductCase(post_id=post.id, action=action or 'vrijgegeven', body_snapshot=text, explanation=f'Om {text}')
        db.session.add(case)
        db.session.flush()
        db.session.add(ConductObjection(case_id=case.id, text=f'Bezwaar {text}', decision='handhaven'))
        issues.log_action(None, 'hide_post', 'post', post.id, text)
        if deleted:
            post.body = Post.DELETED_BODY   # as the deletion did before: the rest stayed
        db.session.commit()
        return post.id

    yield _make
    db.session.rollback()
    ids = [pid for (pid,) in db.session.query(Post.id).filter_by(thread_id=thread.id)]
    quality.delete_for_posts(ids)
    ModerationAction.query.filter(ModerationAction.target_type == 'post',
                                  ModerationAction.target_id.in_(ids)).delete(synchronize_session=False)
    Post.query.filter(Post.id.in_(ids)).delete(synchronize_session=False)
    Thread.query.filter_by(id=thread.id).delete(synchronize_session=False)
    db.session.commit()


def _unmark(db):
    AppSetting.query.filter(AppSetting.key.like(old.PREFIX + '%')).delete(synchronize_session=False)
    db.session.commit()


def _word():
    return f'verzonnen{uuid.uuid4().hex[:10]}'


def _state(post_id):
    """Everything stored about one contribution."""
    def row(obj):
        return {c.name: getattr(obj, c.name) for c in obj.__table__.columns}
    case = ConductCase.query.filter_by(post_id=post_id).one()
    return [row(Post.query.filter_by(id=post_id).one()), row(QualityAward.query.filter_by(post_id=post_id).one()),
            row(case), [row(o) for o in case.objections],
            [row(t) for t in ContentTranslation.query.filter_by(object_type='posts', object_id=post_id)],
            [row(a) for a in ModerationAction.query.filter_by(target_type='post', target_id=post_id)]]


def test_only_what_an_author_deleted_goes(app, db, make, caplog):
    deleted, stays, hidden, unclear, lost = (_word() for _ in range(5))
    gone_id = make(deleted, deleted=True)
    first = make(stays)
    hidden_id = make(hidden, deleted=True, action='verborgen')
    unclear_id = make(unclear, deleted=True, at=OLD)
    later = make('later ' + stays, earlier=(deleted, stays, hidden, unclear))
    puzzle = make('raadsel ' + stays, earlier=(stays, lost))
    before = {pid: _state(pid) for pid in (first, hidden_id, unclear_id, later, puzzle)}
    with caplog.at_level(logging.INFO):
        result = old.run_once()
    assert result == {'wiped': 1, 'prompts_cleaned': 1, 'skipped_hidden': 1, 'skipped_unclear': 1, 'prompts_unclear': 1}
    assert old.counts() == result
    for word in (deleted, stays, hidden, unclear, lost):
        assert word not in caplog.text
    db.session.expire_all()
    assert _everywhere(db, deleted) == []
    after = {pid: _state(pid) for pid in before}
    prompt = after[later][1]['prompt_text']
    assert prompt == before[later][1]['prompt_text'].replace(f'<post>EN {deleted}</post>', old.GONE)
    before[later][1]['prompt_text'] = prompt   # nothing else changed, also not in the others
    assert after == before
    assert QualityAward.query.filter_by(post_id=gone_id).one().status == 'toegekend'
    # Again: by the marker nothing, and without it nothing left to wipe.
    assert old.run_once() is None
    _unmark(db)
    again = old.run_once()
    assert (again['wiped'], again['prompts_cleaned'], again['skipped_hidden'], again['skipped_unclear']) == (0, 0, 1, 1)
    assert {pid: _state(pid) for pid in before} == before


def test_the_same_words_of_another_contribution_stay(app, db, make):
    word = _word()
    make(word, deleted=True)
    make(word)
    later = make('later', earlier=(word, word))
    old.run_once()
    db.session.expire_all()
    prompt = QualityAward.query.filter_by(post_id=later).one().prompt_text
    assert prompt.count(f'<post>EN {word}</post>') == 1 and prompt.count(old.GONE) == 1


def test_edited_after_the_rule_was_certainly_deleted_by_the_author(app, db, make):
    post_id = make(_word(), deleted=True, at=OLD)
    db.session.get(Post, post_id).edited_at = old.AUTHORS_ONLY + timedelta(days=1)
    db.session.commit()
    assert old.run_once()['wiped'] == 1


def test_a_fault_changes_nothing(app, db, make, monkeypatch, caplog):
    word = _word()
    gone_id = make(word, deleted=True)
    before, real = _state(gone_id), quality.forget_text

    def broken(post, others=True):
        real(post, others=others)
        db.session.flush()
        raise ValueError(word)

    monkeypatch.setattr(quality, 'forget_text', broken)
    with pytest.raises(RuntimeError, match='nothing changed') as caught:
        old.run_once()
    assert word not in str(caught.value) and word not in caplog.text
    db.session.expire_all()
    assert _state(gone_id) == before and old.counts() is None


def test_nothing_is_committed_halfway(app, db, make, monkeypatch):
    """One transaction: the only commit is the last step, with the marker."""
    make(_word(), deleted=True)
    commits, real = [], db.session.commit
    monkeypatch.setattr(db.session, 'commit', lambda: (commits.append(1), real()))
    old.run_once()
    assert len(commits) == 1
