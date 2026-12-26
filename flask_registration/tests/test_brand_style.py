"""Step 4, part B: the house style of Wikipolitics (design 2).

Its logos and icons are its own files; its stylesheet (static/brands/wp/brand.css)
uses tokens only, and only a brand with such a file gets one (gu does not);
its colours come from the palette (tenants.theme_css), with the optional
text, surface and highlight colours; the yellow is never text.
"""
import os
import re

import pytest

from app import tenants
from tests.conftest import WP

STATIC = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'app', 'static')
GU = 'https://globalunionforum.org'


def _css():
    with open(os.path.join(STATIC, 'brands', 'wp', 'brand.css'), encoding='utf-8') as f:
        return f.read()


@pytest.mark.parametrize('name', ['favicon.ico', 'favicon.svg', 'favicon-96x96.png', 'apple-touch-icon.png',
                                  'web-app-manifest-192x192.png', 'web-app-manifest-512x512.png',
                                  'assets/logo-navbar-transparent.svg', 'assets/logo-navbar-dark.svg',
                                  'assets/logo-symbol.svg'])
def test_wikipolitics_has_its_own_logos_and_icons(name):
    assert os.path.isfile(os.path.join(STATIC, 'brands', 'wp', name))


def test_the_logos_are_paths_without_a_font_or_script():
    for name in ('logo-navbar-transparent.svg', 'logo-navbar-dark.svg', 'logo-symbol.svg'):
        with open(os.path.join(STATIC, 'brands', 'wp', 'assets', name), encoding='utf-8') as f:
            svg = f.read()
        assert '<text' not in svg and 'font-family' not in svg and '<script' not in svg and 'href=' not in svg


def test_the_stylesheet_uses_tokens_only():
    css = re.sub(r'/\*.*?\*/', '', _css(), flags=re.S)
    assert not re.search(r'#[0-9a-fA-F]{3,8}\b', css), 'a fixed colour in brand.css'
    assert not re.search(r'\brgba?\(|\bhsla?\(', css), 'a fixed colour in brand.css'
    assert 'googleapis' not in css and '@import' not in css and '@font-face' not in css


def test_only_wikipolitics_gets_the_stylesheet(app, wikipolitics):
    client = app.test_client()
    wp = client.get('/faq', base_url=WP).get_data(as_text=True)
    assert '/static/brands/wp/brand.css' in wp
    assert '--gu-surface:#e4eafc' in wp and '--gu-highlight:#ffd21f' in wp and '--gu-ink:#14203a' in wp
    assert '/static/brands/wp/assets/logo-navbar-transparent.svg' in wp
    assert '/static/brands/wp/favicon.svg' in wp
    gu = client.get('/faq', base_url=GU).get_data(as_text=True)
    assert 'brand.css' not in gu and '--gu-surface' not in gu
    assert 'fonts.googleapis' not in wp + gu


def test_the_footer_of_wikipolitics(app, wikipolitics):
    html = app.test_client().get('/faq', base_url=WP).get_data(as_text=True)
    footer = html[html.index('<footer'):]
    assert 'Wikipedia' in footer and 'gu-footer' not in footer
    assert '/privacy' in footer and '/spelregels' in footer


def test_the_palette_keeps_the_yellow_off_text(app, wikipolitics):
    colours = dict(tenants.wikipolitics().settings['COLORS'])
    assert (colours['primary'], colours['accent2'], colours['highlight']) == ('#1b45d6', '#e5322d', '#ffd21f')
    assert tenants.palette_problems(colours) == []
    # The yellow as a link colour or button would be refused at the start.
    bad = dict(colours, primary=colours['highlight'])
    assert tenants.palette_problems(bad)
    # Dark text on a too dark highlight is refused too.
    assert tenants.palette_problems(dict(colours, highlight='#3a3a3a'))


def test_gu_has_no_optional_colours(app):
    with app.app_context():
        assert tenants.theme_css() == '' and tenants.stylesheet() == ''
        assert set(tenants.palette()) == set(tenants.DEFAULT_COLORS)
