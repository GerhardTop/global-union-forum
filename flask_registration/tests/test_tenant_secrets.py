"""Multi-tenant step 1, part C: every brand its own secret.

gu keeps SECRET_KEY; another brand has a secret of its own from the
environment variable its entry names, never derived. The session, CSRF, the
remember cookie and every signed token use the secret of the current brand,
so nothing signed for one brand is valid for another. The app does not start
when a brand has no secret or two brands share one.
"""
import ast
import pathlib

import pytest
from flask import request
from itsdangerous import BadSignature

from app import tenants

APP_DIR = pathlib.Path(__file__).resolve().parent.parent / 'app'
from tests.conftest import TEST2_SECRET


def _in(app, brand, **kw):
    """A request context of `brand` (as HostCheck marks it)."""
    return app.test_request_context('/', environ_overrides={tenants.ENVIRON_KEY: brand}, **kw)


def test_each_brand_signs_with_its_own_secret(app, two_brands):
    with _in(app, 'gu'):
        assert app.secret_key == app.config['SECRET_KEY'] == tenants.secret()
        gu_secret = tenants.secret()
    with _in(app, 'test2'):
        assert app.secret_key == app.config['SECRET_KEY'] == app.config.get('SECRET_KEY') \
            == TEST2_SECRET == tenants.secret()
    assert gu_secret != TEST2_SECRET


def test_without_multitenant_the_secret_is_secret_key(app):
    with app.test_request_context('/'):
        assert app.secret_key == app.config['SECRET_KEY'] == tenants.secret()


def test_a_session_of_one_brand_is_not_valid_on_another(app, two_brands):
    with _in(app, 'gu'):
        cookie = app.session_interface.get_signing_serializer(app).dumps({'_user_id': '1'})
    with _in(app, 'test2'):
        with pytest.raises(BadSignature):
            app.session_interface.get_signing_serializer(app).loads(cookie)
    with _in(app, 'gu'):
        assert app.session_interface.get_signing_serializer(app).loads(cookie) == {'_user_id': '1'}


def test_a_session_cookie_of_gu_logs_nobody_in_on_test2(app, two_brands):
    """Through the whole request: the cookie gu signed opens an empty session on test2."""
    with _in(app, 'gu'):
        cookie = app.session_interface.get_signing_serializer(app).dumps({'_user_id': '1', 'x': 'gu'})
    name = app.config['SESSION_COOKIE_NAME']
    with _in(app, 'test2', headers={'Cookie': f'{name}={cookie}'}):
        session = app.session_interface.open_session(app, request)
        assert dict(session) == {}
    with _in(app, 'gu', headers={'Cookie': f'{name}={cookie}'}):
        session = app.session_interface.open_session(app, request)
        assert session.get('x') == 'gu'


def test_tokens_of_one_brand_are_not_valid_on_another(app, two_brands):
    from types import SimpleNamespace
    from app import events, notifications
    import importlib
    auth = importlib.import_module('app.routes.auth')
    from app.utils import _make_verify_token
    from itsdangerous import URLSafeTimedSerializer
    with _in(app, 'gu'):
        reset = auth._make_reset_token('a@example.org')
        verify = _make_verify_token('a@example.org')
        opened = notifications.open_token(notification=SimpleNamespace(id=7))
        cookie = events.pack([3, 4])
        assert auth._verify_reset_token(reset)[0] == 'a@example.org'
        assert notifications.read_token(opened) == {'n': 7}
        assert events.unpack(cookie) == [3, 4]
    with _in(app, 'test2'):
        assert auth._verify_reset_token(reset)[0] is None
        with pytest.raises(BadSignature):
            URLSafeTimedSerializer(tenants.secret()).loads(verify, salt='email-verify')
        assert notifications.read_token(opened) is None
        assert events.unpack(cookie) == []


