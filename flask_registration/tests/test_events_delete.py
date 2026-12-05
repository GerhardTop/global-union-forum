"""
Events step 1m (docs/events.md K21, docs/design/event-verwijderen.html):
deleting an event with all its issues. The organiser until the event is made
public; after that an admin, and a senior moderator only with the setting
"senior moderator may also delete issues". A moderator and a participant
never. The confirmation shows what will be removed and asks for the name;
a wrong name deletes nothing. With EVENTS off nothing.

Shared conftest app (CSRF off); every test makes its own data with unique
texts. make_user removes the users with their issues and events.
"""
import html
from datetime import datetime

import pytest

from app import content_i18n, db as _db, events, issue_lifecycle, issues
from app import issue_proposals as ip
from app.models import (ContentTranslation, Event, EventDay, EventParticipant, Issue, IssueFollow, IssueProposal,
                        IssueProposalVote, ModerationAction, Post, Thread)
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


def _full_event(organiser, member, n_issues=2):
    """An event with issues, each with two proposals, a vote, a fact and a
    message, a follower of an issue and of the event, and translations."""
    event = _event(organiser)
    found = []
    for _ in range(n_issues):
        issue = _issue_in(event, organiser)
        first = ip.create(issue, organiser, f'Voorstel {_uid()}')
        ip.create(issue, organiser, f'Voorstel {_uid()}')
        _db.session.flush()
        ip.cast_vote(first, member, 'voor')
        for kind in ('feit', None):
            _db.session.add(Post(thread_id=issue.thread_id, user_id=member.id, author_name='M', author_username='m',
                                 body=f'Tekst {_uid()}', kind=kind))
        issue_lifecycle.toggle_follow(issue, member)
        content_i18n.set_translation(issue, 'title', 'en', f'Question {_uid()}')
        found.append(issue)
    events.join(event, member)
    content_i18n.set_translation(event, 'name', 'en', f'Event {_uid()}')
    _db.session.commit()
    return event, found


def _url(event, nxt=None):
    return f'/events/{event.code}/verwijderen' + (f'?next={nxt}' if nxt else '')


# ── Who may ──────────────────────────────────────────────────────────────

def test_the_organiser_deletes_an_event_with_everything(app, make_user, on):
    organiser, member = make_user(organise=True), make_user('voter')
    event, found = _full_event(organiser, member)
    event_id, code, name = event.id, event.code, event.name
    issue_ids = [i.id for i in found]
    thread_ids = [i.thread_id for i in found]
    client = _client(app, organiser)
    settings = _get(client, f'/events/{code}/instellingen')[1]
    section = settings.split('<section class="gu-eventdel"')[1].split('</section>')[0]
    assert '<h2 id="eventDelHead">Event verwijderen</h2>' in section
    assert 'Het event verdwijnt met alle vraagstukken, voorstellen en stemmen.</p>' in section
    assert 'Je krijgt eerst te zien' not in section
    assert f'href="/events/{code}/verwijderen?next=/events/{code}/instellingen"' in section
    assert 'class="gu-btn gu-del__btn">Event verwijderen</a>' in section
    status, page = _get(client, _url(event, f'/events/{code}/instellingen'))
    assert status == 200
    assert '<h1 class="gu-del__title" id="delTitle">Event definitief verwijderen</h1>' in page
    assert '<span class="gu-pill gu-del__admin">Organisator</span>' in page
    counts = dict(events.delete_counts(event))
    assert [k for k, _n in events.delete_counts(event)] == ['issues', 'proposals', 'facts', 'messages', 'votes',
                                                             'participants']
    assert {k: counts[k] for k in ('issues', 'proposals', 'facts', 'votes', 'participants')} == \
        {'issues': 2, 'proposals': 4, 'facts': 2, 'votes': 2, 'participants': 1}
    assert counts['messages'] >= 2   # the messages, also the opening post of each discussion
    assert '<b>2</b> vraagstukken' in page and '<b>4</b> voorstellen' in page and '<b>2</b> feiten' in page
    assert '<b>2</b> stemmen' in page and '<b>1</b> deelnemer wordt ontkoppeld' in page
    assert ('<strong>Dit kun je niet terugdraaien.</strong> Ook de bijdragen van andere deelnemers '
            'verdwijnen.') in page
    assert f'Typ de naam van het event om te bevestigen: <strong lang="nl">{name}</strong>' in page
    assert f'class="gu-btn gu-btn--ghost" href="/events/{code}/instellingen">Annuleren' in page
    assert 'De knop wordt pas actief' not in page   # step 1o3 (T4)
    resp = _req(client, 'POST', _url(event), data={'confirm_name': f'  {name} '})
    assert resp.status_code == 303 and resp.location.endswith('/events')
    _db.session.expire_all()
    assert _db.session.get(Event, event_id) is None
    assert Issue.query.filter(Issue.id.in_(issue_ids)).count() == 0
    assert Thread.query.filter(Thread.id.in_(thread_ids)).count() == 0
    assert Post.query.filter(Post.thread_id.in_(thread_ids)).count() == 0
    assert IssueProposal.query.filter(IssueProposal.issue_id.in_(issue_ids)).count() == 0
    assert IssueFollow.query.filter(IssueFollow.issue_id.in_(issue_ids)).count() == 0
    assert EventParticipant.query.filter_by(event_id=event_id).count() == 0
    assert EventDay.query.filter_by(event_id=event_id).count() == 0
    assert ContentTranslation.query.filter_by(object_type='events', object_id=event_id).count() == 0
    assert ContentTranslation.query.filter(ContentTranslation.object_type == 'issues',
                                           ContentTranslation.object_id.in_(issue_ids)).count() == 0
    log = ModerationAction.query.filter_by(action='delete_event', target_id=event_id, snapshot=name).one()
    assert log.target_type == 'event' and log.amount == 2 and log.actor_id == organiser.id
    assert 'Het event is verwijderd.' in _get(client, '/events')[1]


