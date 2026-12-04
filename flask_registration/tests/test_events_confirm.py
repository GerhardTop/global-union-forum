"""
Events step 1k (docs/events.md K19, artboard 1f, docs/design/event-fase-bevestig.html):
the confirmation of the next phase of an event says what changes and "You
cannot undo this."; before Voting a stronger warning (gu-alert--warn, role
note, an icon and text) with the button "Yes, start voting". No step back.
With EVENTS off nothing.

Shared conftest app (CSRF off); every test makes its own data with unique
texts. make_user removes the users with their issues and events.
"""
import html

import pytest

from app import db as _db
from app.models import Event, Issue
from tests.test_delete_issue import _clean_session  # noqa: F401  (autouse fixture)
from tests.test_events_manage import _event, _issue_in
from tests.test_issue_polish import _client, _req, make_user  # noqa: F401  (fixture)


@pytest.fixture
def on(app, monkeypatch):
    monkeypatch.setitem(app.config, 'EVENTS', True)


def _get(client, path):
    resp = _req(client, 'GET', path)
    return resp.status_code, html.unescape(resp.get_data(as_text=True))


def _in_phase(organiser, phase, **over):
    """An event with two issues, the event and its issues in this phase."""
    event = _event(organiser)
    for key, value in over.items():
        setattr(event, key, value)
    issues = [_issue_in(event, organiser) for _ in range(2)]
    event.phase = phase
    for issue in issues:
        issue.phase = phase
        for key, value in over.items():
            if hasattr(issue, key) and key != 'everyone_votes':
                setattr(issue, key, value)
    _db.session.commit()
    return event, issues


def _main(page):
    return page[page.index('<main'):]


def test_to_adjust_the_proposals(app, make_user, on):
    organiser = make_user(organise=True)
    event, _issues = _in_phase(organiser, 'feiten')
    status, page = _get(_client(app, organiser), f'/events/{event.code}/volgende-fase')
    assert status == 200
    main = _main(page)
    assert '<h1 class="gu-forum__title">Alle vraagstukken naar Voorstellen aanpassen</h1>' in main
    assert ('Alle vraagstukken van dit event gaan naar Voorstellen aanpassen. Deelnemers kunnen dan geen nieuwe '
            'voorstellen of feiten meer toevoegen. Dit kun je niet terugdraaien.') in main
    assert 'gu-alert--warn' not in main and 'melding' not in main
    marks = [f'href="/{event.code}" class="gu-btn gu-btn--ghost">Annuleren',
             '<button type="submit" class="gu-btn gu-btn--primary">Alle vraagstukken naar Voorstellen aanpassen</button>']
    found = [main.index(m) for m in marks]
    assert found == sorted(found)


@pytest.mark.parametrize('everyone', [True, False])
def test_to_voting_a_stronger_warning(app, make_user, on, everyone):
    organiser = make_user(organise=True)
    event, issues = _in_phase(organiser, 'bijstellen', everyone_votes=everyone)
    client = _client(app, organiser)
    page = _get(client, f'/{event.code}')[1]
    assert 'Alle vraagstukken naar Stemmen' in page
    status, page = _get(client, f'/events/{event.code}/volgende-fase')
    assert status == 200
    main = _main(page)
    assert '<h1 class="gu-forum__title">Het stemmen starten</h1>' in main
    assert '<title>Het stemmen starten · ' in page
    alert = main.split('<div class="gu-alert gu-alert--warn" role="note">')[1].split('</form>')[0]
    assert '<svg' in alert and 'aria-hidden="true"' in alert
    assert '<strong>Het stemmen begint voor alle vraagstukken van dit event.</strong>' in alert
    rules = ('De stemregels en Iedereen mag stemmen liggen dan vast.' if everyone
             else 'De stemregels liggen dan vast.')
    text = ' '.join(alert.split())
    assert f'De voorstellen gaan naar de stemming. {rules} Dit kun je niet terugdraaien.' in text
    if not everyone:
        assert 'Iedereen mag stemmen' not in alert
    marks = [f'href="/{event.code}" class="gu-btn gu-btn--ghost">Annuleren',
             '<button type="submit" class="gu-btn gu-btn--primary">Ja, start het stemmen</button>']
    found = [main.index(m) for m in marks]
    assert found == sorted(found)
    # POST works as in 1j.
    resp = _req(client, 'POST', f'/events/{event.code}/volgende-fase')
    assert resp.status_code == 303 and resp.location.endswith(f'/{event.code}')
    _db.session.expire_all()
    assert _db.session.get(Event, event.id).phase == 'stemmen'
    assert [_db.session.get(Issue, i.id).phase for i in issues] == ['stemmen', 'stemmen']


def test_after_voting_and_after_the_summary_proposal(app, make_user, on):
    organiser = make_user(organise=True)
    client = _client(app, organiser)
    event, _issues = _in_phase(organiser, 'stemmen')
    main = _main(_get(client, f'/events/{event.code}/volgende-fase')[1])
    assert ('Alle vraagstukken van dit event gaan naar Vervolg. Het stemmen over de voorstellen sluit en de '
            'uitslagen liggen dan vast. Dit kun je niet terugdraaien.') in ' '.join(main.split())
    assert 'gu-alert--warn' not in main
    event, _issues = _in_phase(organiser, 'stemmen', final_vote=True)
    main = _main(_get(client, f'/events/{event.code}/volgende-fase')[1])
    assert ('Alle vraagstukken van dit event gaan naar Samenvattend voorstel. Het stemmen over de voorstellen '
            'sluit en de uitslagen liggen dan vast. Dit kun je niet terugdraaien.') in ' '.join(main.split())
    event, _issues = _in_phase(organiser, 'samenvatten', final_vote=True)
    main = _main(_get(client, f'/events/{event.code}/volgende-fase')[1])
    assert ('Alle vraagstukken van dit event gaan naar Vervolg. Het stemmen over het samenvattend voorstel sluit '
            'en de uitslag ligt dan vast. Dit kun je niet terugdraaien.') in ' '.join(main.split())


def test_in_english(app, make_user, on):
    organiser = make_user(organise=True)
    event, _issues = _in_phase(organiser, 'bijstellen')
    main = _main(_get(_client(app, organiser, 'en'), f'/events/{event.code}/volgende-fase')[1])
    assert '<h1 class="gu-forum__title">Start voting</h1>' in main and '>Yes, start voting</button>' in main
    assert 'You cannot undo this.' in main


def test_no_step_back(app, make_user, on):
    organiser = make_user(organise=True)
    event, _issues = _in_phase(organiser, 'stemmen')
    page = _get(_client(app, organiser), f'/{event.code}')[1]
    assert 'vorige fase' not in page and 'Terug naar' not in page


def test_with_events_off_nothing(app, make_user):
    organiser = make_user(organise=True)
    event, _issues = _in_phase(organiser, 'bijstellen')
    assert _req(_client(app, organiser), 'GET', f'/events/{event.code}/volgende-fase').status_code == 404
    assert _req(_client(app, organiser), 'POST', f'/events/{event.code}/volgende-fase').status_code == 404
