"""Multi-tenant step 1, part B: the brand is known everywhere.

With MULTITENANT off the brand is always gu. With it on, a request gets its
brand from its domain (app/tenants.py, HostCheck) and code outside a request
from tenants.activate; without a brand tenants.current() raises, never a
silent gu. Settings, the AI and metric rows, the memory of the process and
the error mail follow the brand.
"""
from types import MappingProxyType

import pytest

from app import tenants


@pytest.fixture
def two_brands(app, monkeypatch):
    """gu as in the code plus a brand test2 with its own settings."""
    gu = tenants.get('gu')
    test2 = tenants.Tenant(slug='test2', primary_domain='test2.example',
                           database_env='TEST2_DATABASE_URL', secret_env='TEST2_SECRET_KEY',
                           settings=MappingProxyType({'EVENTS': False, 'NEW_MARKERS': True,
                                                      'ENABLED_LANGUAGES': ('en',),
                                                      'AI_MONTHLY_TOKEN_LIMIT': 123}))
    tenants.set_source(lambda: (gu, test2))
    monkeypatch.setenv('TEST2_SECRET_KEY', 'test2-secret-do-not-use-in-prod')
    monkeypatch.setitem(app.config, 'MULTITENANT', True)
    yield test2
    tenants.set_source(None)


# ── current() ───────────────────────────────────────────────────────────────

def test_without_multitenant_the_brand_is_always_gu(app):
    with app.app_context():
        assert tenants.current().slug == 'gu'
        assert tenants.slug() == 'gu'


def test_with_multitenant_and_no_brand_an_error_never_gu(app, two_brands):
    with app.app_context():
        with pytest.raises(tenants.NoTenant):
            tenants.current()
        with tenants.activate('test2'):
            assert tenants.slug() == 'test2'
        with pytest.raises(tenants.NoTenant):
            tenants.slug()


def test_activate_refuses_an_unknown_brand(app, two_brands):
    with app.app_context():
        with pytest.raises(tenants.NoTenant):
            with tenants.activate('nope'):
                pass


def test_a_request_gets_the_brand_of_its_domain(app, two_brands):
    from werkzeug.test import create_environ
    seen = []

    def inner(environ, start_response):
        seen.append(environ.get(tenants.ENVIRON_KEY))
        start_response('200 OK', [('Content-Type', 'text/plain')])
        return [b'ok']

    check = tenants.HostCheck(inner, production=True)
    for host in ('test2.example', 'globalunionforum.org'):
        list(check(create_environ('/', base_url=f'https://{host}'), lambda *a: None))
    assert seen == ['test2', 'gu']
    with app.test_request_context('/', environ_overrides={tenants.ENVIRON_KEY: 'test2'}):
        assert tenants.slug() == 'test2'
        # A request's own brand wins over an activated one.
        with tenants.activate('gu'):
            assert tenants.slug() == 'test2'


# ── settings ────────────────────────────────────────────────────────────────

def test_a_setting_comes_from_the_configuration_by_default(app):
    with app.app_context():
        for name in ('EVENTS', 'BACKGROUND_FIGURES', 'EXPLAINER_VIDEO', 'AI_MONTHLY_TOKEN_LIMIT'):
            assert tenants.setting(name) == app.config.get(name)


def test_a_brand_overrides_a_setting(app, two_brands):
    from app import events, i18n, new_markers
    with app.app_context():
        with tenants.activate('test2'):
            assert tenants.setting('EVENTS') is False
            assert events.enabled() is False
            assert new_markers.enabled() is True
            assert [lang['code'] for lang in i18n.enabled_languages()] == ['en']
            assert not i18n.is_enabled('nl')
            assert tenants.setting('AI_MONTHLY_TOKEN_LIMIT') == 123
            # Not set by the brand: the configuration.
            assert tenants.setting('EXPLAINER_VIDEO') == app.config.get('EXPLAINER_VIDEO')
        with tenants.activate('gu'):
            assert tenants.setting('EVENTS') == app.config.get('EVENTS')
            assert i18n.is_enabled('nl')


def test_only_known_settings(app):
    with app.app_context():
        with pytest.raises(KeyError):
            tenants.setting('SECRET_KEY')


