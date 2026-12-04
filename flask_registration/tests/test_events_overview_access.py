"""
Events step 1n (docs/events.md K22, docs/design/denkmee-deelnemer.html):
whoever has access to an event that is not public (the organiser,
moderators, followers of the event, whoever opened the link or the code: the
cookie of K20) sees its issues in Have your say, with the pill "Only for
participants"; others do not (K10). The sentence under the list only with a
row with the pill. The button in Your events always on the right; no comma
before "and online". With EVENTS off as before.

Shared conftest app (CSRF off); every test makes its own data with unique
texts. make_user removes the users with their issues and events.
"""
import html
import re
from datetime import datetime

import pytest

from app import db as _db, events
from app.models import User
from tests.test_delete_issue import _clean_session  # noqa: F401  (autouse fixture)
from tests.test_events_invite import _text
from tests.test_events_manage import _event, _issue_in, _uid
from tests.test_issue_polish import _client, _req, make_user  # noqa: F401  (fixture)
from tests.test_proposal_queries import _count_queries

PILL = 'Alleen voor deelnemers'
HINT = 'Events die niet publiek zijn, zie je alleen als deelnemer.'


@pytest.fixture
def on(app, monkeypatch):
    monkeypatch.setitem(app.config, 'EVENTS', True)


def _get(client, path='/gesprekken'):
    resp = _req(client, 'GET', path)
    assert resp.status_code == 200, (path, resp.status_code)
    return html.unescape(resp.get_data(as_text=True))


def _row(page, title):
    """The row of the issue with this title in Have your say, or None."""
    for row in page.split('<li class="gu-threadlist__row">')[1:]:
        if title in row:
            return row.split('</li>')[0]
    return None


def _world(make_user):
    organiser = make_user(organise=True)
    event = _event(organiser)
    issue = _issue_in(event, organiser)
    return organiser, event, issue


# ── Who sees the issues ──────────────────────────────────────────────────

@pytest.mark.parametrize('who', ['organiser', 'follower', 'moderator', 'cookie', 'cookie_visitor'])
def test_whoever_has_access_sees_them_with_the_pill(app, make_user, on, who):
    organiser, event, issue = _world(make_user)
    if who == 'organiser':
        client = _client(app, organiser)
    elif who == 'follower':
        member = make_user()
        events.toggle_follow(event, member)
        _db.session.commit()
        client = _client(app, member)
    elif who == 'moderator':
        client = _client(app, make_user('moderator'))
    elif who == 'cookie':
        client = _client(app, make_user())
        _req(client, 'GET', f'/{event.code}')
    else:
        client = _client(app)
        _req(client, 'GET', f'/{event.code}')
    page = _get(client)
    row = _row(page, issue.title)
    assert row is not None, who
    pill = row.split('<span class="gu-issuelist__private">')[1].split('</span>')[0]
    assert pill.strip().endswith(PILL) and 'aria-hidden="true"' in pill and '<svg' in pill
    assert HINT in page
    # Also in the filters From events and Ongoing; not in For everyone and Finished.
    for which, shown in (('event', True), ('lopend', True), ('online', False), ('afgerond', False)):
        assert (_row(_get(client, f'/gesprekken?filter={which}'), issue.title) is not None) is shown, which


@pytest.mark.parametrize('who', ['member', 'visitor'])
def test_others_do_not_see_them(app, make_user, on, who):
    _organiser, event, issue = _world(make_user)
    client = _client(app, make_user()) if who == 'member' else _client(app)
    page = _get(client)
    assert _row(page, issue.title) is None and issue.title not in page
    assert events.accessible_event_ids(None) == set()


def test_after_making_public_everyone_without_the_pill(app, make_user, on):
    organiser, event, issue = _world(make_user)
    event.shared_at = datetime.utcnow()
    _db.session.commit()
    for client in (_client(app), _client(app, organiser)):
        page = _get(client)
        row = _row(page, issue.title)
        assert row is not None and 'gu-issuelist__private' not in row


def test_the_hint_only_with_a_pill_row_in_the_shown_list(app, make_user, on):
    organiser, event, issue = _world(make_user)
    client = _client(app, organiser)
    assert HINT in _get(client)
    # For everyone: no row of the event, so no hint.
    assert HINT not in _get(client, '/gesprekken?filter=online')
    # A finished filter without the event's issue: no hint either.
    assert _row(_get(client, '/gesprekken?filter=afgerond'), issue.title) is None
    assert HINT not in _get(client, '/gesprekken?filter=afgerond')
    # The old sentence is gone.
    assert 'staan hier niet' not in _get(_client(app))


