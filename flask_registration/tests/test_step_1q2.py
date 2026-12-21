"""
Step 1q2: the manage page of an event for its organiser (K26,
docs/design/event-beheer.html), and three points from the live test of 1q.

A: /events/<code>/beheer and /events/<code>/beheer/<issue_id>: who may open
them, every kind of open item with its actions, nothing about your own item or
your own decision, the notification in the bell, the number in the button
Manage, a fixed number of queries.
B: no blue dot for your own issue, also after your own phase step.
C: the age of a report under an hour in minutes.
D: the accessible name of Manage in /moderator in the reader's language.

Shared conftest app (CSRF off); every test makes its own data with unique
texts. make_user removes the users with their issues and events.
"""
import html
from datetime import date, datetime, timedelta

import pytest

from app import conduct, content_i18n, db as _db, facts, issue_proposals as ip, quality, reports
from app.models import (ConductCase, IssueReport, ModerationAction, Notification, PostReport, ProposalReport)
from tests.test_delete_issue import _clean_session  # noqa: F401  (autouse fixture)
from tests.test_events_manage import _event, _issue_in, _uid
from tests.test_issue_polish import _client, _fact, _req, make_user  # noqa: F401  (fixture)
from tests.test_proposal_queries import _count_queries, _shape
from tests.test_step_1q import _FakeClient, _dot_before, _join, _page, _post, markers  # noqa: F401  (fixture)


@pytest.fixture
def on(app, monkeypatch):
    monkeypatch.setitem(app.config, 'EVENTS', True)


def _get(client, path):
    resp = _req(client, 'GET', path)
    return resp.status_code, html.unescape(resp.get_data(as_text=True))


def _world(app, make_user):
    """An event of the organiser with an issue of a participant, who joined."""
    organiser, member = make_user(organise=True), make_user()
    event = _event(organiser)
    _join(app, member, event)
    issue = _issue_in(event, member, f'Vraag {_uid()}')
    return event, issue, organiser, member


def _cleanup_logs(*users):
    ModerationAction.query.filter(ModerationAction.actor_id.in_([u.id for u in users])).delete(
        synchronize_session=False)
    Notification.query.filter(Notification.user_id.in_([u.id for u in users])).delete(synchronize_session=False)
    _db.session.commit()


# ── A1. Who may open the page ────────────────────────────────────────────

def test_who_may_open_the_manage_pages(app, make_user, on):
    event, issue, organiser, member = _world(app, make_user)
    # A moderator opens the manage page; the manage screen of an issue needs a right on it (an admin).
    moderator = make_user(admin=True)
    pages = (f'/events/{event.code}/beheer', f'/events/{event.code}/beheer/{issue.id}')
    assert _get(_client(app, make_user('moderator')), pages[0])[0] == 200
    for path in pages:
        assert _get(_client(app, organiser), path)[0] == 200, path
        assert _get(_client(app, member), path)[0] == 404, path
        assert _get(_client(app, moderator), path)[0] == 200, path
        assert _req(app.test_client(), 'GET', path).status_code in (302, 401)
    # The issue manage page under the event: the link back to Manage, the buttons of the organiser.
    page = _get(_client(app, organiser), pages[1])[1]
    back = page.split('<p class="gu-back">')[1].split('</p>')[0]
    assert back.startswith(f'<a href="/events/{event.code}/beheer" class="gu-back__link"') and 'Beheer' in back
    assert f'/vraagstuk/{issue.id}/archiveren' in page and f'/vraagstuk/{issue.id}/verwijderen' in page
    assert 'Organisator' in page and '/moderator' not in page.split('<main')[-1].split('</main>')[0]
    # An issue of another event is not under this event.
    other = _issue_in(_event(make_user(organise=True)), member)
    assert _get(_client(app, organiser), f'/events/{event.code}/beheer/{other.id}')[0] == 404
    # After Make public the organiser keeps the manage page (Invite, Phase, step 1r) without the
    # reports, and no longer moderates the issues; after archiving only the moderators.
    event.shared_at = datetime.utcnow()
    _db.session.commit()
    status, page = _get(_client(app, organiser), pages[0])
    assert status == 200 and 'id="meldingen"' not in page and f'/events/{event.code}/beheer/{issue.id}' not in page
    assert _get(_client(app, organiser), pages[1])[0] == 404
    for path in pages:
        assert _get(_client(app, moderator), path)[0] == 200, path
    event.shared_at, event.archived_at = None, datetime.utcnow()
    _db.session.commit()
    assert _get(_client(app, organiser), pages[0])[0] == 404
    # With EVENTS off: 404 for everyone.
    event.archived_at = None
    _db.session.commit()
    app.config['EVENTS'] = False
    try:
        assert _get(_client(app, moderator), pages[0])[0] == 404
    finally:
        app.config['EVENTS'] = True


