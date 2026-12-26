"""Step 3b, part C: the area per brand (AREA_SCOPES), the district (a free
region, app/districts.py) and place suggestions (PLACE_SUGGESTIONS).

gu keeps its four kinds (world, region, country, local) and its form. In
Wikipolitics the kinds are city or municipality, region, country and world,
in that order. A region is typed, with the existing ones as suggestions; the
same key gives the existing region, also in a race. Moderators rename and
merge regions; after a merge the old name leads to the region that stays.
Have your say filters on the kinds of the brand and on one region, and the
search finds the name of a region."""
import html
import re
import uuid

import pytest

from app import areas, db as _db, districts, issues, tenants
from app.models import District, Issue, ModerationAction
from tests.test_issue_polish import _schedule, make_user  # noqa: F401  (fixture)
from tests.test_themes import GU, WP, _client, _fresh_g, _get, _post


def _tag():
    return 'r' + uuid.uuid4().hex[:8]


@pytest.fixture()
def people(app, wikipolitics):
    """In Wikipolitics: a member and a moderator."""
    from tests.conftest import remove_users
    from tests.test_tenant_isolation import _user
    made = {}
    with tenants.activate('wp'):
        made['member'] = _user(_db).id
        moderator = _user(_db)
        moderator.role = 'moderator'
        _db.session.commit()
        made['moderator'] = moderator.id
    yield made
    with tenants.activate('wp'):
        _db.session.rollback()
        remove_users(list(made.values()))


def _form(title, **over):
    return {'title': title, 'intro': 'Uitleg.', 'kind': 'online', 'theme': 'wonen', **_schedule(), **over}


def _new(client, title, **over):
    return _post(client, '/gesprekken/nieuw', _form(title, **over))


def _issue_of(title):
    with tenants.activate('wp'):
        issue = Issue.query.filter_by(title=title).one()
        return issue.id, issue.area_scope, issue.area_district_id


# ── the names ─────────────────────────────────────────────────────────────

def test_normalize_and_clean():
    assert districts.normalize('Groot-Amsterdam') == districts.normalize('  groot   amsterdam ')
    assert districts.normalize('Gróót_Amsterdam') == 'groot amsterdam'
    assert districts.normalize('Waddenzee\u2013Noord') == 'waddenzee noord'
    assert districts.clean('  De   Waddenzee ') == ('De Waddenzee', None)
    assert districts.clean('') == (None, 'empty')
    assert districts.clean(' - ') == (None, 'empty')
    assert districts.clean('x' * 121) == (None, 'long')
    assert districts.clean('x' * 120) == ('x' * 120, None)
    assert districts.clean('Twente\nAchterhoek') == (None, 'invalid')
    for name in ('https://twente.nl', 'zie www.twente.nl', 'ftp://x'):
        assert districts.clean(name)[1] == 'invalid', name


def test_the_same_key_gives_the_same_district_also_in_a_race(app, wikipolitics, monkeypatch):
    tag = _tag()
    with tenants.activate('wp'):
        first = districts.get_or_create(f'Groot-Amsterdam {tag}')
        _db.session.commit()
        first_id = first.id
        assert districts.get_or_create(f'groot amsterdam {tag.upper()}').id == first_id
        # A race: the other request inserted the key after this one looked.
        real_find, calls = districts.find, []

        def late_find(name):
            calls.append(name)
            return None if len(calls) == 1 else real_find(name)
        monkeypatch.setattr(districts, 'find', late_find)
        again = districts.get_or_create(f'GROOT_AMSTERDAM {tag}')
        assert again.id == first_id and len(calls) == 2
        _db.session.commit()
        assert District.query.filter(District.key == districts.normalize(f'groot amsterdam {tag}')).count() == 1


# ── the kinds of area per brand ───────────────────────────────────────────

def test_gu_keeps_its_kinds_and_its_prompt(app):
    with app.app_context(), tenants.activate('gu'):
        assert areas.scopes() == ('world', 'region', 'country', 'local')
        assert areas.determine_system() is areas._DETERMINE_SYSTEM
        values, errors = areas.parse({'area_scope': 'district', 'area_district': 'Twente'})
        assert errors == {'area_scope': 'invalid'}
        assert areas.place_suggestions() == []


def test_gu_shows_nothing_of_regions(app, make_user):
    with tenants.activate('gu'):
        user_id = make_user().id
    client = _client(app, user_id, GU)
    page = _get(client, '/gesprekken/nieuw', GU)
    assert 'area_district' not in page and 'placeList' not in page and 'districtList' not in page
    assert re.findall(r'name="area_scope" value="(\w+)"', page) == ['world', 'region', 'country', 'local']
    listing = _get(client, '/gesprekken', GU)
    assert 'name="regio"' not in listing and 'name="land"' in listing
    _fresh_g()
    assert client.get('/moderator/regios', base_url=GU).status_code == 404


