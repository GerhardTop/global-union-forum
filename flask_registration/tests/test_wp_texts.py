"""Step 4, part E: the texts of Wikipolitics (teksten.md, approved 26 December 2026).

About, the first FAQ theme About Wikipolitics, three pieces of the privacy
statement (the rest stays the shared statement), no paragraph about signing
in with Google without Google, and one address for everything.
"""
import re

import pytest

from app import tenants
from tests.test_themes import _client, _get

MAIL = 'info@wikipolitics.nl'


def test_one_address_for_everything(app, wikipolitics):
    with app.app_context(), tenants.activate('wp'):
        assert tenants.setting('MAIL_FROM') == 'Wikipolitics <noreply@wikipolitics.nl>'
        for name in ('MAIL_REPLY_TO', 'FEEDBACK_ADDRESS', 'CONTACT_ADDRESS', 'PRIVACY_ADDRESS'):
            assert tenants.setting(name) == MAIL, name


ABOUT = '/about'


def test_about_has_the_texts_of_the_artboard(app, wikipolitics):
    page = _get(_client(app), ABOUT)
    assert re.search(r'<h1[^>]*>Een online beraad voor iedereen</h1>', page)
    for heading in ('Politiek is te belangrijk om alleen aan politici over te laten', 'Van feiten naar aanbevelingen',
                    'Iedereen kan meedoen', 'Wie we zijn', 'Waar we staan', 'Bouw je mee?'):
        assert re.search(rf'<h2[^>]*>{re.escape(heading)}</h2>', page), heading
    steps = page.split('wp-about__steplist')[1].split('</ol>')[0]
    assert re.findall(r'<h3>(.*?)</h3>', steps) == ['Feiten', 'Dialoog', 'Aanbevelingen', 'Stemmen', 'Vervolg']
    assert 'We doen voorstellen en verbeteren ze met ieders inbreng.' in steps
    assert 'De site is er in meerdere talen' in page
    assert 'De AI beoordeelt elke bijdrage, en een moderator kan een keurmerk of verplaatsing aanpassen.' in page
    for link in ('https://www.linkedin.com/in/gerhardtop/', 'https://democracyxl.org', 'https://globalunionforum.org',
                 '/spelregels', '/ai', f'mailto:{MAIL}'):
        assert f'href="{link}"' in page, link
    assert 'Wikimedia' not in page   # the photos are explained in the FAQ


def test_about_shows_the_four_photos(app, wikipolitics):
    page = _get(_client(app), ABOUT)
    photos = re.findall(r'<img src="[^"]*/brands/wp/assets/over-(\w+)\.jpg[^"]*" width="480" height="480" alt="([^"]+)">', page)
    assert [name for name, _alt in photos] == ['keuken', 'student', 'bank', 'potlood']
    assert len({alt for _name, alt in photos}) == 4
    assert ' style="' not in page.split('<div class="wp-about">')[1].split('<footer')[0]


def test_every_colour_of_a_drawing_exists(app, wikipolitics):
    from pathlib import Path
    css = (Path(app.root_path) / 'static/brands/wp/brand.css').read_text(encoding='utf-8')
    used = set(re.findall(r'wp-(?:fill|stroke)-\w+', _get(_client(app), ABOUT)))
    assert 'wp-stroke-red' in used and not {name for name in used if f'.{name} {{' not in css}


def test_about_has_no_join_in_for_a_member(app, wikipolitics, db):
    from tests.conftest import remove_users
    from tests.test_tenant_isolation import _user
    actions = _get(_client(app), ABOUT).split('wp-about__actions')[1].split('</p>')[0]
    assert 'Doe mee' in actions and 'Bekijk de vraagstukken' in actions
    with tenants.activate('wp'):
        user = _user(db)
        db.session.commit()
        user_id = user.id
    try:
        actions = _get(_client(app, user_id), ABOUT).split('wp-about__actions')[1].split('</p>')[0]
        assert 'Doe mee' not in actions and 'Bekijk de vraagstukken' in actions
    finally:
        with tenants.activate('wp'):
            remove_users([user_id])


def test_the_photos_in_the_faq(app, wikipolitics):
    page = _get(_client(app), '/faq')
    answer = page.split('Waar komen de foto')[1].split('</details>')[0]
    rows = re.findall(r'<li>(.*?)</li>', answer)
    assert len(rows) == 4 and all('https://commons.wikimedia.org/wiki/File:' in row for row in rows)
    for row, texts in zip(rows, (('Vrouw in de keuken', 'Shixart1985', 'creativecommons.org/licenses/by/2.0/'),
                                 ('Student', 'waketechcc', 'CC0'), ('Vrouw op de bank', 'Christina Morillo', 'CC0'),
                                 ('Vrouw met potlood', 'Jan Vašek', 'CC0'))):
        assert all(text in row for text in texts), row
    assert f'Mail naar {MAIL}. Dan vervangen we de foto.' in page
    assert 'Wikipolitics hoort bij DemocracyXL, een stichting in oprichting.' in page


def test_the_footer_names_the_foundation(app, wikipolitics):
    footer = _get(_client(app), '/faq').split('<footer')[1]
    assert re.search(r'Wikipolitics is een initiatief van <a href="https://democracyxl.org"[^>]*>DemocracyXL</a>, '
                     r'een stichting in oprichting. Niet verbonden aan Wikipedia.', footer)


def test_the_faq_starts_with_about_wikipolitics(app, wikipolitics):
    page = _get(_client(app), '/faq')
    assert page.index('Over Wikipolitics') < page.index('<h2', page.index('Over Wikipolitics') + 1)
    for text in ('Wat is Wikipolitics?', 'Hoort Wikipolitics bij Wikipedia?', 'Wat betekent (demo) achter een vraagstuk?',
                 f'of mail naar {MAIL}.'):
        assert text in page
    assert 'Global Union' not in page
    first = page.split('id="faq-thema-1"')[1].split('id="faq-thema-2"')[0]
    assert first.count('<details class="gu-faq__item"') == 11


def test_gu_and_a_neutral_brand_do_not_get_the_theme(app, two_brands):
    for base in ('https://globalunionforum.org', f'https://{two_brands.primary_domain}'):
        response = app.test_client().get('/faq', base_url=base)
        assert response.status_code == 200 and 'Wikipolitics' not in response.get_data(as_text=True)


def test_the_privacy_statement(app, wikipolitics):
    page = _get(_client(app), '/privacy')
    assert 'Wikipolitics is een initiatief van Gerhard Top. Tot de stichting DemocracyXL is opgericht, is hij' in page
    assert 'Daarna neemt DemocracyXL dat over.' in page
    order = [page.index(text) for text in ('id="gegevens"', 'Je mening is een gevoelig gegeven', 'id="gebruik"',
                                           'id="fotos"', 'id="rechten"')]
    assert order == sorted(order)
    assert 'Laatst bijgewerkt: 30 december 2026' in page
    assert 'met Google' not in page.split('id="gegevens"')[1].split('id="gebruik"')[0]   # no Google here
    assert f'mailto:{MAIL}' in page


def test_a_neutral_brand_keeps_the_shared_statement(app, two_brands):
    response = app.test_client().get('/privacy', base_url=f'https://{two_brands.primary_domain}')
    html = response.get_data(as_text=True)
    assert response.status_code == 200
    assert 'Gerhard Top' not in html and 'gevoelig gegeven' not in html and 'sensitive data' not in html
