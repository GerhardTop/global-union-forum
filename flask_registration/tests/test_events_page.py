"""
Events step 1d (docs/events.md, K2, K2b, K10): the event page /e/<code> with
the organiser's strip (link, code, QR code, a new link), access to the issues
of an event that is not shared, sharing after the last day, and Have your
say with Your events, the event code, For everyone and From events. All only
with EVENTS on; with it off the existing tests and page_snapshot hold.

Shared conftest app (CSRF off); every test makes its own data with unique
texts. make_user removes the users with their issues and events.
"""
import html
import re
from datetime import datetime, timedelta

import pytest

from app import db as _db, events, issue_lifecycle, issues
from app.models import Event, Issue, IssueFollow, IssueProposal, ModerationAction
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


def _day(days_from_now, hours=3):
    start = datetime.utcnow().replace(microsecond=0) + timedelta(days=days_from_now)
    return start.strftime('%Y-%m-%d')


def _past_event(user, **over):
    """An event whose only day lies in the past (the share card applies)."""
    event = _event(user, **over)
    event.days[0].starts_at = datetime.utcnow() - timedelta(days=3, hours=3)
    event.days[0].ends_at = datetime.utcnow() - timedelta(days=3)
    _db.session.commit()
    return event


# ── The page ─────────────────────────────────────────────────────────────

def test_page_for_a_visitor(app, make_user, on):
    organiser = make_user()
    event = _event(organiser, format='hybrid', online_url='https://meet.example.org/x', note=f'Toelichting {_uid()}')
    issue = _issue_in(event, organiser)
    status, page = _get(_client(app), f'/{event.code}')
    assert status == 200
    main = page[page.index('<main'):]
    marks = [event.name, 'Vrijdag 15 januari 2027, 19:00', 'Forum, Groningen en online',
             f'Organisator: {organiser.public_name}', event.note, 'Fase',
             '>Vraagstukken</h2>', issue.title, 'ingebracht door', '0 voorstellen']
    found = [main.index(m) for m in marks]
    assert found == sorted(found)
    # Step 1h, step 1o3 (T12): the time zone of the event as an icon after the times; no link to the video call (K13).
    assert 'Vrijdag 15 januari 2027, 19:00 tot 22:00 <span class="gu-tz">' in main
    assert 'aria-label="Tijdzone: Amsterdam" title="Tijd in Amsterdam"' in main
    assert 'Bekijk de vraagstukken buiten dit event' not in main and '<p class="gu-eyebrow">Event</p>' not in main
    assert 'meet.example.org' not in main and 'videogesprek' not in main
    assert 'Alleen zichtbaar voor jou als organisator' not in main and 'Instellingen' not in main
    assert 'Nieuw vraagstuk' not in main and '/qr.svg' not in main
    assert '<meta name="robots" content="noindex">' in page
    assert 'stemrecht' not in main.lower()       # K8: no message about the right to vote


def test_page_without_issues_and_a_closed_platform(app, make_user, on):
    event = _event(make_user(), event_day=_day(10))
    _status, page = _get(_client(app), f'/{event.code}')
    assert 'Nog geen vraagstukken.' in page
    # Step 1o3 (F-3): the line before the start, as plain text.
    assert 'Het platform is nu niet open voor bijdragen' not in page
    assert '<p class="gu-eventstate">Meedoen kan vanaf het begin van het event.</p>' in page


