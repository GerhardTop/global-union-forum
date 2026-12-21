"""
Step 1t, parts B and C (docs/design/andere-grafiek.html, docs/achtergrondcijfers.md).

B: Andere grafiek and Grafiek vragen: rights (maker, organiser, moderator, not
another member), only in the facts phase, at most 3 per issue in 24 hours,
the question in both prompts as data, replacing the old chart in its place,
no result, the notifications, "Chosen at the request of".
C: the relevance check (score 3 falls away, 4 stays, not in the rejected
memory), the new rules 1 and 3, a chart disputed as not relevant by 3
participants on top for the moderator.

Never network, never the real AI: the fakes of tests/test_background_figures.py.
"""
import html
import json
from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest

from app import tenants

from app import background_figures as bf, facts, notifications, quality
from app.models import ChartBlock, ChartSelectionRun, FactChart, FactDispute, Notification, Post
from tests.test_background_figures import (SIPRI, FakeClient, FakeHttp, _answer, _chart, _charts, _issue,
                                           _run_for, made, started, watched)  # noqa: F401  (fixtures)
from tests.test_delete_issue import _clean_session  # noqa: F401  (autouse fixture)
from tests.test_issue_polish import _client, _req, make_user  # noqa: F401  (fixture)


class JudgingClient(FakeClient):
    """FakeClient, and the relevance check answers with `score`."""

    def __init__(self, selection, score=5, **kw):
        super().__init__(selection, **kw)
        self.score = score

    def create(self, **kw):
        if kw.get('system') == tenants.named(bf._RELEVANCE_SYSTEM):
            self.calls.append(kw)
            text = json.dumps({'score': self.score, 'why': 'It is about defence spending.'})
            return SimpleNamespace(content=[SimpleNamespace(text=text)])
        return super().create(**kw)


@pytest.fixture
def extra_hits(monkeypatch):
    """The search finds SIPRI and the made up slugs extra-1 and extra-2."""
    from app.sources import owid
    hits = [owid.SearchHit(slug=s, title=s, subtitle='', entities=['Poland', 'Italy', 'France', 'Germany',
                                                                    'Netherlands'])
            for s in (SIPRI, 'extra-1', 'extra-2')]
    monkeypatch.setattr(owid, 'search', lambda *a, **kw: hits)


def _with_chart(db, user, made, client=None):
    issue = _issue(db, user, made)
    assert bf.run(_run_for(issue).id, client=client or JudgingClient(_answer(_chart())), http=FakeHttp()) == 'done'
    (chart,) = _charts(issue)
    return issue, chart


def _ask(client, issue, question='Hoeveel geven Polen en Italië uit aan defensie?', replaces=None):
    data = {'vraag': question}
    if replaces is not None:
        data['vervangt'] = str(replaces)
    return _req(client, 'POST', f'/vraagstuk/{issue.id}/grafiek-vragen', data=data)


def _page(client, path):
    resp = _req(client, 'GET', path)
    assert resp.status_code == 200, (path, resp.status_code)
    return html.unescape(resp.get_data(as_text=True))


# ── B1: rights, phase, limit ─────────────────────────────────────────────

def test_who_may_ask(app, db, make_user, made, started, watched):
    maker, other, moderator = make_user(), make_user(), make_user(role='moderator')
    issue, chart = _with_chart(db, maker, made)
    path = f'/vraagstuk/{issue.id}/cijfer/{chart.post_id}'
    assert 'Andere grafiek' in _page(_client(app, maker), path)
    assert 'Andere grafiek' in _page(_client(app, moderator), path)
    page = _page(_client(app, other), path)
    assert 'Andere grafiek' not in page and 'Welke grafiek wil je?' not in page
    assert _ask(_client(app, other), issue, replaces=chart.post_id).status_code == 403
    assert _ask(_client(app), issue).status_code in (302, 401)
    assert ChartSelectionRun.query.filter_by(issue_id=issue.id, trigger='request').count() == 0
    assert _ask(_client(app, moderator), issue, replaces=chart.post_id).status_code == 303


def test_the_organiser_of_the_event_may_ask(app, db, make_user, made, started, monkeypatch):
    from app import event_manage
    organiser = make_user(organise=True)
    issue = _issue(db, make_user(), made)
    monkeypatch.setattr(event_manage, 'is_organiser_now', lambda event, user: user.id == organiser.id)
    monkeypatch.setattr(type(issue), 'event', property(lambda self: SimpleNamespace(id=1)), raising=False)
    assert bf.can_request(organiser, issue)
    assert not bf.can_request(make_user(), issue)