def test_gu_shows_demo_content():
    assert tenants.get('gu').settings.get('DEMO_CONTENT') is True


# ── the AI and the metrics follow the brand ─────────────────────────────────

def test_ai_rows_and_metrics_carry_the_brand(app, db, two_brands):
    from types import SimpleNamespace
    from app import ai_usage, metrics
    response = SimpleNamespace(usage=SimpleNamespace(input_tokens=7, output_tokens=3))
    with app.app_context():
        with tenants.activate('gu'):
            before_gu = ai_usage.tokens_this_month()
        with tenants.activate('test2'):
            before_t2 = ai_usage.tokens_this_month()
            ai_usage.record('test-brand', 'model', response)
            assert ai_usage.tokens_this_month() == before_t2 + 10
            month = metrics.current_month()
            metrics._pending.setdefault('test2', {})[month] = 0
            metrics._pending['test2'][month] += 2
            assert metrics.pending(month) == 2
        with tenants.activate('gu'):
            assert ai_usage.tokens_this_month() == before_gu
            assert metrics.pending(month) == metrics._pending.get('gu', {}).get(month, 0)
        metrics._pending.pop('test2', None)
        db.session.execute(db.text("DELETE FROM ai_usage WHERE purpose = 'test-brand'"))
        db.session.commit()


def test_page_views_are_written_per_brand(app, db, two_brands):
    from app import metrics
    with app.app_context():
        month = metrics.current_month()
        gu_before = metrics.stored([month], tenant='gu').get(month, {}).get('page_views', 0)
        with tenants.activate('test2'):
            metrics._pending['test2'] = {month: 5}
            before = metrics.stored([month]).get(month, {}).get('page_views', 0)
            assert metrics.flush() == 5
            assert metrics.stored([month])[month]['page_views'] == before + 5
            assert 'test2' not in metrics._pending
        assert metrics.stored([month], tenant='gu').get(month, {}).get('page_views', 0) == gu_before
        t = metrics._table()
        db.session.execute(t.delete().where(t.c.tenant == 'test2'))
        db.session.commit()


# ── memory of the process per brand ─────────────────────────────────────────

def test_memory_of_the_process_is_per_brand(app, two_brands):
    from app import content_jobs, new_markers
    with app.app_context():
        with tenants.activate('test2'):
            content_jobs._STATS['failed'] = 41
            new_markers._SINCE['value'] = 'test2-since'
        with tenants.activate('gu'):
            assert content_jobs._STATS['failed'] != 41
            assert new_markers._SINCE.get('value') != 'test2-since'
        with tenants.activate('test2'):
            assert content_jobs.stats()['failed'] == 41
            content_jobs._STATS['failed'] = 0
            new_markers._SINCE.clear()


def test_per_tenant_starts_from_its_initial_value(app, two_brands):
    store = tenants.PerTenant({'n': 0})
    with app.app_context():
        with tenants.activate('test2'):
            store['n'] += 1
            assert dict(store) == {'n': 1}
        with tenants.activate('gu'):
            assert dict(store) == {'n': 0}
            assert len(store) == 1 and list(store) == ['n']


# ── the error mail ──────────────────────────────────────────────────────────

def test_the_error_mail_names_the_brand_and_is_deduplicated_per_brand(app, two_brands, monkeypatch):
    import app as app_module
    from app import mail as app_mail
    sent = []
    monkeypatch.setattr(app_mail, 'send_error_email', lambda exc, task=None: sent.append(
        (tenants.slug(), dict(app_mail._error_details(exc, task)))) or True)
    app_module._error_mail_last_sent.clear()
    try:
        with app.app_context():
            with tenants.activate('gu'):
                assert app_mail.report_error(ValueError('x'), task='t') is True
                assert app_mail.report_error(ValueError('x'), task='t') is False
            with tenants.activate('test2'):
                assert app_mail.report_error(ValueError('x'), task='t') is True
                assert app_mail.report_error(ValueError('x'), task='t') is False
    finally:
        app_module._error_mail_last_sent.clear()
    assert [brand for brand, _ in sent] == ['gu', 'test2']
    assert [rows['Brand'] for _, rows in sent] == ['gu', 'test2']
