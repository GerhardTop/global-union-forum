"""Step 3b, part E: the phases per brand (PHASES, app/phases.py).

The rules (feiten and vervolg always, samenvatten only with stemmen, the
fixed order) stop a wrong brand at the start. An issue and an event keep the
phases of their brand from when they were made; an old one (empty) keeps
all five, as before. For every valid choice an issue runs from the first to
the last phase, online and inside an event; the form shows only the settings
of phases there are, and without voting no page mentions voting."""
import itertools
import re
import uuid
from dataclasses import replace
from types import MappingProxyType

import pytest

from app import db as _db, issue_lifecycle, issues, phases, tenants
from app.models import ISSUE_PHASES, PROPOSAL_PHASES, Issue, IssueProposalSupport
from tests.test_brand_words import visible_text
from tests.test_issue_polish import _schedule, make_user  # noqa: F401  (fixture)
from tests.test_themes import GU, WP, _client, _fresh_g, _get, _post

# Every valid choice: bijstellen or not, and no voting, voting, or voting with the summary.
COMBOS = [tuple(p for p in phases.BLOCKS if p in ('feiten', 'vervolg') + adjust + vote)
          for adjust, vote in itertools.product(((), ('bijstellen',)),
                                                ((), ('stemmen',), ('stemmen', 'samenvatten')))]
VOTING_WORDS = re.compile(r'\bstem|\bvote|\bvoting', re.I)


def _tag():
    return 'p' + uuid.uuid4().hex[:8]


def _use_phases(combo):
    """Wikipolitics with these phases (the register of the test)."""
    base = tenants.wikipolitics()
    brand = replace(base, settings=MappingProxyType({**base.settings, 'PHASES': combo}))
    tenants.set_source(lambda: (tenants._code_source()[0], brand))


@pytest.fixture()
def people(app, wikipolitics):
    from tests.conftest import remove_users
    from tests.test_tenant_isolation import _user
    made = {}
    with tenants.activate('wp'):
        member = _user(_db)
        organiser = _user(_db)
        organiser.can_organise_events = True
        other = _user(_db)
        _db.session.commit()
        made.update(member=member.id, organiser=organiser.id, other=other.id)
    yield made
    with tenants.activate('wp'):
        _db.session.rollback()
        remove_users(list(made.values()))


# ── the rules ─────────────────────────────────────────────────────────────

def test_the_valid_choices():
    assert len(COMBOS) == 6
    for combo in COMBOS:
        assert phases.problem(combo) is None, combo
    assert phases.problem(phases.BLOCKS) is None


@pytest.mark.parametrize('combo, words', [
    (('bijstellen', 'stemmen', 'vervolg'), 'always needed: feiten'),
    (('feiten', 'stemmen'), 'always needed: vervolg'),
    (('feiten', 'samenvatten', 'vervolg'), 'samenvatten only with stemmen'),
    (('feiten', 'stemmen', 'bijstellen', 'vervolg'), 'the order must be'),
    (('feiten', 'feiten', 'vervolg'), 'twice'),
    (('feiten', 'praten', 'vervolg'), 'unknown phases: praten'),
])
def test_a_wrong_choice_stops_the_start(app, wikipolitics, combo, words):
    assert words in phases.problem(combo)
    _use_phases(combo)
    with pytest.raises(tenants.BadBrand, match='PHASES'):
        phases.check(app)


def test_gu_has_all_five_and_an_old_issue_stays_the_same(app, make_user):
    with tenants.activate('gu'):
        assert phases.of_brand() == phases.BLOCKS
        user = make_user()
        issue = issues.create({'title': f'Oud {_tag()}', 'intro': 'Uitleg.', 'kind': 'online',
                               'area_scope': 'world'}, user)
        _db.session.commit()
        assert issue.phase_set == ','.join(phases.BLOCKS)
        for final_vote, expected in ((True, ISSUE_PHASES), (False, PROPOSAL_PHASES)):
            issue.final_vote = final_vote
            assert issue.phases == expected
            issue.phase_set = None          # made before step 3b
            assert issue.phases == expected
            issue.phase_set = ','.join(phases.BLOCKS)
        _db.session.rollback()


def test_a_later_change_of_the_brand_does_not_change_a_running_issue(app, people):
    _use_phases(('feiten', 'vervolg'))
    with tenants.activate('wp'):
        from app.models import User
        issue = issues.create({'title': f'Kort {_tag()}', 'intro': 'Uitleg.', 'kind': 'online',
                               'area_scope': 'world', 'theme': 'zorg'}, _db.session.get(User, people['member']))
        _db.session.commit()
        issue_id = issue.id
    _use_phases(phases.BLOCKS)
    with tenants.activate('wp'):
        assert _db.session.get(Issue, issue_id).phases == ('feiten', 'vervolg')


# ── the form ──────────────────────────────────────────────────────────────

def test_the_form_shows_only_the_settings_of_the_phases(app, people):
    _use_phases(('feiten', 'vervolg'))
    client = _client(app, people['organiser'])
    page = _get(client, '/gesprekken/nieuw')
    for absent in ('name="support_threshold"', 'name="final_vote"', 'name="show_interim"',
                   'adjust_starts_at_date', 'vote_starts_at_date'):
        assert absent not in page, absent
    assert 'starts_at_date' in page and 'vote_ends_at_date' in page
    schedule = page.split('id="onlineFields"')[1].split('</fieldset>')[0]
    assert 'Vervolg' in schedule and not VOTING_WORDS.search(visible_text(schedule))
    event_form = _get(client, '/events/nieuw')
    assert 'name="everyone_votes"' not in event_form and 'name="support_threshold"' not in event_form
    _use_phases(('feiten', 'bijstellen', 'stemmen', 'vervolg'))
    page = _get(client, '/gesprekken/nieuw')
    assert 'name="support_threshold"' in page and 'name="final_vote"' not in page
    assert 'name="final_vote"' not in _get(client, '/events/nieuw')
    _use_phases(phases.BLOCKS)
    assert 'name="final_vote"' in _get(client, '/gesprekken/nieuw')


