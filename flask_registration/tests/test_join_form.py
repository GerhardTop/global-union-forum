"""Artboard 20, the sign-up form (docs/design/aanmelden.html), on
/aanmelden and on /kies-gebruikersnaam after signing up with Google: a red
asterisk after the label of each required field, the new hint under the
username (no pill "publicly visible"), narrow fields, the block "Take part
under your own name (optional)" (a name filled in means show_real_name),
only the conduct rules, and the required checkbox "I am 16 or older"
(users.age_confirmed_at). Plus the eye button in every password field: the
label follows the state (templates/_pw_toggle.html, static/js/pw_toggle.js).
"""
import json
import re
import os
import subprocess
import uuid

import pytest

import config
from babel.messages.pofile import read_po

from app import bcrypt, db
from app.models import User
from tests.test_forum_fixes import _client, _req
from tests.test_mobile_overflow import HERE, demo_server  # noqa: F401  (fixture)

REQ = '<span class="gu-join__req" aria-hidden="true">*</span>'
HINT = {
    'en': 'Everyone can see this name. 3 to 20 characters: letters, numbers, - and _',
    'nl': 'Iedereen kan deze naam zien. 3 tot 20 tekens: letters, cijfers, - en _',
    'de': 'Alle können diesen Namen sehen. 3 bis 20 Zeichen: Buchstaben, Ziffern, - und _',
    'es': 'Todo el mundo puede ver este nombre. De 3 a 20 caracteres: letras, números, - y _',
    'fr': 'Tout le monde peut voir ce nom. 3 à 20 caractères\u00a0: lettres, chiffres, - et _',
    'ja': 'この名前は誰でも見ることができます。3〜20文字：英字、数字、-、_',
    'pt': 'Qualquer pessoa pode ver este nome. 3 a 20 caracteres: letras, números, - e _',
    'it': 'Chiunque può vedere questo nome. Da 3 a 20 caratteri: lettere, numeri, - e _',
}
AGE = {'en': 'I am 16 or older', 'nl': 'Ik ben 16 jaar of ouder', 'de': 'Ich bin 16 Jahre oder älter',
       'es': 'Tengo 16 años o más', 'fr': "J'ai 16 ans ou plus",
       'ja': '16歳以上です', 'pt': 'Tenho 16 anos ou mais', 'it': 'Ho almeno 16 anni'}
NEW_MSGIDS = ('I am 16 or older', 'Confirm that you are 16 or older to continue.', 'Hide password',
              'Everyone can see this name. 3 to 20 characters: letters, numbers, - and _',
              'Take part under your own name (optional)',
              'If you fill in your name, others will see it with your contributions instead of your username. '
              'You can always switch back in your profile.',
              'Why do I have to be 16 or older?')


@pytest.fixture
def made(app):
    ids = []
    yield ids
    from tests.conftest import remove_users
    remove_users(ids)


def _signup(client, **extra):
    name = f'j_{uuid.uuid4().hex[:8]}'
    data = {'username': name, 'email': f'{name}@example.com', 'password': 'ValidPassword123!',
            'password_confirm': 'ValidPassword123!', 'accept_rules': '1', 'confirm_age': '1'}
    data.update(extra)
    data = {k: v for k, v in data.items() if v is not None}
    return data, _req(client, 'POST', '/aanmelden', data=data)


def _google_user(made):
    u = User(username=f'user_{uuid.uuid4().hex[:8]}', email=f'g_{uuid.uuid4().hex[:8]}@example.com',
             google_id=uuid.uuid4().hex, verified=True, password_hash='google-account')
    db.session.add(u)
    db.session.commit()
    made.append(u.id)
    return u


def _html(text):
    """As the template writes it (Jinja escapes the apostrophe)."""
    return text.replace("'", '&#39;')


