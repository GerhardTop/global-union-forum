"""Multilingual phase 0 step 6e: the country list from ISO codes.

Every country has the site's own name in nl and en; Babel is only the
fallback for a language without an own name, and never for the politically
sensitive territories (PS, HK, TW, XK), which have an own name in every
enabled language. The level and 'invite' are codes with gettext labels, remarks
per language with English as the fallback, downloads per language with the
English files as the fallback.
"""
import importlib
import json
import os

from babel import Locale

import config
from app import i18n

# The module (app.routes.main as an attribute is the blueprint).
main_routes = importlib.import_module('app.routes.main')

DATA = os.path.join(os.path.dirname(__file__), '..', 'app', 'data', 'landenlijst_data.json')


def _rows():
    with open(DATA, encoding='utf-8') as f:
        return json.load(f)


def test_every_country_has_a_known_iso_code():
    rows = _rows()
    codes = [r['iso'] for r in rows]
    assert len(rows) == 183 and len(set(codes)) == 183
    english = Locale('en').territories
    assert all(code in english for code in codes)
    assert all(r['niveau'] in main_routes.LEVEL_LABELS and r['uitnodigen'] in main_routes.INVITE_LABELS for r in rows)
    assert not any(k.endswith(('_nl', '_en')) for r in rows for k in r)


def test_names_per_language():
    by_iso = {r['iso']: r for r in _rows()}
    assert main_routes.country_name(by_iso['NO'], 'nl') == 'Noorwegen'
    assert main_routes.country_name(by_iso['NO'], 'de') == 'Norwegen'      # any language via Babel
    assert main_routes.country_name(by_iso['PS'], 'nl') == 'Palestina'      # the site's own name
    assert main_routes.country_name(by_iso['PS'], 'en') == 'Palestine'
    assert main_routes.country_name(by_iso['PS'], 'de') == 'Palästina'
    assert main_routes.country_name(by_iso['PS'], 'sv') == 'Palestine'      # no own name: own English name
    assert main_routes.country_name(by_iso['CZ'], 'en') == 'Czech Republic'     # own name, not Babel's
    assert main_routes.country_name(by_iso['MV'], 'nl') == 'Malediven'
    assert main_routes.country_name(by_iso['CZ'], 'de') == Locale('de').territories['CZ']   # Babel fallback
    assert main_routes.country_name(by_iso['LC'], 'de') == 'Saint Lucia'    # own name: Babel abbreviates
    assert main_routes.country_name(by_iso['CI'], 'es') == 'Costa de Marfil'    # own name: Babel has the French name
    assert main_routes.country_name(by_iso['HK'], 'es') == 'Hong Kong'      # own name, not 'RAE de Hong Kong (China)'
    assert main_routes.country_name(by_iso['VC'], 'fr') == 'Saint-Vincent-et-les-Grenadines'   # own name: Babel misses a hyphen
    assert main_routes.country_name(by_iso['NO'], 'xx') == 'Norway'         # unknown: English


SENSITIVE = {'PS', 'HK', 'TW', 'XK'}


def test_the_sensitive_territories_keep_their_names():
    rows = _rows()
    assert {r['iso'] for r in rows if r.get('sensitive')} == SENSITIVE
    by_iso = {r['iso']: r for r in rows}
    # The current names stay.
    assert {iso: by_iso[iso]['names'] for iso in SENSITIVE} == {
        'PS': {'en': 'Palestine', 'nl': 'Palestina', 'de': 'Palästina', 'es': 'Palestina', 'fr': 'Palestine',
               'ja': 'パレスチナ', 'pt': 'Palestina', 'it': 'Palestina'},
        'HK': {'en': 'Hong Kong', 'nl': 'Hongkong', 'de': 'Hongkong', 'es': 'Hong Kong', 'fr': 'Hong Kong',
               'ja': '香港', 'pt': 'Hong Kong', 'it': 'Hong Kong'},
        'TW': {'en': 'Taiwan', 'nl': 'Taiwan', 'de': 'Taiwan', 'es': 'Taiwán', 'fr': 'Taïwan', 'ja': '台湾', 'pt': 'Taiwan', 'it': 'Taiwan'},
        'XK': {'en': 'Kosovo', 'nl': 'Kosovo', 'de': 'Kosovo', 'es': 'Kosovo', 'fr': 'Kosovo', 'ja': 'コソボ', 'pt': 'Kosovo', 'it': 'Kosovo'}}


def test_every_country_has_an_own_name_in_dutch_and_english():
    """So a Babel update never changes a name on the site silently."""
    missing = sorted((r['iso'], lang) for r in _rows() for lang in ('nl', 'en')
                     if not ((r.get('names') or {}).get(lang) or '').strip())
    assert missing == []


def _missing_sensitive_names():
    return sorted((r['iso'], lang) for r in _rows() if r.get('sensitive')
                  for lang in i18n.enabled_codes() if not (r['names'].get(lang) or '').strip())


def test_every_enabled_language_has_an_own_name_for_the_sensitive_territories():
    """Never Babel for these four: enabling a language means writing their
    names into app/data/landenlijst_data.json first."""
    assert _missing_sensitive_names() == []


def test_the_guard_fails_for_a_language_without_own_names(monkeypatch):
    monkeypatch.setattr(config, 'ENABLED_LANGUAGES', list(config.ENABLED_LANGUAGES) + ['sv'])
    assert _missing_sensitive_names() == [('HK', 'sv'), ('PS', 'sv'), ('TW', 'sv'), ('XK', 'sv')]


def test_remarks_and_downloads_fall_back_to_english():
    taiwan = next(r for r in _rows() if r['iso'] == 'TW')
    assert main_routes.country_remark(taiwan, 'nl').startswith('Geen VN-erkenning')
    assert main_routes.country_remark(taiwan, 'de').startswith('No UN recognition')
    assert main_routes.landen_downloads('nl') == ('downloads/bijlage_a_landenoverzicht_NL.xlsx', 'downloads/landenlijst.pdf')
    assert main_routes.landen_downloads('de') == main_routes.landen_downloads('en')


def test_page_in_both_languages(app):
    for lang, name, level, xlsx in (('nl', 'Noorwegen', 'Op niveau', 'bijlage_a_landenoverzicht_NL.xlsx'),
                                    ('en', 'Norway', 'Meets standard', 'appendix_a_country_overview_EN.xlsx')):
        client = app.test_client()
        with client.session_transaction() as s:
            s['lang'] = lang
        from flask_babel import refresh
        refresh()
        html = client.get('/manifest/landen').get_data(as_text=True)
        assert name in html and level in html and xlsx in html


def test_a_babel_name_uses_the_locale_of_the_register():
    """Portuguese is the Portuguese of Portugal (format pt_PT): Babel's name of
    a country without an own name is "Polónia", not the Brazilian "Polônia"."""
    from app import i18n
    from app.sources import countries
    assert i18n.babel_locale('pt') == 'pt_PT' and i18n.babel_locale('xx') == 'xx'
    if 'pt' not in (next(r for r in _rows() if r['iso'] == 'PL').get('names') or {}):
        assert countries.display_name('PL', 'pt') == 'Polónia'
    assert i18n.language_name_in('nl', 'pt') == 'neerlandês'
