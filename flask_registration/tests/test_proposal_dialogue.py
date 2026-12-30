"""
The dialogue at a proposal (PROPOSAL_DIALOGUE, step 1 of the build order of
30 December 2026): the reactions at a proposal are the same discussion as at
the issue (replies, branches, agree and disagree, the mark of quality,
reporting, editing and deleting, Best or Time), split per version. The
discussion of the issue and those of the proposals stay apart.

The server decides the proposal and the version of a reply from its parent,
never from the form: a reply stays with the version where the conversation
began. Every test makes its own users, issue and texts.
"""
import re
import uuid
from datetime import datetime, timedelta

import pytest

from app import issue_proposals as ip
from app.models import Notification, Post
from tests.test_issue_polish import _client, _get, _issue, _req, make_user  # noqa: F401  (fixture)
from tests.test_forum_conduct import _fresh_rate_limits, fake_ai  # noqa: F401  (autouse)


@pytest.fixture
def dialogue(app, monkeypatch):
    monkeypatch.setitem(app.config, 'PROPOSAL_DIALOGUE', True)


def _text(label):
    return f'{label} {uuid.uuid4().hex[:8]}'


def _post(db, issue, user, body, proposal=None, parent=None, version=None, minutes_ago=0):
    post = Post(thread_id=issue.thread_id, user_id=user.id, author_name='', author_username=user.username,
                body=body, source_lang='nl', created_at=datetime.utcnow() - timedelta(minutes=minutes_ago),
                issue_proposal_id=proposal.id if proposal else None,
                proposal_version=(version if version is not None else ip.current_version(proposal)) if proposal else None,
                parent_id=parent.id if parent else None)
    db.session.add(post)
    db.session.commit()
    return post


def _setup(db, make_user):
    host, anna, bob, carol = make_user(), make_user(), make_user(), make_user()
    issue = _issue(db, host, title=_text('Vraagstuk'))
    proposal = ip.create(issue, host, _text('Een stelling'))
    db.session.commit()
    return host, anna, bob, carol, issue, proposal


def _page(issue, proposal):
    return f'/vraagstuk/{issue.id}/voorstel/{proposal.id}'


def _reply(app, user, issue, body, parent=None, proposal=None, **extra):
    data = {'body': body, **extra}
    if parent is not None:
        data['parent_id'] = parent.id
    if proposal is not None:
        data['issue_proposal_id'] = proposal.id
    return _req(_client(app, user), 'POST', f'/forum/{issue.thread_id}', data=data)


def _one(body):
    return Post.query.filter_by(body=body).one_or_none()


# ── The server: proposal and version from the parent ─────────────────────────

def test_reply_takes_proposal_and_version_of_the_top_reaction(app, db, make_user, dialogue):
    host, anna, bob, carol, issue, proposal = _setup(db, make_user)
    top_body = _text('Bovenste reactie')
    r = _reply(app, anna, issue, top_body, proposal=proposal)
    top = _one(top_body)
    assert top.issue_proposal_id == proposal.id and top.proposal_version == 1 and top.parent_id is None
    assert r.headers['Location'].endswith(f'{_page(issue, proposal)}#post-{top.id}')
    # A new version: the branch stays with version 1, a new reaction goes with version 2.
    ip.revise(proposal, proposal.statement + ' Aangepast.', 'Nieuwe toelichting.')
    db.session.commit()
    reply_body = _text('Antwoord')
    r = _reply(app, bob, issue, reply_body, parent=top, proposal=proposal)
    reply = _one(reply_body)
    assert (reply.parent_id, reply.issue_proposal_id, reply.proposal_version) == (top.id, proposal.id, 1)
    assert r.headers['Location'].endswith(f'#post-{reply.id}')
    new_body = _text('Nieuw gesprek')
    _reply(app, carol, issue, new_body, proposal=proposal)
    assert _one(new_body).proposal_version == 2 and _one(new_body).parent_id is None


