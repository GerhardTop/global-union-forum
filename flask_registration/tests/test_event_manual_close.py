"""
K28 (EVENT_MANUAL_CLOSE, docs/events.md; besluit Gerhard, 30 december 2026):
an event opens at the start of its first day and stays open until its
organiser closes it by hand; until it is public it can be opened again.
Closing during a vote stops it for good. The transition closes the events
whose last day was over, once per brand. With the switch off nothing changes.

Every test makes its own users, events and texts; the transition test removes
the mark of the transition itself and puts it back by running it.
"""
import html
from datetime import datetime, timedelta

import pytest

from app import db as _db, events, issue_lifecycle, issue_proposals as ip, issues, participants
from app.models import AppSetting, Event, EventDay, Issue, IssueParticipationStats, ModerationAction
from tests.test_delete_issue import _clean_session  # noqa: F401  (autouse fixture)
from tests.test_events_manage import _event, _issue_in, _uid
from tests.test_issue_polish import _client, _req, make_user  # noqa: F401  (fixture)


@pytest.fixture
def on(app, monkeypatch):
    monkeypatch.setitem(app.config, 'EVENTS', True)


@pytest.fixture
def manual(app, on, monkeypatch):
    """The switch on and the transition done (once per test database)."""
    monkeypatch.setitem(app.config, 'EVENT_MANUAL_CLOSE', True)
    events.migrate_manual_close()
    assert events.manual_close()


def _get(client, path):
    resp = _req(client, 'GET', path)
    return resp.status_code, html.unescape(resp.get_data(as_text=True))


def _days(event, *spans):
    """Days as (start, end) in hours from now."""
    now = datetime.utcnow().replace(second=0, microsecond=0)
    event.days = [EventDay(starts_at=now + timedelta(hours=a), ends_at=now + timedelta(hours=b)) for a, b in spans]
    _db.session.commit()


def _member(app, event, user):
    client = _client(app, user)
    _req(client, 'GET', f'/{event.code}')
    return client


def _voting(organiser, final_vote=False):
    """An event that began, one issue in the voting phase with one proposal on the list."""
    event = _event(organiser)
    event.final_vote = final_vote
    _days(event, (-2, 2))
    issue = _issue_in(event, organiser)
    issue.support_threshold = 1
    issue.final_vote = final_vote
    proposal = ip.create(issue, organiser, f'Stelling {_uid()}')
    _db.session.flush()
    ip.support(proposal, organiser)
    issue_lifecycle.set_phase(issue, 'stemmen', datetime.utcnow() - timedelta(minutes=30))
    event.phase = 'stemmen'
    _db.session.commit()
    return event, issue, proposal


def _close(app, user, event):
    return _req(_client(app, user), 'POST', f'/events/{event.code}/sluiten')


def _reopen(app, user, event):
    return _req(_client(app, user), 'POST', f'/events/{event.code}/weer-openen')


# ── Open from the first day until it is closed ──────────────────────────

def test_open_between_and_after_the_days_until_closed(app, make_user, manual):
    organiser = make_user(organise=True)
    event = _event(organiser)
    issue = _issue_in(event, organiser)
    client = _client(app)
    # Before the first day: "Open from ...", not yet to close.
    _days(event, (5, 8))
    assert not events.open_now(event) and events.state(event) == 'planned'
    with app.test_request_context():
        assert str(events.issue_state(event)).startswith('Open from')
    assert _get(_client(app, organiser), f'/events/{event.code}/sluiten')[0] == 404
    assert 'Event sluiten' not in _get(_client(app, organiser), f'/events/{event.code}/beheer')[1]
    # Between two days, and after the last one: still open.
    for spans in (((-30, -28), (20, 22)), ((-30, -28), (-10, -8))):
        _days(event, *spans)
        assert events.open_now(event) and issues.is_open_now(issue) and not events.has_ended(event)
        assert events.state(event) == 'running'
        with app.test_request_context():
            assert str(events.issue_state(event)) == 'Open'
        assert 'Het event loopt.' in _get(client, f'/{event.code}')[1]
        status, page = _get(client, f'/vraagstuk/{issue.id}')
        byline = page.split('class="gu-cockpit__by"')[1].split('</p>')[0]
        assert status == 200 and '>Open<' in byline.replace(' ', '') or 'Open</' in byline, byline
    # Closed: nothing more.
    assert _close(app, organiser, event).status_code == 303
    _db.session.expire_all()
    event = _db.session.get(Event, event.id)
    assert event.closed_at is not None and not events.open_now(event) and events.has_ended(event)
    assert events.state(event) == 'finished'
    assert 'Dit event is afgelopen.' in _get(client, f'/{event.code}')[1]
    assert 'Het event is afgelopen' in _get(client, f'/vraagstuk/{issue.id}')[1]


