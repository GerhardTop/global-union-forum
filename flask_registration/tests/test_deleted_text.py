"""The text of a contribution its author deleted is nowhere to be read any more
(decision Gerhard, 31 December 2026): not on the page about the quality mark,
not in a stored prompt (also not that of a later contribution in the same
conversation), not in the judgement, the conduct decision, the log of the
moderators or a translation."""
import uuid

import pytest
from sqlalchemy import inspect, text as sql

from app import conduct, content_i18n, issues, quality
from app.models import (ConductCase, ConductObjection, ContentTranslation, ModerationAction, Post, QualityAward)
from tests.test_forum_quality import (_award, _client, _fresh_rate_limits, _reply, _req, fake_ai,  # noqa: F401
                                      make_user, thread)


def _secret():
    return f'geheimwoord{uuid.uuid4().hex[:12]}'


def _everywhere(db, word):
    """Every table and column of the database in which this word stands."""
    db.session.commit()
    found = []
    for table in inspect(db.engine).get_table_names():
        for column in inspect(db.engine).get_columns(table):
            if 'CHAR' in str(column['type']).upper() or 'TEXT' in str(column['type']).upper():
                query = sql(f'SELECT COUNT(*) FROM "{table}" WHERE "{column["name"]}" LIKE :word')
                if db.session.execute(query, {'word': f'%{word}%'}).scalar():
                    found.append(f'{table}.{column["name"]}')
    return found


def _delete(app, user, post):
    assert _req(_client(app, user), 'POST', f'/forum/post/{post.id}/verwijderen').status_code == 302


def test_deleted_text_is_gone_everywhere(app, db, make_user, thread, fake_ai):
    word, anna, bram = _secret(), make_user(), make_user()
    fake_ai['verdict']['explanation'] = f'Je schrijft "{word}".'
    fake_ai['verdict']['conduct_explanation'] = f'De tekst zegt {word}.'
    post = _reply(app, anna, thread, f'Een argument met {word}.')
    fake_ai['verdict']['explanation'] = 'Voegt iets toe.'
    fake_ai['verdict']['conduct_explanation'] = 'Prima.'
    later = _reply(app, bram, thread, 'Een later argument.')
    content_i18n.set_translation(_award(post.id), 'explanation', 'en', f'You write "{word}".', is_machine=True)
    issues.log_action(None, 'hide_post', 'post', post.id, post.body)
    path = f'/forum/kwaliteit/{post.id}'
    assert word in _req(_client(app), 'GET', path).get_data(as_text=True)
    assert {'posts.body', 'quality_awards.prompt_text', 'content_translations.text',
            'moderation_actions.snapshot'} <= set(_everywhere(db, word))

    _delete(app, anna, post)
    assert _everywhere(db, word) == []
    for viewer in (None, anna, bram, make_user('moderator')):
        assert _req(_client(app, viewer), 'GET', path).status_code == 404
    page = _req(_client(app), 'GET', f'/forum/kwaliteit/{later.id}').get_data(as_text=True)
    assert word not in page and 'EN: Een later argument.' in page
    assert _award(post.id).status == 'toegekend'   # the row stays, for the counts


def test_moved_contribution_and_objection(app, db, make_user, thread):
    word, anna, moderator = _secret(), make_user(), make_user('moderator')
    post = _reply(app, anna, thread, f'Verplaatst {word}')
    case = conduct.move(post, 'respect', f'Je schreef {word}.', 'nl')
    db.session.commit()
    db.session.add_all([
        ConductObjection(case_id=case.id, text=f'Decided {word}', decision='handhaven', decision_note=word),
        ConductObjection(case_id=case.id, text=f'Open {word}')])
    db.session.commit()
    _delete(app, anna, post)
    assert _everywhere(db, word) == []
    case = ConductCase.query.filter_by(post_id=post.id).one()
    assert case.action == 'verplaatst' and [o.text for o in case.objections] == ['']
    for path in ('/moderator?alle=1', '/achtergrond'):
        page = _req(_client(app, moderator), 'GET', path)
        assert page.status_code == 200 and word not in page.get_data(as_text=True)