@pytest.mark.parametrize('lang', config.ENABLED_LANGUAGES)
def test_the_sign_up_form(app, lang):
    html = _req(_client(app, lang=lang), 'GET', '/aanmelden').get_data(as_text=True)
    form = html[html.index('class="gu-join__panel"'):]
    assert form.count(REQ) == 4
    for field in ('username', 'email', 'password', 'password_confirm'):
        label = form[form.index(f'<label for="{field}">'):]
        assert label[:label.index('</label>')].endswith(REQ), field
        assert f'id="{field}"' in form and 'required' in form[form.index(f'id="{field}"'):][:400]
    assert REQ not in form[form.index('for="first_name"'):form.index('id="rulesField"')]
    assert _html(HINT[lang]) in form and 'gu-join__badge' not in form
    for field in ('username', 'password', 'password_confirm'):
        assert re.search(r'gu-join__field gu-join__field--narrow">\s*<label for="%s">' % field, form), field
    assert not re.search(r'gu-join__field--narrow">\s*<label for="email">', form)
    assert form.count('<hr class="gu-join__divider">') == 2
    assert 'gu-join__privacyLink' not in form and 'class="gu-join__rules"' not in form
    assert 'id="gedragsregels"' in form and 'id="kwaliteitsrichtlijnen"' not in form
    assert _html(AGE[lang]) in form and 'name="confirm_age"' in form
    assert html.index('id="accept_rules"') < html.index('id="confirm_age"')


def test_the_quality_guidelines_stay_on_the_rules_page(app):
    html = _req(_client(app), 'GET', '/spelregels').get_data(as_text=True)
    assert 'id="gedragsregels"' in html and 'id="kwaliteitsrichtlijnen"' in html


@pytest.mark.parametrize('lang', ['nl', 'en'])
def test_the_texts_of_the_block_with_your_own_name(app, lang):
    html = _req(_client(app, lang=lang), 'GET', '/aanmelden').get_data(as_text=True)
    texts = {'nl': ('Onder je eigen naam meedoen (optioneel)', 'Terugzetten kan altijd in je profiel.'),
             'en': ('Take part under your own name (optional)', 'You can always switch back in your profile.')}
    for text in texts[lang]:
        assert text in html
    assert 'These details stay private' not in html and 'Deze gegevens blijven privé' not in html


def test_without_the_age_checkbox_no_account(app, made):
    client = _client(app)
    data, resp = _signup(client, confirm_age=None, first_name='Sara', last_name='Jansen')
    assert resp.status_code == 303
    assert User.query.filter_by(email=data['email']).count() == 0
    html = _req(client, 'GET', '/aanmelden').get_data(as_text=True)
    assert 'Bevestig dat je 16 jaar of ouder bent om verder te gaan.' in html
    assert 'var bad = document.getElementById("confirm_age")' in html
    # The fields that are not sensitive come back, the password does not.
    for key in ('username', 'email', 'first_name', 'last_name'):
        assert f'value="{data[key]}"' in html
    assert 'ValidPassword123!' not in html
    assert 'name="accept_rules" value="1" checked' in html and 'name="confirm_age" value="1" checked' not in html


def test_the_browser_checks_the_age_before_sending(app):
    html = _req(_client(app), 'GET', '/aanmelden').get_data(as_text=True)
    assert "mark(null, el('ageError'), !el('confirm_age').checked)" in html


@pytest.mark.parametrize('lang,label', [('nl', 'LinkedIn-profiel (URL)'), ('en', 'LinkedIn profile URL'),
                                        ('de', 'URL deines LinkedIn-Profils')])
def test_the_linkedin_label_on_sign_up_and_in_the_profile(app, made, lang, label):
    """Dutch: "LinkedIn-profiel (URL)" on both pages (decision 21 December
    2026); the other languages keep their own label in the profile."""
    form = _req(_client(app, lang=lang), 'GET', '/aanmelden').get_data(as_text=True)
    assert re.search(r'<label for="linkedin_url">\s*%s\s*</label>' % re.escape(label), form)
    from datetime import datetime
    name = f'li_{uuid.uuid4().hex[:8]}'
    user = User(username=name, email=f'{name}@example.com', verified=True, password_hash='x',
                rules_accepted_at=datetime.utcnow(), age_confirmed_at=datetime.utcnow())
    db.session.add(user)
    db.session.commit()
    made.append(user.id)
    page = _req(_client(app, user, lang=lang), 'GET', '/profile').get_data(as_text=True)
    own = read_po(open(f'app/translations/{lang}/LC_MESSAGES/messages.po', 'rb'))['LinkedIn profile'].string
    profile_label = 'LinkedIn-profiel (URL)' if lang == 'nl' else (own or 'LinkedIn profile')
    assert f'<label for="linkedin_url">{profile_label} <span' in page


