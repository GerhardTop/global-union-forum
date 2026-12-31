"""
Step 1q (the family test of 6 December 2026).

D: the blue dot (NEW_MARKERS, docs/design/nieuw.html): a new issue, new
contributions, not for your own issue, not for issues from before the switch
went on, gone after opening; the dot after the menu item; /live (204, 304,
the list of the event page).
E: the AI check of a new issue or proposal: only a doubt becomes a report by
the AI.
F: the organiser moderates the content of a non-public event (K26), not
after "Make public", not in another issue, never /moderator.
A: Babel decimals on the country overview, the raw number to sort on.

Shared conftest app (CSRF off); every test makes its own data with unique
texts. make_user removes the users with their issues and events.
"""
import html
import json
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from app import db as _db, events, new_markers, quality
from app.models import (AppSetting, IssueProposal, IssueRead, IssueReport, ModerationAction, Post,
                        ProposalReport)
from tests.test_delete_issue import _clean_session  # noqa: F401  (autouse fixture)
from tests.test_events_manage import _event, _issue_in, _uid
from tests.test_issue_polish import _client, _req, make_user  # noqa: F401  (fixture)


@pytest.fixture
def markers(app, monkeypatch):
    """The switch on, the first moment an hour ago."""
    monkeypatch.setitem(app.config, 'EVENTS', True)
    monkeypatch.setitem(app.config, 'NEW_MARKERS', True)
    moment = int((datetime.utcnow() - timedelta(hours=1)).replace(tzinfo=timezone.utc).timestamp())
    row = _db.session.get(AppSetting, new_markers.SINCE_KEY)
    old = row.value if row is not None else None
    if row is None:
        _db.session.add(AppSetting(key=new_markers.SINCE_KEY, value=moment))
    else:
        row.value = moment
    _db.session.commit()
    new_markers.forget_since()
    yield
    _db.session.rollback()
    row = _db.session.get(AppSetting, new_markers.SINCE_KEY)
    if old is None and row is not None:
        _db.session.delete(row)
    elif row is not None:
        row.value = old
    _db.session.commit()
    new_markers.forget_since()


def _page(client, path):
    resp = _req(client, 'GET', path)
    assert resp.status_code == 200, (path, resp.status_code)
    return html.unescape(resp.get_data(as_text=True))


def _join(app, user, event):
    """A participant who opened the event via its link."""
    client = _client(app, user)
    _page(client, f'/{event.code}')
    return client


def _dot_before(page, title):
    """The dot (with its tooltip) right before this title, or None."""
    at = page.find(title)
    assert at >= 0, title
    before = page[max(0, at - 400):at]
    i = before.rfind('class="gu-newdot"')
    if i < 0 or '</a>' in before[i:] or '</li>' in before[i:]:
        return None
    start = before.rfind('<span', 0, i)
    return before[start:before.index('>', i) + 1]


def _post(issue, user, body):
    post = Post(thread_id=issue.thread_id, user_id=user.id, author_name='', author_username=user.username,
                body=body, source_lang='nl')
    _db.session.add(post)
    _db.session.commit()
    return post


# ── D: the blue dot ──────────────────────────────────────────────────────

def test_with_the_switch_off_nothing_shows(app, make_user, monkeypatch):
    monkeypatch.setitem(app.config, 'EVENTS', True)
    organiser, member = make_user(organise=True), make_user()
    event = _event(organiser)
    client = _join(app, member, event)
    title = f'Vraag {_uid()}'
    _issue_in(event, organiser, title)
    page = _page(client, f'/{event.code}')
    assert title in page
    assert 'gu-newdot' not in page and 'gu-header__navdot' not in page and '/live' not in page
    assert _req(client, 'GET', '/live').status_code == 404
    _page(client, f'/vraagstuk/{event.issues[0].id}')
    assert IssueRead.query.filter_by(user_id=member.id).count() == 0


def test_a_new_issue_has_a_dot_until_you_open_it(app, make_user, markers):
    organiser, member = make_user(organise=True), make_user()
    event = _event(organiser)
    client = _join(app, member, event)
    title = f'Vraag {_uid()}'
    issue = _issue_in(event, organiser, title)
    page = _page(client, f'/{event.code}')
    dot = _dot_before(page, title)
    assert dot is not None and 'title="Nieuw"' in dot and 'aria-hidden="true"' in dot
    assert '<span class="gu-sr-only">Nieuw: </span>' in page
    # The dot after the menu item, with its words for screen readers.
    assert 'gu-header__navdot' in page and ', nieuw' in page
    # The organiser made it: no dot for them.
    own = _page(_client(app, organiser), f'/{event.code}')
    assert _dot_before(own, title) is None and 'gu-header__navdot' not in own
    # Opened: the dot and the menu dot are gone.
    _page(client, f'/vraagstuk/{issue.id}')
    page = _page(client, f'/{event.code}')
    assert _dot_before(page, title) is None and 'gu-header__navdot' not in page


