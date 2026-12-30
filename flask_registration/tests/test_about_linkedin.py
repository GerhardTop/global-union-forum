"""
Step about-1 (5 December 2026): on About the name Gerhard Top links to
LinkedIn (same tab, rel noopener) in every enabled language; the page about
the initiator moved to /gerhardtop (noindex, nothing links to it) and
/initiatiefnemer is gone (404, no redirect).
"""
import pytest

import config
from tests.test_issue_polish import _client, _req

LINKEDIN = 'https://www.linkedin.com/in/gerhardtop/'


@pytest.mark.parametrize('lang', config.ENABLED_LANGUAGES)
def test_about_links_gerhard_top_to_linkedin(app, lang):
    page = _req(_client(app, lang=lang), 'GET', '/about').get_data(as_text=True)
    assert f'<a href="{LINKEDIN}" rel="noopener">Gerhard Top</a>' in page
    assert 'target="_blank"' not in page.split(LINKEDIN)[1].split('</a>')[0]
    assert '/gerhardtop"' not in page and '/initiatiefnemer' not in page


def test_the_page_about_the_initiator_is_at_gerhardtop_with_noindex(app):
    resp = _req(_client(app), 'GET', '/gerhardtop')
    assert resp.status_code == 200
    assert '<meta name="robots" content="noindex">' in resp.get_data(as_text=True)


def test_the_old_address_is_gone(app):
    resp = _req(_client(app), 'GET', '/initiatiefnemer')
    assert resp.status_code == 404 and 'Location' not in resp.headers
