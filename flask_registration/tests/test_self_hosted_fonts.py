"""Inter is hosted here (app/static/fonts), not at Google Fonts: no visitor's
IP address goes to Google (decision Gerhard, 20 December 2026). Nothing in
app/ refers to fonts.googleapis.com or fonts.gstatic.com, also not the CSP;
the font files and their licence are there, with font-display: swap; and
every letter in the catalogues of the enabled languages is in the declared
character ranges (Latin and Latin Extended).
"""
import os
import re
import unicodedata

import pytest

from app import i18n

HERE = os.path.dirname(os.path.abspath(__file__))
APP = os.path.join(os.path.dirname(HERE), 'app')
CSS = os.path.join(APP, 'static', 'css', 'colors_and_type.css')
FONTS = os.path.join(APP, 'static', 'fonts')
GOOGLE = re.compile(r'fonts\.(googleapis|gstatic)\.com')


def _css():
    with open(CSS, encoding='utf-8') as f:
        return f.read()


def test_nothing_in_app_refers_to_google_fonts():
    found = []
    for folder, _dirs, files in os.walk(APP):
        if '__pycache__' in folder:
            continue
        for name in files:
            path = os.path.join(folder, name)
            with open(path, 'rb') as f:
                if GOOGLE.search(f.read().decode('utf-8', 'ignore')):
                    found.append(os.path.relpath(path, APP))
    assert found == []


def test_the_csp_allows_fonts_only_from_the_site(client):
    csp = client.get('/').headers['Content-Security-Policy']
    assert not GOOGLE.search(csp)
    assert re.search(r"font-src 'self'(;|$)", csp)


def _faces():
    return re.findall(r'@font-face\s*\{(.*?)\}', _css(), re.S)


def test_inter_comes_from_static_fonts_with_swap():
    faces = _faces()
    assert len(faces) == 2
    for face in faces:
        assert "font-family: 'Inter'" in face and 'font-display: swap' in face
        assert 'font-weight: 300 600' in face
        src = re.search(r"url\('\.\./fonts/([\w-]+\.woff2)'\) format\('woff2'\)", face).group(1)
        path = os.path.join(FONTS, src)
        with open(path, 'rb') as f:
            assert f.read(4) == b'wOF2', src
    with open(os.path.join(FONTS, 'Inter-OFL.txt'), encoding='utf-8') as f:
        assert 'SIL Open Font License' in f.read()


def _ranges():
    ranges = []
    for face in _faces():
        for part in re.search(r'unicode-range:\s*([^;]+);', face).group(1).split(','):
            lo, _, hi = part.strip()[2:].partition('-')
            ranges.append((int(lo, 16), int(hi or lo, 16)))
    return ranges


@pytest.mark.parametrize('lang', i18n.enabled_codes())
def test_every_letter_of_the_catalogue_is_covered(lang):
    ranges = _ranges()
    po = os.path.join(APP, 'translations', lang, 'LC_MESSAGES', 'messages.po')
    letters = set()
    with open(po, encoding='utf-8') as f:
        for line in f:
            if line.startswith(('msgstr', '"')):
                letters |= {c for c in line if unicodedata.category(c).startswith('L')}
    if _system_font(lang):
        # Japanese and Korean letters come from the fonts of the system (:lang() in
        # colors_and_type.css, no web font); their Latin letters still need Inter.
        letters = {c for c in letters if not _SYSTEM_SCRIPTS.match(unicodedata.name(c, ''))}
    missing = sorted(c for c in letters if not any(lo <= ord(c) <= hi for lo, hi in ranges))
    assert missing == []


_SYSTEM_SCRIPTS = re.compile(r'CJK|HIRAGANA|KATAKANA|HANGUL|IDEOGRAPHIC|FULLWIDTH|HALFWIDTH')


def _system_font(lang):
    with open(CSS, encoding='utf-8') as f:
        css = f.read()
    block = re.search(r':root:lang\(%s\)\s*\{([^}]*)\}' % re.escape(lang), css)
    return bool(block and '--gu-font-sans' in block.group(1))


def test_japanese_and_korean_have_their_own_system_fonts():
    assert _system_font('ja') and _system_font('ko')
    assert not _system_font('nl')
