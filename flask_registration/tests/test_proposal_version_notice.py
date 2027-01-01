"""
A new version of a proposal is announced (PROPOSAL_DIALOGUE, step 2 of the
build order of 30 December 2026): in the app and by email to who reacted to
the proposal (also with a reply) or supports it, not to who changed it, and in
the summary as one line per issue ("Changed: ‘A’, ‘B’ and ‘C’").

Per proposal at most one unread notification per person; another version gives
it the new time. The email at most once per proposal a day, also with the
notification in the app off. Every test makes its own users, issue and texts.
"""
import json
import uuid
from datetime import datetime, timedelta

import pytest

from app import digest, notifications
from app import issue_lifecycle as lifecycle
from app import issue_proposals as ip
from app.models import Notification, Post
from tests.test_issue_polish import _client, _get, _issue, _req, make_user  # noqa: F401  (fixture)
from tests.test_issue_lifecycle import mails  # noqa: F401  (fixture)
from tests.test_forum_conduct import _fresh_rate_limits, fake_ai  # noqa: F401  (autouse)


@pytest.fixture
def dialogue(app, monkeypatch):
    monkeypatch.setitem(app.config, 'PROPOSAL_DIALOGUE', True)


def _text(label):
    return f'{label} {uuid.uuid4().hex[:8]}'


def _prefs(db, user, app_on, email_on):
    user.notif_prefs = json.dumps({'versie': {'app': app_on, 'email': email_on}})
    db.session.commit()


def _react(db, issue, user, proposal, parent=None):
    post = Post(thread_id=issue.thread_id, user_id=user.id, author_name='', author_username=user.username,
                body=_text('Reactie'), source_lang='nl', issue_proposal_id=proposal.id,
                proposal_version=ip.current_version(proposal), parent_id=parent.id if parent else None)
    db.session.add(post)
    db.session.commit()
    return post


def _world(db, make_user):
    host, reactor, replier, supporter, outsider = (make_user() for _ in range(5))
    issue = _issue(db, host, title=_text('Vraagstuk'))
    proposal = ip.create(issue, host, _text('Stelling'))
    db.session.flush()
    ip.support(proposal, supporter)
    db.session.commit()
    top = _react(db, issue, reactor, proposal)
    _react(db, issue, replier, proposal, parent=top)
    issue.phase = 'bijstellen'
    db.session.commit()
    return host, reactor, replier, supporter, outsider, issue, proposal


def _revise(app, host, issue, proposal, n):
    r = _req(_client(app, host), 'POST', f'/vraagstuk/{issue.id}/voorstel/{proposal.id}/bijstellen',
             data={'statement': f'{proposal.statement} versie {n}', 'explanation': f'Toelichting {n}.'})
    assert r.status_code in (302, 303), r.status_code


def _rows(user, proposal):
    return Notification.query.filter(Notification.user_id == user.id, Notification.category == 'versie',
                                     Notification.event_key.like(f'issueproposal:{proposal.id}:version:%')).all()


# ── In the app ───────────────────────────────────────────────────────────────

def test_who_hears_of_a_new_version(app, db, make_user, dialogue):
    host, reactor, replier, supporter, outsider, issue, proposal = _world(db, make_user)
    _revise(app, host, issue, proposal, 2)
    for user in (reactor, replier, supporter):
        rows = _rows(user, proposal)
        assert len(rows) == 1 and rows[0].in_app and rows[0].event_key.endswith(':version:2'), user
    assert _rows(host, proposal) == [] and _rows(outsider, proposal) == []
    # The text and the link; opening the proposal page reads it.
    row = _rows(reactor, proposal)[0]
    with app.test_request_context():
        text, url = notifications.notification_line(row, 'nl')
        assert text == f'Het voorstel ‘{proposal.statement}’ is aangepast.'
        assert url == f'/vraagstuk/{issue.id}/voorstel/{proposal.id}'
        assert notifications.notification_line(row, 'en')[0] == f'The proposal ‘{proposal.statement}’ has been changed.'
    page = _get(app, '/meldingen', reactor)
    assert f'‘{proposal.statement}’ is aangepast.' in page
    _get(app, f'/vraagstuk/{issue.id}/voorstel/{proposal.id}', reactor)
    db.session.expire_all()
    assert _rows(reactor, proposal)[0].read_at is not None


def test_bundled_while_unread_and_new_after_reading(app, db, make_user, dialogue):
    host, reactor, replier, supporter, outsider, issue, proposal = _world(db, make_user)
    _revise(app, host, issue, proposal, 2)
    first = _rows(reactor, proposal)[0]
    first_id, first_at = first.id, first.created_at
    first.created_at = first_at - timedelta(hours=3)   # so the new time is clearly later
    db.session.commit()
    _revise(app, host, issue, proposal, 3)
    db.session.expire_all()
    rows = _rows(reactor, proposal)
    assert [r.id for r in rows] == [first_id] and rows[0].event_key.endswith(':version:3')
    assert rows[0].created_at > first_at - timedelta(hours=3)
    _req(_client(app, reactor), 'GET', f'/meldingen/{first_id}/open')
    _revise(app, host, issue, proposal, 4)
    db.session.expire_all()
    rows = sorted(_rows(reactor, proposal), key=lambda r: r.id)
    assert len(rows) == 2 and rows[0].read_at is not None and rows[1].read_at is None
    assert rows[1].event_key.endswith(':version:4')


