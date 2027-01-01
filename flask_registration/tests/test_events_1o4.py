"""
Events step 1o4 (5 December 2026): the remaining points of the live check of
1o3 and M1. No line on the phases under the phase bar of an issue of an
event; the menu item for events active on every page of an event that is not
public; the names of the phases in the notifications as on the phase bar, in
quotes (T11); fewer eyebrows; the messages after signing up, confirming and
logging in without a confirmed address as the small message at the top (no
window); the fact form and the vote block without help lines; moderators and
admins take part only by the code (with a clean up once at the start); after
saving the notification settings back to where you came from.

Shared conftest app (CSRF off); every test makes its own data with unique
texts. make_user removes the users with their issues and events.
"""
import html
import uuid

import pytest
from flask import render_template
from flask_babel import force_locale
from itsdangerous import URLSafeTimedSerializer

from app import bcrypt, db as _db, events, issue_lifecycle, notifications
from app.models import AppSetting, EventFollow, EventParticipant, Notification, User
from tests.test_delete_issue import _clean_session  # noqa: F401  (autouse fixture)
from tests.test_delete_rights import _proposal
from tests.test_events_manage import _event, _issue_in, _uid
from tests.test_issue_polish import _client, _req, make_user  # noqa: F401  (fixture)


@pytest.fixture
def on(app, monkeypatch):
    monkeypatch.setitem(app.config, 'EVENTS', True)


def _get(client, path):
    resp = _req(client, 'GET', path)
    return resp.status_code, html.unescape(resp.get_data(as_text=True))


def _nav(page):
    return page.split('id="siteNav"')[1].split('</nav>')[0]


def _event_active(page):
    nav = _nav(page)
    return 'class="is-active">Event' in nav and 'href="/gesprekken"\n       class="is-active"' not in nav


# ── 1. No line on the phases under the phase bar ─────────────────────────

def test_no_line_on_the_phases_under_the_phase_bar(app, make_user, on):
    organiser = make_user(organise=True)
    event = _event(organiser, name=f'Fasen {_uid()}')
    issue = _issue_in(event, organiser)
    client = _client(app, organiser)
    for path in (f'/vraagstuk/{issue.id}', f'/vraagstuk/{issue.id}?vergroot=voorstellen',
                 f'/vraagstuk/{issue.id}?vergroot=feiten'):
        status, page = _get(client, path)
        assert status == 200, path
        assert 'gu-cockpit__eventphase' not in page and 'De fasen lopen gelijk' not in page
        assert 'Naar het event' not in page


# ── 2. The menu item for events is active on every page of the event ─────

def test_the_menu_item_for_events_is_active_on_every_page_of_an_event(app, make_user, on, monkeypatch):
    organiser = make_user(organise=True)
    event = _event(organiser, name=f'Menu {_uid()}')
    issue = _issue_in(event, organiser)
    proposal = _proposal(_db, issue, organiser, f'Stelling {_uid()}')
    client = _client(app, organiser)
    pages = {
        'event page': f'/{event.code}',
        'new issue in the event': f'/gesprekken/nieuw?event={event.code}',
        'cockpit': f'/vraagstuk/{issue.id}',
        'proposals enlarged': f'/vraagstuk/{issue.id}?vergroot=voorstellen',
        'facts enlarged': f'/vraagstuk/{issue.id}?vergroot=feiten',
        'proposal': f'/vraagstuk/{issue.id}/voorstel/{proposal.id}',
        'new proposal': f'/vraagstuk/{issue.id}/voorstellen/nieuw',
        'conversation': f'/forum/{issue.thread_id}',
        'event settings': f'/events/{event.code}/instellingen',
        'new link': f'/events/{event.code}/nieuwe-link',
        'next phase': f'/events/{event.code}/volgende-fase',
        'delete event': f'/events/{event.code}/verwijderen',
    }
    # Step 1o6: the new proposal form only while proposing is possible (the event is in January 2027).
    from app import issue_proposals
    monkeypatch.setattr(issue_proposals, 'can_propose', lambda *a, **k: True)
    for kind, path in pages.items():
        status, page = _get(client, path)
        assert status == 200, (kind, path, status)
        assert _event_active(page), kind
    # Deleting an issue is for an admin; the menu item for events is active there too.
    status, page = _get(_client(app, make_user(admin=True)), f'/vraagstuk/{issue.id}/verwijderen')
    assert status == 200 and _event_active(page)


