"""
Events step 1g (docs/events.md, K14, K15; docs/design/event-events.html):
the right "May organise events" with requests, the page Events (/events), the
moderators' lists of requests and events, the ways to the page (the menu,
login and sign-up), back to the event after signing up, the page for an
unknown code, the FAQ question, the line under the result after sharing, and
anonymising. All only with EVENTS on; with it off nothing changes.

Shared conftest app (CSRF off); every test makes its own data with unique
texts. make_user removes the users with their requests and events.
"""
import html
from datetime import datetime

import pytest

from app import db as _db, events, notifications
from app.models import EventOrganiserRequest, ModerationAction, Notification, User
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


def _block(page):
    """The block "Organise an event yourself?" on the page Events."""
    return page.split('id="organiseren"')[1].split('</section>')[0]


def _requests(user):
    _db.session.expire_all()
    return EventOrganiserRequest.query.filter_by(user_id=user.id).order_by(EventOrganiserRequest.id).all()


def _send(client, text):
    return _req(client, 'POST', '/events/verzoek', data={'text': text})


# ── Who may make an event ────────────────────────────────────────────────

def test_can_create(app, db, make_user):
    member, organiser = make_user(), make_user(organise=True)
    moderator, admin = make_user('moderator'), make_user(admin=True)
    assert events.can_create(member) is False and events.can_request(member) is True
    assert events.can_create(organiser) and events.can_create(moderator) and events.can_create(admin)
    assert not events.can_request(organiser) and not events.can_request(moderator)
    # A voter has no right either: the status gives it not (K14).
    assert events.can_create(make_user('voter')) is False
    # Without the conduct rules nobody, also not with the right.
    organiser.rules_accepted_at = None
    assert events.can_create(organiser) is False and events.can_request(organiser) is False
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
    organiser, member = make_user(organise=True), make_user()
    event = _event(organiser, open_for_issues='1')
    assert events.can_add_issue(event, member)


# ── The page Events in its states ────────────────────────────────────────

def test_the_page_for_a_visitor(app, on):
    page = _get(_client(app), '/events')
    main = page.split('id="inhoud"')[1]
    assert '<h1 class="gu-forum__title">Events</h1>' in main
    assert 'Heb je een eventcode?' in main and 'Hoofdletters en spaties maken niet uit.' in main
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
    block = page.split('id="yourEvents"')[1].split('</section>')[0]
    assert event.name in block and 'Naar het event' in block and 'Terug naar het event' not in block
    # The order of the artboard: title, code, Your events.
    assert page.index('Heb je een eventcode?') < page.index('id="yourEvents"')


def test_send_change_withdraw_and_send_again(app, make_user, on):
    member = make_user()
    client = _client(app, member)
    # A: the empty field.
    block = _block(_get(client, '/events'))
    assert 'Daarvoor heb je toestemming van een moderator nodig.' in block
    assert 'Waarvoor wil je een event organiseren?' in block and 'Verzoek indienen' in block
    assert 'Een moderator bekijkt je verzoek. Je krijgt een melding van de uitkomst.' in block
    assert 'Nieuw event' not in _get(client, '/events').split('id="eventcode"')[0].split('id="inhoud"')[1]
    # Errors per field: empty and too long, with aria in the HTML.
    for text, message in (('   ', 'Schrijf waarvoor je een event wilt organiseren.'), ('x' * 501, 'Gebruik hoogstens 500 tekens.')):
        resp = _send(client, text)
        assert resp.status_code == 303 and resp.location.endswith('/events#organiseren')
        block = _block(_get(client, '/events'))
        assert message in block and 'aria-invalid="true"' in block
        assert 'aria-describedby="organiseTextError organiseHint"' in block and 'id="organiseTextError"' in block
    assert _requests(member) == []
    # Send: one open request, the state with the date.
    text = f'Een avond over de VN {_uid()}.'
    resp = _send(client, text)
    assert resp.status_code == 303
    block = _block(_get(client, '/events'))
    assert f'Je verzoek is ingediend op {datetime.utcnow().day}' in block and 'Een moderator bekijkt het.' in block
    assert 'Jouw verzoek' in block and text in block and 'Verzoek wijzigen' in block and 'Verzoek intrekken' in block
    assert 'name="text"' not in block
    # One open request at a time.
    _send(client, 'Nog een.')
    assert [r.status for r in _requests(member)] == ['open']
    # Change: the field filled in, without JavaScript.
    page = _get(client, '/events/verzoek/wijzigen')
    assert f'>{text}</textarea>' in page
    _req(client, 'POST', '/events/verzoek/wijzigen', data={'text': ''})
    page = _get(client, '/events/verzoek/wijzigen')
    assert 'aria-invalid="true"' in page and 'Schrijf waarvoor je een event wilt organiseren.' in page
    _req(client, 'POST', '/events/verzoek/wijzigen', data={'text': 'Gewijzigd.'})
    assert [r.text for r in _requests(member)] == ['Gewijzigd.']
    # Withdraw: first a confirmation, then the empty field again.
    page = _get(client, '/events/verzoek/intrekken')
    assert 'Wil je je verzoek intrekken?' in page and 'Annuleren' in page and 'Gewijzigd.' in page
    assert [r.status for r in _requests(member)] == ['open']
    resp = _req(client, 'POST', '/events/verzoek/intrekken')
    assert resp.status_code == 303 and [r.status for r in _requests(member)] == ['withdrawn']
    block = _block(_get(client, '/events'))
    assert 'Verzoek indienen' in block and 'Gewijzigd.' not in block
    # Without an open request change and withdraw lead back to the page.
    assert _req(client, 'GET', '/events/verzoek/wijzigen').location.endswith('/events#organiseren')
    assert _req(client, 'GET', '/events/verzoek/intrekken').location.endswith('/events#organiseren')


