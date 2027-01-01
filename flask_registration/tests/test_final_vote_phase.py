"""FINAL_VOTE_PHASE (docs/vraagstuk-ontwerp.md, docs/events.md): the summary
proposal first gets time for reactions and new versions, and the vote on it is
a phase of its own, 'eindstemming', between 'samenvatten' and 'vervolg'.

With the switch off nothing changes; what was made without the phase keeps the
vote inside 'samenvatten', and what was made with it keeps the phase, also
after the switch goes off. Every test makes its own users, issues and texts.
"""
import html
import json
import re
import uuid
from datetime import date, datetime, timedelta

import pytest
from sqlalchemy import event as sa_event

from app import (db as _db, digest, events, issue_lifecycle as lifecycle, issue_proposals as ip, issues, notifications,
                 phase_guide, phases)
from app.models import Event, EventDay, Issue, IssueFollow, IssueProposalVote, Notification
from tests.test_delete_issue import _clean_session  # noqa: F401  (autouse fixture)
from tests.test_events_manage import _event, _issue_in
from tests.test_issue_polish import _client, _issue, _req, _schedule, make_user  # noqa: F401  (fixture)

SIX = ('feiten', 'bijstellen', 'stemmen', 'samenvatten', 'eindstemming', 'vervolg')
OLD = ('feiten', 'bijstellen', 'stemmen', 'samenvatten', 'vervolg')
T0 = datetime(2026, 11, 2, 0, 0)      # the start of the phase samenvatten in the planned issues


@pytest.fixture
def switch(app, monkeypatch):
    monkeypatch.setitem(app.config, 'FINAL_VOTE_PHASE', True)
    monkeypatch.setitem(app.config, 'PROPOSAL_DIALOGUE', True)
    return lambda on: monkeypatch.setitem(app.config, 'FINAL_VOTE_PHASE', on)


@pytest.fixture
def at_event(app, switch, monkeypatch):
    monkeypatch.setitem(app.config, 'EVENTS', True)
    monkeypatch.setitem(app.config, 'EVENT_MANUAL_CLOSE', True)
    events.migrate_manual_close()


@pytest.fixture
def in_request(app):
    from flask import g
    with app.test_request_context():
        g.pop('_login_user', None)
        yield


def _u(text):
    return f'{text} {uuid.uuid4().hex[:8]}'


def _planned(user, **values):
    """An online issue with six phases whose phase samenvatten begins at T0, seven days each."""
    return _issue(_db, user, title=_u('Vraagstuk'), final_vote=True, **{**dict(
        starts_at=T0 - timedelta(days=21), adjust_starts_at=T0 - timedelta(days=14),
        vote_starts_at=T0 - timedelta(days=7), vote_ends_at=T0,
        final_vote_starts_at=T0 + timedelta(days=7), final_vote_ends_at=T0 + timedelta(days=14)), **values})


def _to(issue, *steps):
    for phase, start in steps:
        lifecycle.set_phase(issue, phase, start)
    _db.session.commit()


def _summarising(user, started=T0, **values):
    issue = _planned(user, **values)
    _to(issue, ('stemmen', T0 - timedelta(days=7)), ('samenvatten', started))
    return issue


def _final(issue, user, made=None):
    final = ip.create_final(issue, user, _u('Samenvatting'))
    if made is not None:
        final.created_at = made
    _db.session.flush()
    lifecycle.summary_made(issue, final)
    _db.session.commit()
    return final


def _page(app, path, user=None, lang='nl'):
    resp = _req(_client(app, user, lang), 'GET', path)
    return resp.status_code, html.unescape(resp.get_data(as_text=True))


def _text(page):
    page = re.sub(r'<(script|style|template)\b.*?</\1>', ' ', page, flags=re.S)
    return ' '.join(re.sub(r'<[^>]+>', ' ', page).split())


def _path(proposal):
    return f'/vraagstuk/{proposal.issue_id}/voorstel/{proposal.id}'


def _follow(issue, *users):
    for user in users:
        _db.session.add(IssueFollow(issue_id=issue.id, user_id=user.id))
    _db.session.commit()


def _notes(user, category=None):
    _db.session.expire_all()
    q = Notification.query.filter_by(user_id=user.id)
    return (q.filter_by(category=category) if category else q).order_by(Notification.id).all()


def _kinds(user):
    return [re.sub(r':20\d\d-.*', '', n.event_key.split(':', 2)[2]) for n in _notes(user) if n.event_key]


# ── A1: the phases ───────────────────────────────────────────────────────

