"""Monthly figures (app/metrics.py, /admin/cijfers): every figure on a small
set of data in a month of its own, a month is closed once, filling leaves
what cannot be derived empty, page views are counted without personal data
and without bots, only an admin sees the page, the export holds every month,
and the fixed costs count in the costs."""
import uuid
from datetime import datetime, timedelta
from decimal import Decimal

import pytest
from flask import g
from flask_babel import refresh

from app import db as _db
from app import metrics
from app.models import (REMOVING_ACTIONS, AiUsage, ConductCase, Event, FixedCost, Issue, IssueFollowup,
                        IssueProposal, IssueProposalSupport, IssueProposalVote, IssueReport, ModerationAction,
                        MonthlyMetric, ParticipantProfile, Post, PostLike, PostReport, QualityAward, Thread, User,
                        Warning)

MONTH = '2024-02'
AT = datetime(2024, 2, 10, 12, 0)


def _uid():
    return uuid.uuid4().hex[:8]


@pytest.fixture
def clean(app):
    """Everything made in the test goes afterwards, newest first; and the
    monthly rows and fixed costs written during the test."""
    made = []
    first_metric = _db.session.query(_db.func.max(MonthlyMetric.id)).scalar() or 0
    first_cost = _db.session.query(_db.func.max(FixedCost.id)).scalar() or 0
    first_ai = _db.session.query(_db.func.max(AiUsage.id)).scalar() or 0
    yield made
    _db.session.rollback()
    for obj in reversed(made):
        obj = _db.session.get(type(obj), obj.id)
        if obj is not None:
            _db.session.delete(obj)
            _db.session.flush()
    _db.session.commit()
    with _db.engine.begin() as conn:
        conn.execute(MonthlyMetric.__table__.delete().where(MonthlyMetric.__table__.c.id > first_metric))
        conn.execute(FixedCost.__table__.delete().where(FixedCost.__table__.c.id > first_cost))
        conn.execute(AiUsage.__table__.delete().where(AiUsage.__table__.c.id > first_ai))
    _db.session.expunge_all()


def _add(made, obj):
    _db.session.add(obj)
    _db.session.flush()
    made.append(obj)
    return obj


def _user(made, at=AT, **kw):
    name = f'm_{_uid()}'
    return _add(made, User(username=name, email=f'{name}@example.com', verified=True, password_hash='x',
                           created_at=at, **kw))


def _world(made):
    """Two people in MONTH, and what they did in it."""
    anna, ben = _user(made), _user(made)
    thread = _add(made, Thread(eyebrow='T', title_prefix=f'Cijfers {_uid()}', created_at=AT))
    issue = _add(made, Issue(title=f'Vraag {_uid()}', created_by_id=anna.id, thread_id=thread.id, created_at=AT))

    def post(user, **kw):
        return _add(made, Post(thread_id=thread.id, user_id=user.id if user else None, author_name='x',
                               author_username=user.username if user else 'weg', body='Tekst', source_lang='nl',
                               **{'created_at': AT, **kw}))
    post(anna, is_op=True)                                   # the opening: not a contribution
    marked = post(anna)                                      # a contribution with a quality mark
    plain = post(ben)                                        # a contribution without one
    post(None)                                               # an anonymised account still counts
    post(ben, kind='feit', fact_title='Een feit')            # a fact
    post(anna, is_demo=True)                                 # demo content: not counted
    post(anna, created_at=AT + timedelta(days=30))           # another month
    _add(made, QualityAward(post_id=marked.id, status='toegekend', criterion='K1'))
    _add(made, QualityAward(post_id=plain.id, status='afgewezen'))
    proposal = _add(made, IssueProposal(issue_id=issue.id, statement='Doe het', created_by_id=ben.id,
                                        created_at=AT))
    _add(made, IssueProposalVote(proposal_id=proposal.id, user_id=anna.id, choice='voor', created_at=AT))
    carol = _user(made)                                      # only supports: an active participant
    _add(made, IssueProposalSupport(proposal_id=proposal.id, user_id=carol.id, created_at=AT))
    _add(made, PostLike(post_id=plain.id, user_id=anna.id, stance='eens', created_at=AT))
    _add(made, Event(code=f'C{_uid()[:7]}', name='Avond', created_by_id=anna.id, created_at=AT))
    _add(made, IssueFollowup(issue_id=issue.id, author_id=anna.id, body='In de krant', created_at=AT))
    _add(made, ParticipantProfile(user_id=anna.id, answered_at=AT))   # a voter who answered: counts
    _add(made, ParticipantProfile(user_id=ben.id, answered_at=AT))    # answered in the profile, no vote: not
    _add(made, PostReport(post_id=plain.id, reason='spam', created_at=AT))
    _add(made, IssueReport(issue_id=issue.id, reason='twijfel', source='ai', created_at=AT))   # the AI: not a report
    _add(made, ConductCase(post_id=plain.id, action=REMOVING_ACTIONS[0], acted_at=AT))
    _add(made, ModerationAction(action='hide', target_type='issue', target_id=issue.id, created_at=AT))
    _add(made, Warning(user_id=ben.id, message='Let op', created_at=AT))
    _db.session.commit()
    with _db.engine.begin() as conn:
        conn.execute(AiUsage.__table__.insert().values(created_at=AT, purpose='translation',
                                                       model='claude-opus-5-5', input_tokens=1_000_000,
                                                       output_tokens=100_000, tenant='gu'))
    _db.session.add(FixedCost(month=MONTH, kind='hosting', amount=Decimal('7.50')))
    _db.session.add(FixedCost(month=MONTH, kind='database', amount=Decimal('2.25')))
    _db.session.commit()
    return anna, ben, carol


