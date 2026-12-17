"""
Sign-in with Google (auth_google_callback): the id_token from Google must be
signed with a key from Google's JWKS. Google itself is never called: the
metadata, the JWKS and the token endpoint are answered by a fake transport
under requests, with a test key of our own. The tokens are built by hand with
cryptography (not with authlib or joserfc), so the same tests run against any
Authlib version.

a. a valid id_token: the member is created and signed in;
b. a token signed with another key than the one in the JWKS: refused;
c. a token with alg "none", without a signature, or signed with HS256 and
   the public key as secret: refused;
d. a token with another nonce and "nonce_supported": false: refused.
A refusal is handled like any other failed Google sign-in: back to the login
page with "Google sign-in failed. Please try again.", nobody signed in and no
new account.
"""
import base64
import json
import time
import uuid
from urllib.parse import parse_qs, urlparse

import pytest
import requests
from cryptography.hazmat.primitives import hashes, hmac, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa

from app import db, oauth
from app.models import User
from tests.test_delete_issue import _clean_session  # noqa: F401  (autouse fixture)
from tests.test_issue_polish import _req

ISSUER = 'https://accounts.google.com'
METADATA_URL = 'https://accounts.google.com/.well-known/openid-configuration'
TOKEN_URL = 'https://oauth2.googleapis.com/token'
JWKS_URL = 'https://www.googleapis.com/oauth2/v3/certs'
KID = 'test-key-1'
FAILED = 'Google sign-in failed. Please try again.'

_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
_OTHER_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)


def _b64(data):
    return base64.urlsafe_b64encode(data).rstrip(b'=').decode('ascii')


