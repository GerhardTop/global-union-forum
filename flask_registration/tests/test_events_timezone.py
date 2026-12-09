"""
Events step 1h (docs/events.md, K16, artboard 4 in docs/design/event-formulier.html):
the time zone of an event and "At yours", and the form after artboard 4
(no link to the video call, the time zone at Days, the days in a grid,
"open between the days" only with two or more days, the new hints).

Shared conftest app (CSRF off); every test makes its own data with unique
texts. make_user removes the users with their issues and events.
"""
import html
import json
import re
from datetime import datetime, timedelta

import pytest

from app import db as _db, events
from app.models import Event
from tests.test_delete_issue import _clean_session  # noqa: F401  (autouse fixture)
from tests.test_events_manage import _FakeForm, _event, _form, _issue_in, _page
from tests.test_issue_polish import _client, _req, make_user  # noqa: F401  (fixture)


@pytest.fixture
def on(app, monkeypatch):
    monkeypatch.setitem(app.config, 'EVENTS', True)


def _post_new(client, **over):
    data = _form(**over)
    resp = _req(client, 'POST', '/events/nieuw', data=data)
    return resp, Event.query.filter_by(name=data['name']).first()


# ── The time zone ────────────────────────────────────────────────────────

def test_the_time_zone_is_stored_and_amsterdam_by_default(app, make_user, on):
    client = _client(app, make_user(organise=True))
    _resp, event = _post_new(client)
    assert event.timezone == 'Europe/Amsterdam'
    _resp, event = _post_new(client, timezone='Africa/Nairobi')
    assert event.timezone == 'Africa/Nairobi'
    # The column itself: Amsterdam when nothing is given (existing events after the migration).
    plain = Event(code=events.new_code(), name='x', created_by_id=None)
    _db.session.add(plain)
    _db.session.flush()
    assert plain.timezone == 'Europe/Amsterdam'
    _db.session.rollback()


def test_days_are_entered_in_the_time_zone_and_stored_in_utc(app, make_user, on):
    event = _event(make_user(), timezone='America/New_York', event_day='2026-12-12', event_from='19:00',
                   event_to='22:00')
    day = event.days[0]
    assert (day.starts_at, day.ends_at) == (datetime(2026, 12, 13, 0, 0), datetime(2026, 12, 13, 3, 0))
    assert events.open_now(event, now=datetime(2026, 12, 13, 1, 0))
    assert not events.open_now(event, now=datetime(2026, 12, 12, 19, 30))   # 19:30 in Amsterdam is not 19:30 in New York
    assert not events.open_now(event, now=datetime(2026, 12, 13, 3, 1))


def test_without_a_time_zone_the_issue_form_keeps_dutch_time():
    from app import issues
    errors = {}
    days = issues.parse_event_days(_FakeForm({'event_day': '2026-12-12', 'event_from': '19:00', 'event_to': '22:00'}),
                                   errors)
    assert errors == {} and days == [(datetime(2026, 12, 12, 18, 0), datetime(2026, 12, 12, 21, 0))]


def test_the_lines_with_the_city_of_the_time_zone(app, make_user, on):
    event = _event(make_user(), timezone='America/New_York', event_day='2026-12-12', event_from='19:00',
                   event_to='22:00')
    page = html.unescape(_req(_client(app, None, 'nl'), 'GET', f'/{event.code}').get_data(as_text=True))
    # Step 1o3 (T12): the city in the icon after the time (and in the invitation text, to paste).
    assert 'Zaterdag 12 december 2026, 19:00 tot 22:00 <span class="gu-tz">' in page
    assert 'aria-label="Tijdzone: New York" title="Tijd in New York"' in page
    assert '>Tijd in New York</span>' in page
    en = html.unescape(_req(_client(app, None, 'en'), 'GET', f'/{event.code}').get_data(as_text=True))
    assert 'Saturday 12 December 2026, 19:00 to 22:00 <span class="gu-tz">' in en
    assert 'aria-label="Time zone: New York" title="Time in New York"' in en
    brussels = _event(make_user(), timezone='Europe/Brussels', event_day='2026-12-12')
    de = html.unescape(_req(_client(app, None, 'de'), 'GET', f'/{brussels.code}').get_data(as_text=True))
    from babel.dates import get_timezone_location
    city = get_timezone_location('Europe/Brussels', locale='de', return_city=True)
    assert city == 'Brüssel' and f'title="Zeit in {city}"' in de


