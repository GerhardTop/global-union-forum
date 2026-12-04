"""
Events step 1h (docs/events.md, K9, K10, K17, artboards 1, 1b and 6): the
invitation text and the button "Copy invitation", the empty event page, no
bar on the event page itself, and "Make public" in the card, the settings
and the messages.

Shared conftest app (CSRF off); every test makes its own data with unique
texts. make_user removes the users with their issues and events.
"""
import html
from datetime import datetime, timedelta

import pytest

from app import db as _db, events
from app.models import IssueProposal
from tests.test_delete_issue import _clean_session  # noqa: F401  (autouse fixture)
from tests.test_events_manage import _event, _issue_in, _uid
from tests.test_events_page import _queries
from tests.test_issue_polish import _client, _req, make_user  # noqa: F401  (fixture)

DASHES = ('–', '—')


@pytest.fixture
def on(app, monkeypatch):
    monkeypatch.setitem(app.config, 'EVENTS', True)


def _get(client, path):
    resp = _req(client, 'GET', path)
    assert resp.status_code == 200, (path, resp.status_code)
    return html.unescape(resp.get_data(as_text=True))


def _text(app, event, lang):
    with app.test_request_context('/', base_url='https://localhost'):
        from flask_babel import force_locale
        with force_locale(lang):
            return events.invitation_text(event, lang)


# ── The invitation text (K17) ────────────────────────────────────────────

def test_the_invitation_line_by_line_in_dutch(app, make_user, on):
    organiser = make_user(organise=True)
    note = f'Een avond over samenwerken {_uid()}.\nNeem een vriend mee.'
    event = _event(organiser, name=f'Avond {_uid()}', format='hybrid', note=note,
                   event_day=['2026-12-12', '2026-12-13'], event_from=['19:00', '10:00'], event_to=['22:00', '16:00'])
    lines = _text(app, event, 'nl').split('\n')
    assert lines == [
        f'Uitnodiging: {event.name}', '',
        'Zaterdag 12 december 2026, 19:00 tot 22:00 (tijd in Amsterdam)',
        'Zondag 13 december 2026, 10:00 tot 16:00 (tijd in Amsterdam)',
        'Forum, Groningen, en online', '',
        note.split('\n')[0], 'Neem een vriend mee.', '',
        'Doe mee via deze link:', f'https://localhost/{event.code}', '',
        f'Of ga naar localhost/events en vul de eventcode in: {event.code}', '',
        'Heb je nog geen account? Maak er een aan via de link. Dat duurt een paar minuten.', '',
        f'Organisator: {organiser.public_name}']
    assert not any(d in '\n'.join(lines) for d in DASHES)


def test_the_invitation_in_english_without_a_note(app, make_user, on):
    organiser = make_user(organise=True)
    event = _event(organiser, name=f'Evening {_uid()}', format='online', location='', note='',
                   timezone='America/New_York', event_day='2026-12-12', event_from='19:00', event_to='22:00')
    text = _text(app, event, 'en')
    assert text.split('\n') == [
        f'Invitation: {event.name}', '',
        'Saturday 12 December 2026, 19:00 to 22:00 (time in New York)',
        'online', '',
        'Join via this link:', f'https://localhost/{event.code}', '',
        f'Or go to localhost/events and enter the event code: {event.code}', '',
        'No account yet? Create one via the link. It takes a few minutes.', '',
        f'Organiser: {organiser.public_name}']
    assert not any(d in text for d in DASHES) and '!' not in text


@pytest.mark.parametrize('lang, first', [('de', 'Einladung: '), ('es', 'Invitación: '), ('fr', 'Invitation : ')])
def test_the_invitation_in_the_other_languages(app, make_user, on, lang, first):
    event = _event(make_user(organise=True))
    text = _text(app, event, lang)
    assert text.startswith(first) and 'Uitnodiging' not in text and not any(d in text for d in DASHES)


# ── The button and the details ───────────────────────────────────────────