def test_a_forged_form_does_not_move_a_reply(app, db, make_user, dialogue):
    host, anna, bob, carol, issue, proposal = _setup(db, make_user)
    other = ip.create(issue, host, _text('Ander voorstel'))
    db.session.commit()
    top = _post(db, issue, anna, _text('Reactie'), proposal=proposal)
    ip.revise(proposal, proposal.statement + ' v2', '')
    db.session.commit()
    # A forged version and an extra field: the server takes them from the parent.
    body = _text('Vervalst')
    _reply(app, bob, issue, body, parent=top, proposal=proposal, proposal_version='2', return_proposal='1')
    assert (_one(body).issue_proposal_id, _one(body).proposal_version) == (proposal.id, 1)
    # The page of another proposal: refused.
    body = _text('Verkeerd voorstel')
    _reply(app, bob, issue, body, parent=top, proposal=other)
    assert _one(body) is None


def test_old_branch_without_version_stays_with_the_current_version(app, db, make_user, dialogue):
    host, anna, bob, carol, issue, proposal = _setup(db, make_user)
    old = Post(thread_id=issue.thread_id, user_id=anna.id, author_name='', author_username=anna.username,
               body=_text('Oud'), source_lang='nl', issue_proposal_id=proposal.id, proposal_version=None)
    db.session.add(old)
    db.session.commit()
    body = _text('Antwoord op oud')
    _reply(app, bob, issue, body, parent=old, proposal=proposal)
    assert _one(body).proposal_version is None and _one(body).issue_proposal_id == proposal.id
    ip.revise(proposal, proposal.statement + ' v2', '')
    db.session.commit()
    page = _get(app, _page(issue, proposal), carol)
    current = page.split('id="reacties"')[1]
    assert old.body in current and body in current


@pytest.mark.parametrize('case', ['other_proposal', 'other_thread', 'fact', 'removed', 'own', 'issue_post',
                                  'from_issue_page'])
def test_refused_parents(app, db, make_user, dialogue, case):
    from tests.test_issue_polish import _fact
    host, anna, bob, carol, issue, proposal = _setup(db, make_user)
    other = ip.create(issue, host, _text('Ander voorstel'))
    db.session.commit()
    mine = _post(db, issue, anna, _text('Reactie'), proposal=proposal)
    target, origin, user = mine, proposal, bob
    if case == 'other_proposal':
        target = _post(db, issue, anna, _text('Bij ander'), proposal=other)
    elif case == 'other_thread':
        elsewhere = _issue(db, host, title=_text('Ander vraagstuk'))
        target = Post(thread_id=elsewhere.thread_id, user_id=anna.id, author_name='', author_username=anna.username,
                      body=_text('Elders'), source_lang='nl')
        db.session.add(target)
        db.session.commit()
    elif case == 'fact':
        target = _fact(db, issue, anna, body=_text('Feit'))
    elif case == 'removed':
        from app.models import ConductCase
        db.session.add(ConductCase(post_id=mine.id, action='verborgen', rule='respect', acted_at=datetime.utcnow()))
        db.session.commit()
    elif case == 'own':
        user = anna
    elif case == 'issue_post':
        target = _post(db, issue, anna, _text('Bij het vraagstuk'))
    elif case == 'from_issue_page':
        origin = None
    body = _text('Geweigerd')
    _reply(app, user, issue, body, parent=target, proposal=origin)
    assert _one(body) is None


@pytest.mark.parametrize('case', ['visitor', 'rules', 'suspended', 'thread_closed', 'platform_closed', 'hidden'])
def test_refused_users_and_states(app, db, make_user, dialogue, case):
    host, anna, bob, carol, issue, proposal = _setup(db, make_user)
    top = _post(db, issue, anna, _text('Reactie'), proposal=proposal)
    user = bob
    if case == 'visitor':
        user = None
    elif case == 'rules':
        bob.rules_accepted_at = None
        db.session.commit()
    elif case == 'suspended':
        bob.suspended_until = datetime.utcnow() + timedelta(days=3)
        db.session.commit()
    elif case == 'thread_closed':
        issue.thread.is_closed = True
        db.session.commit()
    elif case == 'platform_closed':
        issue.starts_at = datetime.utcnow() + timedelta(days=2)
        db.session.commit()
    elif case == 'hidden':
        from app import issues
        issues.hide(proposal, host)
        db.session.commit()
    body = _text('Geweigerd')
    client = _client(app, user) if user is not None else _client(app)
    _req(client, 'POST', f'/forum/{issue.thread_id}',
         data={'body': body, 'parent_id': top.id, 'issue_proposal_id': proposal.id})
    assert _one(body) is None
    page = _req(_client(app, user) if user else _client(app), 'GET', _page(issue, proposal))
    if case == 'hidden':
        assert page.status_code == 404
        return
    html = page.get_data(as_text=True)
    assert top.body in html
    assert 'class="gu-post__action gu-post__reply-btn"' not in html and 'id="composerBody"' not in html
    assert 'gu-stance__count' in html   # the counts stay


