"""Step 4, part E: the texts of Wikipolitics (teksten.md, approved 26 December 2026).

About, the first FAQ theme About Wikipolitics, three pieces of the privacy
statement (the rest stays the shared statement), no paragraph about signing
in with Google without Google, and one address for everything.
"""
import pytest

from app import tenants
from tests.test_themes import _client, _get

MAIL = 'info@wikipolitics.nl'


def test_one_address_for_everything(app, wikipolitics):
    with app.app_context(), tenants.activate('wp'):
        assert tenants.setting('MAIL_FROM') == 'Wikipolitics <noreply@wikipolitics.nl>'
        for name in ('MAIL_REPLY_TO', 'FEEDBACK_ADDRESS', 'CONTACT_ADDRESS', 'PRIVACY_ADDRESS'):
            assert tenants.setting(name) == MAIL, name


@pytest.mark.parametrize('lang', ['nl', 'en'])
def test_about(app, wikipolitics, lang):
    page = _get(_client(app, lang=lang), '/about')
    if lang == 'nl':
        assert '>Samen tot beleid komen</h1>' in page
        assert 'Wikipolitics is een plek waar je in goed overleg met allerlei mensen bedenkt wat werkt.' in page
        assert 'Wikipolitics is een initiatief van Gerhard Top.' in page
        for heading in ('Waarom', 'Hoe', 'Wat het oplevert', 'Neutraal en onafhankelijk', 'Wie we zijn', 'Contact'):
            assert f'<h2>{heading}</h2>' in page
    else:
        assert '>Shaping policy together</h1>' in page and 'Wikipolitics takes no side.' in page
    assert f'href="mailto:{MAIL}"' in page


def test_the_faq_starts_with_about_wikipolitics(app, wikipolitics):
    page = _get(_client(app), '/faq')
    assert page.index('Over Wikipolitics') < page.index('<h2', page.index('Over Wikipolitics') + 1)
    for text in ('Wat is Wikipolitics?', 'Hoort Wikipolitics bij Wikipedia?', 'Wat betekent (demo) achter een vraagstuk?',
                 f'of mail naar {MAIL}.'):
        assert text in page
    assert 'Global Union' not in page
    first = page.split('id="faq-thema-1"')[1].split('id="faq-thema-2"')[0]
    assert first.count('<details class="gu-faq__item"') == 9


def test_gu_and_a_neutral_brand_do_not_get_the_theme(app, two_brands):
    for base in ('https://globalunionforum.org', f'https://{two_brands.primary_domain}'):
        response = app.test_client().get('/faq', base_url=base)
        assert response.status_code == 200 and 'Wikipolitics' not in response.get_data(as_text=True)


def test_the_privacy_statement(app, wikipolitics):
    page = _get(_client(app), '/privacy')
    assert 'Wikipolitics is een initiatief van Gerhard Top. Tot de stichting er is' in page
    order = [page.index(text) for text in ('id="gegevens"', 'Je mening is een gevoelig gegeven', 'id="gebruik"',
                                           'id="fotos"', 'id="rechten"')]
    assert order == sorted(order)
    assert 'Laatst bijgewerkt: 26 december 2026' in page
    assert 'met Google' not in page.split('id="gegevens"')[1].split('id="gebruik"')[0]   # no Google here
    assert f'mailto:{MAIL}' in page


def test_a_neutral_brand_keeps_the_shared_statement(app, two_brands):
    response = app.test_client().get('/privacy', base_url=f'https://{two_brands.primary_domain}')
    html = response.get_data(as_text=True)
    assert response.status_code == 200
    assert 'Gerhard Top' not in html and 'gevoelig gegeven' not in html and 'sensitive data' not in html
