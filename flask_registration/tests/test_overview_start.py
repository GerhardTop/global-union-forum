"""Have your say: the theme and the area together (27 December 2026).

On a brand without the regions of the world (Wikipolitics) the area Country
shows a choice "Which country?" (?land=), at first the brand's own country
(HOME_COUNTRY); an empty ?land= is every country. An empty result is a card
with a button that starts an issue with the theme and the area filled in, and
links to look wider; under a list a link does the same. A visitor goes to the
login page and comes back to the filled-in form. gu keeps its filter.
"""
import re

from app import issues, tenants
from tests.test_issue_polish import make_user  # noqa: F401  (fixture)
from tests.test_themes import GU, WP, _client, _get, _issue, _tag, people  # noqa: F401  (fixture)


def _form_values(page):
    theme = re.search(r'<option value="([\w-]+)" selected>', page.split('id="theme"')[1].split('</select>')[0])
    scope = re.search(r'name="area_scope" value="(\w+)" checked', page)
    country = re.search(r'<option value="(\w+)" selected>', page.split('id="area_country"')[1].split('</select>')[0])
    return (theme and theme.group(1), scope and scope.group(1), country and country.group(1))


def test_the_country_follows_the_area_country(app, people):
    tag = _tag()
    with tenants.activate('wp'):
        _issue(people['member'], f'Dijken {tag}', 'ruimte-water', area_scope='country', area_country='NL')
        _issue(people['member'], f'Fjorden {tag}', 'ruimte-water', area_scope='country', area_country='NO')
        _issue(people['member'], f'Wereld {tag}', 'ruimte-water')
    client = _client(app)

    def found(query):
        page = _get(client, f'/gesprekken?q={tag}&{query}')
        return {t for t in (f'Dijken {tag}', f'Fjorden {tag}', f'Wereld {tag}') if t in page}

    assert 'Welk land?' not in _get(client, '/gesprekken')          # only with the area Country
    page = _get(client, f'/gesprekken?q={tag}&gebied=country')
    assert '<label for="issueCountry">Welk land?</label>' in page
    assert '<option value="NL" selected>' in page                   # at first the own country
    assert found('gebied=country') == {f'Dijken {tag}'}
    assert found('gebied=country&land=NO') == {f'Fjorden {tag}'}
    assert found('gebied=country&land=') == {f'Dijken {tag}', f'Fjorden {tag}'}   # every country
    assert found('gebied=world&land=NO') == {f'Wereld {tag}'}        # a country only with Country
    # "Show more" and the status buttons keep "every country".
    every = _get(client, f'/gesprekken?q={tag}&gebied=country&land=')
    assert re.search(r'href="/gesprekken\?[^"]*land=(&|")', every)


def test_an_empty_result_offers_to_start_an_issue(app, people):
    page = _get(_client(app), '/gesprekken?thema=defensie&gebied=country&land=IS')
    card = ' '.join(page.split('class="gu-issueempty"')[1].split('</div>')[0].split())
    assert 'Er is nog geen vraagstuk over ‘Defensie’ in IJsland.' in card
    assert 'Wil je hierover meedenken? Start zelf een vraagstuk. Het thema en het gebied staan dan al ingevuld.' in card
    assert 'wp-home__themeicon' in card                               # the yellow icon of the brand
    start = re.search(r'<a class="gu-btn gu-btn--primary" href="([^"]+)">([^<]+)</a>', card)
    assert start.group(2) == 'Start een vraagstuk over ‘Defensie’ in IJsland'
    assert start.group(1) == '/gesprekken/nieuw?thema=defensie&gebied=country&land=IS'
    wider = re.findall(r'<a href="([^"]+)">([^<]+)</a>', card.split('gu-issueempty__wider')[1])
    assert wider == [('/gesprekken?thema=defensie&gebied=country&land=', 'in alle landen'),
                     ('/gesprekken?thema=defensie&gebied=world', 'wereldwijd'),
                     ('/gesprekken?thema=defensie', 'in alle gebieden')]


def test_an_empty_result_without_a_theme_or_an_area(app, people):
    client = _client(app)
    only_area = _get(client, f'/gesprekken?gebied=country&land=IS&q={_tag()}')
    assert 'Geen vraagstukken bij dit filter.' in only_area           # a search: not "there is none"
    assert 'Start een vraagstuk in IJsland' in only_area
    theme_only = _get(client, '/gesprekken?thema=defensie&gebied=local&q=' + _tag())
    assert 'Start een vraagstuk over ‘Defensie’ in een stad of dorp' in theme_only
    en = _get(_client(app, lang='en'), '/gesprekken?thema=defensie&gebied=country&land=IS')
    assert 'There is no issue about ‘Defence’ in Iceland yet.' in en


def test_under_a_list_a_link_to_start_an_issue(app, people):
    tag = _tag()
    with tenants.activate('wp'):
        _issue(people['member'], f'Kazerne {tag}', 'defensie', area_scope='country', area_country='NL')
    client = _client(app)
    page = _get(client, f'/gesprekken?q={tag}&thema=defensie&gebied=country')
    line = page.split('class="gu-issuelist__start"')[1].split('</p>')[0]
    assert 'Staat jouw onderwerp er niet bij?' in line
    assert ('href="/gesprekken/nieuw?thema=defensie&gebied=country&land=NL">'
            'Start een vraagstuk over ‘Defensie’ in Nederland</a>') in line
    assert 'gu-issuelist__start' not in _get(client, f'/gesprekken?q={tag}')   # no theme or area: no link


