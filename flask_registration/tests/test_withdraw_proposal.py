"""Withdrawing your own proposal (1 January 2027): whoever made it can, without
reactions, until the phase Voting begins, and not after it, online and at an
event, for both brands. Moderators and admins keep their rights."""
import html
from datetime import datetime

import pytest

from app import db as _db, issue_proposals as ip, issues, tenants
from app.models import IssueProposal, IssueProposalVote, Post, User
from tests.conftest import remove_users
from tests.test_delete_issue import _clean_session  # noqa: F401  (autouse fixture)
from tests.test_events_manage import _event, _issue_in
from tests.test_issue_polish import _client, _issue, _req, make_user  # noqa: F401  (fixture)

UNTIL_VOTE = 'Je kunt je eigen voorstel intrekken tot het stemmen begint, zolang er nog geen reacties zijn.'
NO_VOTE = 'Je kunt je eigen voorstel intrekken zolang er nog geen reacties zijn.'
PHASES = [('feiten', True), ('bijstellen', True), ('stemmen', False), ('samenvatten', False), ('vervolg', False)]


def _made(issue, maker, phase, statement='Plant meer bomen'):
    proposal = ip.create(issue, maker, statement)
    issue.phase = phase
    issue.phase_started_at = datetime.utcnow()
    _db.session.commit()
    return proposal


def _path(proposal):
    return f'/vraagstuk/{proposal.issue_id}/voorstel/{proposal.id}'


def _button(client, proposal):
    resp = _req(client, 'GET', _path(proposal))
    assert resp.status_code == 200
    page = html.unescape(resp.get_data(as_text=True))
    assert ('id="intrekken"' in page) == (f'{_path(proposal)}/verwijderen' in page)
    return page if 'id="intrekken"' in page else None


def _try(client, proposal):
    """The status of the address itself: the confirmation page, and deleting."""
    path, title = f'{_path(proposal)}/verwijderen', proposal.statement
    return (_req(client, 'GET', path).status_code,
            _req(client, 'POST', path, data={'confirm_title': title}).status_code)


def _check(client, maker, proposal, allowed):
    proposal_id = proposal.id
    assert issues.can_delete_proposal(maker, proposal) is allowed
    page = _button(client, proposal)
    assert (page is not None) is allowed
    if allowed:
        assert UNTIL_VOTE in page
    assert _try(client, proposal) == ((200, 302) if allowed else (403, 403))
    _db.session.expire_all()
    assert (_db.session.get(IssueProposal, proposal_id) is None) is allowed


@pytest.mark.parametrize('phase,allowed', PHASES)
def test_online_until_voting_begins(app, make_user, phase, allowed):
    maker = make_user()
    proposal = _made(_issue(_db, make_user(), final_vote=True), maker, phase)
    _check(_client(app, maker), maker, proposal, allowed)


@pytest.mark.parametrize('phase,allowed', PHASES)
def test_at_an_event_until_voting_begins(app, make_user, monkeypatch, phase, allowed):
    monkeypatch.setitem(app.config, 'EVENTS', True)
    organiser, maker = make_user('moderator'), make_user()
    event = _event(organiser, final_vote='1')
    proposal = _made(_issue_in(event, organiser), maker, phase)
    client = _client(app, maker)
    assert _req(client, 'GET', f'/{event.code}').status_code == 200      # takes part
    _check(client, maker, proposal, allowed)


def test_wikipolitics_has_the_same_rule(app, wikipolitics):
    made = []
    try:
        with tenants.activate('wp'):
            maker = User(username='wp_intrekken', email='wp_intrekken@example.com', verified=True, password_hash='x')
            maker.set_role('contributor')
            maker.accept_rules()
            _db.session.add(maker)
            _db.session.commit()
            made.append(maker.id)
            issue = issues.create({'title': 'Intrekken bij wp', 'intro': 'Uitleg.', 'kind': 'online',
                                   'area_scope': 'world', 'theme': 'wonen'}, maker)
            _db.session.commit()
            proposal = _made(issue, maker, 'bijstellen')
            assert issues.can_delete_proposal(maker, proposal)
            issue.phase = 'stemmen'
            _db.session.commit()
            assert not issues.can_delete_proposal(maker, proposal)
            issues.purge(issue)
            _db.session.commit()
    finally:
        with tenants.activate('wp'):
            _db.session.rollback()
            remove_users(made)


def test_without_a_voting_phase_as_before(app, make_user):
    maker = make_user()
    issue = _issue(_db, make_user())
    issue.phase_set = 'feiten,vervolg'
    proposal = _made(issue, maker, 'vervolg')
    page = _button(_client(app, maker), proposal)
    assert page and NO_VOTE in page and UNTIL_VOTE not in page
    assert _try(_client(app, maker), proposal) == (200, 302)


def test_a_reaction_still_ends_it_before_the_vote(app, make_user):
    maker, other = make_user(), make_user()
    proposal = _made(_issue(_db, make_user()), maker, 'feiten')
    _db.session.add(Post(thread_id=proposal.issue.thread_id, user_id=other.id, author_name='',
                         author_username=other.username, body='Een reactie.', source_lang='nl',
                         issue_proposal_id=proposal.id))
    _db.session.commit()
    _check(_client(app, maker), maker, proposal, False)


def test_moderators_and_admins_keep_their_rights_during_the_vote(app, make_user):
    maker, owner = make_user(), make_user('moderator')
    issue = _issue(_db, owner)
    for who in (owner, make_user('senior_moderator'), make_user(admin=True)):
        proposal = _made(issue, maker, 'stemmen', f'Voorstel voor {who.username}')
        assert issues.can_delete_proposal(who, proposal), who.role
        assert _try(_client(app, who), proposal) == (200, 302)
    # A moderator without rights on this issue has none for a proposal of someone else either.
    assert _try(_client(app, make_user('moderator')), _made(issue, maker, 'stemmen')) == (403, 403)


def test_deleting_the_account_during_the_vote_works_as_before(app, make_user):
    maker, voter = make_user(), make_user('voter')
    proposal = _made(_issue(_db, make_user(), support_threshold=1), maker, 'feiten')
    ip.support(proposal, voter)
    proposal.issue.phase = 'stemmen'
    _db.session.commit()
    assert _req(_client(app, voter), 'POST', f'{_path(proposal)}/stemmen', data={'choice': 'voor'}).status_code == 302
    proposal_id, maker_id = proposal.id, maker.id
    assert _req(_client(app, maker), 'POST', '/account/verwijderen').status_code == 302
    _db.session.expire_all()
    assert _db.session.get(User, maker_id).is_deleted
    assert _db.session.get(IssueProposal, proposal_id) is not None
    assert IssueProposalVote.query.filter_by(proposal_id=proposal_id).count() == 1
