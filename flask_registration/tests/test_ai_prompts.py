"""The register of prompts (app/ai_prompts.py) and the page /ai: what is sent
is what is shown, every change has a date, and no call to the AI is missing."""
import ast
import html
import json
import os
import re
from datetime import date
from pathlib import Path

import pytest

from app import ai_prompts, tenants
from scripts import ai_prompt_history
from tests import ai_prompt_scenarios as scenarios
from tests.test_themes import GU, WP, _client, _get

APP = Path(__file__).resolve().parent.parent / 'app'


def _sent():
    with open(scenarios.SENT, encoding='utf-8') as f:
        return json.load(f)


def _pattern(text):
    """A registered text as a pattern: anything where the app fills something in."""
    return re.sub(r'\\\{\w+\\\}', '(?s:.*)', re.escape(text))


def test_what_goes_to_the_ai_is_as_before(app, wikipolitics, monkeypatch):
    now = scenarios.everything(monkeypatch)
    if os.environ.get('GUF_RECORD_PROMPTS'):
        with open(scenarios.SENT, 'w', encoding='utf-8') as f:
            json.dump(now, f, ensure_ascii=False, indent=1, sort_keys=True)
            f.write('\n')
    assert now == _sent()


def test_every_prompt_has_its_current_text_in_the_history(app, wikipolitics):
    rows = ai_prompts.history()
    for key, text in ai_prompt_history.current(app).items():
        assert key in rows and rows[key][-1].text == text, (
            f'{key} changed: run scripts/ai_prompt_history.py, it adds the new version with its date')
    for key, versions in rows.items():
        dates = [v.date for v in versions]
        assert dates == sorted(dates) and dates[-1] <= date.today(), key


def test_a_change_adds_a_version_and_keeps_the_old_one(app, wikipolitics, monkeypatch, tmp_path):
    from app import quality
    copy = tmp_path / 'history.json'
    copy.write_text(ai_prompts.HISTORY.read_text(encoding='utf-8'), encoding='utf-8')
    monkeypatch.setattr(ai_prompts, 'HISTORY', copy)
    old = quality._JUDGE_SYSTEM
    before = [v.text for v in ai_prompts.history()['judge']]
    assert before[-1] == old
    monkeypatch.setattr(quality, '_JUDGE_SYSTEM', old + '\nA new rule.')
    try:
        assert ai_prompt_history.add(app, date(2027, 1, 5)) == ['judge']
        assert [v.text for v in ai_prompts.history()['judge']] == [*before, old + '\nA new rule.']
        page = html.unescape(_get(_client(app, base=GU), '/ai', base=GU))
        assert 'Eerdere versie van 8 december 2026' in page and 'A new rule.' in page
        assert page.index('A new rule.') < page.index('Eerdere versie van')
        assert 'Laatst gewijzigd: 5 januari 2027' in page
    finally:
        ai_prompts.history.cache_clear()


def _callers():
    """(module, function) of every call to the AI in app/: ai_usage.create, _ask, or messages.create itself."""
    found = set()
    for path in APP.rglob('*.py'):
        for top in ast.parse(path.read_text(encoding='utf-8')).body:
            for node in ast.walk(top):
                if not isinstance(node, ast.FunctionDef):
                    continue
                for call in (n for n in ast.walk(node) if isinstance(n, ast.Call)):
                    name = ast.unparse(call.func)
                    if name in ('ai_usage.create', '_ask') or re.search(r'\bmessages\.(create|stream|parse)$', name):
                        found.add((path.relative_to(APP).with_suffix('').as_posix().replace('/', '.'), node.name))
    return found


def test_every_call_to_the_ai_is_in_the_register():
    # ai_usage.create is the one place that calls the client.
    assert _callers() - {('ai_usage', 'create')} == ai_prompts.CALLERS


def test_every_sent_instruction_is_in_the_register(app, wikipolitics):
    """Each system prompt that was sent is made of registered texts only."""
    current = ai_prompt_history.current(app)
    for slug, messages in _sent().items():
        with tenants.activate(slug):
            texts = [_pattern(tenants.named(text).strip()) for text in current.values()]
        whole = re.compile(r'\s*(?:(?:' + '|'.join(texts) + r')\s*)+')
        for name, message in messages.items():
            if isinstance(message, dict):
                assert whole.fullmatch(message['system']), (slug, name)


@pytest.mark.parametrize('base', [GU, WP])
def test_the_page_shows_the_prompts_of_the_brand(app, wikipolitics, base):
    page = _get(_client(app, base=base), '/ai', base=base)
    shown = [html.unescape(text) for text in re.findall(r'<pre[^>]*>(.*?)</pre>', page, re.S)]
    with tenants.activate('wp' if base == WP else 'gu'), app.test_request_context():
        expected = [text for task in ai_prompts.page() for part in task['parts']
                    for text in (part['text'], *(version.text for version in part['earlier']))]
        site = tenants.setting('SITE_NAME')
    assert shown == expected and len(shown) > 10
    assert f'Op {site} leest AI mee.' in page and not re.search(r'\{(site|proposal|Proposal|discussion)\w*\}', ''.join(shown))
    assert page.count('<h1') == 1 and 'href="/spelregels"' in page
    other = 'Wikipolitics' if base == GU else 'Global Union'
    assert other not in page


def test_the_page_of_a_neutral_brand(app, two_brands):
    base = f'https://{two_brands.primary_domain}'
    response = app.test_client().get('/ai', base_url=base)
    page = response.get_data(as_text=True)
    assert response.status_code == 200 and 'Global Union' not in page and 'Wikipolitics' not in page


def test_a_task_that_is_off_is_not_there(app, monkeypatch):
    for on in (True, False):
        monkeypatch.setitem(app.config, 'BACKGROUND_FIGURES', on)
        page = _get(_client(app, base=GU), '/ai', base=GU)
        assert ('id="opdracht-figures_terms"' in page) is on and ('De AI kiest grafieken' in page) is on


def test_the_links_to_the_page(app, wikipolitics):
    for path in ('/about', '/spelregels', '/faq'):
        assert 'href="/ai"' in _get(_client(app), path), path
    assert _get(_client(app), '/faq').count('href="/ai"') == 2
    assert "url_for('main.ai')" in (APP / 'templates/forum/quality.html').read_text(encoding='utf-8')
