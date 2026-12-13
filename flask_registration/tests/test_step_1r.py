"""
Step 1r: points from family test 2 (docs/design/familietest-2.html, K27).

A: the event page is the same for everyone (only the button Manage extra);
   the manage page holds the share card, Invite, Phase, Reports and Issues.
B: the choice "After the event" (events.after_end) and its rules, also on the
   server, its state on the event page and its line in the invitation.
C: "Saved" next to the button after a save, never after an error.
D: the country field is a plain select without JavaScript.
E: one message after reporting; reporting an issue (not your own).
F: the opening post is not in the discussion of an issue.
H: the manage page does a fixed number of queries for a moderator too.
I: a link to the home page at the bottom of every email.

Shared conftest app (CSRF off); every test makes its own data with unique
texts. make_user removes the users with their issues and events.
"""
import html
import re
from collections import Counter
from datetime import datetime, timedelta

import pytest

from app import db as _db, events, mail
from app.models import IssueReport, User, Notification, Post, PostReport
from tests.test_delete_issue import _clean_session  # noqa: F401  (autouse fixture)
from tests.test_events_manage import _event, _form, _issue_in, _uid
from tests.test_issue_polish import _client, _req, make_user  # noqa: F401  (fixture)
from tests.test_proposal_queries import _count_queries, _shape
from tests.test_step_1q import _join, _post

REPORTED = 'Bedankt. Een moderator kijkt ernaar en haalt het weg als dat nodig is.'


@pytest.fixture
def on(app, monkeypatch):
    monkeypatch.setitem(app.config, 'EVENTS', True)


def _get(client, path):
    resp = _req(client, 'GET', path)
    return resp.status_code, html.unescape(resp.get_data(as_text=True))


def _main(page):
    return page.split('<main')[-1].split('</main>')[0]


def _days(event, start):
    """Move the event to one day that starts at `start` (UTC) and lasts three hours."""
    from app.models import EventDay
    for day in EventDay.query.filter_by(event_id=event.id).all():
        _db.session.delete(day)
    _db.session.flush()
    _db.session.add(EventDay(event_id=event.id, starts_at=start, ends_at=start + timedelta(hours=3)))
    _db.session.commit()
    _db.session.refresh(event)


def _world(app, make_user):
    organiser, member = make_user(organise=True), make_user()
    event = _event(organiser)
    _join(app, member, event)
    issue = _issue_in(event, member, f'Vraag {_uid()}')
    return event, issue, organiser, member


# ── A. The event page and the manage page ────────────────────────────────

def test_the_event_page_has_no_strip_or_phase_button(app, make_user, on):
    event, issue, organiser, member = _world(app, make_user)
    organiser_page = _main(_get(_client(app, organiser), f'/{event.code}')[1])
    member_page = _main(_get(_client(app, member), f'/{event.code}')[1])
    for page in (organiser_page, member_page):
        assert 'id="organiserStrip"' not in page and '/volgende-fase' not in page
        assert '/instellingen' not in page and 'gu-eventpage__share' not in page
        assert 'Uitnodiging kopiëren' not in page
    # Only the button Manage is extra for the organiser.
    assert f'href="/events/{event.code}/beheer"' in organiser_page
    assert f'href="/events/{event.code}/beheer"' not in member_page


def _order(page, marks):
    found = [page.find(m) for m in marks]
    assert all(i >= 0 for i in found), list(zip(marks, found))
    return found == sorted(found)


def test_the_manage_page_order_in_three_states(app, make_user, on):
    event, issue, organiser, member = _world(app, make_user)
    client = _client(app, organiser)
    path = f'/events/{event.code}/beheer'
    # Planned: Invite open, Phase, Reports, Issues; no share card.
    _days(event, datetime.utcnow() + timedelta(days=3))
    page = _main(_get(client, path)[1])
    assert _order(page, ['id="organiserStrip"', 'id="eventPhaseTitle"', 'id="meldingen"', 'id="vraagstukken"'])
    assert 'id="shareTitle"' not in page
    assert re.search(r'<details[^>]*id="organiserStrip"[^>]* open', page)
    # Running: Invite collapsed (nothing remembered).
    _days(event, datetime.utcnow() - timedelta(hours=1))
    page = _main(_get(client, path)[1])
    assert re.search(r'<details[^>]*id="organiserStrip"(?![^>]* open)[^>]*>', page)
    # Over: the share card first.
    _days(event, datetime.utcnow() - timedelta(days=2))
    page = _main(_get(client, path)[1])
    assert _order(page, ['id="shareTitle"', 'id="organiserStrip"', 'id="eventPhaseTitle"', 'id="meldingen"',
                         'id="vraagstukken"'])
    # Empty lists.
    assert 'Nog geen meldingen.' in page
    empty = _event(organiser)
    assert 'Nog geen vraagstukken.' in _get(client, f'/events/{empty.code}/beheer')[1]


