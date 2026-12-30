"""Multi-tenant step 3, part F: nothing of Global Union shows on another brand.

For the test brand test2: every public page (as a visitor and as a member)
and every kind of mail in every test2 language, and every AI prompt (also
sent through a fake client). None of them may name Global Union, its domain,
its slogan, its manifesto or its founder, use a GU file, the continent
colours or the GU blue. What may still appear is on ALLOWED below, with the
reason."""
import ast
import re
from pathlib import Path
from types import SimpleNamespace

import pytest

import config
import resend
from flask import g

from app import i18n, tenants

ROOT = Path(__file__).resolve().parent.parent
TEST2 = 'http://test2.example'

# What may not appear for another brand (case-insensitive).
FORBIDDEN = [
    'Global Union', 'globalunionforum', 'Freedom for all', 'manifest', 'Gerhard',
    '/static/brands/gu/',                                                    # the files of gu
    '#0077cc', '#ff8c42', '#ee1c25', '#ffd60a', '#00a551',                   # the continent colours
    '--gu-europe', '--gu-asia', '--gu-americas', '--gu-africa', '--gu-oceania',
    '#3ab0f0', '#1b74b8', '#1b5e9a', '#005ea3',                              # the GU blue
]

# Text that contains a forbidden word but is not of gu: (pattern, reason).
ALLOWED = [
    (r'<link rel="manifest" href="/site\.webmanifest">',
     'the web app manifest of the brand (a standard name for the browser), not the manifesto of gu'),
    (r'/static/brands/default/web-app-manifest-(192x192|512x512)\.png',
     'the icons of that web app manifest, under their standard names, in the neutral files'),
    (r'infraction manifeste',
     'French for "a clear violation" (the conduct rules in the FAQ), not the manifesto'),
]


def _findings(text, where):
    for pattern, _reason in ALLOWED:
        text = re.sub(pattern, '', text)
    lower = text.lower()
    found = []
    for word in FORBIDDEN:
        at = lower.find(word.lower())
        if at >= 0:
            found.append(f'{where}: {word!r} in ...{text[max(0, at - 60):at + 60]!r}...')
    return found


def _fresh_g():
    for key in list(vars(g)):
        g.pop(key, None)


@pytest.fixture()
def test2_world(app, two_brands, db):
    """In test2: a member with an issue, a proposal and a conversation."""
    from app import issues
    from app.models import IssueProposal
    from tests.conftest import remove_users
    from tests.test_tenant_isolation import _user
    with tenants.activate('test2'):
        user = _user(db)
        user.first_name = 'Ann'
        issue = issues.create({'title': 'Neutral issue', 'intro': 'An introduction.', 'kind': 'online',
                               'support_threshold': 2}, user, lang='en')
        db.session.flush()
        proposal = IssueProposal(issue_id=issue.id, statement='A neutral proposal', created_by_id=user.id, lang='en')
        db.session.add(proposal)
        db.session.commit()
        world = SimpleNamespace(user=user.id, issue=issue.id, proposal=proposal.id, thread=issue.thread_id)
    yield world
    with tenants.activate('test2'):
        db.session.rollback()
        remove_users([world.user])


def _public_paths(app, world):
    """Every GET page without arguments, and the pages of an issue, a proposal and a conversation.
    Not the routes another test adds to the shared app (endpoint test_..., such as a crash on purpose)."""
    skip = {'static', 'auth.auth_google', 'auth.auth_google_callback', 'auth.logout', 'intern.tick'}
    paths = set()
    for rule in app.url_map.iter_rules():
        if 'GET' in rule.methods and not rule.arguments and rule.endpoint not in skip \
                and not rule.endpoint.startswith(('admin.', 'moderator.', 'test_')):
            paths.add(rule.rule)
    paths |= {f'/vraagstuk/{world.issue}', f'/vraagstuk/{world.issue}?vergroot=voorstellen',
              f'/vraagstuk/{world.issue}?vergroot=feiten', f'/vraagstuk/{world.issue}/voorstel/{world.proposal}',
              f'/forum/{world.thread}'}
    return sorted(paths)


def test_no_page_of_test2_shows_global_union(app, test2_world):
    from tests.test_tenant_isolation import _login
    with tenants.activate('test2'):
        langs = i18n.enabled_codes()
    assert langs == list(config.ENABLED_LANGUAGES)
    found, checked = [], 0
    for who in ('visitor', 'member'):
        for lang in langs:
            client = _login(app, test2_world.user, TEST2) if who == 'member' else app.test_client()
            with client.session_transaction(base_url=TEST2, environ_overrides={tenants.ENVIRON_KEY: 'test2'}) as s:
                s['lang'] = lang
            for path in _public_paths(app, test2_world):
                _fresh_g()
                response = client.get(path, base_url=TEST2)
                if response.status_code != 200:
                    continue
                checked += 1
                found += _findings(response.get_data(as_text=True), f'{who} {lang} {path}')
    assert checked > 200
    assert not found, '\n'.join(found[:40])