def test_the_strip_only_for_whoever_manages(app, make_user, on):
    organiser, moderator, member = make_user(), make_user('moderator'), make_user()
    event = _event(organiser)
    for user in (organiser, moderator):
        # Step 1r (A1): the event page is the same for everyone, with only the button Manage.
        _status, event_page = _get(_client(app, user), f'/{event.code}')
        assert 'organiserStrip' not in event_page and f'/events/{event.code}/instellingen' not in event_page
        assert f'href="/events/{event.code}/beheer"' in event_page and 'Nieuw vraagstuk' in event_page
        _status, page = _get(_client(app, user), f'/events/{event.code}/beheer')
        assert 'Alleen zichtbaar voor jou als organisator' not in page
        assert f'value="http://localhost/{event.code}"' in page and 'readonly' in page
        assert 'aria-label="Link kopiëren" title="Link kopiëren"' in page and 'data-copied="Link gekopieerd"' in page
        assert 'aria-live="polite"' in page
        assert 'Deel de link of de QR-code met de deelnemers' in page
        assert f'Eventcode: <strong>{event.code}</strong></p>' in page
        assert f'/events/{event.code}/nieuwe-link' in page and 'Nieuwe link maken' in page
        # Aanvulling 1j: no list under the strip (after the event, Everyone may vote).
        assert 'Na afloop kies je' not in page and 'Iedereen mag stemmen: aan' not in page
        assert 'gu-eventpage__facts' not in page and 'Hier staan alleen' not in page
        assert f'src="/events/{event.code}/qr.svg"' in page and 'alt="QR-code van de link naar dit event"' in page
        assert 'Scan om mee te doen' in page and 'aria-label="QR-code kopiëren"' in page
        assert f'href="/events/{event.code}/qr.png" download=' in page and 'aria-label="QR-code downloaden"' in page
        assert f'/events/{event.code}/instellingen' in page
        assert 'Plak de tekst in je eigen uitnodiging' not in page
    _status, page = _get(_client(app, member), f'/{event.code}')
    assert 'organiserStrip' not in page and 'Nieuw vraagstuk' not in page and '/beheer' not in page
    # Step 1o3 (D-5): before the first day a participant only reads, also with open_for_issues.
    event.open_for_issues = True
    _db.session.commit()
    _status, page = _get(_client(app, member), f'/{event.code}')
    assert 'Nieuw vraagstuk' not in page and 'Instellingen' not in page
    event.days[0].starts_at = datetime.utcnow() - timedelta(hours=1)
    event.days[0].ends_at = datetime.utcnow() + timedelta(hours=2)
    _db.session.commit()
    _status, page = _get(_client(app, member), f'/{event.code}')
    assert 'Nieuw vraagstuk' in page and 'Instellingen' not in page


def test_unknown_code_and_a_lower_case_code(app, make_user, on):
    status, page = _get(_client(app), '/AAAAAAAA')
    assert status == 404 and 'Deze link werkt niet meer. Vraag de organisator om de nieuwe link.' in page
    assert 'href="/gesprekken"' in page
    assert _get(_client(app), '/kort')[0] == 404
    event = _event(make_user())
    resp = _req(_client(app), 'GET', f'/{event.code.lower()}')
    assert resp.status_code == 301 and resp.location.endswith(f'/{event.code}')   # step 1i: permanently


def test_making_an_event_leads_to_its_page(app, make_user, on):
    from tests.test_events_manage import _form
    data = _form()
    resp = _req(_client(app, make_user(organise=True)), 'POST', '/events/nieuw', data=data)
    event = Event.query.filter_by(name=data['name']).one()
    assert resp.location.endswith(f'/{event.code}')


def test_an_archived_event_has_no_buttons(app, make_user, on):
    organiser = make_user()
    event = _event(organiser)
    event.archived_at = datetime.utcnow()
    _db.session.commit()
    _status, page = _get(_client(app, organiser), f'/{event.code}')
    # Step 1o6 (T13): small after the organiser, no box.
    assert '<span aria-hidden="true">·</span> <span class="gu-cockpit__state">Gearchiveerd</span></p>' in page
    assert 'Dit event is gearchiveerd' not in page and 'gu-archived' not in page
    assert 'organiserStrip' not in page and 'Nieuw vraagstuk' not in page and '/beheer' not in page


# ── The QR code ──────────────────────────────────────────────────────────

def test_qr_codes_only_for_whoever_manages(app, make_user, on):
    organiser, member = make_user(), make_user()
    event = _event(organiser)
    client = _client(app, organiser)
    svg = _req(client, 'GET', f'/events/{event.code}/qr.svg')
    assert svg.status_code == 200 and svg.mimetype == 'image/svg+xml' and b'<svg' in svg.data
    assert 'private' in svg.headers['Cache-Control']
    png = _req(client, 'GET', f'/events/{event.code}/qr.png')
    assert png.status_code == 200 and png.mimetype == 'image/png' and png.data.startswith(b'\x89PNG')
    for other in (_client(app, member), _client(app)):
        assert _req(other, 'GET', f'/events/{event.code}/qr.svg').status_code == 403
        assert _req(other, 'GET', f'/events/{event.code}/qr.png').status_code == 403