def test_the_label_lists_and_moderators_use_the_time_zone(app, make_user, on):
    organiser = make_user(organise=True)
    event = _event(organiser, timezone='America/New_York', event_day='2027-01-15', event_from='19:00')
    issue = _issue_in(event, organiser)
    # Step 1o6 (T12): the time with the globe, not the zone in words.
    label = '15 jan 2027 19:00 <span class="gu-tz'
    # Step 1o2 (K9): the issue page has the bar, so above the title only "Event · <name>", without the day.
    assert label not in _page(_client(app, organiser), f'/vraagstuk/{issue.id}')
    events_page = _page(_client(app, organiser), '/events')
    assert '15 jan 2027, 19:00 tot 22:00 <span class="gu-tz">' in events_page   # step 1o3 (E-3)
    assert 'aria-label="Tijdzone: New York"' in events_page
    moderators = _page(_client(app, make_user('moderator')), '/moderator/events')
    assert label in moderators and 'aria-label="Tijdzone: New York"' in moderators and '(tijd in New York)' not in moderators
    event.shared_at = datetime.utcnow()
    _db.session.commit()
    listed = _page(_client(app), '/gesprekken?filter=event')
    assert label in listed and 'title="Tijd in New York"' in listed and '(tijd in New York)' not in listed


def test_the_list_of_time_zones(app):
    with app.test_request_context():
        names = dict(events.timezone_choices('nl'))
        assert names['Europe/Amsterdam'] == 'Nederland (Amsterdam)'
        assert names['America/New_York'] == 'Verenigde Staten (New York)'
        assert names['Africa/Nairobi'] == 'Kenia (Nairobi)'
        # No old aliases and no zones without a region.
        for old in ('Europe/Kiev', 'Asia/Calcutta', 'America/Indianapolis', 'US/Eastern', 'UTC', 'Etc/GMT+1',
                    'Asia/Saigon', 'America/Buenos_Aires'):
            assert old not in names, old
        assert 'Europe/Kyiv' in names and 'Asia/Kolkata' in names
        # Sorted by country, then city.
        labels = [label for _name, label in events.timezone_choices('nl')]
        us = [label for label in labels if label.startswith('Verenigde Staten (')]
        assert us == sorted(us, key=str.casefold) and labels.index('Nederland (Amsterdam)') < labels.index(us[0])
        assert dict(events.timezone_choices('de'))['Europe/Brussels'] == 'Belgien (Brüssel)'


def test_an_unknown_time_zone_gives_the_error_at_the_field(app, make_user, on):
    client = _client(app, make_user(organise=True))
    resp, event = _post_new(client, timezone='Mars/Olympus')
    assert resp.status_code == 303 and resp.location.endswith('/events/nieuw') and event is None
    page = _req(client, 'GET', '/events/nieuw').get_data(as_text=True)
    select = page.split('<select id="evTz"')[1].split('>')[0]
    assert 'aria-invalid="true"' in select and 'aria-describedby="evTzHint evTzError"' in select
    assert '<p class="gu-join__formError" id="evTzError">Kies een tijdzone uit de lijst.</p>' in page
    # After an error the script does not pick the browser's time zone over what was sent.
    assert 'data-browser' not in select


# ── The form after artboard 4 ────────────────────────────────────────────