def test_who_has_the_right_cannot_request(app, make_user, on):
    assert _send(_client(app, make_user(organise=True)), 'Graag.').status_code == 403
    assert _send(_client(app, make_user('moderator')), 'Graag.').status_code == 403


def test_the_moderators_are_notified_of_a_new_request(app, make_user, on):
    moderator, member = make_user('moderator'), make_user()
    _send(_client(app, member), f'Verzoek {_uid()}')
    req = _requests(member)[0]
    rows = Notification.query.filter_by(user_id=moderator.id, organiser_request_id=req.id).all()
    assert [r.category for r in rows] == ['melding']
    text, url = notifications.notification_line(rows[0], 'nl')
    assert text == 'Een nieuw verzoek om events te organiseren.' and url.endswith('/moderator/verzoeken')


# ── Deciding ─────────────────────────────────────────────────────────────

def test_allow_gives_the_right_and_notifies_in_the_users_language(app, make_user, on):
    moderator, member = make_user('moderator'), make_user()
    member.lang = 'de'
    _db.session.commit()
    _send(_client(app, member), f'Verzoek {_uid()}')
    req = _requests(member)[0]
    resp = _req(_client(app, moderator), 'POST', f'/moderator/verzoeken/{req.id}', data={'action': 'allow'})
    assert resp.status_code == 303
    _db.session.expire_all()
    user = _db.session.get(User, member.id)
    assert user.can_organise_events and user.organise_granted_by_id == moderator.id and user.organise_granted_at
    assert _requests(member)[0].status == 'granted'
    row = Notification.query.filter_by(user_id=member.id, category='organiseren_ja').one()
    text, url = notifications.notification_line(row, user.lang)
    assert text == 'Deine Anfrage wurde angenommen: Du darfst jetzt Veranstaltungen organisieren.' and url.endswith('/events')
    with app.test_request_context():
        assert notifications.email_for(user, row)[0] == 'Du darfst Veranstaltungen organisieren'
    assert ModerationAction.query.filter_by(target_type='user', target_id=member.id, action='allow_request').count() == 1
    # The page now shows the button and no request block.
    page = _get(_client(app, user), '/events')
    assert 'href="/events/nieuw"' in page and 'Zelf een event organiseren?' not in page
    # A second decision on the same request is refused.
    _req(_client(app, moderator), 'POST', f'/moderator/verzoeken/{req.id}', data={'action': 'reject'})
    assert _requests(member)[0].status == 'granted'


