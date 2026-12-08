"""
Step 1q (D): the event page and Denk mee (/gesprekken) do a fixed number of
queries with the blue dots, however many issues: the reads of the user in one
query, the moment the switch went on once, the menu dot once per request.
Counted at 2 and 6 issues, half of them opened and one with a new
contribution, with the switch off and on.

Shared conftest app (CSRF off); make_user removes the users with their issues
and events.
"""
from collections import Counter
from datetime import datetime, timedelta, timezone

import pytest

from app import db as _db, issues, new_markers
from app.models import AppSetting, Post, User
from tests.test_delete_issue import _clean_session  # noqa: F401  (autouse fixture)
from tests.test_events_manage import _event, _issue_in, _uid
from tests.test_issue_polish import _client, _req, make_user  # noqa: F401  (fixture)
from tests.test_proposal_queries import _count_queries, _shape

SIZES = (2, 6)
COUNTS = {}   # filled below, for the report
# With the switch on: the reads of the list, and for the menu dot the issues of
# your events and their reads.
EXTRA = {'event page': 3, 'denk mee': 3}


@pytest.fixture
def since(app, monkeypatch):
    monkeypatch.setitem(app.config, 'EVENTS', True)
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
    monkeypatch.setitem(app.config, 'NEW_MARKERS', False)
    _db.session.rollback()
    row = _db.session.get(AppSetting, new_markers.SINCE_KEY)
    if old is None and row is not None:
        _db.session.delete(row)
    elif row is not None:
        row.value = old
    _db.session.commit()
    new_markers.forget_since()


def _world(app, make_user, monkeypatch, n):
    """An event with n issues of the organiser and n open issues on Denk mee;
    the member opened half of them, after which one got a contribution."""
    organiser, member, other = make_user(organise=True), make_user(), make_user()
    event = _event(organiser)
    client = _client(app, member)
    _req(client, 'GET', f'/{event.code}')
    made = [_issue_in(event, organiser) for _ in range(n)]
    made += [issues.create({'title': f'Vraag {_uid()}', 'intro': 'Uitleg.', 'kind': 'online'}, organiser, lang='nl')
             for _ in range(n)]
    _db.session.commit()
    monkeypatch.setitem(app.config, 'NEW_MARKERS', True)
    for issue in made[::2]:
        _req(client, 'GET', f'/vraagstuk/{issue.id}')
    issue = made[0]
    _db.session.add(Post(thread_id=issue.thread_id, user_id=other.id, author_name='', author_username=other.username,
                         body=f'Bijdrage {_uid()}', source_lang='nl'))
    _db.session.commit()
    return event.code, member.id


def test_the_event_page_and_denk_mee_with_dots(app, make_user, monkeypatch, since):
    counts, shapes = {}, {}
    for n in SIZES:
        code, member_id = _world(app, make_user, monkeypatch, n)
        for switch in (False, True):
            monkeypatch.setitem(app.config, 'NEW_MARKERS', switch)
            new_markers.forget_since()
            for page, path in (('event page', f'/{code}'), ('denk mee', '/gesprekken')):
                client = _client(app, _db.session.get(User, member_id), 'nl')
                _req(client, 'GET', path)
                _db.session.commit()
                _db.session.expunge_all()
                with _count_queries() as queries:
                    resp = _req(client, 'GET', path)
                assert resp.status_code == 200
                body = resp.get_data(as_text=True)
                assert ('gu-newdot' in body) == switch, (page, switch)
                counts[(n, page, switch)] = len(queries)
                shapes[(n, page, switch)] = Counter(_shape(s) for s in queries)
    COUNTS.update(counts)
    print('\nnew markers query counts:', counts)
    for page in ('event page', 'denk mee'):
        for switch in (False, True):
            grew = [(s, c) for s, c in shapes[(6, page, switch)].most_common()
                    if c > shapes[(2, page, switch)][s]]
            assert counts[(2, page, switch)] == counts[(6, page, switch)], (page, switch, grew)
        assert counts[(2, page, True)] == counts[(2, page, False)] + EXTRA[page], (page, counts)
