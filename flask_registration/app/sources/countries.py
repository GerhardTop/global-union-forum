"""Entity keys of a source to the ISO2 codes of our own country list
(app/data/landenlijst_data.json). Our World in Data uses ISO3 codes for
countries (NLD) and codes of its own for regions (OWID_WRL) and for Kosovo
(OWID_KOS). app/data/iso3_iso2.json was generated once from pycountry, plus
OWID_KOS; pycountry is no runtime dependency. Eurostat (step 3a) gets the
same keys: its countries as ISO3 (EL and UK as GRC and GBR), its aggregates
as "eurostat:<code>", which are no country of our list."""
import json
import os
from functools import lru_cache

_DATA = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'data')


@lru_cache(maxsize=1)
def _iso3_iso2():
    with open(os.path.join(_DATA, 'iso3_iso2.json'), encoding='utf-8') as f:
        return json.load(f)


@lru_cache(maxsize=1)
def _our_countries():
    with open(os.path.join(_DATA, 'landenlijst_data.json'), encoding='utf-8') as f:
        return frozenset(row['iso'] for row in json.load(f))


def all_codes():
    """The ISO2 codes of our own country list."""
    return _our_countries()


def iso2_for(key):
    """The ISO2 code of an entity key, only when it is a country of our own
    list; else None (regions, averages, countries we do not list)."""
    iso2 = _iso3_iso2().get(key or '')
    return iso2 if iso2 in _our_countries() else None


def iso3_for(iso2):
    """The entity key of one of our countries (for the tests and step 2)."""
    for iso3, code in _iso3_iso2().items():
        if code == iso2:
            return iso3
    return None


@lru_cache(maxsize=1)
def _our_rows():
    """{iso2: {lang: name}} of our country list."""
    with open(os.path.join(_DATA, 'landenlijst_data.json'), encoding='utf-8') as f:
        return {row['iso']: dict(row.get('names') or {}) for row in json.load(f)}


def english_name(iso2):
    """The English name of one of our countries, as our list writes it."""
    return (_our_rows().get(iso2) or {}).get('en')


@lru_cache(maxsize=1)
def _in_phrases():
    """{iso2: {lang: phrase}}: "in <country>" in a sentence where a language does not simply say
    the preposition and the name ("in the Netherlands", "in den Niederlanden", "aux Pays-Bas")."""
    with open(os.path.join(_DATA, 'landenlijst_data.json'), encoding='utf-8') as f:
        return {row['iso']: dict(row['in']) for row in json.load(f) if row.get('in')}


def in_phrase(iso2, lang):
    """The words "in <country>" in `lang` from our list, or None: then the sentence uses
    the catalogue ("in %(name)s") with display_name. Translation data per language, like
    the names; no language in the code."""
    return (_in_phrases().get(iso2) or {}).get(lang)


@lru_cache(maxsize=1)
def _sort_readings():
    """{iso2: {lang: reading}}: how a name sorts where its letters do not say it (Japanese
    names in kanji, 日本 as にほん). Translation data per language, like the names."""
    with open(os.path.join(_DATA, 'landenlijst_data.json'), encoding='utf-8') as f:
        return {row['iso']: dict(row['sort']) for row in json.load(f) if row.get('sort')}


_KATAKANA = range(0x30A1, 0x30F7)   # ァ to ヶ: the same kana as hiragana, 0x60 higher
_LONG_VOWEL = '\u30fc'               # ー: no letter of its own in the order


def sort_key(text, lang, iso2=None):
    """The key that sorts names (of countries, of cities) in the order of `lang`:
    the case and the accents left out (é as e), except where the language has an
    order of its own letters (register, "collation": Polish ą after a, ł after l,
    never at the end); katakana as hiragana with the voicing marks left out (the
    order of the kana); and the reading of our list for a name in kanji."""
    import unicodedata
    from app import i18n
    text = (_sort_readings().get(iso2) or {}).get(lang) or text or ''
    order = i18n.collation(lang)
    out = []
    for char in text.casefold():
        if char in order:
            out.append(chr(0x100 + order.index(char)))
            continue
        for part in unicodedata.normalize('NFKD', char):
            if unicodedata.combining(part) or part == _LONG_VOWEL:
                continue
            if ord(part) in _KATAKANA:
                part = chr(ord(part) - 0x60)
            out.append(chr(0x100 + order.index(part)) if part in order else part)
    return ''.join(out)


def display_name(iso2, lang):
    """The name of one of our countries in `lang`: our own list first (every
    country in nl and en, the sensitive areas in every enabled language),
    else Babel's territory name, else English."""
    names = _our_rows().get(iso2) or {}
    own = names.get(lang)
    if own:
        return own
    try:
        from babel import Locale
        from app import i18n
        babel_name = Locale.parse(i18n.babel_locale(lang)).territories.get(iso2)
    except Exception:   # an unknown locale: fall back
        babel_name = None
    return babel_name or names.get('en') or iso2