def test_new_contributions_after_your_visit(app, make_user, markers):
    organiser, member, other = make_user(organise=True), make_user(), make_user()
    event = _event(organiser)
    client = _join(app, member, event)
    title = f'Vraag {_uid()}'
    issue = _issue_in(event, organiser, title)
    _page(client, f'/vraagstuk/{issue.id}')
    # Your own contribution is not new to you.
    _post(issue, member, f'Eigen bijdrage {_uid()}')
    assert _dot_before(_page(client, f'/{event.code}'), title) is None
    # A contribution of someone else is.
    body = f'Bijdrage van een ander {_uid()}'
    _post(issue, other, body)
    page = _page(client, f'/{event.code}')
    dot = _dot_before(page, title)
    assert dot is not None and 'title="Nieuwe bijdragen"' in dot
    assert '<span class="gu-sr-only">Nieuwe bijdragen: </span>' in page
    # On the issue page the new contribution has the dot; after that it is seen.
    show = _page(client, f'/vraagstuk/{issue.id}?tab=gesprek')
    assert _dot_before(show, body) is not None or 'gu-newdot' in show
    assert _dot_before(_page(client, f'/{event.code}'), title) is None


def test_a_next_phase_counts_as_new(app, make_user, markers):
    from app import issue_lifecycle as lifecycle
    organiser, member = make_user(organise=True), make_user()
    event = _event(organiser)
    client = _join(app, member, event)
    title = f'Vraag {_uid()}'
    issue = _issue_in(event, organiser, title)
    _page(client, f'/vraagstuk/{issue.id}')
    read = IssueRead.query.filter_by(user_id=member.id, issue_id=issue.id).one()
    read.last_seen_at = datetime.utcnow() - timedelta(minutes=5)
    _db.session.commit()
    lifecycle.set_phase(issue, 'voorstellen', datetime.utcnow())
    _db.session.commit()
    assert 'title="Nieuwe bijdragen"' in (_dot_before(_page(client, f'/{event.code}'), title) or '')


def test_no_dot_for_issues_from_before_the_switch(app, make_user, markers):
    organiser, member = make_user(organise=True), make_user()
    event = _event(organiser)
    client = _join(app, member, event)
    title = f'Vraag {_uid()}'
    _issue_in(event, organiser, title)
    # The switch went on after the issue started.
    row = _db.session.get(AppSetting, new_markers.SINCE_KEY)
    row.value = int((datetime.utcnow() + timedelta(minutes=1)).replace(tzinfo=timezone.utc).timestamp())
    _db.session.commit()
    new_markers.forget_since()
    page = _page(client, f'/{event.code}')
    assert _dot_before(page, title) is None and 'gu-header__navdot' not in page


def test_the_dot_on_denk_mee(app, make_user, markers):
    from app import issues
    author, member = make_user(), make_user()
    title = f'Vraag {_uid()}'
    issue = issues.create({'title': title, 'intro': 'Uitleg.', 'kind': 'online'}, author, lang='nl')
    _db.session.commit()
    client = _client(app, member)
    assert 'title="Nieuw"' in (_dot_before(_page(client, '/gesprekken'), title) or '')
    _page(client, f'/vraagstuk/{issue.id}')
    assert _dot_before(_page(client, '/gesprekken'), title) is None