# ── The two discussions stay apart ───────────────────────────────────────────

def test_no_leak_between_the_discussions(app, db, make_user, dialogue):
    host, anna, bob, carol, issue, proposal = _setup(db, make_user)
    other = ip.create(issue, host, _text('Ander voorstel'))
    db.session.commit()
    issue_post = _post(db, issue, anna, _text('Over het vraagstuk'))
    top = _post(db, issue, anna, _text('Over het voorstel'), proposal=proposal)
    body = _text('Antwoord in de tak')
    _reply(app, bob, issue, body, parent=top, proposal=proposal)
    on_other = _post(db, issue, carol, _text('Over het andere voorstel'), proposal=other)
    cockpit = _get(app, f'/vraagstuk/{issue.id}', carol)
    disc = cockpit.split('id="panel-discussion"')[1].split('id="panel-proposals"')[0]
    assert issue_post.body in disc and top.body not in disc and body not in disc
    page = _get(app, _page(issue, proposal), carol)
    assert top.body in page and body in page
    assert issue_post.body not in page and on_other.body not in page
    thread = _get(app, f'/forum/{issue.thread_id}', carol)
    assert top.body not in thread and body not in thread


# ── The screen ───────────────────────────────────────────────────────────────

def test_page_has_the_discussion_once_with_the_composer_under_it(app, db, make_user, dialogue):
    host, anna, bob, carol, issue, proposal = _setup(db, make_user)
    first = _post(db, issue, anna, _text('Op versie 1'), proposal=proposal, minutes_ago=30)
    under_first = _post(db, issue, bob, _text('Antwoord op versie 1'), proposal=proposal, parent=first,
                        version=1, minutes_ago=25)
    ip.revise(proposal, proposal.statement + ' v2', '')
    db.session.commit()
    top = _post(db, issue, anna, _text('Op versie 2'), proposal=proposal, minutes_ago=20)
    l3 = _post(db, issue, bob, _text('Niveau 3'), proposal=proposal, parent=top, version=2, minutes_ago=15)
    l4 = _post(db, issue, carol, _text('Niveau 4'), proposal=proposal, parent=l3, version=2, minutes_ago=10)
    page = _get(app, _page(issue, proposal), host)
    older, current = page.split('id="reacties"')
    assert first.body in older and under_first.body in older and top.body not in older
    assert top.body in current and l3.body in current and l4.body in current
    assert 'gu-node--l2' in current and 'gu-node--l4' in current
    # The heading counts the replies as well, and the earlier version its own.
    assert '(3)' in current.split('id="reactionsTitle"')[1][:400]
    assert '(2)' in older.split('id="versie-1"')[1]
    # Every id once, the discussion script once, no field at the top, the field at the bottom.
    ids = re.findall(r'\sid="([^"]+)"', page)
    assert len(ids) == len(set(ids)), sorted({i for i in ids if ids.count(i) > 1})
    assert page.count("var csrfToken =") == 1
    assert page.count('id="gu-quality-mark-template"') == 1
    assert 'class="gu-pv__composer"' not in page
    assert current.index(l4.body) < current.index('id="composerBody"')
    assert 'name="sorteer"' in current and 'name="sorteer"' not in older
    # Drafts: one name per proposal, one per reply.
    assert f'data-draft="reaction-{proposal.id}"' in current
    assert f'data-draft="reply-{first.id}"' in older and f'data-draft="reply-{top.id}"' in current
    # Replying in an earlier version: the reply button, with the proposal of the page.
    assert f'id="reply-form-{first.id}"' in older
    form = older.split(f'id="reply-form-{first.id}"')[1].split('</form>')[0]
    assert f'name="issue_proposal_id" value="{proposal.id}"' in form