def test_hidden_proposal_only_for_who_may_still_see_it(app, db, make_user, dialogue):
    from app import issues
    host, reactor, replier, supporter, outsider, issue, proposal = _world(db, make_user)
    moderator = make_user(admin=True)
    ip.support(proposal, moderator)
    issues.hide(proposal, moderator)
    db.session.commit()
    with app.test_request_context():
        notifications.notify_new_version(proposal, host.id)
        db.session.commit()
    assert _rows(reactor, proposal) == [] and _rows(supporter, proposal) == []
    assert len(_rows(moderator, proposal)) == 1


@pytest.mark.parametrize('app_on, email_on', [(True, False), (False, True), (True, True), (False, False)])
def test_every_combination_of_app_and_email(app, db, make_user, dialogue, mails, app_on, email_on):
    host, reactor, replier, supporter, outsider, issue, proposal = _world(db, make_user)
    _prefs(db, reactor, app_on, email_on)
    _revise(app, host, issue, proposal, 2)
    rows = _rows(reactor, proposal)
    to_reactor = [m for m in mails if m[0] == reactor.email]
    if not app_on and not email_on:
        assert rows == [] and to_reactor == []
        return
    assert len(rows) == 1 and rows[0].in_app == app_on
    assert len(to_reactor) == (1 if email_on else 0)
    if email_on:
        assert to_reactor[0][1] == 'Een voorstel is aangepast' and '/m/' in to_reactor[0][2]
    # In the app it shows only with the app switch on.
    assert (f'‘{proposal.statement}’ is aangepast.' in _get(app, '/meldingen', reactor)) == app_on
    # Another version the same day: no second email, however the rows go.
    _revise(app, host, issue, proposal, 3)
    assert len([m for m in mails if m[0] == reactor.email]) == (1 if email_on else 0)


def test_email_at_most_once_a_day_per_proposal(app, db, make_user, dialogue, mails):
    host, reactor, replier, supporter, outsider, issue, proposal = _world(db, make_user)
    _prefs(db, reactor, False, True)
    other = ip.create(issue, host, _text('Tweede stelling'))
    db.session.flush()
    ip.support(other, reactor)
    db.session.commit()
    _revise(app, host, issue, proposal, 2)
    _revise(app, host, issue, other, 2)        # another proposal: its own email
    _revise(app, host, issue, proposal, 3)     # the same proposal again: none
    assert len([m for m in mails if m[0] == reactor.email]) == 2
    with app.test_request_context():           # a day later: one again
        ip.revise(proposal, proposal.statement + ' later', '')
        notifications.notify_new_version(proposal, host.id, now=datetime.utcnow() + timedelta(days=1, minutes=1))
        db.session.commit()
    assert len([m for m in mails if m[0] == reactor.email]) == 3


def test_setting_only_with_the_switch_on(app, db, make_user, monkeypatch):
    user = make_user()
    label = 'Een voorstel waarop je reageerde of dat je steunt, is aangepast'
    assert label not in _get(app, '/profiel/meldingen', user)
    monkeypatch.setitem(app.config, 'PROPOSAL_DIALOGUE', True)
    page = _get(app, '/profiel/meldingen', user)
    assert label in page and 'name="versie_app"' in page


def test_switch_off_no_notification_and_no_summary_line(app, db, make_user):
    host, reactor, replier, supporter, outsider, issue, proposal = _world(db, make_user)
    since = datetime.utcnow() - timedelta(minutes=1)
    _revise(app, host, issue, proposal, 2)
    assert _rows(reactor, proposal) == []
    assert 'voorstel_aangepast' not in {c['type'] for c in lifecycle.changes(issue, since)}


def test_the_threshold_notification_keeps_its_text(app, db, make_user, dialogue):
    host = make_user()
    issue = _issue(db, host, title=_text('Vraagstuk'))
    proposal = ip.create(issue, host, _text('Stelling'))
    db.session.commit()
    row = Notification(user_id=host.id, category='voorstel', issue_id=issue.id, thread_id=issue.thread_id,
                       event_key=f'issueproposal:{proposal.id}:threshold')
    db.session.add(row)
    db.session.commit()
    with app.test_request_context():
        assert 'genoeg steun' in notifications.notification_line(row, 'nl')[0]


# ── In the summary ───────────────────────────────────────────────────────────

