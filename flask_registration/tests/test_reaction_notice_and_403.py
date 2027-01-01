"""
Two things from the live test of 1 January 2027: whoever made a proposal
hears of a reaction to it (PROPOSAL_DIALOGUE, category 'reactie', bundled per
proposal), and after signing in nobody lands on a page that account may not
open; a 403 has its own page.
"""
import json
from datetime import timedelta

import pytest

from app import bcrypt, notifications
from app import issue_proposals as ip
from app.models import Notification, Post
from tests.test_issue_polish import _client, _get, _req, make_user  # noqa: F401  (fixture)
from tests.test_issue_lifecycle import mails  # noqa: F401  (fixture)
from tests.test_forum_conduct import _fresh_rate_limits, fake_ai  # noqa: F401  (autouse)
from tests.test_proposal_version_notice import _text, _world, dialogue  # noqa: F401  (fixture)


def _place(app, user, issue, proposal, parent=None):
    body = _text('Mijn reactie')
    r = _req(_client(app, user), 'POST', f'/forum/{issue.thread_id}',
             data={'body': body, 'issue_proposal_id': proposal.id, 'return_proposal': '1',
                   **({'parent_id': parent.id} if parent else {})})
    assert r.status_code == 302
    return Post.query.filter_by(body=body).one()


def _rows(user, proposal):
    return Notification.query.filter(
        Notification.user_id == user.id, Notification.category == 'reactie',
        Notification.event_key.like(f'issueproposal:{proposal.id}:reaction:%')).order_by(Notification.id).all()


def test_the_maker_hears_of_a_reaction_with_a_link_to_it(app, db, make_user, dialogue):
    host, reactor, _replier, supporter, outsider, issue, proposal = _world(db, make_user)
    post = _place(app, outsider, issue, proposal)
    rows = _rows(host, proposal)
    assert len(rows) == 1 and rows[0].post_id == post.id and rows[0].in_app
    assert _rows(reactor, proposal) == _rows(supporter, proposal) == _rows(outsider, proposal) == []
    with app.test_request_context():
        text, url = notifications.notification_line(rows[0], 'nl')
    assert text == f'Er is op je voorstel ‘{proposal.statement}’ gereageerd.'
    assert url == f'/vraagstuk/{issue.id}/voorstel/{proposal.id}#post-{post.id}'
    # Opening the proposal reads it.
    _get(app, f'/vraagstuk/{issue.id}/voorstel/{proposal.id}', host)
    db.session.expire_all()
    assert _rows(host, proposal)[0].read_at is not None


def test_bundled_per_proposal(app, db, make_user, dialogue):
    host, reactor, _r, _s, outsider, issue, proposal = _world(db, make_user)
    _place(app, outsider, issue, proposal)
    first = _rows(host, proposal)[0]
    first_id, first.created_at = first.id, first.created_at - timedelta(hours=3)
    before = first.created_at
    db.session.commit()
    second = _place(app, reactor, issue, proposal)
    db.session.expire_all()
    rows = _rows(host, proposal)
    assert [r.id for r in rows] == [first_id] and rows[0].post_id == second.id and rows[0].created_at > before
    _req(_client(app, host), 'GET', f'/meldingen/{first_id}/open')
    _place(app, outsider, issue, proposal)
    db.session.expire_all()
    assert len(_rows(host, proposal)) == 2


def test_not_for_own_reaction_a_reply_or_a_hidden_proposal(app, db, make_user, dialogue):
    host, reactor, _r, _s, outsider, issue, proposal = _world(db, make_user)
    _place(app, host, issue, proposal)
    assert _rows(host, proposal) == []
    # A reply goes to whoever is replied to, as before, not to the maker.
    top = Post.query.filter_by(issue_proposal_id=proposal.id, user_id=reactor.id).one()
    reply = _place(app, outsider, issue, proposal, parent=top)
    assert _rows(host, proposal) == []
    assert Notification.query.filter_by(user_id=reactor.id, category='reactie', post_id=reply.id).count() == 1
    # Hidden: the maker may not see it any more.
    proposal.hidden_at = proposal.created_at
    db.session.commit()
    assert notifications.notify_reaction(proposal, top, outsider.id) is None