def test_older_versions_always_on_time_current_on_best_from_ten(app, db, make_user, dialogue):
    host, anna, bob, carol, issue, proposal = _setup(db, make_user)
    old_a = _post(db, issue, anna, _text('Oud eerst'), proposal=proposal, minutes_ago=90)
    old_b = _post(db, issue, bob, _text('Oud daarna'), proposal=proposal, minutes_ago=80)
    from app.models import PostLike
    db.session.add(PostLike(post_id=old_b.id, user_id=carol.id, stance='eens'))
    ip.revise(proposal, proposal.statement + ' v2', '')
    db.session.commit()
    posts = [_post(db, issue, anna if i % 2 else bob, _text(f'Nieuw {i}'), proposal=proposal, minutes_ago=60 - i)
             for i in range(10)]
    db.session.add(PostLike(post_id=posts[0].id, user_id=carol.id, stance='eens'))
    db.session.commit()
    page = _get(app, _page(issue, proposal), host)
    older, current = page.split('id="reacties"')
    assert older.index(old_a.body) < older.index(old_b.body)   # Time, whatever the agrees
    # Ten reactions: Best by default; the one with an agree on top, then the newest.
    assert current.index(posts[0].body) < current.index(posts[9].body) < current.index(posts[1].body)
    timed = _get(app, _page(issue, proposal) + '?sorteer=tijd', host).split('id="reacties"')[1]
    assert timed.index(posts[0].body) < timed.index(posts[1].body) < timed.index(posts[9].body)


def test_switch_off_keeps_the_flat_list_and_refuses_replies(app, db, make_user):
    host, anna, bob, carol, issue, proposal = _setup(db, make_user)
    top = _post(db, issue, anna, _text('Reactie'), proposal=proposal)
    page = _get(app, _page(issue, proposal), bob)
    assert 'class="gu-pv__composer"' in page and 'gu-pv__cmt' in page and 'gu-node' not in page
    body = _text('Antwoord')
    _reply(app, bob, issue, body, parent=top, proposal=proposal)
    assert _one(body) is None


# ── Notification, links, deeper than level 4 ─────────────────────────────────

def _chain(db, issue, proposal, users, depth, version=None):
    posts, parent = [], None
    for i in range(depth):
        parent = _post(db, issue, users[i % len(users)], _text(f'Niveau {i + 2}'), proposal=proposal,
                       parent=parent, version=version, minutes_ago=depth - i)
        posts.append(parent)
    return posts


def test_reply_notification_links_to_the_reaction(app, db, make_user, dialogue):
    from app.routes.forum import post_url
    host, anna, bob, carol, issue, proposal = _setup(db, make_user)
    top = _post(db, issue, anna, _text('Reactie'), proposal=proposal)
    ip.revise(proposal, proposal.statement + ' v2', '')
    db.session.commit()
    body = _text('Antwoord')
    _reply(app, bob, issue, body, parent=top, proposal=proposal)
    reply = _one(body)
    note = Notification.query.filter_by(user_id=anna.id, category='reactie', post_id=reply.id).one()
    r = _req(_client(app, anna), 'GET', f'/meldingen/{note.id}/open')
    assert r.headers['Location'].endswith(f'{_page(issue, proposal)}#post-{reply.id}')
    # The link opens the earlier version on the page (the script opens the details around it).
    page = _get(app, _page(issue, proposal), anna)
    assert f'id="post-{reply.id}"' in page.split('id="versie-1"')[1].split('id="reacties"')[0]
    with app.test_request_context():
        assert post_url(reply) == f'{_page(issue, proposal)}#post-{reply.id}'


