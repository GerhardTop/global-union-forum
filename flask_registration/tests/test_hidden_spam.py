"""31 December 2026: the AI hides a contribution as spam. Moderators get a
notification and see the whole text behind Review; a copy of the text stays 90
days, only for them, also when the author deletes the contribution."""
import re
import uuid
from datetime import datetime, timedelta

import pytest

from app import conduct, notifications, tenants, users
from app.models import ConductCase, Notification, Post, SpamCopy
from tests.test_forum_conduct import (SPAM, VIOLATION, _client, _get, _reply, _req, _verdict, fake_ai,  # noqa: F401
                                      make_thread, make_user, thread)
from tests.test_forum_conduct import _fresh_rate_limits  # noqa: F401

LIST = '/moderator?stroom=ai&alle=1'


@pytest.fixture(autouse=True)
def no_copies(db):
    yield
    with tenants.activate('gu'):
        db.session.rollback()
        SpamCopy.query.delete()
        db.session.commit()


@pytest.fixture
def spam(app, db, make_user, thread, fake_ai):  # noqa: F811
    """(author, post): a long contribution the AI hid; the end is past the 140 characters of the row."""
    fake_ai['verdict'] = _verdict(**SPAM)
    author = make_user()
    post = _reply(app, author, thread, f'Koop horloges {uuid.uuid4().hex[:8]}. ' + 'Heel goedkoop. ' * 20 + 'EINDE.')
    return author, post


def _copy(post_id):
    return SpamCopy.query.filter_by(post_id=post_id).one_or_none()


def _delete(app, author, post):
    assert _req(_client(app, author), 'POST', f'/forum/post/{post.id}/verwijderen').status_code == 302


def test_moderators_get_a_notification_and_the_author_does_not(app, db, make_user, thread, fake_ai):  # noqa: F811
    moderator, writer, member = make_user('moderator'), make_user('moderator'), make_user()
    fake_ai['verdict'] = _verdict(**SPAM)
    post = _reply(app, writer, thread, f'Reclame {uuid.uuid4().hex[:8]}')
    rows = Notification.query.filter_by(post_id=post.id, category='hidden').all()
    got = {n.user_id for n in rows}
    assert moderator.id in got and writer.id not in got and member.id not in got
    with app.test_request_context():
        text, url = notifications.notification_line(next(n for n in rows if n.user_id == moderator.id), 'nl')
    assert text == 'De AI heeft een bijdrage als spam verborgen.'
    assert url == f'/moderator?stroom=ai&alle=1#hidden-{post.id}'
    page = _get(app, moderator, url.split('#')[0]).get_data(as_text=True)
    assert f'id="hidden-{post.id}"' in page


def test_only_for_spam_and_only_by_the_ai(app, db, make_user, thread, fake_ai):  # noqa: F811
    moderator = make_user('moderator')
    fake_ai['verdict'] = _verdict(**VIOLATION)
    moved = _reply(app, make_user(), thread, f'Overtreding {uuid.uuid4().hex[:8]}')
    fake_ai['verdict'] = _verdict()
    by_hand = _reply(app, make_user(), thread, f'Met de hand {uuid.uuid4().hex[:8]}')
    conduct.hide(by_hand, 'Reclame.', 'nl', actor=moderator)
    db.session.commit()
    for post in (moved, by_hand):
        assert _copy(post.id) is None
        assert Notification.query.filter_by(post_id=post.id, category='hidden').count() == 0


def test_the_whole_text_is_behind_review_for_moderators_only(app, db, make_user, thread, spam):  # noqa: F811
    _author, post = spam
    page = _get(app, make_user('moderator'), LIST).get_data(as_text=True)
    row = page.split(f'id="hidden-{post.id}"')[1]
    head, panel = row.split('<details', 1)
    assert 'EINDE.' not in head and 'EINDE.' in panel.split('</details>')[0]
    member = make_user()
    assert _get(app, member, LIST).status_code == 403
    for viewer in (member, None):
        assert 'EINDE.' not in _get(app, viewer, f'/forum/{thread.id}').get_data(as_text=True)


def test_the_copy_stays_when_the_author_deletes_the_contribution(app, db, make_user, thread, spam):  # noqa: F811
    author, post = spam
    _delete(app, author, post)
    db.session.expire_all()
    assert db.session.get(Post, post.id).body == Post.DELETED_BODY
    page = _get(app, make_user('moderator'), LIST).get_data(as_text=True)
    assert 'EINDE.' in page and author.username in page
    # Nothing left to put back.
    assert f'/forum/handhaving/{post.id}/terugplaatsen' not in page
    assert _get(app, author, LIST).status_code == 403


