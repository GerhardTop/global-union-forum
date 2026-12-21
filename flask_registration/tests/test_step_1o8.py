"""
Step 1o8 (9 December 2026).

A: one space above the page title, from one rule in kit.css (--gu-title-top),
   never inline; the back link stands in that space.
B: English dates, times and numbers in the British form ("Friday 15 January")
   via the format locale en_GB of the register; the site language stays "en".
C: French "d'" before a vowel and "de" otherwise, before a name (i18n.fr_of).
D: reset-for-test and seed-test-issues: tests/test_reset_for_test.py.

Shared conftest app; every test makes its own data with unique texts.
"""
import html
import os
import re
from datetime import date, datetime

import pytest
from babel.messages.pofile import read_po

from app import db as _db, events, i18n
from tests.test_delete_issue import _clean_session  # noqa: F401  (autouse fixture)
from tests.test_events_1o5 import D1, D2, D3, _days
from tests.test_events_manage import _event, _uid
from tests.test_issue_polish import _client, _issue, _req, make_user  # noqa: F401  (fixture)

ROOT = os.path.join(os.path.dirname(__file__), '..', 'app')
KIT = os.path.join(ROOT, 'static', 'css', 'kit.css')
# The wrappers of the pages whose title starts at the height of Denk mee.
WRAPPERS = ('gu-forum', 'gu-profile', 'gu-admin', 'gu-mod', 'gu-notif', 'gu-manifest', 'gu-about', 'gu-landen')


@pytest.fixture
def on(app, monkeypatch):
    monkeypatch.setitem(app.config, 'EVENTS', True)


def _get(client, path):
    resp = _req(client, 'GET', path)
    return resp.status_code, html.unescape(resp.get_data(as_text=True))


def _css():
    with open(KIT, encoding='utf-8') as f:
        return f.read()


# ── A. One space above the title ────────────────────────────────────────

def test_the_space_above_the_title_is_one_variable_in_kit_css():
    css = _css()
    # Defined once, with one value for a phone.
    assert len(re.findall(r'--gu-title-top:\s*\d+px', css)) == 2
    assert re.search(r':root\s*\{[^}]*--gu-title-top:\s*97px', css)
    assert re.search(r'@media \(max-width: 600px\)\s*\{\s*:root\s*\{\s*--gu-title-top:\s*81px', css)
    # One rule uses it: the wrappers get it as their space at the top.
    uses = re.findall(r'([^{}]+)\{[^}]*padding-block-start:\s*var\(--gu-title-top\)', css)
    assert len(uses) == 1
    for wrapper in ('gu-forum', 'gu-profile', 'gu-admin', 'gu-mod__wrap', 'gu-notif__wrap', 'gu-landen__head'):
        assert f'.{wrapper}' in uses[0]
    # The back link and the small line above the title stand in that space.
    assert re.search(r'\.gu-back\s*\{[^}]*margin-block:\s*calc\(-21px - var\(--gu-above-title-gap\)\)', css)


def test_no_title_and_no_page_wrapper_with_an_inline_style():
    bad = []
    for folder, _dirs, files in os.walk(os.path.join(ROOT, 'templates')):
        for name in files:
            if not name.endswith('.html'):
                continue
            path = os.path.join(folder, name)
            with open(path, encoding='utf-8') as f:
                text = f.read()
            if re.search(r'<h1\b[^>]*\sstyle=', text):
                bad.append(f'{name}: h1 with style')
            for tag in re.findall(r'<[a-z]+\b[^>]*\bclass="([^"]*)"[^>]*\sstyle="[^"]*"', text):
                if set(tag.split()) & set(WRAPPERS):
                    bad.append(f'{name}: {tag} with style')
    assert not bad, bad


def test_the_title_has_no_space_of_its_own_and_the_exceptions_stay():
    css = _css()
    assert re.search(r':where\(\.gu-forum, \.gu-profile[^)]*\) h1\s*\{\s*margin-block-start:\s*0', css)
    # The home page and the vertically centred pages are not in the rule.
    block = re.sub(r'/\*.*?\*/', '', css[css.index('/* ── Step 1o8 (A'):], flags=re.S)
    for exception in ('gu-hero', 'gu-auth', 'gu-login'):
        assert exception not in block


