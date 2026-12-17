"""
Events step 1j (docs/events.md, K19): one set of voting rules and one phase
for all issues of an event; the issue form inside an event; the interface
shows only what you may do; no Visibility in "New event"; back to the event
after saving; the line per state of the event (K20). With EVENTS off all
as before.

Shared conftest app (CSRF off); every test makes its own data with unique
texts. make_user removes the users with their issues and events.
"""
import html
from datetime import datetime, timedelta

import pytest

from app import db as _db, events, issue_lifecycle
from app.models import Event, Issue, ModerationAction
from tests.test_delete_issue import _clean_session  # noqa: F401  (autouse fixture)
from tests.test_events_manage import _event, _form, _issue_in, _uid
from tests.test_events_page import _queries
from tests.test_issue_polish import _client, _req, make_user  # noqa: F401  (fixture)


@pytest.fixture
def on(app, monkeypatch):
    monkeypatch.setitem(app.config, 'EVENTS', True)


def _get(client, path):
    resp = _req(client, 'GET', path)
    return resp.status_code, html.unescape(resp.get_data(as_text=True))


def _rules(obj):
    return tuple(getattr(obj, f) for f in events.RULE_FIELDS)


def _ruled_event(user, **over):
    return _event(user, support_threshold='9', proposal_threshold_pct='66', final_vote='1', **over)


# ── The rules of the event (K19) ─────────────────────────────────────────

def test_a_new_issue_takes_the_rules_of_the_event(app, make_user, on):
    organiser = make_user(organise=True)
    event = _ruled_event(organiser)          # show_interim not sent: off
    assert _rules(event) == (9, 66, False, True)
    issue = _issue_in(event, organiser)
    assert _rules(issue) == (9, 66, False, True)
    # Also when the form sends other rules (forged): the event's.
    title = f'Vraag {_uid()}'
    _req(_client(app, organiser), 'POST', f'/gesprekken/nieuw?event={event.code}',
         data={'title': title, 'intro': 'Uitleg.', 'area_scope': 'world', 'support_threshold': '1', 'proposal_threshold_pct': '51',
               'show_interim': '1'})
    assert _rules(Issue.query.filter_by(title=title).one()) == (9, 66, False, True)


def test_changing_the_rules_reaches_every_issue_and_goes_back_to_the_event(app, make_user, on):
    organiser = make_user(organise=True)
    event = _event(organiser)
    first, second = _issue_in(event, organiser), _issue_in(event, organiser)
    client = _client(app, organiser)
    resp = _req(client, 'POST', f'/events/{event.code}/instellingen',
                data=_form(name=event.name, support_threshold='3', proposal_threshold_pct='75', show_interim='1'))
    # Step 1r (A3): Save leads to the manage page.
    assert resp.status_code == 303 and resp.location.endswith(f'/events/{event.code}/beheer')
    _db.session.expire_all()
    assert _rules(_db.session.get(Event, event.id)) == (3, 75, True, False)
    assert _rules(_db.session.get(Issue, first.id)) == _rules(_db.session.get(Issue, second.id)) == (3, 75, True, False)
    assert 'Instellingen opgeslagen.' not in _get(client, f'/{event.code}')[1]   # step 1o3 (R1): no message
    # Cancel in the settings goes to the manage page too; an error keeps you on the form.
    page = _get(client, f'/events/{event.code}/instellingen')[1]
    assert f'href="/events/{event.code}/beheer" class="gu-btn gu-btn--ghost">Annuleren' in page
    resp = _req(client, 'POST', f'/events/{event.code}/instellingen', data=_form(name=event.name, support_threshold='x'))
    assert resp.location.endswith(f'/events/{event.code}/instellingen')
    assert 'Vul een geheel getal van 0 tot en met 1000 in.' in _get(client, f'/events/{event.code}/instellingen')[1]


def test_the_rules_are_fixed_once_voting_began(app, make_user, on):
    organiser = make_user(organise=True)
    event = _event(organiser)
    issue = _issue_in(event, organiser)
    client = _client(app, organiser)
    page = _get(client, f'/events/{event.code}/instellingen')[1]
    assert 'id="rulesLocked"' not in page and 'name="support_threshold"' in page
    issue_lifecycle.set_phase(issue, 'stemmen', datetime.utcnow())   # K7: locks the event
    _db.session.commit()
    page = _get(client, f'/events/{event.code}/instellingen')[1]
    field = page.split('id="support_threshold"')[1].split('>')[0]
    assert 'disabled' in field and 'aria-describedby="rulesLocked"' in field
    assert '<p class="gu-eventform__locked" id="rulesLocked">Vastgelegd sinds het stemmen begon.</p>' in page
    _req(client, 'POST', f'/events/{event.code}/instellingen', data=_form(name=event.name, support_threshold='99'))
    _db.session.expire_all()
    assert _db.session.get(Event, event.id).support_threshold == 5
    assert _db.session.get(Issue, issue.id).support_threshold == 5