def test_the_rules_of_the_list():
    assert phases.ALL == SIX and phases.BLOCKS == OLD
    assert phases.problem(SIX, phases.ALL) is None
    assert 'only with samenvatten' in phases.problem(('feiten', 'stemmen', 'eindstemming', 'vervolg'), phases.ALL)
    assert 'unknown' in phases.problem(SIX)        # not a choice of a brand
    assert len(phases.encode(SIX)) <= 60 and len('eindstemming') <= 12
    assert phases.for_object(None, True) == OLD and phases.for_object(','.join(OLD), True) == OLD
    assert phases.for_object(','.join(SIX), True) == SIX
    assert phases.for_object(','.join(SIX), False) == ('feiten', 'bijstellen', 'stemmen', 'vervolg')


def test_off_changes_nothing_and_on_only_what_is_new(app, make_user, switch):
    user = make_user()
    switch(False)
    before = _issue(_db, user, title=_u('Oud'), final_vote=True)
    assert before.phase_set == ','.join(OLD)
    empty = _issue(_db, user, title=_u('Leeg'), final_vote=True)
    empty.phase_set = None
    switch(True)
    new = _issue(_db, user, title=_u('Nieuw'), final_vote=True)
    short = _issue(_db, user, title=_u('Kort'), final_vote=False)
    assert (before.phases, empty.phases, new.phases) == (OLD, OLD, SIX)
    assert short.phases == ('feiten', 'bijstellen', 'stemmen', 'vervolg')
    switch(False)
    assert new.phases == SIX and before.phases == OLD


def test_the_name_of_the_voting_phase(app, switch):
    from app import i18n
    with app.test_request_context():
        for on, nl, forum in ((True, 'Stemmen voorstellen', 'Stemmen'), (False, 'Stemmen', 'Stemmen')):
            switch(on)
            with i18n.force('nl'):
                assert lifecycle.phase_name('stemmen') == nl and lifecycle.phase_name('stemmen', forum=True) == forum
                assert lifecycle.quoted_phase('eindstemming') == '‘Eindstemming’'


def test_the_phase_bar_in_order_with_dates(app, make_user, switch):
    user = make_user()
    issue = _planned(user)
    status, page = _page(app, f'/vraagstuk/{issue.id}')
    bar = page.split('gu-phasebar gu-phasebar--long"')[1].split('</ol>')[0]
    titles = [re.sub(r'<span.*', '', t) for t in re.findall(r'data-step="\d">([^\n]*?)</span>', bar)]
    assert status == 200 and [t.split('<')[0] for t in titles] == [
        'Voorstellen maken', 'Voorstellen aanpassen', 'Stemmen voorstellen', 'Samenvattend voorstel', 'Eindstemming',
        'Vervolg']
    text = _text(bar)
    assert '2 nov tot 9 nov 2026' in text and '9 nov tot 16 nov 2026' in text, text


# ── A2: the planning in the form ─────────────────────────────────────────

def _form(**over):
    days = {name: (date.today() + timedelta(days=n)).isoformat() for name, n in (
        ('starts_at', 0), ('adjust_starts_at', 7), ('vote_starts_at', 14), ('vote_ends_at', 20),
        ('summary_starts_at', 21), ('final_vote_starts_at', 28), ('final_vote_ends_at', 34))}
    times = {'vote_ends_at': '23:59', 'final_vote_ends_at': '23:59'}
    data = {'title': _u('Gepland'), 'intro': 'Uitleg.', 'kind': 'online', 'area_scope': 'world', 'show_interim': '1',
            'final_vote': '1'}
    for name, day in days.items():
        data[f'{name}_date'], data[f'{name}_time'] = day, times.get(name, '00:00')
    data.update(over)
    return data


def test_the_form_has_the_checkbox_above_the_planning(app, make_user, switch):
    user = make_user()
    page = _page(app, '/gesprekken/nieuw', user)[1]
    planning = page.split('id="onlineFields"')[1].split('id="rulesFields"')[0]
    rules = page.split('id="rulesFields"')[1].split('id="newFacts"')[0]
    assert 'name="final_vote"' in planning and 'name="final_vote"' not in rules
    assert planning.index('name="final_vote"') < planning.index('name="starts_at_date"')
    labels = re.findall(r'<label for="(\w+)_date">([^<]+)</label>', planning)
    assert labels == [('starts_at', 'Voorstellen maken'), ('adjust_starts_at', 'Voorstellen aanpassen'),
                      ('vote_starts_at', 'Stemmen voorstellen'), ('vote_ends_at', 'Stemmen sluit'),
                      ('summary_starts_at', 'Samenvattend voorstel'), ('final_vote_starts_at', 'Eindstemming'),
                      ('final_vote_ends_at', 'Eindstemming sluit')]
    assert planning.count('gu-schedule__row--summary') == 3 and planning.count('gu-schedule__row--plain') == 1
    schedule = issues.default_schedule(date(2026, 1, 1), summary=True)
    assert schedule['vote_ends_at'] == ('2026-02-02', '23:59')
    assert (schedule['summary_starts_at'], schedule['final_vote_starts_at'], schedule['final_vote_ends_at']) == (
        ('2026-02-03', '00:00'), ('2026-02-10', '00:00'), ('2026-02-16', '23:59'))
    switch(False)
    page = _page(app, '/gesprekken/nieuw', user)[1]
    assert 'name="final_vote"' in page.split('id="rulesFields"')[1] and 'summary_starts_at' not in page