def test_live(app, make_user, markers):
    organiser, member = make_user(organise=True), make_user()
    event = _event(organiser)
    client = _join(app, member, event)
    assert _req(app.test_client(), 'GET', '/live').status_code == 204
    # The bell.
    resp = _req(client, 'GET', '/live')
    assert resp.status_code == 200 and resp.headers.get('ETag')
    data = resp.get_json()
    assert set(data) >= {'unread', 'badge', 'bell_label'} and 'list' not in data
    # Nothing changed: 304.
    again = _req(client, 'GET', '/live', headers={'If-None-Match': resp.headers['ETag']})
    assert again.status_code == 304 and not again.get_data()
    # The event page: the list, its number, and a sentence for screen readers.
    url = f'/live?event={event.code}&known=0'
    first = _req(client, 'GET', url)
    assert first.status_code == 200 and first.get_json()['count'] == 0
    title = f'Vraag {_uid()}'
    _issue_in(event, organiser, title)
    changed = _req(client, 'GET', url, headers={'If-None-Match': first.headers['ETag']})
    assert changed.status_code == 200
    data = changed.get_json()
    assert data['count'] == 1 and title in html.unescape(data['list']) and 'gu-newdot' in data['list']
    assert data['announce'] == '1 nieuw vraagstuk'
    assert _req(client, 'GET', '/live?event=bestaatniet').status_code == 404
    # The script is in the page, the event page polls.
    page = _page(client, f'/{event.code}')
    assert 'id="eventIssues" data-live-code' in page and 'aria-live="polite"' in page


def test_a_deleted_user_takes_their_reads_along(app, make_user, markers):
    organiser, member = make_user(organise=True), make_user()
    event = _event(organiser)
    client = _join(app, member, event)
    issue = _issue_in(event, organiser)
    _page(client, f'/vraagstuk/{issue.id}')
    assert IssueRead.query.filter_by(user_id=member.id).count() == 1
    new_markers.delete_reads(user_id=member.id)
    _db.session.commit()
    assert IssueRead.query.filter_by(user_id=member.id).count() == 0


# ── E: the AI check of an issue or a proposal ────────────────────────────

class _FakeClient:
    def __init__(self, verdict, rule='on_topic'):
        self.calls = []
        self.answer = {'conduct_verdict': verdict, 'conduct_rule': rule if verdict == 'doubt' else 'none',
                       'conduct_explanation': 'Dit is geen politieke of maatschappelijke vraag.'}
        self.messages = SimpleNamespace(create=self._create)

    def _create(self, **kw):
        self.calls.append(kw)
        return SimpleNamespace(stop_reason='end_turn',
                               content=[SimpleNamespace(type='text', text=json.dumps(self.answer))])


def test_the_ai_check_of_an_issue(app, make_user):
    from app import issues
    author = make_user()
    issue = issues.create({'title': f'Vraag {_uid()}', 'intro': 'Uitleg.', 'kind': 'online'}, author, lang='nl')
    _db.session.commit()
    fine = _FakeClient('none')
    assert quality.judge_item('issue', issue.id, client=fine) == 'none'
    assert IssueReport.query.filter_by(issue_id=issue.id).count() == 0
    system = fine.calls[0]['system']
    assert 'vulgar' in system.lower() and 'political or societal' in system
    doubt = _FakeClient('doubt')
    assert quality.judge_item('issue', issue.id, client=doubt) == 'doubt'
    assert quality.judge_item('issue', issue.id, client=doubt) == 'doubt'   # updates the open report
    report = IssueReport.query.filter_by(issue_id=issue.id).one()
    assert report.source == 'ai' and report.reporter_id is None and report.decision is None
    assert report.rule and report.reason.startswith('Dit is geen')
    # The moderator sees it under "Door de AI".
    from app import reports
    assert any(m.kind == 'issue' and m.issue.id == issue.id for m in reports.open_ai_meldingen())
    moderator = make_user('moderator')
    page = _page(_client(app, moderator), '/moderator')
    assert issue.title in page
    IssueReport.query.filter_by(issue_id=issue.id).delete()
    _db.session.commit()


def test_the_ai_check_of_a_proposal(app, make_user):
    from app import issue_proposals as ip, issues
    author = make_user()
    issue = issues.create({'title': f'Vraag {_uid()}', 'intro': 'Uitleg.', 'kind': 'online'}, author, lang='nl')
    _db.session.commit()
    proposal = ip.create(issue, author, f'Stelling {_uid()}.', 'Toelichting.', lang='nl')
    _db.session.commit()
    assert quality.judge_item('proposal', proposal.id, client=_FakeClient('none')) == 'none'
    assert ProposalReport.query.filter_by(proposal_id=proposal.id).count() == 0
    assert quality.judge_item('proposal', proposal.id, client=_FakeClient('doubt', 'respect')) == 'doubt'
    report = ProposalReport.query.filter_by(proposal_id=proposal.id).one()
    assert report.source == 'ai' and report.rule
    ProposalReport.query.filter_by(proposal_id=proposal.id).delete()
    _db.session.commit()