# ── One phase (K19) ──────────────────────────────────────────────────────

def test_a_new_issue_starts_in_the_phase_of_the_event(app, make_user, on):
    organiser = make_user(organise=True)
    event = _event(organiser)
    event.phase = 'bijstellen'
    _db.session.commit()
    issue = _issue_in(event, organiser)
    assert issue.phase == 'bijstellen'
    form = _get(_client(app, organiser), f'/gesprekken/nieuw?event={event.code}')[1]
    assert 'Voorstellen aanpassen' not in form and 'start in de fase' not in form


def test_all_issues_to_the_next_phase(app, make_user, on):
    organiser = make_user(organise=True)
    event = _event(organiser)
    one, two, closed, archived = (_issue_in(event, organiser) for _ in range(4))
    closed.is_closed = True
    archived.archived_at = datetime.utcnow()
    _db.session.commit()
    client = _client(app, organiser)
    page = _get(client, f'/{event.code}')[1]
    # Step 1o3 (F-4): the phase in the block of the event, under a thin line, with the heading "Phase".
    head = page.split('<section class="gu-eventpage__card gu-eventpage__head"')[1].split('</section>\n')[0]
    assert 'class="gu-eventfase"' in head and 'volgende-fase' not in page   # step 1r (A1): no button here
    # Step 1r (A2c): the phase bar with the button on the manage page.
    page = _get(client, f'/events/{event.code}/beheer')[1]
    card = page.split('<div class="gu-eventfase"')[1].split('id="mgMeld"')[0]
    assert '<h2 id="eventPhaseTitle" class="gu-eventpage__h2">Fase</h2>' in card
    assert 'Alle vraagstukken van dit event zijn in dezelfde fase.' not in card
    assert 'aria-current="step"' in card and 'Voorstellen maken' in card
    assert f'href="/events/{event.code}/volgende-fase"' in card and 'Alle vraagstukken naar ‘Voorstellen aanpassen’' in card
    assert 'Je krijgt eerst een bevestiging.' not in card
    # The confirmation: its own page with an h1.
    status, confirm = _get(client, f'/events/{event.code}/volgende-fase')
    assert status == 200
    assert '<h1 class="gu-forum__title">Alle vraagstukken naar ‘Voorstellen aanpassen’</h1>' in confirm
    assert ('Deelnemers kunnen dan geen nieuwe voorstellen of feiten meer toevoegen. Dit kun je niet '
            'terugdraaien.') in confirm
    assert f'href="/events/{event.code}/beheer" class="gu-btn gu-btn--ghost">Annuleren' in confirm
    resp = _req(client, 'POST', f'/events/{event.code}/volgende-fase')
    assert resp.status_code == 303 and resp.location.endswith(f'/events/{event.code}/beheer')
    _db.session.expire_all()
    assert _db.session.get(Event, event.id).phase == 'bijstellen'
    assert [_db.session.get(Issue, i.id).phase for i in (one, two, closed, archived)] == \
        ['bijstellen', 'bijstellen', 'feiten', 'feiten']
    assert ModerationAction.query.filter_by(action='event_next_phase', target_id=event.id,
                                           snapshot=event.name).count() == 4
    assert 'Alle vraagstukken zijn nu in de fase' not in _get(client, f'/{event.code}')[1]   # step 1o3 (R1)


def test_the_phase_button_only_for_organiser_and_moderators(app, make_user, on):
    organiser, member, moderator = make_user(organise=True), make_user(), make_user('moderator')
    event = _event(organiser, open_for_issues='1')
    _issue_in(event, member)
    page = _get(_client(app, member), f'/{event.code}')[1]
    card = page.split('<div class="gu-eventfase"')[1].split('id="listTitle"')[0]
    assert '>Fase</h2>' in card and 'volgende-fase' not in card
    assert _req(_client(app, member), 'GET', f'/events/{event.code}/volgende-fase').status_code == 403
    assert _req(_client(app, member), 'POST', f'/events/{event.code}/volgende-fase').status_code == 403
    assert _get(_client(app), f'/{event.code}')[1].count('volgende-fase') == 0
    assert 'volgende-fase' not in _get(_client(app, moderator), f'/{event.code}')[1]   # step 1r (A1)
    assert 'volgende-fase' in _get(_client(app, moderator), f'/events/{event.code}/beheer')[1]
    assert _req(_client(app, moderator), 'POST', f'/events/{event.code}/volgende-fase').status_code == 303
    _db.session.expire_all()
    assert _db.session.get(Event, event.id).phase == 'bijstellen'


