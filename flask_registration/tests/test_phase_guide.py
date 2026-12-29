"""Step 4, part D: the block "Now", "What can you do?" and "Next" under the
phase bar of an issue, and the support bar of a proposal (app/phase_guide.py,
design 2: vraagstuk-fase1 to fase5). A setting per brand (PHASE_GUIDE): on
for Wikipolitics, off for gu. The texts follow the phase, the phases of the
issue, its threshold and the rights of the reader; nothing changes in how an
issue works.
"""
import re
import uuid

import pytest

from app import db as _db, issue_proposals as ip, issues, tenants
from app.models import Issue, IssueProposalSupport
from tests.test_issue_proposals import _client as _gu_client, make_user  # noqa: F401  (a fixture)
from tests.test_themes import _client, _get


def _tag():
    return uuid.uuid4().hex[:8]


@pytest.fixture()
def people(app, wikipolitics):
    from tests.conftest import remove_users
    from tests.test_tenant_isolation import _user
    made = {}
    with tenants.activate('wp'):
        made['owner'] = _user(_db).id
        made['member'] = _user(_db).id
        made['other'] = _user(_db).id
        _db.session.commit()
    yield made
    with tenants.activate('wp'):
        _db.session.rollback()
        remove_users(list(made.values()))


def _issue(owner_id, phase='feiten', **values):
    from app.models import User
    with tenants.activate('wp'):
        issue = issues.create({'title': f'Pleinen {_tag()}', 'intro': 'Uitleg.', 'kind': 'online',
                               'area_scope': 'world', 'theme': 'wonen', 'support_threshold': 4, **values},
                              _db.session.get(User, owner_id))
        issue.phase = phase
        _db.session.commit()
        return issue.id


def _guide(html):
    found = re.search(r'<div class="gu-guide".*?\n</div>', html, re.S)
    return found.group(0) if found else None


def test_gu_has_no_guide_and_no_support_bar(app, db, make_user):
    owner, member = make_user(), make_user()
    issue = issues.create({'title': f'Pleinen {_tag()}', 'intro': 'Uitleg.', 'kind': 'online',
                           'support_threshold': 3}, owner)
    db.session.commit()
    ip.create(issue, owner, 'Meer bankjes op het plein.')
    db.session.commit()
    with app.app_context():
        assert tenants.setting('PHASE_GUIDE') is False
    response = _gu_client(app, member).get(f'/vraagstuk/{issue.id}')
    html = response.get_data(as_text=True)
    assert response.status_code == 200 and 'Meer bankjes op het plein.' in html
    assert 'gu-guide' not in html and 'gu-supportbar' not in html


@pytest.mark.parametrize('lang', ['nl', 'en'])
def test_the_first_phase_for_a_member(app, people, lang):
    issue_id = _issue(people['owner'])
    guide = _guide(_get(_client(app, people['member'], lang=lang), f'/vraagstuk/{issue_id}'))
    if lang == 'nl':
        assert 'Nu, stap 1 van 5' in guide and '>Aanbevelingen maken</h2>' in guide
        assert 'Steunen 4 mensen je aanbeveling, dan komt die op de stemlijst.' in guide
        for text in ('Voeg een feit met bron toe', 'Praat mee in de dialoog', 'Doe een aanbeveling of steun er een'):
            assert text in guide
        assert 'Daarna' in guide and 'Aanbevelingen aanpassen' in guide
    else:
        assert 'Now, step 1 of 5' in guide and 'If 4 people support your recommendation' in guide
        assert 'Join the dialogue' in guide and 'Make a recommendation or support one' in guide
    assert '--at: 10.0%' in guide


def test_a_visitor_sees_only_what_a_visitor_may_do(app, people):
    issue_id = _issue(people['owner'])
    guide = _guide(_get(_client(app), f'/vraagstuk/{issue_id}'))
    assert 'Lees de feiten en de dialoog' in guide
    assert '<a href="/register">Meld je aan om mee te doen</a>' in guide
    for text in ('Voeg een feit', 'Praat mee in de dialoog', 'Doe een aanbeveling'):
        assert text not in guide


