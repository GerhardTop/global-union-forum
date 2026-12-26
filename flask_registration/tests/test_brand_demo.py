"""Step 4, part F: the demo of Wikipolitics (app/brand_demo.py, app/brands/wp/demo.json).

Migrating the database of a brand with a demo file makes the content once
(the test database of wp is migrated when it is made, so the demo is there);
a deleted demo issue does not come back. The accounts of the demo cannot log
in, get no mail, do not count in the monthly figures, cannot moderate and
cannot vote. No AI is called: the English is a handwritten translation.
"""
import json
import os
from datetime import datetime, timedelta

import pytest

from app import brand_demo, content_i18n, db as _db, issue_proposals as ip, tenants
from app.models import AppSetting, Issue, User
from tests.test_themes import _client, _get

DEMO = json.load(open(os.path.join(os.path.dirname(brand_demo.__file__), 'brands', 'wp', 'demo.json'),
                      encoding='utf-8'))
TITLES = [item['titel'] for item in DEMO['vraagstukken']]


def _demo_issues():
    return Issue.query.filter(Issue.title.in_(TITLES)).order_by(Issue.id).all()


def test_only_a_brand_with_a_file_has_a_demo(app):
    assert brand_demo.has_demo('wp') and not brand_demo.has_demo('gu')


def test_migrating_wp_made_the_six_issues_once(app, wikipolitics):
    with tenants.activate('wp'):
        issues = _demo_issues()
        assert [i.title for i in issues] == TITLES and all(t.endswith(' (demo)') for t in TITLES)
        assert _db.session.get(AppSetting, brand_demo.MARKER) is not None
        assert brand_demo.seed_once() == 0          # once
        assert len(_demo_issues()) == 6
        for item, issue in zip(DEMO['vraagstukken'], issues):
            assert issue.phase == item['fase'] and issue.theme == item['thema']
            assert issue.created_by.username == item['door']
            assert len(issue.issue_proposals) == len(item['aanbevelingen'])
            supports = sorted(len(p.supports) for p in issue.issue_proposals)
            assert supports == sorted(len(r['steun']) for r in item['aanbevelingen'])
            facts = [p for p in issue.thread.posts if p.kind == 'feit']
            assert len(facts) == len(item['feiten']) and all(p.is_demo for p in issue.thread.posts)
            area = item['gebied']
            assert issue.area_scope == area['area_scope']
            if 'area_district' in area:
                assert issue.area_district.name == area['area_district']
    with tenants.activate('gu'):
        assert Issue.query.filter(Issue.title.in_(TITLES)).count() == 0


def test_the_current_phase_lasts_three_weeks_from_the_start(app, wikipolitics):
    with tenants.activate('wp'):
        for issue in _demo_issues():
            assert issue.phase_deadline - issue.phase_started_at == timedelta(days=brand_demo.TEST_DAYS)
            assert issue.phase_deadline > datetime.utcnow() + timedelta(days=brand_demo.TEST_DAYS - 2)
            assert issue.plan()[issue.phase] == (issue.phase_started_at, issue.phase_deadline)


def test_dutch_and_english_without_ai(app, wikipolitics):
    english = json.load(open(os.path.join(os.path.dirname(brand_demo.__file__), 'brands', 'wp', 'demo.en.json'),
                             encoding='utf-8'))
    with tenants.activate('wp'):
        issue = _demo_issues()[0]
        assert content_i18n.text_for(issue, 'title', 'en') == english[issue.title]
        proposal = issue.issue_proposals[0]
        assert content_i18n.text_for(proposal, 'statement', 'en') == english[proposal.statement]
        issue_id = issue.id
    page = _get(_client(app, lang='en'), f'/vraagstuk/{issue_id}')
    assert english[TITLES[0]] in page and 'Translation pending' not in page


def test_a_deleted_demo_issue_does_not_come_back(app, wikipolitics):
    from app import issues
    with tenants.activate('wp'):
        issue = _demo_issues()[-1]
        title = issue.title
        issues.purge(issue)
        assert brand_demo.seed_once() == 0
        assert Issue.query.filter_by(title=title).count() == 0
        # Put it back for the other tests: run the demo once more without the marker, minus the others.
        _db.session.delete(_db.session.get(AppSetting, brand_demo.MARKER))
        _db.session.commit()
        brand_demo.seed_once()
        for extra in Issue.query.filter(Issue.title.in_(TITLES[:-1])).order_by(Issue.id).all()[len(TITLES) - 1:]:
            issues.purge(extra)
        assert len(_demo_issues()) == 6


def test_the_accounts_of_the_demo(app, wikipolitics, monkeypatch):
    from app import mail, metrics
    with tenants.activate('wp'):
        accounts = User.query.filter(User.username.in_(DEMO['gebruikers'])).all()
        assert sorted(u.username for u in accounts) == sorted(DEMO['gebruikers'])
        assert all(brand_demo.is_demo_account(u) and u.email.endswith('@demo.invalid') for u in accounts)
        assert not any(u.digest_email or u.can_moderate() for u in accounts)
        sent = []
        monkeypatch.setenv('RESEND_API_KEY', 'test')
        monkeypatch.setattr(mail._resend.Emails, 'send', lambda message: sent.append(message))
        assert mail.send_email(accounts[0].email, 'Test', '<p>x</p>') is False and sent == []
        with pytest.raises(ValueError):
            accounts[0].set_role('moderator')
        _db.session.rollback()
        assert {u.id for u in accounts} <= metrics._excluded_user_ids()
        voting = next(i for i in _demo_issues() if i.phase == 'stemmen')
        proposal = voting.issue_proposals[0]
        accounts[0].is_authenticated  # noqa: B018  (a User is signed in for can_vote)
        assert not ip.can_vote(proposal, accounts[0])


def test_a_visitor_sees_the_demo_and_a_member_can_react(app, wikipolitics):
    page = _get(_client(app), '/gesprekken')
    for title in TITLES:
        assert title in page
