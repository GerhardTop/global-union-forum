"""
Events step 1g (docs/events.md, K14, K15; docs/design/event-events.html):
the right "May organise events" (given by a moderator; the requests went in
step 1o3), the page Events (/events), the moderators' list of events, the ways to the page (the menu,
login and sign-up), back to the event after signing up, the page for an
unknown code, the FAQ question, the line under the result after sharing, and
anonymising. All only with EVENTS on; with it off nothing changes.

Shared conftest app (CSRF off); every test makes its own data with unique
texts. make_user removes the users with their events.
"""
import html
from datetime import datetime

import pytest

from app import db as _db, events, notifications
from app.models import ModerationAction, User
from tests.test_delete_issue import _clean_session  # noqa: F401  (autouse fixture)
from tests.test_events_manage import _event, _form, _issue_in, _uid
from tests.test_events_page import _queries
from tests.test_issue_polish import _client, _req, make_user  # noqa: F401  (fixture)


@pytest.fixture
def on(app, monkeypatch):
    monkeypatch.setitem(app.config, 'EVENTS', True)


def _get(client, path, status=200):
    resp = _req(client, 'GET', path)
    assert resp.status_code == status, (path, resp.status_code)
    return html.unescape(resp.get_data(as_text=True))


# ── Who may make an event ────────────────────────────────────────────────

def test_can_create(app, db, make_user):
    member, organiser = make_user(), make_user(organise=True)
    moderator, admin = make_user('moderator'), make_user(admin=True)
    assert events.can_create(member) is False and not hasattr(events, 'can_request')
    assert events.can_create(organiser) and events.can_create(moderator) and events.can_create(admin)
    # A voter has no right either: the status gives it not (K14).
    assert events.can_create(make_user('voter')) is False
    # Without the conduct rules nobody, also not with the right.
    organiser.rules_accepted_at = None
    assert events.can_create(organiser) is False
    db.session.rollback()


def test_new_event_is_refused_without_the_right(app, make_user, on):
    member = make_user()
    client = _client(app, member)
    # Step 1j: a 404 instead of the redirect with a message (the button is not shown).
    assert _req(client, 'GET', '/events/nieuw').status_code == 404
    data = _form()
    _req(client, 'POST', '/events/nieuw', data=data)
    from app.models import Event
    assert Event.query.filter_by(name=data['name']).count() == 0
    assert _req(_client(app, make_user(organise=True)), 'GET', '/events/nieuw').status_code == 200


def test_an_existing_organiser_keeps_managing(app, make_user, on):
    """K14: who already has an event keeps managing it without the right."""
    member = make_user()
    event = _event(member)
    assert events.can_create(member) is False and events.can_manage(event, member)
    assert _req(_client(app, member), 'GET', f'/events/{event.code}/instellingen').status_code == 200


def test_participants_may_still_add_issues_to_an_open_event(app, make_user, on):
    from datetime import timedelta
    organiser, member = make_user(organise=True), make_user()
    event = _event(organiser, open_for_issues='1')
    # Step 1o3 (D-5): before the first day only whoever manages the event prepares issues.
    assert not events.can_add_issue(event, member) and events.can_add_issue(event, organiser)
    assert events.can_add_issue(event, make_user('moderator'))
    event.days[0].starts_at = datetime.utcnow() - timedelta(hours=1)
    event.days[0].ends_at = datetime.utcnow() + timedelta(hours=1)
    assert events.can_add_issue(event, member)
    _db.session.rollback()


# ── The page Events in its states ────────────────────────────────────────

def test_the_page_for_a_visitor(app, on):
    page = _get(_client(app), '/events')
    main = page.split('id="inhoud"')[1]
    assert '<h1 class="gu-forum__title">Events</h1>' in main
    assert '>Eventcode</label>' in main and 'Hoofdletters en spaties maken niet uit.' not in main
    assert 'autocapitalize="characters"' in main and 'spellcheck="false"' in main and 'autocomplete="off"' in main
    assert 'Naar het event' in main
    assert 'Jouw events' not in main and 'Zelf een event organiseren?' not in main and 'Nieuw event' not in main


def test_the_page_with_the_right(app, make_user, on):
    organiser = make_user(organise=True)
    event = _event(organiser, name=f'Avond {_uid()}')
    page = _get(_client(app, organiser), '/events')
    top = page.split('class="gu-forum__topbar"')[1].split('id="eventcode"')[0]
    assert 'href="/events/nieuw"' in top and 'gu-btn gu-btn--primary gu-forum__newbtn' in top and 'Nieuw event' in top
    assert 'Zelf een event organiseren?' not in page
    rows = page.split('<ul class="gu-yourevents__list"')[1].split('</ul>')[0]
    assert event.name in rows and 'Naar het event' in rows
    # The order of the artboard: title, code, the list.
    assert page.index('>Eventcode</label>') < page.index('gu-yourevents__list')
    # Step 1o3 (E-1): an organiser without events sees no list and no heading.
    page = _get(_client(app, make_user(organise=True)), '/events')
    assert 'gu-yourevents__list' not in page and 'Nieuw event' in page