def test_after_making_it_public_only_an_admin(app, make_user, on, monkeypatch):
    organiser, member = make_user(organise=True), make_user()
    event, _found = _full_event(organiser, member, n_issues=1)
    event.shared_at = datetime.utcnow()
    _db.session.commit()
    client = _client(app, organiser)
    assert 'gu-eventdel' not in _get(client, f'/events/{event.code}/instellingen')[1]
    assert _req(client, 'GET', _url(event)).status_code == 404
    assert _req(client, 'POST', _url(event), data={'confirm_name': event.name}).status_code == 404
    for who in (make_user('moderator'), make_user('senior_moderator'), member):
        assert _req(_client(app, who), 'GET', _url(event)).status_code == 404, who.role
    admin = make_user(admin=True)
    status, page = _get(_client(app, admin), _url(event))
    assert status == 200 and '<span class="gu-pill gu-del__admin">Beheerder</span>' in page
    assert 'gu-eventdel' in _get(_client(app, admin), f'/events/{event.code}/instellingen')[1]
    event_id = event.id
    _req(_client(app, admin), 'POST', _url(event), data={'confirm_name': event.name})
    _db.session.expire_all()
    assert _db.session.get(Event, event_id) is None


def test_a_senior_moderator_only_with_the_setting(app, make_user, on):
    organiser, senior = make_user(organise=True), make_user('senior_moderator')
    event = _event(organiser)
    _issue_in(event, organiser)
    try:
        issues.set_delete_setting('delete.senior_can_delete_issues', False)
        _db.session.commit()
        assert _req(_client(app, senior), 'GET', _url(event)).status_code == 404
        issues.set_delete_setting('delete.senior_can_delete_issues', True)
        _db.session.commit()
        status, page = _get(_client(app, senior), _url(event))
        assert status == 200 and '<span class="gu-pill gu-del__admin">Senior moderator</span>' in page
    finally:
        issues.set_delete_setting('delete.senior_can_delete_issues', False)
        _db.session.commit()


def test_an_archived_event_only_an_admin(app, make_user, on):
    organiser = make_user(organise=True)
    event = _event(organiser)
    event.archived_at = datetime.utcnow()
    _db.session.commit()
    assert not events.can_delete(event, organiser)
    assert events.can_delete(event, make_user(admin=True))