def test_the_form_has_the_time_zone_and_no_link_to_the_video_call(app, make_user, on):
    organiser = make_user(organise=True)
    page = _page(_client(app, organiser), '/events/nieuw')
    assert 'name="online_url"' not in page and 'videogesprek' not in page
    assert '<label for="evTz">Tijdzone</label>' in page
    select = page.split('<select id="evTz"')[1].split('</select>')[0]
    assert 'name="timezone"' in select and 'class="gu-input gu-eventdays__tzselect"' in select
    assert 'aria-describedby="evTzHint"' in select and 'data-browser="1"' in select
    assert '<option value="Europe/Amsterdam" selected>Nederland (Amsterdam)</option>' in select
    assert ('<p class="gu-composer__hint" id="evTzHint">De tijdzone is ingevuld op basis van de instelling van je '
            'browser. Je kunt deze wijzigen.</p>') in page
    assert 'Intl.DateTimeFormat().resolvedOptions().timeZone' in page
    assert 'Per dag de tijden dat het platform open is.' not in page and 'in Nederlandse tijd' not in page
    # The grid: "Add a day" as the last item of the list, in the column of "to".
    days = page.split('<ol class="gu-eventdays gu-eventdays--event" id="eventDays">')[1].split('</ol>')[0]
    assert '<li class="gu-eventdays__addrow"><button type="button" class="gu-btn gu-btn--ghost gu-btn--sm gu-eventdays__add" id="addEventDay"' in days
    between = page.split('id="evBetween"')[1].split('</label>')[0]
    assert 'name="online_between"' in between
    assert ('Het platform blijft open tussen de eerste en de laatste dag, zodat deelnemers online kunnen '
            'doorgaan.') in between
    assert 'class="gu-join__check gu-eventform__between"' in page
    # The settings: the stored time zone, without the hint and without the browser's.
    event = _event(organiser, timezone='Africa/Nairobi')
    settings = _page(_client(app, organiser), f'/events/{event.code}/instellingen')
    select = settings.split('<select id="evTz"')[1].split('</select>')[0]
    assert '<option value="Africa/Nairobi" selected>' in select and 'data-browser' not in select
    assert 'evTzHint' not in settings and 'name="online_url"' not in settings


def test_the_settings_show_the_days_in_the_time_zone_of_the_event(app, make_user, on):
    organiser = make_user(organise=True)
    event = _event(organiser, timezone='America/New_York', event_day='2026-12-12', event_from='19:00',
                   event_to='22:00')
    page = _page(_client(app, organiser), f'/events/{event.code}/instellingen')
    assert 'value="2026-12-12"' in page and 'value="19:00"' in page and 'value="22:00"' in page


def test_open_between_the_days_only_with_two_days(app, make_user, on):
    client = _client(app, make_user(organise=True))
    _resp, one = _post_new(client, online_between='1')
    assert one.online_between is False
    _resp, two = _post_new(client, online_between='1', event_day=['2027-01-15', '2027-01-16'],
                           event_from=['19:00', '10:00'], event_to=['22:00', '12:00'])
    assert two.online_between is True


