"""
Step 1t, part A (family test point f): search and filter in Have your say
(docs/design/zoeken-filteren.html).

A1: the area of an issue (app/areas.py): required in the form, the four
kinds, changed by a moderator and by the organiser within their event, not
by anyone else; `flask gebied-vaststellen` with a fake client.
A2: the overview: area (within, never above), search (title, introduction,
place, translation, more words), status, order, 25 at a time with Show more,
old addresses, a fixed number of queries.

Shared conftest app; every test makes its own issues with a unique word and
searches for it, so other tests' issues never count.
"""
import html
import json
import re
import uuid
from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest

from app import areas, content_i18n, db as _db, issues
from app.models import Issue
from tests.test_delete_issue import _clean_session  # noqa: F401  (autouse fixture)
from tests.test_events_page import _count_queries
from tests.test_issue_polish import _client, _req, _schedule, make_user  # noqa: F401  (fixture)


def _tag():
    return 'w' + uuid.uuid4().hex[:10]


def _get(client, path):
    resp = _req(client, 'GET', path)
    assert resp.status_code == 200, (path, resp.status_code)
    return html.unescape(resp.get_data(as_text=True))


def _issue(user, title, scope=None, region=None, country=None, place=None, **values):
    issue = issues.create({'title': title, 'intro': values.pop('intro', 'Uitleg.'), 'kind': 'online',
                           'area_scope': scope, 'area_region': region, 'area_country': country,
                           'area_place': place, **values}, user)
    _db.session.commit()
    return issue


def _titles(page):
    return re.findall(r'class="gu-threadlist__title gu-issuelist__titlelink"[^>]*>(?:<span[^>]*>[^<]*</span>)?(?:<span[^>]*>)?([^<]+)', page)


def _listed(client, query):
    page = _get(client, '/gesprekken?' + query)
    return page


# ── A1. The area in the form ─────────────────────────────────────────────

def _form(**over):
    return {'title': f'Gebied {_tag()}', 'intro': 'Uitleg.', 'kind': 'online', **_schedule(), **over}


def test_the_area_is_required_and_has_four_kinds(app, make_user):
    user = make_user()
    client = _client(app, user)
    page = _get(client, '/gesprekken/nieuw')
    area = page.split('class="gu-forum__newfield gu-newtype gu-newissue__area"')[1].split('</fieldset>')[0]
    assert '<legend>Gebied</legend>' in area
    assert re.findall(r'name="area_scope" value="(\w+)"', area) == ['world', 'region', 'country', 'local']
    assert 'checked' not in area.split('gu-newissue__areadetail')[0]
    assert 'data-combo' in area and '>Plaats</label>' in area
    # Nothing chosen: back to the form with the error, nothing made.
    form = _form()
    resp = _req(client, 'POST', '/gesprekken/nieuw', data=form)
    assert resp.status_code == 303 and Issue.query.filter_by(title=form['title']).count() == 0
    assert 'Kies een gebied.' in _get(client, '/gesprekken/nieuw')
    # Each kind with what it needs.
    for over, check in (({'area_scope': 'world'}, ('world', None, None, None)),
                        ({'area_scope': 'region', 'area_region': 'asia'}, ('region', 'asia', None, None)),
                        ({'area_scope': 'country', 'area_country': 'nl'}, ('country', 'europe', 'NL', None)),
                        ({'area_scope': 'local', 'area_country': 'NL', 'area_place': 'Groningen'},
                         ('local', 'europe', 'NL', 'Groningen'))):
        form = _form(**over)
        assert _req(client, 'POST', '/gesprekken/nieuw', data=form).status_code in (302, 303)
        issue = Issue.query.filter_by(title=form['title']).one()
        assert (issue.area_scope, issue.area_region, issue.area_country, issue.area_place) == check
    # Missing parts: an error each, nothing made.
    for over in ({'area_scope': 'region'}, {'area_scope': 'country', 'area_country': 'XX'},
                 {'area_scope': 'local', 'area_country': 'NL'}):
        form = _form(**over)
        _req(client, 'POST', '/gesprekken/nieuw', data=form)
        assert Issue.query.filter_by(title=form['title']).count() == 0