def test_a_brand_with_wrong_kinds_does_not_start(app):
    from app.tenants import BadBrand, Tenant
    fake = type('App', (), {'config': {'MULTITENANT': True}})()
    good = tenants.get(tenants.DEFAULT)
    for wrong in (('world', 'planet'), ('local', 'local'), ()):
        bad = Tenant(slug='bad', primary_domain='bad.example', database_env='DATABASE_URL_BAD',
                     secret_env='SECRET_KEY_BAD', settings={'AREA_SCOPES': wrong})
        original = tenants.all_tenants
        tenants.all_tenants = lambda: (good, bad)
        try:
            with pytest.raises(BadBrand):
                areas.check_scopes(fake)
        finally:
            tenants.all_tenants = original


def test_the_ai_chooses_only_the_kinds_of_the_brand(app, wikipolitics):
    with app.app_context(), tenants.activate('wp'):
        prompt = areas.determine_system()
    assert '"scope": "local" | "district" | "country" | "world"' in prompt
    assert '"region"' not in prompt and 'europe' not in prompt
    assert '"district": the name of the region or null' in prompt
    rules = prompt.split('Rules:')[1]
    assert [line.split('"')[1] for line in rules.strip().splitlines()[:4]] == ['local', 'district', 'country', 'world']
    assert 'choose "world"' in prompt


def test_the_form_of_wikipolitics(app, people):
    tag = _tag()
    with tenants.activate('wp'):
        districts.get_or_create(f'Twente {tag}')
        _db.session.commit()
    client = _client(app, people['member'])
    page = _get(client, '/gesprekken/nieuw')
    assert re.findall(r'name="area_scope" value="(\w+)"', page) == ['local', 'district', 'country', 'world']
    labels = re.findall(r'name="area_scope" value="\w+"[^>]*>\s*<span><strong>([^<]+)</strong>', page)
    assert [label.strip() for label in labels] == ['Stad of gemeente', 'Regio', 'Land', 'Wereld'], labels
    field = page.split('gu-newissue__areadistrict')[1].split('</datalist>')[0]
    assert '<label for="area_district">Regio</label>' in field
    assert 'maxlength="120"' in field and 'list="districtList"' in field
    assert f'<option value="Twente {tag}">' in field
    english = _get(_client(app, people['member'], lang='en'), '/gesprekken/nieuw')
    assert 'City or municipality' in english and '<label for="area_district">Region</label>' in english


def test_a_new_issue_with_a_region(app, people):
    tag = _tag()
    client = _client(app, people['member'])
    for name, error in (('', 'Vul een regio in.'), ('x' * 121, 'Gebruik hoogstens 120 tekens.'),
                        ('www.twente.nl', 'Vul een naam in zonder link.')):
        title = f'Fout {tag} {len(name)}'
        assert _new(client, title, area_scope='district', area_district=name).status_code == 303
        assert error in _get(client, '/gesprekken/nieuw')
        with tenants.activate('wp'):
            assert Issue.query.filter_by(title=title).count() == 0
            assert District.query.filter(District.name == name).count() == 0
    _new(client, f'Een {tag}', area_scope='district', area_district=f'De Achterhoek {tag}')
    _new(client, f'Twee {tag}', area_scope='district', area_district=f'de   achterhoek {tag.upper()}')
    one, two = _issue_of(f'Een {tag}'), _issue_of(f'Twee {tag}')
    assert one[1] == two[1] == 'district' and one[2] == two[2] is not None
    with tenants.activate('wp'):
        district = _db.session.get(District, one[2])
        assert district.name == f'De Achterhoek {tag}' and district.created_by_id == people['member']
    # A form with another error makes no region.
    _new(client, f'Drie {tag}', area_scope='district', area_district=f'Nieuw {tag}', theme='')
    with tenants.activate('wp'):
        assert District.query.filter(District.name == f'Nieuw {tag}').count() == 0
    row = _get(client, f'/gesprekken?q={tag}').split(f'Een {tag}')[1].split('</li>')[0]
    assert f'De Achterhoek {tag}' in row


def test_place_suggestions(app, people):
    tag = _tag()
    client = _client(app, people['member'])
    _new(client, f'Plek {tag}', area_scope='local', area_country='NL', area_place=f'Zwolle {tag}')
    assert _issue_of(f'Plek {tag}')[1] == 'local'
    page = _get(client, '/gesprekken/nieuw')
    field = page.split('id="area_place"')[1].split('</datalist>')[0]
    assert 'list="placeList"' in field and f'<option value="Zwolle {tag}">' in field


