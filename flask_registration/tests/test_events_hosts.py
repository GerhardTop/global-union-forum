"""
Events step 1l (docs/events.md K19): inside an event, next to the initiator,
the organiser (and a moderator as the fallback, K4) may make the summary
proposal and place, edit and delete the follow-up updates. Another
participant may not. Reopening stays off inside an event (step 1j). Outside
an event and with EVENTS off everything as before.

Shared conftest app (CSRF off); every test makes its own data with unique
texts. make_user removes the users with their issues and events.
"""
import html
from datetime import datetime, timedelta

import pytest

from app import db as _db, issue_lifecycle as lifecycle
from app.models import IssueFollowup, IssueProposal, User
from tests.test_delete_issue import _clean_session  # noqa: F401  (autouse fixture)
from tests.test_events_manage import _event, _issue_in, _uid
from tests.test_issue_polish import _client, _req, make_user  # noqa: F401  (fixture)
from tests.test_proposal_queries import _count_queries


@pytest.fixture
def on(app, monkeypatch):
    monkeypatch.setitem(app.config, 'EVENTS', True)


def _get(client, path):
    resp = _req(client, 'GET', path)
    return resp.status_code, html.unescape(resp.get_data(as_text=True))


def _world(make_user, phase, in_event=True):
    """An issue of a participant (inside an event of the organiser, or not),
    with a summary proposal round, in this phase."""
    organiser, initiator = make_user(organise=True), make_user()
    other, moderator = make_user(), make_user('moderator')
    if in_event:
        event = _event(organiser, open_for_issues='1')
        event.final_vote = True
        _db.session.commit()
        issue = _issue_in(event, initiator)
    else:
        from app import issues
        issue = issues.create({'title': f'Vraag {_uid()}', 'intro': 'Uitleg.', 'kind': 'online'}, initiator, lang='nl')
        _db.session.commit()
    issue.final_vote = True
    lifecycle.set_phase(issue, phase, datetime.utcnow() - timedelta(hours=1))
    _db.session.commit()
    return issue, dict(organiser=organiser, initiator=initiator, other=other, moderator=moderator)


def _participant(app, user, issue):
    """A client of a participant who opened the event via its link (K2b)."""
    client = _client(app, user)
    _req(client, 'GET', f'/{issue.event.code}')
    return client


def _final_data():
    text = f'Samenvatting {_uid()}'
    return {'statement': text, 'explanation': 'Samengevoegd.', 'title': f'Vraag {_uid()}', 'intro': 'Scherper.'}


# ── The summary proposal ─────────────────────────────────────────────────

@pytest.mark.parametrize('who', ['organiser', 'moderator', 'initiator'])
def test_the_summary_proposal_by_a_host_of_the_event(app, make_user, on, who):
    issue, people = _world(make_user, 'samenvatten')
    url = f'/vraagstuk/{issue.id}/samenvattend-voorstel'
    client = _client(app, people[who])
    cockpit = _get(client, f'/vraagstuk/{issue.id}')[1]
    assert f'href="{url}"' in cockpit and 'Samenvattend voorstel doen' in cockpit
    hint = ('Als initiatiefnemer kun je nu' if who == 'initiator'
            else 'Je kunt nu op basis van alle voorstellen en de discussie een samenvattend voorstel maken.')
    assert hint in cockpit
    assert 'Heropenen' not in cockpit and 'Opnieuw openstellen' not in cockpit
    assert _get(client, url)[0] == 200
    resp = _req(client, 'POST', url, data=_final_data())
    assert resp.status_code == 302
    assert IssueProposal.query.filter_by(issue_id=issue.id, is_final=True).count() == 1


def test_not_for_another_participant(app, make_user, on):
    issue, people = _world(make_user, 'samenvatten')
    url = f'/vraagstuk/{issue.id}/samenvattend-voorstel'
    client = _participant(app, people['other'], issue)
    cockpit = _get(client, f'/vraagstuk/{issue.id}')[1]
    assert url not in cockpit and 'Samenvattend voorstel doen' not in cockpit
    # Inside an event a neutral sentence: not only the initiator makes it.
    assert ('Er wordt nu op basis van alle voorstellen en de discussie een samenvattend voorstel gemaakt.') in cockpit
    assert 'De initiatiefnemer maakt nu' not in cockpit
    assert _req(client, 'GET', url).status_code == 403
    assert _req(client, 'POST', url, data=_final_data()).status_code == 403


# ── The follow-up ────────────────────────────────────────────────────────

@pytest.mark.parametrize('who', ['organiser', 'moderator', 'initiator'])
def test_the_follow_up_by_a_host_of_the_event(app, make_user, on, who):
    issue, people = _world(make_user, 'vervolg')
    client = _client(app, people[who])
    cockpit = _get(client, f'/vraagstuk/{issue.id}')[1]
    section = cockpit.split('id="vervolg"')[1].split('</section>')[0]
    assert f'action="/vraagstuk/{issue.id}/vervolg"' in section and 'Update toevoegen' in section
    assert ('Bijgehouden door de initiatiefnemer, de organisator van het event en de moderators.') in section
    first = f'Eerste {_uid()}'
    assert _req(client, 'POST', f'/vraagstuk/{issue.id}/vervolg', data={'followup_text': first}).status_code in (302, 303)
    update = IssueFollowup.query.filter_by(issue_id=issue.id, body=first).one()
    assert update.author_id == people[who].id
    section = _get(client, f'/vraagstuk/{issue.id}')[1].split('id="vervolg"')[1].split('</section>')[0]
    assert f'/vervolg/{update.id}/bewerken' in section and f'/vervolg/{update.id}/verwijderen' in section
    edited = f'Bewerkt {_uid()}'
    resp = _req(client, 'POST', f'/vraagstuk/{issue.id}/vervolg/{update.id}/bewerken', data={'followup_text': edited})
    assert resp.status_code in (302, 303)
    _db.session.expire_all()
    assert _db.session.get(IssueFollowup, update.id).body == edited
    resp = _req(client, 'POST', f'/vraagstuk/{issue.id}/vervolg/{update.id}/verwijderen')
    assert resp.status_code in (302, 303)
    assert _db.session.get(IssueFollowup, update.id) is None


