"""Drafts in the browser (sessions, decision Gerhard, 17 December 2026;
app/static/js/drafts.js) in a real browser (Playwright for Node, the demo
server of tests/browser/): text typed in the composer survives a reload, is
gone after posting, survives the session running out and is back after
signing in again, and is gone after signing out. Skipped without node and the
playwright package, like tests/test_mobile_overflow.py.
"""
import json
import os
import subprocess

from tests.test_mobile_overflow import HERE, demo_server  # noqa: F401  (fixture)


def test_drafts_are_kept_and_removed_in_the_browser(demo_server):  # noqa: F811
    base, node_path = demo_server
    run = subprocess.run(['node', os.path.join(HERE, 'browser', 'drafts.js'), base],
                         env={**os.environ, 'NODE_PATH': node_path}, capture_output=True, text=True, timeout=300)
    assert run.returncode == 0, run.stderr
    out = json.loads(run.stdout)
    assert out['afterReload'] == 'Concept een' and out['buttonOn']
    assert out['posted']
    assert out['afterPost'] == '' and out['keysAfterPost'] == []
    assert out['noExpiredMessage'] and out['keysWhenExpired'] == 1
    assert out['afterSignIn'] == 'Concept twee'
    assert out['keysAfterLogout'] == [] and out['afterLogout'] == ''