def test_an_archived_event_stays_out(app, make_user, on):
    organiser, event, issue = _world(make_user)
    event.archived_at = datetime.utcnow()
    _db.session.commit()
    assert _row(_get(_client(app, organiser)), issue.title) is None


def test_no_link_inside_a_link(app, make_user, on):
    organiser, _event_, issue = _world(make_user)
    page = _get(_client(app, organiser))
    row = _row(page, issue.title)
    depth = 0
    for tag in re.findall(r'<(/?)a\b', row):
        depth += -1 if tag else 1
        assert depth in (0, 1), row
    assert depth == 0
    assert '<a class="gu-threadlist__link' not in row   # the card is a div, the name and the title are links


# ── Your events: the button always on the right ──────────────────────────

def test_your_events_the_button_beside_a_short_and_a_long_top_line(app, make_user, on):
    organiser = make_user(organise=True)
    short = _event(organiser, name=f'Kort {_uid()}', location='Zaal')
    long_place = 'Het grote congrescentrum aan de rivier, zaal 4 tot en met 7, ' * 3
    long = _event(organiser, name=f'Lang {_uid()} ' + 'met een heel lange naam ' * 4, format='hybrid',
                  location=long_place.strip())
    page = _get(_client(app, organiser), '/events')
    for ev in (short, long):
        item = [x for x in page.split('<li class="gu-yourevents__item">')[1:] if f'/{ev.code}"' in x][0]
        item = item.split('</li>')[0]
        body, after = item.split('<div class="gu-yourevents__body">')[1].rsplit('</div>', 1)
        assert '<a class="gu-btn gu-btn--ghost gu-btn--sm gu-yourevents__go"' in after and 'Naar het event' in after
        assert 'gu-yourevents__go' not in body
    css = open(app.static_folder + '/css/kit.css', encoding='utf-8').read()
    rule = css.split('.gu-yourevents__item {')[1].split('}')[0]
    assert 'display: grid' in rule and 'grid-template-columns: minmax(0, 1fr) auto' in rule
    assert 'min-inline-size: 0' in css.split('.gu-yourevents__body {')[1].split('}')[0]


# ── No comma before "and online" ─────────────────────────────────────────

@pytest.mark.parametrize('lang, text', [('nl', 'Forum, Groningen en online'), ('en', 'Forum, Groningen and online'),
                                        ('de', 'Forum, Groningen und online'), ('es', 'Forum, Groningen y en línea'),
                                        ('fr', 'Forum, Groningen et en ligne')])
def test_and_online_without_a_comma(app, make_user, on, lang, text):
    organiser = make_user(organise=True)
    event = _event(organiser, format='hybrid')
    _issue_in(event, organiser)
    invitation = _text(app, event, lang)
    assert text in invitation and ', ' + text.split('Groningen ')[1] not in invitation
    client = _client(app, organiser, lang)
    # The event page, Your events and the label in Have your say (/moderator/events has no place column).
    for path in (f'/{event.code}', '/events', '/gesprekken'):
        page = _get(client, path)
        assert text in page, (lang, path)
        assert 'Groningen, ' + text.split('Groningen ')[1] not in page, (lang, path)


# ── Queries ──────────────────────────────────────────────────────────────

@pytest.mark.parametrize('access', [True, False])
def test_have_your_say_has_a_fixed_number_of_queries(app, make_user, on, access):
    counts = []
    for n in (1, 5):
        organiser, reader = make_user(organise=True), make_user()
        for _ in range(n):
            event = _event(organiser)
            _issue_in(event, organiser)
            if access:
                events.toggle_follow(event, reader)
        _db.session.commit()
        uid = reader.id
        client = _client(app, _db.session.get(User, uid))
        _req(client, 'GET', '/gesprekken')
        _db.session.commit()
        _db.session.expunge_all()
        with _count_queries() as queries:
            page = _req(client, 'GET', '/gesprekken').get_data(as_text=True)
        assert (PILL in page) is access
        counts.append(len(queries))
    assert counts[0] == counts[1], counts


# ── With EVENTS off ──────────────────────────────────────────────────────

def test_with_events_off_as_before(app, make_user):
    organiser, event, issue = _world(make_user)
    page = _get(_client(app, organiser))
    assert 'gu-issuelist__private' not in page and HINT not in page
    assert events.accessible_event_ids(organiser) == set()
