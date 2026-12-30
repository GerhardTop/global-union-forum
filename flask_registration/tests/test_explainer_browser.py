"""The subtitle of the explainer video under the video, in a real browser (30 December 2026,
docs/uitlegvideo.md). Playwright for Node on the demo server of tests/browser/ with the explainer
video on; tests/browser/explainer_cue.js does the clicks. Skipped without node and the playwright
package, like tests/test_mobile_overflow.py (on GitHub it must run).
"""
import json
import os
import subprocess

import pytest

from tests.test_mobile_overflow import HERE, start_demo_server


@pytest.fixture(scope='module')
def explainer_server(tmp_path_factory):
    yield from start_demo_server(tmp_path_factory, {'EXPLAINER_VIDEO': '1'})


def test_the_subtitle_under_the_video_follows_the_player(explainer_server):
    base, node_path = explainer_server
    run = subprocess.run(['node', os.path.join(HERE, 'browser', 'explainer_cue.js'), base],
                         env={**os.environ, 'NODE_PATH': node_path}, capture_output=True, text=True, timeout=300)
    assert run.returncode == 0, run.stderr
    out = json.loads(run.stdout)

    # On by default the first time the window opens.
    assert out['opened']['mode'] == 'showing' and not out['opened']['hidden']
    shown = out['shown']
    assert shown['text'] == 'De wereld verandert snel.' and shown['underVideo'] and shown['display'] == 'block'
    # Off through the player: the block is gone, no empty room.
    assert out['off']['mode'] == 'disabled' and out['off']['hidden'] and out['off']['display'] == 'none'
    # Closed and opened again: it stays off.
    assert out['reopened']['mode'] == 'disabled' and out['reopened']['hidden']
    # On again: the sentence is back, at the same height.
    assert out['on']['text'] == shown['text'] and not out['on']['hidden'] and out['on']['height'] == shown['height']
    # The small button opens and closes the written-out text; closing the window folds it.
    assert out['textOpen'] == {'expanded': 'true', 'hidden': False}
    assert out['textClosed'] == {'expanded': 'false', 'hidden': True}
    assert out['textAfterReopen'] == {'expanded': 'false', 'hidden': True}
    # The top row stays at the top over the written-out text: the cross can be seen and clicked
    # with the window scrolled to the bottom, on a computer and on a phone upright and on its side.
    for at in out['sticky']:
        assert at == {'scrolled': True, 'firstFree': True, 'rowAtTop': True, 'closeOnTop': True,
                      'bandIsRow': True, 'closeInView': True, 'closed': True}, at
    pip = out['pip']
    # (a) Back inline at the first try: one try, and it plays on.
    assert pip['atOnce'] == {'fullscreenClass': True, 'asked': 1, 'mode': 'inline', 'plays': 1,
                             'paused': False, 'after': False}
    # (b) The first two tries ignored: the third works and the video plays on.
    assert pip['third'] == {'fullscreenClass': True, 'asked': 3, 'mode': 'inline', 'plays': 1,
                            'paused': False, 'after': False}
    # (c) Never works: exactly five tries, and after that nothing.
    assert pip['never']['asked'] == 5 and pip['never']['mode'] == 'picture-in-picture'
    assert pip['neverLater']['asked'] == 5 and pip['never']['plays'] == 0
    # (d) The window closed during the tries: they go on until it is back, and the video stays still.
    assert pip['closed'] == {'fullscreenClass': True, 'asked': 3, 'mode': 'inline', 'plays': 0,
                             'paused': True, 'after': False}