def test_the_filters_and_the_search(app, people):
    tag = _tag()
    client = _client(app, people['member'])
    _new(client, f'Stad {tag}', area_scope='local', area_country='NL', area_place='Deventer')
    _new(client, f'Regio {tag}', area_scope='district', area_district=f'Salland {tag}')
    _new(client, f'Land {tag}', area_scope='country', area_country='NL')
    _new(client, f'Wereld {tag}', area_scope='world')
    district_id = _issue_of(f'Regio {tag}')[2]
    titles = [f'{kind} {tag}' for kind in ('Stad', 'Regio', 'Land', 'Wereld')]

    def shown(query):
        page = _get(client, f'/gesprekken?{query}')
        return {t for t in titles if t in page}
    page = _get(client, f'/gesprekken?q={tag}')
    select = page.split('id="issueArea"')[1].split('</select>')[0]
    assert re.findall(r'<option value="(\w*)"', select) == ['', 'local', 'district', 'country', 'world']
    assert 'name="land"' not in page and 'name="regio"' not in page   # the region choice once Region is chosen
    assert shown(f'q={tag}&gebied=local') == {f'Stad {tag}'}
    assert shown(f'q={tag}&gebied=district') == {f'Regio {tag}'}
    assert shown(f'q={tag}&gebied=country') == {f'Land {tag}'}
    assert shown(f'q={tag}&gebied=world') == {f'Wereld {tag}'}
    assert shown(f'q={tag}&gebied=europe') == set(titles)   # not a kind of this brand: no filter
    assert shown(f'q={tag}&regio={district_id}') == {f'Regio {tag}'}
    page = _get(client, f'/gesprekken?gebied=district&regio={district_id}')
    assert f'value="{district_id}" selected' in page and f'Regio {tag}' in page
    # The search finds the name of a region.
    assert f'Regio {tag}' in _get(client, f'/gesprekken?q=Salland+{tag}')


def test_moderators_rename_and_merge(app, people):
    tag = _tag()
    member = _client(app, people['member'])
    _new(member, f'Eerst {tag}', area_scope='district', area_district=f'Wadden {tag}')
    _new(member, f'Later {tag}', area_scope='district', area_district=f'Waddenzee {tag}')
    source, target = _issue_of(f'Eerst {tag}')[2], _issue_of(f'Later {tag}')[2]
    _fresh_g()
    assert member.get('/moderator/regios', base_url=WP).status_code == 403
    moderator = _client(app, people['moderator'])
    page = _get(moderator, '/moderator/regios')
    row = page.split(f'id="regio-{source}"')[1].split('</tr>')[0]
    assert f'Wadden {tag}' in row and '<td>1</td>' in row
    assert 'Dit kan niet terug.' in page
    assert 'href="/moderator/regios"' in _get(moderator, '/moderator')
    # Rename: to the name of another region is refused.
    assert _post(moderator, f'/moderator/regios/{source}/naam', {'name': f'waddenzee {tag}'}).status_code == 303
    assert 'Een andere regio heeft deze naam.' in _get(moderator, '/moderator/regios')
    assert _post(moderator, f'/moderator/regios/{source}/naam', {'name': f'Wad {tag}'}).status_code == 303
    with tenants.activate('wp'):
        assert _db.session.get(District, source).name == f'Wad {tag}'
    # Merge: the same region twice is refused.
    _post(moderator, '/moderator/regios/samenvoegen', {'source': source, 'target': source})
    assert 'Kies twee verschillende regio' in _get(moderator, '/moderator/regios')
    assert _post(moderator, '/moderator/regios/samenvoegen', {'source': source, 'target': target}).status_code == 303
    with tenants.activate('wp'):
        _db.session.expire_all()
        assert _db.session.get(District, source).merged_into_id == target
        assert _db.session.get(Issue, _issue_of(f'Eerst {tag}')[0]).area_district_id == target
        actions = {a.action for a in ModerationAction.query.filter(ModerationAction.target_type == 'district',
                                                                    ModerationAction.target_id == source)}
        assert actions == {'rename_district', 'merge_district'}
        assert districts.find(f'Wad {tag}').id == target
    page = _get(moderator, '/moderator/regios')
    assert f'id="regio-{source}"' not in page
    assert f'voegde ‘Wad {tag}’ samen met ‘Waddenzee {tag}’' in page
    assert f'gaf ‘Wadden {tag}’ de naam ‘Wad {tag}’' in page
    # The old name leads to the region that stays.
    _new(member, f'Nog {tag}', area_scope='district', area_district=f'Wad {tag}')
    assert _issue_of(f'Nog {tag}')[2] == target
    assert f'Eerst {tag}' in _get(member, f'/gesprekken?regio={source}')


def test_a_region_acts_like_no_area_for_the_figures(app, wikipolitics):
    from types import SimpleNamespace
    from app import background_figures as bf
    ctx = SimpleNamespace(area_countries=None, area_name=None)
    with app.app_context(), tenants.activate('wp'):
        bf.apply_area(ctx, SimpleNamespace(area_scope='district', area_district_id=1, area_country=None,
                                           area_region=None))
    assert ctx.area_countries is None and ctx.area_name is None