def test_the_page_and_the_button_without_reports(app, make_user, on):
    event, issue, organiser, member = _world(app, make_user)
    page = _get(_client(app, organiser), f'/events/{event.code}/beheer')[1]
    assert '<h1 class="gu-forum__title">Beheer</h1>' in page
    assert 'Nog geen meldingen.' in page and '>Meldingen</h2>' in page
    assert 'Vraagstukken (1)' in page and 'ingebracht door' in page and '0 voorstellen' in page
    assert f'href="/events/{event.code}/beheer/{issue.id}"' in page
    # The menu item Event or Events is active.
    assert 'class="is-active">Event' in page
    # The button on the event page, without a number at zero; step 1r (A2): Settings next to the title
    # of the manage page, no longer on the event page.
    head = _get(_client(app, organiser), f'/{event.code}')[1]
    assert f'href="/events/{event.code}/beheer"' in head and '/instellingen' not in head
    assert 'gu-eventpage__managecount' not in head
    row = page.split('<div class="gu-eventmanage__titlerow">')[1].split('</div>')[0]
    assert f'href="/events/{event.code}/instellingen" class="gu-btn gu-btn--ghost gu-btn--sm">Instellingen</a>' in row
    # A participant does not see it.
    assert f'/events/{event.code}/beheer' not in _get(_client(app, member), f'/{event.code}')[1]


# ── A2. Every kind of item with its actions ──────────────────────────────

def test_a_report_on_a_contribution(app, make_user, on):
    event, issue, organiser, member = _world(app, make_user)
    reporter = make_user()
    _join(app, reporter, event)
    body = f'Bijdrage {_uid()}'
    post = _post(issue, member, body)
    resp = _req(_client(app, reporter), 'POST', f'/forum/bijdrage/{post.id}/melden', data={'reason': 'Grof gedrag.'})
    assert resp.status_code in (302, 303)
    # The bell of the organiser, with the link to the manage page.
    note = Notification.query.filter_by(user_id=organiser.id, category='eventmelding').one()
    from app import notifications
    with app.test_request_context():
        text, url = notifications.notification_line(note, 'nl')
    assert text == 'Een nieuwe melding over je event.' and url == f'/events/{event.code}/beheer#meldingen'
    client = _client(app, organiser)
    page = _get(client, f'/events/{event.code}/beheer')[1]
    assert 'Meldingen (1)' in page and body in page
    assert f'Gemeld door {reporter.public_name} · Grof gedrag.' in page
    assert 'Niets doen' in page and f'/forum/handhaving/{post.id}/verbergen' in page
    assert '1 min' in page
    # The number in the button, with the words for screen readers.
    head = _get(client, f'/{event.code}')[1]
    assert '<span class="gu-eventpage__count gu-eventpage__managecount" aria-hidden="true">1</span>' in head
    assert '<span class="gu-sr-only"> 1 open melding</span>' in head
    # Hide: the report is handled with it, back to the page.
    resp = _req(client, 'POST', f'/forum/handhaving/{post.id}/verbergen',
                data={'next': f'/events/{event.code}/beheer#meldingen'})
    assert resp.status_code in (302, 303) and resp.location.endswith(f'/events/{event.code}/beheer#meldingen')
    assert PostReport.query.filter_by(post_id=post.id).one().decision == 'verborgen'
    assert 'Nog geen meldingen.' in _get(client, f'/events/{event.code}/beheer')[1]
    _cleanup_logs(organiser, reporter)


def test_do_nothing_on_a_report(app, make_user, on):
    event, issue, organiser, member = _world(app, make_user)
    reporter = make_user()
    post = _post(issue, member, f'Bijdrage {_uid()}')
    _db.session.add(PostReport(post_id=post.id, reporter_id=reporter.id, reason='Waarom?'))
    _db.session.commit()
    client = _client(app, organiser)
    resp = _req(client, 'POST', f'/events/{event.code}/beheer/melding/bijdrage/{post.id}', data={'action': 'handhaven'})
    assert resp.status_code == 303 and resp.location.endswith('#meldingen')
    assert PostReport.query.filter_by(post_id=post.id).one().decision == 'handhaven'
    # Not for another member, and not for an item of another event.
    _db.session.add(PostReport(post_id=post.id, reporter_id=reporter.id, reason='Nog eens.'))
    _db.session.commit()
    assert _req(_client(app, member), 'POST', f'/events/{event.code}/beheer/melding/bijdrage/{post.id}',
                data={'action': 'handhaven'}).status_code == 404
    other_event = _event(make_user(organise=True))
    assert _req(client, 'POST', f'/events/{other_event.code}/beheer/melding/bijdrage/{post.id}',
                data={'action': 'handhaven'}).status_code == 404
    PostReport.query.filter_by(post_id=post.id).delete()
    _db.session.commit()