def test_the_button_and_the_details_only_for_whoever_sees_the_strip(app, make_user, on):
    organiser, moderator, member = make_user(organise=True), make_user('moderator'), make_user()
    event = _event(organiser, name=f'Avond {_uid()}')
    for user in (organiser, moderator):
        page = _get(_client(app, user), f'/{event.code}')
        strip = page.split('id="organiserStrip"')[1].split('</section>')[0]
        button = strip.split('id="copyInvite"')[1].split('</button>')[0]
        assert 'hidden' in button and 'data-copied="Uitnodiging gekopieerd"' in button
        assert 'Uitnodiging kopiëren' in button and '<svg' in button   # text with the icon, never the icon alone
        assert '<summary>Uitnodiging bekijken</summary>' in strip
        assert '<label for="inviteText" class="gu-eventpage__label">Tekst van de uitnodiging</label>' in strip
        textarea = strip.split('<textarea id="inviteText"')[1].split('</textarea>')[0]
        assert 'readonly' in textarea and f'Uitnodiging: {event.name}' in textarea
        assert 'role="status"' in strip and 'data-intro="Gekopieerd. Dit is de tekst die je plakt:"' in strip
        # Aanvulling 1j: the short hint, no "(to type in on the page Events)".
        assert 'Plak de tekst in je eigen uitnodiging, mail of app.' in strip
        assert 'om in te typen' not in strip and 'Je stuurt zelf de uitnodiging' not in strip
        assert ('Deel de link of de QR-code met de deelnemers, bijvoorbeeld op een dia of in je uitnodiging.') in strip
        order = [strip.index(m) for m in ('Eventcode:', 'id="copyInvite"',
                                          'Plak de tekst in je eigen uitnodiging', 'Nieuwe link maken')]
        assert order == sorted(order)
        assert 'navigator.clipboard.writeText(inviteText.value)' in page
    for user in (member, None):
        page = _get(_client(app, user), f'/{event.code}')
        assert 'copyInvite' not in page and 'inviteText' not in page and 'Uitnodiging' not in page


# ── The empty event page (artboard 1b) ───────────────────────────────────

def test_the_empty_list_in_three_states(app, make_user, on):
    organiser, member = make_user(organise=True), make_user()
    event = _event(organiser)
    box_of = lambda page: page.split('<div class="gu-eventpage__emptybox">')[1].split('</div>')[0]  # noqa: E731
    page = _get(_client(app, organiser), f'/{event.code}')
    assert '<span class="gu-eventpage__count">0</span>' in page
    box = box_of(page)
    assert '<p class="gu-eventpage__emptytitle">Er zijn nog geen vraagstukken bij dit event.</p>' in box
    assert 'Voeg het eerste vraagstuk toe. Deelnemers met de link zien het meteen.' in box
    assert f'<a href="/vraagstuk/nieuw?event={event.code}" class="gu-btn gu-btn--primary">' in box \
        or f'href="/gesprekken/nieuw?event={event.code}" class="gu-btn gu-btn--primary">' in box
    assert '+</span> Nieuw vraagstuk bij dit event</a>' in box
    box = box_of(_get(_client(app, member), f'/{event.code}'))
    assert 'De organisator voegt de vraagstukken nog toe. Volg dit event, dan krijg je een melding.' in box
    box = box_of(_get(_client(app), f'/{event.code}'))
    assert '<p class="gu-composer__hint">De organisator voegt de vraagstukken nog toe.</p>' in box
    assert 'gu-btn' not in box
    event.open_for_issues = True
    _db.session.commit()
    box = box_of(_get(_client(app, member), f'/{event.code}'))
    assert 'Voeg het eerste vraagstuk toe.' in box and 'Nieuw vraagstuk bij dit event' in box
    assert 'There are no issues' not in page and 'Er zijn nog geen vraagstukken voor dit event' not in page
    _issue_in(event, organiser)
    assert 'gu-eventpage__emptybox' not in _get(_client(app, member), f'/{event.code}')


# ── No bar on the event page (K9) ────────────────────────────────────────

