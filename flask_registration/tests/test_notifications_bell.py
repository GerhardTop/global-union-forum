"""
Notifications step M1 (docs/meldingen.md, docs/design/meldingen.html): the
bell in the header with the number of unread notifications (an unread summary
counts as one, from 10 on "9+"), the page Notifications that marks nothing
when it opens, read per notification (/meldingen/<id>/open, only your own),
read when the page it points to is opened directly, "Mark all as read", and
the short signed link in the email (/m/<token>: valid, expired, forged).
"""
import uuid
from datetime import datetime, timedelta

import pytest

from app import db as _db, notifications
from app.models import Digest, Notification, User
from tests.test_delete_issue import _clean_session  # noqa: F401  (fixture)
from tests.test_issue_polish import _client, _issue, _req, make_user  # noqa: F401  (fixture)


def _get(client, path):
    resp = _req(client, 'GET', path)
    return resp.status_code, resp.get_data(as_text=True)


def _row(user, issue=None, minutes=0, key=None):
    """One unread in-app notification: a phase change of the issue (its link is the issue page)."""
    n = Notification(user_id=user.id, category='gevolgd', issue_id=issue.id if issue else None,
                     event_key=key or (f'issue:{issue.id}:phase:bijstellen:{uuid.uuid4().hex[:8]}' if issue
                                       else f'issue:0:phase:bijstellen:{uuid.uuid4().hex[:8]}'),
                     in_app=True, created_at=datetime.utcnow() - timedelta(minutes=minutes))
    _db.session.add(n)
    _db.session.commit()
    return n


def _bell(page):
    return page.split('class="gu-header__bell"')[1].split('</a>')[0]


def _unread(user):
    _db.session.expire_all()
    return notifications.unread_count(_db.session.get(User, user.id))


# ── The bell ─────────────────────────────────────────────────────────────

def test_the_bell_without_and_with_unread_notifications(app, make_user):
    member = make_user()
    assert 'gu-header__bell' not in _get(_client(app), '/faq')[1]            # a visitor: no bell
    page = _get(_client(app, member), '/faq')[1]
    bell = _bell(page)
    assert 'aria-label="Meldingen"' in bell and 'gu-header__badge' not in bell and 'href="/meldingen"' in page
    # Between the language choice and the profile button, also in the header on a phone.
    assert page.index('id="langDd"') < page.index('gu-header__bell') < page.index('id="avatarWrap"')
    issue = _issue(_db, member, f'Bel {uuid.uuid4().hex[:6]}')
    for minutes in range(3):
        _row(member, issue, minutes)
    bell = _bell(_get(_client(app, member), '/faq')[1])
    assert 'aria-label="Meldingen, 3 nieuw"' in bell
    assert '<span class="gu-header__badge" aria-hidden="true">3</span>' in bell
    assert 'aria-label="Notifications, 3 new"' in _bell(_get(_client(app, member, 'en'), '/faq')[1])
    for minutes in range(9):
        _row(member, issue, minutes)
    bell = _bell(_get(_client(app, member), '/faq')[1])
    assert 'aria-label="Meldingen, 12 nieuw"' in bell and '>9+</span>' in bell
    # An unread summary counts as one.
    user = _db.session.get(User, member.id)
    user.has_unread_digest = True
    _db.session.commit()
    assert 'aria-label="Meldingen, 13 nieuw"' in _bell(_get(_client(app, member), '/faq')[1])
    # On the page itself the bell is the current page.
    assert 'aria-current="page"' in _bell(_get(_client(app, member), '/meldingen')[1])


def test_no_banner_in_base_html(app, make_user):
    source = open('app/templates/base.html').read()
    assert 'gu-digest-banner' not in source and 'new notification' not in source and 'daily summary' not in source
    member = make_user()
    _row(member)
    page = _get(_client(app, member), '/faq')[1]
    assert 'gu-digest-banner' not in page and 'nieuwe melding' not in page and 'data-unread-notifications' not in page


# ── The page Notifications ───────────────────────────────────────────────

def test_the_page_marks_nothing_and_lists_newest_first(app, make_user):
    member = make_user()
    issue = _issue(_db, member, f'Plein {uuid.uuid4().hex[:6]}')
    old, new = _row(member, issue, minutes=30), _row(member, issue, minutes=1)
    status, page = _get(_client(app, member), '/meldingen')
    assert status == 200 and _unread(member) == 2
    main = page[page.index('<main'):]
    assert 'gu-back' not in main and 'Global Union Forum</p>' not in main and 'gu-digest__intro' not in main
    assert '<h1 class="gu-profile__title gu-inbox__title">Meldingen</h1>' in main
    assert '>Alles gelezen</button>' in main and '<a href="/profiel/meldingen" class="gu-btn gu-btn--ghost gu-btn--sm gu-inbox__btn">Instellingen</a>' in main
    assert main.index(f'/meldingen/{new.id}/open') < main.index(f'/meldingen/{old.id}/open')
    assert main.count('gu-inbox__item--unread') == 2 and '<span class="gu-sr-only">Nieuw: </span>' in main


