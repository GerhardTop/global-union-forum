"""
Events step 1i (docs/events.md, K2, K18, artboard 1c): the link of an event
is the bare code (/<code>, the converter eventcode), the page Events is
/events with the other event routes under it, the old addresses with /e are
gone (no redirect), and a visitor without an account sees "Take part in this
event" on the event page.

Shared conftest app (CSRF off); every test makes its own data with unique
texts. make_user removes the users with their issues and events.
"""
import html
import re
from datetime import datetime

import pytest
from werkzeug.exceptions import MethodNotAllowed, NotFound

from app import db as _db, events
from tests.test_delete_issue import _clean_session  # noqa: F401  (autouse fixture)
from tests.test_events_manage import _event, _issue_in
from tests.test_events_page import _queries
from tests.test_issue_polish import _client, _req, make_user  # noqa: F401  (fixture)


@pytest.fixture
def on(app, monkeypatch):
    monkeypatch.setitem(app.config, 'EVENTS', True)


def _get(client, path):
    resp = _req(client, 'GET', path)
    return resp.status_code, html.unescape(resp.get_data(as_text=True))


# ── The address /<code> ──────────────────────────────────────────────────

def test_the_bare_code_opens_the_event_also_in_lower_case(app, make_user, on):
    event = _event(make_user(), name=f'Avond {events.new_code()}')
    status, page = _get(_client(app), f'/{event.code}')
    assert status == 200 and event.name in page
    resp = _req(_client(app), 'GET', f'/{event.code.lower()}')
    assert resp.status_code == 301 and resp.location.endswith(f'/{event.code}')
    with app.test_request_context():
        from flask import url_for
        assert url_for('events.page', code=event.code) == f'/{event.code}'


def test_the_old_addresses_with_e_are_gone(app, make_user, on):
    organiser = make_user(organise=True)
    event = _event(organiser)
    client = _client(app, organiser)
    for path in ('/e', f'/e/{event.code}', f'/e/{event.code}/instellingen', f'/e/{event.code}/qr.svg',
                 f'/e/{event.code}/nieuwe-link', '/e/verlaten', '/e?code=' + event.code):
        assert _req(client, 'GET', path).status_code == 404, path
    for path in (f'/e/{event.code}/delen', f'/e/{event.code}/volgorde', '/e/verzoek'):
        assert _req(client, 'POST', path, data={}).status_code == 404, path


def test_the_routes_under_events(app, make_user, on):
    organiser, member = make_user(organise=True), make_user()
    event = _event(organiser)
    org, other = _client(app, organiser), _client(app, member)
    assert _get(_client(app), '/events')[0] == 200
    for path in ('/events/nieuw', f'/events/{event.code}/instellingen', f'/events/{event.code}/qr.svg',
                 f'/events/{event.code}/qr.png', f'/events/{event.code}/nieuwe-link'):
        assert _req(org, 'GET', path).status_code == 200, path
        assert _req(other, 'GET', path).status_code in (302, 403), path
    resp = _req(_client(app), 'GET', '/events?code=' + event.code.lower())
    assert resp.status_code == 302 and resp.location.endswith(f'/{event.code}')
    resp = _req(org, 'GET', '/events/verlaten')
    assert resp.status_code == 302 and resp.location.endswith('/gesprekken')
    # No right to organise: to the request on the page Events.
    resp = _req(other, 'GET', '/events/nieuw')
    assert resp.status_code == 302 and resp.location.endswith('/events#organiseren')
    assert _req(other, 'POST', '/events/verzoek', data={'text': ''}).status_code == 303
    assert _req(org, 'POST', f'/events/{event.code}/delen', data={'action': 'later'}).status_code in (303, 400)


def test_an_unknown_valid_code_gives_the_page_for_an_old_link(app, on):
    status, page = _get(_client(app), '/ZZZZ2222')
    assert status == 404
    assert 'Deze link werkt niet meer. Vraag de organisator om de nieuwe link.' in page
    assert '<meta name="robots" content="noindex">' in page and 'name="code"' in page


@pytest.mark.parametrize('path', ['/ABCDEFGI', '/ABCDEFGL', '/ABCDEFGO', '/ABCDEFG0', '/ABCDEFG1', '/ABCDEFG',
                                  '/ABCDEFGHJ', '/abcdefg1'])
def test_an_address_with_other_characters_is_no_code(app, on, path):
    with app.test_request_context():
        adapter = app.url_map.bind('localhost')
        with pytest.raises(NotFound):
            adapter.match(path)
    assert _req(_client(app), 'GET', path).status_code == 404


@pytest.mark.parametrize('path', ['/', '/faq', '/manifest', '/gesprekken', '/profile', '/profiel/meldingen', '/privacy', '/about',
                                  '/spelregels', '/forum', '/login', '/aanmelden', '/events'])
def test_the_addresses_of_the_site_keep_working(app, on, path):
    resp = _req(_client(app), 'GET', path)
    assert resp.status_code in (200, 302), (path, resp.status_code)
    assert 'Deze link werkt niet meer' not in resp.get_data(as_text=True)


def test_no_fixed_address_of_one_part_is_read_as_a_code(app):
    """Every rule of the app: a fixed first part is never read by the
    converter as an event code, for any method, also in upper case."""
    pattern = re.compile(events.CODE_PATTERN)
    adapter = app.url_map.bind('localhost')
    firsts = {r.rule.lstrip('/').split('/', 1)[0] for r in app.url_map.iter_rules()}
    firsts = {f for f in firsts if f and '<' not in f}
    assert {'faq', 'manifest', 'gesprekken', 'profiel', 'events', 'feedback'} <= firsts
    could_match = sorted(f for f in firsts if pattern.fullmatch(f))
    assert 'feedback' in could_match   # 8 characters of the code: the case the converter must refuse
    for first in firsts:
        for variant in (first, first.upper()):
            for method in ('GET', 'POST'):
                try:
                    endpoint, _args = adapter.match('/' + variant, method=method)
                except (NotFound, MethodNotAllowed):
                    continue
                except Exception:   # a redirect (trailing slash) is fine
                    continue
                assert endpoint != 'events.page', (variant, method)
    assert events.reserved_codes(app) >= {f.upper() for f in firsts}