@pytest.fixture()
def sent(monkeypatch):
    mails = []
    monkeypatch.setenv('RESEND_API_KEY', 'test-key')
    monkeypatch.setattr(resend.Emails, 'send', staticmethod(lambda params: mails.append(params) or {'id': 'x'}))
    return mails


def test_no_mail_of_test2_names_global_union(app, test2_world, sent, db, monkeypatch):
    from app import digest, mail
    from app.routes.auth import _send_reset_email
    from app.utils import _send_verify_email
    from app.models import User
    from tests.test_tenant_isolation import _login
    with tenants.activate('test2'):
        langs = i18n.enabled_codes()
    found = []
    for lang in langs:
        sent.clear()
        with tenants.activate('test2'), app.test_request_context('/', base_url=TEST2):
            user = db.session.get(User, test2_world.user)
            _send_verify_email(user, lang)
            _send_reset_email(user, 'https://test2.example/reset', lang)
            subject, html = digest._email([], lang)
            mail.send_email('a@example.org', subject, mail.with_home_footer(html, lang))
            from flask import render_template
            with i18n.force(lang):
                html = render_template('email/notification.html', lang=lang, text='Something new', url='https://x',
                                       note='A note', system=True, settings_url='https://x/settings')
            mail.send_email('a@example.org', 'x', mail.with_home_footer(html, lang))
        client = _login(app, test2_world.user, TEST2)
        # One invitation per language: with more languages than the limit of five an hour,
        # each language starts with empty counters.
        from app import limiter
        with tenants.activate('test2'):
            limiter.reset()
        for path, data in (('/uitnodiging', {'invite_email': 'friend@example.org', 'invite_message': 'Come',
                                             'lang': lang}),
                           ('/feedback', {'feedback_message': 'Fine'})):
            _fresh_g()
            assert client.post(path, base_url=TEST2, data=data).status_code in (302, 303), path
        assert len(sent) == 6, (lang, [m['subject'] for m in sent])
        for m in sent:
            found += _findings(f"{m['from']} {m['to']} {m['subject']} {m['html']}", f"mail {lang} {m['subject']}")
    # The error mail is central (decision E3): its sender is that of the first brand; it names test2.
    monkeypatch.setitem(app.config, 'ERROR_MAIL_TO', 'errors@example.org')
    sent.clear()
    with tenants.activate('test2'), app.test_request_context('/', base_url=TEST2):
        mail.send_error_email(ValueError('x'))
    (error,) = sent
    assert error['subject'] == 'Test Two: 500 error'
    found += _findings(f"{error['subject']} {error['html']}", 'error mail')
    assert not found, '\n'.join(found[:40])


def _prompt_constants():
    """Every module-level prompt of the app: the names ending in _SYSTEM (strings or dicts of strings)."""
    for path in sorted((ROOT / 'app').rglob('*.py')):
        tree = ast.parse(path.read_text(encoding='utf-8'))
        for node in tree.body:
            if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name) \
                    and re.search(r'_SYSTEM(_\w+)?$', node.targets[0].id) and node.targets[0].id.isupper():
                module = '.'.join(path.relative_to(ROOT).with_suffix('').parts)
                yield module, node.targets[0].id


def test_no_prompt_names_global_union(app, two_brands):
    import importlib
    names = list(_prompt_constants())
    assert len(names) >= 9
    found = []
    with tenants.activate('test2'), app.test_request_context('/', base_url=TEST2):
        for module, name in names:
            value = getattr(importlib.import_module(module), name)
            texts = value.values() if isinstance(value, dict) else [value]
            for text in texts:
                text = str(text)
                found += _findings(tenants.named(text), f'{module}.{name}')
                assert '{site' not in tenants.named(text)
    assert not found, '\n'.join(found)


def test_prompts_sent_for_test2_are_neutral(app, test2_world, db, monkeypatch):
    """Through a fake client: what the AI gets for test2."""
    import json
    from app import ai_usage, areas, quality
    from app.models import Issue
    systems = []

    def create(client, purpose, **kwargs):
        systems.append(kwargs['system'])
        text = json.dumps({'scope': 'world', 'region': None, 'country': None, 'place': None,
                           'conduct_verdict': 'none', 'conduct_rule': 'none', 'conduct_explanation': 'Fine.'})
        if purpose == ai_usage.TRANSLATION:
            text = 'Hallo'
        return SimpleNamespace(content=[SimpleNamespace(type='text', text=text)], stop_reason='end_turn')

    monkeypatch.setattr(ai_usage, 'create', create)
    client = SimpleNamespace()
    with tenants.activate('test2'), app.test_request_context('/', base_url=TEST2):
        areas.determine(db.session.get(Issue, test2_world.issue), client)
        try:
            quality.translate_text('Hello', 'de', client=client)
        except quality.TranslationRejected:
            pass
        quality.judge_item('issue', test2_world.issue, client=client)
    assert len(systems) == 3
    found = []
    for system in systems:
        found += _findings(system, 'prompt')
    assert any('Test Two' in s for s in systems)
    assert not found, '\n'.join(found)
