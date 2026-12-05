"""
Step 1o6 (5 December 2026): T13, the state small after the maker also
outside events (before the start, closed, archived; the event page archived;
a closed conversation), no boxes or sentences; T12, the time zone icon after
every clock time, with the city of the zone the time is in; the date in a
state per language via Babel; the shorter message after resending.

Shared conftest app (CSRF off); every test makes its own data with unique
texts. make_user removes the users with their issues and events.
"""
import html
import re
from datetime import datetime, timedelta

import pytest
from flask_babel import force_locale

from app import db as _db, events
from app.models import Thread, User
from tests.test_delete_issue import _clean_session  # noqa: F401  (autouse fixture)
from tests.test_events_1o4 import _unverified
from tests.test_events_1o5 import D1, D2, D3, _days
from tests.test_events_manage import _event, _issue_in, _uid
from tests.test_issue_polish import _client, _issue, _req, make_user  # noqa: F401  (fixture)


@pytest.fixture
def on(app, monkeypatch):
    monkeypatch.setitem(app.config, 'EVENTS', True)


def _get(client, path):
    resp = _req(client, 'GET', path)
    return resp.status_code, html.unescape(resp.get_data(as_text=True))


def _by(page):
    return page.split('class="gu-cockpit__by"')[1].split('</p>')[0]


def _ids_unique(page):
    ids = re.findall(r'\sid="([^"]+)"', page)
    return len(ids) == len(set(ids))


# ── 1. The state after the maker ─────────────────────────────────────────

@pytest.mark.parametrize('lang, text, city', [('nl', 'Open vanaf vrijdag 15 januari om 19:00', 'Tijd in Amsterdam'),
                                              ('en', 'Open from Friday, January 15 at 19:00', 'Time in Amsterdam')])
def test_before_the_start_the_state_after_the_maker(app, db, make_user, lang, text, city):
    host = make_user()
    issue = _issue(db, host, f'Vooraf {_uid()}')
    issue.starts_at = datetime(2027, 1, 15, 18)   # 19:00 in Amsterdam
    db.session.commit()
    page = _get(_client(app, host, lang), f'/vraagstuk/{issue.id}')[1]
    by = _by(page)
    assert f'<span class="gu-cockpit__state">{text} <span class="gu-tz">' in by and f'title="{city}"' in by
    assert 'gu-cockpit__closednote' not in page and 'opens for contributions' not in page
    assert 'gaat open voor bijdragen' not in page


@pytest.mark.parametrize('lang, word', [('nl', 'Gesloten'), ('en', 'Closed')])
def test_a_closed_issue_says_closed_after_the_maker(app, db, make_user, lang, word):
    host = make_user()
    issue = _issue(db, host, f'Dicht {_uid()}')
    issue.is_closed = True
    db.session.commit()
    page = _get(_client(app, host, lang), f'/vraagstuk/{issue.id}')[1]
    assert _by(page).endswith(f'<span aria-hidden="true">·</span> <span class="gu-cockpit__state">{word}</span>')
    title = page.split('<h1')[1].split('</h1>')[0]
    assert 'gu-forum__closed-badge' not in title


@pytest.mark.parametrize('lang, word, closed', [('nl', 'Gearchiveerd', 'Gesloten'), ('en', 'Archived', 'Closed')])
def test_an_archived_issue_says_archived_not_also_closed(app, db, make_user, lang, word, closed):
    admin = make_user(admin=True)
    issue = _issue(db, admin, f'Archief {_uid()}')
    issue.is_closed, issue.archived_at = True, datetime.utcnow()
    db.session.commit()
    page = _get(_client(app, admin, lang), f'/vraagstuk/{issue.id}')[1]
    by = _by(page)
    assert f'<span class="gu-cockpit__state">{word}</span>' in by and closed not in by
    assert 'gu-archived' not in page and f'/vraagstuk/{issue.id}/terug-uit-archief' not in page
    # The button to restore stays on Issue management.
    manage = _get(_client(app, admin, lang), f'/moderator/vraagstuk/{issue.id}/beheer')[1]
    assert 'unarchive' in manage or 'archief' in manage or 'archive' in manage
    assert ('Terug uit archief' if lang == 'nl' else 'Restore from archive') in manage