def test_past_level_four_the_branch_view_with_a_link_back_to_the_proposal(app, db, make_user, dialogue):
    from app.routes.forum import post_url
    host, anna, bob, carol, issue, proposal = _setup(db, make_user)
    chain = _chain(db, issue, proposal, [anna, bob], 3)   # levels 2, 3, 4
    with app.test_request_context():
        assert post_url(chain[-1]) == f'{_page(issue, proposal)}#post-{chain[-1].id}'
    body = _text('Niveau 5')
    r = _reply(app, carol, issue, body, parent=chain[-1], proposal=proposal)
    deep = _one(body)
    branch = f'/forum/{issue.thread_id}/tak/{chain[-1].id}'
    assert r.headers['Location'].endswith(f'{branch}#post-{deep.id}')
    note = Notification.query.filter_by(post_id=deep.id, category='reactie').one()
    from app.models import User
    assert _req(_client(app, db.session.get(User, note.user_id)), 'GET', f'/meldingen/{note.id}/open').headers['Location'].endswith(
        f'{branch}#post-{deep.id}')
    page = _get(app, _page(issue, proposal), host)
    assert f'href="{branch}"' in page and deep.body not in page
    view = _get(app, branch, host)
    assert deep.body in view and chain[-1].body in view
    back = view.split('class="gu-back"')[1].split('</p>')[0]
    assert f'href="{_page(issue, proposal)}"' in back
    # Replying in the branch view stays with the proposal.
    deeper = _text('Niveau 6')
    _reply(app, anna, issue, deeper, parent=deep, proposal=proposal)
    assert _one(deeper).issue_proposal_id == proposal.id
    # A branch of a hidden proposal: not for whoever may not see the proposal.
    from app import issues
    issues.hide(proposal, host)
    db.session.commit()
    assert _req(_client(app, bob), 'GET', branch).status_code == 404


# ── After edit, delete and report: back on the proposal page ─────────────────

def test_delete_and_report_return_to_the_proposal_page(app, db, make_user, dialogue):
    host, anna, bob, carol, issue, proposal = _setup(db, make_user)
    top = _post(db, issue, anna, _text('Reactie'), proposal=proposal)
    reply = _post(db, issue, bob, _text('Antwoord'), proposal=proposal, parent=top)
    r = _req(_client(app, bob), 'POST', f'/forum/post/{reply.id}/verwijderen')
    assert r.headers['Location'].endswith(f'{_page(issue, proposal)}#post-{reply.id}')
    r = _req(_client(app, carol), 'POST', f'/forum/bijdrage/{top.id}/melden',
             data={'reason': 'Klopt niet.', 'next': f'{_page(issue, proposal)}#post-{top.id}'})
    assert r.headers['Location'].endswith(f'{_page(issue, proposal)}#post-{top.id}')
    r = _req(_client(app, carol), 'POST', f'/forum/bijdrage/{top.id}/melden',
             data={'reason': 'x', 'next': 'https://elders.example/'})
    assert 'elders.example' not in r.headers['Location']
    # Editing: only without replies, in the page (JSON).
    lone = _post(db, issue, carol, _text('Alleen'), proposal=proposal)
    r = _req(_client(app, carol), 'POST', f'/forum/post/{lone.id}/bewerken', data={'body': 'Nieuwe tekst.'})
    assert r.status_code == 200 and db.session.get(Post, lone.id).body == 'Nieuwe tekst.'
    r = _req(_client(app, anna), 'POST', f'/forum/post/{top.id}/bewerken', data={'body': 'Mag niet.'})
    assert r.status_code == 409


def test_refusal_returns_to_the_proposal_page(app, db, make_user, dialogue):
    host, anna, bob, carol, issue, proposal = _setup(db, make_user)
    top = _post(db, issue, anna, _text('Reactie'), proposal=proposal)
    r = _reply(app, anna, issue, _text('Eigen'), parent=top, proposal=proposal)
    assert r.headers['Location'].endswith(f'{_page(issue, proposal)}#post-{top.id}')
    other = ip.create(issue, host, _text('Ander'))
    db.session.commit()
    r = _reply(app, bob, issue, _text('Elders'), parent=top, proposal=other)
    assert r.headers['Location'].endswith(f'{_page(issue, other)}#reacties')