def test_the_follow_up_not_for_another_participant(app, make_user, on):
    issue, people = _world(make_user, 'vervolg')
    update = lifecycle.add_followup(issue, f'Van de organisator {_uid()}', people['organiser'])
    _db.session.commit()
    client = _participant(app, people['other'], issue)
    section = _get(client, f'/vraagstuk/{issue.id}')[1].split('id="vervolg"')[1].split('</section>')[0]
    assert 'Update toevoegen' not in section and '/bewerken' not in section and '/verwijderen' not in section
    assert _req(client, 'POST', f'/vraagstuk/{issue.id}/vervolg', data={'followup_text': 'x'}).status_code == 403
    for action in ('bewerken', 'verwijderen'):
        url = f'/vraagstuk/{issue.id}/vervolg/{update.id}/{action}'
        assert _req(client, 'POST', url, data={'followup_text': 'x'}).status_code == 403


def test_the_summary_mentions_no_initiator_inside_an_event(app, make_user, on):
    issue, people = _world(make_user, 'samenvatten')
    since = datetime.utcnow() - timedelta(days=1)
    types = {c['type']: c for c in lifecycle.changes(issue, since)}
    assert types['issue_samenvatten']['event'] is True
    from flask import render_template
    with app.test_request_context():
        out = render_template('forum/_digest_items.html', base='',
                              items=[{'issue_id': issue.id, 'title': issue.title, 'changes': [types['issue_samenvatten']]}])
    # Step 1o4: the name of the phase as on the phase bar, the same inside and outside an event.
    assert 'The phase ‘Summary proposal’ has started' in out or 'De fase ‘Samenvattend voorstel’ is begonnen' in out


# ── Outside an event and with EVENTS off: as before ──────────────────────

def test_outside_an_event_only_the_initiator_and_moderators(app, make_user, on):
    issue, people = _world(make_user, 'samenvatten', in_event=False)
    url = f'/vraagstuk/{issue.id}/samenvattend-voorstel'
    assert _req(_client(app, people['organiser']), 'GET', url).status_code == 403
    assert _req(_client(app, people['moderator']), 'GET', url).status_code == 403
    page = _get(_client(app, people['other']), f'/vraagstuk/{issue.id}')[1]
    assert 'De initiatiefnemer maakt nu op basis van alle voorstellen' in page
    issue, people = _world(make_user, 'vervolg', in_event=False)
    lifecycle.add_followup(issue, f'Van de initiatiefnemer {_uid()}', people['initiator'])
    _db.session.commit()
    page = _get(_client(app, people['organiser']), f'/vraagstuk/{issue.id}')[1]
    assert 'Update toevoegen' not in page
    assert 'Bijgehouden door de initiatiefnemer en de moderators.' in page


def test_with_events_off_as_before(app, make_user):
    issue, people = _world(make_user, 'samenvatten')
    url = f'/vraagstuk/{issue.id}/samenvattend-voorstel'
    assert _req(_client(app, people['organiser']), 'GET', url).status_code == 403
    assert _req(_client(app, people['moderator']), 'GET', url).status_code == 403
    assert _req(_client(app, people['initiator']), 'GET', url).status_code == 200
    page = _get(_client(app, people['other']), f'/vraagstuk/{issue.id}')[1]
    assert 'De initiatiefnemer maakt nu op basis van alle voorstellen' in page
    issue, people = _world(make_user, 'vervolg')
    resp = _req(_client(app, people['organiser']), 'POST', f'/vraagstuk/{issue.id}/vervolg', data={'followup_text': 'x'})
    assert resp.status_code == 403


# ── Queries of the cockpit ───────────────────────────────────────────────

def test_the_cockpit_queries_do_not_grow(app, make_user, on):
    """The cockpit of an issue of an event in the follow-up phase, as the
    organiser: the same number of queries with one or three updates."""
    counts = []
    for n in (1, 3):
        issue, people = _world(make_user, 'vervolg')
        for i in range(n):
            lifecycle.add_followup(issue, f'Update {i} {_uid()}', people['initiator'])
        _db.session.commit()
        issue_id, uid = issue.id, people['organiser'].id
        client = _client(app, _db.session.get(User, uid))
        _req(client, 'GET', f'/vraagstuk/{issue_id}')
        _db.session.commit()
        _db.session.expunge_all()
        with _count_queries() as queries:
            assert _req(client, 'GET', f'/vraagstuk/{issue_id}').status_code == 200
        counts.append(len(queries))
    assert counts[0] == counts[1], counts