def test_the_planning_is_stored(app, make_user, switch):
    client = _client(app, make_user())
    data = _form()
    assert _req(client, 'POST', '/gesprekken/nieuw', data=data).status_code in (302, 303)
    issue = Issue.query.filter_by(title=data['title']).one()
    days = [issues.to_local(getattr(issue, f)).strftime('%H:%M') for f in (
        'vote_ends_at', 'final_vote_starts_at', 'final_vote_ends_at')]
    assert days == ['00:00', '00:00', '23:59'] and issue.phases == SIX
    assert issues.to_local(issue.vote_ends_at).date().isoformat() == data['summary_starts_at_date']
    plan = issue.plan()
    assert plan['stemmen'][1] == plan['samenvatten'][0] == issue.vote_ends_at
    assert plan['eindstemming'] == (issue.final_vote_starts_at, issue.final_vote_ends_at)
    # Without the summary proposal: the four moments of before, and no moments of a final vote.
    data = _form(final_vote='', final_vote_starts_at_date='onzin')
    _req(client, 'POST', '/gesprekken/nieuw', data=data)
    plain = Issue.query.filter_by(title=data['title']).one()
    assert plain.final_vote_starts_at is None and plain.final_vote_ends_at is None and 'eindstemming' not in plain.phases
    assert issues.to_local(plain.vote_ends_at).strftime('%H:%M') == '23:59'


@pytest.mark.parametrize('field, earlier', [
    ('summary_starts_at', 'vote_starts_at'), ('final_vote_starts_at', 'summary_starts_at'),
    ('final_vote_ends_at', 'final_vote_starts_at')])
def test_an_error_at_the_field_itself_and_the_values_stay(app, make_user, switch, field, earlier):
    client = _client(app, make_user())
    data = _form()
    data[f'{field}_date'], data[f'{field}_time'] = data[f'{earlier}_date'], data[f'{earlier}_time']
    resp = _req(client, 'POST', '/gesprekken/nieuw', data=data)
    assert resp.status_code == 303
    page = html.unescape(_req(client, 'GET', resp.headers['Location']).get_data(as_text=True))
    row = page.split(f'<label for="{field}_date">')[1].split('</div>')[0]
    assert 'Dit moment moet na het vorige komen.' in row and f'value="{data[field + "_date"]}"' in row
    assert re.search(r'name="final_vote" value="1" checked', page)
    assert page.count('Dit moment moet na het vorige komen.') == 1
    assert Issue.query.filter_by(title=data['title']).first() is None


# ── A3: the phase of the summary proposal ────────────────────────────────

def test_reactions_and_new_versions_before_any_vote(app, make_user, switch):
    host, other, moderator = make_user(), make_user(), make_user('moderator')
    issue = _summarising(host)
    deadline = issue.phase_deadline
    final = _final(issue, host)
    assert issue.phase_deadline == deadline == T0 + timedelta(days=7)     # the planning does not move
    assert not ip.voting_open(final) and not ip.voting_over(final) and ip.final_voting_end(final) is None
    assert ip.status(final, 0) == ('zonder', None)
    client = _client(app, host)
    for n in (2, 3):
        statement = _u('Nieuwe samenvatting')
        assert _req(client, 'POST', f'{_path(final)}/bijstellen', data={'statement': statement}).status_code == 302
        _db.session.expire_all()
        assert ip.current_version(final) == n and final.statement == statement
    # Online only the initiator: not another member, not a moderator, not a suspended initiator.
    for user in (other, moderator):
        assert not ip.can_revise(final, user)
        assert _req(_client(app, user), 'POST', f'{_path(final)}/bijstellen', data={'statement': 'X'}).status_code == 403
    assert not ip.can_make_final(issue, host)     # there is one
    page = _page(app, _path(final), host)[1]
    assert 'gu-pv__revisebtn' in page and 'id="stemming"' not in page
    assert 'gu-pv__revisebtn' not in _page(app, _path(final), other)[1]
    for path in (_path(final), f'/vraagstuk/{issue.id}'):
        text = _text(_page(app, path, other)[1])
        assert 'Verworpen' not in text and 'Stemmen open' not in text, path
    vote = _req(_client(app, other), 'POST', f'{_path(final)}/stemmen', data={'choice': 'voor'})
    assert vote.status_code == 403
    body = _u('Reactie')
    _req(_client(app, other), 'POST', f'/forum/{issue.thread_id}', data={'body': body, 'issue_proposal_id': final.id})
    assert body in _page(app, _path(final), host)[1]