def test_with_the_switch_off_the_days_decide(app, make_user, on, monkeypatch):
    organiser = make_user(organise=True)
    event = _event(organiser)
    _days(event, (-30, -28), (-10, -8))
    assert not events.open_now(event) and events.has_ended(event)
    monkeypatch.setitem(app.config, 'EVENT_MANUAL_CLOSE', False)
    assert not events.manual_close() and not events.can_close(event, organiser)
    client = _client(app, organiser)
    page = _get(client, f'/events/{event.code}/beheer')[1]
    assert 'Event sluiten' not in page and 'Weer openen' not in page
    assert _get(client, f'/events/{event.code}/sluiten')[0] == 404
    _close(app, organiser, event)
    _db.session.expire_all()
    assert _db.session.get(Event, event.id).closed_at is None
    assert 'name="online_between"' in _get(client, f'/events/{event.code}/instellingen')[1]


# ── Who may close and open again ────────────────────────────────────────

@pytest.mark.parametrize('who, may', [('organiser', True), ('moderator', True), ('participant', False),
                                      ('visitor', False)])
def test_who_may_close_and_open_again(app, make_user, manual, who, may):
    organiser = make_user(organise=True)
    event = _event(organiser)
    _issue_in(event, organiser)
    _days(event, (-2, 2))
    user = {'organiser': organiser, 'moderator': make_user('moderator'), 'participant': make_user(),
            'visitor': None}[who]
    client = _member(app, event, user) if who == 'participant' else _client(app, user)
    status, page = _get(client, f'/events/{event.code}/sluiten')
    assert (status == 200) == may
    resp = _req(client, 'POST', f'/events/{event.code}/sluiten')
    _db.session.expire_all()
    closed = _db.session.get(Event, event.id).closed_at
    assert (closed is not None) == may
    if not may:
        assert resp.status_code in (302, 403)
        return
    assert page.count('Event sluiten') >= 2 and '>Annuleren</a>' in page and '‹' in page
    # A second click changes nothing.
    _req(client, 'POST', f'/events/{event.code}/sluiten')
    _db.session.expire_all()
    assert _db.session.get(Event, event.id).closed_at == closed
    assert ModerationAction.query.filter_by(action='event_close', target_id=event.id).count() == 1
    # Open again: at once, no message; then the same twice.
    assert _req(client, 'POST', f'/events/{event.code}/weer-openen').status_code == 303
    _req(client, 'POST', f'/events/{event.code}/weer-openen')
    _db.session.expire_all()
    assert _db.session.get(Event, event.id).closed_at is None
    assert ModerationAction.query.filter_by(action='event_reopen', target_id=event.id).count() == 1


def test_a_participant_cannot_open_it_again(app, make_user, manual):
    organiser, member = make_user(organise=True), make_user()
    event = _event(organiser)
    _issue_in(event, organiser)
    _days(event, (-2, 2))
    _close(app, organiser, event)
    client = _member(app, event, member)
    assert _req(client, 'POST', f'/events/{event.code}/weer-openen').status_code == 403
    _db.session.expire_all()
    assert _db.session.get(Event, event.id).closed_at is not None