def test_the_form_is_filled_in_also_after_logging_in(app, people):
    address = '/gesprekken/nieuw?thema=defensie&gebied=country&land=NL'
    visitor = _client(app)
    response = visitor.get(address, base_url='http://wikipolitics.nl')
    assert response.status_code == 302
    assert '/login?next=/gesprekken/nieuw?thema%3Ddefensie%26gebied%3Dcountry%26land%3DNL' in response.headers['Location']
    page = _get(_client(app, people['member']), address)
    assert _form_values(page) == ('defensie', 'country', 'NL')
    # Unknown values are left out; a form with errors keeps what was sent (not the address).
    assert _form_values(_get(_client(app, people['member']), '/gesprekken/nieuw?thema=x&gebied=y')) == (None, None, None)
    with tenants.activate('wp'), app.test_request_context('/', base_url=WP):
        assert issues.form_prefill({'gebied': 'local', 'land': 'nl'}) == {'area_scope': 'local', 'area_country': 'NL'}


def test_gu_keeps_its_filter(app, make_user):
    with tenants.activate('gu'):
        assert tenants.setting('HOME_COUNTRY') is None
        user_id = make_user().id
    page = _get(_client(app, user_id, GU), '/gesprekken', GU)
    assert '<label for="issueCountry">Land</label>' in page and 'Welk land?' not in page
    with tenants.activate('gu'), app.test_request_context('/', base_url=GU):
        assert issues.overview_args({'land': 'NL'})['land'] == 'NL'   # a country without an area, as before
        assert issues.form_prefill({'gebied': 'europe', 'land': 'FR'}) == {'area_scope': 'region', 'area_region': 'europe'}


def test_a_country_in_a_sentence_takes_its_article_and_preposition(app, people):
    """"in the Netherlands", "in den Niederlanden", "en los Países Bajos", "aux Pays-Bas": from our
    country list (app/data/landenlijst_data.json, "in" per language); Dutch says "in Nederland"."""
    import json
    import os
    from app.sources import countries
    assert countries.in_phrase('NL', 'en') == 'in the Netherlands'
    assert countries.in_phrase('US', 'en') == 'in the United States'
    assert countries.in_phrase('GB', 'en') == 'in the United Kingdom'
    assert countries.in_phrase('PH', 'en') == 'in the Philippines'
    assert countries.in_phrase('NL', 'de') == 'in den Niederlanden'
    assert countries.in_phrase('NL', 'es') == 'en los Países Bajos'
    assert countries.in_phrase('NL', 'fr') == 'aux Pays-Bas'
    assert countries.in_phrase('CA', 'fr') == 'au Canada' and countries.in_phrase('CU', 'fr') == 'à Cuba'
    assert countries.in_phrase('IS', 'en') is None and countries.in_phrase('NL', 'nl') is None
    assert countries.in_phrase('NL', 'pt') == 'nos Países Baixos' and countries.in_phrase('PT', 'pt') is None
    # Every phrase starts with a preposition of its language and names the country.
    path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'app', 'data',
                        'landenlijst_data.json')
    starts = {'en': ('in the ',), 'de': ('in ', 'im ', 'auf '), 'es': ('en ',), 'fr': ('en ', 'au ', 'aux ', 'à '),
              'pt': ('em ', 'no ', 'na ', 'nos ', 'nas '),
              'it': ('in ', 'nel ', 'nello ', 'nella ', "nell'", 'nei ', 'negli ', 'nelle ', 'a ', 'alle ')}
    with tenants.activate('wp'), app.test_request_context('/', base_url=WP):
        for row in json.load(open(path, encoding='utf-8')):
            for lang, phrase in (row.get('in') or {}).items():
                assert phrase.startswith(starts[lang]), (row['iso'], lang, phrase)
                assert '\u2013' not in phrase and '\u2014' not in phrase
                if lang != 'de':   # German changes the ending in the dative (den Vereinigten Staaten)
                    assert countries.display_name(row['iso'], lang) in phrase, (row['iso'], lang, phrase)
    expected = {'en': 'There is no issue about ‘Defence’ in the United States yet.',
                'nl': 'Er is nog geen vraagstuk over ‘Defensie’ in Verenigde Staten.',
                'de': 'in den Vereinigten Staaten', 'es': 'en los Estados Unidos', 'fr': 'aux États-Unis',
                'pt': 'nos Estados Unidos', 'it': 'negli Stati Uniti'}
    for lang, text in expected.items():
        page = _get(_client(app, lang=lang), '/gesprekken?thema=defensie&gebied=country&land=US')
        assert text in ' '.join(page.split()), lang
    en = _get(_client(app, lang='en'), '/gesprekken?thema=defensie&gebied=country&land=NL&q=' + _tag())
    assert 'Start an issue about ‘Defence’ in the Netherlands' in en
    nl = _get(_client(app), '/gesprekken?thema=defensie&gebied=country&land=NL&q=' + _tag())
    assert 'Start een vraagstuk over ‘Defensie’ in Nederland' in nl