def test_switch_and_settings(app, db, make_user, mails, monkeypatch):
    host, _a, _b, _c, outsider, issue, proposal = _world(db, make_user)
    monkeypatch.setitem(app.config, 'PROPOSAL_DIALOGUE', False)
    _place(app, outsider, issue, proposal)
    assert _rows(host, proposal) == []
    assert 'Reactie op je bijdrage of voorstel' not in _get(app, '/profiel/meldingen', host)
    monkeypatch.setitem(app.config, 'PROPOSAL_DIALOGUE', True)
    assert 'Reactie op je bijdrage of voorstel' in _get(app, '/profiel/meldingen', host)
    host.notif_prefs = json.dumps({'reactie': {'app': False, 'email': False}})
    db.session.commit()
    _place(app, outsider, issue, proposal)
    assert _rows(host, proposal) == []
    # Email only: one mail per proposal in 24 hours, nothing in the app.
    host.notif_prefs = json.dumps({'reactie': {'app': False, 'email': True}})
    db.session.commit()
    mails.clear()
    _place(app, outsider, issue, proposal)
    _place(app, outsider, issue, proposal)
    db.session.expire_all()
    assert len(mails) == 1
    rows = _rows(host, proposal)
    assert len(rows) == 1 and rows[0].in_app is False
    rows[0].emailed_at -= timedelta(hours=25)
    db.session.commit()
    _place(app, outsider, issue, proposal)
    assert len(mails) == 2


# ── After signing in ─────────────────────────────────────────────────────

def _login(app, db, user, path, monkeypatch):
    monkeypatch.setitem(app.config, 'WTF_CSRF_ENABLED', False)
    user.password_hash = bcrypt.generate_password_hash('Geheim-wachtwoord-1').decode()
    db.session.commit()
    client = app.test_client()
    _req(client, 'GET', path)   # a protected page: to the login page, the way back kept
    resp = _req(client, 'POST', f'/login?next={path}', data={'email': user.email, 'password': 'Geheim-wachtwoord-1'})
    assert resp.status_code == 302
    return client, resp


def _land(client, resp):
    """Follow our own redirects; the last path and response."""
    path = None
    for _ in range(6):
        if resp.status_code not in (301, 302, 303):
            break
        path = resp.headers['Location']
        assert path.startswith('/') and not path.startswith('//'), path
        resp = _req(client, 'GET', path)
    return path, resp


@pytest.mark.parametrize('path', ['/admin', '/moderator'])
def test_an_ordinary_account_lands_on_the_homepage(app, db, make_user, monkeypatch, path):
    user = make_user()
    landed, resp = _land(*_login(app, db, user, path, monkeypatch))
    assert landed == '/' and resp.status_code == 200
    # Opened by hand afterwards: the page "No access", still a 403.
    client = _client(app, user)
    assert _req(client, 'GET', path).status_code == 403


@pytest.mark.parametrize('path', ['/admin', '/moderator', '/profiel/meldingen'])
def test_an_admin_returns_to_the_kept_page(app, db, make_user, monkeypatch, path):
    landed, resp = _land(*_login(app, db, make_user(admin=True), path, monkeypatch))
    assert landed == path and resp.status_code == 200


def test_an_ordinary_page_still_returns(app, db, make_user, monkeypatch):
    landed, resp = _land(*_login(app, db, make_user(), '/profiel/meldingen', monkeypatch))
    assert landed == '/profiel/meldingen' and resp.status_code == 200


def test_no_open_redirect_and_used_once(app, db, make_user, monkeypatch):
    user = make_user()
    for bad in ('//evil.example/x', 'https://evil.example', '/\\evil.example'):
        monkeypatch.setitem(app.config, 'WTF_CSRF_ENABLED', False)
        user.password_hash = bcrypt.generate_password_hash('Geheim-wachtwoord-1').decode()
        db.session.commit()
        resp = _req(app.test_client(), 'POST', '/login', query_string={'next': bad},
                    data={'email': user.email, 'password': 'Geheim-wachtwoord-1'})
        assert resp.status_code == 302 and resp.headers['Location'] == '/'


def test_the_way_back_after_google_goes_through_the_same_check(app, db, make_user, monkeypatch):
    from app.routes.auth import google_client  # noqa: F401  (the name patched below)
    import sys
    user = make_user()

    class FakeGoogle:
        def authorize_access_token(self):
            return {'userinfo': {'email': user.email, 'email_verified': True, 'sub': f'google-{user.id}'}}
    monkeypatch.setattr(sys.modules['app.routes.auth'], 'google_client', lambda: FakeGoogle())
    client = app.test_client()
    _req(client, 'GET', '/admin')   # keeps the way back
    landed, resp = _land(client, _req(client, 'GET', '/auth/google/callback'))
    assert landed == '/' and resp.status_code == 200


def test_the_page_no_access(app, db, make_user):
    client = _client(app, make_user())
    resp = _req(client, 'GET', '/admin', headers={'Accept': 'text/html'})
    page = resp.get_data(as_text=True)
    assert resp.status_code == 403 and 'Geen toegang' in page and 'Je mag deze pagina niet bekijken.' in page
    assert 'href="/"' in page
    for headers in ({'X-Requested-With': 'XMLHttpRequest'}, {'X-Requested-With': 'fetch'},
                    {'X-GU-Background': '1'}, {'Accept': 'application/json'}):
        resp = _req(client, 'GET', '/admin', headers=headers)
        assert resp.status_code == 403 and resp.is_json, headers