def test_reject_with_a_reason_and_send_again(app, make_user, on):
    moderator, member = make_user('moderator'), make_user()
    client = _client(app, member)
    _send(client, f'Verzoek {_uid()}')
    req = _requests(member)[0]
    mod = _client(app, moderator)
    # The reason is optional but at most 500 characters, with aria in the HTML.
    _req(mod, 'POST', f'/moderator/verzoeken/{req.id}', data={'action': 'reject', 'reason': 'x' * 501})
    page = _get(mod, '/moderator/verzoeken')
    item = page.split(f'id="verzoek-{req.id}"')[1].split('</li>')[0]
    assert 'aria-invalid="true"' in item and f'aria-describedby="reason{req.id}Error reason{req.id}Hint"' in item
    assert _requests(member)[0].status == 'open'
    _req(mod, 'POST', f'/moderator/verzoeken/{req.id}', data={'action': 'reject', 'reason': 'Eerst meer bijdragen.'})
    assert _requests(member)[0].status == 'rejected' and _requests(member)[0].reason == 'Eerst meer bijdragen.'
    _db.session.expire_all()
    assert _db.session.get(User, member.id).can_organise_events is False
    row = Notification.query.filter_by(user_id=member.id, category='organiseren_nee').one()
    assert notifications.notification_line(row, 'nl')[0] == \
        'Je verzoek om events te organiseren is afgewezen. Reden: Eerst meer bijdragen.'
    assert ModerationAction.query.filter_by(target_type='user', target_id=member.id, action='reject_request').count() == 1
    block = _block(_get(client, '/events'))
    assert 'Je verzoek is afgewezen. Reden: Eerst meer bijdragen.' in block and 'Verzoek indienen' in block
    _send(client, 'Een tweede verzoek.')
    assert [r.status for r in _requests(member)] == ['rejected', 'open']
    assert 'Een tweede verzoek.' in _block(_get(client, '/events'))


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


def test_giving_the_right_allows_an_open_request(app, make_user, on):
    moderator, member = make_user('moderator'), make_user()
    _send(_client(app, member), 'Graag.')
    _req(_client(app, moderator), 'POST', f'/moderator/gebruiker/{member.id}/organiseren', data={'action': 'give'})
    assert _requests(member)[0].status == 'granted'
    assert Notification.query.filter_by(user_id=member.id, category='organiseren_ja').count() == 1


# ── The moderators' lists ────────────────────────────────────────────────

def test_the_lists_only_for_moderators_and_admins(app, make_user, on):
    member, voter = make_user(), make_user('voter')
    for path in ('/moderator/verzoeken', '/moderator/events'):
        assert _req(_client(app, member), 'GET', path).status_code == 403
        assert _req(_client(app, voter), 'GET', path).status_code == 403
        assert _req(_client(app), 'GET', path).status_code == 302
        assert _req(_client(app, make_user('moderator')), 'GET', path).status_code == 200
        assert _req(_client(app, make_user(admin=True)), 'GET', path).status_code == 200
    assert _req(_client(app, make_user('moderator')), 'POST', f'/moderator/gebruiker/{member.id}/organiseren',
                data={'action': 'give'}).status_code == 303
    assert _req(_client(app, voter), 'POST', f'/moderator/gebruiker/{member.id}/organiseren',
                data={'action': 'give'}).status_code == 403


def test_the_list_of_requests(app, make_user, on):
    moderator, member = make_user('moderator'), make_user()
    text = f'Een avond {_uid()}.'
    _send(_client(app, member), text)
    page = _get(_client(app, moderator), '/moderator/verzoeken')
    req = _requests(member)[0]
    item = page.split(f'id="verzoek-{req.id}"')[1].split('</li>')[0]
    assert f'href="/moderator/gebruiker/{member.id}"' in item and member.handle in item
    assert 'Ingediend op' in item and text in item and '<span lang="nl">' in item
    assert 'Toestaan' in item and 'Afwijzen' in item and 'Reden (optioneel)' in item
    dashboard = _get(_client(app, moderator), '/moderator')
    assert 'href="/moderator/verzoeken"' in dashboard and 'href="/moderator/events"' in dashboard
    assert 'Verzoeken om events te organiseren (' in dashboard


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
    """/moderator/verzoeken and /moderator/events with one and with three more
    rows, and /events for an organiser with one and with three of their own events,
    and for a member with an open request: the same number of queries."""
    moderator_id = make_user('moderator').id
    organiser_id = make_user(organise=True).id
    asker_id = make_user().id
    _send(_as(app, asker_id), f'Verzoek {_uid()}')
    counts = {}
    for n in (1, 3):
        for _ in range(n):
            member_id = make_user().id
            _send(_as(app, member_id), f'Verzoek {_uid()}')
            organiser = _db.session.get(User, organiser_id)
            _issue_in(_event(organiser), organiser)
        for name, uid, path in (('requests', moderator_id, '/moderator/verzoeken'),
                                ('events', moderator_id, '/moderator/events'),
                                ('page', organiser_id, '/events'), ('page with request', asker_id, '/events')):
            _queries(_as(app, uid), path)    # warm
            counts[(name, n)] = _queries(_as(app, uid), path)
    for name in ('requests', 'events', 'page', 'page with request'):
        assert counts[(name, 1)] == counts[(name, 3)], counts
    print('queries', {k: v for k, v in counts.items() if k[1] == 3})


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
    assert 'Deze link werkt niet meer.' in page and 'Heb je een eventcode?' in page and 'href="/events"' in page
    assert 'id="evCode"' in page