EXPECTED = {
    1: {'nl': 'Aangepast: ‘P0’', 'en': 'Changed: ‘P0’', 'de': 'Geändert: ‚P0‘',
        'es': 'Modificadas: «P0»', 'fr': 'Modifiées : « P0 »', 'ja': '変更：「P0」',
        'pt': 'Alteradas: «P0»', 'it': 'Modificate: «P0»'},
    3: {'nl': 'Aangepast: ‘P0’, ‘P1’ en ‘P2’', 'en': 'Changed: ‘P0’, ‘P1’, and ‘P2’',
        'de': 'Geändert: ‚P0‘, ‚P1‘ und ‚P2‘', 'es': 'Modificadas: «P0», «P1» y «P2»',
        'fr': 'Modifiées : « P0 », « P1 » et « P2 »', 'ja': '変更：「P0」、「P1」、「P2」',
        'pt': 'Alteradas: «P0», «P1» e «P2»', 'it': 'Modificate: «P0», «P1» e «P2»'},
    5: {'nl': 'Aangepast: ‘P0’, ‘P1’, ‘P2’ en nog 2', 'en': 'Changed: ‘P0’, ‘P1’, ‘P2’ and 2 more',
        'de': 'Geändert: ‚P0‘, ‚P1‘, ‚P2‘ und 2 weitere', 'es': 'Modificadas: «P0», «P1», «P2» y 2 más',
        'fr': 'Modifiées : « P0 », « P1 », « P2 » et 2 autres', 'ja': '変更：「P0」、「P1」、「P2」ほか2件',
        'pt': 'Alteradas: «P0», «P1», «P2» e mais 2', 'it': 'Modificate: «P0», «P1», «P2» e 2 in più'},
}


@pytest.mark.parametrize('n', [1, 3, 5])
def test_summary_line_in_every_language(app, db, make_user, dialogue, n):
    from flask import render_template
    from app import i18n
    host, member = make_user(), make_user()
    issue = _issue(db, host, title=_text('Vraagstuk'))
    since = datetime.utcnow() - timedelta(minutes=5)
    proposals = []
    for i in range(n + 1):
        p = ip.create(issue, host, f'P{i}')
        db.session.flush()
        proposals.append(p)
    db.session.commit()
    for i, p in enumerate(proposals[:n]):
        ip.revise(p, f'P{i}', 'Nieuw.', now=datetime.utcnow() - timedelta(minutes=4 - i * 0.1))
        if i == 0:   # more versions: still once
            ip.revise(p, 'P0', 'Nog nieuwer.', now=datetime.utcnow() - timedelta(minutes=1))
    hidden = proposals[n]
    ip.revise(hidden, hidden.statement, 'Verborgen.', now=datetime.utcnow() - timedelta(minutes=2))
    hidden.hidden_at = datetime.utcnow()
    db.session.commit()
    change = next(c for c in lifecycle.changes(issue, since) if c['type'] == 'voorstel_aangepast')
    assert change['statements'] == [f'P{i}' for i in range(n)]
    # Every enabled language, however many: a language without an expected line fails here.
    for lang in i18n.enabled_codes():
        assert lang in EXPECTED[n], f'add the expected summary line for {lang}'
        expected = EXPECTED[n][lang]
        with app.test_request_context(), i18n.force(lang):
            html = render_template('forum/_digest_items.html', items=[{'issue_id': issue.id, 'title': 'x',
                                   'changes': [change], 'new_posts': 0, 'new_facts': 0}], base='')
        assert f'<li>{expected}</li>' in html.replace('\u00a0', ' '), (lang, html)


def test_summary_goes_out_for_a_new_version_alone(app, db, make_user, dialogue, mails):
    host, reactor, replier, supporter, outsider, issue, proposal = _world(db, make_user)
    issue.created_at = issue.phase_started_at = datetime.utcnow() - timedelta(days=9)
    reactor.last_digest_at = datetime.utcnow() - timedelta(days=8)
    reactor.summary_frequency = 'weekly'
    db.session.commit()
    ip.revise(proposal, proposal.statement + ' v2', '')
    db.session.commit()
    # Only the new version: the reactions are older than the last summary.
    for post in Post.query.filter_by(issue_proposal_id=proposal.id):
        post.created_at = datetime.utcnow() - timedelta(days=9)
    db.session.commit()
    items = digest.build(reactor)
    assert items and [c['type'] for c in items[0]['changes']] == ['voorstel_aangepast']
    with app.test_request_context():
        assert digest.send_for(reactor) is not None
        assert digest.send_for(reactor) is None   # at most as often as chosen


def test_category_per_brand(app, two_brands):
    from app import db, tenants
    from tests.conftest import remove_users
    from tests.test_brand_texts import _settings
    from tests.test_tenant_isolation import _user
    _settings(PROPOSAL_DIALOGUE=True)
    for brand, shown in (('gu', False), ('test2', True)):
        with tenants.activate(brand), app.test_request_context('/'):
            user = _user(db)
            try:
                assert ('versie' in notifications.allowed_categories(user)) == shown, brand
            finally:
                remove_users([user.id])