# ── Deciding ─────────────────────────────────────────────────────────────

def test_give_and_take_away_on_the_user_page(app, make_user, on):
    moderator, member = make_user('moderator'), make_user()
    mod = _client(app, moderator)
    page = _get(mod, f'/moderator/gebruiker/{member.id}')
    card = page.split('id="organiseren"')[1].split('</section>')[0]
    assert 'Mag events organiseren: nee' in card and 'Recht geven' in card
    _req(mod, 'POST', f'/moderator/gebruiker/{member.id}/organiseren', data={'action': 'give'})
    _db.session.expire_all()
    assert _db.session.get(User, member.id).can_organise_events
    card = _get(mod, f'/moderator/gebruiker/{member.id}').split('id="organiseren"')[1].split('</section>')[0]
    assert 'Mag events organiseren: ja' in card and 'Recht intrekken' in card
    event = _event(_db.session.get(User, member.id))
    _req(mod, 'POST', f'/moderator/gebruiker/{member.id}/organiseren', data={'action': 'revoke'})
    _db.session.expire_all()
    user = _db.session.get(User, member.id)
    assert user.can_organise_events is False and events.can_manage(event, user)   # the event stays
    actions = [a.action for a in ModerationAction.query.filter_by(target_type='user', target_id=member.id)
               .order_by(ModerationAction.id)]
    assert actions == ['grant_organise', 'revoke_organise']
    # A moderator has the right anyway: no button.
    card = _get(mod, f'/moderator/gebruiker/{make_user("moderator").id}').split('id="organiseren"')[1].split('</section>')[0]
    assert 'Mag events organiseren: ja (als moderator)' in card and '<button' not in card


# ── The moderators' lists ────────────────────────────────────────────────

def test_the_lists_only_for_moderators_and_admins(app, make_user, on):
    member, voter = make_user(), make_user('voter')
    assert _req(_client(app, make_user('moderator')), 'GET', '/moderator/verzoeken').status_code == 404
    for path in ('/moderator/events',):
        assert _req(_client(app, member), 'GET', path).status_code == 403
        assert _req(_client(app, voter), 'GET', path).status_code == 403
        assert _req(_client(app), 'GET', path).status_code == 302
        assert _req(_client(app, make_user('moderator')), 'GET', path).status_code == 200
        assert _req(_client(app, make_user(admin=True)), 'GET', path).status_code == 200
    assert _req(_client(app, make_user('moderator')), 'POST', f'/moderator/gebruiker/{member.id}/organiseren',
                data={'action': 'give'}).status_code == 303
    assert _req(_client(app, voter), 'POST', f'/moderator/gebruiker/{member.id}/organiseren',
                data={'action': 'give'}).status_code == 403


def test_the_list_of_events(app, make_user, on):
    organiser = make_user(organise=True)
    shared = _event(organiser, name=f'Gedeeld {_uid()}')
    _issue_in(shared, organiser)
    events.share(shared, organiser)
    newer = _event(organiser, name=f'Nieuwer {_uid()}')
    _db.session.commit()
    page = _get(_client(app, make_user('moderator')), '/moderator/events')
    table = page.split('<table')[1].split('</table>')[0]
    assert '<caption>' in table and table.count('<th scope="col">') == 6
    assert table.index(newer.name) < table.index(shared.name)   # newest first
    row = table.split(shared.name)[1].split('</tr>')[0]
    assert f'href="/moderator/gebruiker/{organiser.id}"' in row and '<td>Ja</td>' in row and '<td>1</td>' in row
    assert f'href="/{shared.code}"' in table


def _as(app, uid):
    return _client(app, _db.session.get(User, uid))


def test_a_fixed_number_of_queries(app, make_user, on):
    """/moderator/events with one and with three more rows, and /events for an
    organiser with one and with three of their own events: the same number of queries."""
    moderator_id = make_user('moderator').id
    organiser_id = make_user(organise=True).id
    counts = {}
    for n in (1, 3):
        for _ in range(n):
            organiser = _db.session.get(User, organiser_id)
            _issue_in(_event(organiser), organiser)
        for name, uid, path in (('events', moderator_id, '/moderator/events'), ('page', organiser_id, '/events')):
            _queries(_as(app, uid), path)    # warm
            counts[(name, n)] = _queries(_as(app, uid), path)
    for name in ('events', 'page'):
        assert counts[(name, 1)] == counts[(name, 3)], counts