def test_open_marks_only_that_notification_and_goes_to_its_page(app, make_user):
    member, other = make_user(), make_user()
    issue = _issue(_db, member, f'Open {uuid.uuid4().hex[:6]}')
    first, second = _row(member, issue), _row(member, issue)
    theirs = _row(other, issue)
    resp = _req(_client(app, member), 'GET', f'/meldingen/{first.id}/open')
    assert resp.status_code == 302 and resp.location.endswith(f'/vraagstuk/{issue.id}')
    _db.session.expire_all()
    assert _db.session.get(Notification, first.id).read_at is not None
    assert _db.session.get(Notification, second.id).read_at is None
    # Someone else's: 404, and it stays unread; a visitor is sent to log in.
    assert _req(_client(app, member), 'GET', f'/meldingen/{theirs.id}/open').status_code == 404
    assert _req(_client(app), 'GET', f'/meldingen/{second.id}/open').status_code == 302
    _db.session.expire_all()
    assert _db.session.get(Notification, theirs.id).read_at is None
    # The bell is right at once.
    assert 'aria-label="Meldingen, 1 nieuw"' in _bell(_get(_client(app, member), '/faq')[1])


def test_mark_all_as_read(app, make_user):
    member = make_user()
    for _ in range(2):
        _row(member)
    user = _db.session.get(User, member.id)
    user.has_unread_digest = True
    _db.session.commit()
    resp = _req(_client(app, member), 'POST', '/meldingen/alles-gelezen')
    assert resp.status_code == 303 and resp.location.endswith('/meldingen')
    assert _unread(member) == 0 and _db.session.get(User, member.id).has_unread_digest is False
    page = _get(_client(app, member), '/meldingen')[1]
    assert 'Alles gelezen' not in page and 'gu-flash' not in page and 'gu-header__badge' not in page
    assert _req(_client(app, member), 'GET', '/meldingen/alles-gelezen').status_code == 405


def test_the_empty_page(app, make_user):
    page = _get(_client(app, make_user()), '/meldingen')[1]
    assert '<p class="gu-inbox__empty">Nog geen meldingen.</p>' in page and 'Alles gelezen' not in page
    assert 'Je hoort het hier' not in page


def test_the_summary_is_one_row_and_its_own_page(app, make_user):
    member = make_user()
    _db.session.add(Digest(user_id=member.id, items_json='[]', created_at=datetime.utcnow()))
    user = _db.session.get(User, member.id)
    user.has_unread_digest = True
    _db.session.commit()
    page = _get(_client(app, member), '/meldingen')[1]
    row = page.split('data-category="samenvatting"')[1].split('</li>')[0]
    weekly = notifications.summary_frequency(_db.session.get(User, member.id)) == 'weekly'
    assert 'href="/meldingen/samenvatting"' in row
    assert ('Je wekelijkse samenvatting.' if weekly else 'Je dagelijkse samenvatting.') in row
    assert 'data-category="samenvatting" data-unread' in page
    assert _db.session.get(User, member.id).has_unread_digest is True          # the list read nothing
    status, page = _get(_client(app, member), '/meldingen/samenvatting')
    assert status == 200 and '<a href="/meldingen" class="gu-back__link" title="Meldingen">' in page
    _db.session.expire_all()
    assert _db.session.get(User, member.id).has_unread_digest is False


# ── Read when the page is opened directly ────────────────────────────────

def test_opening_the_issue_directly_reads_its_notifications(app, make_user):
    member = make_user()
    issue = _issue(_db, member, f'Direct {uuid.uuid4().hex[:6]}')
    other = _issue(_db, member, f'Ander {uuid.uuid4().hex[:6]}')
    mine, elsewhere = _row(member, issue), _row(member, other)
    event_row = _row(member, issue, key=f'event:1:issue:{issue.id}')
    assert _req(_client(app, member), 'GET', f'/vraagstuk/{issue.id}').status_code == 200
    _db.session.expire_all()
    assert _db.session.get(Notification, mine.id).read_at is not None
    assert _db.session.get(Notification, event_row.id).read_at is not None
    assert _db.session.get(Notification, elsewhere.id).read_at is None
    assert 'aria-label="Meldingen, 1 nieuw"' in _bell(_get(_client(app, member), f'/vraagstuk/{issue.id}')[1])


