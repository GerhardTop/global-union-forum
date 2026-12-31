"""Multi-tenant step 3, part F: no new Global Union in shared code.

Everything of gu lives in app/templates/brands/gu/ and app/static/brands/gu/
(its pages and files) and in its settings. Outside them, the name and the
domain only appear where the list below says so, at most as often as now,
with the reason. A new one fails this test: put it in the brand's pages or
settings instead (CLAUDE.md, how to add a brand)."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
APP = ROOT / 'app'
PATTERN = re.compile(r'global\s*union|globalunionforum', re.I)
OWN = (APP / 'templates' / 'brands' / 'gu', APP / 'static' / 'brands' / 'gu', APP / 'translations')
TEXT = {'.py', '.html', '.js', '.css', '.json', '.svg', '.txt', '.vtt', '.webmanifest', '.cfg'}

# file: (at most this many, reason)
ALLOWED = {
    'app/tenants.py': (13, 'the settings of gu (its names, addresses and sender) in the register'),
    'app/faq.py': (8, 'the FAQ themes of gu (the platform and its manifesto), shown only with FAQ_THEMES gu'),
    'app/templates/brands/wp/about.html': (2, 'the other initiative of DemocracyXL, its name and address once each, on the page '
                                              'About of Wikipolitics (decision Gerhard, 30 December 2026)'),
    'app/routes/forum.py': (15, 'the demo content and demo accounts of gu, made only with DEMO_CONTENT'),
}


def _counts():
    counts = {}
    for path in APP.rglob('*'):
        if not path.is_file() or path.suffix not in TEXT or any(path.is_relative_to(own) for own in OWN):
            continue
        found = len(PATTERN.findall(path.read_text(encoding='utf-8', errors='replace')))
        if found:
            counts[str(path.relative_to(ROOT))] = found
    return counts


def test_no_new_global_union_in_shared_code():
    over = {name: n for name, n in _counts().items() if n > ALLOWED.get(name, (0, ''))[0]}
    assert not over, f'Global Union in shared code (put it in brands/gu or the settings of gu): {over}'


def test_the_list_is_not_larger_than_needed():
    """When a place is cleaned up, lower its number here (or remove it)."""
    counts = _counts()
    assert {name: counts.get(name, 0) for name in ALLOWED} == {name: n for name, (n, _r) in ALLOWED.items()}
