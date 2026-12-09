"""
Events step 1o (docs/events.md K23): small improvements from the live test
of 4 December 2026. The login message in the reader's language, singular and
plural for supporters and the right to vote, room under the label on "Make a
new proposal", the place once for an event of more days, the breadcrumb of
every event page starts with Events, the order of the issues in the form
(only with two or more), no new issue once an event has ended, the focus on
the title of a new fact, no empty room in the organiser's strip, room in the
block Voting rules.

Shared conftest app (CSRF off); every test makes its own data with unique
texts. make_user removes the users with their issues and events.
"""
import html
from datetime import datetime, timedelta

import pytest

from app import db as _db, issues
from tests.test_delete_issue import _clean_session  # noqa: F401  (autouse fixture)
from tests.test_events_invite import _text
from tests.test_events_manage import _event, _issue_in, _uid
from tests.test_issue_polish import _client, _req, make_user  # noqa: F401  (fixture)


@pytest.fixture
def on(app, monkeypatch):
    monkeypatch.setitem(app.config, 'EVENTS', True)


def _get(client, path):
    resp = _req(client, 'GET', path)
    assert resp.status_code == 200, (path, resp.status_code)
    return html.unescape(resp.get_data(as_text=True))


def _css(app):
    return open(app.static_folder + '/css/kit.css', encoding='utf-8').read()


def _ended(organiser, **over):
    event = _event(organiser, **over)
    event.days[0].starts_at = datetime.utcnow() - timedelta(days=2, hours=3)
    event.days[0].ends_at = datetime.utcnow() - timedelta(days=2)
    _db.session.commit()
    return event


# ── 1. The login message ─────────────────────────────────────────────────

@pytest.mark.parametrize('lang, text', [('nl', 'Log in om deze pagina te bekijken.'),
                                        ('en', 'Please log in to access this page.'),
                                        ('de', 'Melde dich an, um diese Seite zu sehen.')])
def test_the_login_message_in_the_language_of_the_reader(app, lang, text):
    client = _client(app, None, lang)
    resp = _req(client, 'GET', '/gesprekken/nieuw')
    assert resp.status_code == 302 and '/login' in resp.location
    page = _get(client, resp.location)
    assert text in page
    if lang != 'en':
        assert 'Please log in to access this page.' not in page


# ── 2. Singular and plural ───────────────────────────────────────────────

@pytest.mark.parametrize('n, text', [(1, 'Met 1 steunbetuiging komt het op de stemlijst.'),
                                     (3, 'Met 3 steunbetuigingen komt het op de stemlijst.')])
def test_the_support_threshold_singular_and_plural(app, make_user, n, text):
    author = make_user()
    issue = issues.create({'title': f'Vraag {_uid()}', 'intro': 'Uitleg.', 'kind': 'online', 'support_threshold': n},
                          author, lang='nl')
    _db.session.commit()
    page = _get(_client(app, author), f'/vraagstuk/{issue.id}/voorstellen/nieuw')
    assert f'Anderen kunnen je voorstel steunen. {text}' in page


def test_the_right_to_vote_singular_and_plural(app):
    from flask_babel import force_locale, ngettext
    one = 'You may vote after %(num)d quality contribution: a contribution that receives the quality mark.'
    more = 'You may vote after %(num)d quality contributions: contributions that receive the quality mark.'
    with app.test_request_context('/'):
        with force_locale('nl'):
            assert ngettext(one, more, 1) == 'Je mag meestemmen na 1 kwaliteitsbijdrage: een bijdrage die het keurmerk krijgt.'
            assert ngettext(one, more, 3) == ('Je mag meestemmen na 3 kwaliteitsbijdragen: bijdragen die het keurmerk '
                                              'krijgen.')
        with force_locale('fr'):
            assert '1 contribution de qualité' in ngettext(one, more, 1)


# ── 3. Room under the label on "Make a new proposal" ─────────────────────

def test_no_overlap_of_the_label_and_the_title(app):
    css = _css(app)
    assert '.gu-newproposal__issue .gu-factspage__question { margin: 0; }' in css
    assert css.index('.gu-newproposal__issue .gu-factspage__question') > css.index('.gu-factspage__question {')


# ── 4. The place once ────────────────────────────────────────────────────

