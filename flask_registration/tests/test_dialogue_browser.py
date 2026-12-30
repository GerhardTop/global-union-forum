"""PROPOSAL_DIALOGUE and EVENT_MANUAL_CLOSE in a real browser (Playwright for
Node, the demo server of tests/browser/ with both switches on), at 320 and
1280 pixels wide: replying at levels 3 and 4 and the branch after it, a link
to a reaction under an earlier version (that version, and on the phone the tab
"Proposal"), two drafts on one page, collapsing, replying and posting with
the keyboard only, Manage open and closed and both confirmations, and nothing
wider than the screen. Skipped without node and playwright, like
tests/test_mobile_overflow.py.
"""
import json
import os
import subprocess
import urllib.request

import pytest

import config

from tests.test_mobile_overflow import HERE, start_demo_server


@pytest.fixture(scope='module')
def dialogue_server(tmp_path_factory):
    yield from start_demo_server(tmp_path_factory, extra_env={
        'PROPOSAL_DIALOGUE': '1', 'EVENT_MANUAL_CLOSE': '1', 'EVENTS': '1'})


@pytest.mark.parametrize('width', [320, 1280])
def test_dialogue_and_closing_in_the_browser(dialogue_server, width):
    base, node_path = dialogue_server
    run = subprocess.run(['node', os.path.join(HERE, 'browser', 'dialogue.js'), base, str(width)],
                         env={**os.environ, 'NODE_PATH': node_path}, capture_output=True, text=True, timeout=300)
    assert run.returncode == 0, run.stderr
    out = json.loads(run.stdout)
    for key in ('l3Reply', 'l4Reply'):
        assert out[key]['formOpen'] and out[key]['inField'] and out[key]['onSubmit'] and out[key]['shown'], out
    assert out['l3ReplyInBranch'], out
    assert out['l4ReplyBranchView'], out   # past level 4: the branch view
    assert out['moreLink'] == 1 and out['branchBack'] == 1 and '/voorstel/' in out['branchBackHref'], out
    assert out['collapsed'] == {'expanded': 'false', 'hidden': True}, out
    assert out['expanded'] == {'expanded': 'true', 'visible': True}, out
    old = out['oldVersion']
    assert old['open'] and old['visible'] and old['tab']['selected'] == 'true', out
    assert old['tab']['tabsShown'] == (width == 320), out
    assert out['drafts']['composer'] == f'Concept nieuw {width}', out
    assert out['drafts']['reply'] == f'Concept antwoord {width}' and out['drafts']['keys'] == 2, out
    assert out['afterCancel'] == {'composer': f'Concept nieuw {width}', 'reply': ''}, out
    assert out['composerSubmit'] and out['composerPosted'], out
    assert out['manageOpen'] == {'close': 1, 'next': 1}, out
    assert out['confirmVote'] == 1 and out['confirmPlain'], out
    assert out['manageClosed'] == {'reopen': 1, 'close': 0, 'share': 1}, out
    assert out['reopened'] == 1, out
    for name, measured in out['overflow'].items():
        assert measured['html'] <= width and not measured['wide'], (name, measured)


@pytest.mark.parametrize('lang', config.ENABLED_LANGUAGES)
def test_a_long_word_or_link_breaks_with_events_and_both_switches(dialogue_server, lang):
    """The check of tests/test_mobile_overflow.py with a word of 120 letters and a
    long link, here with EVENTS and both switches on: the event pages too."""
    base, node_path = dialogue_server
    with urllib.request.urlopen(base + '/_long', timeout=60) as resp:
        paths = json.loads(resp.read())
    assert any(p.startswith('/events/') for p in paths)   # the event pages are there
    run = subprocess.run(['node', os.path.join(HERE, 'browser', 'long_word.js'), base, lang, '320', *paths],
                         env={**os.environ, 'NODE_PATH': node_path}, capture_output=True, text=True, timeout=300)
    assert run.returncode == 0, run.stderr
    result = json.loads(run.stdout)
    assert {path: r['status'] for path, r in result.items()} == {path: 200 for path in paths}
    wrong = {path: r for path, r in result.items() if r['html'] > 320 or r['wide']}
    assert wrong == {}