def test_a_suspended_initiator_cannot_adjust(app, make_user, switch):
    host = make_user()
    issue = _summarising(host)
    final = _final(issue, host)
    statement = final.statement
    host.suspended_until = datetime.utcnow() + timedelta(days=3)
    _db.session.commit()
    resp = _req(_client(app, host), 'POST', f'{_path(final)}/bijstellen', data={'statement': 'Toch anders'})
    _db.session.expire_all()
    assert resp.status_code in (302, 303, 403) and final.statement == statement


def test_a_new_version_is_told_like_any_other(app, make_user, switch, in_request):
    host, fan = make_user(), make_user()
    issue = _summarising(host, started=datetime.utcnow() - timedelta(hours=1))
    final = _final(issue, host)
    from app.models import Post
    _db.session.add(Post(thread_id=issue.thread_id, user_id=fan.id, author_name='', author_username=fan.username,
                         body='Ik mis iets.', source_lang='nl', issue_proposal_id=final.id, proposal_version=1))
    _db.session.commit()
    ip.revise(final, _u('Beter'), None)
    rows = notifications.notify_new_version(final, host.id)
    _db.session.commit()
    assert [r.user_id for r in rows] == [fan.id]
    kinds = {c['type']: c for c in lifecycle.changes(issue, datetime.utcnow() - timedelta(hours=2))}
    assert kinds['voorstel_aangepast']['statements'] == [final.statement]


# ── A4: the final vote ───────────────────────────────────────────────────

def test_the_final_vote_runs_from_the_start_to_the_end_of_its_phase(app, make_user, switch):
    host, voter = make_user(), make_user('moderator')
    issue = _summarising(host)
    final = _final(issue, host, made=T0 + timedelta(days=1))
    start, end = T0 + timedelta(days=7), T0 + timedelta(days=14)
    assert 'id="intrekken"' in _page(app, _path(final), host)[1]
    assert not lifecycle.advance(issue, start - timedelta(minutes=1))
    assert lifecycle.advance(issue, start + timedelta(minutes=40))
    _db.session.commit()
    assert (issue.phase, issue.phase_started_at, issue.phase_deadline) == ('eindstemming', start, end)
    last_day = issues.to_local(end - timedelta(seconds=1)).date()
    assert issue.voting_close == (last_day, False)   # under the title: the day the final vote closes
    assert ip.voting_open(final, now=start + timedelta(hours=1)) and not ip.voting_open(final, now=end)
    assert ip.final_voting_end(final) == end and ip.voting_over(final, now=end)
    assert not ip.can_revise(final, host) and not ip.can_make_final(issue, host)
    assert _req(_client(app, host), 'POST', f'{_path(final)}/bijstellen', data={'statement': 'Laat'}).status_code == 403
    # Nor withdraw it, with the votes on it.
    assert not issues.can_delete_proposal(host, final) and 'id="intrekken"' not in _page(app, _path(final), host)[1]
    assert _req(_client(app, host), 'POST', f'{_path(final)}/verwijderen',
                data={'confirm_title': final.statement}).status_code == 403
    # On the clock of now: the vote through the page.
    issue.phase_deadline = datetime.utcnow() + timedelta(days=2)
    _db.session.commit()
    page = _page(app, _path(final), voter)[1]
    assert 'id="voteTitle">Eindstemming<' in page and 'gu-pv__revisebtn' not in page
    assert _req(_client(app, voter), 'POST', f'{_path(final)}/stemmen', data={'choice': 'voor'}).status_code == 302
    assert IssueProposalVote.query.filter_by(proposal_id=final.id).count() == 1
    issue.phase_deadline = end
    _db.session.commit()
    assert lifecycle.advance(issue, end + timedelta(minutes=5))
    _db.session.commit()
    assert issue.phase == 'vervolg' and ip.final_voting_end(final) == end
    assert ip.status(final, 0)[0] == 'aangenomen' and 'Aangenomen' in _text(_page(app, _path(final), host)[1])