EXPECTED = {
    'new_accounts': 3, 'active_participants': 3, 'new_issues': 1, 'contributions': 3, 'facts': 1,
    'proposals': 1, 'votes': 1, 'events': 1, 'followups': 1, 'representativeness': 1,
    'quality_share': 33.3, 'reports': 1, 'enforcements': 3, 'ai_costs': 6.0, 'fixed_costs': 9.75,
}


def test_every_figure_on_a_small_set(app, clean):
    _world(clean)
    assert metrics.compute(MONTH) == EXPECTED
    assert {m.key for m in metrics.METRICS} == set(EXPECTED) | {'page_views'}


def test_answers_without_a_vote_do_not_count(app, clean):
    """The questions can be answered in the profile without voting: only
    voters of the month count, and a stored row of the old definition is
    computed again once."""
    anna, ben, _carol = _world(clean)
    assert metrics.compute(MONTH)['representativeness'] == 1
    t = MonthlyMetric.__table__
    with _db.engine.begin() as conn:
        conn.execute(t.insert().values(tenant='gu', month=MONTH, key='representativeness', value=2.0,
                                       computed_at=datetime(2026, 12, 1)))
    assert metrics.recompute_redefined() >= 1
    assert metrics.stored([MONTH])[MONTH]['representativeness'] == 1.0
    assert metrics.recompute_redefined() == 0                  # once


def test_answers_cannot_outlive_their_account(app):
    """Every way an account goes takes its answers along
    (participants.delete_for_user); the database refuses answers without an
    account."""
    col = ParticipantProfile.__table__.c.user_id
    assert not col.nullable and [fk.column.table.name for fk in col.foreign_keys] == ['users']
    import inspect
    from app import cli, users
    from app.routes import admin
    assert 'participants.delete_for_user' in inspect.getsource(users.anonymise)
    assert 'participants.delete_for_user' in inspect.getsource(admin)
    assert 'participants.delete_for_user' in inspect.getsource(cli)
    assert 'participant_profiles' in cli.RESET_USER_TABLES


def test_a_month_is_closed_once(app, clean):
    _world(clean)
    added = metrics.close_month(MONTH)
    assert added == len(EXPECTED)
    assert metrics.close_month(MONTH) == 0                     # a second time: nothing
    _user(clean)                                               # later data does not change a closed month
    _db.session.commit()
    assert metrics.close_month(MONTH) == 0
    assert metrics.stored([MONTH])[MONTH] == {k: float(v) for k, v in EXPECTED.items()}
    with pytest.raises(ValueError):
        metrics.close_month(metrics.current_month())             # the current month is never stored