def test_a_new_code_is_never_an_address_of_the_site(app, monkeypatch):
    chars = iter('FEEDBACK' + 'K7M2QXPA')
    monkeypatch.setattr(events.secrets, 'choice', lambda alphabet: next(chars))
    with app.app_context():
        code = events.new_code()
    assert code == 'K7M2QXPA'


# ── The link, the QR code and the invitation ─────────────────────────────

def test_the_link_the_qr_code_and_the_invitation_use_the_bare_code(app, make_user, on):
    organiser = make_user(organise=True)
    event = _event(organiser)
    status, page = _get(_client(app, organiser), f'/{event.code}')
    assert f'value="http://localhost/{event.code}"' in page
    assert f'src="/events/{event.code}/qr.svg"' in page and f'href="/events/{event.code}/qr.png"' in page
    assert f'https://localhost/{event.code}\n' in page
    assert f'Of ga naar localhost/events en vul de eventcode in: {event.code}' in page
    assert f'/e/{event.code}' not in page and 'localhost/e ' not in page
    from tests.test_events_invite import _text
    assert f'Or go to localhost/events and enter the event code: {event.code}' in _text(app, event, 'en')
    import segno  # noqa: F401  (the QR code encodes the bare address)
    with app.test_request_context(base_url='https://localhost'):
        from flask import url_for
        assert url_for('events.page', code=event.code, _external=True) == f'https://localhost/{event.code}'


# ── Take part in this event (K18) ────────────────────────────────────────

def test_the_join_block_for_a_visitor_without_an_account(app, make_user, on):
    organiser = make_user(organise=True)
    event = _event(organiser, note='Uitleg.')
    status, page = _get(_client(app), f'/{event.code}')
    block = page.split('<section class="gu-eventpage__join" aria-labelledby="joinTitle">')[1].split('</section>')[0]
    assert '<h2 id="joinTitle" class="gu-eventpage__h2">Doe mee met dit event</h2>' in block
    assert ('Om voorstellen te doen, steun te geven en te stemmen heb je een account nodig. Dat duurt een paar '
            'minuten. Daarna kom je terug bij dit event.') in block
    assert f'<a href="/aanmelden?next=/{event.code}" class="gu-btn gu-btn--primary">Account aanmaken</a>' in block
    assert f'<a href="/login?next=/{event.code}" class="gu-btn gu-btn--ghost">Inloggen</a>' in block
    # In the head card, after the note, before the list (and with no issues the empty box below it).
    order = [page.index(m) for m in ('id="eventTitle"', 'Uitleg.', 'id="joinTitle"', 'id="listTitle"',
                                     'gu-eventpage__emptybox')]
    assert order == sorted(order)
    assert 'joinTitle' not in _get(_client(app, make_user()), f'/{event.code}')[1]
    assert 'joinTitle' not in _get(_client(app, organiser), f'/{event.code}')[1]
    event.archived_at = datetime.utcnow()
    _db.session.commit()
    assert 'joinTitle' not in _get(_client(app), f'/{event.code}')[1]


def test_back_on_the_event_after_logging_in_via_the_block(app, make_user, on):
    user = make_user()
    event = _event(make_user())
    client = _client(app)
    _get(client, f'/{event.code}')
    resp = _req(client, 'POST', f'/login?next=/{event.code}',
                data={'email': user.email, 'password': 'Sterk1!ww', 'next': f'/{event.code}'})
    assert resp.status_code in (302, 303) and resp.location.endswith(f'/{event.code}'), resp.location
    page = _get(client, f'/{event.code}')[1]
    assert 'joinTitle' not in page


def test_the_sign_up_page_keeps_the_event_address(app, make_user, on):
    event = _event(make_user())
    client = _client(app)
    assert _get(client, f'/aanmelden?next=/{event.code}')[0] == 200
    from app.utils import RETURN_KEY
    with client.session_transaction(base_url='https://localhost') as sess:
        assert sess.get(RETURN_KEY) == f'/{event.code}'   # step 1g: after signing up back to the event


# ── A fixed number of queries ────────────────────────────────────────────

def test_the_event_page_for_a_visitor_has_a_fixed_number_of_queries(app, make_user, on):
    from app.models import User
    uid = make_user().id
    counts = []
    for size in (1, 6):
        organiser = _db.session.get(User, uid)
        event = _event(organiser)
        for _ in range(size):
            _issue_in(event, organiser)
        counts.append(_queries(_client(app), f'/{event.code}'))
    assert counts[0] == counts[1], counts


# ── With EVENTS off ──────────────────────────────────────────────────────

def test_with_events_off_the_code_and_events_are_404(app, make_user, monkeypatch):
    monkeypatch.setitem(app.config, 'EVENTS', True)
    event = _event(make_user())
    monkeypatch.setitem(app.config, 'EVENTS', False)
    for path in (f'/{event.code}', '/events', '/events/nieuw', f'/events/{event.code}/instellingen', '/ZZZZ2222'):
        assert _req(_client(app), 'GET', path).status_code == 404, path
    for path in ('/faq', '/gesprekken'):
        page = _get(_client(app), path)[1]
        assert 'Doe mee met dit event' not in page and '/events' not in page