def test_the_summary_proposal_page_of_an_event_has_the_menu_item_active(app, make_user, on):
    organiser = make_user(organise=True)
    event = _event(organiser, name=f'Samen {_uid()}')
    issue = _issue_in(event, organiser)
    issue.phase, issue.final_vote = 'samenvatten', True
    _db.session.commit()
    status, page = _get(_client(app, organiser), f'/vraagstuk/{issue.id}/samenvattend-voorstel')
    assert status == 200 and _event_active(page)


def test_a_shared_event_keeps_have_your_say_active(app, make_user, on):
    organiser = make_user(organise=True)
    event = _event(organiser, name=f'Gedeeld {_uid()}')
    issue = _issue_in(event, organiser)
    event.shared_at = issue.created_at
    _db.session.commit()
    assert events.is_shared(event)
    nav = _nav(_get(_client(app, organiser), f'/vraagstuk/{issue.id}')[1])
    assert 'href="/gesprekken"\n       class="is-active"' in nav


# ── 3. The names of the phases in the notifications ──────────────────────

PHASE_NAMES_NL = {'feiten': 'Voorstellen maken', 'bijstellen': 'Voorstellen aanpassen', 'stemmen': 'Stemmen',
                  'samenvatten': 'Samenvattend voorstel', 'vervolg': 'Vervolg'}


@pytest.mark.parametrize('phase', sorted(PHASE_NAMES_NL))
def test_a_notification_names_the_phase_as_on_the_phase_bar_in_quotes(app, make_user, phase):
    user = make_user()
    issue = _issue_in(_event(make_user(organise=True), name=f'N {_uid()}'), user)
    n = Notification(user_id=user.id, category='voorstel', in_app=True, issue_id=issue.id,
                     event_key=f'issue:{issue.id}:phase:{phase}:{uuid.uuid4().hex[:8]}')
    _db.session.add(n)
    _db.session.commit()
    with app.test_request_context():
        text, _url = notifications.notification_line(n, 'nl')
        mail = notifications.email_for(user, n)
    assert f'‘{PHASE_NAMES_NL[phase]}’' in text
    assert f'‘{PHASE_NAMES_NL[phase]}’' in str(mail)
    for old in ('Feiten', 'Bijstellen.', 'Samenvatten.', ': Stemmen.'):
        assert old not in text


def test_the_phase_names_are_those_of_the_phase_bar():
    """One source: the phase bar (issues/_steps.html) and issue_lifecycle.PHASE_LABELS use the same msgids."""
    bar = open('app/templates/issues/_steps.html', encoding='utf-8').read()
    for msgid in ('Making proposals', 'Adjust the proposals', 'Summary proposal', 'Follow-up'):
        assert f"'{msgid}'" in bar
    assert "phase_labels['stemmen']" in bar   # its name depends on FINAL_VOTE_PHASE
    assert [str(issue_lifecycle.PHASE_LABELS[code]._args[0]) for code in
            ('feiten', 'bijstellen', 'stemmen', 'samenvatten', 'vervolg')] == [
        'Making proposals', 'Adjust the proposals', 'Voting', 'Summary proposal', 'Follow-up']


@pytest.mark.parametrize('kind, name', [('stemmen_open', 'Stemmen'), ('issue_bijstellen', 'Voorstellen aanpassen'),
                                        ('issue_samenvatten', 'Samenvattend voorstel'), ('issue_vervolg', 'Vervolg'),
                                        # an old public proposal: the names of its own phase bar
                                        ('bijstellen', 'Voorstel bijstellen')])
def test_the_summary_names_the_phase_in_quotes(app, kind, name):
    with app.test_request_context(), force_locale('nl'):
        out = render_template('forum/_digest_items.html', base='', items=[
            {'issue_id': 1, 'thread_id': 1, 'title': 'T', 'changes': [{'type': kind}], 'new_posts': 0,
             'new_facts': 0}])
    assert f'De fase ‘{name}’ is begonnen' in html.unescape(out)


# ── 4. Eyebrows, and the messages after signing up and confirming ───────

def test_no_eyebrow_issue_management_on_the_management_page(app, make_user):
    admin = make_user(admin=True)
    issue = _issue_in(_event(make_user(organise=True), name=f'B {_uid()}'), admin)
    status, page = _get(_client(app, admin), f'/moderator/vraagstuk/{issue.id}/beheer')
    assert status == 200 and 'Vraagstukbeheer' not in page


def test_the_conversation_of_an_issue_has_no_eyebrow_issue(app, make_user, on):
    organiser = make_user(organise=True)
    issue = _issue_in(_event(organiser, name=f'G {_uid()}'), organiser)
    page = _get(_client(app, organiser), f'/forum/{issue.thread_id}')[1]
    head = page.split('gu-forum__threadhead')[1].split('</h1>')[0]
    assert 'gu-eyebrow' not in head