def test_only_in_the_facts_phase(app, db, make_user, made, started):
    maker = make_user()
    issue = _issue(db, maker, made)
    assert bf.can_request(maker, issue)
    issue.phase = 'bijstellen'
    db.session.commit()
    assert not bf.can_request(maker, issue)
    assert _ask(_client(app, maker), issue).status_code == 403
    issue.phase = 'feiten'
    issue.is_closed = True
    db.session.commit()
    assert not bf.can_request(maker, issue)


def test_three_per_issue_in_24_hours_for_all_together(app, db, make_user, made, started, watched):
    maker, moderator = make_user(), make_user(role='moderator')
    issue = _issue(db, maker, made)
    page = _page(_client(app, maker), f'/vraagstuk/{issue.id}')
    assert 'Grafiek vragen' in page and 'Nog 3 keer vandaag' in page
    assert _ask(_client(app, maker), issue).status_code == 303
    assert 'Een grafiek wordt gezocht' in _page(_client(app, maker), f'/vraagstuk/{issue.id}')
    # The round ends without a chart: it still counts.
    run_row = _run_for(issue)
    bf.run(run_row.id, client=JudgingClient(_answer(none_reason='Nothing fits.')), http=FakeHttp())
    page = _page(_client(app, maker), f'/vraagstuk/{issue.id}')
    assert 'Nog 2 keer vandaag' in page
    assert _ask(_client(app, moderator), issue).status_code == 303
    assert _ask(_client(app, maker), issue).status_code == 303
    assert bf.requests_left(issue.id) == 0
    page = _page(_client(app, maker), f'/vraagstuk/{issue.id}')
    assert 'Grafiek vragen' not in page
    assert _ask(_client(app, moderator), issue).status_code == 403
    # After 24 hours there is room again.
    ChartSelectionRun.query.filter_by(issue_id=issue.id, trigger='request').update(
        {ChartSelectionRun.created_at: datetime.utcnow() - timedelta(hours=25)})
    db.session.commit()
    assert bf.requests_left(issue.id) == 3


def test_an_empty_or_long_question_is_refused(app, db, make_user, made, started):
    maker = make_user()
    issue = _issue(db, maker, made)
    for question in ('', 'x' * 301):
        assert _ask(_client(app, maker), issue, question=question).status_code == 303
    assert ChartSelectionRun.query.filter_by(issue_id=issue.id, trigger='request').count() == 0
    client = _client(app, maker)
    _ask(client, issue, question='')
    page = _page(client, f'/vraagstuk/{issue.id}')
    assert 'Schrijf welke grafiek je wilt, in hoogstens 300 tekens.' in page
    assert '<details class="gu-chartask__wrap" id="grafiek-vragen" open' in page


# ── B2, B5, B6, B8: Andere grafiek ───────────────────────────────────────