# ── The link in the email ────────────────────────────────────────────────

def _token(app, **kw):
    with app.test_request_context():
        return notifications.open_token(**kw)


def test_the_email_link_reads_and_goes_on_without_logging_in(app, make_user):
    member = make_user()
    issue = _issue(_db, member, f'Mail {uuid.uuid4().hex[:6]}')
    n = _row(member, issue)
    with app.test_request_context():
        subject, html = notifications.email_for(_db.session.get(User, member.id), n)
    assert 'http://localhost/m/' in html and f'/vraagstuk/{issue.id}"' not in html
    assert '<img' not in html                                                # no pixel
    token = html.split('http://localhost/m/')[1].split('"')[0]
    resp = _req(_client(app), 'GET', f'/m/{token}')                        # not logged in
    assert resp.status_code == 302 and resp.location.endswith(f'/vraagstuk/{issue.id}')
    _db.session.expire_all()
    assert _db.session.get(Notification, n.id).read_at is not None


@pytest.mark.parametrize('kind', ['expired', 'forged', 'other salt', 'gone'])
def test_an_expired_or_strange_link_goes_to_the_page(app, make_user, monkeypatch, kind):
    member = make_user()
    n = _row(member)
    token = _token(app, notification=n)
    if kind == 'expired':
        monkeypatch.setattr(notifications, 'OPEN_MAX_AGE', -1)
    elif kind == 'forged':
        token = token[:-4] + ('AAAA' if not token.endswith('AAAA') else 'BBBB')
    elif kind == 'other salt':
        from itsdangerous import URLSafeTimedSerializer
        token = URLSafeTimedSerializer(app.config['SECRET_KEY'], salt='email-verify').dumps({'n': n.id})
    else:
        token = _token(app, notification=n)
        _db.session.delete(_db.session.get(Notification, n.id))
        _db.session.commit()
    resp = _req(_client(app), 'GET', f'/m/{token}')
    assert resp.status_code == 302 and resp.location.endswith('/meldingen')
    if kind != 'gone':
        _db.session.expire_all()
        assert _db.session.get(Notification, n.id).read_at is None
    page = _get(_client(app, member), '/meldingen')[1]
    assert 'gu-flash' not in page                                           # no error message


def test_the_summary_email_link_reads_the_summary(app, make_user):
    member = make_user()
    old = Digest(user_id=member.id, items_json='[]', created_at=datetime.utcnow() - timedelta(days=1))
    new = Digest(user_id=member.id, items_json='[]', created_at=datetime.utcnow())
    _db.session.add_all([old, new])
    user = _db.session.get(User, member.id)
    user.has_unread_digest = True
    _db.session.commit()
    # An older summary does not read the newest one.
    resp = _req(_client(app), 'GET', f'/m/{_token(app, digest=old)}')
    assert resp.location.endswith('/meldingen/samenvatting')
    _db.session.expire_all()
    assert _db.session.get(User, member.id).has_unread_digest is True
    resp = _req(_client(app), 'GET', f'/m/{_token(app, digest=new)}')
    assert resp.status_code == 302 and resp.location.endswith('/meldingen/samenvatting')
    _db.session.expire_all()
    assert _db.session.get(User, member.id).has_unread_digest is False
    with app.test_request_context():
        from app import digest
        _subject, html = digest._email([], 'nl', open_url=notifications.open_url(digest=new))
    assert 'http://localhost/m/' in html


def test_the_privacy_statement_says_only_a_click_counts(app):
    page = _get(_client(app), '/privacy')[1]
    assert 'We houden niet bij of je een e-mail opent.' in page and 'Laatst bijgewerkt: 17 december 2026' in page


@pytest.mark.parametrize('lang', ['nl', 'en'])
def test_the_pages_pass_the_accessibility_checks(app, make_user, lang):
    from tests.test_accessibility import _report, problems
    member, empty = make_user(), make_user()
    issue = _issue(_db, member, f'Toegang {uuid.uuid4().hex[:6]}')
    _row(member, issue)
    _db.session.add(Digest(user_id=member.id, items_json='[]', created_at=datetime.utcnow()))
    _db.session.commit()
    found = {}
    for client, path in ((_client(app, member, lang), '/meldingen'), (_client(app, empty, lang), '/meldingen'),
                         (_client(app, member, lang), '/meldingen/samenvatting'), (_client(app, member, lang), '/faq')):
        status, page = _get(client, path)
        assert status == 200
        for problem in problems(page):
            found.setdefault(path, []).append(problem)
    assert found == {}, _report(found)