def test_the_place_once_under_the_days(app, make_user, on):
    """Step 1o3 (F-1): the days, the time zone icon after the last one, the place on its own grey line, once."""
    organiser = make_user(organise=True)
    event = _event(organiser, format='hybrid', event_day=['2027-01-15', '2027-01-16'], event_from=['19:00', '10:00'],
                   event_to=['22:00', '16:00'])
    page = _get(_client(app, organiser), f'/{event.code}')
    lines = [x.split('</p>')[0] for x in page.split('<p class="gu-eventpage__when">')[1:]]
    assert lines[0] == 'Vrijdag 15 januari 2027, 19:00 tot 22:00'
    assert lines[1].startswith('Zaterdag 16 januari 2027, 10:00 tot 16:00 <span class="gu-tz">')
    assert len(lines) == 2 and 'tijd in Amsterdam' not in lines[1]
    assert '<p class="gu-eventpage__where">Forum, Groningen en online</p>' in page
    assert page.count('Forum, Groningen en online') == 1   # step 1r: the invitation is on the manage page
    manage = _get(_client(app, organiser), f'/events/{event.code}/beheer')
    assert manage.count('Forum, Groningen en online') == 1   # the invitation text
    invitation = _text(app, event, 'nl')
    assert invitation.count('Forum, Groningen en online') == 1 and '(tijd in Amsterdam)' in invitation
    assert _get(_client(app, organiser), '/events').count('Forum, Groningen en online') == 1


def test_one_day_keeps_one_line(app, make_user, on):
    organiser = make_user(organise=True)
    event = _event(organiser)
    page = _get(_client(app, organiser), f'/{event.code}')
    lines = [x.split('</p>')[0] for x in page.split('<p class="gu-eventpage__when">')[1:]]
    assert len(lines) == 1 and lines[0].startswith('Vrijdag 15 januari 2027, 19:00 tot 22:00 <span class="gu-tz">')
    assert '<p class="gu-eventpage__where">Forum, Groningen</p>' in page


# ── 5. One link back on every event page (step 1o3, B1 to B3) ────────────

def test_the_link_back_of_every_event_page(app, make_user, on):
    organiser = make_user(organise=True)
    event = _event(organiser)
    _issue_in(event, organiser)
    client = _client(app, organiser)
    paths = {'/events/nieuw': ('/events', 'Events'),
             # Step 1r (B3): settings, a new link and the next phase are one level under the manage page.
             f'/events/{event.code}/instellingen': (f'/events/{event.code}/beheer', 'Beheer'),
             f'/events/{event.code}/nieuwe-link': (f'/events/{event.code}/beheer', 'Beheer'),
             f'/events/{event.code}/verwijderen': (f'/{event.code}', event.name),
             f'/events/{event.code}/volgende-fase': (f'/events/{event.code}/beheer', 'Beheer'),
             f'/events/{event.code}/beheer': (f'/{event.code}', event.name),
             f'/gesprekken/nieuw?event={event.code}': (f'/{event.code}', event.name)}
    for path, (url, name) in paths.items():
        page = _get(client, path)
        assert 'gu-forum__crumbs' not in page and 'Kruimelpad' not in page, path
        back = page.split('<p class="gu-back">')[1].split('</p>')[0]
        assert back.startswith(f'<a href="{url}" class="gu-back__link" title="{name}">'), (path, back)
        assert '<span class="gu-back__arrow" aria-hidden="true">‹</span>' in back and name in back
        assert page.count('<p class="gu-back">') == 1, path
    assert '<p class="gu-back">' not in _get(client, f'/{event.code}') and '<p class="gu-back">' not in _get(client, '/events')


# ── 6. The order of the issues ───────────────────────────────────────────

def test_the_order_in_the_form_only_with_two_or_more(app, make_user, on):
    organiser = make_user(organise=True)
    event = _event(organiser)
    first = _issue_in(event, organiser)
    client = _client(app, organiser)
    page = _get(client, f'/events/{event.code}/instellingen')
    assert 'id="vraagstukken"' not in page and 'Vraagstukken van dit event' not in page and 'orderForm' not in page
    second = _issue_in(event, organiser)
    page = _get(client, f'/events/{event.code}/instellingen')
    form = page.split('id="eventForm"')[1].split('</form>')[0]
    assert form.index('id="vraagstukken"') < form.index('class="gu-forum__newactions"')
    assert f'value="{first.id}:down"' in form and f'value="{first.id}:up"' not in form
    assert f'value="{second.id}:up"' in form and f'value="{second.id}:down"' not in form
    assert '<form method="POST" action="/events/' + event.code + '/volgorde" id="orderForm" hidden>' in page
    resp = _req(client, 'POST', f'/events/{event.code}/volgorde', data={'move': f'{second.id}:up'})
    assert resp.status_code == 303
    _db.session.expire_all()
    assert _db.session.get(type(first), second.id).event_position < _db.session.get(type(first), first.id).event_position


# ── 7. No new issue once the event has ended ─────────────────────────────

