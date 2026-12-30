"""Multi-tenant step 3, part E: the texts, addresses and services of a brand.

Short texts name the platform with %(site)s (identical for gu); the FAQ
themes of gu only for gu; sender, reply-to, feedback, contact and privacy
addresses from the settings; the error mail stays central and names the
brand; the prompts name the brand; the system author per brand; Google per
brand; the languages per brand."""
from types import MappingProxyType

import pytest
import resend
from flask import g

import config

from app import tenants

GU, TEST2 = 'http://localhost', 'http://test2.example'


def _get(client, path, base=GU):
    for key in list(vars(g)):
        g.pop(key, None)
    return client.get(path, base_url=base)


@pytest.fixture()
def sent(monkeypatch):
    mails = []
    monkeypatch.setenv('RESEND_API_KEY', 'test-key')
    monkeypatch.setattr(resend.Emails, 'send', staticmethod(lambda params: mails.append(params) or {'id': 'x'}))
    return mails


def _settings(**extra):
    from tests.conftest import _test2_brand
    brand = _test2_brand()
    test2 = tenants.Tenant(slug=brand.slug, primary_domain=brand.primary_domain, other_domains=brand.other_domains,
                           database_env=brand.database_env, secret_env=brand.secret_env,
                           settings=MappingProxyType(dict(brand.settings, **extra)))
    tenants.set_source(lambda: (tenants._code_source()[0], test2))


# ── Mail ──────────────────────────────────────────────────────────────────

def test_sender_per_brand(app, two_brands, sent):
    from app.mail import send_email
    with tenants.activate('gu'), app.test_request_context('/'):
        send_email('a@example.org', 'x', '<p>x</p>')
    with tenants.activate('test2'), app.test_request_context('/'):
        send_email('a@example.org', 'x', '<p>x</p>')
    assert sent[0]['from'] == 'Global Union Forum <noreply@globalunionforum.org>' and 'reply_to' not in sent[0]
    assert sent[1]['from'] == 'noreply@test2.example'


def test_reply_to_from_the_settings(app, two_brands, sent):
    from app.mail import send_email
    _settings(MAIL_FROM='Test Two <hello@test2.example>', MAIL_REPLY_TO='team@test2.example')
    with tenants.activate('test2'), app.test_request_context('/'):
        send_email('a@example.org', 'x', '<p>x</p>')
    assert sent[0]['from'] == 'Test Two <hello@test2.example>' and sent[0]['reply_to'] == 'team@test2.example'


@pytest.mark.parametrize('brand, base, address, name', [
    ('gu', GU, 'feedback@globalunionforum.org', 'Global Union Forum'),
    ('test2', TEST2, 'feedback@test2.example', 'Test Two')])
def test_feedback_goes_to_the_brand(app, two_brands, sent, brand, base, address, name):
    from app import db
    from tests.conftest import remove_users
    from tests.test_tenant_isolation import _login, _user
    with tenants.activate(brand):
        user = _user(db)
        user_id = user.id
    try:
        client = _login(app, user_id, base)
        for key in list(vars(g)):
            g.pop(key, None)
        response = client.post('/feedback', base_url=base, data={'feedback_message': 'Hello'})
        assert response.status_code in (302, 303)
        assert sent[-1]['to'] == [address] and sent[-1]['subject'].endswith(f'via {name}')
    finally:
        with tenants.activate(brand):
            from app.models import User
            remove_users([user_id])


def test_mail_texts_name_the_brand(app, two_brands, sent):
    from app import db
    from app.models import User
    from app.utils import _send_verify_email
    from app.routes.auth import _send_reset_email
    from tests.conftest import remove_users
    from tests.test_tenant_isolation import _user
    made = {}
    try:
        for brand, lang in (('gu', 'en'), ('test2', 'de')):
            with tenants.activate(brand), app.test_request_context('/'):
                user = _user(db)
                user.first_name = 'Ann'
                made[brand] = user.id
                _send_verify_email(user, lang)
                _send_reset_email(user, 'https://x/reset', 'nl' if brand == 'test2' else 'en')
        assert sent[0]['subject'] == 'Global Union Forum: confirm your email'
        assert sent[1]['subject'] == 'Global Union Forum: reset your password'
        assert 'Go to Global Union Forum' in sent[0]['html'] and '<p>Global Union Forum</p>' in sent[1]['html']
        assert sent[2]['subject'] == 'Test Two: Bestätige deine E-Mail-Adresse'
        assert sent[3]['subject'] == 'Test Two: wachtwoord opnieuw instellen'
        assert 'Zum Test Two' in sent[2]['html'] and '<p>Test Two</p>' in sent[3]['html']
        for mail in sent[2:]:
            assert 'Global Union' not in mail['html'] and 'globalunionforum' not in mail['html']
    finally:
        for brand, user_id in made.items():
            with tenants.activate(brand):
                db.session.rollback()
                remove_users([user_id])