def test_filling_leaves_what_cannot_be_derived_empty(app, clean):
    _world(clean)
    _user(clean, at=AT - timedelta(days=30))                  # an account in the month before
    _db.session.commit()
    done = metrics.fill()
    assert MONTH in done and metrics.previous(MONTH) in done
    assert metrics.current_month() not in done
    rows = metrics.stored([MONTH, metrics.previous(MONTH)])
    assert 'page_views' not in rows[MONTH]                     # empty, not 0
    assert rows[MONTH]['new_accounts'] == 3
    assert 'ai_costs' not in rows.get(metrics.previous(MONTH), {})   # before the AI usage was recorded
    assert metrics.fill()[MONTH] == 0                          # again: nothing more
    out = app.test_cli_runner().invoke(args=['maandcijfers-vullen'])
    assert out.exit_code == 0 and f'{MONTH}: 0 cijfers toegevoegd' in out.output


def test_the_tick_closes_the_previous_month(app, clean, monkeypatch):
    month = metrics.previous(metrics.current_month())
    monkeypatch.setenv('TICK_SECRET', 'tik-geheim')
    from app import background_figures, content_jobs, digest
    monkeypatch.setattr(content_jobs, 'backfill', lambda **kw: 0)
    monkeypatch.setattr(background_figures, 'backfill', lambda: (0, 0))
    monkeypatch.setattr(background_figures, 'refresh_eurostat_catalog', lambda: None)
    monkeypatch.setattr(digest, 'tick', lambda: {})
    with _db.engine.begin() as conn:      # this month may be closed by another test: start without it
        conn.execute(MonthlyMetric.__table__.delete().where(MonthlyMetric.__table__.c.month == month))
    first = app.test_client().post('/intern/tik', headers={'Authorization': 'Bearer tik-geheim'}).get_json()
    assert first['monthly_metrics'] > 0 and metrics.is_closed(month)
    again = app.test_client().post('/intern/tik', headers={'Authorization': 'Bearer tik-geheim'}).get_json()
    assert again['monthly_metrics'] == 0


def test_page_views_without_personal_data_and_without_bots(app, clean):
    month = metrics.current_month()
    metrics.flush()
    c = app.test_client()
    browser = {'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 14_0) AppleWebKit/605.1.15 Safari/605.1.15'}
    before = metrics.pending(month)
    assert c.get('/faq', headers=browser).status_code == 200
    assert metrics.pending(month) == before + 1
    for path, headers in (('/faq', {'User-Agent': 'Googlebot/2.1 (+http://www.google.com/bot.html)'}),
                          ('/faq', {'User-Agent': ''}),                            # no user agent
                          ('/faq', {**browser, 'X-GU-Background': '1'}),         # the page asks itself
                          ('/health', browser), ('/static/css/kit.css', browser),
                          ('/admin', browser), ('/bestaat-niet-' + _uid(), browser)):
        c.get(path, headers=headers)
    c.post('/faq', headers=browser)
    assert metrics.pending(month) == before + 1
    stored_before = metrics.stored([month]).get(month, {}).get('page_views', 0)
    assert metrics.flush() >= 1 and metrics.pending(month) == 0
    assert metrics.stored([month])[month]['page_views'] == stored_before + before + 1
    # Only a number per month: no IP address, no user, no cookie in the table.
    assert {c.name for c in MonthlyMetric.__table__.columns} == {'id', 'tenant', 'month', 'key', 'value',
                                                                 'computed_at'}


def test_is_bot():
    assert metrics.is_bot('') and metrics.is_bot('curl/8.4.0') and metrics.is_bot('python-requests/2.31')
    assert metrics.is_bot('Mozilla/5.0 (compatible; bingbot/2.0)')
    assert not metrics.is_bot('Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) Mobile/15E148 Safari/604.1')


def _as(app, user, lang='en'):
    c = app.test_client()
    with c.session_transaction() as s:
        s['lang'] = lang
        if user is not None:
            s['_user_id'] = str(user.id)
            s['_fresh'] = True
    g.pop('_login_user', None)
    refresh()
    return c


def test_only_an_admin_sees_the_figures(app, clean):
    member, moderator, admin = _user(clean, at=datetime.utcnow()), _user(clean, at=datetime.utcnow()), \
        _user(clean, at=datetime.utcnow(), is_admin=True)
    moderator.set_role('moderator')
    _db.session.commit()
    for path in ('/admin/cijfers', '/admin/cijfers/export'):
        assert _as(app, None).get(path).status_code == 302
        assert _as(app, member).get(path).status_code == 403
        assert _as(app, moderator).get(path).status_code == 403
    resp = _as(app, admin).get('/admin/cijfers')
    html = resp.get_data(as_text=True)
    assert resp.status_code == 200
    for block in metrics.BLOCKS:
        assert f'data-metrics-block="{block}"' in html
    for m in metrics.METRICS:
        assert f'data-metric="{m.key}"' in html
    assert 'href="/admin/cijfers/export"' in html and '<caption>' in html and 'role="img"' in html
    assert _as(app, admin).get('/admin/cijfers?periode=alle').status_code == 200
    assert '/admin/cijfers' in _as(app, admin).get('/admin').get_data(as_text=True)
    nl = _as(app, admin, 'nl').get('/admin/cijfers').get_data(as_text=True)
    assert 'Bereik' in nl and 'Vaste kosten' in nl and 'Exporteren' in nl


