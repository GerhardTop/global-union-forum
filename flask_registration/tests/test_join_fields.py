"""Artboard 20, last round (docs/design/aanmelden.html): under the username
the grey hint or the red error, never both, also after an error from the
server; an empty name has its own message ("Choose a username."), a wrong
format keeps the old one. An empty confirm field asks to repeat the
password ("Repeat your password."); "Passwords do not match." only when
something different is filled in. Only the boxes of username and passwords
are narrow (340px), not the texts under them. On /aanmelden and
/kies-gebruikersnaam, on the server and in the browser.
"""
import json
import os
import re
import subprocess
import uuid

import pytest

import config
from app import db
from app.models import User
from tests.test_forum_fixes import _client, _req
from tests.test_mobile_overflow import HERE, demo_server  # noqa: F401  (fixture)

EMPTY = {'en': 'Choose a username.', 'nl': 'Kies een gebruikersnaam.', 'de': 'Wähle einen Benutzernamen.',
         'es': 'Elige un nombre de usuario.', 'fr': "Choisissez un nom d'utilisateur.",
         'ja': 'ユーザー名を選んでください。', 'pt': 'Escolhe um nome de utilizador.',
         'it': 'Scegli un nome utente.'}
FORMAT = {'en': '3-20 characters: letters, numbers, - and _', 'nl': '3-20 tekens: letters, cijfers, - en _'}
REPEAT = {'en': 'Repeat your password.', 'nl': 'Herhaal je wachtwoord.', 'de': 'Wiederhole dein Passwort.',
          'es': 'Repite tu contraseña.', 'fr': 'Répétez votre mot de passe.',
          'ja': 'パスワードをもう一度入力してください。', 'pt': 'Repete a tua palavra-passe.',
          'it': 'Ripeti la password.'}
MISMATCH = {'en': 'Passwords do not match.', 'nl': 'Wachtwoorden komen niet overeen.'}


def _under_username(html):
    """The hint and the error under the username: (hint shown, error text or None)."""
    hint = re.search(r'<p class="gu-join__hint" id="usernameHint"([^>]*)>', html).group(1)
    error = re.search(r'<p class="gu-join__formError" id="usernameError"([^>]*)>(.*?)</p>', html, re.S)
    shown = 'display:none' not in error.group(1)
    return 'display:none' not in hint, (error.group(2).strip().replace('&#39;', "'") if shown else None)


def _confirm_error(html):
    m = re.search(r'<p class="gu-join__formError" id="pwMismatchError"([^>]*)>(.*?)</p>', html, re.S)
    return None if 'display:none' in m.group(1) else m.group(2).strip()


def _signup_after(app, lang, **fields):
    client = _client(app, lang=lang)
    data = {'username': f'f_{uuid.uuid4().hex[:8]}', 'email': f'{uuid.uuid4().hex[:8]}@example.com',
            'password': 'ValidPassword123!', 'password_confirm': 'ValidPassword123!'}   # no checkboxes: never an account
    data.update(fields)
    assert _req(client, 'POST', '/aanmelden', data=data).status_code == 303
    return _req(client, 'GET', '/aanmelden').get_data(as_text=True)


@pytest.fixture
def google_user(app):
    made = []

    def make():
        code = uuid.uuid4().hex[:10]
        u = User(username=f'user_{code}', email=f'g_{code}@example.com', google_id=code, verified=True,
                 password_hash='google-account')
        db.session.add(u)
        db.session.commit()
        made.append(u.id)
        return u
    yield make
    from tests.conftest import remove_users
    remove_users(made)


def test_without_an_error_the_hint_shows(app):
    html = _req(_client(app), 'GET', '/aanmelden').get_data(as_text=True)
    assert _under_username(html) == (True, None)
    assert _confirm_error(html) is None


@pytest.mark.parametrize('lang', config.ENABLED_LANGUAGES)
def test_an_empty_name_has_its_own_message(app, lang):
    assert _under_username(_signup_after(app, lang, username='')) == (False, EMPTY[lang])


@pytest.mark.parametrize('lang', ['nl', 'en'])
def test_a_wrong_format_keeps_the_old_message(app, lang):
    assert _under_username(_signup_after(app, lang, username='a!')) == (False, FORMAT[lang])


def test_a_taken_name_hides_the_hint_too(app, google_user):
    taken = google_user().username
    assert _under_username(_signup_after(app, 'nl', username=taken)) == (False, 'Deze gebruikersnaam is al in gebruik.')