def test_every_country_has_one_region_and_europe_follows_the_list():
    from app.background_figures import EUROPEAN
    from app.sources import countries
    assert set(countries.all_codes()) <= set(areas.REGION_OF)
    assert all(areas.REGION_OF[c] == 'europe' for c in EUROPEAN if c in areas.REGION_OF)
    assert areas.region_of('TR') == 'europe' and areas.region_of('IL') == 'asia'
    assert areas.region_of('BR') == 'americas' and areas.region_of('NZ') == 'oceania'


def test_a_moderator_and_the_organiser_change_the_area_not_another(app, make_user):
    from tests.test_events_manage import _event, _issue_in
    # The moderator who may open the manage page (here their own issue); not another
    # moderator (no manage page), not a member.
    mod, other_mod, stranger = make_user(role='moderator'), make_user(role='moderator'), make_user()
    issue = _issue(mod, f'Wijzig {_tag()}', 'world')
    data = {'area_scope': 'country', 'area_country': 'DE'}
    assert _req(_client(app, stranger), 'POST', f'/vraagstuk/{issue.id}/gebied', data=data).status_code == 403
    assert _req(_client(app, other_mod), 'POST', f'/vraagstuk/{issue.id}/gebied', data=data).status_code == 403
    assert _req(_client(app, other_mod), 'GET', f'/moderator/vraagstuk/{issue.id}/beheer').status_code == 403
    page = _get(_client(app, mod), f'/moderator/vraagstuk/{issue.id}/beheer')
    assert 'id="gebied"' in page and 'value="world" checked' in page
    resp = _req(_client(app, mod), 'POST', f'/vraagstuk/{issue.id}/gebied', data=data)
    assert resp.status_code == 303
    _db.session.expire_all()
    assert (issue.area_scope, issue.area_country, issue.area_region) == ('country', 'DE', 'europe')
    # The organiser within their event (K26).
    app.config['EVENTS'] = True
    try:
        organiser = make_user(organise=True)
        event = _event(organiser, name=f'Ev {_tag()}')
        inside = _issue_in(event, organiser)
        resp = _req(_client(app, organiser), 'POST', f'/vraagstuk/{inside.id}/gebied',
                    data={'area_scope': 'region', 'area_region': 'africa'})
        assert resp.status_code == 303
        _db.session.expire_all()
        assert (inside.area_scope, inside.area_region) == ('region', 'africa')
        page = _get(_client(app, organiser), f'/events/{event.code}/beheer/{inside.id}')
        assert 'id="gebied"' in page
    finally:
        app.config['EVENTS'] = False


def test_the_command_determines_old_areas_with_the_ai(app, make_user):
    user = make_user()
    good = _issue(user, f'Jongeren in Groningen {_tag()}')
    bad = _issue(user, f'Onduidelijk {_tag()}')
    answers = {good.title: {'scope': 'local', 'country': 'NL', 'place': 'Groningen', 'region': None},
               bad.title: {'scope': 'country', 'country': 'ZZ'}}

    class Fake:
        def __init__(self):
            self.messages = self

        def create(self, **kw):
            title = kw['messages'][0]['content'].split('Title: ')[1].split('\n')[0]
            answer = answers.get(title, {'scope': 'nowhere'})
            return SimpleNamespace(content=[SimpleNamespace(type='text', text=json.dumps(answer))])

    found = dict((i.id, v) for i, v in areas.determine_all(Fake(), dry_run=True))
    assert found[good.id]['area_place'] == 'Groningen' and found[bad.id] is None
    _db.session.expire_all()
    assert _db.session.get(Issue, good.id).area_scope is None   # dry-run: nothing saved
    areas.determine_all(Fake())
    _db.session.expire_all()
    assert _db.session.get(Issue, good.id).area_scope == 'local'
    assert _db.session.get(Issue, bad.id).area_scope is None


# ── A2. The overview ─────────────────────────────────────────────────────

