"""FINAL_VOTE_PHASE in a real browser: the phase bar with six phases in every
language at 320, 375, 768 and 1280 pixels, the planning that follows the
checkbox, adjusting the summary proposal, the final vote and the confirmation
of an event. Skipped without node and playwright, like tests/test_mobile_overflow.py."""
import json
import os
import subprocess

import pytest

import config

from tests.test_mobile_overflow import HERE, start_demo_server


@pytest.fixture(scope='module')
def final_server(tmp_path_factory):
    yield from start_demo_server(tmp_path_factory, extra_env={
        'FINAL_VOTE_PHASE': '1', 'PROPOSAL_DIALOGUE': '1', 'EVENT_MANUAL_CLOSE': '1', 'EVENTS': '1'})


@pytest.mark.parametrize('width', [320, 375, 768, 1280])
def test_six_phases_the_planning_and_the_final_vote(final_server, width):
    base, node_path = final_server
    run = subprocess.run(['node', os.path.join(HERE, 'browser', 'final_vote.js'), base, str(width),
                          ','.join(config.ENABLED_LANGUAGES)],
                         env={**os.environ, 'NODE_PATH': node_path}, capture_output=True, text=True, timeout=300)
    assert run.returncode == 0, run.stderr
    out = json.loads(run.stdout)
    assert len(out['bars']) == 3 * len(config.ENABLED_LANGUAGES)
    wrong = {k: b for k, b in out['bars'].items() if b['steps'] != 6 or b['cut'] or b['clash']}
    assert wrong == {}
    assert {k: w for k, w in out['overflow'].items() if w > width} == {}
    assert out['without'] == ['Voorstellen maken', 'Voorstellen aanpassen', 'Stemmen voorstellen', 'Stemmen sluit']
    assert out['with'] == ['Voorstellen maken', 'Voorstellen aanpassen', 'Stemmen voorstellen', 'Samenvattend voorstel',
                           'Eindstemming', 'Eindstemming sluit'] and out['labelled']
    assert out['summary'] == {'adjust': True, 'vote': 0, 'form': True}
    assert out['vote'] == {'adjust': 0, 'heading': 'Eindstemming'}
    assert '1 vraagstuk heeft geen samenvattend voorstel en gaat naar ‘Vervolg’.' in out['confirm']