@pytest.mark.parametrize('lang', config.ENABLED_LANGUAGES)
def test_an_empty_confirm_field_asks_to_repeat(app, lang):
    html = _signup_after(app, lang, password_confirm='')
    assert _confirm_error(html) == REPEAT[lang]
    assert 'id="password_confirm" name="password_confirm" type="password"\n                 class="gu-input gu-input--error"' in html


@pytest.mark.parametrize('lang', ['nl', 'en'])
def test_a_different_confirmation_does_not_match(app, lang):
    assert _confirm_error(_signup_after(app, lang, password_confirm='Other123!x')) == MISMATCH[lang]


def test_the_browser_check_has_both_confirm_messages(app):
    html = _req(_client(app, lang='en'), 'GET', '/aanmelden').get_data(as_text=True)
    assert 'var REPEAT = "Repeat your password.";' in html and 'pc.value ? MISMATCH : REPEAT' in html
    assert 'data-msg-empty="Choose a username."' in html and 'window.guUsername.check(u)' in html


@pytest.mark.parametrize('lang', config.ENABLED_LANGUAGES)
def test_after_google_an_empty_name(app, google_user, lang):
    client = _client(app, google_user(), lang)
    _req(client, 'POST', '/kies-gebruikersnaam', data={'username': '', 'accept_rules': '1', 'confirm_age': '1'})
    html = _req(client, 'GET', '/kies-gebruikersnaam').get_data(as_text=True)
    assert _under_username(html) == (False, EMPTY[lang])
    # The checkboxes keep their state.
    assert 'name="accept_rules" value="1" checked' in html and 'name="confirm_age" value="1" checked' in html


def test_after_google_a_wrong_format(app, google_user):
    client = _client(app, google_user())
    _req(client, 'POST', '/kies-gebruikersnaam', data={'username': 'a!', 'accept_rules': '1', 'confirm_age': '1'})
    html = _req(client, 'GET', '/kies-gebruikersnaam').get_data(as_text=True)
    assert _under_username(html) == (False, FORMAT['nl'])
    assert 'data-username-submit' in html


def test_only_the_boxes_are_narrow():
    css = open(os.path.join(HERE, '..', 'app', 'static', 'css', 'kit.css'), encoding='utf-8').read()
    assert '.gu-join__field--narrow > .gu-input,\n.gu-join__field--narrow > .gu-pw-wrap { max-width: 340px; }' in css
    assert not re.search(r'\.gu-join__field--narrow\s*\{', css)


def test_in_the_browser(demo_server):  # noqa: F811
    base, node_path = demo_server
    run = subprocess.run(['node', os.path.join(HERE, 'browser', 'join_fields.js'), base],
                         env={**os.environ, 'NODE_PATH': node_path}, capture_output=True, text=True, timeout=600)
    assert run.returncode == 0, run.stderr
    out = json.loads(run.stdout)
    for key, result in out.items():
        lang, tag = key.split('-')
        for page in ('aanmelden', 'kies'):
            r = result[page]
            assert r['start']['error'] is None and r['start']['hint'] is True, (key, page, r)
            assert r['empty'] == {'error': EMPTY[lang], 'hint': False, 'focus': 'username'}, (key, page, r)
            assert r['format']['error'] and r['format']['hint'] is False, (key, page, r)
            assert r['typing'] == {'error': None, 'hint': True, 'focus': 'username'}, (key, page, r)
        if lang in ('en', 'nl'):
            assert result['aanmelden']['format']['error'] == FORMAT[lang]
        a = result['aanmelden']
        assert a['confirmEmpty'] == REPEAT[lang] and a['confirmDifferent'] == {
            'en': 'Passwords do not match.', 'nl': 'Wachtwoorden komen niet overeen.'}.get(lang, a['confirmDifferent'])
        assert a['confirmDifferent'] and a['confirmDifferent'] != REPEAT[lang]
        w = a['widths']
        assert not w['overflow'] and not result['kies']['overflow'], key
        if tag == 'desktop':
            assert w['input'] == 340 and w['pwWrap'] == 340, (key, w)
            assert w['hint'] == w['field'] > 340 and w['pwHint'] == w['field'], (key, w)
        else:
            assert w['input'] == w['field'] == w['hint'] and w['pwWrap'] == w['field'], (key, w)