def test_the_qr_code_holds_the_link_and_is_made_here(app, make_user, on, monkeypatch):
    import segno
    made = []
    real = segno.make
    monkeypatch.setattr(segno, 'make', lambda content, **kw: (made.append(content), real(content, **kw))[1])
    organiser = make_user()
    event = _event(organiser)
    _req(_client(app, organiser), 'GET', f'/events/{event.code}/qr.png')
    assert made == [f'http://localhost/{event.code}']


# ── A new link ───────────────────────────────────────────────────────────

def test_a_new_link_makes_the_old_one_stop(app, make_user, on):
    organiser, member = make_user(), make_user()
    event = _event(organiser)
    issue = _issue_in(event, organiser)
    old = event.code
    client = _client(app, organiser)
    _status, page = _get(client, f'/events/{old}/nieuwe-link')
    assert 'De oude link en QR-code werken dan niet meer. Ook geprinte QR-codes niet.' in page
    assert 'Nieuwe link maken' in page and 'Annuleren' in page
    assert _req(_client(app, member), 'POST', f'/events/{old}/nieuwe-link').status_code == 403
    resp = _req(client, 'POST', f'/events/{old}/nieuwe-link')
    _db.session.expire_all()
    new = _db.session.get(Event, event.id).code
    # Step 1r (R1): back to the manage page, where the new link is under Invite.
    assert new != old and resp.status_code == 303 and resp.location.endswith(f'/events/{new}/beheer')
    status, page = _get(_client(app), f'/{old}')
    assert status == 404 and 'Deze link werkt niet meer' in page
    assert ModerationAction.query.filter_by(action='event_new_link', target_id=event.id, issue_id=issue.id).count() == 1


# ── Access to the issues of an event that is not shared (K2b) ────────────

def _routes(issue, proposal):
    base = f'/vraagstuk/{issue.id}'
    return [('GET', base), ('GET', base + '?vergroot=voorstellen'), ('GET', base + '/voorstellen'),
            ('GET', base + '/feiten'), ('GET', f'{base}/voorstel/{proposal.id}'),
            ('GET', base + '/voorstellen/nieuw'), ('POST', f'{base}/voorstel/{proposal.id}/steunen'),
            ('POST', base + '/volgen'), ('GET', f'/forum/{issue.thread_id}'),
            ('POST', f'/forum/{issue.thread_id}/feiten')]


def test_access_per_route(app, make_user, on):
    organiser, member, follower = make_user(), make_user(), make_user()
    event = _event(organiser)
    issue = _issue_in(event, organiser)
    proposal = IssueProposal(issue_id=issue.id, statement=f'S{_uid()}', created_by_id=organiser.id)
    _db.session.add(proposal)
    _db.session.add(IssueFollow(issue_id=issue.id, user_id=follower.id))
    _db.session.commit()
    message = 'Dit vraagstuk hoort bij een event. Open de link van het event om mee te doen.'
    for method, path in _routes(issue, proposal):
        for client in (_client(app), _client(app, member)):
            resp = _req(client, method, path)
            if resp.status_code == 302:   # a route behind login, for a visitor: the login page first
                assert '/login' in resp.location and client is not None
                continue
            assert resp.status_code == 404, (method, path, resp.status_code)
            assert message in html.unescape(resp.get_data(as_text=True)), (method, path)
        resp = _req(_client(app, member), method, path)
        assert resp.status_code == 404, (method, path, resp.status_code)
    # The JSON route of a post in the conversation too.
    op = issues.opening_post(issue)
    assert _req(_client(app, member), 'POST', f'/forum/translate/{op.id}').status_code == 404
    # With the link opened in this session, as a participant, a follower, the organiser, a moderator.
    visitor = _client(app)
    _req(visitor, 'GET', f'/{event.code}')
    allowed = [visitor, _client(app, follower), _client(app, organiser), _client(app, make_user('moderator'))]
    for client in allowed:
        status, page = _get(client, f'/vraagstuk/{issue.id}')
        assert status == 200 and message not in page
        assert '<meta name="robots" content="noindex">' in page
    # Shared: open for everyone, no noindex.
    events.share(event, organiser)
    _db.session.commit()
    status, page = _get(_client(app), f'/vraagstuk/{issue.id}')
    assert status == 200 and '<meta name="robots" content="noindex">' not in page