def test_the_faq_question(app, monkeypatch, on):
    page = _get(_client(app), '/faq')
    assert 'Hoe organiseer ik een event?' in page
    assert ('Daarvoor heb je toestemming van een moderator nodig. Dien een verzoek in op de pagina '
            '<a href="/events">Events</a>; je krijgt een melding van de uitkomst.') in page
    monkeypatch.setitem(app.config, 'EVENTS', False)
    assert 'Hoe organiseer ik een event?' not in _get(_client(app), '/faq')


def test_the_privacy_statement(app, monkeypatch, on):
    page = _get(_client(app), '/privacy')
    assert 'de toelichting die je bij je verzoek schrijft' in page and '4 december 2026' in page
    monkeypatch.setitem(app.config, 'EVENTS', False)
    page = _get(_client(app), '/privacy')
    assert 'de toelichting die je bij je verzoek schrijft' not in page and '4 december 2026' not in page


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


# ── Anonymising ──────────────────────────────────────────────────────────

def test_anonymising_removes_the_requests(app, make_user, on):
    from app import users
    moderator, member = make_user('moderator'), make_user(organise=True)
    member.can_organise_events = False
    _db.session.commit()
    _send(_client(app, member), 'Graag.')
    assert len(_requests(member)) == 1
    user = _db.session.get(User, member.id)
    users.anonymise(user, _db.session.get(User, moderator.id), 'test')
    _db.session.commit()
    assert _requests(member) == []
    assert Notification.query.filter(Notification.organiser_request_id.isnot(None),
                                     Notification.user_id == moderator.id).count() == 0
    _db.session.expire_all()
    assert _db.session.get(User, member.id).can_organise_events is False


# ── With EVENTS off ──────────────────────────────────────────────────────

def test_with_events_off_nothing_of_this(app, make_user):
    member, moderator = make_user(), make_user('moderator')
    client = _client(app, member)
    for path in ('/events/verzoek/wijzigen', '/events/verzoek/intrekken'):
        assert _req(client, 'GET', path).status_code == 404
    assert _send(client, 'Graag.').status_code == 404
    mod = _client(app, moderator)
    for path in ('/moderator/verzoeken', '/moderator/events'):
        assert _req(mod, 'GET', path).status_code == 404
    assert _req(mod, 'POST', f'/moderator/gebruiker/{member.id}/organiseren', data={'action': 'give'}).status_code == 404
    page = _get(mod, f'/moderator/gebruiker/{member.id}')
    assert 'id="organiseren"' not in page
    assert 'href="/moderator/verzoeken"' not in _get(mod, '/moderator')


# ── The pages of this step, for the accessibility and language checks ────

def pages_1g(app, make_user, lang):
    """[(client, path, status)] for every new screen of step 1g in its states:
    the page Events as a visitor, with the right, with an open and with a
    rejected request; change and withdraw; the moderators' lists, the user
    page with the right, the dashboard; login and sign-up with the line; the
    page for an unknown code; the FAQ and the privacy statement. EVENTS must
    be on."""
    moderator = make_user(admin=True)
    organiser = make_user(organise=True)
    _issue_in(_event(organiser, name=f'Avond {_uid()}'), organiser)
    asking, rejected = make_user(), make_user()
    _send(_client(app, asking, lang), f'R{_uid()}')
    _send(_client(app, rejected, lang), f'R{_uid()}')
    req = _requests(rejected)[0]
    _req(_client(app, moderator), 'POST', f'/moderator/verzoeken/{req.id}', data={'action': 'reject', 'reason': f'W{_uid()}'})
    visitor, mod = _client(app, None, lang), _client(app, moderator, lang)
    return [(visitor, '/events', 200), (visitor, '/login', 200), (visitor, '/aanmelden', 200), (visitor, '/faq', 200),
            (visitor, '/privacy', 200), (visitor, '/AAAAAAAA', 404),
            (_client(app, organiser, lang), '/events', 200), (_client(app, asking, lang), '/events', 200),
            (_client(app, asking, lang), '/events/verzoek/wijzigen', 200),
            (_client(app, asking, lang), '/events/verzoek/intrekken', 200), (_client(app, rejected, lang), '/events', 200),
            (mod, '/moderator/verzoeken', 200), (mod, '/moderator/events', 200), (mod, '/moderator', 200),
            (mod, f'/moderator/gebruiker/{asking.id}', 200)]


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