# ── Have your say, the menu, login and sign-up ───────────────────────────

def test_have_your_say_shows_only_issues(app, make_user, on):
    page = _get(_client(app, make_user(organise=True)), '/gesprekken')
    assert 'Jouw events' not in page and 'Heb je een eventcode?' not in page and 'Nieuw event' not in page
    assert 'Nieuw vraagstuk' in page


@pytest.mark.parametrize('switch', [True, False])
def test_the_menu_item_and_the_lines_only_with_events_on(app, make_user, monkeypatch, switch):
    monkeypatch.setitem(app.config, 'EVENTS', switch)
    page = _get(_client(app, make_user()), '/faq')
    menu = page.split('id="avatarDropdown"')[1].split('</div>')[0]
    assert ('href="/events" class="gu-header__dropdown-item">Events</a>' in menu) is switch
    if switch:
        assert menu.index('Profiel') < menu.index('>Events<') < menu.index('Uitloggen')
    for path in ('/login', '/aanmelden'):
        page = _get(_client(app), path)
        assert ('Ben je bij een event?' in page and 'Vul je eventcode in.' in page) is switch
        if switch:
            line = page.split('Ben je bij een event?')[1].split('</p>')[0]
            assert '<a href="/events">Vul je eventcode in.</a>' in line
            assert page.split('Ben je bij een event?')[0].rsplit('<p', 1)[1].startswith(' class="gu-auth__footer"')


def test_back_to_the_event_after_logging_in(app, make_user, on):
    organiser = make_user(organise=True)
    event = _event(organiser)
    issue = _issue_in(event, organiser)
    visitor = _client(app)
    for path in (f'/{event.code}', f'/vraagstuk/{issue.id}'):
        page = _get(visitor, path)
        assert f'href="/login?next={path}"' in page, path
    assert 'href="/login?next=' not in _get(_client(app), '/faq')
    member = make_user()
    client = _client(app)
    page = _get(client, f'/login?next=/{event.code}')
    assert f'href="/aanmelden?next=/{event.code}"' in page
    resp = _req(client, 'POST', f'/login?next=/{event.code}', data={'email': member.email, 'password': 'Sterk1!ww'})
    assert resp.status_code == 302 and resp.location.endswith(f'/{event.code}')
    # Only internal paths.
    client = _client(app)
    resp = _req(client, 'POST', '/login?next=https://example.org/x', data={'email': member.email, 'password': 'Sterk1!ww'})
    assert resp.location.endswith('/')


def test_back_to_the_event_after_confirming_and_choosing_a_username(app, db, make_user, on):
    from app.utils import _make_verify_token
    organiser = make_user(organise=True)
    event = _event(organiser)
    target = f'/{event.code}'
    # Signing up from the event: the path is kept and goes into the confirmation link.
    client = _client(app)
    _get(client, f'/aanmelden?next={target}')
    with client.session_transaction() as sess:
        assert sess['return_to'] == target
    member = make_user()
    member.verified = False
    db.session.commit()
    token = _make_verify_token(member.email, app.config['SECRET_KEY'])
    resp = _req(_client(app), 'GET', f'/verify/{token}?next={target}')     # another browser
    assert resp.status_code == 302 and resp.location.endswith(target)
    # Choosing a username (a new Google account) ends at the kept path too.
    chooser = make_user()
    chooser.username = f'user_{_uid()}'
    db.session.commit()
    client = _client(app, chooser)
    with client.session_transaction() as sess:
        sess['return_to'] = target
    resp = _req(client, 'POST', '/kies-gebruikersnaam', data={'username': f'k_{_uid()}'})
    assert resp.status_code == 302 and resp.location.endswith(target)


def test_nothing_is_kept_with_events_off(app, make_user):
    client = _client(app)
    _get(client, '/aanmelden?next=/ABCDEFGH')
    with client.session_transaction() as sess:
        assert 'return_to' not in sess


# ── Recovery, FAQ, the result line, privacy ──────────────────────────────

def test_an_unknown_code_shows_the_code_field(app, on):
    page = _get(_client(app), '/ZZZZ2222', status=404)
    assert 'Deze link werkt niet meer.' in page and '>Eventcode</label>' in page and 'href="/events"' in page
    assert 'id="evCode"' in page


def test_the_faq_question(app, monkeypatch, on):
    page = _get(_client(app), '/faq')
    assert 'Hoe organiseer ik een event?' in page
    assert 'Daarvoor heb je toestemming van een moderator nodig.' in page and '<a href="/events">Events</a>' in page
    assert 'verzoek' not in page.split('Hoe organiseer ik een event?')[1].split('</details>')[0]
    monkeypatch.setitem(app.config, 'EVENTS', False)
    assert 'Hoe organiseer ik een event?' not in _get(_client(app), '/faq')


