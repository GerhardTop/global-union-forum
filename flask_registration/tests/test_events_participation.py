"""
Events step 1j (K20, K18) and step 1o3 (docs/events.md K24): the events
opened via their link or code remembered for 90 days in a signed, functional
cookie (also the access of K2b); taking part in an event (opening its page
with an account, also after logging in; the organiser always; "Stop taking
part"), the notifications to the participants, the menu item Event or
Events, Have your say without the issues of an event that is not public,
read only before the first day, anonymising, and the light blue block
"Take part". With EVENTS off nothing.

Shared conftest app (CSRF off); every test makes its own data with unique
texts. make_user removes the users with their issues and events.
"""
import html
import os
from datetime import datetime, timedelta

import pytest

from app import db as _db, events, notifications, users
from app.models import EventFollow, EventParticipant, Notification, User
from tests.test_delete_issue import _clean_session  # noqa: F401  (autouse fixture)
from tests.test_events_invite import _text
from tests.test_events_manage import _event, _issue_in, _uid
from tests.test_issue_polish import _client, _req, make_user  # noqa: F401  (fixture)
from tests.test_proposal_queries import _count_queries


@pytest.fixture
def on(app, monkeypatch):
    monkeypatch.setitem(app.config, 'EVENTS', True)


def _get(client, path):
    resp = _req(client, 'GET', path)
    return resp.status_code, html.unescape(resp.get_data(as_text=True))


def _with_cookie(app, user, value):
    """A new client (a new session) with only the cookie guf_events."""
    client = _client(app, user)
    client.set_cookie('guf_events', value)
    return client


# ── Remembering (K20) ────────────────────────────────────────────────────

def test_the_cookie_remembers_the_event_also_in_a_new_session(app, make_user, on):
    organiser, member = make_user(organise=True), make_user()
    event = _event(organiser)
    issue = _issue_in(event, organiser)
    # Without the link: no access to the issue (K2b), not in Your events.
    status, page = _get(_client(app, member), f'/vraagstuk/{issue.id}')
    assert status == 404 and 'Dit vraagstuk hoort bij een event' in page
    first = _client(app, member)
    resp = _req(first, 'GET', f'/{event.code}')
    header = next(h for h in resp.headers.getlist('Set-Cookie') if h.startswith('guf_events='))
    assert 'HttpOnly' in header and 'SameSite=Lax' in header and f'Max-Age={90 * 86400}' in header
    value = first.get_cookie('guf_events').value
    with first.session_transaction() as sess:
        assert 'event_access' not in sess
    again = _with_cookie(app, member, value)
    assert _get(again, f'/vraagstuk/{issue.id}')[0] == 200
    assert event.name in _get(again, '/events')[1]
    # A forged cookie gives nothing.
    forged = _with_cookie(app, make_user(), value[:-3] + 'abc')   # someone who does not take part
    assert _get(forged, f'/vraagstuk/{issue.id}')[0] == 404


def test_the_cookie_takes_over_the_old_session_key(app, make_user, on):
    organiser = make_user(organise=True)
    event = _event(organiser)
    issue = _issue_in(event, organiser)
    client = _client(app)
    with client.session_transaction() as sess:
        sess['event_access'] = [event.id]
    assert _get(client, f'/vraagstuk/{issue.id}')[0] == 200


def test_at_most_fifty_events_the_newest_last(app, on):
    with app.test_request_context():
        ids = list(range(1, 80))
        assert events.unpack(events.pack(ids)) == ids[-50:]


# ── Taking part (K24) ────────────────────────────────────────────────────

def _joined(event, user):
    _db.session.expire_all()
    return EventParticipant.query.filter_by(event_id=event.id, user_id=user.id).count() == 1


def _running(event):
    event.days[0].starts_at = datetime.utcnow() - timedelta(hours=1)
    event.days[0].ends_at = datetime.utcnow() + timedelta(hours=2)
    _db.session.commit()