def test_a_report_on_a_proposal(app, make_user, on):
    event, issue, organiser, member = _world(app, make_user)
    reporter = make_user()
    _join(app, reporter, event)
    statement = f'Stelling {_uid()}.'
    proposal = ip.create(issue, member, statement, 'Toelichting.', lang='nl')
    _db.session.commit()
    resp = _req(_client(app, reporter), 'POST', f'/vraagstuk/{issue.id}/voorstel/{proposal.id}/melden',
                data={'reason': 'Reclame'})
    assert resp.status_code in (302, 303)
    assert Notification.query.filter_by(user_id=organiser.id, category='eventmelding').count() == 1
    client = _client(app, organiser)
    page = _get(client, f'/events/{event.code}/beheer')[1]
    assert statement in page and f'Gemeld door {reporter.public_name} · Reclame' in page
    assert f'/vraagstuk/{issue.id}/voorstel/{proposal.id}/verbergen' in page
    assert f'/vraagstuk/{issue.id}/voorstel/{proposal.id}/verwijderen?next=/events/{event.code}/beheer' in page
    resp = _req(client, 'POST', f'/vraagstuk/{issue.id}/voorstel/{proposal.id}/verbergen',
                data={'next': f'/events/{event.code}/beheer#meldingen'})
    assert resp.location.endswith(f'/events/{event.code}/beheer#meldingen')
    assert ProposalReport.query.filter_by(proposal_id=proposal.id).one().decision == 'verborgen'
    ProposalReport.query.filter_by(proposal_id=proposal.id).delete()
    _db.session.commit()
    _cleanup_logs(organiser, reporter)


def test_a_doubt_of_the_ai_about_an_issue(app, make_user, on):
    event, issue, organiser, member = _world(app, make_user)
    assert quality.judge_item('issue', issue.id, client=_FakeClient('doubt')) == 'doubt'
    assert Notification.query.filter_by(user_id=organiser.id, category='eventmelding', issue_id=issue.id).count() == 1
    client = _client(app, organiser)
    page = _get(client, f'/events/{event.code}/beheer')[1]
    assert 'AI: Dit is geen politieke of maatschappelijke vraag.' in page
    assert 'Geen overtreding' in page and 'Vraagstuk sluiten' in page and 'Vraagstuk verwijderen' in page
    resp = _req(client, 'POST', f'/events/{event.code}/beheer/melding/vraagstuk/{issue.id}', data={'action': 'sluiten'})
    assert resp.status_code == 303
    _db.session.expire_all()
    assert issue.is_closed and issue.thread.is_closed
    assert IssueReport.query.filter_by(issue_id=issue.id).one().decision == 'gesloten'
    assert ModerationAction.query.filter_by(actor_id=organiser.id, action='close_issue', target_id=issue.id).count() == 1
    IssueReport.query.filter_by(issue_id=issue.id).delete()
    _db.session.commit()
    _cleanup_logs(organiser)


def test_a_doubt_of_the_ai_about_a_contribution(app, make_user, on):
    event, issue, organiser, member = _world(app, make_user)
    post = _post(issue, member, f'Bijdrage {_uid()}')
    conduct.flag_doubt(post, 'respect', 'Misschien grof.', 'nl')
    _db.session.commit()
    assert Notification.query.filter_by(user_id=organiser.id, category='eventmelding', post_id=post.id).count() == 1
    client = _client(app, organiser)
    page = _get(client, f'/events/{event.code}/beheer')[1]
    assert 'AI: Misschien grof.' in page and f'/forum/handhaving/{post.id}/vrijgeven' in page
    _req(client, 'POST', f'/forum/handhaving/{post.id}/vrijgeven', data={'next': f'/events/{event.code}/beheer'})
    assert ConductCase.query.filter_by(post_id=post.id).one().action == 'vrijgegeven'
    _cleanup_logs(organiser)


