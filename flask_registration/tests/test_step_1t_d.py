"""
Step 1t, part D (family test point a): sorting a discussion on Best or Time
(docs/design/discussie-sorteren.html).

D2 Best: contributions with a mark of quality first, then agree minus
disagree, the newest first on a tie; only the first replies move. D3 Time:
the order of posting. D4 the default (Time below 10, Best from 10) and
sorteer= in the address. D5 the i button. D6 the FAQ question. D7 the facts
keep their order (they are outside the discussion tree).
"""
import re
import uuid
from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest

from app import bcrypt
from app.models import Post, PostLike, QualityAward, Thread, User
from app.routes.forum import BEST_FROM, best_order, discussion_sort
from tests.test_forum_nested import _delete_thread, _login, _req


def _ids(page):
    """The post ids in the order of the page."""
    return [int(i) for i in re.findall(r'id="node-(\d+)"', page)]


@pytest.fixture
def people(db):
    tag = uuid.uuid4().hex[:8]
    users = []
    for n in range(6):
        u = User(username=f'ds{tag}{n}', first_name='Deel', last_name=f'N{n}',
                 email=f'ds{tag}{n}@example.com',
                 password_hash=bcrypt.generate_password_hash('Sterk1!ww').decode('utf-8'),
                 verified=True)
        u.accept_rules()
        db.session.add(u)
        users.append(u)
    db.session.commit()
    yield users
    for u in users:
        PostLike.query.filter_by(user_id=u.id).delete()
        for p in Post.query.filter_by(user_id=u.id):
            p.user_id = None
        db.session.delete(u)
    db.session.commit()


@pytest.fixture
def thread(db):
    t = Thread(eyebrow='Test', title_prefix='Sorteren ' + uuid.uuid4().hex[:6])
    db.session.add(t)
    db.session.commit()
    yield t
    for p in Post.query.filter_by(thread_id=t.id):
        PostLike.query.filter_by(post_id=p.id).delete()
        QualityAward.query.filter_by(post_id=p.id).delete()
    db.session.commit()
    _delete_thread(db, t)


def _post(db, thread, user, body, minutes, parent=None, op=False):
    p = Post(thread_id=thread.id, user_id=user.id, parent_id=parent.id if parent else None,
             author_name='Deel N', author_username=user.username, body=body, source_lang='nl',
             is_op=op, created_at=datetime.utcnow() - timedelta(minutes=minutes))
    db.session.add(p)
    db.session.flush()
    return p


def _stance(db, post, users, eens=0, oneens=0):
    for u in users[:eens]:
        db.session.add(PostLike(post_id=post.id, user_id=u.id, stance='eens'))
    for u in users[eens:eens + oneens]:
        db.session.add(PostLike(post_id=post.id, user_id=u.id, stance='oneens'))


def _discussion(db, thread, people):
    """OP plus four first replies and one reply under the oldest:
    old (+2), mid (marked, 0), new (+2, newer than old), low (-1)."""
    op = _post(db, thread, people[0], 'opening', 100, op=True)
    old = _post(db, thread, people[1], 'oud', 90)
    mid = _post(db, thread, people[2], 'midden', 80)
    new = _post(db, thread, people[3], 'nieuw', 70)
    low = _post(db, thread, people[4], 'laag', 60)
    sub = _post(db, thread, people[5], 'antwoord', 50, parent=old)
    _stance(db, old, people[2:], eens=2)
    _stance(db, new, people[1:], eens=3, oneens=1)
    _stance(db, low, people, oneens=1)
    db.session.add(QualityAward(post_id=mid.id, source='ai', status='toegekend', criterion='K1', post_lang='nl'))
    db.session.commit()
    return op, old, mid, new, low, sub


# ── D2, D4: the order and the default (unit) ─────────────────────────────

def _p(pid, minutes):
    return SimpleNamespace(id=pid, is_deleted_body=False,
                           created_at=datetime(2026, 1, 1) + timedelta(minutes=minutes))


def test_best_marked_first_then_score_then_newest():
    a, b, c, d = _p(1, 1), _p(2, 2), _p(3, 3), _p(4, 4)
    awards = {4: SimpleNamespace(status='toegekend'), 3: SimpleNamespace(status='afgewezen')}
    counts = {1: {'eens': 3, 'oneens': 0}, 2: {'eens': 3, 'oneens': 0}, 3: {'eens': 5, 'oneens': 1}}
    assert [p.id for p in best_order([a, b, c, d], awards, {}, counts, None)] == [4, 3, 2, 1]


def test_removed_post_loses_its_mark():
    a, b = _p(1, 1), _p(2, 2)
    awards = {1: SimpleNamespace(status='toegekend')}
    cases = {1: SimpleNamespace(removes_from_thread=True)}
    assert [p.id for p in best_order([a, b], awards, cases, {}, None)] == [2, 1]