def test_opening_the_page_with_an_account_is_taking_part(app, make_user, on):
    organiser, member = make_user(organise=True), make_user()
    event = _event(organiser)
    assert not events.is_participant(event, member) and events.is_participant(event, organiser)
    _get(_client(app, member), f'/{event.code}')
    assert _joined(event, member)
    _get(_client(app, member), f'/{event.code}')            # once
    assert EventParticipant.query.filter_by(event_id=event.id, user_id=member.id).count() == 1
    # Also via the field for the code on /events (it leads to the page).
    other = make_user()
    client = _client(app, other)
    resp = _req(client, 'GET', '/events?code=' + event.code.lower())
    _req(client, 'GET', resp.location)
    assert _joined(event, other)
    # The organiser has no row and needs none; a visitor without an account reads only.
    assert not _joined(event, organiser)
    _get(_client(app), f'/{event.code}')
    # No "Follow this event" any more.
    page = _get(_client(app, member), f'/{event.code}')[1]
    assert 'Volg dit event' not in page and 'Je volgt dit event' not in page and 'volgen' not in page


def test_the_cookie_becomes_participation_at_login(app, make_user, on):
    organiser, member = make_user(organise=True), make_user()
    event = _event(organiser)
    client = _client(app)
    _req(client, 'GET', f'/{event.code}')
    resp = _req(client, 'POST', f'/login?next=/{event.code}', data={'email': member.email, 'password': 'Sterk1!ww'})
    assert resp.status_code == 302
    assert _joined(event, member)


def test_stop_taking_part_and_join_again(app, make_user, on):
    organiser, member = make_user(organise=True), make_user()
    event = _event(organiser, name=f'Avond {_uid()}')
    client = _client(app, member)
    _req(client, 'GET', f'/{event.code}')
    # Without JavaScript: the small confirmation page with the same question.
    status, page = _get(client, f'/events/{event.code}/niet-meer-meedoen')
    assert status == 200 and f'<h1 class="gu-forum__title">Niet meer meedoen aan {event.name}?</h1>' in page
    assert '<a href="/events" class="gu-back__link" title="Events">' in page
    assert '<a href="/events" class="gu-btn gu-btn--ghost">Annuleren</a>' in page
    assert '<button type="submit" class="gu-btn gu-btn--primary">Niet meer meedoen</button>' in page
    resp = _req(client, 'POST', f'/events/{event.code}/niet-meer-meedoen')
    assert resp.status_code == 303 and resp.location.endswith('/events')
    assert not _joined(event, member)
    page = _get(client, '/events')[1]
    assert event.name not in page and 'gu-flash' not in page          # R1: no message
    # Opening the link again: taking part again.
    _req(client, 'GET', f'/{event.code}')
    assert _joined(event, member)
    # The organiser cannot stop; a visitor is sent to log in.
    assert _req(_client(app, organiser), 'POST', f'/events/{event.code}/niet-meer-meedoen').status_code == 403
    assert _req(_client(app, organiser), 'GET', f'/events/{event.code}/niet-meer-meedoen').status_code == 403
    assert _req(_client(app), 'POST', f'/events/{event.code}/niet-meer-meedoen').status_code == 302


def test_follows_become_participations(app, make_user, on):
    organiser, member = make_user(organise=True), make_user()
    event = _event(organiser)
    _db.session.add(EventFollow(event_id=event.id, user_id=member.id))
    _db.session.commit()
    assert events.migrate_participants() >= 1 and _joined(event, member)
    assert events.migrate_participants() == 0      # idempotent


def _rows(user):
    return Notification.query.filter(Notification.user_id == user.id,
                                     Notification.event_key.like('event:%')).all()


