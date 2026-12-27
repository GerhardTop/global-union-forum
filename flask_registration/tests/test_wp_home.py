"""Step 4, part C: the home page of Wikipolitics (design 2).

The themes link to their filter on the overview (?thema=<code>), the kinds
of area to theirs (?gebied=local|district|country|world); "See the issues"
goes to the overview, "Join in" to signing up, and for a member to a new
issue. The photo, no video. The menu as in the design, with FAQ, the
language choice and (signed in) the notifications; Events only by its rules.
"""
import re

import pytest

from app import db as _db, tenants
from tests.conftest import WP, remove_users
from tests.test_tenant_isolation import _user
from tests.test_themes import _client, _get

GU = 'https://globalunionforum.org'


@pytest.fixture()
def wp_member(app, wikipolitics):
    with tenants.activate('wp'):
        member = _user(_db)
        _db.session.commit()
        member_id = member.id
    yield member_id
    with tenants.activate('wp'):
        _db.session.rollback()
        remove_users([member_id])


def _hrefs(html):
    return re.findall(r'href="([^"]+)"', html)


@pytest.mark.parametrize('lang', ['nl', 'en'])
def test_the_home_page_links_to_the_filters(app, wikipolitics, lang):
    html = _get(_client(app, lang=lang), '/')
    links = _hrefs(html)
    with tenants.activate('wp'):
        codes = [code for code, _name in tenants.setting('THEMES')]
    assert len(codes) == 20 and codes[-1] == 'anders'
    for code in codes:
        assert f'/gesprekken?thema={code}' in links, code
    for code in ('local', 'district', 'country', 'world'):
        assert f'/gesprekken?gebied={code}' in links, code
    # All twenty in the page (without JavaScript they all show), the last thirteen marked for the script.
    assert html.count('<a class="wp-home__theme"') == 20
    assert html.count('<li data-wp-more>') == 13
    title = 'Samen tot beleid komen' if lang == 'nl' else 'Shaping policy together'
    assert f'<h1 class="wp-home__title">{title}</h1>' in html
    assert ('Iets heel anders ...' if lang == 'nl' else 'Something else entirely ...') in html


def test_the_other_themes_behind_a_button(app, wikipolitics):
    html = _get(_client(app), '/')
    themes_list = html[html.index('<ul class="wp-home__themes" id="wpThemes">'):]
    themes_list = themes_list[:themes_list.index('</ul>')]
    items = re.findall(r'<li[^>]*>', themes_list)
    assert len(items) == 21 and items[7] == '<li data-wp-toggle hidden>'   # after the first seven
    assert 'aria-expanded="false" aria-controls="wpThemes"' in themes_list and 'Ander thema ...' in themes_list
    assert '<p class="wp-home__less" hidden><button type="button" class="wp-home__lessbtn" aria-expanded="true" aria-controls="wpThemes">Minder thema' in html
    assert "document.getElementById('wpThemes')" in html     # the script, with the nonce of the page


def test_where_and_the_statements(app, wikipolitics):
    nl = _get(_client(app), '/')
    assert '<h3 class="wp-home__h3">Waar?</h3>' in nl and 'aria-label="Waar speelt het vraagstuk?"' in nl
    areas_html = nl[nl.index('wp-home__areas'):nl.index('wp-home__points')]
    assert [a.strip() for a in re.findall(r'</svg>\s*([^<]+)</a>', areas_html)] == ['Lokaal', 'Regio', 'Land', 'Wereld']
    assert 'Onze ambitie: sterke aanbevelingen die doorwerken in beleid.' in nl
    en = _get(_client(app, lang='en'), '/')
    assert 'Our ambition: strong recommendations that carry through into policy.' in en
    assert 'aria-label="Where is the issue happening?"' in en and '>Local</a>' in en.replace('\n', '').replace('  ', '')


def test_the_buttons_follow_the_reader(app, wikipolitics, wp_member):
    visitor = _get(_client(app), '/')
    assert 'href="/gesprekken">Bekijk de vraagstukken</a>' in visitor
    assert 'href="/register">Doe mee</a>' in visitor
    member = _get(_client(app, wp_member), '/')
    assert 'href="/gesprekken/nieuw">Doe mee</a>' in member


def test_the_photo_and_no_video(app, wikipolitics):
    html = _get(_client(app), '/')
    assert '/static/brands/wp/assets/gesprek.jpg' in html
    assert 'alt="Jonge mensen staan buiten met elkaar te praten en lachen"' in html
    assert 'Hier komt de video' not in html and 'gu-hero__video' not in html and '<video' not in html
    with tenants.activate('wp'):
        assert tenants.setting('EXPLAINER_VIDEO') is False


def test_the_menu(app, wikipolitics, wp_member):
    visitor = _get(_client(app), '/')
    nav = visitor[visitor.index('<nav class="gu-header__nav"'):visitor.index('</nav>')]
    assert '>Vraagstukken</a>' in nav and '>FAQ</a>' in nav and '>Over ons</a>' in nav
    assert 'Events' not in nav and '/manifest' not in nav       # Events only by its rules
    assert 'Inloggen' in visitor and 'gu-lang-dd' in visitor
    member = _get(_client(app, wp_member), '/')
    assert 'gu-header__bell' in member


def test_gu_keeps_its_own_home_page(app, wikipolitics):
    html = _get(_client(app, base=GU), '/', base=GU)
    assert 'wp-home' not in html and 'brand.css' not in html