def test_the_buttons_on_the_manage_page(app, make_user, manual):
    organiser = make_user(organise=True)
    event = _event(organiser)
    _issue_in(event, organiser)
    _days(event, (-2, 2))
    client = _client(app, organiser)
    page = _get(client, f'/events/{event.code}/beheer')[1]
    move = page.split('class="gu-eventfase__move')[1].split('</div>')[0]
    assert 'Alle vraagstukken naar' in move and 'Event sluiten' in move and 'gu-btn--ghost' in move
    assert 'gu-eventfase__move--row' in page and 'Weer openen' not in page
    # The last phase: only "Close event".
    event.phase = event.phases[-1]
    _db.session.commit()
    page = _get(client, f'/events/{event.code}/beheer')[1]
    assert 'Event sluiten' in page and 'Alle vraagstukken naar' not in page
    # Closed: the share card first, and only "Open again".
    _close(app, organiser, event)
    page = _get(client, f'/events/{event.code}/beheer')[1]
    assert 'Weer openen' in page and 'Event sluiten' not in page and 'Alle vraagstukken naar' not in page
    assert page.index('Vraagstukken publiek maken?') < page.index('Weer openen')
    assert 'nog niet afgerond' not in page and 'Na het publiek maken' not in page
    # Public: no "Open again", and it stays closed.
    assert _req(client, 'POST', f'/events/{event.code}/delen', data={'action': 'share'}).status_code == 303
    page = _get(client, f'/events/{event.code}/beheer')[1]
    assert 'Weer openen' not in page and 'Event sluiten' not in page
    _reopen(app, organiser, event)
    _db.session.expire_all()
    event = _db.session.get(Event, event.id)
    assert event.shared_at is not None and event.closed_at is not None and not events.open_now(event)


def test_public_only_after_closing(app, make_user, manual):
    organiser = make_user(organise=True)
    event = _event(organiser)
    _issue_in(event, organiser)
    _days(event, (-30, -28), (-10, -8))   # the days are over, the event is not closed
    client = _client(app, organiser)
    assert _req(client, 'POST', f'/events/{event.code}/delen', data={'action': 'share'}).status_code == 403
    assert '>Publiek maken</button>' not in _get(client, f'/events/{event.code}/instellingen')[1]
    assert 'Vraagstukken publiek maken?' not in _get(client, f'/events/{event.code}/beheer')[1]
    _close(app, organiser, event)
    assert '>Publiek maken</button>' in _get(client, f'/events/{event.code}/instellingen')[1]
    assert _req(client, 'POST', f'/events/{event.code}/delen', data={'action': 'share'}).status_code == 303


@pytest.mark.parametrize('count', [1, 2])
def test_the_share_card_and_the_line_about_unfinished_issues(app, make_user, on, monkeypatch, count):
    """K28: a public event stays closed, so with the switch on the card does not
    say that everyone can take part in unfinished issues after making it public
    (one issue and more). With the switch off the line is there, as before."""
    # The transition first (once per test database), so it does not close this event.
    monkeypatch.setitem(app.config, 'EVENT_MANUAL_CLOSE', True)
    events.migrate_manual_close()
    organiser = make_user(organise=True)
    event = _event(organiser)
    for _ in range(count):
        _issue_in(event, organiser)          # "Voorstellen maken": not finished
    _days(event, (-30, -28), (-10, -8))      # the days are over
    client = _client(app, organiser)
    # The switch off: the days decide, the card and the line are there.
    monkeypatch.setitem(app.config, 'EVENT_MANUAL_CLOSE', False)
    page = _get(client, f'/events/{event.code}/beheer')[1]
    line = ('Eén vraagstuk is nog niet afgerond (Voorstellen maken). Na het publiek maken kan iedereen daar meedoen.'
            if count == 1 else
            '2 vraagstukken zijn nog niet afgerond (Voorstellen maken). Na het publiek maken kan iedereen daar meedoen.')
    assert '>Vraagstukken publiek maken?</h2>' in page and line in page
    # The switch on: no card until it is closed, then the card without the line.
    monkeypatch.setitem(app.config, 'EVENT_MANUAL_CLOSE', True)
    assert 'Vraagstukken publiek maken?' not in _get(client, f'/events/{event.code}/beheer')[1]
    _close(app, organiser, event)
    page = _get(client, f'/events/{event.code}/beheer')[1]
    assert '>Vraagstukken publiek maken?</h2>' in page and '>Publiek maken</button>' in page
    assert 'nog niet afgerond' not in page and 'Na het publiek maken' not in page
    assert 'kan iedereen daar meedoen' not in page


