"""No horizontal overflow at 320px on the nine pages of the step 7 set (home,
forum, a conversation, an issue with its cockpit, a proposal, profile,
moderator overview, manifest, country list) and the chart page of a background figure, in every enabled language (long German compounds, longer Spanish and French phrases). And the language choice with every language of the register switched on, at 320 and 1280 pixels.
And a word of 120 letters and a link without spaces in everything users write (/_long in
tests/browser/serve_demo.py): they break and stay inside their column, in every enabled language.

A real browser lays the pages out: Playwright for Node, against the app on
its own SQLite database with the demo content (tests/browser/). The check:
documentElement.scrollWidth <= 320 with the overflow-x: clip on html and body
lifted (with the clip the overflow is cut off, not gone; it was how home and
profile were 346 and 386 px wide unnoticed).

Skipped when node or the playwright package is not available: run npm ci in
tests/browser (the version is pinned in its package.json), or set
PLAYWRIGHT_NODE_PATH to a node_modules folder that holds playwright. With
GUF_REQUIRE_BROWSER=1 (the tests workflow on GitHub) that is a failure instead.
"""
import glob
import json
import os
import shutil
import socket
import subprocess
import sys
import time
import urllib.request

import pytest

import config

HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT = os.path.dirname(HERE)
# '/_chart' redirects to the chart page of the demo chart (tests/browser/serve_demo.py).
PAGES = ['/', '/forum', '/forum/1', '/vraagstuk/1', '/vraagstuk/1/voorstel/1', '/profile', '/moderator',
         '/manifest', '/manifest/landen', '/_chart', '/_chart?weergave=tabel']


def _playwright_node_path():
    # First the pinned version in tests/browser (npm ci there), then an
    # explicit folder, then an npx cache.
    candidates = [os.path.join(HERE, 'browser', 'node_modules'), os.environ.get('PLAYWRIGHT_NODE_PATH', '')]
    candidates += sorted(glob.glob(os.path.expanduser('~/.npm/_npx/*/node_modules')))
    return next((c for c in candidates if c and os.path.isdir(os.path.join(c, 'playwright'))), None)


def _free_port():
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0))
        return s.getsockname()[1]


def _wait_for(base, token, proc):
    """Whether our own server (it answers /_ready with its database file)
    answers within a minute; False when it stopped (its port was taken)."""
    for _ in range(120):
        if proc.poll() is not None:
            return False
        try:
            with urllib.request.urlopen(base + '/_ready', timeout=2) as resp:
                if resp.read().decode() == token:
                    return True
        except OSError:
            pass
        time.sleep(0.5)
    return False


@pytest.fixture(scope='module')
def demo_server(tmp_path_factory):
    yield from start_demo_server(tmp_path_factory)


def start_demo_server(tmp_path_factory, extra_env=None):
    """The demo server of tests/browser/serve_demo.py for one test module, with extra_env on top
    of the environment (tests/test_explainer_browser.py turns the explainer video on)."""
    node_path = _playwright_node_path()
    if shutil.which('node') is None or node_path is None:
        # On GitHub (tests.yml sets GUF_REQUIRE_BROWSER=1) the browser checks
        # must run: a missing node or playwright is an error there, not a skip.
        if os.environ.get('GUF_REQUIRE_BROWSER') == '1':
            pytest.fail('node with the playwright package is not available (GUF_REQUIRE_BROWSER=1)')
        pytest.skip('node with the playwright package is not available')
    # Every pytest-xdist worker starts its own server on its own free port. The
    # port is free when chosen but taken only after the demo seed, so another
    # worker could take it first: then this server stops and a new port is tried.
    proc, base = None, None
    for _attempt in range(3):
        port = _free_port()
        db_file = tmp_path_factory.mktemp('overflow') / 'demo.sqlite3'
        proc = subprocess.Popen([sys.executable, os.path.join(HERE, 'browser', 'serve_demo.py'), str(db_file),
                                 str(port)], cwd=PROJECT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                env={**os.environ, **(extra_env or {})})
        base = f'http://127.0.0.1:{port}'
        if _wait_for(base, str(db_file), proc):
            break
        proc.terminate()
        proc.wait(timeout=10)
    else:
        pytest.fail('the demo server did not start')
    try:
        yield base, node_path
    finally:
        proc.terminate()
        proc.wait(timeout=10)


@pytest.mark.parametrize('lang', config.ENABLED_LANGUAGES)
def test_no_horizontal_overflow_at_320px(demo_server, lang):
    base, node_path = demo_server
    run = subprocess.run(['node', os.path.join(HERE, 'browser', 'overflow.js'), base, lang, *PAGES],
                         env={**os.environ, 'NODE_PATH': node_path}, capture_output=True, text=True, timeout=300)
    assert run.returncode == 0, run.stderr
    result = json.loads(run.stdout)
    assert {path: r['status'] for path, r in result.items()} == {path: 200 for path in PAGES}
    too_wide = {path: r for path, r in result.items() if r['html'] > 320 or r['body'] > 320}
    assert too_wide == {}


# ── The language choice with every language of the register (step T0) ────

@pytest.fixture(scope='module')
def all_languages_server(tmp_path_factory):
    yield from start_demo_server(tmp_path_factory, {'GUF_ALL_LANGUAGES': '1'})


def test_the_language_choice_with_every_language_fits(all_languages_server):
    """With the ten languages of the register switched on: header (the dropdown at 1280,
    the menu at 320), footer and profile list them all, and none sticks out."""
    import config
    base, node_path = all_languages_server
    run = subprocess.run(['node', os.path.join(HERE, 'browser', 'lang_switch.js'), base],
                         env={**os.environ, 'NODE_PATH': node_path}, capture_output=True, text=True, timeout=300)
    assert run.returncode == 0, run.stderr
    result = json.loads(run.stdout)
    count = len(config.LANGUAGES)
    for width, row in result.items():
        assert row['html'] <= int(width) and row['profileHtml'] <= int(width), (width, row)
        assert (row['menuItems'], row['footerItems'], row['profileItems']) == (count, count, count), (width, row)
        assert (row['menuOutside'], row['footerOutside'], row['profileOutside']) == (0, 0, 0), (width, row)


@pytest.mark.parametrize('lang', config.ENABLED_LANGUAGES)
def test_a_long_word_or_link_breaks_at_320px(demo_server, lang):
    """A word of 120 letters and a link without spaces (tests/browser/serve_demo.py,
    /_long) in a title, an introduction, a fact, a contribution, a proposal, a
    reaction, a conversation and an event: they break and stay inside their
    column (kit.css, the rule for text that users write), in every enabled language."""
    base, node_path = demo_server
    with urllib.request.urlopen(base + '/_long', timeout=60) as resp:
        paths = json.loads(resp.read())
    run = subprocess.run(['node', os.path.join(HERE, 'browser', 'long_word.js'), base, lang, '320', *paths],
                         env={**os.environ, 'NODE_PATH': node_path}, capture_output=True, text=True, timeout=300)
    assert run.returncode == 0, run.stderr
    result = json.loads(run.stdout)
    assert {path: r['status'] for path, r in result.items()} == {path: 200 for path in paths}
    wrong = {path: r for path, r in result.items() if r['html'] > 320 or r['wide']}
    assert wrong == {}
