"""The scorecard (docs/scorecard.md): the codes per country, the tariff, the
table in the manifesto, the columns of the country overview and the Excel
files. The layout in a real browser: tests/test_scorecard_browser.py."""
import importlib
import os
import re
from collections import Counter
from html import unescape

import pytest
from flask_babel import force_locale, refresh

import config
from app import i18n

main_routes = importlib.import_module('app.routes.main')
ROWS = {row['iso']: row for row in main_routes._LANDEN_DATA}
DOWNLOADS = os.path.join(os.path.dirname(__file__), '..', 'app', 'static', 'brands', 'gu', 'downloads')


def _page(client, path, lang):
    client.get(f'/lang/{lang}')
    refresh()  # Flask-Babel caches the locale in the shared test app context
    return unescape(client.get(path).get_data(as_text=True))


def _principle(html):
    return html.split('id="principes"')[1].split('>02</span>')[0]


# ── The data and the tariff ─────────────────────────────────────────────────

def test_every_country_has_a_valid_climate_and_icc_code():
    assert Counter(r['climate'] for r in ROWS.values()) == {'current': 159, 'outdated': 18, 'none': 4, 'na': 2}
    assert Counter(r['icc'] for r in ROWS.values()) == {'member': 115, 'signed': 24, 'none': 42, 'na': 2}
    assert {iso for iso, r in ROWS.items() if 'na' in (r['climate'], r['icc'])} == {'TW', 'XK'}


def test_tariffs():
    expected = {'NO': 0, 'NL': 0, 'TW': 2, 'HU': 4, 'BR': 6, 'JM': 6, 'GH': 6, 'SN': 6, 'SG': 8, 'IL': 10, 'MY': 10,
                'US': 12, 'CN': 14, 'IN': 14, 'RU': 16, 'LY': 20, 'PS': None}
    assert {iso: ROWS[iso]['tariff'] for iso in expected} == expected
    assert Counter(r['tariff'] for r in ROWS.values()) == {
        0: 17, 2: 9, 4: 24, 6: 18, 8: 12, 10: 9, 12: 28, 14: 24, 16: 17, 18: 7, 20: 1, None: 17}


def test_the_tariff_is_not_in_the_data():
    import json
    with open(main_routes._LANDEN_DATA_PATH, encoding='utf-8') as f:
        assert not any('tariff' in row for row in json.load(f))


# ── The manifesto ───────────────────────────────────────────────────────────

PRODUCTS = {'nl': 'De scorecard beoordeelt landen, niet producten.', 'en': 'The scorecard assesses countries, not products.'}
GONE = {
    'nl': ('gemeten op:', 'Vrijheid: rechtsstaat, democratie, vrije pers', 'Gedrag binnen de internationale rechtsorde',
           'Landen die gedeeltelijk voldoen', 'landen die wél handel met hen drijven',
           'aan drie bestaande, onafhankelijke indices', 'voldoen cijfermatig weliswaar aan de norm'),
    'en': ('measured on:', 'Freedom: rule of law, democracy, free press', 'Conduct within the international legal order',
           'Countries that partially comply', 'countries that continue to trade with them',
           'three existing, independent indices', 'do numerically meet the standard'),
}
ROW = {
    'nl': ['Democratie (Democracy Index)', '8,0 of hoger', '6,0 tot 8,0', 'Lager dan 6,0'],
    'en': ['Democracy (Democracy Index)', '8.0 or higher', '6.0 to 8.0', 'Below 6.0'],
}


@pytest.mark.parametrize('lang', config.ENABLED_LANGUAGES)
def test_principle_01_has_one_table_with_the_criteria_and_the_surcharge(client, lang):
    part = _principle(_page(client, '/manifest', lang))
    assert part.count('<table') == 1 and '<ul>' not in part
    criteria, surcharge = re.findall(r'<tbody>.*?</tbody>', part, re.S)
    assert criteria.count('<tr>') == 5 and criteria.count('data-label=') == 15
    assert surcharge.count('gu-wet-table__group') == 1 and surcharge.count('<tr>') == 2
    # A screen reader reads the headers a cell names: they exist, and 5% is one of them.
    ids = set(re.findall(r'id="([^"]+)"', surcharge))
    cells = re.findall(r'<td headers="([^"]+)" data-label="([^"]+)"', surcharge)
    assert len(cells) == 4
    for headers, label in cells:
        assert set(headers.split()) <= ids
        assert ('surcharge-full' in headers) == label.startswith('5')
    assert part.split('</table>')[1].count('<p>') == 4