def test_a_missed_tick_catches_up_with_the_planned_moments(app, make_user, switch):
    host = make_user()
    issue = _planned(host)
    _to(issue, ('stemmen', T0 - timedelta(days=7)))
    final = _final(issue, host, made=T0 + timedelta(days=1))
    assert lifecycle.advance(issue, T0 + timedelta(days=30))
    assert (issue.phase, issue.phase_started_at) == ('vervolg', T0 + timedelta(days=14))
    assert (issue.final_vote_starts_at, issue.final_vote_ends_at) == (T0 + timedelta(days=7), T0 + timedelta(days=14))
    assert ip.voting_over(final) and not lifecycle.advance(issue, T0 + timedelta(days=60))


@pytest.mark.parametrize('hidden', [False, True])
def test_without_a_visible_summary_proposal_straight_to_the_follow_up(app, make_user, switch, hidden):
    host = make_user()
    issue = _summarising(host)
    final = _final(issue, host) if hidden else None
    if final:
        final.hidden_at = datetime.utcnow()
        _db.session.commit()
    assert lifecycle.next_phase(issue) == 'vervolg'
    assert lifecycle.advance(issue, T0 + timedelta(days=7, minutes=20))
    _db.session.commit()
    assert (issue.phase, issue.phase_started_at) == ('vervolg', T0 + timedelta(days=7))
    assert 'eindstemming' not in issue.plan()
    types = {c['type'] for c in lifecycle.changes(issue, T0 + timedelta(days=6), T0 + timedelta(days=8))}
    assert types == {'issue_vervolg'}
    if final:      # shown again later: no vote was held, so no result
        final.hidden_at = None
        _db.session.commit()
        assert not ip.voting_over(final) and ip.status(final, 0) == ('zonder', None)
        assert 'Verworpen' not in _text(_page(app, f'/vraagstuk/{issue.id}', host)[1])


def test_the_initiator_steps_on_early(app, make_user, switch):
    host = make_user()
    now = datetime.utcnow()
    issue = _summarising(host, started=now - timedelta(days=1), final_vote_starts_at=now + timedelta(days=5),
                         final_vote_ends_at=now + timedelta(days=12))
    final = _final(issue, host)
    client = _client(app, host)
    assert _req(client, 'POST', f'/vraagstuk/{issue.id}/volgende-fase').status_code == 302
    _db.session.expire_all()
    assert issue.phase == 'eindstemming' and ip.voting_open(final)
    assert issue.phase_deadline == issue.final_vote_ends_at == now + timedelta(days=12)
    _req(client, 'POST', f'/vraagstuk/{issue.id}/volgende-fase')
    _db.session.expire_all()
    assert issue.phase == 'vervolg' and ip.voting_over(final)
    assert abs(ip.final_voting_end(final) - issue.phase_started_at) < timedelta(seconds=1)
    # Open again: a new round, without the old moments.
    lifecycle.reopen(issue)
    _db.session.commit()
    assert issue.final_vote_starts_at is None and ip.status(final, 0) == ('zonder', None)


def test_an_old_running_vote_keeps_its_end_and_its_result(app, make_user, switch):
    host = make_user()
    switch(False)
    issue = _issue(_db, host, title=_u('Oud'), final_vote=True, days_vote=7)
    now = datetime.utcnow()
    _to(issue, ('samenvatten', now - timedelta(days=3)))
    final = _final(issue, host, made=now - timedelta(days=2))
    end = final.created_at + timedelta(days=7)
    assert issue.phase_deadline == end
    for stored in (issue.phase_set, None):
        issue.phase_set = stored
        switch(True)
        assert ip.voting_open(final) and ip.final_voting_end(final) == end and not ip.can_revise(final, host)
        assert ip.status(final, 0) == ('ultiem_stemmen', end) and lifecycle.next_phase(issue) == 'vervolg'
    _db.session.add(IssueProposalVote(proposal_id=final.id, user_id=host.id, choice='voor'))
    assert lifecycle.advance(issue, end + timedelta(hours=1))
    _db.session.commit()
    assert issue.phase == 'vervolg' and issue.phase_started_at == end and ip.result(final)['adopted']


