"""Step 4, part G: Wikipolitics ready to go live.

The settings that decide what testers see (STATUS stays voorbereiding,
wp's own monthly AI limit), and the runbook docs/wikipolitics-livegang.md:
the steps Gerhard follows, without secrets.
"""
import os
import re

from app import tenants

DOC = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'docs', 'wikipolitics-livegang.md')


def _doc():
    with open(DOC, encoding='utf-8') as f:
        return f.read()


def test_wp_stays_in_preparation_with_its_own_ai_limit():
    wp = tenants.get(tenants.WIKIPOLITICS)
    assert wp.settings['STATUS'] == tenants.STATUS_PREPARATION
    assert wp.settings['AI_MONTHLY_TOKEN_LIMIT'] == 3_000_000
    # gu keeps the limit from its environment.
    assert 'AI_MONTHLY_TOKEN_LIMIT' not in tenants.get(tenants.DEFAULT).settings


def test_the_ai_limit_of_wp_is_read_per_brand(app, wikipolitics, monkeypatch):
    from app import ai_usage
    monkeypatch.setitem(app.config, 'AI_MONTHLY_TOKEN_LIMIT', 123)
    with app.app_context(), tenants.activate(tenants.WIKIPOLITICS):
        assert ai_usage.limit() == 3_000_000
    with app.app_context(), tenants.activate(tenants.DEFAULT):
        assert ai_usage.limit() == 123


def test_the_runbook_names_every_step():
    doc = _doc()
    for needed in ('DATABASE_URL_WP', 'SECRET_KEY_WP', 'secrets.token_urlsafe', 'Frankfurt',
                   'Custom Domains', 'TransIP', 'X-GU-Origin-Verify', 'Full (strict)', 'Resend',
                   'MULTITENANT', 'migreren --alle', 'health/all',
                   'flask --app run rechten beheerder', '--tenant wp', 'robots.txt', '3 miljoen'):
        assert needed in doc, needed
    # Numbered steps, each with what Gerhard sees and how to go back.
    steps = re.split(r'\n## \d+\. ', doc)[1:]
    assert len(steps) >= 10
    for step in steps:
        assert '**Wat je ziet:**' in step or '- [ ]' in step, step[:40]
        assert '**Terug:**' in step or '- [ ]' in step, step[:40]


def test_the_runbook_holds_no_secrets():
    doc = _doc()
    # No database address with a password, no key-like strings.
    assert not re.search(r'postgres(ql)?://[^\s`]*:[^\s`]*@', doc)
    assert not re.search(r're_[A-Za-z0-9]{20,}|sk-ant-|[A-Za-z0-9_-]{40,}', doc)
    assert '@gmail' not in doc