def test_notifications_for_a_new_issue_and_the_next_phase(app, make_user, on):
    organiser, participant, other = make_user(organise=True), make_user(), make_user()
    event = _event(organiser, open_for_issues='1')
    _running(event)
    events.join(event, participant)
    _db.session.commit()
    issue = _issue_in(event, organiser)
    rows = _rows(participant)
    assert len(rows) == 1 and rows[0].issue_id == issue.id and rows[0].category == 'event' and _rows(other) == []
    text, url = notifications.notification_line(rows[0], 'nl')
    assert text == f'Een nieuw vraagstuk bij het event ‘{event.name}’: ‘{issue.title}’.'
    assert url.endswith(f'/vraagstuk/{issue.id}')
    # Not to whoever added it; the organiser takes part and hears of an issue of a participant.
    _issue_in(event, participant)
    assert len(_rows(participant)) == 1 and len(_rows(organiser)) == 1
    _req(_client(app, organiser), 'POST', f'/events/{event.code}/volgende-fase')
    phase_rows = [n for n in _rows(participant) if ':phase:' in n.event_key]
    assert len(phase_rows) == 1 and len([n for n in _rows(organiser) if ':phase:' in n.event_key]) == 0
    text, url = notifications.notification_line(phase_rows[0], 'en')
    assert text == f'All issues of the event ‘{event.name}’ have moved to a new phase: ‘Adjust the proposals’.'
    assert url.endswith(f'/{event.code}')
    with app.test_request_context():
        subject, _html = notifications.email_for(_db.session.get(User, participant.id), phase_rows[0])
    assert subject == 'Nieuws over een event waaraan je meedoet'


def test_the_notifications_can_be_switched_off_in_the_profile(app, make_user, on, monkeypatch):
    member = make_user()
    page = _get(_client(app, member), '/profiel/meldingen')[1]
    assert 'Nieuws over een event waaraan je meedoet' in page and '<a href="/meldingen" class="gu-back__link"' in page
    assert notifications.DEFAULTS['event'] == (True, False)
    monkeypatch.setitem(app.config, 'EVENTS', False)
    assert 'Nieuws over een event waaraan je meedoet' not in _get(_client(app, member), '/profiel/meldingen')[1]


def test_anonymising_removes_the_participations(app, make_user, on):
    organiser, member, moderator = make_user(organise=True), make_user(), make_user('moderator')
    event = _event(organiser)
    events.join(event, member)
    _db.session.add(EventFollow(event_id=event.id, user_id=member.id))
    _db.session.commit()
    users.anonymise(_db.session.get(User, member.id), _db.session.get(User, moderator.id), 'test')
    _db.session.commit()
    assert EventParticipant.query.filter_by(user_id=member.id).count() == 0
    assert EventFollow.query.filter_by(user_id=member.id).count() == 0


def test_the_privacy_statement_names_the_cookie_and_taking_part(app, on):
    page = _get(_client(app), '/privacy')[1]
    assert '<code>guf_events</code>' in page and 'dat je meedoet aan het event' in page
    assert 'Volg dit event' not in page and '21 december 2026' in page   # sessions (step 1r before)


# ── Read only before the first day (D-5) ─────────────────────────────────

def test_before_the_first_day_a_participant_only_reads(app, make_user, on):
    organiser, member, moderator = make_user(organise=True), make_user(), make_user('moderator')
    event = _event(organiser, open_for_issues='1')
    client = _client(app, member)
    page = _get(client, f'/{event.code}')[1]
    assert 'Meedoen kan vanaf het begin van het event.' in page and 'Nieuw vraagstuk' not in page
    assert _req(client, 'GET', f'/gesprekken/nieuw?event={event.code}').status_code == 404
    title = f'Vraag {_uid()}'
    _req(client, 'POST', f'/gesprekken/nieuw?event={event.code}', data={'title': title, 'intro': 'Uitleg.'})
    from app.models import Issue
    assert Issue.query.filter_by(title=title).count() == 0
    # The organiser and a moderator prepare the issues.
    for user in (organiser, moderator):
        assert 'Nieuw vraagstuk' in _get(_client(app, user), f'/{event.code}')[1]
        assert _req(_client(app, user), 'GET', f'/gesprekken/nieuw?event={event.code}').status_code == 200
    _running(event)
    assert 'Nieuw vraagstuk' in _get(client, f'/{event.code}')[1]