def test_the_verification_link_of_gu_does_not_verify_on_test2(app, two_brands, monkeypatch):
    """The route itself: /verify/<token> on test2 with a gu token says the link is not valid."""
    import importlib
    auth = importlib.import_module('app.routes.auth')
    from app.utils import _make_verify_token
    with _in(app, 'gu'):
        token = _make_verify_token('nobody-test2@example.org')
    calls = []
    monkeypatch.setattr(auth, 'flash', lambda message, category=None: calls.append(category))
    with _in(app, 'test2'):
        response = auth.verify_email(token)
    assert response.status_code in (302, 303)
    assert calls and calls[0] == 'error'


def test_csrf_of_one_brand_is_not_valid_on_another(app, two_brands, monkeypatch):
    from flask import session
    from flask_wtf import csrf
    from wtforms.validators import ValidationError
    monkeypatch.setitem(app.config, 'WTF_CSRF_ENABLED', True)
    with _in(app, 'gu'):
        token = csrf.generate_csrf()
        stored = dict(session)
        csrf.validate_csrf(token)
    with _in(app, 'test2'):
        session.update(stored)      # even with the raw token in the session
        with pytest.raises(ValidationError):
            csrf.validate_csrf(token)


def test_the_remember_cookie_follows_the_brand(app, two_brands):
    from flask_login.utils import _cookie_digest
    with _in(app, 'gu'):
        gu = _cookie_digest('1')
    with _in(app, 'test2'):
        assert _cookie_digest('1') != gu


# ── the start ──────────────────────────────────────────────────────────────

def test_a_brand_without_a_secret_answers_503_and_gu_starts(app, two_brands, monkeypatch):
    """Step 4: a missing secret of another brand never stops gu; that brand
    is never served (503). gu without a secret still stops the start."""
    monkeypatch.setattr('app.mail.report_error', lambda *a, **k: None)
    tenants.check_secrets(app)
    assert not tenants.is_broken('test2')
    monkeypatch.delenv('TEST2_SECRET_KEY')
    tenants.check_secrets(app)
    assert tenants.is_broken('test2') and not tenants.is_broken('gu')
    assert app.test_client().get('/', base_url='https://test2.example').status_code == 503
    assert app.test_client().get('/faq', base_url='https://globalunionforum.org').status_code == 200
    gu_secret = dict.get(app.config, 'SECRET_KEY')
    dict.__setitem__(app.config, 'SECRET_KEY', '')
    try:
        with pytest.raises(tenants.NoSecret):
            tenants.check_secrets(app)
    finally:
        dict.__setitem__(app.config, 'SECRET_KEY', gu_secret)


def test_no_start_when_two_brands_share_a_secret(app, two_brands, monkeypatch):
    gu_secret = dict.get(app.config, 'SECRET_KEY')
    monkeypatch.setenv('TEST2_SECRET_KEY', gu_secret)
    with pytest.raises(tenants.NoSecret) as err:
        tenants.check_secrets(app)
    # The message names the brands, never the secret.
    assert gu_secret not in str(err.value) and 'test2' in str(err.value)


def test_create_app_checks_the_secrets_before_anything_else():
    tree = ast.parse((APP_DIR / '__init__.py').read_text())
    create_app = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == 'create_app')
    calls = [ast.unparse(n.func) for n in ast.walk(create_app) if isinstance(n, ast.Call)]
    assert 'tenants.check_secrets' in calls
    assert calls.index('tenants.check_secrets') < calls.index('db.init_app')
    assert 'tenants.TenantFlask' in calls
    assert tenants.TenantFlask.config_class is tenants.TenantConfig


# ── the guard ──────────────────────────────────────────────────────────────

def test_the_secret_is_read_in_one_place():
    """No SECRET_KEY or secret_key outside app/tenants.py: every signature
    goes through tenants.secret() (or the libraries' reading of the
    configuration, which TenantConfig answers)."""
    found = []
    for path in APP_DIR.rglob('*.py'):
        if path.name == 'tenants.py':
            continue
        text = path.read_text(encoding='utf-8')
        for lineno, line in enumerate(text.splitlines(), 1):
            if "'SECRET_KEY'" in line or '"SECRET_KEY"' in line or '.secret_key' in line:
                found.append(f'{path.relative_to(APP_DIR)}:{lineno}')
    assert found == []