def test_the_ai_check_without_a_client_does_nothing(app, make_user, monkeypatch):
    from app import issues
    monkeypatch.setattr(quality, '_client', lambda: None)
    author = make_user()
    issue = issues.create({'title': f'Vraag {_uid()}', 'intro': 'Uitleg.', 'kind': 'online'}, author, lang='nl')
    _db.session.commit()
    assert quality.judge_item('issue', issue.id) is None
    assert IssueReport.query.filter_by(issue_id=issue.id).count() == 0


# ── F: the organiser moderates a non-public event ────────────────────────

def test_the_organiser_moderates_their_non_public_event(app, make_user, monkeypatch):
    monkeypatch.setitem(app.config, 'EVENTS', True)
    organiser, member = make_user(organise=True), make_user()
    event = _event(organiser)
    issue = _issue_in(event, member)
    other_event = _event(make_user(organise=True))
    elsewhere = _issue_in(other_event, member)
    assert events.organiser_moderates(organiser, issue)
    assert not events.organiser_moderates(organiser, elsewhere)
    assert not events.organiser_moderates(member, issue)

    client = _client(app, organiser)
    post = _post(issue, member, f'Bijdrage {_uid()}')
    resp = _req(client, 'POST', f'/forum/handhaving/{post.id}/verbergen', data={'note': 'Grof.'})
    assert resp.status_code in (302, 303)
    logged = ModerationAction.query.filter_by(actor_id=organiser.id, action='hide_post', target_id=post.id).one()
    assert logged.issue_id == issue.id
    # Not in another event, and never /moderator or /admin.
    other_post = _post(elsewhere, member, f'Bijdrage {_uid()}')
    assert _req(client, 'POST', f'/forum/handhaving/{other_post.id}/verbergen').status_code in (403, 404)
    assert _req(client, 'GET', '/moderator').status_code in (302, 403)
    assert _req(client, 'GET', '/admin').status_code in (302, 403, 404)
    # Archiving the issue, logged.
    assert _req(client, 'POST', f'/vraagstuk/{issue.id}/archiveren').status_code in (302, 303)
    assert ModerationAction.query.filter_by(actor_id=organiser.id, action='archive_issue', issue_id=issue.id).count() \
        + ModerationAction.query.filter_by(actor_id=organiser.id, action='archive_issue', target_id=issue.id).count() >= 1

    # After "Make public" only the moderators of the site.
    event.shared_at = datetime.utcnow()
    _db.session.commit()
    assert not events.organiser_moderates(organiser, issue)
    third = _post(issue, member, f'Bijdrage {_uid()}')
    assert _req(client, 'POST', f'/forum/handhaving/{third.id}/verbergen').status_code == 403
    ModerationAction.query.filter_by(actor_id=organiser.id).delete()
    _db.session.commit()


def test_the_organiser_rights_need_events_on(app, make_user, monkeypatch):
    monkeypatch.setitem(app.config, 'EVENTS', True)
    organiser, member = make_user(organise=True), make_user()
    issue = _issue_in(_event(organiser), member)
    monkeypatch.setitem(app.config, 'EVENTS', False)
    assert not events.organiser_moderates(organiser, issue)


# ── A: Babel decimals on the country overview ────────────────────────────

@pytest.mark.parametrize('lang,di,hri', [('nl', '9,81', '0,947'), ('en', '9.81', '0.947'),
                                         ('de', '9,81', '0,947'), ('fr', '9,81', '0,947'),
                                         ('es', '9,81', '0,947')])
def test_country_overview_numbers_in_the_language(app, lang, di, hri):
    from app import i18n
    if not i18n.is_enabled(lang):
        pytest.skip(f'{lang} is not enabled')
    page = _req(_client(app, None, lang), 'GET', '/manifest/landen').get_data(as_text=True)
    assert f'data-sort-value="9.81"><span class="gu-index-dot gu-index-dot--' in page
    assert f'</span>{di}</td>' in page and f'</span>{hri}</td>' in page


def test_the_migration_fills_the_last_activity_once(app, make_user):
    from app import issues
    author, other = make_user(), make_user()
    issue = issues.create({'title': f'Vraag {_uid()}', 'intro': 'Uitleg.', 'kind': 'online'}, author, lang='nl')
    _db.session.commit()
    post = _post(issue, other, f'Bijdrage {_uid()}')
    issue.last_activity_at = None
    _db.session.commit()
    new_markers.backfill_activity()
    _db.session.expire_all()
    assert issue.last_activity_at == post.created_at
    later = datetime.utcnow() + timedelta(days=1)
    issue.last_activity_at = later
    _db.session.commit()
    new_markers.backfill_activity()   # idempotent: a filled value stays
    _db.session.expire_all()
    assert issue.last_activity_at == later