@pytest.fixture
def world(make_user):
    """One word, and an issue in every kind of area."""
    tag = _tag()
    user = make_user()
    made = {
        'world': _issue(user, f'Wereld {tag}', 'world'),
        'europe': _issue(user, f'Europa {tag}', 'region', 'europe'),
        'asia': _issue(user, f'Azie {tag}', 'region', 'asia'),
        'nl': _issue(user, f'Nederland {tag}', 'country', 'europe', 'NL'),
        'groningen': _issue(user, f'Lokaal {tag}', 'local', 'europe', 'NL', 'Groningen'),
        'de': _issue(user, f'Duitsland {tag}', 'country', 'europe', 'DE'),
        'none': _issue(user, f'Zonder {tag}'),
    }
    return tag, made


def _names(page, made):
    return {key for key, issue in made.items() if issue.title in page}


def test_the_area_shows_what_lies_within_never_above(app, world):
    tag, made = world
    client = _client(app)
    assert _names(_listed(client, f'q={tag}'), made) == set(made)
    assert _names(_listed(client, f'q={tag}&gebied=world'), made) == {'world'}
    assert _names(_listed(client, f'q={tag}&gebied=europe'), made) == {'europe', 'nl', 'groningen', 'de'}
    assert _names(_listed(client, f'q={tag}&land=NL'), made) == {'nl', 'groningen'}
    # A country decides over the area.
    assert _names(_listed(client, f'q={tag}&gebied=asia&land=NL'), made) == {'nl', 'groningen'}
    # The area in the row, after the phase.
    page = _listed(client, f'q={tag}')
    row = page.split(made['groningen'].title)[1].split('</li>')[0]
    assert re.search(r'gu-issuelist__phase[^>]*>[^<]+</span>\s*<span>Groningen, Nederland</span>', row)
    assert '<span>Europa</span>' in page.split(made['europe'].title)[1].split('</li>')[0]
    assert '<span>Wereld</span>' in page.split(made['world'].title)[1].split('</li>')[0]


def test_search_in_title_intro_place_translation_and_every_word(app, make_user):
    tag = _tag()
    user = make_user()
    a = _issue(user, f'Fietsen {tag}', 'world', intro='Over de havenkraan.')
    b = _issue(user, f'Treinen {tag}', 'local', 'europe', 'NL', 'Zwolle')
    content_i18n.set_translation(a, 'title', 'nl', f'Fietsen {tag}')
    content_i18n.set_translation(b, 'title', 'en', f'Trains {tag}')
    _db.session.commit()
    client = _client(app)
    assert _names(_listed(client, f'q={tag}+FIETSEN'), {'a': a, 'b': b}) == {'a'}
    assert _names(_listed(client, f'q={tag}+havenkraan'), {'a': a, 'b': b}) == {'a'}
    assert _names(_listed(client, f'q={tag}+zwolle'), {'a': a, 'b': b}) == {'b'}
    en = _client(app, lang='en')
    listed = _listed(en, f'q={tag}+trains')
    assert f'Trains {tag}' in listed and f'Fietsen {tag}' not in listed
    assert _names(_listed(client, f'q={tag}+trains'), {'a': a, 'b': b}) == set()   # not in the Dutch view
    assert _names(_listed(client, f'q={tag}+fietsen+zwolle'), {'a': a, 'b': b}) == set()
    assert 'Geen vraagstukken bij dit filter.' in _listed(client, f'q={tag}+nergens')