def test_settings_go_back_to_manage(app, make_user, on):
    event, issue, organiser, member = _world(app, make_user)
    client = _client(app, organiser)
    page = _main(_get(client, f'/events/{event.code}/instellingen')[1])
    back = page.split('<p class="gu-back">')[1].split('</p>')[0]
    assert f'href="/events/{event.code}/beheer"' in back and 'Beheer' in back
    assert re.search(rf'<a href="/events/{event.code}/beheer"[^>]*>\s*Annuleren\s*</a>', page)
    resp = _req(client, 'POST', f'/events/{event.code}/instellingen', data=_form(name=event.name))
    assert resp.status_code in (302, 303) and resp.headers['Location'].endswith(f'/events/{event.code}/beheer')
    # The pencil on /events goes to Manage.
    pencil = re.search(rf'<a class="gu-yourevents__icon" href="/events/{event.code}/beheer"\s+aria-label="([^"]*)"',
                       _get(client, '/events')[1])
    assert pencil and pencil.group(1).startswith('Beheer van')


# ── B. After the event ───────────────────────────────────────────────────

def test_after_end_rules_and_the_server_refusal(app, make_user, on):
    event, issue, organiser, member = _world(app, make_user)
    assert event.after_end == 'later'
    client = _client(app, organiser)
    url = f'/events/{event.code}/instellingen'
    _days(event, datetime.utcnow() + timedelta(days=3))
    # Before the start every choice, with the hint.
    page = _get(client, url)[1]
    assert 'Na afloop' in page and 'Ik beslis na afloop' in page and 'Publiek maken' in page
    assert 'Na het begin kun je dit alleen nog wijzigen naar Alleen voor deelnemers.' in page
    assert 'Zichtbaarheid' not in page
    day = (datetime.utcnow() + timedelta(days=3)).strftime('%Y-%m-%d')
    _req(client, 'POST', url, data=_form(name=event.name, after_end='public', event_day=day))
    _db.session.refresh(event)
    assert event.after_end == 'public'
    # After the start: only to private, also a forged form is refused.
    _days(event, datetime.utcnow() - timedelta(hours=1))
    assert events.after_end_allowed(event, 'later') is False and events.after_end_allowed(event, 'private')
    page = _get(client, url)[1]
    assert re.search(r'value="later"[^>]* disabled', page)
    _req(client, 'POST', url, data=_form(name=event.name, after_end='later', event_day=day))
    _db.session.refresh(event)
    assert event.after_end == 'public'
    _days(event, datetime.utcnow() - timedelta(hours=1))
    _req(client, 'POST', url, data={**_form(name=event.name), 'after_end': 'private'})
    _db.session.refresh(event)
    assert event.after_end == 'private'
    # Nothing left to change: no hint.
    _days(event, datetime.utcnow() - timedelta(hours=1))
    assert 'Na het begin kun je dit' not in _get(client, url)[1]
    # Private: no share card after the event, and the server refuses sharing.
    _days(event, datetime.utcnow() - timedelta(days=2))
    assert 'id="shareTitle"' not in _get(client, f'/events/{event.code}/beheer')[1]
    assert _req(client, 'POST', f'/events/{event.code}/delen', data={'action': 'share'}).status_code == 403
    _db.session.refresh(event)
    assert event.shared_at is None


def test_the_share_card_follows_the_choice(app, make_user, on):
    event, issue, organiser, member = _world(app, make_user)
    client = _client(app, organiser)
    _days(event, datetime.utcnow() - timedelta(days=2))
    event.after_end = 'public'
    _db.session.commit()
    card = _get(client, f'/events/{event.code}/beheer')[1]
    assert 'id="shareTitle"' in card and 'Publiek maken' in card and 'Nu niet' not in card
    event.after_end = 'later'
    _db.session.commit()
    card = _get(client, f'/events/{event.code}/beheer')[1]
    assert 'Publiek maken' in card and 'Nu niet' in card