def test_an_account_with_a_name_takes_part_under_it(app, made):
    client = _client(app)
    data, resp = _signup(client, first_name='Sara', last_name='Jansen',
                         linkedin_url='https://www.linkedin.com/in/sara-jansen')
    assert resp.status_code in (302, 303)
    user = User.query.filter_by(email=data['email']).one()
    made.append(user.id)
    assert user.age_confirmed_at is not None and user.rules_accepted_at is not None
    assert user.show_real_name is True and user.public_name == 'Sara Jansen'
    user.verified = True
    db.session.commit()
    # The profile shows the choice "Under my real name"; switching back works.
    page = _req(_client(app, user), 'GET', '/profile').get_data(as_text=True)
    assert 'name="show_real_name" value="1" checked' in page
    assert 'name="show_real_name" value="0" checked' not in page
    resp = _req(_client(app, user), 'POST', '/profiel/naamweergave', data={'show_real_name': '0'})
    assert resp.status_code == 303
    db.session.expire_all()
    back = db.session.get(User, user.id)
    assert back.show_real_name is False and back.public_name == '@' + back.username
    assert back.first_name == 'Sara' and back.linkedin_url == 'https://www.linkedin.com/in/sara-jansen'


def test_an_account_without_a_name_takes_part_under_the_username(app, made):
    data, _resp = _signup(_client(app))
    user = User.query.filter_by(email=data['email']).one()
    made.append(user.id)
    assert user.show_real_name is False and user.age_confirmed_at is not None


def test_existing_accounts_keep_no_age_moment(app, made):
    u = User(username=f'o_{uuid.uuid4().hex[:8]}', email=f'o_{uuid.uuid4().hex[:8]}@example.com', verified=True,
             password_hash=bcrypt.generate_password_hash('Sterk1!ww').decode('utf-8'))
    u.accept_rules()
    db.session.add(u)
    db.session.commit()
    made.append(u.id)
    assert u.age_confirmed_at is None and u.can_contribute()


def test_the_migration_adds_the_column_once(app):
    from sqlalchemy import inspect
    from app import _migrate_columns
    _migrate_columns()
    _migrate_columns()
    assert 'age_confirmed_at' in {c['name'] for c in inspect(db.engine).get_columns('users')}


@pytest.mark.parametrize('lang', config.ENABLED_LANGUAGES)
def test_the_username_after_google(app, made, lang):
    user = _google_user(made)
    html = _req(_client(app, user, lang), 'GET', '/kies-gebruikersnaam').get_data(as_text=True)
    form = html[html.index('<form'):]
    assert form.count(REQ) == 1 and form.index('<label for="username">') < form.index(REQ)
    assert _html(HINT[lang]) in form and 'gu-join__badge' not in form and 'gu-join__field--narrow' in form
    assert 'id="gedragsregels"' in form and 'id="kwaliteitsrichtlijnen"' not in form
    assert _html(AGE[lang]) in form and 'data-join-checks' in form


