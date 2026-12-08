"""
Events step 1o5 (5 December 2026): T13, the state of the event small after
the maker under the title of one of its issues (no bar, no sentence), the
buttons to contribute gone while the event is closed and the server refusing
them; T11, one kind of quotes per language (i18n.quoted); resending the
confirmation email without JavaScript.

Shared conftest app (CSRF off); every test makes its own data with unique
texts. make_user removes the users with their issues and events.
"""
import html
import re
from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest
from flask_babel import force_locale

from app import db as _db, events, facts, i18n, issue_lifecycle as lifecycle, issue_proposals as ip
from app.models import EventDay, Post, PostLike, User
from tests.test_delete_issue import _clean_session  # noqa: F401  (autouse fixture)
from tests.test_events_1o4 import _unverified
from tests.test_events_manage import _event, _issue_in, _uid
from tests.test_issue_polish import _client, _issue, _req, make_user  # noqa: F401  (fixture)


@pytest.fixture
def on(app, monkeypatch):
    monkeypatch.setitem(app.config, 'EVENTS', True)


def _get(client, path):
    resp = _req(client, 'GET', path)
    return resp.status_code, html.unescape(resp.get_data(as_text=True))


def _days(event, *spans):
    """Replace the days of the event by (start, end) pairs in UTC."""
    for day in list(event.days):
        _db.session.delete(day)
    _db.session.flush()
    for start, end in spans:
        _db.session.add(EventDay(event_id=event.id, starts_at=start, ends_at=end))
    _db.session.commit()
    _db.session.expire(event, ['days'])


# The days of the examples: Friday 15 January 2027 19:00 to 22:00, Saturday 16
# January 10:00 to 16:00 and Saturday 30 January 10:00 to 16:00, Amsterdam
# (UTC+1 in January).
D1 = (datetime(2027, 1, 15, 18), datetime(2027, 1, 15, 21))
D2 = (datetime(2027, 1, 16, 9), datetime(2027, 1, 16, 15))
D3 = (datetime(2027, 1, 30, 9), datetime(2027, 1, 30, 15))


@pytest.mark.parametrize('now, nl, en', [
    (datetime(2027, 1, 10, 12), 'Open vanaf vrijdag 15 januari om 19:00', 'Open from Friday, January 15 at 19:00'),
    (datetime(2027, 1, 15, 19), 'Open tot 22:00', 'Open until 22:00'),
    (datetime(2027, 1, 15, 21, 30), 'Weer open op zaterdag om 10:00', 'Open again on Saturday at 10:00'),
    (datetime(2027, 1, 16, 16), 'Weer open op 30 januari om 10:00', 'Open again on January 30 at 10:00'),
    (datetime(2027, 1, 31, 12), 'Het event is afgelopen', 'The event has ended'),
])
def test_the_four_states_under_the_title(app, make_user, on, now, nl, en):
    event = _event(make_user(organise=True), name=f'Staat {_uid()}')
    _days(event, D1, D2, D3)
    with app.test_request_context():
        with force_locale('nl'):
            assert events.issue_state(event, now) == nl
        with force_locale('en'):
            assert events.issue_state(event, now) == en


def test_open_between_the_days_says_until_when(app, make_user, on):
    event = _event(make_user(organise=True), name=f'Tussen {_uid()}')
    _days(event, D1, D2)
    event.online_between = True
    _db.session.commit()
    with app.test_request_context(), force_locale('nl'):
        assert events.issue_state(event, datetime(2027, 1, 15, 21, 30)) == 'Open tot zaterdag om 16:00'
        assert events.issue_state(event, datetime(2027, 1, 16, 10)) == 'Open tot 16:00'


def _closed_issue(make_user):
    """An issue of an event whose only day is still to come, with a proposal and a reply of someone else."""
    organiser, member, other = make_user(organise=True), make_user(), make_user()
    event = _event(organiser, name=f'Dicht {_uid()}')
    now = datetime.utcnow()
    _days(event, (now + timedelta(days=3), now + timedelta(days=3, hours=3)))
    issue = _issue_in(event, organiser, title=f'Vraag dicht {_uid()}')
    proposal = ip.create(issue, other, f'Stelling {_uid()}')
    post = Post(thread_id=issue.thread_id, user_id=other.id, author_name='', author_username=other.username,
                body=f'Reactie {_uid()}', source_lang='nl')
    _db.session.add(post)
    _db.session.commit()
    events.join(event, member)
    _db.session.commit()
    return SimpleNamespace(event=event, issue=issue, proposal=proposal, post=post, organiser=organiser,
                           member=member, other=other)


