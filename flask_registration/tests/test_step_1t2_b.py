"""
Step 1t2, part B: the discussion refreshes by itself (the server side).

B2 the light question: with the ETag of the page the answer is 304 with an
empty body, after a fixed number of queries; B3 a contribution of someone
else comes in the tree at its place under Time and under Best, with one
sentence for screen readers; B4 agree and disagree change the answer; B5 a
contribution a moderator hides is gone from the next answer; B7 the intervals
come from the config. What the page does with the answer (nothing moves, the
scroll position, a hidden tab asks nothing) is checked in a real browser in
tests/test_step_1t2_b_browser.py.
"""
import html
import re

from app.models import ConductCase, Post
from tests.test_background_figures import _issue, made  # noqa: F401  (fixture)
from tests.test_forum_queries import _count_queries
from tests.test_forum_nested import _login, _req
from tests.test_step_1t_d import _discussion, _ids, _post, _stance, people, thread  # noqa: F401  (fixtures)


def _live(page):
    """The address and the ETag the page gives its script."""
    url = re.search(r'data-live-url="([^"]+)"', page)
    etag = re.search(r'data-live-etag="([^"]+)"', page)
    return html.unescape(url.group(1)), etag.group(1)


def _open(app, user, path):
    client = _login(app, user)
    _req(client, 'GET', '/lang/nl')
    page = _req(client, 'GET', path).get_data(as_text=True)
    return client, page


def _ask(client, url, etag, known=None):
    if known is not None:
        url += f'&na={known}'
    return _req(client, 'GET', url, headers={'If-None-Match': etag})


def test_the_intervals_come_from_the_config(app, db, people, thread):
    _discussion(db, thread, people)
    assert app.config['LIVE_DISCUSSION_ACTIVE_SECONDS'] == 5
    assert app.config['LIVE_DISCUSSION_IDLE_SECONDS'] == 30
    assert app.config['LIVE_DISCUSSION_ACTIVE_WINDOW'] == 120
    _client, page = _open(app, people[0], f'/forum/{thread.id}')
    assert 'data-live-active="5"' in page and 'data-live-idle="30"' in page and 'data-live-window="120"' in page
    assert 'id="discussionLive"' in page and 'aria-live="polite"' in page


def test_a_visitor_and_a_branch_ask_nothing(app, db, people, thread):
    op, old, *_rest = _discussion(db, thread, people)
    visitor = app.test_client()
    page = _req(visitor, 'GET', f'/forum/{thread.id}').get_data(as_text=True)
    assert 'data-live-url' not in page
    assert _req(visitor, 'GET', f'/forum/{thread.id}/live?sorteer=tijd&sinds=2026-12-10T10:00:00').status_code == 204
    _client, branch = _open(app, people[0], f'/forum/{thread.id}/tak/{old.id}')
    assert 'data-live-url' not in branch


def test_nothing_new_is_an_empty_answer(app, db, people, thread):
    _discussion(db, thread, people)
    client, page = _open(app, people[0], f'/forum/{thread.id}')
    url, etag = _live(page)
    resp = _ask(client, url, etag)
    assert resp.status_code == 304
    assert resp.get_data() == b''


def test_a_contribution_arrives_under_time(app, db, people, thread):
    op, old, mid, new, low, sub = _discussion(db, thread, people)
    client, page = _open(app, people[0], f'/forum/{thread.id}?sorteer=tijd')
    url, etag = _live(page)
    known = max(_ids(page))
    fresh = _post(db, thread, people[1], 'net binnen', 0)
    reply = _post(db, thread, people[2], 'antwoord op midden', 0, parent=mid)
    db.session.commit()
    resp = _ask(client, url, etag, known)
    assert resp.status_code == 200
    data = resp.get_json()
    # Time: the new one at the bottom, the reply under its reaction.
    assert _ids(data['html']) == [op.id, old.id, sub.id, mid.id, reply.id, new.id, low.id, fresh.id]
    assert data['announce'] == '2 nieuwe reacties'
    # Asked again with the new ETag: nothing new.
    again = _ask(client, url, resp.headers['ETag'], max(_ids(data['html'])))
    assert again.status_code == 304


def test_a_contribution_arrives_under_best_at_its_place(app, db, people, thread):
    op, old, mid, new, low, sub = _discussion(db, thread, people)
    client, page = _open(app, people[0], f'/forum/{thread.id}?sorteer=beste')
    url, etag = _live(page)
    assert 'sorteer=beste' in url
    fresh = _post(db, thread, people[1], 'net binnen', 0)
    db.session.commit()
    data = _ask(client, url, etag, max(_ids(page))).get_json()
    # Best: marked, then +2 (newest first), then 0 (the new one), then -1.
    assert _ids(data['html']) == [op.id, mid.id, new.id, old.id, sub.id, fresh.id, low.id]
    assert data['announce'] == '1 nieuwe reactie'