def test_another_chart_replaces_the_old_one(app, db, make_user, made, started, watched, extra_hits):
    maker = make_user()
    issue, old = _with_chart(db, maker, made)
    old_post_id, old_at = old.post_id, db.session.get(Post, old.post_id).created_at
    client = _client(app, maker)
    resp = _ask(client, issue, replaces=old_post_id)
    assert resp.status_code == 303 and 'gezocht=1' in resp.headers['Location']
    page = _page(client, resp.headers['Location'])
    assert 'Een andere grafiek wordt gezocht. Je krijgt een melding als hij klaar is.' in page
    page = _page(client, f'/vraagstuk/{issue.id}')
    assert 'Een andere grafiek wordt gezocht' in page
    run_row = _run_for(issue)
    assert (run_row.trigger, run_row.requested_by_id, run_row.replaces_post_id) == ('request', maker.id, old_post_id)
    assert run_row.question == 'Hoeveel geven Polen en Italië uit aan defensie?'

    ai = JudgingClient(_answer(_chart(slug='extra-1', countries=('Poland', 'Italy'))))
    status = bf.run(run_row.id, client=ai, http=FakeHttp())
    assert status == 'done', db.session.get(ChartSelectionRun, run_row.id).error
    # The question as data in both prompts; Italy (named in the question) counts as named.
    terms_prompt = ai.calls[0]['messages'][0]['content']
    selection_prompt = ai.calls[1]['messages'][0]['content']
    for prompt in (terms_prompt, selection_prompt):
        assert '"Hoeveel geven Polen en Italië uit aan defensie?"' in prompt and 'All rules still apply.' in prompt
    assert 'Italy' in selection_prompt.split('Countries you may choose')[1].split('\n')[0]
    assert SIPRI not in selection_prompt.split('Candidates:')[1]
    (new,) = _charts(issue)
    assert new.slug == 'extra-1' and new.request_run_id == run_row.id
    assert db.session.get(Post, old_post_id) is None
    assert db.session.get(Post, new.post_id).created_at == old_at
    assert ChartBlock.query.filter_by(issue_id=issue.id, kind='slug', slug=SIPRI).count() == 1
    # The notification links to the new chart.
    n = Notification.query.filter_by(user_id=maker.id, category='grafiek').one()
    text, url = notifications.notification_line(n, 'nl')
    assert text == 'De grafiek die je vroeg staat klaar.'
    assert url.endswith(f'/vraagstuk/{issue.id}/cijfer/{new.post_id}')
    # Why this chart: at the request of, and the question, for everyone.
    page = _page(_client(app), f'/vraagstuk/{issue.id}/cijfer/{new.post_id}')
    assert f'Gekozen op verzoek van @{maker.username} op' in page
    assert 'Gevraagd:' in page and 'Hoeveel geven Polen en Italië uit aan defensie?' in page
    assert 'Gekozen door AI op' not in page


def test_links_to_proposals_do_not_go_along(app, db, make_user, made, started, watched, extra_hits):
    from tests.test_background_figures import _proposal
    from app.models import IssueProposalFact
    maker = make_user()
    issue = _issue(db, maker, made)
    proposal = _proposal(db, issue, maker)
    started.clear()
    run_row = ChartSelectionRun.query.filter_by(issue_id=issue.id).order_by(ChartSelectionRun.id).first()
    bf.run(run_row.id, client=JudgingClient(_answer(_chart(relevant=[proposal.id]))), http=FakeHttp())
    (old,) = _charts(issue)
    assert IssueProposalFact.query.filter_by(fact_post_id=old.post_id).count() == 1
    _ask(_client(app, maker), issue, replaces=old.post_id)
    ai = JudgingClient(_answer(_chart(slug='extra-2', relevant=[proposal.id])))
    status = bf.run(_run_for(issue).id, client=ai, http=FakeHttp())
    assert status == 'done', (_run_for(issue).error, _run_for(issue).trigger)
    (new,) = _charts(issue)
    assert IssueProposalFact.query.filter_by(fact_post_id=new.post_id).count() == 0


def test_no_suitable_chart(app, db, make_user, made, started, watched):
    maker = make_user()
    issue, old = _with_chart(db, maker, made)
    _ask(_client(app, maker), issue, replaces=old.post_id)
    assert bf.run(_run_for(issue).id, client=JudgingClient(_answer(none_reason='No.')), http=FakeHttp()) == 'nothing'
    assert [c.post_id for c in _charts(issue)] == [old.post_id]
    n = Notification.query.filter_by(user_id=maker.id, category='grafiek').one()
    text, url = notifications.notification_line(n, 'nl')
    assert text == 'Geen passende grafiek gevonden.' and url.endswith(f'/vraagstuk/{issue.id}')


def test_a_failed_round_tells_after_the_last_attempt(app, db, make_user, made, started, watched):
    maker = make_user()
    issue = _issue(db, maker, made)
    _ask(_client(app, maker), issue)
    run_id = _run_for(issue).id
    for attempt in range(bf.MAX_ATTEMPTS):
        assert bf.run(run_id, client=FakeClient(_answer(), fail=RuntimeError('down')), http=FakeHttp()) == 'failed'
        expected = 1 if attempt == bf.MAX_ATTEMPTS - 1 else 0
        assert Notification.query.filter_by(user_id=maker.id, category='grafiek').count() == expected


def test_the_notification_can_be_switched_off(app, db, make_user):
    assert 'grafiek' in notifications.CATEGORY_KEYS
    user = make_user()
    page = _page(_client(app, user), '/profiel/meldingen')
    assert 'De grafiek die je vroeg' in page


