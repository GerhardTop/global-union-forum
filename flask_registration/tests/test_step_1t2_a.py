"""
Step 1t2, part A: the charts follow the area of the issue (docs/achtergrondcijfers.md, rule 4e).

The allowed countries (Context.allowed), the average in the prompt and the
sources (Eurostat only for Europe) follow area_scope, area_region and
area_country; countries named in the text always come along; without an area
region_for stays. Never network, never the real AI.
"""
import pytest

from app import areas, background_figures as bf
from tests.test_background_figures import (FakeClient, FakeHttp, _answer, made, started,  # noqa: F401
                                           watched)
from tests.test_delete_issue import _clean_session  # noqa: F401  (autouse fixture)
from tests.test_issue_polish import make_user  # noqa: F401  (fixture)
from tests.test_background_figures import _issue as _plain_issue


def _issue(db, user, made, intro='Hoe verbeteren we de toegang tot schoon drinkwater?', **area):
    issue = _plain_issue(db, user, made, intro=intro)
    for key, value in area.items():
        setattr(issue, key, value)
    db.session.commit()
    return issue


def _ctx(issue):
    try:
        return bf.gather(issue)
    finally:
        db_rollback()


def db_rollback():
    from app import db
    db.session.rollback()


def test_africa_gets_african_countries_and_no_european(app, db, make_user, made, started):
    issue = _issue(db, make_user(), made, area_scope='region', area_region='africa')
    ctx = _ctx(issue)
    assert set(ctx.allowed) == set(areas.countries_in('africa'))
    assert not set(ctx.allowed) & set(areas.countries_in('europe'))
    assert ctx.average_hint == 'World' and not ctx.eurostat_ok


def test_a_named_country_always_comes_along(app, db, make_user, made, started):
    issue = _issue(db, make_user(), made, intro='Wat kan Duitsland doen voor schoon drinkwater?',
                   area_scope='region', area_region='africa')
    ctx = _ctx(issue)
    assert ctx.allowed[0] == 'DE' and 'NG' in ctx.allowed
    assert 'FR' not in ctx.allowed


def test_the_world_gets_countries_of_every_region(app, db, make_user, made, started):
    issue = _issue(db, make_user(), made, area_scope='world')
    ctx = _ctx(issue)
    assert {areas.region_of(c) for c in ctx.allowed} == set(areas.REGIONS)
    assert ctx.average_hint == 'World' and not ctx.eurostat_ok


def test_ghana_gets_ghana_and_the_rest_of_africa(app, db, make_user, made, started):
    for scope, place in (('country', None), ('local', 'Accra')):
        issue = _issue(db, make_user(), made, area_scope=scope, area_country='GH', area_region='africa',
                       area_place=place)
        ctx = _ctx(issue)
        assert ctx.allowed[0] == 'GH' and set(ctx.allowed) == set(areas.countries_in('africa'))
        assert ctx.average_hint == 'World'


def test_europe_keeps_eurostat_and_the_eu_average(app, db, make_user, made, started):
    issue = _issue(db, make_user(), made, area_scope='country', area_country='NL', area_region='europe')
    ctx = _ctx(issue)
    assert ctx.allowed[0] == 'NL' and 'PL' in ctx.allowed and 'NG' not in ctx.allowed
    assert ctx.average_hint == 'European Union (27)' and ctx.eurostat_ok


def test_without_an_area_it_works_as_before(app, db, make_user, made, started):
    issue = _issue(db, make_user(), made, intro='Moeten Polen en Duitsland meer uitgeven aan defensie?')
    ctx = _ctx(issue)
    assert ctx.area_countries is None and ctx.eurostat_ok
    assert ctx.region == 'Europe' and ctx.allowed == ['DE', 'PL', 'FR', 'NL']


def test_the_prompt_offers_the_area(app, db, make_user, made, started, watched, monkeypatch):
    monkeypatch.setitem(app.config, 'EUROSTAT_FIGURES', True)
    issue = _issue(db, make_user(), made, area_scope='region', area_region='africa')
    client = FakeClient(_answer(none_reason='Nothing fits.'))
    assert bf.run(_run(issue), client=client, http=FakeHttp()) == 'nothing'
    terms_system = client.calls[0]['system']
    prompt = client.calls[1]['messages'][0]['content']
    assert 'Countries of the area of the issue (Africa) you may choose: ' in prompt
    assert 'Ghana' in prompt and 'Germany' not in prompt.split('Candidates:')[0]
    assert 'The average may be World if the source has it.' in prompt
    assert 'Eurostat' not in terms_system and 'eurostat:' not in prompt


def _run(issue):
    from tests.test_background_figures import _run_for
    return _run_for(issue).id
