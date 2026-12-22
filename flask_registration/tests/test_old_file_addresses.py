"""Old addresses of the files of gu, from before static/brands/ (step 3).

Until step 3 the files of gu were under /static/ (favicons, assets/,
downloads/, video/, site.webmanifest). Those addresses send on with 301 to
static/brands/gu/, only for gu (OLD_FILE_PATHS in app/tenants.py); another
brand gets 404 on them and never a file of gu. /favicon.ico on the root
sends each brand to its own favicon."""
from pathlib import Path
from urllib.parse import urlsplit

import pytest
from flask import g

ROOT = Path(__file__).resolve().parent.parent
GU = 'http://localhost'
TEST2 = 'http://test2.example'

# Every file under app/static/ outside css/, js/ and fonts/ before the move (commit ef795ee).
OLD = (
    'apple-touch-icon.png',
    'assets/founder-gerhard-top.jpg',
    'assets/logo-dark.svg',
    'assets/logo-horizontal.svg',
    'assets/logo-navbar-dark.svg',
    'assets/logo-navbar-light.svg',
    'assets/logo-navbar-transparent.svg',
    'assets/logo-symbol.svg',
    'assets/logo-vertical.svg',
    'downloads/appendix_a_country_overview_EN.xlsx',
    'downloads/bijlage_a_landenoverzicht_NL.xlsx',
    'downloads/country-list.pdf',
    'downloads/landenlijst.pdf',
    'favicon-96x96.png',
    'favicon.ico',
    'favicon.svg',
    'site.webmanifest',
    'video/uitleg/de.json',
    'video/uitleg/de.mp4',
    'video/uitleg/de.vtt',
    'video/uitleg/en.json',
    'video/uitleg/en.mp4',
    'video/uitleg/en.vtt',
    'video/uitleg/es.json',
    'video/uitleg/es.mp4',
    'video/uitleg/es.vtt',
    'video/uitleg/fr.json',
    'video/uitleg/fr.mp4',
    'video/uitleg/fr.vtt',
    'video/uitleg/nl.json',
    'video/uitleg/nl.mp4',
    'video/uitleg/nl.vtt',
    'video/uitleg/poster_start.jpg',
    'video/uitleg/poster_thumb.jpg',
    'video/uitleg/poster_vraagstuk_de.jpg',
    'video/uitleg/poster_vraagstuk_en.jpg',
    'video/uitleg/poster_vraagstuk_es.jpg',
    'video/uitleg/poster_vraagstuk_fr.jpg',
    'video/uitleg/poster_vraagstuk_nl.jpg',
    'web-app-manifest-192x192.png',
    'web-app-manifest-512x512.png',
)


def _get(client, path, base=GU):
    for key in list(vars(g)):
        g.pop(key, None)
    return client.get(path, base_url=base)


def _path(response):
    return urlsplit(response.headers['Location']).path


@pytest.mark.parametrize('name', OLD)
def test_an_old_address_of_gu_sends_on_to_its_new_place(client, name):
    response = _get(client, f'/static/{name}')
    assert response.status_code == 301, name
    new = _path(response)
    expected = '/site.webmanifest' if name == 'site.webmanifest' else f'/static/brands/gu/{name}'
    assert new == expected
    landed = _get(client, new)
    assert landed.status_code == 200, new
    if name != 'site.webmanifest':
        assert landed.data == (ROOT / 'app/static/brands/gu' / name).read_bytes()


def test_every_file_of_gu_has_its_old_address_covered():
    """A file added to static/brands/gu/ later needs no old address, but every moved one has one."""
    own = {p.relative_to(ROOT / 'app/static/brands/gu').as_posix()
            for p in (ROOT / 'app/static/brands/gu').rglob('*') if p.is_file() and p.name != '.DS_Store'}
    assert set(OLD) - {'site.webmanifest'} <= own


@pytest.mark.parametrize('name', OLD)
def test_another_brand_gets_404_on_the_old_addresses(client, two_brands, name):
    response = _get(client, f'/static/{name}', TEST2)
    assert response.status_code == 404, name
    assert 'Location' not in response.headers


@pytest.mark.parametrize('name', ['assets/logo-symbol.svg', 'downloads/landenlijst.pdf', 'favicon.ico',
                                  'video/uitleg/nl.mp4'])
def test_another_brand_cannot_get_a_file_of_gu_through_the_old_paths(client, two_brands, name):
    for path in (f'/static/{name}', f'/static/assets/../{name}', f'/static/./{name}'):
        response = _get(client, path, TEST2)
        if response.status_code in (301, 302, 308):
            assert '/brands/gu/' not in response.headers['Location'], path
        else:
            assert response.status_code == 404 or response.data != (ROOT / 'app/static/brands/gu' / name).read_bytes(), path


def test_gu_still_gets_an_unknown_old_file_as_404(client):
    assert _get(client, '/static/assets/does-not-exist.svg').status_code == 404
    assert _get(client, '/static/assets/../../config.py').status_code == 404


def test_the_root_favicon_goes_to_the_favicon_of_each_brand(client, two_brands):
    gu = _get(client, '/favicon.ico')
    assert gu.status_code == 302 and _path(gu) == '/static/brands/gu/favicon.ico'
    other = _get(client, '/favicon.ico', TEST2)
    assert other.status_code == 302 and _path(other) == '/static/brands/default/favicon.ico'
    landed = _get(client, _path(other), TEST2)
    assert landed.status_code == 200
    assert landed.data == (ROOT / 'app/static/brands/default/favicon.ico').read_bytes()
    assert landed.data != (ROOT / 'app/static/brands/gu/favicon.ico').read_bytes()


def test_the_root_favicon_without_multitenant(client):
    response = _get(client, '/favicon.ico')
    assert response.status_code == 302 and _path(response) == '/static/brands/gu/favicon.ico'