def test_the_cockpit_shows_the_state_small_and_no_bar_or_buttons(app, make_user, on):
    w = _closed_issue(make_user)
    status, page = _get(_client(app, w.member), f'/vraagstuk/{w.issue.id}')
    assert status == 200
    by = page.split('class="gu-cockpit__by"')[1].split('</p>')[0]
    assert f'{w.organiser.public_name} <span aria-hidden="true">·</span> <span class="gu-cockpit__state">Open vanaf ' in by
    for gone in ('gu-cockpit__closednote', 'Het platform is nu niet open', 'Een voorstel doen kan tijdens',
                 'Zie de dagen van het event'):
        assert gone not in page, gone
    # No buttons to contribute (R5): new proposal, a fact, reply, agree and disagree, the composer, support.
    assert f'/vraagstuk/{w.issue.id}/voorstellen/nieuw' not in page
    assert 'class="gu-post__action gu-post__reply-btn"' not in page and 'id="composer"' not in page
    assert 'gu-post__action gu-stance__btn' not in page and 'gu-stance--static' in page
    assert f'/voorstel/{w.proposal.id}/steunen' not in page
    # Reading stays: the reply and the proposal are there.
    assert w.post.body in page and w.proposal.statement in page


def test_the_buttons_are_there_while_the_event_is_open(app, make_user, on):
    w = _closed_issue(make_user)
    now = datetime.utcnow()
    _days(w.event, (now - timedelta(hours=1), now + timedelta(hours=2)))
    page = _get(_client(app, w.member), f'/vraagstuk/{w.issue.id}')[1]
    assert '<span class="gu-cockpit__state">Open tot ' in page
    assert f'/vraagstuk/{w.issue.id}/voorstellen/nieuw' in page
    assert 'class="gu-post__action gu-post__reply-btn"' in page and 'gu-post__action gu-stance__btn' in page and 'id="composer"' in page


def test_the_conversation_and_new_proposal_pages_have_no_sentence(app, make_user, on):
    w = _closed_issue(make_user)
    client = _client(app, w.member)
    conversation = _get(client, f'/forum/{w.issue.thread_id}')[1]
    assert 'class="gu-post__action gu-post__reply-btn"' not in conversation and 'id="composer"' not in conversation
    new = _get(client, f'/vraagstuk/{w.issue.id}/voorstellen/nieuw')[1]
    assert 'gu-facts__note' not in new and 'name="statement"' not in new


def test_the_server_refuses_contributions_while_closed(app, make_user, on):
    w = _closed_issue(make_user)
    client = _client(app, w.member)
    assert _req(client, 'POST', f'/vraagstuk/{w.issue.id}/voorstellen/nieuw',
                data={'statement': 'Niet nu.'}).status_code == 403
    assert _req(client, 'POST', f'/vraagstuk/{w.issue.id}/voorstel/{w.proposal.id}/steunen').status_code in (403, 404)
    resp = _req(client, 'POST', f'/forum/{w.issue.thread_id}', data={'body': f'Te vroeg {_uid()}'})
    assert resp.status_code in (302, 303)
    assert Post.query.filter(Post.body.like('Te vroeg%'), Post.thread_id == w.issue.thread_id).count() == 0
    assert _req(client, 'POST', f'/forum/stance/{w.post.id}', data={'stance': 'eens'}).status_code == 403
    assert PostLike.query.filter_by(post_id=w.post.id).count() == 0
    member = _db.session.get(User, w.member.id)
    assert not facts.can_dispute(SimpleNamespace(thread_id=w.issue.thread_id, user_id=w.other.id), member)
    assert not facts.issue_phase_open(w.issue)
    assert not ip.can_link(w.proposal, member)


def test_after_the_end_the_organiser_may_still_summarise_and_follow_up(app, make_user, on):
    w = _closed_issue(make_user)
    now = datetime.utcnow()
    _days(w.event, (now - timedelta(days=2), now - timedelta(days=2) + timedelta(hours=3)))
    w.issue.phase, w.issue.final_vote = 'samenvatten', True
    _db.session.commit()
    assert ip.can_make_final(w.issue, _db.session.get(User, w.organiser.id))
    w.issue.phase = 'vervolg'
    _db.session.commit()
    assert lifecycle.can_add_followup(w.issue, _db.session.get(User, w.organiser.id))
    with app.test_request_context(), force_locale('nl'):
        assert events.issue_state(w.event) == 'Het event is afgelopen'