@pytest.mark.parametrize('lang, word', [('nl', 'Gearchiveerd'), ('en', 'Archived')])
def test_an_archived_event_says_it_after_the_organiser(app, make_user, on, lang, word):
    organiser = make_user(organise=True)
    event = _event(organiser, name=f'Archief {_uid()}')
    event.archived_at = datetime.utcnow()
    _db.session.commit()
    page = _get(_client(app, organiser, lang), f'/{event.code}')[1]
    line = page.split('class="gu-eventpage__by"')[1].split('</p>')[0]
    assert line.endswith(f'<span aria-hidden="true">·</span> <span class="gu-cockpit__state">{word}</span>')
    assert 'gu-archived' not in page


@pytest.mark.parametrize('lang, word', [('nl', 'Gesloten'), ('en', 'Closed')])
def test_a_closed_conversation_has_no_box_and_says_closed_as_text(app, db, make_user, lang, word):
    host = make_user()
    issue = _issue(db, host, f'Gesprek {_uid()}')
    thread = db.session.get(Thread, issue.thread_id)
    thread.is_closed = True
    db.session.commit()
    page = _get(_client(app, host, lang), f'/forum/{thread.id}')[1]
    meta = page.split('class="gu-forum__threadmeta"')[1].split('</div>')[0]
    assert f'<span>{word}</span>' in meta and 'gu-forum__closed-badge' not in meta
    assert 'gu-composer--closed' not in page and 'id="composer"' not in page
    assert 'Dit gesprek is gesloten' not in page and 'This conversation is closed' not in page


def test_a_new_proposal_outside_the_facts_phase_goes_back_to_the_issue(app, db, make_user):
    host = make_user()
    issue = _issue(db, host, f'Later {_uid()}')
    issue.phase = 'stemmen'
    db.session.commit()
    resp = _req(_client(app, host), 'GET', f'/vraagstuk/{issue.id}/voorstellen/nieuw')
    assert resp.status_code == 303 and resp.headers['Location'].endswith(f'/vraagstuk/{issue.id}')


# ── 2. The time zone icon after every clock time ─────────────────────────

def test_the_icon_after_the_state_names_the_city_of_the_event(app, make_user, on):
    organiser = make_user(organise=True)
    event = _event(organiser, name=f'NY {_uid()}', timezone='America/New_York')
    issue = _issue_in(event, organiser)
    page = _get(_client(app, organiser), f'/vraagstuk/{issue.id}')[1]
    state = _by(page).split('gu-cockpit__state')[1]
    assert 'Open vanaf ' in state and 'aria-label="Tijdzone: New York"' in state and 'title="Tijd in New York"' in state
    assert _ids_unique(page)


@pytest.mark.parametrize('now, has_icon', [(datetime(2027, 1, 10, 12), True), (datetime(2027, 1, 15, 19), True),
                                           (datetime(2027, 1, 15, 21, 30), True), (datetime(2027, 1, 31, 12), False)])
def test_every_state_with_a_time_has_the_zone_and_the_end_none(app, make_user, on, now, has_icon):
    event = _event(make_user(organise=True), name=f'Zone {_uid()}')
    _days(event, D1, D2, D3)
    with app.test_request_context():
        state = events.issue_state(event, now)
    assert (state.zone == 'Europe/Amsterdam') is has_icon and (state.zone is None) is not has_icon


def _deadline(issue, hour, minute):
    """The phase deadline tomorrow at hour:minute in Amsterdam (the phase bar then shows the date)."""
    from app import issues
    tomorrow = issues.to_local(datetime.utcnow()).date() + timedelta(days=1)
    issue.phase_deadline = issues.to_utc(datetime(tomorrow.year, tomorrow.month, tomorrow.day, hour, minute))
    _db.session.commit()


def _current_when(page):
    step = page.split('aria-current="step"')[1].split('</li>')[0]
    return step.split('gu-proposal-steps__when">')[1] if 'gu-proposal-steps__when">' in step else ''