def test_no_bar_on_the_event_page_but_on_the_issue(app, make_user, on):
    organiser = make_user(organise=True)
    event = _event(organiser)
    issue = _issue_in(event, organiser)
    client = _client(app, organiser)
    page = _get(client, f'/{event.code}')
    assert 'class="gu-eventbar"' not in page and 'Je bent bij:' not in page
    # The session remembers the event: the bar on the issue, and Have your say points to the event.
    cockpit = _get(client, f'/vraagstuk/{issue.id}')
    assert 'class="gu-eventbar"' in cockpit and f'<a href="/{event.code}">Terug naar het event</a>' in cockpit


# ── Make public (K10) ────────────────────────────────────────────────────

def test_make_public_in_the_card_the_settings_and_the_messages(app, make_user, on):
    organiser = make_user(organise=True)
    event = _event(organiser)
    event.days[0].starts_at = datetime.utcnow() - timedelta(days=3, hours=3)
    event.days[0].ends_at = datetime.utcnow() - timedelta(days=3)
    _issue_in(event, organiser)
    client = _client(app, organiser)
    card = _get(client, f'/{event.code}').split('id="shareTitle"')[1].split('</section>')[0]
    assert 'Wil je de vraagstukken publiek toegankelijk maken in het Global Union forum?' in card
    assert '>Publiek maken</button>' in card and '>Nu niet</button>' in card
    assert 'Delen' not in card and 'gedeeld' not in card
    resp = _req(client, 'POST', f'/events/{event.code}/delen', data={'action': 'share'})
    page = _get(client, resp.location)
    assert 'De vraagstukken zijn nu publiek toegankelijk.' in page
    assert 'De vraagstukken van dit event zijn publiek toegankelijk in het Global Union forum.' in page
    beheer = _get(_client(app, make_user('moderator')), '/moderator/events')
    assert '<th scope="col">Publiek</th>' in beheer and 'Gedeeld' not in beheer
    resp = _req(client, 'POST', f'/events/{event.code}/delen', data={'action': 'unshare', 'back': 'settings'})
    page = _get(client, resp.location)
    assert 'Het event is weer alleen zichtbaar voor de deelnemers.' in page and '>Publiek maken</button>' in page
    _req(client, 'POST', f'/events/{event.code}/delen', data={'action': 'share'})
    overview = _get(_client(app), '/gesprekken')
    assert ('Vraagstukken voor iedereen en vraagstukken van publieke events, elk als eigen regel. Vraagstukken van '
            'events die niet publiek zijn, staan hier niet.') in overview


# ── A fixed number of queries ────────────────────────────────────────────

def test_the_event_page_with_the_invitation_has_a_fixed_number_of_queries(app, make_user, on):
    from app.models import User
    uid = make_user(organise=True).id
    counts = []
    for size in (1, 6):
        organiser = _db.session.get(User, uid)
        event = _event(organiser, format='hybrid', note=f'Toelichting {_uid()}',
                       event_day=['2027-01-15', '2027-01-16'], event_from=['19:00', '10:00'],
                       event_to=['22:00', '12:00'])
        for _ in range(size):
            issue = _issue_in(event, organiser)
            _db.session.add(IssueProposal(issue_id=issue.id, statement=f'S{_uid()}', created_by_id=make_user().id))
        _db.session.commit()
        counts.append(_queries(_client(app, organiser), f'/{event.code}'))
    assert counts[0] == counts[1], counts


# ── With EVENTS off ──────────────────────────────────────────────────────

def test_with_events_off_nothing_of_step_1h(app, make_user, monkeypatch):
    monkeypatch.setitem(app.config, 'EVENTS', False)
    user = make_user()
    assert _req(_client(app, user), 'GET', '/events').status_code == 404
    for path in ('/', '/gesprekken', '/faq'):
        page = _get(_client(app, user), path)
        for text in ('Publiek maken', 'publiek toegankelijk', 'Uitnodiging kopiëren', 'tijd in Amsterdam',
                     'Bij jou', 'id="stemrecht"'):
            assert text not in page, (path, text)