def test_a_plain_issue_is_unchanged(app, db, make_user, on):
    user = make_user()
    issue = _issue(db, user, title=f'Gewoon {_uid()}')
    page = _get(_client(app, user), f'/vraagstuk/{issue.id}')[1]
    by = page.split('class="gu-cockpit__by"')[1].split('</p>')[0]
    # Step 1q (C): the kind after the maker; no state.
    assert by.startswith(f'>{user.public_name} <span aria-hidden="true">·</span> <span class="gu-issue-kind gu-issue-kind--online">')
    assert 'gu-cockpit__state' not in page


# ── 5. One kind of quotes ────────────────────────────────────────────────

@pytest.mark.parametrize('lang, out', [('nl', '‘Stemmen’'), ('en', '‘Voting’'), ('de', '‚Abstimmung‘'),
                                       ('es', '«Votación»'), ('fr', '« Vote »')])
def test_the_quotes_per_language(app, lang, out):
    with app.test_request_context(), force_locale(lang):
        assert lifecycle.quoted_phase('stemmen') == out


def test_quoting_a_link_keeps_it_markup(app):
    from markupsafe import Markup
    with app.test_request_context(), force_locale('nl'):
        assert i18n.quoted(Markup('<a href="/x">Wie stemt?</a>')) == Markup('‘<a href="/x">Wie stemt?</a>’')
        assert str(i18n.quoted('<b>')) == '‘<b>’'


def test_the_next_phase_button_uses_the_quotes(app, make_user, on):
    organiser = make_user(organise=True)
    event = _event(organiser, name=f'Knop {_uid()}')
    _issue_in(event, organiser)
    page = _get(_client(app, organiser), f'/events/{event.code}/volgende-fase')[1]
    assert 'Alle vraagstukken naar ‘Voorstellen aanpassen’' in page
    assert '"Voorstellen aanpassen"' not in page


def test_no_double_quotes_around_names_in_the_catalogs():
    from babel.messages.pofile import read_po
    keys = 'phase|statement|what|snap|name|section|label|title'
    for lang in ('nl', 'en', 'de', 'es', 'fr'):
        with open(f'app/translations/{lang}/LC_MESSAGES/messages.po', 'rb') as f:
            catalog = read_po(f)
        for m in catalog:
            texts = [*(m.id if isinstance(m.id, (tuple, list)) else (m.id,)),
                     *(m.string if isinstance(m.string, (tuple, list)) else (m.string,))]
            for text in texts:
                assert not re.search(r'[«„“"‚‘»]\s?%\((' + keys + r')\)s', text or ''), (lang, text)


# ── 6. Resending the confirmation email without JavaScript ──────────────

def test_resending_works_without_javascript(app, db, monkeypatch):
    import importlib
    auth = importlib.import_module('app.routes.auth')
    sent = []
    monkeypatch.setattr(auth, '_send_verify_email', lambda user, *a, **k: sent.append(user.email))
    user = _unverified(db)
    try:
        client = _client(app, lang='nl')
        page = html.unescape(_req(client, 'POST', '/login', data={'email': user.email, 'password': 'Sterk1!ww'})
                             .get_data(as_text=True))
        form = page.split('id="guResendForm"')[1].split('>')[0]
        assert 'method="POST"' in form and 'action="/verify/resend-onbevestigd"' in form
        resp = _req(client, 'POST', '/verify/resend-onbevestigd', data={'email': user.email})
        assert resp.status_code == 303 and resp.headers['Location'].endswith('/login')
        assert sent == [user.email]
        after = _get(client, '/login')[1]
        assert 'Bevestigingsmail opnieuw verzonden' in after and 'gu-alert--success' in after
        # With JavaScript: JSON, no reload.
        resp = _req(client, 'POST', '/verify/resend-onbevestigd', data={'email': user.email},
                    headers={'X-Requested-With': 'XMLHttpRequest'})
        assert resp.status_code == 200 and resp.get_json() == {'ok': True}
    finally:
        db.session.rollback()
        db.session.delete(db.session.get(User, user.id))
        db.session.commit()