def test_the_form_without_open_between_and_with_the_days(app, make_user, manual):
    organiser = make_user(organise=True)
    event = _event(organiser)
    event.online_between = True
    _db.session.commit()
    _days(event, (-30, -28), (-10, -8))
    client = _client(app, organiser)
    for path in (f'/events/{event.code}/instellingen', '/events/nieuw'):
        page = _get(client, path)[1]
        assert 'name="online_between"' not in page and 'tussen de eerste en de laatste dag' not in page, path
        assert 'name="event_day"' in page and 'name="event_day" disabled' not in page, path
    # Saving keeps the stored value (the column stays).
    data = {'name': event.name, 'format': 'location', 'location': 'Forum', 'timezone': event.timezone,
            'event_day': ['2027-03-01'], 'event_from': ['19:00'], 'event_to': ['22:00'], 'after_end': 'later',
            'support_threshold': '5', 'proposal_threshold_pct': '50'}
    _req(client, 'POST', f'/events/{event.code}/instellingen', data=data)
    _db.session.expire_all()
    event = _db.session.get(Event, event.id)
    assert event.online_between is True and events.first_start(event).date().isoformat() == '2027-03-01'


# ── A closed event ──────────────────────────────────────────────────────

def test_a_closed_event_can_be_read_and_followed_up_only(app, make_user, manual):
    organiser = make_user(organise=True)
    event = _event(organiser)
    event.open_for_issues = True
    event.final_vote = True
    _days(event, (-2, 2))
    issue = _issue_in(event, organiser)
    issue.final_vote = True
    issue_lifecycle.set_phase(issue, 'samenvatten', datetime.utcnow() - timedelta(minutes=5))
    event.phase = 'samenvatten'
    _db.session.commit()
    assert ip.can_make_final(issue, organiser) and events.can_add_issue(event, organiser)
    assert events.can_step(event, organiser)
    _close(app, organiser, event)
    _db.session.expire_all()
    event, issue = _db.session.get(Event, event.id), _db.session.get(Issue, issue.id)
    assert not issues.is_open_now(issue) and not events.can_add_issue(event, organiser)
    assert not ip.can_make_final(issue, organiser) and not events.can_step(event, organiser)
    client = _client(app, organiser)
    assert _get(client, f'/events/{event.code}/volgende-fase')[0] == 404
    assert _get(client, f'/vraagstuk/{issue.id}')[0] == 200
    # The follow-up stays possible (in that phase).
    issue.phase = 'vervolg'
    _db.session.commit()
    assert issue_lifecycle.can_add_followup(issue, organiser)


# ── Closing during a vote ───────────────────────────────────────────────

def test_closing_during_the_vote_fixes_the_result(app, make_user, manual, monkeypatch):
    monkeypatch.setitem(app.config, 'PARTICIPANT_PROFILE', True)
    organiser, voter = make_user(organise=True), make_user()
    event, issue, proposal = _voting(organiser, final_vote=True)
    assert ip.voting_open(proposal)
    ip.cast_vote(proposal, voter, 'voor')
    _db.session.commit()
    status, page = _get(_client(app, organiser), f'/events/{event.code}/sluiten')
    assert 'De stemming sluit en de uitslag staat vast. Dit kun je niet terugdraaien.' in page
    assert 'gu-alert--warn' in page
    _close(app, organiser, event)
    _db.session.expire_all()
    issue, proposal = _db.session.get(Issue, issue.id), _db.session.get(ip.IssueProposal, proposal.id)
    assert issue.vote_stopped_at is not None and ip.vote_stopped(issue)
    assert not ip.voting_open(proposal) and ip.voting_over(proposal)
    stats = IssueParticipationStats.query.filter_by(issue_id=issue.id).one()
    frozen_at = stats.frozen_at
    assert frozen_at == issue.vote_stopped_at and stats.voters == 1
    # Open again: the vote stays closed.
    _reopen(app, organiser, event)
    _db.session.expire_all()
    issue, proposal = _db.session.get(Issue, issue.id), _db.session.get(ip.IssueProposal, proposal.id)
    assert issues.is_open_now(issue) and not ip.voting_open(proposal) and ip.voting_over(proposal)
    other = make_user()
    _req(_member(app, event, other), 'POST', f'/vraagstuk/{issue.id}/voorstel/{proposal.id}/stemmen',
         data={'choice': 'tegen'})
    assert ip.result(proposal)['votes'] if 'votes' in ip.result(proposal) else True
    assert ip.my_vote(proposal, other) is None
    # The next phase with a new vote: the stop does not apply there.
    assert events.step_forward(_db.session.get(Event, event.id), organiser) == 'samenvatten'
    _db.session.commit()
    issue = _db.session.get(Issue, issue.id)
    final = ip.create_final(issue, organiser, f'Samen {_uid()}')
    _db.session.commit()
    assert not ip.vote_stopped(issue) and ip.final_voting_end(final) is None and ip.voting_open(final)
    page = _get(_client(app, organiser), f'/vraagstuk/{issue.id}/voorstel/{final.id}')[1]
    assert 'Stemmen open' in page and 'Stemmen open tot' not in page
    # "Who voted" was frozen once: not again at the next phase.
    stats = IssueParticipationStats.query.filter_by(issue_id=issue.id).one()
    assert stats.frozen_at == frozen_at