def _unverified(db):
    name = f'u_{uuid.uuid4().hex[:8]}'
    user = User(username=name, email=f'{name}@example.com', verified=False,
                password_hash=bcrypt.generate_password_hash('Sterk1!ww').decode('utf-8'))
    db.session.add(user)
    db.session.commit()
    return user


def test_confirming_the_address_shows_the_small_message_not_a_window(app, db):
    user = _unverified(db)
    try:
        token = URLSafeTimedSerializer(app.config['SECRET_KEY']).dumps(user.email, salt='email-verify')
        client = _client(app, lang='nl')
        resp = _req(client, 'GET', f'/verify/{token}')
        assert resp.status_code == 302
        page = _get(client, resp.headers['Location'])[1]
        assert 'E-mailadres bevestigd. Je bent nu ingelogd.' in page
        assert 'gu-alert--success' in page and 'role="status"' in page
        assert 'id="guModal"' not in page
    finally:
        db.session.rollback()
        db.session.delete(db.session.get(User, user.id))
        db.session.commit()


def test_logging_in_unconfirmed_shows_an_error_message_with_resend(app, db):
    user = _unverified(db)
    try:
        resp = _req(_client(app, lang='nl'), 'POST', '/login', data={'email': user.email, 'password': 'Sterk1!ww'})
        page = html.unescape(resp.get_data(as_text=True))
        assert resp.status_code == 200
        box = page.split('id="guUnverified"')[1].split('</form>')[0]
        assert 'Je e-mailadres is nog niet bevestigd. Kijk in je inbox.' in box
        assert 'Bevestigingsmail opnieuw versturen' in box
        assert 'gu-alert--error' in page.split('id="guUnverified"')[0][-200:]
        assert 'role="alert"' in page.split('id="guUnverified"')[0][-200:] or 'role="alert"' in box
        assert 'gu-modal' not in page
    finally:
        db.session.rollback()
        db.session.delete(db.session.get(User, user.id))
        db.session.commit()


def test_the_home_page_has_no_window_any_more(app):
    page = _get(_client(app, lang='nl'), '/')[1]
    assert 'guModal' not in page and 'Bijna klaar' not in page


# ── 5. The fact form and the vote block ──────────────────────────────────

def test_the_fact_form_without_help_lines(app, make_user):
    with app.test_request_context(), force_locale('nl'):
        from flask import render_template_string
        out = render_template_string("{% from 'forum/_fact_fields.html' import fact_fields with context %}"
                                     "{{ fact_fields('f', {}, {}) }}")
    out = html.unescape(out)
    assert '>Kop</label>' in out and 'maxlength="80"' in out
    assert '>Bron</label>' in out and 'placeholder="https://… p. 12"' in out
    assert 'kopregel' not in out and 'waar het in de bron staat' not in out
    with app.test_request_context(), force_locale('de'):
        from flask import render_template_string
        out = render_template_string("{% from 'forum/_fact_fields.html' import fact_fields with context %}"
                                     "{{ fact_fields('f', {}, {}) }}")
    assert 'placeholder="https://… S. 12"' in html.unescape(out)


def test_the_vote_blocks_say_nothing_about_changing_the_vote():
    for path in ('app/templates/issues/_ip_vote.html', 'app/templates/forum/_proposal_vote.html'):
        text = open(path, encoding='utf-8').read()
        assert 'You can change your vote' not in text and 'You can change it until' not in text


# ── 6. Moderators and admins take part only by the code ──────────────────

@pytest.mark.parametrize('who', ['moderator', 'senior_moderator', 'admin'])
def test_a_moderator_or_admin_does_not_take_part_by_opening(app, make_user, on, who):
    organiser = make_user(organise=True)
    staff = make_user(admin=True) if who == 'admin' else make_user(role=who)
    event = _event(organiser, name=f'Staf {_uid()}')
    client = _client(app, staff)
    assert _get(client, f'/{event.code}')[0] == 200
    assert not events.is_participant(event, staff)
    # Their rights stay: they can still open the event page and its settings (admin).
    resp = _req(client, 'GET', f'/events?code={event.code.lower()}')
    assert resp.status_code == 302
    assert events.is_participant(event, staff)


def test_a_member_still_takes_part_by_opening(app, make_user, on):
    organiser, member = make_user(organise=True), make_user()
    event = _event(organiser, name=f'Lid {_uid()}')
    _req(_client(app, member), 'GET', f'/{event.code}')
    assert events.is_participant(event, member)


