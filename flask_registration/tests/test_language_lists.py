"""The languages beyond the first five (step T0, 30 December 2026): ja, pt, it,
pl and ko in the register, and nothing that keeps its own list of languages.

- Names sort in the order of the reader's language (countries.sort_key): Polish
  with its own letters in place (Łotwa after Luksemburg, not after Z),
  Japanese by the kana (a name in kanji by the reading in our list), Korean by
  its hangul.
- The words for "the world" of a background figure come from the register,
  for every language of it.
- The country names a background figure finds in a text: Babel's names in every
  enabled language, also in a script without spaces.
"""
import re

import config
from app import background_figures, i18n
from app.sources import countries


def _choices(lang):
    from app import participants
    return participants.country_choices(lang)


# ── The register ───────────────────────────────────────────────────────────

def test_the_five_new_languages_are_in_the_register():
    register = {lang['code']: lang for lang in config.LANGUAGES}
    for code, name in (('ja', '日本語'), ('pt', 'Português'), ('it', 'Italiano'), ('pl', 'Polski'),
                       ('ko', '한국어')):
        assert register[code]['name'] == name and register[code]['dir'] == 'ltr'
        assert register[code]['reviewed'] is False
    # Babel's "pt" is Brazilian: Portugal formats with pt_PT, as en with en_GB.
    assert register['pt']['format'] == 'pt_PT'


def test_every_language_of_the_register_has_its_words_for_the_world():
    assert all(lang.get('world') for lang in config.LANGUAGES), [
        lang['code'] for lang in config.LANGUAGES if not lang.get('world')]


def test_the_world_in_japanese_and_polish(monkeypatch):
    assert background_figures.region_for(['日本と世界の経済'], []) == 'World'
    assert background_figures.region_for(['Gospodarka świata'], []) == 'World'
    assert background_figures.region_for(['Gospodarka Polski'], []) == 'Europe'
    # A Latin word stays a whole word: "worldly" is no world.
    assert background_figures.region_for(['worldly goods'], []) == 'Europe'


def test_country_names_in_every_enabled_language(monkeypatch):
    monkeypatch.setattr(config, 'ENABLED_LANGUAGES', config.ENABLED_LANGUAGES + ['ja', 'pl'])
    assert 'JP' in background_figures.named_countries(['日本の失業率は低い。'])
    assert 'DE' in background_figures.named_countries(['ドイツと比べて'])
    assert {'DE', 'PL'} <= set(background_figures.named_countries(['Niemcy i Polska']))


# ── Sorting names ──────────────────────────────────────────────────────────

def test_polish_sorts_its_own_letters_in_place(app):
    with app.test_request_context('/'):
        names = [name for _code, name in _choices('pl')]
    assert len(names) == len(countries.all_codes())
    # Łotwa (Latvia) after the names with L and before M; never behind Z.
    assert names.index('Luksemburg') < names.index('Łotwa') < names.index('Madagaskar')
    # Ś after S, Ż after Z.
    assert countries.sort_key('Śląsk', 'pl') > countries.sort_key('Szwecja', 'pl')
    assert countries.sort_key('Żywiec', 'pl') > countries.sort_key('Zambia', 'pl')
    # In another language an accent sorts with its letter.
    assert countries.sort_key('Égypte', 'fr') < countries.sort_key('Espagne', 'fr')


def test_japanese_sorts_by_the_kana(app):
    with app.test_request_context('/'):
        codes = [code for code, _name in _choices('ja')]
    pos = {code: i for i, code in enumerate(codes)}
    # Katakana names by the kana order: アイルランド (IE) before イギリス (GB) before ドイツ (DE).
    assert pos['IE'] < pos['GB'] < pos['DE']
    # A name in kanji by its reading: 韓国 (かんこく) before ガンビア and カンボジア (the voicing
    # marks do not count), 日本 (にほん) after ナミビア and before ニュージーランド, 中国 (ちゅうごく)
    # after チャド.
    assert pos['KR'] < pos['GM'] < pos['KH']
    assert pos['NA'] < pos['JP'] < pos['NZ']
    assert pos['TD'] < pos['CN'] < pos['TN']
    # Every name in kanji has a reading in our list.
    kanji = re.compile(r'[\u3400-\u9fff]')
    with app.test_request_context('/'):
        missing = [code for code in countries.all_codes()
                   if kanji.search(countries.display_name(code, 'ja')) and code not in countries._sort_readings()]
    assert missing == []


def test_korean_sorts_by_the_hangul(app):
    with app.test_request_context('/'):
        names = [name for _code, name in _choices('ko')]
    assert names == sorted(names)
    assert names[0].startswith('가')


def test_timezones_sort_in_japanese(app):
    from app import events
    labels = [label for _name, label in events.timezone_choices('ja')]
    keys = [countries.sort_key(label, 'ja') for label in labels]
    # The names in kana in the kana order (a city Babel knows only in Latin letters comes first).
    kana = [label for label in labels if '\u30a0' <= label[0] <= '\u30ff']
    assert kana[0][0] == 'ア' and kana[-1][0] in 'ロワン', (kana[:2], kana[-2:])
    # Not all on one key: the old ASCII key left nothing of a Japanese name.
    assert len(set(keys)) > len(labels) / 2


def test_collation_comes_from_the_register():
    assert i18n.collation('pl').startswith('aąbcć')
    assert i18n.collation('nl') == '' and i18n.collation('xx') == ''