# ── Moved, hidden, deleted ───────────────────────────────────────────────────

def test_moved_hidden_and_deleted_in_a_branch(app, db, make_user, dialogue):
    from app.models import ConductCase
    host, anna, bob, carol, issue, proposal = _setup(db, make_user)
    top = _post(db, issue, anna, _text('Verborgen boven'), proposal=proposal, minutes_ago=5)
    visible = _post(db, issue, bob, _text('Zichtbaar eronder'), proposal=proposal, parent=top, minutes_ago=4)
    moved = _post(db, issue, carol, _text('Verplaatst'), proposal=proposal, minutes_ago=3)
    gone = _post(db, issue, carol, _text('Verwijderd'), proposal=proposal, minutes_ago=2)
    now = datetime.utcnow()
    db.session.add(ConductCase(post_id=top.id, action='verborgen', rule='respect', acted_at=now))
    db.session.add(ConductCase(post_id=moved.id, action='verplaatst', rule='respect', acted_at=now))
    db.session.commit()
    _req(_client(app, carol), 'POST', f'/forum/post/{gone.id}/verwijderen')
    page = _get(app, _page(issue, proposal), host).split('id="reacties"')[1]
    assert top.body not in page and visible.body in page and moved.body not in page and gone.body not in page
    assert f'id="node-{top.id}"' in page          # a placeholder above the visible reply
    # Counted: the visible reply and the deleted one (as in the discussion), not the hidden or moved.
    assert '(2)' in page.split('id="reactionsTitle"')[1][:400]
    show = _get(app, f'/vraagstuk/{issue.id}', host)
    assert '2 reacties' in show.split('id="panel-proposals"')[1]


# ── Counts and withdrawing ───────────────────────────────────────────────────

def test_counts_include_replies_and_withdraw_needs_no_reactions(app, db, make_user, dialogue):
    host, anna, bob, carol, issue, proposal = _setup(db, make_user)
    page = _get(app, _page(issue, proposal), host)
    assert 'id="intrekken"' in page
    top = _post(db, issue, anna, _text('Reactie'), proposal=proposal)
    _reply(app, bob, issue, _text('Antwoord'), parent=top, proposal=proposal)
    show = _get(app, f'/vraagstuk/{issue.id}', host)
    assert '2 reacties' in show.split('id="panel-proposals"')[1]
    page = _get(app, _page(issue, proposal), host)
    assert 'id="intrekken"' not in page
    assert '2 reacties' in page.split('id="panel-proposals"')[1]


def test_purge_proposal_and_issue_remove_branches(app, db, make_user, dialogue):
    from app import issues
    host, anna, bob, carol, issue, proposal = _setup(db, make_user)
    chain = _chain(db, issue, proposal, [anna, bob, carol], 5)
    _reply(app, anna, issue, _text('Nog dieper'), parent=chain[-1], proposal=proposal)
    ids = [p.id for p in Post.query.filter_by(issue_proposal_id=proposal.id)]
    assert len(ids) == 6
    issues.purge_proposal(proposal)
    db.session.expire_all()
    assert Post.query.filter(Post.id.in_(ids)).count() == 0
    second = ip.create(issue, host, _text('Tweede'))
    db.session.commit()
    second_ids = [p.id for p in _chain(db, issue, second, [anna, bob], 4)]
    issues.purge(issue)
    db.session.expire_all()
    assert Post.query.filter(Post.id.in_(second_ids)).count() == 0


# ── A fixed number of queries ────────────────────────────────────────────────

DIALOGUE_QUERIES = {}   # filled below, for the report
# With the switch on the proposal page loads the conversation once (posts, their
# translations, marks, conduct cases, agree and disagree) instead of the flat list;
# a member also reads their own reports, marks reported and agree or disagree.
DIALOGUE_EXTRA = {'visitor': 3, 'member': 6}