def test_the_only_exception_is_the_copy_of_hidden_spam(app, db, make_user, thread, fake_ai):
    word, anna, moderator = _secret(), make_user(), make_user('moderator')
    fake_ai['verdict'].update(conduct_verdict='spam', conduct_explanation=f'Reclame: {word}.')
    post = _reply(app, anna, thread, f'Koop nu {word}')
    assert post.conduct_case.action == 'verborgen'
    _delete(app, anna, post)
    assert set(_everywhere(db, word)) == {'spam_copies.body', 'spam_copies.explanation'}
    page = _req(_client(app, moderator), 'GET', '/moderator?stroom=ai&alle=1').get_data(as_text=True)
    assert f'Koop nu {word}' in page
    assert _req(_client(app, anna), 'GET', '/moderator?stroom=ai&alle=1').status_code == 403
    from app.models import SpamCopy
    quality.delete_for_posts([post.id])   # with the notifications of the moderators; the copy stays
    SpamCopy.query.filter(SpamCopy.body.contains(word)).delete(synchronize_session=False)
    db.session.commit()


def test_a_whole_conversation(app, db, make_user):
    word, anna = _secret(), make_user()
    from app.models import Thread
    conversation = Thread(eyebrow='T', title_prefix='Weg')
    db.session.add(conversation)
    db.session.flush()
    post = Post(thread_id=conversation.id, user_id=anna.id, author_name='', author_username=anna.username,
                body=word, is_op=True, source_lang='nl')
    db.session.add(post)
    db.session.commit()
    issues.log_action(None, 'hide_post', 'post', post.id, post.body)
    db.session.commit()
    _req(_client(app, anna), 'POST', f'/forum/post/{post.id}/verwijderen')
    assert _everywhere(db, word) == []


def test_contributions_deleted_before_this_are_not_public(app, db, make_user, thread, fake_ai):
    """The rows of before: the text still stands in the stored prompts, but no page shows it."""
    word, anna = _secret(), make_user()
    post = _reply(app, anna, thread, f'Oud {word}')
    later = _reply(app, make_user(), thread, 'Later.')
    award = _award(later.id)
    assert quality.EARLIER_LEFT_OUT in award.prompt_text   # a new prompt keeps no text of others
    award.prompt_text = award.prompt_text.replace(quality.EARLIER_LEFT_OUT, f'<post>EN: Oud {word}</post>')
    post.body, post.user_id = Post.DELETED_BODY, None
    db.session.commit()
    assert word in _award(post.id).prompt_text and word in _award(later.id).prompt_text
    assert _req(_client(app), 'GET', f'/forum/kwaliteit/{post.id}').status_code == 404
    page = _req(_client(app), 'GET', f'/forum/kwaliteit/{later.id}')
    assert page.status_code == 200 and word not in page.get_data(as_text=True)


def test_deleted_while_the_ai_is_busy(app, db, make_user, thread, fake_ai, monkeypatch):
    word = _secret()
    post = Post(thread_id=thread.id, author_name='', author_username='x', body=f'Bezig {word}', source_lang='nl')
    db.session.add(post)
    db.session.commit()
    monkeypatch.setattr(quality, '_stored_body', lambda post_id: Post.DELETED_BODY)
    assert quality.judge_post(post.id) is None
    db.session.expire_all()
    assert _award(post.id) is None
    assert ContentTranslation.query.filter_by(object_type='posts', object_id=post.id).count() == 0


def test_a_deleted_contribution_is_not_judged(app, db, make_user, thread, fake_ai):
    post = Post(thread_id=thread.id, author_name='', author_username='x', body=Post.DELETED_BODY, source_lang='nl')
    db.session.add(post)
    db.session.commit()
    assert quality.judge_post(post.id) is None and fake_ai['judge'] == []


@pytest.mark.parametrize('prompt,expected', [
    (None, None), ('', None), ('another shape', None),
    ('a <earlier>\n(none)\n</earlier>\n\nNew contribution to assess:\nx',
     'a <earlier>\n(none)\n</earlier>\n\nNew contribution to assess:\nx'),
    ('a <earlier>\n<post>p</post>\n</earlier>\n\nNew contribution to assess:\nq</post>\n</earlier>\n\n'
     'New contribution to assess:\nx',
     f'a <earlier>\n{quality.EARLIER_LEFT_OUT}\n</earlier>\n\nNew contribution to assess:\nx'),
])
def test_without_earlier(prompt, expected):
    assert quality.without_earlier(prompt) == expected
    assert quality.without_earlier(quality.without_earlier(prompt)) == expected