def test_no_new_issue_after_the_last_day(app, make_user, on):
    organiser, member = make_user(organise=True), make_user()
    event = _ended(organiser, open_for_issues='1')
    _issue_in(event, organiser)
    _issue_in(event, organiser)
    for user in (organiser, make_user('moderator'), member):
        client = _client(app, user)
        page = _get(client, f'/{event.code}')
        assert f'/gesprekken/nieuw?event={event.code}' not in page and 'Nieuw vraagstuk bij dit event' not in page
        resp = _req(client, 'GET', f'/gesprekken/nieuw?event={event.code}')
        assert resp.status_code == 303 and resp.location.endswith(f'/{event.code}')
        assert 'Dit event is afgelopen. Je kunt geen nieuwe vraagstukken meer toevoegen.' in _get(client, resp.location)
    assert 'Nieuw vraagstuk bij dit event' not in _get(_client(app, organiser), f'/events/{event.code}/instellingen')
    # A running event still has the button.
    running = _event(organiser)
    assert f'/gesprekken/nieuw?event={running.code}' in _get(_client(app, organiser), f'/{running.code}')


# ── 8, 9, 10: the fact focus, the strip, Voting rules ────────────────────

def test_the_focus_goes_to_the_title_of_the_new_fact(app):
    source = open(f'{app.root_path}/{app.template_folder}/issues/new.html', encoding='utf-8').read()
    script = source.split("addFact.addEventListener('click'")[1].split('});')[0]
    assert '''row.querySelector('input[name$="title"]')''' in script and '.focus()' in script


def test_no_empty_room_in_the_organisers_strip(app, make_user, on):
    organiser = make_user(organise=True)
    event = _event(organiser)
    page = _get(_client(app, organiser), f'/events/{event.code}/beheer')
    assert '<p class="gu-eventpage__invite" id="copyInviteRow" hidden>' in page
    assert 'id="inviteCopied" role="status" class="gu-eventpage__invitecopied"' in page
    css = _css(app)
    assert '.gu-eventpage__invitecopied:empty { position: absolute; }' in css
    assert '.gu-eventpage__invite[hidden] { display: none; }' in css


def test_room_in_the_block_voting_rules(app, make_user, on):
    page = _get(_client(app, make_user(organise=True)), '/events/nieuw')
    assert '<div class="gu-newissue__section gu-eventform__rules">' in page
    css = _css(app)
    assert '.gu-eventform__ruleshint { margin: 0 0 16px; }' in css
    assert '.gu-eventform__rules > .gu-join__check { margin-block-end: 12px; }' in css


# ── Step 1o3: no bar; the link back names the event, no event line above the title ──

@pytest.mark.parametrize('lang', ['nl', 'en', 'fr'])
def test_inside_the_event_the_link_back_names_it(app, make_user, on, lang, monkeypatch):
    organiser = make_user(organise=True)
    event = _event(organiser, format='hybrid', event_day=['2027-01-15', '2027-01-16'], event_from=['19:00', '10:00'],
                   event_to=['22:00', '16:00'])
    issue = _issue_in(event, organiser)
    client = _client(app, organiser, lang)
    _req(client, 'GET', f'/{event.code}')
    cockpit = _get(client, f'/vraagstuk/{issue.id}')
    assert 'class="gu-eventbar"' not in cockpit and 'role="region"' not in cockpit.split('<main')[1].split('gu-cockpit__titlerow')[0]
    assert f'<a href="/{event.code}" class="gu-back__link" title="{event.name}">' in cockpit
    head = cockpit.split('<header class="gu-cockpit__head">')[1].split('gu-cockpit__titlerow')[0]
    assert 'gu-issue-kind' not in head and 'gu-eyebrow' not in head
    # Step 1o6: the form only while proposing is possible (the event is in January 2027).
    from app import issue_proposals
    monkeypatch.setattr(issue_proposals, 'can_propose', lambda *a, **k: True)
    page = _get(client, f'/vraagstuk/{issue.id}/voorstellen/nieuw')
    assert f'<a href="/vraagstuk/{issue.id}" class="gu-back__link" title="{issue.title}">' in page
    assert 'gu-issue-kind--event' not in page.split('<main')[1].split('<form')[0]
    # The overview does not list the issues of an event that is not public (step 1o3, D-4).
    assert issue.title not in _get(client, '/gesprekken')
    # Have your say goes to the overview; the menu item Event is active on the event pages.
    nav = cockpit.split('id="siteNav"')[1].split('</nav>')[0]
    assert 'href="/gesprekken"' in nav and 'href="/gesprekken" class="is-active"' not in nav
    assert f'<a href="/{event.code}" class="is-active">' in nav


@pytest.mark.parametrize('lang, unit', [('nl', 'steun'), ('en', 'support'), ('de', 'Unterstützung'),
                                        ('es', 'apoyo(s)'), ('fr', 'soutien(s)')])
def test_the_unit_next_to_the_support_field(app, make_user, on, lang, unit):
    client = _client(app, make_user(organise=True), lang)
    for path in ('/events/nieuw', '/gesprekken/nieuw'):
        page = _get(client, path)
        row = page.split('id="support_threshold"')[1].split('</div>')[0]
        assert f'<span>{unit}</span>' in row, (lang, path)
        assert 'steunbetuigingen' not in row and 'supporters' not in row