@pytest.mark.parametrize('choice,state,line', [
    ('public', 'Na afloop publiek', 'Na afloop worden de vraagstukken openbaar in het Global Union forum.'),
    ('later', 'Mogelijk na afloop publiek',
     'Na afloop kan de organisator de vraagstukken openbaar maken in het Global Union forum.'),
    ('private', 'Alleen voor deelnemers', None),
])
def test_after_end_on_the_event_page_and_in_the_invitation(app, make_user, on, choice, state, line):
    event, issue, organiser, member = _world(app, make_user)
    event.after_end = choice
    _db.session.commit()
    page = _main(_get(_client(app, member), f'/{event.code}')[1])
    assert state in page
    invitation = _get(_client(app, organiser), f'/events/{event.code}/beheer')[1]
    invitation = invitation.split('id="inviteText"')[1].split('</')[0]
    others = {'Na afloop worden de vraagstukken', 'Na afloop kan de organisator'}
    if line:
        assert line in invitation
    else:
        assert not any(o in invitation for o in others)
    # Once public: no state.
    event.shared_at = datetime.utcnow()
    _db.session.commit()
    assert state not in _main(_get(_client(app, member), f'/{event.code}')[1])


def test_the_migration_backfill(app, make_user, on):
    from sqlalchemy import text
    from app import _backfill_after_end
    event, issue, organiser, member = _world(app, make_user)
    shared = _event(organiser)
    shared.shared_at = datetime.utcnow()
    _db.session.commit()
    _db.session.execute(text('UPDATE events SET after_end = NULL WHERE id IN (:a, :b)'),
                        {'a': event.id, 'b': shared.id})
    _db.session.commit()
    _backfill_after_end({'events'})
    _backfill_after_end({'events'})   # idempotent
    _db.session.expire_all()
    assert (event.after_end, shared.after_end) == ('later', 'public')


# ── C. Saved ─────────────────────────────────────────────────────────────

def test_saved_after_a_save_and_not_after_an_error(app, make_user):
    user = make_user()
    client = _client(app, user)
    form = {'current_password': 'Sterk1!ww', 'new_password': 'Sterker2!ww', 'confirm_new_password': 'Sterker2!ww'}
    resp = _req(client, 'POST', '/profile', data=form)
    assert resp.status_code == 303
    page = _get(client, '/profile')[1]
    mark = re.search(r'<span class="gu-saved" role="status" data-saved-key="password"[^>]*>(.*?)</span>', page, re.S)
    assert mark and 'Opgeslagen' in mark.group(1)
    # Once: the next page shows it no more.
    page = _get(client, '/profile')[1]
    mark = re.search(r'data-saved-key="password"[^>]*>(.*?)</span>', page, re.S)
    assert mark and mark.group(1).strip() == ''
    # An error: no mark.
    _req(client, 'POST', '/profile', data={**form, 'current_password': 'Fout1!ww', 'new_password': 'Weer3!ww',
                                           'confirm_new_password': 'Weer3!ww'})
    page = _get(client, '/profile')[1]
    mark = re.search(r'data-saved-key="password"[^>]*>(.*?)</span>', page, re.S)
    assert mark.group(1).strip() == ''
    # The labels and Optional.
    assert 'Herhaal nieuw wachtwoord' in page and 'Vrijwillig' not in page


# ── D. The country field without JavaScript ──────────────────────────────

def test_the_country_field_is_a_plain_select(app, make_user, monkeypatch):
    monkeypatch.setitem(app.config, 'PARTICIPANT_PROFILE', True)
    user = make_user()
    page = _get(_client(app, user), '/profile')[1]
    select = re.search(r'<select[^>]*id="pp-country"[^>]*>', page)
    assert select and 'name="country"' in select.group(0) and 'data-combo' in select.group(0)
    assert '<option value="NL"' in page
    assert re.search(r'<script[^>]*src="[^"]*js/combo\.js[^"]*"', page)


# ── E. Reporting ─────────────────────────────────────────────────────────

def test_reporting_an_issue_not_your_own(app, make_user, on):
    event, issue, organiser, member = _world(app, make_user)
    reporter = make_user()
    _join(app, reporter, event)
    client = _client(app, reporter)
    page = _get(client, f'/vraagstuk/{issue.id}')[1]
    assert f'/vraagstuk/{issue.id}/melden' in page
    # Your own issue: no flag, and the server refuses.
    own = _client(app, member)
    assert f'/vraagstuk/{issue.id}/melden' not in _get(own, f'/vraagstuk/{issue.id}')[1]
    assert _req(own, 'POST', f'/vraagstuk/{issue.id}/melden', data={'reason': 'Eigen'}).status_code == 403
    reason = f'Reden {_uid()}'
    resp = _req(client, 'POST', f'/vraagstuk/{issue.id}/melden', data={'reason': reason})
    assert resp.status_code in (302, 303)
    assert IssueReport.query.filter_by(issue_id=issue.id, reporter_id=reporter.id, reason=reason).count() == 1
    assert REPORTED in _get(client, f'/vraagstuk/{issue.id}')[1]
    # On the manage page and in the bell of the organiser.
    manage = _get(_client(app, organiser), f'/events/{event.code}/beheer')[1]
    assert reason in manage and 'Meldingen (1)' in manage
    assert Notification.query.filter_by(user_id=organiser.id).count() >= 1
    # In /moderator.
    assert reason in _get(_client(app, make_user('moderator')), '/moderator?alle=1')[1]
    IssueReport.query.filter_by(issue_id=issue.id).delete(synchronize_session=False)
    _db.session.commit()