def test_the_migration_of_the_old_vote_leaves_the_new_phase_alone(app, make_user, switch):
    host = make_user()
    issue = _summarising(host)
    final = _final(issue, host)
    _to(issue, ('eindstemming', datetime.utcnow() - timedelta(days=1)), ('vervolg', datetime.utcnow()))
    lifecycle.migrate_summary_phase()
    _db.session.expire_all()
    assert issue.phase == 'vervolg' and ip.voting_over(final)


def test_the_columns_come_once(app):
    from sqlalchemy import inspect, text
    from app import _migrate_columns
    with _db.engine.connect() as conn:
        for column in ('final_vote_starts_at', 'final_vote_ends_at'):
            conn.execute(text(f'ALTER TABLE issues DROP COLUMN {column}'))
        conn.commit()
    for _again in range(2):
        _migrate_columns()
        names = [c['name'] for c in inspect(_db.engine).get_columns('issues')]
        assert names.count('final_vote_starts_at') == names.count('final_vote_ends_at') == 1


# ── A5: events ───────────────────────────────────────────────────────────

def _running(organiser, titles=1, phase='samenvatten'):
    event = _event(organiser)
    now = datetime.utcnow().replace(second=0, microsecond=0)
    event.days = [EventDay(starts_at=now - timedelta(hours=2), ends_at=now + timedelta(hours=4))]
    event.final_vote = True
    _db.session.commit()
    made = [_issue_in(event, organiser) for _n in range(titles)]
    for step in ('bijstellen', 'stemmen', 'samenvatten')[:('bijstellen', 'stemmen', 'samenvatten').index(phase) + 1]:
        for issue in made:
            lifecycle.set_phase(issue, step, now - timedelta(minutes=40))
        event.phase = step
    _db.session.commit()
    return event, made


def _step(app, user, event):
    return _req(_client(app, user), 'POST', f'/events/{event.code}/volgende-fase')


def test_an_event_steps_to_the_final_vote_and_passes_over_what_has_no_summary(app, make_user, at_event, in_request):
    organiser, fan, moderator, member = make_user(organise=True), make_user(), make_user('moderator'), make_user()
    event, (one, two, three) = _running(organiser, 3)
    assert event.phases == SIX and one.phases == SIX
    for user in (organiser, moderator):
        assert ip.can_make_final(one, user)
    assert not ip.can_make_final(one, member)
    final, hidden = _final(one, organiser), _final(two, organiser)
    assert ip.can_revise(final, moderator) and not ip.can_revise(final, member)
    hidden.hidden_at = datetime.utcnow()
    _db.session.commit()
    _follow(three, fan)
    page = _text(_page(app, f'/events/{event.code}/volgende-fase', organiser)[1])
    assert 'De tekst van het samenvattende voorstel ligt dan vast. Dit kun je niet terugdraaien.' in page
    assert '2 vraagstukken hebben geen samenvattend voorstel en gaan naar ‘Vervolg’.' in page
    assert _step(app, organiser, event).status_code == 303
    _db.session.expire_all()
    assert event.phase == 'eindstemming' and [i.phase for i in (one, two, three)] == ['eindstemming', 'vervolg', 'vervolg']
    assert ip.voting_open(final) and ip.final_voting_end(final) is None
    started = three.phase_started_at
    notifications.emit_tick()
    page = _text(_page(app, f'/events/{event.code}/volgende-fase', organiser)[1])
    assert 'De eindstemming sluit en de uitslag staat vast. Dit kun je niet terugdraaien.' in page
    assert 'geen samenvattend voorstel' not in page
    _step(app, organiser, event)
    _db.session.expire_all()
    assert event.phase == 'vervolg' and one.phase == 'vervolg' and three.phase_started_at == started
    assert ip.voting_over(final) and not ip.voting_over(hidden)
    notifications.emit_tick()
    assert _kinds(fan) == ['phase:vervolg']      # once, also after the step of the event


def test_one_issue_without_a_summary_in_the_singular(app, make_user, at_event):
    organiser = make_user(organise=True)
    event, (one, two) = _running(organiser, 2)
    _final(one, organiser)
    page = _text(_page(app, f'/events/{event.code}/volgende-fase', organiser)[1])
    assert '1 vraagstuk heeft geen samenvattend voorstel en gaat naar ‘Vervolg’.' in page


def test_a_new_issue_in_the_final_vote_of_an_event(app, make_user, at_event):
    organiser = make_user(organise=True)
    event, (one,) = _running(organiser)
    _final(one, organiser)
    _step(app, organiser, event)
    _db.session.expire_all()
    late = _issue_in(event, organiser)
    assert late.phase == 'vervolg' and late.phases == event.phases == SIX