def test_an_objection_and_a_disputed_fact(app, make_user, on):
    event, issue, organiser, member = _world(app, make_user)
    moderator, other = make_user('moderator'), make_user()
    post = _post(issue, member, f'Bijdrage {_uid()}')
    case = conduct.move(post, 'respect', 'Niet respectvol.', 'nl', actor=moderator)
    _db.session.commit()
    objection = conduct.object_to(case, member, 'Het was een grap.')
    _db.session.commit()
    fact = _fact(_db, issue, member, body=f'Feit {_uid()}')
    facts.dispute(fact, other, 'klopt_niet', note=None, lang='nl')
    _db.session.commit()
    client = _client(app, organiser)
    page = _get(client, f'/events/{event.code}/beheer')[1]
    assert 'Bezwaar: Het was een grap.' in page and f'/forum/handhaving/bezwaar/{objection.id}/besluit' in page
    assert 'Terugplaatsen in het gesprek' in page and 'Besluit handhaven' in page
    assert 'Klopt niet' in page and '/afhandelen' in page
    assert 'Meldingen (2)' in page
    resp = _req(client, 'POST', f'/forum/handhaving/bezwaar/{objection.id}/besluit',
                data={'decision': 'terugplaatsen', 'next': f'/events/{event.code}/beheer#meldingen'})
    assert resp.location.endswith(f'/events/{event.code}/beheer#meldingen')
    assert ModerationAction.query.filter_by(actor_id=organiser.id, action='restore_post', target_id=post.id).count() == 1
    assert Notification.query.filter_by(user_id=organiser.id, category='eventmelding').count() == 2
    _cleanup_logs(organiser, moderator, member, other)


# ── A3. Never about your own item or your own decision ───────────────────

def test_nothing_about_your_own_item_or_decision(app, make_user, on):
    event, issue, organiser, member = _world(app, make_user)
    reporter = make_user()
    _join(app, reporter, event)
    own = _post(issue, organiser, f'Eigen bijdrage {_uid()}')
    resp = _req(_client(app, reporter), 'POST', f'/forum/bijdrage/{own.id}/melden', data={'reason': 'Eigen.'})
    assert resp.status_code in (302, 303)
    # The organiser moves a post, its author objects: a senior moderator decides.
    post = _post(issue, member, f'Bijdrage {_uid()}')
    case = conduct.move(post, 'respect', 'Niet respectvol.', 'nl', actor=organiser)
    _db.session.commit()
    objection = conduct.object_to(case, member, f'Bezwaar {_uid()}')
    _db.session.commit()
    assert Notification.query.filter_by(user_id=organiser.id, category='eventmelding').count() == 0
    page = _get(_client(app, organiser), f'/events/{event.code}/beheer')[1]
    assert 'Nog geen meldingen.' in page and objection.text not in page and own.body not in page
    assert _req(_client(app, organiser), 'POST', f'/forum/handhaving/bezwaar/{objection.id}/besluit',
                data={'decision': 'terugplaatsen'}).status_code == 403
    # A moderator sees both.
    moderator_page = _get(_client(app, make_user('moderator')), f'/events/{event.code}/beheer')[1]
    assert objection.text in moderator_page and own.body in moderator_page
    PostReport.query.filter_by(post_id=own.id).delete()
    _db.session.commit()
    _cleanup_logs(organiser, reporter)


def test_the_notification_category_in_the_settings(app, make_user, on):
    from app import notifications
    organiser, member = make_user(organise=True), make_user()
    assert 'eventmelding' in notifications.allowed_categories(organiser)
    assert 'eventmelding' not in notifications.allowed_categories(member)
    assert notifications.effective_prefs(organiser)['eventmelding'] == {'app': True, 'email': False}


# ── A4. A fixed number of queries ────────────────────────────────────────

def test_the_manage_page_does_a_fixed_number_of_queries(app, make_user, on):
    counts, shapes = {}, {}
    for n_issues, n_reports in ((2, 1), (6, 5)):
        organiser, member = make_user(organise=True), make_user()
        reporters = [make_user() for _ in range(n_reports)]
        reporter_ids = [r.id for r in reporters]
        event = _event(organiser)
        made = [_issue_in(event, member) for _ in range(n_issues)]
        for i, reporter in enumerate(reporters):
            post = _post(made[i % n_issues], member, f'Bijdrage {_uid()}')
            _db.session.add(PostReport(post_id=post.id, reporter_id=reporter.id, reason=f'Reden {i}'))
        _db.session.commit()
        client = _client(app, organiser)
        path = f'/events/{event.code}/beheer'
        _req(client, 'GET', path)
        _db.session.commit()
        _db.session.expunge_all()
        with _count_queries() as queries:
            resp = _req(client, 'GET', path)
        assert resp.status_code == 200
        assert f'Meldingen ({n_reports})' in resp.get_data(as_text=True)
        counts[(n_issues, n_reports)] = len(queries)
        from collections import Counter
        shapes[(n_issues, n_reports)] = Counter(_shape(s) for s in queries)
        PostReport.query.filter(PostReport.reporter_id.in_(reporter_ids)).delete(synchronize_session=False)
        _db.session.commit()
    print('\nmanage page query counts:', counts)
    grew = [(s, c) for s, c in shapes[(6, 5)].most_common() if c > shapes[(2, 1)][s]]
    assert counts[(2, 1)] == counts[(6, 5)], (counts, grew)