def test_error_mail_is_central_and_names_the_brand(app, two_brands, sent, monkeypatch):
    from app import mail
    monkeypatch.setitem(app.config, 'ERROR_MAIL_TO', 'errors@example.org')
    with tenants.activate('test2'), app.test_request_context('/'):
        mail.send_error_email(ValueError('x'))
    with tenants.activate('gu'), app.test_request_context('/'):
        mail.send_error_email(ValueError('x'), task='tick')
    assert sent[0]['subject'] == 'Test Two: 500 error'
    assert sent[0]['from'] == sent[1]['from'] == 'Global Union Forum <noreply@globalunionforum.org>'
    assert '<td>test2</td>' in sent[0]['html']
    assert sent[1]['subject'] == 'Global Union Forum: error in a background task'


# ── Prompts, system author, open sources ──────────────────────────────────

def test_prompts_name_the_brand():
    from app import background_figures as bf, quality
    prompts = [bf._TERMS_SYSTEM, bf._SELECTION_SYSTEM, bf._DIMENSION_SYSTEM, bf._RELEVANCE_SYSTEM,
               quality._JUDGE_SYSTEM, quality._ITEM_JUDGE_SYSTEM]
    for prompt in prompts:
        assert '{site}' in prompt and 'Global Union' not in prompt
    assert '{site_short}' in quality._ITEM_ON_TOPIC['issue']


def test_named_fills_in_the_brand(app, two_brands):
    from app import quality
    with tenants.activate('gu'):
        assert tenants.named(quality._JUDGE_SYSTEM).startswith('You help the moderators of Global Union Forum, a ')
    with tenants.activate('test2'):
        text = tenants.named(quality._JUDGE_SYSTEM)
        assert text.startswith('You help the moderators of Test Two, a deliberation forum')


def test_system_author_per_brand(app, two_brands):
    from app.models import system_name, system_username
    with tenants.activate('gu'):
        assert (system_name(), system_username()) == ('Global Union Forum', 'global.union')
    with tenants.activate('test2'):
        assert (system_name(), system_username()) == ('Test Two', 'test2.system')


def test_open_sources_get_a_neutral_user_agent():
    from app.sources import owid
    assert owid.USER_AGENT == 'OpenDemocracyPlatform/1.0'


def test_demo_content_only_with_the_setting(app, two_brands):
    from app.models import User
    from app.routes.forum import DEMO_USER_EMAILS
    emails = list(DEMO_USER_EMAILS.values())
    with tenants.activate('gu'):
        assert tenants.setting('DEMO_CONTENT') is True
    with tenants.activate('test2'):
        assert tenants.setting('DEMO_CONTENT') is False
        assert User.query.filter(User.email.in_(emails)).count() == 0


# ── FAQ ───────────────────────────────────────────────────────────────────

def test_faq_themes_of_gu_only_for_gu(app, client, two_brands):
    gu = _get(client, '/faq').get_data(as_text=True)
    other = _get(client, '/faq', TEST2).get_data(as_text=True)
    assert 'What is Global Union?' in gu and 'What is in the manifesto?' in gu
    assert 'What is Global Union?' not in other and 'manifesto' not in other.lower()
    assert 'That is why Test Two is open from 16.' in other
    assert 'That is why Global Union Forum is open from 16.' in gu


# ── Google ────────────────────────────────────────────────────────────────

def test_google_only_with_credentials_of_the_brand(app, client, two_brands, monkeypatch):
    monkeypatch.delenv('GOOGLE_CLIENT_ID_TEST2', raising=False)
    assert 'gu-btn--google' in _get(client, '/login').get_data(as_text=True)
    assert 'gu-btn--google' not in _get(client, '/login', TEST2).get_data(as_text=True)
    assert 'gu-btn--google' not in _get(client, '/aanmelden', TEST2).get_data(as_text=True)
    assert _get(client, '/auth/google', TEST2).status_code == 404
    assert _get(client, '/auth/google/callback?code=x', TEST2).status_code == 404


def test_google_with_its_own_client(app, client, two_brands, monkeypatch):
    from app import oauth
    monkeypatch.setenv('GOOGLE_CLIENT_ID_TEST2', 'test2-client-id')
    monkeypatch.setenv('GOOGLE_CLIENT_SECRET_TEST2', 'test2-client-secret')
    assert 'gu-btn--google' in _get(client, '/login', TEST2).get_data(as_text=True)
    with tenants.activate('test2'), app.test_request_context('/', base_url=TEST2):
        from app.routes.auth import google_client
        own = google_client()
    assert own is not oauth.google and own.client_id == 'test2-client-id'
    with tenants.activate('gu'), app.test_request_context('/'):
        from app.routes.auth import google_client
        assert google_client() is oauth.google


# ── Languages ─────────────────────────────────────────────────────────────

def test_languages_per_brand(app, client, two_brands):
    _settings(ENABLED_LANGUAGES=('en', 'de'))
    other = _get(client, '/faq', TEST2).get_data(as_text=True)
    assert 'hreflang="de"' in other and 'hreflang="nl"' not in other and 'hreflang="fr"' not in other
    gu = _get(client, '/faq').get_data(as_text=True)
    assert all(f'hreflang="{code}"' in gu for code in config.ENABLED_LANGUAGES)
    from app import i18n
    with tenants.activate('test2'):
        assert i18n.enabled_codes() == ['en', 'de'] and not i18n.is_enabled('nl')
    with tenants.activate('gu'):
        assert i18n.is_enabled('nl')