# ── The AI never removes an issue (decision Gerhard, 30 December 2026) ───

class _PostClient:
    """The AI for judge_post: a new argument, and this conduct verdict."""
    def __init__(self, verdict):
        self.answer = {'suggested_criterion': 'K1', 'explanation': 'Nieuw.', 'k3_possible': False, 'has_source': False,
                       'source_is_new': False, 'argument_is_new': True, 'conduct_verdict': verdict,
                       'conduct_rule': 'none' if verdict == 'spam' else 'respect', 'conduct_explanation': 'Uitleg.'}
        self.messages = SimpleNamespace(create=lambda **kw: SimpleNamespace(
            stop_reason='end_turn', content=[SimpleNamespace(type='text', text=json.dumps(self.answer))]))


def _judge(monkeypatch, post, verdict):
    monkeypatch.setattr(quality, '_client', lambda: _PostClient(verdict))
    monkeypatch.setattr(quality, 'english_text', lambda p, client=None: p.body)
    award = quality.judge_post(post.id)
    assert award is not None
    return award


@pytest.mark.parametrize('verdict', ['violation', 'spam', 'doubt'])
def test_the_ai_never_removes_an_issue(app, make_user, monkeypatch, verdict):
    from app import issues, reports
    from app.models import ConductCase
    author = make_user()
    issue = issues.create({'title': f'Vraag {_uid()}', 'intro': 'Uitleg.', 'kind': 'online'}, author, lang='nl')
    _db.session.commit()
    post = issues.opening_post(issue)
    award = _judge(monkeypatch, post, verdict)
    assert award.criterion == 'K1' and award.conduct_verdict is None   # the quality judgement stays
    assert ConductCase.query.filter_by(post_id=post.id).count() == 0
    # The check of the issue itself: whatever the AI finds is one report, also after a second time.
    client = _FakeClient(verdict, 'none')
    for _ in range(2):
        assert quality.judge_item('issue', issue.id, client=client) == 'doubt'
    assert IssueReport.query.filter_by(issue_id=issue.id).count() == 1
    assert len([m for m in reports.open_ai_meldingen() if m.kind == 'issue' and m.issue.id == issue.id]) == 1
    visitor = app.test_client()
    for path in (f'/vraagstuk/{issue.id}', f'/forum/{issue.thread_id}'):
        assert visitor.get(path, follow_redirects=True).status_code == 200, path
    IssueReport.query.filter_by(issue_id=issue.id).delete()
    _db.session.commit()


def test_a_moderator_can_still_move_the_opening_post(app, make_user):
    from app import conduct, issues
    author, moderator = make_user(), make_user('moderator')
    issue = issues.create({'title': f'Vraag {_uid()}', 'intro': 'Uitleg.', 'kind': 'online'}, author, lang='nl')
    _db.session.commit()
    conduct.move(issues.opening_post(issue), 'respect', 'Uitleg.', 'nl', actor=moderator)
    _db.session.commit()
    assert app.test_client().get(f'/vraagstuk/{issue.id}').status_code == 404


def test_a_reply_and_a_conversation_without_issue_are_still_moved(app, make_user, monkeypatch):
    from app import issues
    from app.models import Post, Thread
    author = make_user()
    issue = issues.create({'title': f'Vraag {_uid()}', 'intro': 'Uitleg.', 'kind': 'online'}, author, lang='nl')
    thread = Thread(title_prefix=f'Gesprek {_uid()}', source_lang='nl')
    _db.session.add(thread)
    _db.session.flush()
    posts = [Post(thread_id=tid, user_id=author.id, author_name='A', author_username=author.username, body='Tekst.',
                  source_lang='nl', is_op=is_op) for tid, is_op in ((issue.thread_id, False), (thread.id, True))]
    _db.session.add_all(posts)
    _db.session.commit()
    for post in posts:
        assert _judge(monkeypatch, post, 'violation').conduct_verdict == 'violation'
        assert post.conduct_case.action == 'verplaatst'
    from app.routes.forum import _delete_thread
    _delete_thread(thread)
    _db.session.commit()