def test_closing_during_the_summary_vote(app, make_user, manual):
    organiser = make_user(organise=True)
    event, issue, proposal = _voting(organiser, final_vote=True)
    events.step_forward(event, organiser)
    _db.session.commit()
    final = ip.create_final(issue, organiser, f'Samen {_uid()}')
    _db.session.commit()
    assert ip.voting_open(final) and ip.final_voting_end(final) is None
    assert 'gu-alert--warn' in _get(_client(app, organiser), f'/events/{event.code}/sluiten')[1]
    _close(app, organiser, event)
    _db.session.expire_all()
    issue, final = _db.session.get(Issue, issue.id), _db.session.get(ip.IssueProposal, final.id)
    assert ip.final_voting_end(final) == issue.vote_stopped_at
    assert not ip.voting_open(final) and ip.voting_over(final)
    _reopen(app, organiser, event)
    _db.session.expire_all()
    final = _db.session.get(ip.IssueProposal, final.id)
    assert ip.voting_over(final) and not ip.voting_open(final)
    # The next phase ends it too, without a stop: the end is the start of that phase.
    event2, issue2, _p = _voting(organiser, final_vote=True)
    events.step_forward(event2, organiser)
    _db.session.commit()
    final2 = ip.create_final(issue2, organiser, f'Samen {_uid()}')
    _db.session.commit()
    events.step_forward(_db.session.get(Event, event2.id), organiser)
    _db.session.commit()
    issue2 = _db.session.get(Issue, issue2.id)
    assert ip.final_voting_end(final2) == issue2.phase_started_at and ip.voting_over(final2)


def test_closing_without_a_vote_has_the_short_line(app, make_user, manual):
    organiser = make_user(organise=True)
    event = _event(organiser)
    _issue_in(event, organiser)
    _days(event, (-2, 2))
    page = _get(_client(app, organiser), f'/events/{event.code}/sluiten')[1]
    assert 'Deelnemers kunnen dan niet meer meedoen.' in page and 'gu-alert--warn' not in page


def test_an_online_issue_is_unchanged(app, make_user, manual):
    user = make_user()
    issue = issues.create({'title': f'Online {_uid()}', 'intro': 'Uitleg.', 'kind': 'online'}, user, lang='nl')
    _db.session.commit()
    issue.starts_at = datetime.utcnow() + timedelta(days=1)
    assert not issues.is_open_now(issue)
    issue.starts_at = datetime.utcnow() - timedelta(days=1)
    assert issues.is_open_now(issue)
    _db.session.rollback()


def test_the_menu_counts_30_days_from_closing(app, make_user, manual):
    organiser = make_user(organise=False)
    event = _event(make_user(organise=True))
    _days(event, (-24 * 60, -24 * 60 + 2))   # the last day 60 days ago, still open
    from app.models import EventParticipant
    _db.session.add(EventParticipant(event_id=event.id, user_id=organiser.id))
    _db.session.commit()
    with app.test_request_context():
        assert events.menu_entry(organiser) is not None
    event.closed_at = datetime.utcnow() - timedelta(days=31)
    _db.session.commit()
    with app.test_request_context():
        assert events.menu_entry(organiser) is None
    event.closed_at = datetime.utcnow() - timedelta(days=29)
    _db.session.commit()
    with app.test_request_context():
        assert events.menu_entry(organiser) is not None


# ── The transition ──────────────────────────────────────────────────────

