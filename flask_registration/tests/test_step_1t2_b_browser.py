"""Step 1t2, part B, in a real browser (Playwright for Node, the demo server
of tests/browser/, the answers of the live question stubbed, the clock of the
page faked): new contributions come in place without moving anything, a
reply under its reaction, agree updated, a hidden contribution gone, the
scroll position kept, one sentence for screen readers; every 5 seconds while
active, every 30 when idle, nothing while the tab is hidden and at once on
coming back. Skipped without node and the playwright package, like
tests/test_mobile_overflow.py.
"""
import json
import os
import subprocess

from tests.test_mobile_overflow import HERE, demo_server  # noqa: F401  (fixture)


def test_the_discussion_refreshes_in_the_browser(demo_server):  # noqa: F811
    base, node_path = demo_server
    run = subprocess.run(['node', os.path.join(HERE, 'browser', 'live_discussion.js'), base],
                         env={**os.environ, 'NODE_PATH': node_path}, capture_output=True, text=True, timeout=180)
    assert run.returncode == 0, run.stderr
    out = json.loads(run.stdout)
    assert out['live']
    assert (out['before5'], out['after5']) == (0, 1)

    applied, built = out['applied'], out['built']
    assert built['removed'] and built['counted']
    # Nothing that was there moved: the old order minus the hidden one, plus the new ones in place.
    old = [i for i in applied['order'] if i not in ('node-900001', 'node-900002')]
    assert applied['removedGone'] and built['removed'] not in applied['order']
    assert applied['tops'][-1] == 'node-900001'
    assert applied['replyUnderFirst']
    assert applied['count'] == '42'
    assert abs(applied['shift']) <= 1
    assert applied['announce'] == '2 nieuwe reacties'
    # The same order as before, only without the hidden one (and the replies under it).
    assert old == [i for i in built['order'] if i in old]
    assert len(old) < len(built['order'])

    assert out['hidden'] == 0
    assert out['back'] == 1
    assert (out['idle25'], out['idle31']) == (0, 1)
    assert out['active'] == 1