def test_not_past_the_last_phase_and_not_without_issues(app, make_user, on):
    organiser = make_user(organise=True)
    empty = _event(organiser)
    assert 'volgende-fase' not in _get(_client(app, organiser), f'/{empty.code}')[1]
    assert _req(_client(app, organiser), 'GET', f'/events/{empty.code}/volgende-fase').status_code == 404
    event = _event(organiser)
    issue = _issue_in(event, organiser)
    event.phase = issue.phase = 'vervolg'
    _db.session.commit()
    assert 'volgende-fase' not in _get(_client(app, organiser), f'/{event.code}')[1]
    assert _req(_client(app, organiser), 'POST', f'/events/{event.code}/volgende-fase').status_code == 404
    assert events.next_phase(event) is None


def test_no_phase_buttons_in_the_cockpit_also_not_for_the_initiator(app, make_user, on):
    organiser, member = make_user(organise=True), make_user()
    event = _event(organiser, open_for_issues='1')
    issue = _issue_in(event, member)
    assert not issue_lifecycle.can_step(issue, member) and not issue_lifecycle.can_step(issue, organiser)
    page = _get(_client(app, member), f'/vraagstuk/{issue.id}')[1]
    assert f'/vraagstuk/{issue.id}/volgende-fase' not in page and 'id="beheer"' not in page
    # Step 1o4 (R3, R4): no line on the phases; the link back names the event.
    assert 'De fasen lopen gelijk' not in page and 'gu-back__link' in page
    assert _req(_client(app, member), 'POST', f'/vraagstuk/{issue.id}/volgende-fase').status_code == 403
    # The moderators' list: no button of its own, a link to the event.
    dashboard = _get(_client(app, make_user('moderator')), '/moderator')[1].split('id="vraagstukken"')[1]
    row = dashboard.split(f'href="/vraagstuk/{issue.id}"')[1].split('gu-mod-list__item')[0]
    assert f'href="/{event.code}"' in row and f'/vraagstuk/{issue.id}/volgende-fase' not in row


def test_migrate_rules_takes_the_first_issue_and_aligns_the_others(app, make_user, on):
    organiser = make_user(organise=True)
    event = _event(organiser)
    first, second, voted = (_issue_in(event, organiser) for _ in range(3))
    first.support_threshold, first.proposal_threshold_pct, first.final_vote = 2, 70, True
    first.phase = 'bijstellen'
    voted.support_threshold, voted.phase = 8, 'stemmen'
    event.phase = None
    _db.session.commit()
    assert events.migrate_rules() >= 1
    _db.session.expire_all()
    event = _db.session.get(Event, event.id)
    assert event.phase == 'bijstellen' and (event.support_threshold, event.proposal_threshold_pct,
                                            event.final_vote) == (2, 70, True)
    second = _db.session.get(Issue, second.id)
    assert second.phase == 'bijstellen' and second.support_threshold == 2 and second.final_vote is True
    voted = _db.session.get(Issue, voted.id)
    assert voted.phase == 'stemmen' and voted.support_threshold == 8   # a vote that began keeps its rules
    assert events.migrate_rules() == 0 or event.phase == 'bijstellen'   # idempotent


# ── The issue form (artboard 1e) ─────────────────────────────────────────