# ── B. British English dates ────────────────────────────────────────────

def test_english_formats_with_en_gb_and_the_site_stays_en(app):
    from flask_babel import format_date, get_locale
    assert i18n.format_locale('en') == 'en_GB' and i18n.format_locale('nl') == 'nl'
    assert i18n.normalize('en_GB') == 'en'
    with app.test_request_context(), i18n.force('en'):
        assert str(get_locale()) == 'en_GB' and i18n.current() == 'en'
        assert events.day_and_date(datetime(2027, 1, 15, 19)) == 'Friday 15 January'
        assert format_date(date(2026, 12, 8), 'long') == '8 December 2026'


def test_an_english_page_says_lang_en_and_writes_the_british_date(app):
    status, page = _get(app.test_client(), '/lang/en')
    status, page = _get(_client_visitor(app, 'en'), '/privacy')
    assert status == 200 and '<html lang="en"' in page
    assert 'Last updated: 21 December 2026' in page and 'December 8' not in page


def _client_visitor(app, lang):
    client = app.test_client()
    with client.session_transaction(base_url='https://localhost') as s:
        s['lang'] = lang
    return client


def test_the_state_of_an_event_in_british_english(app, make_user, on):
    event = _event(make_user(organise=True), name=f'Brits {_uid()}')
    _days(event, D1, D2, D3)
    with app.test_request_context(), i18n.force('en'):
        assert events.issue_state(event, datetime(2027, 1, 10, 12)) == 'Open from Friday 15 January at 19:00'
        assert events.issue_state(event, datetime(2027, 1, 16, 16)) == 'Open again on 30 January at 10:00'


# ── C. French "d'" before a vowel ───────────────────────────────────────

@pytest.mark.parametrize('name, out', [('Amsterdam', "d'Amsterdam"), ('Paris', 'de Paris'),
                                       ('Écosse', "d'Écosse"), ('Hambourg', 'de Hambourg'),
                                       ('île de Ré', "d'île de Ré"), ('Ouagadougou', "d'Ouagadougou"),
                                       ('« Vote »', 'de « Vote »')])
def test_fr_of(name, out):
    assert i18n.fr_of(name, 'fr') == out
    assert i18n.fr_of(name, 'nl') == name


def test_fr_of_keeps_markup(app):
    from markupsafe import Markup
    out = i18n.fr_of(Markup('<b>Anna</b>'), 'fr')
    assert isinstance(out, Markup) and out == Markup("d'<b>Anna</b>")


def test_a_french_page_says_heure_d_amsterdam(app, db, make_user):
    host = make_user()
    issue = _issue(db, host, f'Heure {_uid()}')
    issue.starts_at = datetime(2027, 1, 15, 18)
    db.session.commit()
    page = _get(_client(app, host, 'fr'), f'/vraagstuk/{issue.id}')[1]
    assert 'title="Heure d\'Amsterdam"' in page and 'Heure de ' not in page
    with app.test_request_context(), i18n.force('fr'):
        assert events.time_in(_event(host, name=f'Ev {_uid()}')) == "heure d'Amsterdam"


def test_no_french_de_before_a_name_placeholder():
    """Every msgid whose name goes through fr_of: the French text has no "de"
    or "d'" of its own before the placeholder."""
    with open(os.path.join(ROOT, 'translations', 'fr', 'LC_MESSAGES', 'messages.po'), 'rb') as f:
        catalog = read_po(f)
    for message in catalog:
        if not message.id or not message.string:
            continue
        strings = message.string if isinstance(message.string, tuple) else (message.string,)
        for text in strings:
            for name in ('city', 'sender', 'title', 'snap'):
                assert not re.search(r"\b(de|d')\s*%\(" + name + r'\)s', text), (message.id, text)