def test_the_privacy_statement(app, monkeypatch, on):
    page = _get(_client(app), '/privacy')
    assert 'de toelichting die je bij je verzoek schrijft' in page and '17 december 2026' in page   # sessions (step 1r before)
    assert 'dat je meedoet aan het event' in page and 'Volg dit event' not in page
    monkeypatch.setitem(app.config, 'EVENTS', False)
    page = _get(_client(app), '/privacy')
    assert 'de toelichting die je bij je verzoek schrijft' not in page   # step M1: the general date is 5 December 2026 too


def test_the_line_under_the_result_after_sharing(app, make_user, on):
    from app.models import IssueProposal
    organiser = make_user(organise=True)
    event = _event(organiser)
    issue = _issue_in(event, organiser)
    proposal = IssueProposal(issue_id=issue.id, statement=f'S{_uid()}', created_by_id=organiser.id, lang='nl')
    _db.session.add(proposal)
    issue.phase = 'vervolg'           # voting is over: the result shows
    issue.support_threshold = 0       # on the voting list
    _db.session.commit()
    path = f'/vraagstuk/{issue.id}/voorstel/{proposal.id}'
    line = 'Op dit event mocht iedere deelnemer stemmen.'
    page = _get(_client(app, organiser), path)
    assert 'gu-vote__verdict' in page
    assert line not in page                       # not shared: not there (K8 holds for participants)
    events.share(event, organiser)
    _db.session.commit()
    assert line in _get(_client(app, organiser), path)
    event.everyone_votes = False
    _db.session.commit()
    assert line not in _get(_client(app, organiser), path)


# ── With EVENTS off ──────────────────────────────────────────────────────

def test_with_events_off_nothing_of_this(app, make_user):
    member, moderator = make_user(), make_user('moderator')
    mod = _client(app, moderator)
    assert _req(mod, 'GET', '/moderator/events').status_code == 404
    assert _req(mod, 'POST', f'/moderator/gebruiker/{member.id}/organiseren', data={'action': 'give'}).status_code == 404
    page = _get(mod, f'/moderator/gebruiker/{member.id}')
    assert 'id="organiseren"' not in page
    assert 'href="/moderator/events"' not in _get(mod, '/moderator')


# ── The pages of this step, for the accessibility and language checks ────

def pages_1g(app, make_user, lang):
    """[(client, path, status)] for every screen of step 1g in its states (the
    requests went in step 1o3): the page Events as a visitor and with the
    right, the moderators' list of events, the user page, the dashboard;
    login and sign-up with the line; the page for an unknown code; the FAQ
    and the privacy statement. EVENTS must be on."""
    moderator = make_user(admin=True)
    organiser = make_user(organise=True)
    member = make_user()
    _issue_in(_event(organiser, name=f'Avond {_uid()}'), organiser)
    visitor, mod = _client(app, None, lang), _client(app, moderator, lang)
    return [(visitor, '/events', 200), (visitor, '/login', 200), (visitor, '/aanmelden', 200), (visitor, '/faq', 200),
            (visitor, '/privacy', 200), (visitor, '/AAAAAAAA', 404),
            (_client(app, organiser, lang), '/events', 200), (_client(app, member, lang), '/events', 200),
            (mod, '/moderator/events', 200), (mod, '/moderator', 200), (mod, f'/moderator/gebruiker/{member.id}', 200)]


def test_name_and_note_carry_the_language_shown(app, make_user, on):
    """Accessibility: the event's name and note (mt, mt_inline) carry the lang
    of the text shown: the original (nl) without a translation, the reader's
    language with one."""
    from app import content_i18n
    organiser = make_user(organise=True)
    event = _event(organiser, name=f'Avond {_uid()}', note=f'Toelichting {_uid()}.')
    page = _get(_client(app, organiser, 'en'), f'/{event.code}')
    import re
    assert re.search(r'id="eventTitle" lang="nl"[^>]*>' + re.escape(event.name), page)
    before_note = page.split(event.note)[0]
    assert 'lang="nl"' in before_note[before_note.rindex('gu-eventpage__note'):]
    content_i18n.set_translation(event, 'name', 'en', f'Evening {_uid()}', is_machine=True)
    _db.session.commit()
    name_en = content_i18n.text_for(event, 'name', 'en')
    page = _get(_client(app, organiser, 'en'), f'/{event.code}')
    assert f'<h1 class="gu-eventpage__title" lang="en" data-mt-translation>{name_en}</h1>' in page
    listing = _get(_client(app, organiser, 'en'), '/events')
    assert f'<span lang="en">{name_en}</span>' in listing
    content_i18n.invalidate(event)
    _db.session.commit()
