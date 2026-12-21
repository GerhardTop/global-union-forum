"""The three Wikipolitics previews (design, considerations, example) are no
longer part of the site (decision B13, step 3): they are kept as designs in
docs/design/wikipolitics/, their routes give 404 and the wider CSP that
existed only for them is gone."""
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


@pytest.mark.parametrize('path', ['/wikipolitics/design', '/wikipolitics/overwegingen', '/wikipolitics/example'])
def test_routes_are_gone(client, path):
    assert client.get(path).status_code == 404


def test_kept_as_design():
    kept = {p.name for p in (ROOT / 'docs' / 'design' / 'wikipolitics').glob('*.html')}
    assert kept == {'wikipolitics-wireframes.html', 'wikipolitics-rationale.html', 'wikipolitics-homepage.html'}
    assert not (ROOT / 'app' / 'wikipolitics').exists()


def test_one_policy_for_the_whole_site():
    """No route widens the CSP of the site (no per-view talisman decorator)."""
    for path in (ROOT / 'app').rglob('*.py'):
        text = path.read_text(encoding='utf-8')
        assert 'content_security_policy=' not in text or path.name == '__init__.py', path
        assert "'unsafe-eval'" not in text, path