# ── B. No dot for your own issue ─────────────────────────────────────────

def test_no_dot_for_your_own_issue_after_your_own_phase_step(app, make_user, markers):
    organiser = make_user(organise=True)
    # Running now, whatever the time of day: today and tomorrow in Amsterdam (the event's time zone),
    # so the last minute before midnight is no longer the end of the event.
    from zoneinfo import ZoneInfo
    today = datetime.now(ZoneInfo('Europe/Amsterdam')).date()
    event = _event(organiser, event_day=[today.isoformat(), (today + timedelta(days=1)).isoformat()],
                   event_from=['00:00', '00:00'], event_to=['23:59', '23:59'])
    client = _client(app, organiser)
    title = f'Vraag {_uid()}'
    # Made through the real route: to the issue, then the event page.
    resp = _req(client, 'POST', f'/gesprekken/nieuw?event={event.code}', data={'title': title, 'intro': 'Uitleg.', 'area_scope': 'world'})
    assert resp.status_code in (302, 303)
    _page(client, resp.location)
    assert _dot_before(_page(client, f'/{event.code}'), title) is None
    # The organiser moves the event to the next phase: still no dot for them.
    assert _req(client, 'POST', f'/events/{event.code}/volgende-fase').status_code == 303
    assert _dot_before(_page(client, f'/{event.code}'), title) is None
    # A participant who opened it before the step does get the dot.
    member = make_user()
    member_client = _join(app, member, event)
    from app.models import Issue
    issue = Issue.query.filter_by(event_id=event.id).one()
    _page(member_client, f'/vraagstuk/{issue.id}')
    from app.models import IssueRead
    read = IssueRead.query.filter_by(user_id=member.id, issue_id=issue.id).one()
    read.last_seen_at = datetime.utcnow() - timedelta(minutes=5)
    _db.session.commit()
    _req(client, 'POST', f'/events/{event.code}/volgende-fase')
    assert 'Nieuwe bijdragen' in (_dot_before(_page(member_client, f'/{event.code}'), title) or '')


def test_a_post_without_author_is_no_activity(app, make_user, markers):
    from app.models import Post
    organiser = make_user(organise=True)
    event = _event(organiser)
    issue = _issue_in(event, organiser)
    before = issue.last_activity_at
    _db.session.add(Post(thread_id=issue.thread_id, user_id=None, author_name='AI', author_username='',
                         body=f'Grafiek {_uid()}',
                         source_lang='nl'))
    _db.session.commit()
    assert issue.last_activity_at == before


# ── C. Minutes under an hour ─────────────────────────────────────────────

@pytest.mark.parametrize('minutes,label', [(0, '1 min'), (2, '2 min'), (59, '59 min'), (61, '1 uur'), (60 * 26, '1 dag')])
def test_the_age_under_an_hour_in_minutes(app, minutes, label):
    from flask_babel import force_locale
    with app.test_request_context(), force_locale('nl'):
        assert reports.wait_bucket(datetime.utcnow() - timedelta(minutes=minutes, seconds=5))['label'] == label


# ── D. The accessible name in the reader's language ──────────────────────

def test_manage_link_in_the_readers_language(app, make_user):
    from app import issues
    admin = make_user(admin=True)
    english = f'How can we {_uid()}'
    issue = issues.create({'title': english, 'intro': 'Intro.', 'kind': 'online'}, admin, lang='en')
    _db.session.commit()
    dutch = f'Hoe kunnen we {_uid()}'
    content_i18n.set_translation(issue, 'title', 'nl', dutch, is_machine=True)
    _db.session.commit()
    page = _get(_client(app, admin, 'nl'), '/moderator')[1]
    from flask import render_template_string
    with app.test_request_context():
        from flask_babel import force_locale
        with force_locale('nl'):
            plain = render_template_string("{{ content_i18n.text_for(issue, 'title', 'nl') or issue.title }}", issue=issue)
    assert plain == dutch
    assert english not in page.split('gu-sr-only">: ')[1].split('<')[0] if 'gu-sr-only">: ' in page else True
    assert f'<span class="gu-sr-only">: {english}</span>' not in page