@pytest.mark.parametrize('lang', ['nl', 'en'])   # the texts of Gerhard, literally
def test_the_texts_of_the_manifesto(client, lang):
    html = _page(client, '/manifest', lang)
    part = _principle(html)
    assert PRODUCTS[lang] in part.split('</table>')[1]
    first = re.search(r'<tbody>\s*<tr>(.*?)</tr>', part, re.S).group(1)
    assert [c.strip() for c in re.findall(r'<t[hd][^>]*>(.*?)</t[hd]>', first, re.S)] == ROW[lang]
    for gone in GONE[lang]:
        assert gone not in html, gone


DATES = {
    'nl': ('Het manifest', 'Geschreven augustus 2026 · Bijgewerkt december 2026 · 8 minuten lezen'),
    'en': ('The manifesto', 'Written August 2026 · Updated December 2026 · 8 minute read'),
}


@pytest.mark.parametrize('lang', config.ENABLED_LANGUAGES)
def test_the_dates_of_the_manifesto(client, lang):
    """The small line above the title has no date; written, updated and the reading time are one line under it."""
    hero = _page(client, '/manifest', lang).split('gu-manifest__hero"')[1].split('</section>')[0]
    eyebrow = re.search(r'<p class="gu-eyebrow">(.*?)</p>', hero).group(1)
    line = ' '.join(re.sub(r'<[^>]+>', ' ', hero.split('gu-manifest__metaDates">')[1]).split())
    assert '2026' not in eyebrow and '·' not in eyebrow
    parts = line.split(' · ')
    assert len(parts) == 3 and '2026' in parts[0] and '2026' in parts[1] and '8' in parts[2]
    if lang in DATES:
        assert (eyebrow, line) == DATES[lang]


HOME = {
    'nl': ('landen die democratisch zijn, mensenrechten respecteren en internationale afspraken nakomen, betalen lagere tarieven.',
           'Eén tarievensysteem met een score per land, op basis van waarden die wij delen: democratie, corruptiebestrijding, mensenrechten, klimaat en de internationale rechtsorde.',
           'landen die schoon produceren'),
    'en': ('countries that are democratic, respect human rights and honour international agreements pay lower tariffs.',
           'A single tariff system with a score per country, based on values we share: democracy, anti-corruption, human rights, climate and the international rule of law.',
           'countries that produce cleanly'),
}


@pytest.mark.parametrize('lang', ['nl', 'en'])
def test_the_homepage_says_what_the_scorecard_measures(client, lang):
    html = _page(client, '/', lang)
    trade, system, gone = HOME[lang]
    assert trade in html and system in html and gone not in html


# ── The country overview ────────────────────────────────────────────────────

def _cells(html, name):
    row = next(r for r in re.findall(r'<tr>.*?</tr>', html, re.S) if f'data-sort-value="{name}"' in r)
    return {key: (value, ' '.join(re.sub(r'<[^>]+>', ' ', text).split()), text) for key, value, text in
            re.findall(r'data-sort-cell="(\w+)" data-sort-value="([^"]*)">(.*?)</td>', row, re.S)}


def test_the_new_columns(client):
    html = _page(client, '/manifest/landen', 'nl')
    head = re.findall(r'data-sort-key="(\w+)"', html)
    assert head == ['land', 'di', 'cpi', 'hri', 'climate', 'icc', 'tariff', 'niveau']
    israel, ghana, taiwan = _cells(html, 'Israël'), _cells(html, 'Ghana'), _cells(html, 'Taiwan')
    assert [israel[k][:2] for k in ('climate', 'icc', 'tariff')] == [('2', 'Geen actueel plan'), ('1', 'Geen lid'), ('10', '10%')]
    assert ghana['icc'][:2] == ('3', 'Lid') and 'gu-index-dot--meets' in ghana['icc'][2]
    assert taiwan['climate'][:2] == ('-1', 'n.v.t.') and 'gu-index-dot--unknown' in taiwan['climate'][2]
    assert _cells(html, 'Palestina')['tariff'][:2] == ('-1', 'n.v.t.')
    assert _cells(html, 'Marokko')['icc'][:2] == ('2', 'Getekend')
    assert ('Tarief volgens de scorecard, voor landen die geen lid zijn. Toeslagen en uitsluitingen tellen hierin niet '
            'mee. Klimaat en Strafhof: stand 31 december 2026.') in html