def test_with_events_off_nothing_is_closed(app, make_user):
    organiser = make_user()
    event = _event(organiser)
    issue = _issue_in(event, organiser)
    status, page = _get(_client(app), f'/vraagstuk/{issue.id}')
    assert status == 200 and 'noindex' not in page
    assert _get(_client(app), f'/{event.code}')[0] == 404
    assert issue.title in _get(_client(app), '/gesprekken')[1]


def test_access_keeps_at_most_fifty_events(app, on):
    # Step 1j (K20): the cookie instead of the session, at most 50, the newest last.
    made = [type('E', (), {'id': n})() for n in range(1, 61)]
    with app.test_request_context():
        for event in made:
            events.grant(event)
        assert events.remembered_ids() == list(range(11, 61))
        events.grant(made[20])
        ids = events.remembered_ids()
        assert ids[-1] == 21 and len(ids) == 50
        assert events.unpack(events.pack(ids)) == ids
        assert events.unpack('forged.value') == []


def test_the_conversations_of_unshared_events_are_not_in_the_forum_list(app, make_user, on):
    organiser = make_user()
    event = _event(organiser)
    issue = _issue_in(event, organiser)
    assert f'/forum/{issue.thread_id}"' not in _get(_client(app), '/forum')[1]
    events.share(event, organiser)
    _db.session.commit()
    assert events.hidden_thread_ids().isdisjoint({issue.thread_id})


# ── Sharing (K10) ────────────────────────────────────────────────────────

def test_the_share_card_only_after_the_last_day_and_only_for_the_organiser(app, make_user, on):
    organiser, moderator = make_user(), make_user('moderator')
    future = _event(organiser)
    assert 'Vraagstukken publiek maken?' not in _get(_client(app, organiser), f'/events/{future.code}/beheer')[1]
    event = _past_event(organiser)
    issue = _issue_in(event, organiser)
    # Step 1r (A2a): the card is at the top of the manage page, no longer on the event page.
    assert 'Vraagstukken publiek maken?' not in _get(_client(app, organiser), f'/{event.code}')[1]
    _status, page = _get(_client(app, organiser), f'/events/{event.code}/beheer')
    assert '>Vraagstukken publiek maken?</h2>' in page and 'Iedereen kan ze dan lezen in Denk mee.' in page
    assert ('Eén vraagstuk is nog niet afgerond (Voorstellen maken). Na het publiek maken kan iedereen daar '
            'meedoen.') in page
    assert '>Publiek maken</button>' in page and 'Nu niet' in page
    assert 'Je kunt dit later nog doen via Instellingen.' not in page and 'Met Nu niet' not in page
    assert 'Vraagstukken publiek maken?' not in _get(_client(app, moderator), f'/events/{event.code}/beheer')[1]
    assert _req(_client(app, moderator), 'POST', f'/events/{event.code}/delen', data={'action': 'share'}).status_code == 403
    issue.phase = 'vervolg'
    _db.session.commit()
    _status, page = _get(_client(app, organiser), f'/events/{event.code}/beheer')
    assert 'nog niet afgerond' not in page


def test_two_unfinished_issues_in_the_plural(app, make_user, on):
    organiser = make_user()
    event = _past_event(organiser)
    _issue_in(event, organiser)
    second = _issue_in(event, organiser)
    second.phase = 'stemmen'
    _db.session.commit()
    page = _get(_client(app, organiser), f'/events/{event.code}/beheer')[1]
    assert '2 vraagstukken zijn nog niet afgerond (Voorstellen maken, Stemmen). Na het publiek maken' in page