def test_closing_the_event_in_both_phases(app, make_user, at_event):
    organiser = make_user(organise=True)
    event, (issue,) = _running(organiser)
    final = _final(issue, organiser)
    client = _client(app, organiser)
    # During the summary proposal no vote runs: nothing stops, and it goes on after opening again.
    page = _text(_page(app, f'/events/{event.code}/sluiten', organiser)[1])
    assert 'De stemming sluit en de uitslag staat vast.' not in page
    _req(client, 'POST', f'/events/{event.code}/sluiten')
    _db.session.expire_all()
    assert issue.vote_stopped_at is None and not ip.can_revise(final, organiser) and not ip.voting_over(final)
    _req(client, 'POST', f'/events/{event.code}/weer-openen')
    _db.session.expire_all()
    assert ip.can_revise(final, organiser)
    _step(app, organiser, event)
    page = _text(_page(app, f'/events/{event.code}/sluiten', organiser)[1])
    assert 'De stemming sluit en de uitslag staat vast. Dit kun je niet terugdraaien.' in page
    _req(client, 'POST', f'/events/{event.code}/sluiten')
    _db.session.expire_all()
    stopped = issue.vote_stopped_at
    assert stopped is not None and ip.voting_over(final) and ip.final_voting_end(final) == stopped
    _req(client, 'POST', f'/events/{event.code}/weer-openen')
    _db.session.expire_all()
    assert not ip.voting_open(final) and ip.voting_over(final)
    _step(app, organiser, event)
    _db.session.expire_all()
    assert issue.phase == 'vervolg' and ip.final_voting_end(final) == stopped


def test_an_old_event_keeps_its_phases(app, make_user, at_event, switch):
    organiser = make_user(organise=True)
    switch(False)
    event, (issue,) = _running(organiser)
    switch(True)
    final = _final(issue, organiser)
    assert event.phases == issue.phases == OLD and ip.voting_open(final)
    assert _issue_in(event, organiser).phases == OLD
    assert events.next_phase(event) == 'vervolg'


# ── A6: notifications and the summary ────────────────────────────────────

def _quiet(*users):
    for user in users:
        user.summary_frequency = 'off'
    _db.session.commit()


def test_who_hears_what_and_once(app, make_user, switch, in_request):
    host, fan, off = make_user(), make_user(), make_user()
    off.notif_prefs = json.dumps({'gevolgd': {'app': False, 'email': False}, 'uitslag': {'app': False, 'email': False}})
    _quiet(host, fan, off)
    now = datetime.utcnow()
    issue = _summarising(host, started=now - timedelta(minutes=50), final_vote_starts_at=now + timedelta(days=7),
                         final_vote_ends_at=now + timedelta(days=14))
    notifications.emit_tick()
    _follow(issue, host, fan, off)
    final = _final(issue, host)
    for _again in range(2):
        notifications.emit_tick()
    placed = [n for n in _notes(fan) if 'ultiem_placed' in n.event_key]
    assert len(placed) == 1 and placed[0].category == 'gevolgd'
    text, url = notifications.notification_line(placed[0], 'nl')
    assert text == f'Het samenvattende voorstel bij ‘{issue.title}’ staat open voor reacties.' and url.endswith(_path(final))
    assert not [n for n in _notes(host) if 'ultiem' in n.event_key] and not _notes(off)
    # Read by opening the proposal, not by opening the issue.
    notifications.mark_read_for_issue(fan, issue.id)
    _db.session.refresh(placed[0])
    assert placed[0].read_at is None
    notifications.mark_read_for_proposal(fan, final.id)
    _db.session.refresh(placed[0])
    assert placed[0].read_at is not None
    before = len(_notes(fan))
    lifecycle.step_forward(issue)
    _db.session.commit()
    for _again in range(2):
        notifications.emit_tick()
    new = _notes(fan)[before:]
    assert len(new) == 1 and 'ultiem_open' in new[0].event_key      # one for this transition
    assert notifications.notification_line(new[0], 'nl')[0] == f'De eindstemming over ‘{issue.title}’ is begonnen.'
    assert [n.category for n in _notes(host) if ':eindstemming:' in n.event_key or 'ultiem_open' in n.event_key] == ['voorstel']
    lifecycle.step_forward(issue)
    _db.session.commit()
    for _again in range(2):
        notifications.emit_tick()
    for user in (fan, host):
        assert len([n for n in _notes(user, 'uitslag') if 'ultiem_result' in n.event_key]) == 1
    assert not _notes(off)