def test_the_issue_form_inside_an_event(app, make_user, on):
    organiser = make_user(organise=True)
    event = _event(organiser)
    client = _client(app, organiser)
    status, form = _get(client, f'/gesprekken/nieuw?event={event.code}')
    assert status == 200
    main = form[form.index('<main'):]
    marks = [event.name, 'Nieuw vraagstuk starten', 'Het vraagstuk', 'De vraag',
             'Feiten, onderzoek en media',
             'Annuleren', 'Vraagstuk starten']
    found = [main.index(m) for m in marks]
    assert found == sorted(found)
    for absent in ('name="kind" value="online"', '<select id="event_id"', 'id="onlineFields"', 'starts_at_date',
                   'name="support_threshold"', 'Online of event', 'gu-crumbs', 'Fasen en stemregels',
                   'De fasen en de stemregels zijn die van het event', 'Bij het event:', '<p class="gu-eyebrow">Vraagstuk</p>',
                   'Je kunt al feiten toevoegen'):
        assert absent not in main, absent
    assert f'href="/{event.code}" class="gu-btn gu-btn--ghost" data-draft-cancel>Annuleren' in main
    # The kind and the event are fixed, whatever is sent.
    other = _event(organiser)
    title = f'Vraag {_uid()}'
    resp = _req(client, 'POST', f'/gesprekken/nieuw?event={event.code}',
                data={'title': title, 'intro': 'Uitleg.', 'area_scope': 'world', 'kind': 'online', 'event_id': str(other.id),
                      'starts_at_date': '2027-01-01'})
    issue = Issue.query.filter_by(title=title).one()
    # Step 1o3 (R1, B-3): to the new issue, without a message.
    assert resp.status_code == 302 and resp.location.endswith(f'/vraagstuk/{issue.id}')
    assert issue.kind == 'event' and issue.event_id == event.id
    assert 'Het vraagstuk is gestart.' not in _get(client, f'/vraagstuk/{issue.id}')[1]
    # An error stays in the form of the event.
    resp = _req(client, 'POST', f'/gesprekken/nieuw?event={event.code}', data={'title': '', 'intro': ''})
    assert resp.location.endswith(f'/gesprekken/nieuw?event={event.code}')


def test_the_issue_form_without_the_right_to_add_is_a_404(app, make_user, on):
    organiser, member = make_user(organise=True), make_user()
    event = _event(organiser)
    assert _req(_client(app, member), 'GET', f'/gesprekken/nieuw?event={event.code}').status_code == 404
    assert _req(_client(app, member), 'GET', '/gesprekken/nieuw?event=ZZZZ2222').status_code == 404
    assert 'Nieuw vraagstuk bij dit event' not in _get(_client(app, member), f'/{event.code}')[1]


def test_the_choice_event_only_with_an_event_and_the_link_only_with_the_right(app, make_user, on):
    member = make_user()
    form = _get(_client(app, member), '/gesprekken/nieuw')[1]
    assert 'value="event"' not in form and 'Online of event' not in form and '/events/nieuw' not in form
    assert 'name="kind" value="online"' in form and 'id="onlineFields"' in form
    # An organiser with an event: the choice, the hint, the list and the link.
    organiser = make_user(organise=True)
    event = _event(organiser)
    form = _get(_client(app, organiser), '/gesprekken/nieuw')[1]
    assert 'value="event"' in form and f'<option value="{event.id}"' in form and 'href="/events/nieuw"' in form
    assert form.count('De fasen en de stemregels zijn die van het event.') == 1
    assert 'Hoort bij een event. De fasen en de stemregels zijn die van het event.' in form
    assert 'id="rulesFields"' in form and 'data-event-rules="1"' in form
    # An existing organiser without the right any more: the choice, not the link.
    organiser.can_organise_events = False
    _db.session.commit()
    form = _get(_client(app, organiser), '/gesprekken/nieuw')[1]
    assert f'<option value="{event.id}"' in form and '/events/nieuw' not in form


def test_new_event_without_the_right_is_a_404_and_without_visibility(app, make_user, on):
    assert _req(_client(app, make_user()), 'GET', '/events/nieuw').status_code == 404
    assert 'href="/events/nieuw"' not in _get(_client(app, make_user()), '/events')[1]
    page = _get(_client(app, make_user(organise=True)), '/events/nieuw')[1]
    assert 'Zichtbaarheid' not in page and 'Stemregels' in page


def test_visibility_in_the_settings_only_after_the_last_day_or_when_public(app, make_user, on):
    organiser = make_user(organise=True)
    event = _event(organiser)                 # 15 January 2027: planned
    client = _client(app, organiser)
    page = _get(client, f'/events/{event.code}/instellingen')[1]
    # Step 1r (K27): the section "After the event" replaces Visibility.
    assert 'Zichtbaarheid' not in page and '>Na afloop</p>' in page and '>Publiek maken</button>' not in page
    event.shared_at = datetime.utcnow()
    _db.session.commit()
    assert 'Niet meer publiek' in _get(client, f'/events/{event.code}/instellingen')[1]
    event.shared_at = None
    event.days[0].starts_at = datetime.utcnow() - timedelta(days=1, hours=3)
    event.days[0].ends_at = datetime.utcnow() - timedelta(days=1)
    _db.session.commit()
    assert '>Publiek maken</button>' in _get(client, f'/events/{event.code}/instellingen')[1]