def test_the_transition_once_per_brand(app, make_user, on, monkeypatch):
    organiser = make_user(organise=True)
    ended, running, planned, without = (_event(organiser) for _ in range(4))
    _days(ended, (-50, -48), (-30, -28))
    _days(running, (-2, 2))
    _days(planned, (20, 22))
    without.days = []
    # A summary vote at the ended event, running with its own end date.
    issue = _issue_in(ended, organiser)
    issue.final_vote = True
    issue.days_vote = 7
    issue_lifecycle.set_phase(issue, 'samenvatten', datetime.utcnow() - timedelta(days=1))
    _db.session.commit()
    final = ip.create_final(issue, organiser, f'Samen {_uid()}')
    final.created_at = datetime.utcnow() - timedelta(hours=20)
    _db.session.commit()
    planned_end = final.created_at + timedelta(days=7)
    # Without the switch nothing runs, and the days still decide.
    _db.session.query(AppSetting).filter_by(key=events.MANUAL_CLOSE_KEY).delete()
    _db.session.commit()
    from flask import g
    g.pop(events._MANUAL_CACHE, None)
    assert events.migrate_manual_close() is None
    assert _db.session.get(AppSetting, events.MANUAL_CLOSE_KEY) is None
    # With the switch but before the migration: still the days (no gap).
    monkeypatch.setitem(app.config, 'EVENT_MANUAL_CLOSE', True)
    assert not events.manual_close() and not events.open_now(ended)
    assert events.migrate_manual_close() >= 1
    _db.session.expire_all()
    rows = {e.id: _db.session.get(Event, e.id) for e in (ended, running, planned, without)}
    assert rows[ended.id].closed_at == events.last_end(rows[ended.id])
    assert all(rows[e.id].closed_at is None for e in (running, planned, without))
    assert events.manual_close() and not events.open_now(rows[ended.id]) and events.open_now(rows[running.id])
    # The running summary vote keeps its end date, without a stop.
    issue, final = _db.session.get(Issue, issue.id), _db.session.get(ip.IssueProposal, final.id)
    assert issue.vote_stopped_at is None and ip.final_voting_end(final) == planned_end
    assert ip.voting_open(final)
    # A second time changes nothing, also for an event that ended since.
    _days(rows[running.id], (-5, -3))
    assert events.migrate_manual_close() is None
    _db.session.expire_all()
    running_now = _db.session.get(Event, running.id)
    assert running_now.closed_at is None and events.open_now(running_now)
    assert _db.session.get(Event, ended.id).closed_at == events.last_end(_db.session.get(Event, ended.id))


# ── Two brands ──────────────────────────────────────────────────────────

def test_the_switch_per_brand(app, two_brands, monkeypatch):
    from app import tenants
    from tests.test_brand_texts import _settings
    monkeypatch.setitem(app.config, 'EVENTS', True)
    _settings(EVENT_MANUAL_CLOSE=True)
    with tenants.activate('test2'), app.app_context():
        events.migrate_manual_close()
        assert events.manual_close()
    with tenants.activate('gu'), app.app_context():
        assert not events.manual_close()


# ── A fixed number of queries ────────────────────────────────────────────

def test_queries_with_the_switch_on_and_off(app, make_user, manual, monkeypatch):
    """With the switch on at most one query more per page (the mark of the
    transition, once per request); off exactly as before."""
    from tests.test_proposal_queries import _count_queries
    organiser = make_user(organise=True)
    event = _event(organiser)
    _days(event, (-2, 2))
    issue = _issue_in(event, organiser)
    organiser_id = organiser.id
    paths = [f'/{event.code}', f'/events/{event.code}/beheer', f'/vraagstuk/{issue.id}', '/events']
    counts = {}
    for switch in (False, True):
        monkeypatch.setitem(app.config, 'EVENT_MANUAL_CLOSE', switch)
        client = _client(app, _db.session.get(type(organiser), organiser_id) if switch else organiser)
        for path in paths:
            _req(client, 'GET', path)
            _db.session.commit()
            _db.session.expunge_all()
            with _count_queries() as queries:
                assert _req(client, 'GET', path).status_code == 200
            counts[(path, switch)] = len(queries)
    print('\nevent page queries:', counts)
    for path in paths:
        assert counts[(path, True)] - counts[(path, False)] in (0, 1), counts