def test_your_own_copy_is_not_in_your_list(app, db, make_user, thread, fake_ai):  # noqa: F811
    writer = make_user('moderator')
    fake_ai['verdict'] = _verdict(**SPAM)
    post = _reply(app, writer, thread, f'Reclame van een moderator {uuid.uuid4().hex[:8]}')
    body = post.body
    _delete(app, writer, post)
    assert body not in _get(app, writer, LIST).get_data(as_text=True)
    assert body in _get(app, make_user('moderator'), LIST).get_data(as_text=True)


def test_an_ordinary_deleted_contribution_is_gone(app, db, make_user, thread, fake_ai):  # noqa: F811
    author = make_user()
    post = _reply(app, author, thread, f'Een gewone bijdrage {uuid.uuid4().hex[:8]}')
    _delete(app, author, post)
    assert _copy(post.id) is None and post.body == Post.DELETED_BODY


def test_restoring_or_moving_deletes_the_copy_at_once(app, db, make_user, thread, fake_ai):  # noqa: F811
    fake_ai['verdict'] = _verdict(**SPAM)
    moderator = make_user('moderator')
    one, two = (_reply(app, make_user(), thread, f'Reclame {uuid.uuid4().hex[:8]}') for _ in range(2))
    assert _copy(one.id) is not None
    assert _req(_client(app, moderator), 'POST', f'/forum/handhaving/{one.id}/terugplaatsen').status_code == 302
    conduct.move(two, 'respect', 'Toch een overtreding.', 'nl', actor=moderator)
    db.session.commit()
    assert _copy(one.id) is None and _copy(two.id) is None


def test_ninety_days_from_the_hiding(app, db, make_user, thread, spam, monkeypatch):  # noqa: F811
    author, post = spam
    _delete(app, author, post)
    hidden_at = _copy(post.id).created_at
    assert abs(hidden_at - ConductCase.query.filter_by(post_id=post.id).one().acted_at) < timedelta(seconds=1)
    almost, past = (hidden_at + timedelta(days=90, seconds=s) for s in (-5, 5))
    assert conduct.purge_copies(now=almost) == 0
    assert [c.post_id for c in conduct.copies_of_deleted(now=almost)] == [post.id]
    assert conduct.copies_of_deleted(now=past) == []          # not shown any more, also before the tick
    monkeypatch.setenv('TICK_SECRET', 'geheim-kopie')
    _copy(post.id).created_at = datetime.utcnow() - timedelta(days=90, seconds=5)
    db.session.commit()
    resp = app.test_client().post('/intern/tik', headers={'Authorization': 'Bearer geheim-kopie'})
    assert resp.get_json()['spam_copies_removed'] == 1 and _copy(post.id) is None


def test_a_deleted_fact_keeps_its_copy(app, db, make_user, thread, fake_ai):  # noqa: F811
    from app import quality
    author = make_user()
    fact = Post(thread_id=thread.id, user_id=author.id, author_username=author.username, author_name='', body='Tekst.',
                kind='feit', fact_type='feit', fact_title='Koop nu', fact_source='https://example.org', source_lang='nl')
    db.session.add(fact)
    db.session.commit()
    conduct.hide(fact, 'Reclame.', 'nl')
    db.session.commit()
    quality.delete_for_posts([fact.id])
    db.session.delete(fact)
    db.session.commit()
    [copy] = SpamCopy.query.filter_by(user_id=author.id).all()
    assert (copy.post_id, copy.title, copy.body, copy.source) == (None, 'Koop nu', 'Tekst.', 'https://example.org')
    page = _get(app, make_user('moderator'), LIST).get_data(as_text=True)
    assert 'Koop nu' in page and 'https://example.org' in page


def test_a_deleted_account(app, db, make_user, thread, spam):  # noqa: F811
    """Deleting your account anonymises it: the copy stays its 90 days, without the account."""
    author, post = spam
    name = author.username
    _delete(app, author, post)
    users.anonymise(author, actor=author, reason='self')
    db.session.commit()
    copy = _copy(post.id)
    assert copy is not None and copy.user_id is None
    page = _get(app, make_user('moderator'), LIST).get_data(as_text=True)
    assert 'EINDE.' in page and 'Voormalig account' in page and name not in page


def test_an_account_deleted_by_the_admin_takes_its_copies_along(app, db, make_user, thread, spam):  # noqa: F811
    from app import quality
    author, post = spam
    quality.detach_user(author.id)
    db.session.commit()
    assert _copy(post.id) is None


@pytest.mark.parametrize('lang, days', [('nl', '90 dagen'), ('en', '90 days'), ('de', '90 Tage'), ('es', '90 días'),
                                        ('fr', '90 jours'), ('ja', '90日間')])
def test_the_privacy_statement_of_both_brands(app, wikipolitics, lang, days):
    from tests.conftest import WP
    for base in ('https://globalunionforum.org', WP):
        client = app.test_client()
        client.get(f'/lang/{lang}', base_url=base)
        page = _req(client, 'GET', '/privacy', base_url=base).get_data(as_text=True)
        section = re.search(r'<section id="bewaren">.*?</section>', page, re.S)[0]
        assert days in section, base