def test_at_an_event_one_notification_and_one_result(app, make_user, at_event, in_request):
    organiser, fan = make_user(organise=True), make_user()
    _quiet(organiser, fan)
    event, (issue,) = _running(organiser)
    _req(_client(app, fan), 'GET', f'/{event.code}')
    events.join(event, fan)
    _db.session.commit()
    _follow(issue, fan)
    _final(issue, organiser)
    _step(app, organiser, event)
    notifications.emit_tick()
    about = [n for n in _notes(fan) if 'eindstemming' in n.event_key or 'ultiem_open' in n.event_key]
    assert [n.category for n in about] == ['event']
    _req(_client(app, organiser), 'POST', f'/events/{event.code}/sluiten')
    notifications.emit_tick()
    _req(_client(app, organiser), 'POST', f'/events/{event.code}/weer-openen')
    _step(app, organiser, event)
    notifications.emit_tick()
    assert len([n for n in _notes(fan, 'uitslag') if 'ultiem_result' in n.event_key]) == 1


def test_the_lines_of_the_summary(app, make_user, switch):
    from flask import render_template
    from app import i18n
    host = make_user()
    now = datetime.utcnow()
    issue = _summarising(host, started=now - timedelta(hours=2), final_vote_starts_at=now + timedelta(days=7),
                         final_vote_ends_at=now + timedelta(days=14))
    final = _final(issue, host)

    def lines():
        changes = lifecycle.changes(issue, now - timedelta(hours=1))
        with app.test_request_context(), i18n.force('nl'):
            return _text(html.unescape(render_template('forum/_digest_items.html', base='', items=[
                {'issue_id': issue.id, 'thread_id': 1, 'title': 'T', 'changes': changes, 'new_posts': 0,
                 'new_facts': 0}])))
    assert f'Samenvattend voorstel ‘{final.statement}’: open voor reacties' in lines()
    lifecycle.step_forward(issue)
    _db.session.commit()
    assert f'Samenvattend voorstel ‘{final.statement}’: stemmen open tot' in lines()
    assert 'De fase' not in lines()


# ── A7: the block Now, What can you do?, Next ────────────────────────────

def test_the_guide_in_both_phases(app, make_user, switch, monkeypatch):
    from app import i18n
    monkeypatch.setattr(phase_guide, 'enabled', lambda: True)
    host, member = make_user(), make_user('moderator')
    issue = _summarising(host)

    def block(user, **rights):
        with app.test_request_context(), i18n.force('nl'):
            return phase_guide.guide(issue, user, **rights)
    made = block(host, final=True, talk=True)
    assert made['total'] == 6 and 'nog één keer' not in made['text'] and made['next'] == (
        'Eindstemming', 'Over het samenvattende voorstel wordt gestemd.')
    assert 'Samenvattend voorstel doen' in [a for a, _l in made['actions']]
    _final(issue, host)
    _db.session.expire_all()
    actions = [a for a, _l in block(host, talk=True)['actions']]
    assert 'Pas het samenvattende voorstel aan' in actions and 'Samenvattend voorstel doen' not in actions
    actions = [a for a, _l in block(member, talk=True)['actions']]
    assert 'Reageer op het samenvattende voorstel' in actions and 'Pas het samenvattende voorstel aan' not in actions
    _to(issue, ('eindstemming', datetime.utcnow()))
    voting = block(member, talk=True, voting_right={'can_vote': True})
    assert voting['title'] == 'Eindstemming' and len(voting['actions']) == 2
    assert [a for a, _l in block(member, talk=True)['actions']] == ['Lees het samenvattende voorstel']


# ── A fixed number of queries ────────────────────────────────────────────

def _count(fn):
    seen = []
    def note(*args):
        seen.append(args[2])
    sa_event.listen(_db.engine, 'before_cursor_execute', note)
    try:
        fn()
    finally:
        sa_event.remove(_db.engine, 'before_cursor_execute', note)
    return len(seen)


def test_the_confirmation_and_the_phase_list_take_a_fixed_number_of_queries(app, make_user, at_event):
    organiser = make_user(organise=True)
    event, made = _running(organiser, 2)
    for issue in made:
        _final(issue, organiser)
    path = f'/events/{event.code}/volgende-fase'
    client = _client(app, organiser)
    _req(client, 'GET', path)
    _db.session.expire_all()
    first = _count(lambda: events.without_summary(_db.session.get(Event, event.id)))
    for _n in range(3):
        _final(_issue_in(event, organiser), organiser)
    _db.session.expire_all()
    assert _count(lambda: events.without_summary(_db.session.get(Event, event.id))) == first
    ids = [i.id for i in event.issues]
    assert _count(lambda: ip.with_summary(ids)) == 1
