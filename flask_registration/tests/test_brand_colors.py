"""Multi-tenant step 3, part D: the colours and the style element of a brand.

A brand sets three colours (main colour, accent, second accent); the app
works out the tints. Only a brand that differs from the standard gets a
<style> in base.html; gu keeps exactly what it had. A palette under WCAG AA
stops the start."""
import ast
from pathlib import Path
from types import MappingProxyType

import pytest
from flask import g

from app import tenants

ROOT = Path(__file__).resolve().parent.parent
GU, TEST2 = 'http://localhost', 'http://test2.example'


def _text(client, path, base=GU):
    for key in list(vars(g)):
        g.pop(key, None)
    response = client.get(path, base_url=base)
    assert response.status_code == 200
    return response.get_data(as_text=True)


def test_gu_has_no_style_of_its_own(app, client, two_brands):
    page = _text(client, '/faq')
    assert '<style>:root' not in page


def test_another_brand_gets_its_colours(app, client, two_brands):
    page = _text(client, '/faq', TEST2)
    assert '<style>:root{--gu-action:#2f6f4f;' in page
    assert '--gu-globe:#c0582a;' in page and '--gu-globe-deep:#6b4c9a;' in page
    assert '#0077cc' not in page and '#3ab0f0' not in page


def test_style_element_per_brand(app, client, two_brands):
    gu = _text(client, '/faq')
    assert '<span class="gu-arrow gu-arrow--lg" style="background: var(--gu-europe)"></span>' in gu
    other = _text(client, '/faq', TEST2)
    assert '<span class="gu-mark-dot gu-mark-dot--lg" style="background: #c0582a"></span>' in other
    assert 'gu-arrow--lg' not in other and '--gu-europe' not in other


def test_no_style_element(app, client, two_brands):
    from tests.test_brand_pages import _with_settings
    _with_settings(STYLE_ELEMENT={'shape': 'none', 'colors': ()})
    assert 'gu-footer__flags' not in _text(client, '/faq', TEST2)


def test_mail_colour_per_brand(app, two_brands):
    from flask import render_template
    for brand, ink in (('gu', '#1b74b8'), ('test2', '#2f6f4f')):
        with tenants.activate(brand), app.test_request_context('/'):
            html = render_template('email/notification.html', lang='en', text='x', url='https://x', note=None)
            assert f'background:{ink};' in html, brand


def test_chart_series_follow_the_brand(app, two_brands):
    from app import charts
    with tenants.activate('gu'):
        assert charts.series_colors()[0] == '#1b74b8'
    with tenants.activate('test2'):
        assert charts.series_colors()[0] == '#2f6f4f'
        assert charts.series_colors()[1:] == charts.COLORS[1:]


def test_tints_are_computed():
    tokens = tenants.palette_tokens({'primary': '#2f6f4f', 'accent': '#c0582a', 'accent2': '#6b4c9a'})
    assert tokens['--gu-bg-invite'] == tenants.mix('#2f6f4f', '#ffffff', 0.91)
    assert tokens['--gu-globe-ring'] == 'rgba(192, 88, 42, 0.15)'


@pytest.mark.parametrize('colours', [
    {'primary': '#88ccff'},                                   # white text on it: 1.7 to 1
    {'primary': '#2f6f4f', 'accent2': '#ffffaa'},             # second accent invisible on white
    {'primary': '#2f6f4f', 'accent': '#f8f0a0'},
])
def test_a_palette_under_wcag_aa_stops_the_start(app, two_brands, monkeypatch, colours):
    from tests.conftest import _test2_brand
    brand = _test2_brand()
    bad = tenants.Tenant(slug=brand.slug, primary_domain=brand.primary_domain, database_env=brand.database_env,
                         secret_env=brand.secret_env, settings=MappingProxyType(dict(brand.settings, COLORS=colours)))
    tenants.set_source(lambda: (tenants._code_source()[0], bad))
    with pytest.raises(tenants.BadPalette, match='test2'):
        tenants.check_palettes(app)


def test_good_palettes_pass(app, two_brands):
    tenants.check_palettes(app)


def test_create_app_checks_the_palettes():
    tree = ast.parse((ROOT / 'app' / '__init__.py').read_text(encoding='utf-8'))
    create_app = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == 'create_app')
    calls = [ast.unparse(n.func) for n in ast.walk(create_app) if isinstance(n, ast.Call)]
    assert 'tenants.check_palettes' in calls


def test_no_fixed_brand_blue_in_the_stylesheets():
    """kit.css and charts.css use the tokens; the values live in colors_and_type.css only."""
    import re
    for name in ('kit.css', 'charts.css'):
        text = (ROOT / 'app' / 'static' / 'css' / name).read_text(encoding='utf-8').lower()
        for colour in tenants.STANDARD_TOKENS.values():
            assert not re.search(re.escape(colour) + r'\b', text), (name, colour)
        assert 'rgba(58,176,240' not in text.replace(' ', '')