def _dialogue_world(db, make_user, versions, depth):
    """A proposal with this many versions; on every version two reactions, each
    with a branch of this depth, with agrees and a mark of quality."""
    from app.models import PostLike, QualityAward
    host, anna, bob, carol, issue, proposal = _setup(db, make_user)
    for v in range(1, versions + 1):
        if v > 1:
            ip.revise(proposal, f'{proposal.statement} v{v}', f'Toelichting {v}.')
            db.session.commit()
        for _ in range(2):
            chain = _chain(db, issue, proposal, [anna, bob, carol], depth, version=v)
            db.session.add(PostLike(post_id=chain[0].id, user_id=host.id, stance='eens'))
            db.session.add(QualityAward(post_id=chain[-1].id, status='toegekend', source='ai',
                                        criterion='K1', post_lang='nl'))
    db.session.commit()
    return issue, proposal, host


@pytest.mark.parametrize('who', ['visitor', 'member'])
def test_queries_do_not_grow_with_versions_and_depth(app, db, make_user, monkeypatch, who):
    from app.models import User
    from tests.test_proposal_queries import _count_queries
    counts = {}
    for versions, depth in ((1, 1), (3, 3), (4, 7)):
        issue, proposal, host = _dialogue_world(db, make_user, versions, depth)
        user_id = host.id if who == 'member' else None
        path = _page(issue, proposal)
        for switch in (False, True):
            monkeypatch.setitem(app.config, 'PROPOSAL_DIALOGUE', switch)
            client = _client(app, db.session.get(User, user_id) if user_id else None)
            _req(client, 'GET', path)
            db.session.commit()
            db.session.expunge_all()
            with _count_queries() as queries:
                resp = _req(client, 'GET', path)
            assert resp.status_code == 200
            counts[(versions, depth, switch)] = len(queries)
    DIALOGUE_QUERIES[who] = counts
    print(f'\nproposal page queries ({who}):', counts)
    assert counts[(1, 1, True)] == counts[(3, 3, True)] == counts[(4, 7, True)], counts
    assert counts[(1, 1, True)] - counts[(1, 1, False)] == DIALOGUE_EXTRA[who], counts


# ── Two brands: the switch is per brand ──────────────────────────────────────

def test_switch_per_brand(app, two_brands):
    from flask import g
    from app import db, issues, tenants
    from tests.conftest import remove_users
    from tests.test_brand_texts import _settings
    from tests.test_tenant_isolation import GU, TEST2, _login, _user
    _settings(PROPOSAL_DIALOGUE=True)
    made = {}
    try:
        for brand in ('gu', 'test2'):
            with tenants.activate(brand), app.test_request_context('/'):
                host, anna, bob = _user(db), _user(db), _user(db)
                issue = issues.create({'title': _text('Vraagstuk'), 'intro': 'Toelichting.', 'kind': 'online'}, host)
                db.session.commit()
                proposal = ip.create(issue, host, _text('Stelling'))
                db.session.commit()
                top = _post(db, issue, anna, _text('Reactie'), proposal=proposal)
                made[brand] = (issue.id, issue.thread_id, proposal.id, top.id, [host.id, anna.id, bob.id])
        bodies = {}
        for brand, base in (('gu', GU), ('test2', TEST2)):
            issue_id, thread_id, proposal_id, top_id, users = made[brand]
            client = _login(app, users[2], base)
            for key in list(vars(g)):
                g.pop(key, None)
            bodies[brand] = _text('Antwoord')
            client.post(f'/forum/{thread_id}', base_url=base,
                        data={'body': bodies[brand], 'parent_id': top_id, 'issue_proposal_id': proposal_id})
        for brand in ('gu', 'test2'):
            with tenants.activate(brand):
                saved = Post.query.filter_by(body=bodies[brand]).one_or_none()
                assert (saved is not None) == (brand == 'test2'), brand
                if saved is not None:
                    assert saved.issue_proposal_id == made[brand][2] and saved.parent_id == made[brand][3]
    finally:
        for brand, (issue_id, _t, _p, _top, users) in made.items():
            with tenants.activate(brand):
                from app.models import Issue
                issue = db.session.get(Issue, issue_id)
                if issue is not None:
                    issues.purge(issue)
                remove_users(users)