def test_share_not_now_and_undo(app, make_user, on):
    organiser = make_user()
    event = _past_event(organiser)
    first, second = _issue_in(event, organiser), _issue_in(event, organiser)
    client = _client(app, organiser)
    # Step 1o3 (D-4): not in Have your say before making them public, also not for the organiser.
    assert first.title not in _get(_client(app), '/gesprekken')[1]
    assert first.title not in _get(client, '/gesprekken')[1]
    # Not now: the card goes, the event stays unshared.
    _req(client, 'POST', f'/events/{event.code}/delen', data={'action': 'later'})
    _db.session.expire_all()
    assert _db.session.get(Event, event.id).share_dismissed_at is not None
    assert 'Vraagstukken publiek maken?' not in _get(client, f'/events/{event.code}/beheer')[1]
    # Share from the settings.
    settings = _get(client, f'/events/{event.code}/instellingen')[1]
    assert '>Publiek maken</button>' in settings and 'form="shareForm"' in settings
    shared_before = ModerationAction.query.filter_by(action='share_event').count()
    resp = _req(client, 'POST', f'/events/{event.code}/delen', data={'action': 'share', 'back': 'settings'})
    assert resp.status_code == 303 and resp.location.endswith('/instellingen')
    assert 'De vraagstukken zijn nu publiek toegankelijk.' not in _get(client, resp.location)[1]   # 1o3 (R1): no message
    _db.session.expire_all()
    event = _db.session.get(Event, event.id)
    assert event.shared_at is not None and event.shared_by_id == organiser.id
    rows = ModerationAction.query.filter_by(action='share_event').order_by(ModerationAction.id).all()[shared_before:]
    assert sorted(r.issue_id for r in rows) == sorted([first.id, second.id])
    assert {r.target_id for r in rows} == {event.id}
    overview = _get(_client(app), '/gesprekken')[1]
    assert first.title in overview and second.title in overview
    page = _get(client, f'/{event.code}')[1]
    assert 'Na afloop kies je' not in page and '<meta name="robots"' not in page
    page = _get(client, f'/events/{event.code}/beheer')[1]   # step 1r: the hint under the link, under Invite
    assert 'De vraagstukken van dit event zijn publiek toegankelijk in het Global Union forum.' in page
    settings = _get(client, f'/events/{event.code}/instellingen')[1]
    assert '>Niet meer publiek</button>' in settings
    assert 'De vraagstukken van dit event zijn publiek toegankelijk in het Global Union forum.' in settings
    # Undo: only the organiser.
    moderator = make_user('moderator')
    assert _req(_client(app, moderator), 'POST', f'/events/{event.code}/delen', data={'action': 'unshare'}).status_code == 403
    resp = _req(client, 'POST', f'/events/{event.code}/delen', data={'action': 'unshare'})
    assert 'Het event is weer alleen zichtbaar voor de deelnemers.' not in _get(client, resp.location)[1]
    _db.session.expire_all()
    assert _db.session.get(Event, event.id).shared_at is None
    assert ModerationAction.query.filter_by(action='unshare_event', issue_id=first.id).count() >= 1
    assert first.title not in _get(_client(app), '/gesprekken')[1]


# ── Have your say ────────────────────────────────────────────────────────

def test_listed_filter(app, make_user, on):
    organiser = make_user()
    event = _event(organiser)
    issue = _issue_in(event, organiser)
    online = issues.create({'title': f'Online {_uid()}', 'intro': 'Uitleg.', 'kind': 'online'}, organiser, lang='nl')
    _db.session.commit()

    def listed():
        return {i.id for i in events.listed_filter(Issue.query).all()}
    assert online.id in listed() and issue.id not in listed()
    events.share(event, organiser)
    _db.session.commit()
    assert issue.id in listed()
    event.archived_at = datetime.utcnow()
    _db.session.commit()
    assert issue.id not in listed()


