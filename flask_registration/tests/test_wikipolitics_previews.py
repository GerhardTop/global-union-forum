"""The three Wikipolitics previews (design, considerations, example) are no
longer part of the site (decision B13, step 3): their routes give 404 and the
wider CSP that existed only for them is gone. Since step 4 (part H)
docs/design/wikipolitics/ holds design 2 (the home and the page of an issue
in each phase, with screenshots at 1280 and 390) instead of them."""
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


@pytest.mark.parametrize('path', ['/wikipolitics/design', '/wikipolitics/overwegingen', '/wikipolitics/example'])
def test_routes_are_gone(client, path):
    assert client.get(path).status_code == 404


def test_design_2_is_kept():
    folder = ROOT / 'docs' / 'design' / 'wikipolitics'
    pages = ['homepage'] + [f'vraagstuk-fase{n}' for n in range(1, 6)]
    assert {p.name for p in folder.glob('*.html')} == {f'{name}.html' for name in pages} | {'over-ons.html'}
    assert {p.name for p in (folder / 'schermen').glob('*.png')} == {
        f'{name}-{width}.png' for name in pages for width in (1280, 390)}
    # The photo of the home is the one the site serves.
    assert '../../../app/static/brands/wp/assets/gesprek.jpg' in (folder / 'homepage.html').read_text(encoding='utf-8')
    assert not (ROOT / 'app' / 'wikipolitics').exists()


def test_one_policy_for_the_whole_site():
    """No route widens the CSP of the site (no per-view talisman decorator)."""
    for path in (ROOT / 'app').rglob('*.py'):
        text = path.read_text(encoding='utf-8')
        assert 'content_security_policy=' not in text or path.name == '__init__.py', path
        assert "'unsafe-eval'" not in text, path