def test_the_cards_keep_their_summary_and_get_the_new_fields(client):
    html = _page(client, '/manifest/landen', 'en')
    card = re.search(r'<details class="gu-landen-card">.*?</details>', html, re.S).group(0)
    summary, details = card.split('</summary>')
    assert summary.count('gu-index-dot gu-index-dot--') == 3
    assert not any(label in summary for label in ('Climate', 'Criminal Court', 'Tariff'))
    assert re.findall(r'card__label">([^<]+)<', details) == ['DI', 'CPI', 'HRI', 'Climate', 'Criminal Court', 'Tariff']


@pytest.mark.parametrize('lang', config.ENABLED_LANGUAGES)
def test_percentages_in_the_notation_of_the_reader(app, client, lang):
    from babel.numbers import format_percent
    html = _page(client, '/manifest/landen', lang)
    assert f'>{format_percent(0.2, locale=i18n.format_locale(lang))}</td>' in html


# ── The downloads ───────────────────────────────────────────────────────────

class _Blank(str):
    """An empty cell: equal to "", and not a number (the formula checks first)."""
    def __ge__(self, other):
        return False


def _calculate(formula, sheet, n):
    """The value of a formula with IF, OR and AND, as Excel calculates it."""
    names = {}

    def cell(match):
        ref = match.group(0).replace('$', '')
        value = sheet[ref].value
        names[ref] = _Blank() if value is None else value
        return ref
    parts = re.split(r'("[^"]*")', formula.lstrip('='))
    for i in range(0, len(parts), 2):
        parts[i] = re.sub(r'\$?[A-Z]\$?\d+', cell, parts[i])
        parts[i] = re.sub(r'(?<![<>])=', '==', parts[i])
    functions = {'IF': lambda test, yes, no: yes if test else no, 'OR': lambda *a: any(a), 'AND': lambda *a: all(a)}
    return eval(''.join(parts), {'__builtins__': {}}, {**functions, **names})


@pytest.mark.parametrize('lang, name', [('nl', 'bijlage_a_landenoverzicht_NL.xlsx'),
                                        ('en', 'appendix_a_country_overview_EN.xlsx')])
def test_the_excel_file_has_the_same_tariffs(app, lang, name):
    import openpyxl
    path = os.path.join(DOWNLOADS, name)
    sheet = openpyxl.load_workbook(path).worksheets[0]
    stored = openpyxl.load_workbook(path, data_only=True).worksheets[0]
    with app.test_request_context(), force_locale(lang):
        climate = {code: str(label) for code, label in main_routes.CLIMATE_LABELS.items()}
        icc = {code: str(label) for code, label in main_routes.ICC_LABELS.items()}
    seen = 0
    for n, row in enumerate(ROWS.values(), 6):   # the order of the site
        assert sheet[f'A{n}'].value == main_routes.country_name(row, lang)
        assert [sheet[f'{c}{n}'].value for c in 'BCD'] == [row['di'], row['cpi'], row['hri']]
        assert (sheet[f'I{n}'].value, sheet[f'J{n}'].value) == (climate[row['climate']], icc[row['icc']])
        expected = climate['na'] if row['tariff'] is None else row['tariff'] / 100
        assert _calculate(sheet[f'K{n}'].value, sheet, n) == expected, row['iso']
        assert stored[f'K{n}'].value == expected, row['iso']
        assert stored[f'E{n}'].value == _calculate(sheet[f'E{n}'].value, sheet, n), row['iso']
        seen += 1
    assert seen == 183 and sheet.auto_filter.ref == 'A5:K188'
    # The notes and the conditional colours of the earlier columns are still there.
    assert all(sheet[c].comment for c in ('B3', 'C3', 'D3', 'B4', 'C4', 'D4'))
    assert len(sheet.conditional_formatting) == 3


def test_a_fixed_number_follows_the_language_of_each_reader(client):
    """A number that is a constant in the template (80|percent) is worked out per reader,
    not once in the language of whoever opened the page first after a start."""
    from flask_babel import refresh
    client.application.jinja_env.cache.clear()
    pages = {}
    for lang in ('de', 'nl', 'en'):
        client.get(f'/lang/{lang}')
        refresh()
        pages[lang] = client.get('/manifest').get_data(as_text=True)
    client.application.jinja_env.cache.clear()
    assert '80\xa0%' in pages['de']
    assert '80%-drempel' in pages['nl'] and '80% threshold' in pages['en']