# ── The menu item (D-3) ──────────────────────────────────────────────────

def _nav(page):
    return page.split('id="siteNav"')[1].split('</nav>')[0]


def test_the_menu_item_event_events_or_none(app, make_user, on):
    organiser, member = make_user(organise=True), make_user()
    # Nobody: no item; an organiser without events: "Events".
    assert '>Event<' not in _nav(_get(_client(app, member), '/faq')[1])
    assert '>Events<' not in _nav(_get(_client(app, member), '/faq')[1])
    assert '<a href="/events">Events</a>' in _nav(_get(_client(app, make_user(organise=True)), '/faq')[1])
    first = _event(organiser, name=f'Een {_uid()}')
    client = _client(app, member)
    _req(client, 'GET', f'/{first.code}')
    nav = _nav(_get(client, '/faq')[1])
    assert f'<a href="/{first.code}">Event</a>' in nav
    assert nav.index('Denk mee') < nav.index('>Event<') < nav.index('Manifest')
    # Active on the event page, its issue pages and /events; Have your say then not.
    nav = _nav(_get(client, f'/{first.code}')[1])
    assert f'<a href="/{first.code}" class="is-active">Event</a>' in nav
    issue = _issue_in(first, organiser)
    nav = _nav(_get(client, f'/vraagstuk/{issue.id}')[1])
    assert 'class="is-active">Event</a>' in nav and 'href="/gesprekken"\n       class="is-active"' not in nav
    # Two events: "Events" to /events.
    second = _event(organiser, name=f'Twee {_uid()}')
    _req(client, 'GET', f'/{second.code}')
    nav = _nav(_get(client, '/events')[1])
    assert '<a href="/events" class="is-active">Events</a>' in nav
    # An event long ago does not count.
    old = _event(make_user(organise=True), name=f'Oud {_uid()}')
    other = make_user()
    events.join(old, other)
    old.days[0].starts_at = datetime.utcnow() - timedelta(days=40, hours=3)
    old.days[0].ends_at = datetime.utcnow() - timedelta(days=40)
    _db.session.commit()
    nav = _nav(_get(_client(app, other), '/faq')[1])
    assert '>Event<' not in nav and '>Events<' not in nav
    # The profile menu keeps "Events".
    page = _get(_client(app, other), '/faq')[1]
    assert 'href="/events" class="gu-header__dropdown-item">Events</a>' in page


def test_have_your_say_always_goes_to_the_overview(app, make_user, on):
    organiser = make_user(organise=True)
    event = _event(organiser)
    issue = _issue_in(event, organiser)
    client = _client(app, organiser)
    for path in (f'/{event.code}', f'/vraagstuk/{issue.id}', '/faq'):
        nav = _nav(_get(client, path)[1])
        assert '<a href="/gesprekken"' in nav and f'href="/{event.code}"\n       ' not in nav


# ── Have your say without the issues of an event that is not public (D-4) ─

@pytest.mark.parametrize('who', ['organiser', 'participant', 'moderator', 'visitor'])
def test_have_your_say_lists_no_issue_of_an_event_that_is_not_public(app, make_user, on, who):
    organiser = make_user(organise=True)
    event = _event(organiser)
    issue = _issue_in(event, organiser)
    if who == 'organiser':
        client = _client(app, organiser)
    elif who == 'participant':
        client = _client(app, make_user())
        _req(client, 'GET', f'/{event.code}')
    elif who == 'moderator':
        client = _client(app, make_user('moderator'))
    else:
        client = _client(app)
        _req(client, 'GET', f'/{event.code}')
    page = _get(client, '/gesprekken')[1]
    assert issue.title not in page and 'Alleen voor deelnemers' not in page and 'gu-issuelist__private' not in page
    assert 'Events die niet publiek zijn' not in page
    events.share(event, organiser)
    _db.session.commit()
    assert issue.title in _get(client, '/gesprekken')[1]