def test_one_message_after_reporting_a_contribution(app, make_user, on):
    event, issue, organiser, member = _world(app, make_user)
    post = _post(issue, member, f'Bijdrage {_uid()}')
    reporter = make_user()
    _join(app, reporter, event)
    client = _client(app, reporter)
    _req(client, 'POST', f'/forum/bijdrage/{post.id}/melden', data={'reason': 'Spam'})
    page = _get(client, f'/vraagstuk/{issue.id}')[1]
    assert REPORTED in page
    PostReport.query.filter_by(post_id=post.id).delete(synchronize_session=False)
    _db.session.commit()


# ── F. The opening post is not in the discussion ─────────────────────────

def test_the_intro_is_not_in_the_discussion(app, make_user, on):
    event, issue, organiser, member = _world(app, make_user)
    op = Post.query.filter_by(thread_id=issue.thread_id, is_op=True).first()
    reply = _post(issue, member, f'Bijdrage {_uid()}')
    for path in (f'/vraagstuk/{issue.id}', f'/forum/gesprek/{issue.thread_id}'):
        status, page = _get(_client(app, member), path)
        if status != 200:
            continue
        assert f'id="node-{reply.id}"' in page, path
        if op is not None:
            assert f'id="node-{op.id}"' not in page, path


# ── H. A fixed number of queries for a moderator ─────────────────────────

@pytest.mark.parametrize('viewer', ['organiser', 'moderator'])
def test_the_manage_page_queries_are_fixed(app, make_user, on, viewer):
    counts, shapes = {}, {}
    moderator_id = make_user('moderator').id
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
        client = _client(app, organiser if viewer == 'organiser' else _db.session.get(User, moderator_id))
        path = f'/events/{event.code}/beheer'
        _req(client, 'GET', path)
        _db.session.commit()
        _db.session.expunge_all()
        with _count_queries() as queries:
            resp = _req(client, 'GET', path)
        assert resp.status_code == 200
        assert f'Meldingen ({n_reports})' in resp.get_data(as_text=True)
        counts[(n_issues, n_reports)] = len(queries)
        shapes[(n_issues, n_reports)] = Counter(_shape(s) for s in queries)
        # 'fetch': the reports the page loaded leave the session too; SQLite
        # hands their ids out again in the next round, and a stale object under
        # the same id broke the flush (in some test orders).
        PostReport.query.filter(PostReport.reporter_id.in_(reporter_ids)).delete(
            synchronize_session='fetch')
        _db.session.commit()
    print(f'\nmanage page query counts ({viewer}):', counts)
    grew = [(s, c) for s, c in shapes[(6, 5)].most_common() if c > shapes[(2, 1)][s]]
    assert counts[(2, 1)] == counts[(6, 5)], (counts, grew)


# ── I. The home link in every email ──────────────────────────────────────

def test_every_email_ends_with_the_home_link(app, make_user, monkeypatch):
    """One footer (email/_home_link.html) in the recipient's language, on the
    mail of a notification (sent in the background language of the user) and
    on the verification mail (the language of the request)."""
    from app import notifications, utils
    sent = []
    monkeypatch.setattr(mail, 'send_email', lambda to, subject, html: sent.append(html) or True)
    with app.test_request_context('/'):
        nl, en = mail.with_home_footer('<p>Hoi</p>', 'nl'), mail.with_home_footer('<p>Hi</p>', 'en')
        assert nl.startswith('<p>Hoi</p>') and 'Naar Global Union Forum</a>' in nl and 'href="http' in nl
        assert 'Go to Global Union Forum</a>' in en
        user = make_user()
        utils._send_verify_email(user, 'en', app.config['SECRET_KEY'])
    assert sent and sent[-1].rstrip().endswith('Go to Global Union Forum</a></p>')
    # Every caller of send_email passes through the footer.
    import pathlib
    root = pathlib.Path(mail.__file__).parent
    for path in root.rglob('*.py'):
        text = path.read_text(encoding='utf-8')
        for line in text.splitlines():
            if 'send_email(' in line and 'def send_email' not in line and not line.lstrip().startswith('#'):
                assert 'with_home_footer(' in line, (path.name, line)