def test_the_export_holds_every_month(app, clean):
    _world(clean)
    admin = _user(clean, at=datetime.utcnow(), is_admin=True)
    _db.session.commit()
    metrics.fill()
    resp = _as(app, admin).get('/admin/cijfers/export')
    assert resp.status_code == 200 and resp.mimetype == 'text/csv'
    lines = resp.get_data(as_text=True).splitlines()
    assert lines[0] == 'month,' + ','.join(m.key for m in metrics.METRICS)
    months = [line.split(',')[0] for line in lines[1:]]
    assert months == metrics.months_between(months[0], metrics.current_month())
    assert months[0] <= MONTH
    row = dict(zip(lines[0].split(','), lines[1 + months.index(MONTH)].split(',')))
    assert row['page_views'] == '' and row['new_accounts'] == '3'
    assert row['ai_costs'] == '6.00' and row['fixed_costs'] == '9.75' and row['quality_share'] == '33.3'


def test_fixed_costs_add_change_delete(app, clean):
    admin = _user(clean, at=datetime.utcnow(), is_admin=True)
    _db.session.commit()
    month = '2024-03'
    metrics.close_month(month)
    c = _as(app, admin)
    resp = c.post('/admin/cijfers/kosten', data={'month': month, 'kind': 'hosting', 'amount': '12,50'})
    assert resp.status_code == 303
    cost = FixedCost.query.filter_by(month=month).one()
    assert cost.amount == Decimal('12.50') and cost.kind == 'hosting'
    assert metrics.stored([month])[month]['fixed_costs'] == 12.5        # the closed month follows
    assert c.post(f'/admin/cijfers/kosten/{cost.id}',
                  data={'month': month, 'kind': 'email', 'amount': '20'}).status_code == 303
    _db.session.expire_all()
    assert (cost.kind, cost.amount) == ('email', Decimal('20.00'))
    assert metrics.stored([month])[month]['fixed_costs'] == 20.0
    bad = c.post('/admin/cijfers/kosten', data={'month': '2024-13', 'kind': 'x', 'amount': 'veel'})
    assert bad.status_code == 422
    assert bad.get_data(as_text=True).count('gu-input--error"') == 3   # the three fields
    assert FixedCost.query.filter_by(month=month).count() == 1
    assert c.post(f'/admin/cijfers/kosten/{cost.id}/verwijderen').status_code == 303
    assert FixedCost.query.filter_by(month=month).count() == 0
    assert metrics.stored([month])[month]['fixed_costs'] == 0.0
    page = c.get('/admin/cijfers').get_data(as_text=True)
    assert 'Fixed cost deleted.' in page


def test_the_overview_starts_at_the_first_month_with_figures(app, clean, monkeypatch):
    now = metrics.current_month()
    start = metrics.previous(metrics.previous(now))
    monkeypatch.setattr(metrics, 'start_month', lambda tenant=metrics.TENANT: start)
    assert metrics.overview_months() == [start, metrics.previous(now), now]        # not 12 months
    assert metrics.overview_months(all_months=True) == [start, metrics.previous(now), now]
    # A difference of 0 reads "equal to <month>", not "+0".
    monkeypatch.setattr(metrics, 'series', lambda months: {m.key: [5] * len(months) for m in metrics.METRICS})
    admin = _user(clean, at=datetime.utcnow(), is_admin=True)
    _db.session.commit()
    html = _as(app, admin).get('/admin/cijfers').get_data(as_text=True)
    assert '(equal to ' in html and '+0' not in html
    assert 'No figure</td>' not in html
    nl = _as(app, admin, 'nl').get('/admin/cijfers').get_data(as_text=True)
    assert '(gelijk aan ' in nl