def test_no_icon_after_a_date_alone_or_a_relative_time(app, db, make_user):
    host = make_user()
    issue = _issue(db, host, f'Datum {_uid()}')
    _deadline(issue, 23, 59)   # only the date
    page = _get(_client(app, host), f'/vraagstuk/{issue.id}')[1]
    when = _current_when(page)
    assert 'tot ' in when and 'gu-tz' not in when
    _deadline(issue, 16, 30)   # a clock time
    page = _get(_client(app, host), f'/vraagstuk/{issue.id}')[1]
    when = _current_when(page)
    assert '16:30' in when and 'title="Tijd in Amsterdam"' in when and _ids_unique(page)
    # "last 3 days ago" in the line under the title of a conversation: no icon.
    meta = _get(_client(app, host), f'/forum/{issue.thread_id}')[1].split('class="gu-forum__threadmeta"')[1].split('</div>')[0]
    assert 'gu-tz' not in meta


@pytest.mark.parametrize('lang, label', [('de', 'Zeit in Amsterdam'), ('fr', 'Amsterdam')])
def test_the_city_of_the_platform_in_the_language_of_the_reader(app, db, make_user, lang, label):
    host = make_user()
    issue = _issue(db, host, f'Stad {_uid()}')
    _deadline(issue, 16, 30)
    when = _current_when(_get(_client(app, host, lang), f'/vraagstuk/{issue.id}')[1])
    assert '16:30' in when and label in when and 'data-tz-toggle' in when


# ── 3. The date per language via Babel ───────────────────────────────────

@pytest.mark.parametrize('lang, out', [('nl', 'vrijdag 15 januari'), ('en', 'Friday, January 15'),
                                       ('de', 'Freitag, 15. Januar'), ('es', 'viernes, 15 de enero'),
                                       ('fr', 'vendredi 15 janvier')])
def test_the_day_and_date_per_language(app, make_user, on, lang, out):
    event = _event(make_user(organise=True), name=f'Datum {_uid()}')
    _days(event, D1, D2, D3)
    with app.test_request_context():
        with force_locale(lang):
            assert events.day_and_date(datetime(2027, 1, 15, 19)) == out
            assert out in events.issue_state(event, datetime(2027, 1, 10, 12))


def test_german_says_freitag_comma_15_dot_januar(app, make_user, on):
    event = _event(make_user(organise=True), name=f'Deutsch {_uid()}')
    _days(event, D1, D2)
    with app.test_request_context():
        with force_locale('de'):
            assert 'Freitag, 15. Januar' in events.issue_state(event, datetime(2027, 1, 10, 12))
            assert events.date_only(datetime(2027, 1, 30, 10)) == '30. Januar'


# ── 4. The shorter message after resending ───────────────────────────────

@pytest.mark.parametrize('lang, text', [('nl', 'Bevestigingsmail opnieuw verzonden.'),
                                        ('en', 'Confirmation email resent.'),
                                        ('de', 'Bestätigungs-E-Mail erneut verschickt.'),
                                        ('es', 'Correo de confirmación reenviado.'),
                                        ('fr', 'E-mail de confirmation renvoyé.')])
def test_the_message_after_resending_is_short(app, db, monkeypatch, lang, text):
    import importlib
    auth = importlib.import_module('app.routes.auth')
    monkeypatch.setattr(auth, '_send_verify_email', lambda *a, **k: None)
    user = _unverified(db)
    try:
        import json
        client = _client(app, lang=lang)
        # With JavaScript: the text the script shows.
        login = html.unescape(_req(client, 'POST', '/login', data={'email': user.email, 'password': 'Sterk1!ww'})
                              .get_data(as_text=True))
        assert f'var msgResent = {json.dumps(text)};' in login
        # Without JavaScript: the small message at the top.
        _req(client, 'POST', '/verify/resend-onbevestigd', data={'email': user.email})
        after = _get(client, '/login')[1]
        assert text in after and text[:-1] + ' (' not in after
    finally:
        db.session.rollback()
        db.session.delete(db.session.get(User, user.id))
        db.session.commit()