def test_the_hints_of_issues_right_to_vote_and_visibility(app, make_user, on):
    organiser = make_user(organise=True)
    page = _page(_client(app, organiser), '/events/nieuw')
    assert 'Staat dit uit, dan voegt alleen de organisator vraagstukken toe.</span>' in page
    assert ('Iedere deelnemer mag stemmen, ook zonder kwaliteitsbijdragen. Zet je dit uit, dan gelden de '
            '<a href="/faq#stemrecht">normale regels voor stemrecht</a> van het platform.</span>') in page
    assert 'Je kunt dit wijzigen' not in page
    # Step 1o3 (T3): no explanation of what an event is.
    assert 'Een event is een bijeenkomst' not in page
    # Step 1j: no section Visibility in the form "New event".
    assert 'Zichtbaarheid' not in page and 'Die verschijnen zodra je het event maakt' not in page
    assert 'Na het opslaan krijg je' not in page
    # The link goes to the question about the right to vote, which has that anchor with EVENTS on.
    faq = _page(_client(app), '/faq')
    assert '<details class="gu-faq__item" id="stemrecht">' in faq
    assert 'Hoe verdien ik stemrecht?' in faq.split('id="stemrecht"')[1].split('</summary>')[0]
    # The settings: not public, then public; step 1j: only after the last day.
    event = _event(organiser)
    event.days[0].starts_at = datetime.utcnow() - timedelta(days=2, hours=3)
    event.days[0].ends_at = datetime.utcnow() - timedelta(days=2)
    _db.session.commit()
    settings = _page(_client(app, organiser), f'/events/{event.code}/instellingen')
    # Step 1r (K27): the section "After the event" instead of Visibility; after the event the choices are
    # fixed and making public stays possible (K10).
    section = settings.split('>Na afloop</p>')[1].split('gu-forum__newactions')[0]
    assert 'Zichtbaarheid' not in settings and 'Die verschijnen' not in section
    assert '>Publiek maken</button>' in section and 'name="after_end"' in section
    event.shared_at = datetime.utcnow()
    _db.session.commit()
    settings = _page(_client(app, organiser), f'/events/{event.code}/instellingen')
    section = settings.split('>Na afloop</p>')[1].split('gu-forum__newactions')[0]
    assert 'De vraagstukken van dit event zijn publiek toegankelijk in het Global Union forum.' in section
    assert '>Niet meer publiek</button>' in section and 'name="after_end"' not in section
    # A moderator manages, but does not make it public (K10).
    settings = _page(_client(app, make_user('moderator')), f'/events/{event.code}/instellingen')
    assert 'Niet meer publiek' not in settings


def test_a_locked_everyone_votes_keeps_its_line(app, make_user, on):
    organiser = make_user(organise=True)
    event = _event(organiser)
    event.everyone_votes_locked_at = datetime.utcnow()
    _db.session.commit()
    page = _page(_client(app, organiser), f'/events/{event.code}/instellingen')
    assert 'disabled aria-describedby="everyoneVotesLocked"' in page
    assert '<p class="gu-eventform__locked" id="everyoneVotesLocked">Vastgelegd sinds het stemmen begon.</p>' in page


# ── At yours (K16) ───────────────────────────────────────────────────────

@pytest.mark.parametrize('fmt, shown', [('online', True), ('hybrid', True), ('location', False)])
def test_at_yours_only_for_online_and_hybrid_events(app, make_user, on, fmt, shown):
    over = {'format': fmt, 'timezone': 'America/New_York', 'event_day': '2026-12-12', 'event_from': '19:00',
            'event_to': '22:00'}
    if fmt == 'online':
        over['location'] = ''
    event = _event(make_user(), **over)
    page = _req(_client(app), 'GET', f'/{event.code}').get_data(as_text=True)
    assert ('id="eventLocal"' in page) is shown
    if shown:
        tag = page.split('<p class="gu-eventpage__local" id="eventLocal"')[1].split('></p>')[0]
        assert ' hidden ' in tag and 'data-tz="America/New_York"' in tag and 'data-lang="nl"' in tag
        days = json.loads(html.unescape(re.search(r'data-days="([^"]*)"', tag).group(1)))
        assert days == [['2026-12-13T00:00:00Z', '2026-12-13T03:00:00Z']]
        assert 'data-label="Bij jou:"' in tag and 'data-to="tot"' in tag and 'data-timein="tijd in %(city)s"' in tag
        assert 'aria-live' not in tag
        assert "here.split('/').pop().replace(/_/g, ' ')" in page and 'resolvedOptions().timeZone' in page


# ── With EVENTS off ──────────────────────────────────────────────────────

def test_with_events_off_the_issue_form_is_as_before(app, make_user, monkeypatch):
    monkeypatch.setitem(app.config, 'EVENTS', False)
    page = _page(_client(app, make_user()), '/gesprekken/nieuw')
    assert 'Per dag de tijden dat het platform open is, in Nederlandse tijd.' in page
    assert 'id="evTz"' not in page and 'gu-eventdays--event' not in page and 'class="gu-eventdays__addrow"' not in page
    assert '<ol class="gu-eventdays" id="eventDays">' in page
    faq = _page(_client(app), '/faq')
    assert 'id="faq-3-5"' in faq and 'id="stemrecht"' not in faq