def test_your_own_contribution_is_not_announced(app, db, people, thread):
    _discussion(db, thread, people)
    client, page = _open(app, people[0], f'/forum/{thread.id}')
    url, etag = _live(page)
    _post(db, thread, people[0], 'van mezelf', 0)
    db.session.commit()
    data = _ask(client, url, etag, max(_ids(page))).get_json()
    assert data['announce'] == ''


def test_agree_and_disagree_change_the_answer(app, db, people, thread):
    op, old, mid, new, low, sub = _discussion(db, thread, people)
    client, page = _open(app, people[0], f'/forum/{thread.id}?sorteer=beste')
    url, etag = _live(page)
    _stance(db, low, people[1:], eens=4)
    db.session.commit()
    resp = _ask(client, url, etag, max(_ids(page)))
    assert resp.status_code == 200
    tree = resp.get_json()['html']
    counts = re.search(rf'id="post-{low.id}".*?gu-stance__count">(\d+)<', tree, re.S)
    assert counts.group(1) == '4'
    assert resp.get_json()['announce'] == ''
    # A changed stance (agree to disagree) is new too.
    etag2 = resp.headers['ETag']
    from app.models import PostLike
    like = PostLike.query.filter_by(post_id=low.id, user_id=people[1].id).first()
    like.stance = 'oneens'
    db.session.commit()
    assert _ask(client, url, etag2).status_code == 200


def test_a_hidden_contribution_is_gone_at_the_next_answer(app, db, people, thread):
    op, old, mid, new, low, sub = _discussion(db, thread, people)
    client, page = _open(app, people[1], f'/forum/{thread.id}')
    url, etag = _live(page)
    case = ConductCase(post_id=low.id, action='verborgen', source='moderator')
    db.session.add(case)
    db.session.commit()
    try:
        resp = _ask(client, url, etag)
        assert resp.status_code == 200
        assert low.id not in _ids(resp.get_json()['html'])
    finally:
        db.session.delete(case)
        db.session.commit()


def test_a_deleted_contribution_changes_the_answer(app, db, people, thread):
    op, old, mid, new, low, sub = _discussion(db, thread, people)
    client, page = _open(app, people[0], f'/forum/{thread.id}')
    url, etag = _live(page)
    low.body = Post.DELETED_BODY
    db.session.commit()
    assert _ask(client, url, etag).status_code == 200


def _queries(app, db, people, thread, extra):
    for n in range(extra):
        _post(db, thread, people[n % 6], f'extra {n}', 30 + n)
    db.session.commit()
    client, page = _open(app, people[0], f'/forum/{thread.id}')
    url, etag = _live(page)
    with _count_queries() as same:
        assert _ask(client, url, etag).status_code == 304
    _post(db, thread, people[1], 'nieuw', 0)
    db.session.commit()
    with _count_queries() as changed:
        assert _ask(client, url, etag).status_code == 200
    return same, changed


def test_a_fixed_number_of_queries(app, db, people, thread):
    _discussion(db, thread, people)
    small_same, small_changed = _queries(app, db, people, thread, 0)
    big_same, big_changed = _queries(app, db, people, thread, 12)
    assert len(small_same) == len(big_same)
    assert len(small_changed) == len(big_changed)
    # Nothing new: the reader, the access check and one query for the state.
    assert len(small_same) <= 4
    assert sum('post_likes' in q and 'conduct_cases' in q for q in small_same) == 1


def test_the_issue_page_refreshes_too(app, db, people, made):
    issue = _issue(db, people[0], made)
    client, page = _open(app, people[1], f'/vraagstuk/{issue.id}')
    url, etag = _live(page)
    assert url.startswith(f'/forum/{issue.thread_id}/live?')
    assert _ask(client, url, etag).status_code == 304
    reply = Post(thread_id=issue.thread_id, user_id=people[2].id, author_name='Deel N',
                 author_username=people[2].username, body='Een reactie in het vraagstuk', source_lang='nl')
    db.session.add(reply)
    db.session.commit()
    data = _ask(client, url, etag, 0).get_json()
    assert _ids(data['html']) == [reply.id]
    assert data['announce'] == '1 nieuwe reactie'
