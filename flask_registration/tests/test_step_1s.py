"""
Step 1s (family test point b): the home page with eight blocks
(docs/design/home-hero.html). Next to every paragraph of the hero a block
with an icon, a short title and a short line; on a computer in one row with
its paragraph, on a phone and tablet a details element with the paragraph in
it. The eighth paragraph and block only for a visitor.

Shared conftest app; no data of its own except the member of make_user.
"""
import html
import os
import re

import pytest

import config
from babel.messages.pofile import read_po

from tests.test_delete_issue import _clean_session  # noqa: F401  (autouse fixture)
from tests.test_issue_polish import _client, _req, make_user  # noqa: F401  (fixture)

ROOT = os.path.join(os.path.dirname(__file__), '..', 'app')
LANGS = config.ENABLED_LANGUAGES
VARIANTS = ['globe', 'europe', 'asia', 'americas', 'econ', 'africa', 'oceania', 'deep']


def _visitor(app, lang):
    return _client(app, None, lang)


def _home(client):
    resp = _req(client, 'GET', '/')
    assert resp.status_code == 200
    return html.unescape(resp.get_data(as_text=True))


def _hero(page):
    return page.split('<section class="gu-hero">')[1].split('</section>')[0]


def _rows(hero):
    return hero.split('<div class="gu-hero__rows">')[1].split('<ol class="gu-hero__steps">')[0]


def _steps(hero):
    return hero.split('<ol class="gu-hero__steps">')[1].split('</ol>')[0]


def _variants(part):
    return re.findall(r'class="gu-hero__step gu-hero__step--([a-z]+)"', part)


def test_a_visitor_sees_eight_blocks_a_member_seven_in_both_forms(app, make_user):
    hero = _hero(_home(_visitor(app, 'en')))
    assert _variants(_rows(hero)) == VARIANTS and _variants(_steps(hero)) == VARIANTS
    assert 'Expert or layperson, 17 or 70, convinced or sceptical.' in hero
    assert 'gu-hero__cta' in hero
    hero = _hero(_home(_client(app, make_user(), 'en')))
    assert _variants(_rows(hero)) == VARIANTS[:7] and _variants(_steps(hero)) == VARIANTS[:7]
    assert 'We are looking for people who want to think along' not in hero and 'gu-hero__cta' not in hero


def test_every_paragraph_in_a_row_with_its_block_and_in_a_details(app):
    hero = _hero(_home(_visitor(app, 'en')))
    rows, steps = _rows(hero), _steps(hero)
    # Computer: paragraph, then its block, eight times; the title is an h2.
    parts = re.findall(r'<p class="gu-lead">(.*?)</p>\s*<div class="gu-hero__step gu-hero__step--([a-z]+)">'
                       r'.*?<h2 class="gu-hero__stephead">(.*?)</h2><p>(.*?)</p>', rows, re.S)
    assert [v for _, v, _, _ in parts] == VARIANTS
    assert parts[0][2] == 'A bloc that protects us' and parts[0][0].startswith('The world needs a geopolitical')
    assert parts[3][2] == 'South, east, north and west' and 'Cape Verde, Botswana and Ghana.' in parts[3][0]
    assert parts[4][2] == 'Strong and independent together' and parts[4][0].startswith('Together, these countries')
    assert parts[7][2] == 'Have your say'   # the msgid "Join the thinking", as on the button
    # Phone: the same paragraph in a details, closed, with the title in the summary.
    details = re.findall(r'<details class="gu-hero__stepmore">\s*<summary>.*?<span class="gu-hero__stephead">(.*?)</span>'
                         r'<span class="gu-hero__stepshort">(.*?)</span></span><span class="gu-hero__chev" aria-hidden="true">'
                         r'</span></summary>\s*<p class="gu-hero__stepfull">(.*?)</p>', steps, re.S)
    assert [(h, f.strip()) for h, _, f in details] == [(h, f.strip()) for f, _, h, _ in parts]
    assert ' open' not in steps.split('<summary>')[0] and '<details class="gu-hero__stepmore" open' not in steps
    # The icons: inline svg, hidden for a screen reader.
    assert hero.count('<span class="gu-hero__stepicon"><svg') == 16
    assert hero.count('aria-hidden="true"') >= 24


def test_no_symbol_and_no_lead_under_not_by_coercion(app):
    page = _home(_visitor(app, 'en'))
    assert 'gu-hero__symbol' not in page and 'logo-symbol.svg' not in _hero(page)
    assert 'Those who participate gain perspective' not in page
    idea = page.split('id="idee"')[1].split('gu-principle-grid')[0]
    assert 'The idea, in four pieces' in idea and 'but by attraction.' in idea and 'gu-lead' not in idea
    with open(os.path.join(ROOT, 'static', 'css', 'kit.css'), encoding='utf-8') as f:
        assert 'gu-hero__symbol' not in f.read()


def test_one_form_is_hidden_at_960_px():
    with open(os.path.join(ROOT, 'static', 'css', 'kit.css'), encoding='utf-8') as f:
        css = f.read()
    assert re.search(r'\.gu-hero__steps \{\s*display: none;', css)
    assert re.search(r'@media \(max-width: 960px\) \{\s*\.gu-hero__rows \{ display: none; \}\s*'
                     r'\.gu-hero__steps \{ display: flex; \}', css)
    assert re.search(r'a:focus-visible, button:focus-visible, summary:focus-visible', css)


@pytest.mark.parametrize('lang', LANGS)
def test_the_home_page_in_every_language_without_a_missing_translation(app, lang):
    with open(os.path.join(ROOT, 'translations', lang, 'LC_MESSAGES', 'messages.po'), 'rb') as f:
        catalog = read_po(f)
    with open(os.path.join(ROOT, 'templates', 'brands', 'gu', 'index.html'), encoding='utf-8') as f:
        template = f.read()
    ids = re.findall(r"_\('([^']+)'\)", template)
    assert len(ids) > 20
    for msgid in ids:
        message = catalog.get(msgid)
        assert message is not None and message.string and not message.fuzzy, (lang, msgid)
    hero = _hero(_home(_visitor(app, lang)))
    assert hero.count('gu-hero__stephead') == 16
    head = catalog.get('A bloc that protects us').string
    assert head in hero and (lang == 'en' or 'A bloc that protects us' not in hero)