def test_ask_for_a_chart_only_below_four(app, db, make_user, made, started, watched, monkeypatch):
    maker = make_user()
    issue = _issue(db, maker, made)
    monkeypatch.setattr(bf, 'chart_count', lambda issue_id: bf.MAX_CHARTS)
    assert 'Grafiek vragen' not in _page(_client(app, maker), f'/vraagstuk/{issue.id}')
    assert _ask(_client(app, maker), issue).status_code == 403


def test_the_question_is_translated_with_the_chart(app, db, make_user, made, started):
    from app import content_jobs
    maker = make_user()
    issue = _issue(db, maker, made)
    _ask(_client(app, maker), issue)
    bf.run(_run_for(issue).id, client=JudgingClient(_answer(_chart())), http=FakeHttp())
    (chart,) = _charts(issue)
    parts = content_jobs._parts(db.session.get(Post, chart.post_id))
    assert any(getattr(obj, '__tablename__', '') == 'chart_selection_runs' and field == 'question'
               for obj, field in parts)


# ── C1: the relevance check ──────────────────────────────────────────────

@pytest.mark.parametrize('score, kept', [(3, False), (4, True)])
def test_relevance_check(app, db, make_user, made, started, watched, score, kept):
    issue = _issue(db, make_user(), made)
    run_row = _run_for(issue)
    client = JudgingClient(_answer(_chart()), score=score)
    assert bf.run(run_row.id, client=client, http=FakeHttp()) == ('done' if kept else 'nothing')
    assert len(_charts(issue)) == (1 if kept else 0)
    judged = [c for c in client.calls if c.get('system') == tenants.named(bf._RELEVANCE_SYSTEM)]
    assert len(judged) == 1 and judged[0]['model'] == quality.JUDGE_MODEL
    prompt = judged[0]['messages'][0]['content']
    assert 'Chart title: Military spending as a share of GDP' in prompt and 'Candidates' not in prompt
    row = db.session.get(ChartSelectionRun, run_row.id)
    assert json.loads(row.relevance) == [{'key': SIPRI, 'score': score, 'why': 'It is about defence spending.',
                                          'kept': kept}]
    if not kept:
        assert f'{SIPRI}: not_relevant' in row.error
    assert SIPRI not in bf.recently_rejected()


def test_rules_one_and_three():
    system = bf._SELECTION_SYSTEM
    assert 'Prefer one strong chart over several weak ones' in system
    assert 'Choosing nothing is better than a chart that is only loosely related' in system
    assert 'only among charts that each clearly belong' not in system  # wording below
    assert 'among charts that each clearly belong to the issue' in system
    assert 'development aid' not in system and 'NATO' not in system


# ── C3: not relevant, three times ────────────────────────────────────────

def test_three_participants_not_relevant_go_on_top(app, db, make_user, made, started, watched):
    issue, chart = _with_chart(db, make_user(), made)
    other_fact = Post(thread_id=issue.thread_id, author_name='X', author_username='x', body='Een feit.',
                      kind='feit', fact_type='bron', fact_direction='voor', fact_title='Ander feit',
                      created_at=datetime.utcnow() - timedelta(days=1))
    db.session.add(other_fact)
    db.session.flush()
    people = [make_user() for _ in range(3)]
    db.session.add(FactDispute(fact_post_id=other_fact.id, user_id=people[0].id, reason='klopt_niet',
                               created_at=datetime.utcnow() - timedelta(days=1)))
    for person in people[:2]:
        db.session.add(FactDispute(fact_post_id=chart.post_id, user_id=person.id, reason='niet_relevant'))
    db.session.commit()
    assert facts.not_relevant_counts([chart.post_id, other_fact.id]) == {}
    db.session.add(FactDispute(fact_post_id=chart.post_id, user_id=people[2].id, reason='niet_relevant'))
    db.session.commit()
    assert facts.not_relevant_counts([chart.post_id, other_fact.id]) == {chart.post_id: 3}
    page = _page(_client(app, make_user(role='moderator')), '/moderator?alle=1&stroom=meldingen')
    section = page.split('id="betwist"', 1)[1].split('</section>', 1)[0]
    assert '3 deelnemers: niet relevant' in section
    assert section.index('3 deelnemers: niet relevant') < section.index('Ander feit')
    assert db.session.get(Post, chart.post_id) is not None   # stays until a moderator decides
    FactDispute.query.filter(FactDispute.fact_post_id.in_([chart.post_id, other_fact.id])).delete()
    db.session.commit()