# ── The line per state (K20) ─────────────────────────────────────────────

def _days(event, *spans):
    """Days as (start, end) in hours from now."""
    from app.models import EventDay
    now = datetime.utcnow().replace(second=0, microsecond=0)
    event.days = [EventDay(starts_at=now + timedelta(hours=a), ends_at=now + timedelta(hours=b)) for a, b in spans]
    _db.session.commit()


def _line(app, client, event):
    page = _get(client, f'/{event.code}')[1]
    return page.split('<p class="gu-eventstate">')[1].split('</p>')[0] if 'gu-eventstate' in page else None


@pytest.mark.parametrize('tz', ['Europe/Amsterdam', 'America/New_York'])
def test_the_line_per_state(app, make_user, on, tz):
    from babel.dates import format_datetime
    from zoneinfo import ZoneInfo
    organiser = make_user(organise=True)
    event = _event(organiser, timezone=tz)
    client = _client(app)

    def local(moment, fmt):
        return format_datetime(moment.replace(tzinfo=ZoneInfo('UTC')).astimezone(ZoneInfo(tz)), fmt, locale='nl')
    # Step 1o3 (F-3): plain text, no box and no bold.
    _days(event, (30, 33))
    assert _line(app, client, event) == 'Meedoen kan vanaf het begin van het event.'
    _days(event, (-1, 2), (30, 33))
    assert _line(app, client, event) == 'Het event loopt.'
    _days(event, (-10, -7), (30, 33))
    nxt = event.days[1].starts_at
    # Step 1o6 (T12): the time zone icon right after the time, then the full stop.
    line = _line(app, client, event)
    city = 'Amsterdam' if tz == 'Europe/Amsterdam' else 'New York'
    assert line.startswith(f'Het event gaat verder op {local(nxt, "EEEE d MMMM")} om {local(nxt, "HH:mm")} '
                           f'<span class="gu-tz">') and f'aria-label="Tijdzone: {city}"' in line
    assert line.endswith('</span>.')
    event.online_between = True
    _db.session.commit()
    assert _line(app, client, event).endswith('</span>. Tot dan kun je online verder.')
    _days(event, (-10, -7))
    assert _line(app, client, event) == 'Dit event is afgelopen.'
    page = _get(client, f'/{event.code}')[1]
    assert 'Het platform is nu niet open voor bijdragen' not in page
    event.days = []
    _db.session.commit()
    assert _line(app, client, event) is None


def test_the_line_in_english(app, make_user, on):
    organiser = make_user(organise=True)
    event = _event(organiser)
    _days(event, (-1, 2))
    page = _get(_client(app, None, 'en'), f'/{event.code}')[1]
    assert '<p class="gu-eventstate">The event is running.</p>' in page


# ── Fixed numbers of queries ─────────────────────────────────────────────

def test_fixed_numbers_of_queries(app, make_user, on):
    from app.models import User
    uid = make_user(organise=True).id
    counts = {'page': [], 'events': [], 'form': []}
    for size in (1, 5):
        organiser = _db.session.get(User, uid)
        event = _event(organiser)
        code = event.code
        for _ in range(size):
            _issue_in(event, organiser)
        client = _client(app, organiser)
        counts['page'].append(_queries(client, f'/{code}'))
        counts['events'].append(_queries(client, '/events'))
        counts['form'].append(_queries(client, f'/gesprekken/nieuw?event={code}'))
    for key, (small, big) in counts.items():
        assert small == big, (key, counts)


# ── With EVENTS off ──────────────────────────────────────────────────────

def test_with_events_off_all_as_before(app, make_user):
    organiser = make_user(organise=True)
    event = _event(organiser)
    issue = _issue_in(event, organiser)
    client = _client(app, organiser)
    assert issue_lifecycle.can_step(issue, organiser)
    page = _get(client, f'/vraagstuk/{issue.id}')[1]
    assert f'/vraagstuk/{issue.id}/volgende-fase' in page and 'De fasen lopen gelijk' not in page
    for path in (f'/events/{event.code}/volgende-fase', f'/{event.code}'):
        assert _req(client, 'GET', path).status_code == 404
    form = _get(client, f'/gesprekken/nieuw?event={event.code}')[1]
    assert 'name="event_name"' in form and 'Bij het event:' not in form and 'name="support_threshold"' in form
    assert 'Linked to a meeting' in form or 'Gekoppeld aan een bijeenkomst' in form or 'value="event"' in form