# ── from the first to the last phase ──────────────────────────────────────

def _pages_say_nothing_of_voting(client, paths):
    for path in paths:
        text = visible_text(_get(client, path))
        assert not VOTING_WORDS.search(text), (path, VOTING_WORDS.findall(text))


@pytest.mark.parametrize('combo', COMBOS, ids=['-'.join(c) for c in COMBOS])
def test_an_issue_runs_through_its_phases_online(app, people, monkeypatch, combo):
    from app import issue_proposals
    from app.models import User
    _use_phases(combo)
    tag = _tag()
    member = _client(app, people['member'])
    data = {'title': f'Online {tag}', 'intro': 'Uitleg.', 'kind': 'online', 'theme': 'wonen',
            'area_scope': 'world', **_schedule()}
    if 'samenvatten' in combo:
        data['final_vote'] = '1'
    assert _post(member, '/gesprekken/nieuw', data).status_code in (302, 303)
    with tenants.activate('wp'):
        issue = Issue.query.filter_by(title=f'Online {tag}').one()
        assert issue.phases == combo and issue.phase == 'feiten'
        proposal = issue_proposals.create(issue, _db.session.get(User, people['member']), 'Een aanbeveling.')
        _db.session.commit()
        issue_id, proposal_id = issue.id, proposal.id
    # The overview filtered on this issue: wp's demo issues (step 4, part F)
    # are on the overview too, one of them in its vote.
    paths = [f'/vraagstuk/{issue_id}', f'/vraagstuk/{issue_id}/voorstel/{proposal_id}', f'/gesprekken?q={tag}']
    other = _client(app, people['other'])
    assert f'Online {tag}' in _get(other, f'/gesprekken?q={tag}')
    if 'stemmen' not in combo:
        _pages_say_nothing_of_voting(other, paths + ['/gesprekken/nieuw'])
        # No support without voting, also not with a forged POST.
        _fresh_g()
        assert other.post(f'/vraagstuk/{issue_id}/voorstel/{proposal_id}/steunen', base_url=WP,
                          data={'next': '/'}).status_code in (403, 404)
        with tenants.activate('wp'):
            assert IssueProposalSupport.query.filter_by(proposal_id=proposal_id).count() == 0
    seen = ['feiten']
    real = issue_lifecycle.set_phase
    monkeypatch.setattr(issue_lifecycle, 'set_phase',
                        lambda issue, phase, start: (seen.append(phase), real(issue, phase, start))[1])
    for _step in range(10):
        with tenants.activate('wp'):
            issue = _db.session.get(Issue, issue_id)
            if issue.phase == 'vervolg':
                break
            from datetime import timedelta
            assert issue.phase_deadline is not None, issue.phase
            issue_lifecycle.advance(issue, now=issue.phase_deadline + timedelta(minutes=1))
            _db.session.commit()
        for path in paths:
            _get(other, path)
        if 'stemmen' not in combo:
            _pages_say_nothing_of_voting(other, paths)
    assert tuple(seen) == combo


@pytest.mark.parametrize('combo', COMBOS, ids=['-'.join(c) for c in COMBOS])
def test_an_issue_runs_through_its_phases_in_an_event(app, people, combo):
    from app import events
    from app.models import Event, User
    from tests.test_events_manage import _FakeForm, _form as _event_form
    _use_phases(combo)
    with tenants.activate('wp'):
        organiser = _db.session.get(User, people['organiser'])
        values, errors = events.parse_form(_FakeForm(_event_form(final_vote='1')))
        assert not errors, errors
        event = events.create(values, organiser, lang='nl')
        _db.session.commit()
        issue = issues.create({'title': f'Event {_tag()}', 'intro': 'Uitleg.', 'kind': 'event',
                               'event_id': event.id, 'area_scope': 'world', 'theme': 'zorg'}, organiser, lang='nl')
        _db.session.commit()
        assert event.phases == combo and issue.phases == combo
        event_id, issue_id, code = event.id, issue.id, event.code
    client = _client(app, people['organiser'])
    seen = []
    for _step in range(10):
        with tenants.activate('wp'):
            event, issue = _db.session.get(Event, event_id), _db.session.get(Issue, issue_id)
            seen.append(events.current_phase(event))
            assert issue.phase == events.current_phase(event)
        _get(client, f'/{code}')
        _get(client, f'/vraagstuk/{issue_id}')
        if 'stemmen' not in combo:
            _pages_say_nothing_of_voting(client, [f'/{code}', f'/vraagstuk/{issue_id}'])
        with tenants.activate('wp'):
            event = _db.session.get(Event, event_id)
            if events.next_phase(event) is None:
                break
        page = _get(client, f'/events/{code}/volgende-fase')
        if 'stemmen' not in combo:
            assert not VOTING_WORDS.search(visible_text(page))
        assert _post(client, f'/events/{code}/volgende-fase', {}).status_code in (302, 303)
    assert tuple(seen) == combo


def test_gu_pages_stay_without_change_of_phases(app, make_user):
    """gu keeps its form: the voting rules and the summary are there."""
    with tenants.activate('gu'):
        user_id = make_user().id
    page = _get(_client(app, user_id, GU), '/gesprekken/nieuw', GU)
    for present in ('name="support_threshold"', 'name="final_vote"', 'adjust_starts_at_date', 'vote_starts_at_date'):
        assert present in page, present