def test_default_time_below_ten_best_from_ten():
    assert BEST_FROM == 10
    assert discussion_sort(None, 9) == 'tijd'
    assert discussion_sort(None, 10) == 'beste'
    assert discussion_sort('tijd', 50) == 'tijd'
    assert discussion_sort('beste', 1) == 'beste'
    assert discussion_sort('onzin', 1) == 'tijd'


# ── D1 to D5 on the page ─────────────────────────────────────────────────

def test_best_and_time_on_the_page(app, db, people, thread):
    op, old, mid, new, low, sub = _discussion(db, thread, people)
    client = _login(app, people[0])
    _req(client, 'GET', '/lang/nl')
    best = _req(client, 'GET', f'/forum/{thread.id}?sorteer=beste').get_data(as_text=True)
    # Marked first, then +2 newest first (new before old), the reply stays under old.
    assert _ids(best) == [op.id, mid.id, new.id, old.id, sub.id, low.id]
    time = _req(client, 'GET', f'/forum/{thread.id}?sorteer=tijd').get_data(as_text=True)
    assert _ids(time) == [op.id, old.id, sub.id, mid.id, new.id, low.id]
    # Five contributions: Time is the default.
    assert _ids(_req(client, 'GET', f'/forum/{thread.id}').get_data(as_text=True)) == _ids(time)


def test_default_switches_at_ten(app, db, people, thread):
    op = _post(db, thread, people[0], 'opening', 200, op=True)
    posts = [_post(db, thread, people[n % 6], f'b{n}', 150 - n) for n in range(9)]
    _stance(db, posts[0], people, oneens=2)
    db.session.commit()
    client = _login(app, people[0])
    page = _req(client, 'GET', f'/forum/{thread.id}').get_data(as_text=True)
    assert _ids(page)[1] == posts[0].id                       # 9: Time
    assert 'value="tijd" selected' in page
    _post(db, thread, people[1], 'b9', 10)
    db.session.commit()
    page = _req(client, 'GET', f'/forum/{thread.id}').get_data(as_text=True)
    assert _ids(page)[-1] == posts[0].id                      # 10: Best, -2 last
    assert 'value="beste" selected' in page


def test_sort_form_and_i_button_in_dutch(app, db, people, thread):
    _discussion(db, thread, people)
    client = _login(app, people[0])
    _req(client, 'GET', '/lang/nl')
    page = _req(client, 'GET', f'/forum/{thread.id}?x=1').get_data(as_text=True)
    form = page.split('data-discsort', 1)[1].split('</form>', 1)[0]
    assert '>Sorteren</label>' in form
    assert '>Beste</option>' in form and '>Tijd</option>' in form
    assert 'name="x" value="1"' in form                       # other choices stay
    assert 'aria-label="Hoe werkt Beste?"' in form
    assert ('Eerst bijdragen met een keurmerk, daarna de rest. In beide groepen: '
            'meeste eens min oneens bovenaan.') in form
    assert 'discsort.js' in page


def test_faq_question(app):
    client = app.test_client()
    _req(client, 'GET', '/lang/nl')
    page = _req(client, 'GET', '/faq').get_data(as_text=True)
    assert 'Hoe werkt de volgorde Beste in een discussie?' in page
    # At the end of theme 3 (How it works), so the numbered anchors (faq-3-5) stay.
    assert page.index('Hoe voorkomen jullie dubbel stemmen') < page.index('Hoe werkt de volgorde Beste')
    assert page.index('Hoe werkt de volgorde Beste') < page.index('Account en privacy')


def test_issue_discussion_small_and_enlarged(app, db, people):
    from app import issues
    from tests.test_delete_issue import _cleanup
    issue = issues.create({'title': 'Sorteer ' + uuid.uuid4().hex[:6], 'intro': 'Uitleg.', 'kind': 'online',
                           'area_scope': 'world'}, people[0])
    db.session.commit()
    thread = issue.thread
    a = _post(db, thread, people[1], 'eerste', 30)
    b = _post(db, thread, people[2], 'tweede', 20)
    _stance(db, b, people, eens=2)
    db.session.commit()
    client = _login(app, people[0])
    _req(client, 'GET', '/lang/nl')
    for extra in ('', '&vergroot=discussie'):
        page = _req(client, 'GET', f'/vraagstuk/{issue.id}?sorteer=beste{extra}').get_data(as_text=True)
        assert 'data-discsort' in page and 'action="/vraagstuk/%d#panel-discussion"' % issue.id in page
        assert _ids(page).index(b.id) < _ids(page).index(a.id)
    page = _req(client, 'GET', f'/vraagstuk/{issue.id}?sorteer=tijd').get_data(as_text=True)
    assert _ids(page).index(a.id) < _ids(page).index(b.id)
    for p in (a, b):
        PostLike.query.filter_by(post_id=p.id).delete()
    db.session.commit()
    _cleanup(issue.id)