def test_status_and_order(app, make_user):
    tag = _tag()
    user = make_user()
    now = datetime.utcnow()
    running = _issue(user, f'Loopt {tag}', 'world')
    voting = _issue(user, f'Stemt {tag}', 'world')
    voting.phase, voting.phase_deadline = 'stemmen', now + timedelta(days=1)
    running.phase_deadline = now + timedelta(days=5)
    done = _issue(user, f'Klaar {tag}', 'world')
    done.is_closed = True
    running.last_activity_at, voting.last_activity_at, done.last_activity_at = (now, now - timedelta(hours=1),
                                                                               now + timedelta(hours=1))
    running.created_at, voting.created_at, done.created_at = (now - timedelta(days=3), now - timedelta(days=1),
                                                               now - timedelta(days=2))
    _db.session.commit()
    made = {'running': running, 'voting': voting, 'done': done}
    client = _client(app)
    assert _names(_listed(client, f'q={tag}&stand=lopend'), made) == {'running', 'voting'}
    assert _names(_listed(client, f'q={tag}&stand=stemmen'), made) == {'voting'}
    assert _names(_listed(client, f'q={tag}&stand=afgerond'), made) == {'done'}

    def order(query):
        page = _listed(client, f'q={tag}&{query}')
        return sorted(made, key=lambda k: page.index(made[k].title))
    assert order('') == ['done', 'running', 'voting']
    assert order('sorteer=nieuwste') == ['voting', 'done', 'running']
    assert order('sorteer=sluit') == ['voting', 'running', 'done']


def test_25_at_a_time_with_show_more_and_old_addresses(app, make_user):
    tag = _tag()
    user = make_user()
    for n in range(30):
        _db.session.add(Issue(title=f'Veel {tag} {n:02d}', intro='x', created_by_id=user.id, phase='feiten',
                              area_scope='world', created_at=datetime.utcnow() - timedelta(minutes=n)))
    _db.session.commit()
    client = _client(app)
    page = _listed(client, f'q={tag}&sorteer=nieuwste')
    assert page.count(f'Veel {tag} ') == 25 and '30 vraagstukken' in page and '25 van 30' in page
    more = page.split('data-issue-more>')[1].split('</div>')[0]
    link = html.unescape(re.search(r'href="([^"]+)"', more).group(1))
    assert 'aantal=50' in link and f'q={tag}' in link and 'sorteer=nieuwste' in link
    page = _get(client, link)
    assert page.count(f'Veel {tag} ') == 30 and 'data-issue-more>' not in page
    assert 'js/issue_filter.js' in page
    for old in ('online', 'event', 'onzin'):
        assert _get(client, f'/gesprekken?q={tag}&filter={old}').count(f'Veel {tag} ') == 25


def test_the_form_is_one_get_form_with_the_artboard_fields(app):
    page = _get(_client(app), '/gesprekken')
    form = page.split('<form class="gu-issuefilter"')[1].split('</form>')[0]
    assert 'method="get"' in form and 'role="search"' in form
    assert re.findall(r'<label for="(\w+)">([^<]+)</label>', form) == [
        ('issueSearch', 'Zoeken'), ('issueArea', 'Gebied'), ('issueCountry', 'Land'), ('issueSort', 'Sorteren')]
    assert re.findall(r'<option value="(\w*)"', form.split('id="issueArea"')[1].split('</select>')[0]) == [
        '', 'world', 'europe', 'asia', 'americas', 'africa', 'oceania']
    assert '<noscript><button type="submit"' in form
    bar = page.split('gu-issuefilter__bar')[1].split('</nav>')[0]
    assert re.findall(r'>(Alle|Lopend|Stemmen open|Afgerond)</a>', bar) == ['Alle', 'Lopend', 'Stemmen open', 'Afgerond']
    assert 'gu-yourevents__head' not in page


def test_a_fixed_number_of_queries_at_30_and_300_issues(app, make_user):
    tag = _tag()
    user = make_user()
    client = _client(app, user)

    def add(count):
        _db.session.add_all([Issue(title=f'Tel {tag} {n}', intro='x', created_by_id=user.id, phase='feiten',
                                   area_scope='country', area_region='europe', area_country='NL',
                                   last_activity_at=datetime.utcnow()) for n in range(count)])
        _db.session.commit()

    def queries():
        _req(client, 'GET', f'/gesprekken?q={tag}&land=NL')   # warm up (the user, the session)
        _db.session.remove()
        with _count_queries() as statements:
            resp = _req(client, 'GET', f'/gesprekken?q={tag}&land=NL&sorteer=sluit')
        assert resp.status_code == 200
        return len(statements)
    add(30)
    at_30 = queries()
    add(270)
    assert queries() == at_30