def test_after_google_no_account_without_the_age_checkbox(app, made):
    user = _google_user(made)
    client = _client(app, user)
    _req(client, 'POST', '/kies-gebruikersnaam', data={'username': 'zonder_leeftijd', 'accept_rules': '1'})
    db.session.expire_all()
    saved = db.session.get(User, user.id)
    assert saved.username.startswith('user_') and saved.age_confirmed_at is None and not saved.can_contribute()
    html = _req(client, 'GET', '/kies-gebruikersnaam').get_data(as_text=True)
    assert 'Bevestig dat je 16 jaar of ouder bent om verder te gaan.' in html and 'value="zonder_leeftijd"' in html
    _req(client, 'POST', '/kies-gebruikersnaam',
         data={'username': 'met_leeftijd_' + uuid.uuid4().hex[:4], 'accept_rules': '1', 'confirm_age': '1'})
    db.session.expire_all()
    saved = db.session.get(User, user.id)
    assert saved.username.startswith('met_leeftijd_') and saved.age_confirmed_at is not None


def test_a_grandfathered_placeholder_account_sees_no_checkboxes(app, made):
    user = _google_user(made)
    user.accept_rules()
    db.session.commit()
    html = _req(_client(app, user), 'GET', '/kies-gebruikersnaam').get_data(as_text=True)
    assert 'name="confirm_age"' not in html and 'name="accept_rules"' not in html


@pytest.mark.parametrize('lang,question', [('nl', 'Waarom moet ik 16 jaar of ouder zijn?'),
                                           ('en', 'Why do I have to be 16 or older?'),
                                           ('de', 'Warum muss ich 16 Jahre oder älter sein?'),
                                           ('es', '¿Por qué tengo que tener 16 años o más?'),
                                           ('fr', 'Pourquoi dois-je avoir 16 ans ou plus\u00a0?')])
def test_the_faq_says_why_16(app, lang, question):
    html = _req(_client(app, lang=lang), 'GET', '/faq').get_data(as_text=True)
    assert question in html


def test_the_privacy_statement(app):
    html = _req(_client(app), 'GET', '/privacy').get_data(as_text=True)
    assert 'Laatst bijgewerkt: 31 december 2026' in html
    assert 'Als je ze zelf invult, bij het aanmelden of in je profiel' in html
    assert 'Dat je hebt bevestigd dat je 16 jaar of ouder bent, en wanneer.' in html
    assert 'je echte naam en LinkedIn ook als je onder je eigen naam meedoet' in html
    assert 'die privé blijven tenzij' not in html


@pytest.mark.parametrize('lang', config.ENABLED_LANGUAGES)
def test_no_exclamation_marks_in_the_new_texts(lang):
    path = os.path.join(HERE, '..', 'app', 'translations', lang, 'LC_MESSAGES', 'messages.po')
    catalog = read_po(open(path, 'rb'))
    for msgid in NEW_MSGIDS:
        text = catalog[msgid].string
        assert text and '!' not in text and '¡' not in text, (lang, msgid)


@pytest.mark.parametrize('path', ['/aanmelden', '/login'])
def test_every_eye_button_starts_as_show_password(app, path):
    html = _req(_client(app, lang='en'), 'GET', path).get_data(as_text=True)
    for button in html.split('class="gu-pw-toggle"')[1:]:
        head = button[:button.index('>')]
        assert 'aria-pressed="false"' in head and 'aria-label="Show password"' in head
        assert 'data-label-hide="Hide password"' in head
    assert "document.querySelectorAll('.gu-pw-toggle').forEach" not in html


def test_the_eye_button_label_follows_the_state(demo_server):  # noqa: F811
    base, node_path = demo_server
    run = subprocess.run(['node', os.path.join(HERE, 'browser', 'pw_toggle.js'), base],
                         env={**os.environ, 'NODE_PATH': node_path}, capture_output=True, text=True, timeout=300)
    assert run.returncode == 0, run.stderr
    out = json.loads(run.stdout)
    for lang, show, hide in (('en', 'Show password', 'Hide password'), ('nl', 'Wachtwoord tonen', 'Wachtwoord verbergen'),
                             ('de', 'Passwort anzeigen', 'Passwort verbergen'), ('es', 'Mostrar contraseña', 'Ocultar contraseña'),
                             ('fr', 'Afficher le mot de passe', 'Masquer le mot de passe')):
        assert out[lang] == [[show, 'false', 'password'], [hide, 'true', 'text'], [show, 'false', 'password']], out[lang]