def test_an_organiser_who_is_admin_takes_part(app, make_user, on):
    admin = make_user(admin=True, organise=True)
    event = _event(admin, name=f'Org {_uid()}')
    assert events.is_participant(event, admin)


def test_the_remembered_events_do_not_make_staff_participants_at_login(app, make_user, on, monkeypatch):
    organiser, moderator = make_user(organise=True), make_user(role='moderator')
    event = _event(organiser, name=f'Cookie {_uid()}')
    monkeypatch.setattr(events, 'remembered_ids', lambda: [event.id])
    with app.test_request_context():
        assert events.join_remembered(moderator) == 0


@pytest.fixture
def fresh_cleanup(db):
    """remove_staff_participations runs once; forget the mark for this test."""
    row = db.session.get(AppSetting, events.STAFF_CLEANUP_KEY)
    if row is not None:
        db.session.delete(row)
        db.session.commit()
    yield
    db.session.rollback()
    if db.session.get(AppSetting, events.STAFF_CLEANUP_KEY) is None:
        db.session.add(AppSetting(key=events.STAFF_CLEANUP_KEY, value=0))
        db.session.commit()


def test_the_clean_up_removes_the_participations_of_staff_by_opening(app, make_user, fresh_cleanup):
    organiser = make_user(organise=True)
    moderator, admin, follower, member = (make_user(role='moderator'), make_user(admin=True),
                                          make_user(role='senior_moderator'), make_user())
    event = _event(organiser, name=f'Op {_uid()}')
    own = _event(admin, name=f'Eigen {_uid()}')
    for user in (moderator, admin, follower, member):
        _db.session.add(EventParticipant(event_id=event.id, user_id=user.id))
    _db.session.add(EventParticipant(event_id=own.id, user_id=admin.id))   # an organiser with a row
    _db.session.add(EventFollow(event_id=event.id, user_id=follower.id))  # followed in step 1j
    _db.session.commit()
    assert events.remove_staff_participations() == 2
    assert not events.is_participant(event, moderator) and not events.is_participant(event, admin)
    assert events.is_participant(event, follower) and events.is_participant(event, member)
    assert events.is_participant(own, admin)
    # Once: a participation by the code after this step stays.
    _db.session.add(EventParticipant(event_id=event.id, user_id=moderator.id))
    _db.session.commit()
    assert events.remove_staff_participations() == 0
    assert events.is_participant(event, moderator)
    EventFollow.query.filter_by(event_id=event.id).delete()
    _db.session.commit()


def test_stop_taking_part_also_removes_the_old_follow(app, make_user, on):
    organiser, member = make_user(organise=True), make_user()
    event = _event(organiser, name=f'Stop {_uid()}')
    _db.session.add(EventParticipant(event_id=event.id, user_id=member.id))
    _db.session.add(EventFollow(event_id=event.id, user_id=member.id))
    _db.session.commit()
    assert events.stop(event, member)
    _db.session.commit()
    assert events.migrate_participants() == 0
    assert not events.is_participant(event, member)


# ── 7. Back after saving the notification settings ───────────────────────

def test_the_notification_settings_go_back_to_notifications(app, make_user):
    user = make_user()
    client = _client(app, user)
    page = _get(client, '/profiel/meldingen')[1]
    assert '<a href="/meldingen" class="gu-back__link"' in page
    assert 'name="next" value="/meldingen"' in page
    resp = _req(client, 'POST', '/profiel/meldingen', data={'summary_frequency': 'daily', 'next': '/meldingen'})
    assert resp.status_code == 303 and resp.headers['Location'].endswith('/meldingen')


def test_the_notification_settings_go_back_to_the_page_you_came_from(app, make_user):
    user = make_user()
    client = _client(app, user)
    page = _get_with_referrer(client, '/profiel/meldingen', 'https://localhost/profile')
    assert 'name="next" value="/profile"' in page
    # The link back stays one fixed level up.
    assert '<a href="/meldingen" class="gu-back__link"' in page
    resp = _req(client, 'POST', '/profiel/meldingen', data={'summary_frequency': 'daily', 'next': '/profile'})
    assert resp.headers['Location'].endswith('/profile')
    # Never to another site.
    resp = _req(client, 'POST', '/profiel/meldingen', data={'summary_frequency': 'daily',
                                                             'next': '//evil.example/x'})
    assert resp.headers['Location'].endswith('/meldingen')


def _get_with_referrer(client, path, referrer):
    resp = _req(client, 'GET', path, headers={'Referer': referrer})
    return html.unescape(resp.get_data(as_text=True))
