"""Multi-tenant step 3, part C: the pages and files of a brand.

A brand has its own pages under templates/brands/<slug>/ (tenants.page, in
the templates brand_page), with the shared page as the fallback; its own
files under static/brands/<slug>/ (brand_asset), else the neutral ones in
static/brands/default/. Functions of one brand only (FEATURES) give 404
elsewhere and are not in the menu. A brand in preparation gets noindex on
every page and a robots.txt that refuses everything."""
from pathlib import Path
from types import MappingProxyType

import pytest
from flask import g

from app import tenants

ROOT = Path(__file__).resolve().parent.parent
GU = 'http://localhost'
TEST2 = 'http://test2.example'


def _get(client, path, base=GU):
    for key in list(vars(g)):
        g.pop(key, None)
    return client.get(path, base_url=base)


def _text(client, path, base=GU):
    response = _get(client, path, base)
    assert response.status_code == 200, (path, base, response.status_code)
    return response.get_data(as_text=True)


def _with_settings(**extra):
    """test2 with extra settings, in the register for this test."""
    from tests.conftest import _test2_brand
    brand = _test2_brand()
    settings = dict(brand.settings, **extra)
    test2 = tenants.Tenant(slug=brand.slug, primary_domain=brand.primary_domain, other_domains=brand.other_domains,
                           database_env=brand.database_env, secret_env=brand.secret_env,
                           settings=MappingProxyType(settings))
    tenants.set_source(lambda: (tenants._code_source()[0], test2))


def test_alternating_requests_show_each_brand_its_own_home_and_footer(app, client, two_brands):
    """Jinja keeps a page by its name for the whole app: a page per brand must not leak to the other."""
    for _ in range(3):
        gu = _text(client, '/')
        assert 'Freedom for all' in gu and 'info@globalunionforum.org' in gu
        assert 'Test Two' not in gu
        other = _text(client, '/', TEST2)
        assert '<h1 class="gu-profile__title">Test Two</h1>' in other
        assert 'info@test2.example' in other
        assert 'Freedom for all' not in other and 'globalunionforum' not in other


@pytest.mark.parametrize('path', ['/about', '/privacy'])
def test_neutral_about_and_privacy(app, client, two_brands, path):
    gu = _text(client, path)
    other = _text(client, path, TEST2)
    assert 'Global Union' in gu
    assert 'Global Union' not in other and 'globalunionforum' not in other
    assert 'Test Two' in other


@pytest.mark.parametrize('path', ['/manifest', '/manifest/landen', '/gerhardtop', '/motie_d66'])
def test_functions_of_one_brand_give_404_elsewhere(app, client, two_brands, path):
    assert _get(client, path).status_code == 200
    assert _get(client, path, TEST2).status_code == 404


def test_menu_shows_only_what_the_brand_has(app, client, two_brands):
    manifest = 'href="/manifest"'
    assert manifest in _text(client, '/faq')
    assert manifest not in _text(client, '/faq', TEST2)


def test_files_of_the_brand(app, client, two_brands):
    gu = _text(client, '/faq')
    other = _text(client, '/faq', TEST2)
    assert '/static/brands/gu/favicon.svg' in gu and '/static/brands/gu/assets/logo-navbar-transparent.svg' in gu
    assert '/static/brands/default/favicon.svg' in other
    assert '/static/brands/default/assets/logo-navbar-transparent.svg' in other
    assert '/static/brands/gu/' not in other
    for path in ('/static/brands/default/favicon.svg', '/static/brands/default/assets/logo-navbar-dark.svg'):
        assert _get(client, path, TEST2).status_code == 200


def test_every_neutral_file_exists_for_every_gu_file_the_shared_pages_use():
    """A brand without its own file gets the neutral one: every file the shared templates ask for is there."""
    import re
    names = set()
    for path in (ROOT / 'app' / 'templates').rglob('*.html'):
        if 'brands' in path.parts:
            continue
        names |= set(re.findall(r"brand_asset\('([^']+\.[a-z]+)'", path.read_text(encoding='utf-8')))
    names |= {'assets/logo-navbar-dark.svg', 'assets/logo-navbar-transparent.svg',
              'web-app-manifest-192x192.png', 'web-app-manifest-512x512.png'}
    for name in names:
        assert (ROOT / 'app' / 'static' / 'brands' / 'default' / name).is_file(), name
        assert (ROOT / 'app' / 'static' / 'brands' / 'gu' / name).is_file(), name


def test_webmanifest_per_brand(app, client, two_brands):
    gu = _get(client, '/site.webmanifest').get_json(force=True)
    assert gu['name'] == 'Global Union Forum' and gu['short_name'] == 'Global Union'
    assert gu['icons'][0]['src'] == '/static/brands/gu/web-app-manifest-192x192.png'
    assert gu['theme_color'] == '#3ab0f0'
    other = _get(client, '/site.webmanifest', TEST2).get_json(force=True)
    assert other['name'] == 'Test Two'
    assert other['icons'][1]['src'] == '/static/brands/default/web-app-manifest-512x512.png'


def test_brand_in_preparation_is_not_indexed(app, client, two_brands):
    assert 'noindex' not in _text(client, '/faq', TEST2)
    assert _text(client, '/robots.txt', TEST2) == 'User-agent: *\nDisallow:\n'
    _with_settings(STATUS=tenants.STATUS_PREPARATION)
    for path in ('/', '/faq', '/gesprekken', '/login'):
        assert '<meta name="robots" content="noindex">' in _text(client, path, TEST2), path
    assert _text(client, '/robots.txt', TEST2) == 'User-agent: *\nDisallow: /\n'
    assert 'noindex' not in _text(client, '/faq')
    assert _text(client, '/robots.txt') == 'User-agent: *\nDisallow:\n'


def test_page_falls_back_to_the_shared_page(app):
    with app.test_request_context('/'):
        assert tenants.page('index.html') == 'brands/gu/index.html'
        assert tenants.page('faq.html') == 'faq.html'
        assert tenants.asset_path('favicon.ico') == 'brands/gu/favicon.ico'


def test_no_old_paths_left():
    """The GU pages and files moved to brands/gu: nothing asks for them at the old place."""
    for name in ('index.html', 'about.html', '_footer.html', 'privacy.html'):
        assert (ROOT / 'app' / 'templates' / name).is_file()
        assert (ROOT / 'app' / 'templates' / 'brands' / 'gu' / name).is_file()
    for name in ('manifest.html', 'landenlijst.html', 'initiatiefnemer.html', 'motie_d66.html'):
        assert not (ROOT / 'app' / 'templates' / name).exists()
    assert not (ROOT / 'app' / 'static' / 'assets').exists()
    assert not (ROOT / 'app' / 'static' / 'downloads').exists()
    assert not (ROOT / 'app' / 'static' / 'site.webmanifest').exists()


def test_explainer_video_per_brand(app, two_brands, monkeypatch):
    """The explainer video is a file of gu: another brand has none, also with the switch on."""
    from app import explainer
    from tests.test_brand_pages import _with_settings
    _with_settings(EXPLAINER_VIDEO=True)
    monkeypatch.setitem(app.config, 'EXPLAINER_VIDEO', True)
    with tenants.activate('gu'), app.test_request_context('/'):
        assert explainer.for_language('nl')['video'].startswith('/static/brands/gu/video/uitleg/nl.mp4')
    with tenants.activate('test2'), app.test_request_context('/', base_url=TEST2):
        assert explainer.for_language('nl') is None