def test_a_wrong_name_deletes_nothing(app, make_user, on):
    organiser, member = make_user(organise=True), make_user()
    event, found = _full_event(organiser, member, n_issues=1)
    client = _client(app, organiser)
    resp = _req(client, 'POST', _url(event, '/moderator/events'), data={'confirm_name': 'iets anders'})
    assert resp.status_code == 303 and f'/events/{event.code}/verwijderen' in resp.location
    page = _get(client, resp.location)[1]
    field = page.split('name="confirm_name"')[1].split('>')[0]
    assert 'aria-invalid="true" aria-describedby="confirmNameError"' in field and 'value="iets anders"' in field
    assert ('<p class="gu-join__formError" id="confirmNameError">Typ de naam van het event precies zoals '
            'hierboven om te bevestigen.</p>') in page
    assert 'href="/moderator/events">Annuleren' in page
    _db.session.expire_all()
    assert _db.session.get(Event, event.id) is not None and _db.session.get(Issue, found[0].id) is not None
    # An outside next falls back to the settings.
    page = _get(client, _url(event, 'https://example.org/x'))[1]
    assert f'href="/events/{event.code}/instellingen">Annuleren' in page


# ── The places ───────────────────────────────────────────────────────────

def test_the_link_on_moderator_events_only_for_whoever_may(app, make_user, on):
    organiser = make_user(organise=True)
    mine, public = _event(organiser), _event(organiser)
    public.shared_at = datetime.utcnow()
    _db.session.commit()
    link = lambda ev: f'href="/events/{ev.code}/verwijderen?next=/moderator/events">Verwijderen</a>'  # noqa: E731
    page = _get(_client(app, make_user('moderator')), '/moderator/events')[1]
    assert link(mine) not in page and link(public) not in page
    page = _get(_client(app, make_user(admin=True)), '/moderator/events')[1]
    assert link(mine) in page and link(public) in page
    assert '<span class="gu-sr-only">Acties</span>' in page


def test_the_log_of_deleted_events(app, make_user, on):
    organiser, admin = make_user(organise=True), make_user(admin=True)
    event = _event(organiser)
    _issue_in(event, organiser)
    name = event.name
    _req(_client(app, organiser), 'POST', _url(event), data={'confirm_name': name})
    page = _get(_client(app, admin), '/moderator/events')[1]
    log = page.split('id="eventsLogHead"')[1].split('</section>')[0]
    assert f'<b>{organiser.public_name}</b> verwijderde het event ‘{name}’ met 1 vraagstuk' in log


def test_participants_and_moderators_do_not_see_the_section(app, make_user, on):
    organiser = make_user(organise=True)
    event = _event(organiser)
    page = _get(_client(app, make_user('moderator')), f'/events/{event.code}/instellingen')[1]
    assert 'gu-eventdel' not in page
    assert _req(_client(app, make_user()), 'GET', _url(event)).status_code == 404
    assert _req(_client(app), 'GET', _url(event)).status_code in (302, 404)


# ── Queries ──────────────────────────────────────────────────────────────

def test_the_confirmation_has_a_fixed_number_of_queries(app, make_user, on):
    from app.models import User
    counts = []
    for n in (1, 4):
        organiser, member = make_user(organise=True), make_user('voter')
        event, _found = _full_event(organiser, member, n_issues=n)
        code, uid = event.code, organiser.id
        client = _client(app, _db.session.get(User, uid))
        path = f'/events/{code}/verwijderen'
        _req(client, 'GET', path)
        _db.session.commit()
        _db.session.expunge_all()
        with _count_queries() as queries:
            assert _req(client, 'GET', path).status_code == 200
        counts.append(len(queries))
    assert counts[0] == counts[1], counts


# ── With EVENTS off ──────────────────────────────────────────────────────

def test_with_events_off_nothing(app, make_user):
    organiser = make_user(organise=True)
    event = _event(organiser)
    client = _client(app, organiser)
    assert _req(client, 'GET', _url(event)).status_code == 404
    assert _req(client, 'POST', _url(event), data={'confirm_name': event.name}).status_code == 404
    assert _req(_client(app, make_user(admin=True)), 'GET', '/moderator/events').status_code == 404
