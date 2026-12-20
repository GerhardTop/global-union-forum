"""Inter in a real browser (Playwright for Node, the demo server of
tests/browser/): the page loads the font files from /static/fonts, never from
Google Fonts, and sets text with accents (fr, de) in Inter, not in a system
font. Skipped without node and the playwright package, like
tests/test_mobile_overflow.py.
"""
import json
import os
import subprocess

from tests.test_mobile_overflow import HERE, demo_server  # noqa: F401  (fixture)


def test_inter_loads_from_the_site(demo_server):  # noqa: F811
    base, node_path = demo_server
    run = subprocess.run(['node', os.path.join(HERE, 'browser', 'fonts.js'), base],
                         env={**os.environ, 'NODE_PATH': node_path}, capture_output=True, text=True, timeout=300)
    assert run.returncode == 0, run.stderr
    out = json.loads(run.stdout)
    assert out['google'] == []
    assert out['fontFiles'] and all(p.startswith('/static/fonts/inter-') for p in out['fontFiles'])
    assert out['fontFiles'] == ['/static/fonts/inter-latin-ext.woff2', '/static/fonts/inter-latin.woff2']
    for lang in ('fr', 'de'):
        assert out[lang]['loaded'] >= 1 and out[lang]['used'] == 2 and out[lang]['check'], out[lang]
        assert out[lang]['family'].startswith(('Inter', '"Inter"', "'Inter'")), out[lang]
