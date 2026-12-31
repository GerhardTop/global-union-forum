"""The scorecard on /manifest and the country overview in a real browser, in
every enabled language from 320 to 1280 pixels: no horizontal overflow, no
word of a heading broken off, the heading of the surcharge visible, the table
or the cards (never both) and the new columns sort both ways
(tests/browser/scorecard.js)."""
import json
import os
import subprocess

import pytest

import config
from tests.test_mobile_overflow import start_demo_server

HERE = os.path.dirname(os.path.abspath(__file__))


@pytest.fixture(scope='module')
def demo_server(tmp_path_factory):
    yield from start_demo_server(tmp_path_factory)


@pytest.mark.parametrize('lang', config.ENABLED_LANGUAGES)
def test_scorecard_and_country_overview(demo_server, lang):
    base, node_path = demo_server
    run = subprocess.run(['node', os.path.join(HERE, 'browser', 'scorecard.js'), base, lang],
                         env={**os.environ, 'NODE_PATH': node_path}, capture_output=True, text=True, timeout=240)
    assert run.returncode == 0, run.stderr
    out = json.loads(run.stdout)
    assert out['problems'] == {}
    for key, (up, down) in out['sort'].items():
        assert len(up) == 183 and up == sorted(up) and up[0] != up[-1], key
        assert down == sorted(down, reverse=True), key