def test_no_link_inside_a_link(app, make_user, on):
    import re
    organiser = make_user(organise=True)
    event = _event(organiser)
    issue = _issue_in(event, organiser)
    events.share(event, organiser)
    _db.session.commit()
    page = _get(_client(app, organiser), '/gesprekken')[1]
    row = page.split(issue.title)[0].rsplit('<li class="gu-threadlist__row">', 1)[1] + issue.title
    depth = 0
    for tag in re.findall(r'<(/?)a\b', row):
        depth += -1 if tag else 1
        assert depth in (0, 1), row


@pytest.mark.parametrize('lang, text', [('nl', 'Forum, Groningen en online'), ('en', 'Forum, Groningen and online'),
                                        ('de', 'Forum, Groningen und online'), ('es', 'Forum, Groningen y en línea'),
                                        ('fr', 'Forum, Groningen et en ligne')])
def test_and_online_without_a_comma(app, make_user, on, lang, text):
    organiser = make_user(organise=True)
    event = _event(organiser, format='hybrid')
    _issue_in(event, organiser)
    invitation = _text(app, event, lang)
    assert text in invitation and ', ' + text.split('Groningen ')[1] not in invitation
    client = _client(app, organiser, lang)
    for path in (f'/{event.code}', '/events'):
        page = _get(client, path)[1]
        assert text in page, (lang, path)
        assert 'Groningen, ' + text.split('Groningen ')[1] not in page, (lang, path)


def test_have_your_say_and_events_have_a_fixed_number_of_queries(app, make_user, on):
    counts = {}
    for n in (1, 5):
        organiser, reader = make_user(organise=True), make_user()
        for _ in range(n):
            event = _event(organiser)
            _issue_in(event, organiser)
            events.join(event, reader)
        _db.session.commit()
        uid = reader.id
        for path in ('/gesprekken', '/events', '/faq'):
            client = _client(app, _db.session.get(User, uid))
            _req(client, 'GET', path)
            _db.session.commit()
            _db.session.expunge_all()
            with _count_queries() as queries:
                _req(client, 'GET', path)
            counts[(path, n)] = len(queries)
    for path in ('/gesprekken', '/events', '/faq'):
        assert counts[(path, 1)] == counts[(path, 5)], counts


# ── The block of K18 ─────────────────────────────────────────────────────

def test_the_join_block_is_light_blue(app, make_user, on):
    event = _event(make_user(organise=True))
    page = _get(_client(app), f'/{event.code}')[1]
    assert '<section class="gu-eventpage__join"' in page and '>Doe mee</h2>' in page
    css_dir = os.path.join(app.root_path, 'static', 'css')
    with open(os.path.join(css_dir, 'colors_and_type.css'), encoding='utf-8') as f:
        tokens = f.read()
    assert '--gu-bg-invite:     #eaf2fb;' in tokens and '--gu-border-invite: #c5dcf4;' in tokens
    with open(os.path.join(css_dir, 'kit.css'), encoding='utf-8') as f:
        kit = f.read()
    rule = kit.split('.gu-eventpage__join {')[1].split('}')[0]
    assert 'border: 1px solid var(--gu-border-invite)' in rule and 'background: var(--gu-bg-invite)' in rule


# ── With EVENTS off ──────────────────────────────────────────────────────

def test_with_events_off_nothing_of_this(app, make_user):
    organiser, member = make_user(organise=True), make_user()
    event = _event(organiser)
    client = _client(app, member)
    assert _req(client, 'POST', f'/events/{event.code}/niet-meer-meedoen').status_code == 404
    resp = _req(client, 'GET', f'/{event.code}')
    assert resp.status_code == 404 and 'guf_events' not in ' '.join(resp.headers.getlist('Set-Cookie'))
    assert EventParticipant.query.filter_by(user_id=member.id).count() == 0
    nav = _nav(_get(_client(app, make_user(organise=True)), '/faq')[1])
    assert '>Events<' not in nav and '>Event<' not in nav
    page = _get(_client(app), '/privacy')[1]
    assert 'guf_events' not in page and 'meedoet aan het event' not in page