def test_have_your_say_labels_and_filters(app, make_user, on):
    organiser = make_user()
    event = _event(organiser)
    issue = _issue_in(event, organiser)
    online = issues.create({'title': f'Online {_uid()}', 'intro': 'Uitleg.', 'kind': 'online'}, organiser, lang='nl')
    events.share(event, organiser)
    _db.session.commit()
    page = _get(_client(app), '/gesprekken')[1]
    nav = page.split('aria-label="Vraagstukken filteren"')[1].split('</nav>')[0]
    assert [re.sub(r'\s+', ' ', t).strip() for t in re.findall(r'>([^<]+)</a>', nav)] == \
        ['Alle', 'Voor iedereen', 'Van events', 'Lopend', 'Afgerond']
    # Step 1q (C): the kind after the maker, under the title.
    row = page.split(online.title)[1].split('</li>')[0]
    assert 'Voor iedereen' in row and '>Online' not in row
    row = page.split(issue.title)[1].split('</li>')[0]
    assert f'<a href="/{event.code}" class="gu-issue-kind__event">' in row
    assert event.name in row.split('gu-issue-kind__event')[1].split('</a>')[0]
    # Step 1o6 (T12): the globe after the time, not the zone in words. Step 1q (C): the line after the
    # maker is not inside a link, so the globe is a button.
    assert '15 jan 2027 19:00 <span class="gu-tz"' in row and 'title="Tijd in Amsterdam"' in row
    assert 'gu-tz--static' not in row and ', Forum, Groningen' in row
    assert '(tijd in Amsterdam)' not in row
    # No link inside a link: the row is no anchor, the title is its own link.
    assert '<a class="gu-threadlist__link' not in row
    assert f'href="/vraagstuk/{issue.id}"' in page.split(issue.title)[0].rsplit('<li', 1)[1]
    assert issue.title in _get(_client(app), '/gesprekken?filter=event')[1]
    assert issue.title not in _get(_client(app), '/gesprekken?filter=online')[1]
    assert online.title in _get(_client(app), '/gesprekken?filter=online')[1]


def test_have_your_say_with_events_off_is_unchanged(app, make_user):
    page = _get(_client(app), '/gesprekken')[1]
    assert 'Voor iedereen' not in page and 'Heb je een eventcode?' not in page and 'Jouw events' not in page


def test_your_events(app, make_user, on):
    """Step 1o3 (E-3, K24): the list on /events: the events you organise or take part in, no heading, per row
    the date with the time zone icon, the name, the place, the pill, the state and the number of issues."""
    organiser, member, stranger = make_user(), make_user(), make_user()
    own = _event(organiser, name=f'Eigen {_uid()}')
    other = _event(stranger, name=f'Ander {_uid()}', event_day=_day(20))
    followed = _event(stranger, name=f'Gevolgd {_uid()}')
    _issue_in(own, organiser)
    _issue_in(other, stranger)
    issue = _issue_in(followed, stranger)
    _db.session.add(IssueFollow(issue_id=issue.id, user_id=member.id))
    _db.session.commit()
    page = _get(_client(app, organiser), '/events')[1]
    rows = page.split('<ul class="gu-yourevents__list"')[1].split('</ul>')[0]
    row = rows.split(own.name, 1)[1].split('</li>')[0]
    assert '15 jan 2027, 19:00 tot 22:00' in rows.split(own.name)[0] and 'Forum, Groningen' in row
    assert 'Organisator' in row and 'Gepland' in row and '1 vraagstuk' in row and 'Naar het event' in row
    # Step 1r (A4): the pencil opens the manage page.
    assert f'href="/events/{own.code}/beheer"' in row and f'aria-label="Beheer van {own.name}" title="Beheer"' in row
    assert 'Niet meer meedoen' not in row           # the organiser cannot stop
    assert 'Jouw events</h2>' not in page and 'Zelf een event organiseren?' not in page
    # A member: only the event opened by link; following an issue is no participation.
    client = _client(app, member)
    _req(client, 'GET', f'/{other.code}')
    page = _get(client, '/events')[1]
    rows = page.split('<ul class="gu-yourevents__list"')[1].split('</ul>')[0]
    assert other.name in rows and followed.name not in rows and own.name not in rows
    row = rows.split(other.name, 1)[1].split('</li>')[0]
    assert 'Organisator' not in row and 'Instellingen van' not in row
    assert f'aria-label="Niet meer meedoen aan {other.name}" title="Niet meer meedoen"' in row
    assert f'Niet meer meedoen aan {other.name}?' in row and 'hidden data-stop-confirm' in row
    # A visitor: the code field, no list of their own.
    page = _get(_client(app), '/events')[1]
    assert 'gu-yourevents__list' not in page and '<label for="evCode" class="gu-events__codelabel">Eventcode</label>' in page
    assert 'placeholder="K7M2QXPA"' in page and 'Naar het event' in page
    assert 'Hoofdletters en spaties maken niet uit.' not in page