def _int(n):
    return _b64(n.to_bytes((n.bit_length() + 7) // 8, 'big'))


def _jwk(key):
    numbers = key.public_key().public_numbers()
    return {'kty': 'RSA', 'use': 'sig', 'alg': 'RS256', 'kid': KID, 'n': _int(numbers.n), 'e': _int(numbers.e)}


def _metadata():
    return {
        'issuer': ISSUER,
        'authorization_endpoint': 'https://accounts.google.com/o/oauth2/v2/auth',
        'token_endpoint': TOKEN_URL,
        'userinfo_endpoint': 'https://openidconnect.googleapis.com/v1/userinfo',
        'jwks_uri': JWKS_URL,
        'response_types_supported': ['code', 'id_token', 'code id_token'],
        'subject_types_supported': ['public'],
        'id_token_signing_alg_values_supported': ['RS256'],
        'scopes_supported': ['openid', 'email', 'profile'],
        'token_endpoint_auth_methods_supported': ['client_secret_post', 'client_secret_basic'],
        'claims_supported': ['aud', 'email', 'email_verified', 'exp', 'family_name', 'given_name',
                             'iat', 'iss', 'name', 'sub'],
    }


def _segments(header, claims):
    return (_b64(json.dumps(header, separators=(',', ':')).encode()) + '.'
            + _b64(json.dumps(claims, separators=(',', ':')).encode()))


def _rs256(claims, key=_KEY):
    signing_input = _segments({'alg': 'RS256', 'kid': KID, 'typ': 'JWT'}, claims)
    signature = key.sign(signing_input.encode('ascii'), padding.PKCS1v15(), hashes.SHA256())
    return signing_input + '.' + _b64(signature)


def _alg_none(claims):
    return _segments({'alg': 'none', 'kid': KID, 'typ': 'JWT'}, claims) + '.'


def _no_signature(claims):
    return _segments({'alg': 'RS256', 'kid': KID, 'typ': 'JWT'}, claims) + '.'


def _hs256_with_public_key(claims):
    signing_input = _segments({'alg': 'HS256', 'kid': KID, 'typ': 'JWT'}, claims)
    secret = _KEY.public_key().public_bytes(serialization.Encoding.PEM,
                                            serialization.PublicFormat.SubjectPublicKeyInfo)
    mac = hmac.HMAC(secret, hashes.SHA256())
    mac.update(signing_input.encode('ascii'))
    return signing_input + '.' + _b64(mac.finalize())


class _FakeGoogle:
    """Answers the three Google URLs; any other request fails, so nothing
    reaches the network."""

    def __init__(self):
        self.id_token = None
        self.calls = []

    def send(self, adapter, request, **kwargs):
        url = request.url.split('?')[0]
        self.calls.append((request.method, url))
        if url == METADATA_URL:
            body = _metadata()
        elif url == JWKS_URL:
            body = {'keys': [_jwk(_KEY)]}
        elif url == TOKEN_URL and request.method == 'POST':
            body = {'access_token': 'test-access-token', 'token_type': 'Bearer', 'expires_in': 3599,
                    'scope': 'openid email profile', 'id_token': self.id_token}
        else:
            raise AssertionError(f'unexpected request to {request.method} {request.url}')
        response = requests.Response()
        response.status_code = 200
        response._content = json.dumps(body).encode()
        response.headers['Content-Type'] = 'application/json'
        response.url = request.url
        response.request = request
        response.encoding = 'utf-8'
        return response


@pytest.fixture()
def google(app, monkeypatch):
    fake = _FakeGoogle()
    monkeypatch.setattr(requests.adapters.HTTPAdapter, 'send',
                        lambda adapter, request, **kw: fake.send(adapter, request, **kw))
    # The client keeps the metadata and the JWKS it loaded: every test starts
    # without them, so it loads them from the fake.
    monkeypatch.setattr(oauth.google, 'server_metadata', {})
    yield fake


@pytest.fixture()
def email():
    address = f'google-{uuid.uuid4().hex[:12]}@example.org'
    yield address
    User.query.filter_by(email=address).delete()
    db.session.commit()


def _start(app):
    """/auth/google: the redirect to Google, with the state and nonce kept in
    the session."""
    client = app.test_client()
    resp = _req(client, 'GET', '/auth/google')
    assert resp.status_code == 302
    query = parse_qs(urlparse(resp.headers['Location']).query)
    assert query['client_id'] == [oauth.google.client_id]
    return client, query['state'][0], query['nonce'][0]


def _claims(email, nonce, **extra):
    now = int(time.time())
    claims = {'iss': ISSUER, 'aud': oauth.google.client_id, 'azp': oauth.google.client_id,
              'sub': 'g-' + uuid.uuid4().hex, 'email': email, 'email_verified': True,
              'given_name': 'Testa', 'family_name': 'Google', 'iat': now, 'exp': now + 3600,
              'nonce': nonce}
    claims.update(extra)
    return claims


def _callback(client, state):
    return _req(client, 'GET', f'/auth/google/callback?code=test-code&state={state}')


def _flashes(client):
    with client.session_transaction() as s:
        return [message for _, message in s.get('_flashes', [])], s.get('_user_id')


def _refused(client, resp, email):
    assert resp.status_code == 302
    assert urlparse(resp.headers['Location']).path == '/login'
    messages, user_id = _flashes(client)
    assert FAILED in messages
    assert user_id is None
    assert User.query.filter_by(email=email).first() is None


def test_a_valid_id_token_creates_and_signs_in_the_member(app, google, email):
    client, state, nonce = _start(app)
    claims = _claims(email, nonce)
    google.id_token = _rs256(claims)
    resp = _callback(client, state)
    user = User.query.filter_by(email=email).first()
    assert user is not None and user.google_id == claims['sub'] and user.verified
    assert resp.status_code == 302 and urlparse(resp.headers['Location']).path == '/kies-gebruikersnaam'
    messages, user_id = _flashes(client)
    assert user_id == str(user.id) and FAILED not in messages
    assert ('GET', JWKS_URL) in google.calls and ('POST', TOKEN_URL) in google.calls
    # A second sign-in with the same Google account signs in the same member.
    client, state, nonce = _start(app)
    google.id_token = _rs256({**claims, 'nonce': nonce})
    resp = _callback(client, state)
    assert User.query.filter_by(email=email).count() == 1
    assert _flashes(client)[1] == str(user.id)


def test_b_a_token_signed_with_another_key_is_refused(app, google, email):
    client, state, nonce = _start(app)
    google.id_token = _rs256(_claims(email, nonce), key=_OTHER_KEY)
    _refused(client, _callback(client, state), email)


@pytest.mark.parametrize('forge', [_alg_none, _no_signature, _hs256_with_public_key],
                         ids=['alg_none', 'no_signature', 'hs256_with_public_key'])
def test_c_a_token_without_a_valid_signature_is_refused(app, google, email, forge):
    client, state, nonce = _start(app)
    google.id_token = forge(_claims(email, nonce))
    _refused(client, _callback(client, state), email)


def test_d_another_nonce_is_refused_also_with_nonce_supported_false(app, google, email):
    client, state, _nonce = _start(app)
    google.id_token = _rs256(_claims(email, 'another-nonce', nonce_supported=False))
    _refused(client, _callback(client, state), email)