def test_the_voting_phase_follows_the_threshold_and_the_right_to_vote(app, people):
    issue_id = _issue(people['owner'], phase='stemmen', proposal_threshold_pct=60)
    guide = _guide(_get(_client(app, people['member']), f'/vraagstuk/{issue_id}'))
    assert 'Nu, stap 3 van 5' in guide
    assert 'Een aanbeveling is aangenomen bij meer dan 60% voor.' in guide
    assert 'Lees de aanbevelingen en de feiten' in guide
    # A new member has no right to vote yet: no voting in what you can do.
    assert 'Stem voor, tegen of onthouding' not in guide
    assert 'Samenvattende aanbeveling' in guide   # the next phase


def test_the_last_phase_has_no_next(app, people):
    issue_id = _issue(people['owner'], phase='vervolg')
    guide = _guide(_get(_client(app, people['member']), f'/vraagstuk/{issue_id}'))
    assert 'Nu, stap 5 van 5' in guide and 'Daarna' not in guide
    assert 'Volg het vraagstuk voor nieuws' in guide
    assert '<a href="/gesprekken/nieuw">Start zelf een nieuw vraagstuk</a>' in guide


def test_an_issue_without_voting_counts_its_own_phases(app, people):
    issue_id = _issue(people['owner'])
    with tenants.activate('wp'):
        issue = _db.session.get(Issue, issue_id)
        issue.phase_set = 'feiten,vervolg'
        _db.session.commit()
        assert not issue.has_voting
    guide = _guide(_get(_client(app, people['member']), f'/vraagstuk/{issue_id}'))
    assert 'Nu, stap 1 van 2' in guide
    assert 'stemlijst' not in guide and 'steun' not in guide
    assert 'Doe een aanbeveling</span>' in guide
    assert 'Vervolg' in guide and '--at: 25.0%' in guide


def test_a_closed_issue_has_no_guide(app, people):
    issue_id = _issue(people['owner'])
    with tenants.activate('wp'):
        _db.session.get(Issue, issue_id).is_closed = True
        _db.session.commit()
    assert _guide(_get(_client(app, people['member']), f'/vraagstuk/{issue_id}')) is None


def test_the_support_bar_shows_the_support_against_the_threshold(app, people):
    from app.models import User
    issue_id = _issue(people['owner'])
    with tenants.activate('wp'):
        issue = _db.session.get(Issue, issue_id)
        proposal = ip.create(issue, _db.session.get(User, people['owner']), 'Meer bankjes op het plein.')
        _db.session.flush()
        _db.session.add(IssueProposalSupport(proposal_id=proposal.id, user_id=people['other']))
        _db.session.commit()
    html = _get(_client(app, people['member']), f'/vraagstuk/{issue_id}')
    bar = re.search(r'<span class="gu-supportbar" aria-hidden="true">(.*?)</span></span>', html + '</span>').group(1)
    assert bar.count('<span') == 4 and bar.count('is-on') == 1
    assert 'Verzamelt steun (1 van 4)' in html


def _current_step(html):
    found = re.search(r'aria-current="step">.*?<span class="gu-proposal-steps__title" data-step="(\d+)">', html, re.S)
    return int(found.group(1))


@pytest.mark.parametrize('phase, number', [('feiten', 1), ('bijstellen', 2), ('stemmen', 3),
                                           ('samenvatten', 4), ('vervolg', 5)])
def test_the_current_phase_has_its_own_number(app, people, phase, number):
    # The number comes from the template, not from a CSS counter: on a narrow
    # screen only the current phase is shown, and hidden phases do not count.
    issue_id = _issue(people['owner'], phase=phase)
    html = _get(_client(app, people['member']), f'/vraagstuk/{issue_id}')
    assert _current_step(html) == number
    assert f'Nu, stap {number} van 5' in _guide(html)
    steps = re.findall(r'<span class="gu-proposal-steps__title" data-step="(\d+)">', html)
    assert steps == ['1', '2', '3', '4', '5']


def test_an_issue_without_voting_numbers_its_own_phases(app, people):
    issue_id = _issue(people['owner'], phase='vervolg')
    with tenants.activate('wp'):
        _db.session.get(Issue, issue_id).phase_set = 'feiten,vervolg'
        _db.session.commit()
    html = _get(_client(app, people['member']), f'/vraagstuk/{issue_id}')
    assert _current_step(html) == 2 and 'Nu, stap 2 van 2' in _guide(html)


def test_the_number_is_not_a_css_counter():
    from pathlib import Path
    css = (Path(__file__).parents[1] / 'app/static/brands/wp/brand.css').read_text()
    assert 'counter(' not in css and 'counter-increment' not in css
    assert 'content: attr(data-step)' in css