def test_the_state_of_an_event(app, make_user, on):
    user = make_user()
    planned = _event(user, event_day=_day(5))
    assert events.state(planned) == 'planned'
    over = _past_event(user)
    assert events.state(over) == 'finished'
    over.days[0].ends_at = datetime.utcnow() + timedelta(hours=1)
    assert events.state(over) == 'running'
    no_days = _event(user)
    no_days.days = []
    issue = _issue_in(no_days, user)
    assert events.state(no_days) == 'running'
    issue.phase = 'vervolg'
    assert events.state(no_days) == 'finished'
    _db.session.rollback()


def test_the_event_code_field(app, make_user, on):
    event = _event(make_user())
    code = event.code
    client = _client(app)
    resp = _req(client, 'GET', f'/events?code= {code[:4].lower()}-{code[4:].lower()} ')
    assert resp.status_code == 302 and resp.location.endswith(f'/{code}')
    resp = _req(client, 'GET', '/events?code=ZZZZ2222')
    assert resp.status_code == 302 and resp.location.endswith('/events#eventcode')   # step 1g: the page Events
    page = _get(client, '/events')[1]
    assert 'Deze eventcode kennen we niet. Controleer de code of vraag de organisator.' in page


def test_the_event_code_field_has_a_rate_limit(app, on):
    client = _client(app)
    answers = [_req(client, 'GET', '/events?code=ZZZZ2222') for _ in range(11)]
    assert all(r.location.endswith('/events#eventcode') for r in answers[:10])
    # The eleventh: the limiter's message, back to the page Events (which itself has no limit).
    assert answers[10].status_code == 302 and answers[10].location.endswith('/events')
    assert 'Te veel pogingen' in _get(client, '/events')[1]


# ── A fixed number of queries ────────────────────────────────────────────

def _queries(client, path):
    _db.session.commit()
    _db.session.expire_all()
    _db.session.remove()
    with _count_queries() as statements:
        resp = _req(client, 'GET', path)
    assert resp.status_code == 200
    return len(statements)


def test_the_event_page_has_a_fixed_number_of_queries(app, make_user, on):
    from app.models import User
    uid = make_user().id
    counts = []
    for size in (1, 6):
        organiser = _db.session.get(User, uid)
        event = _event(organiser)
        for _ in range(size):
            issue = _issue_in(event, organiser)
            _db.session.add(IssueProposal(issue_id=issue.id, statement=f'S{_uid()}', created_by_id=make_user().id))
        _db.session.commit()
        counts.append(_queries(_client(app, organiser), f'/{event.code}'))
    assert counts[0] == counts[1], counts


def test_have_your_say_has_a_fixed_number_of_queries(app, make_user, on):
    from app.models import User
    uid = make_user().id
    counts = []
    for size in (1, 6):
        organiser = _db.session.get(User, uid)
        event = _event(organiser)
        for _ in range(size):
            issue = _issue_in(event, organiser)
            _db.session.add(IssueProposal(issue_id=issue.id, statement=f'S{_uid()}', created_by_id=make_user().id))
        events.share(event, organiser)
        _db.session.commit()
        counts.append(_queries(_client(app, organiser), '/gesprekken'))
    assert counts[0] == counts[1], counts


def test_participant_counts_match_participants(app, make_user, on):
    organiser, other = make_user(), make_user()
    event = _event(organiser)
    a, b = _issue_in(event, organiser), _issue_in(event, other)
    _db.session.add(IssueProposal(issue_id=a.id, statement=f'S{_uid()}', created_by_id=other.id))
    _db.session.commit()
    counts = issue_lifecycle.participant_counts([a, b])
    assert counts == {a.id: len(issue_lifecycle.participants(a)), b.id: len(issue_lifecycle.participants(b))}
    assert counts[a.id] == 2
