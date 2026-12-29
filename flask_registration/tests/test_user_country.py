"""The country where you live as a setting of the brand (app/user_country.py,
29 December 2026). Wikipolitics: required at sign-up (email and Google), shown
next to your name unless you switch it off, a one-time step for every existing
account, its own paragraph in the privacy statement. Global Union: as before
(voluntary, among the questions after the first vote, never shown)."""
import re
import uuid
from datetime import datetime

import pytest

from app import tenants
from tests.conftest import WP, remove_users

PASSWORD = 'Sterk1!wachtwoord'


def _tag():
    return uuid.uuid4().hex[:8]


def _client(app, user_id=None, lang='nl'):
    client = app.test_client()
    with client.session_transaction(base_url=WP, environ_overrides={tenants.ENVIRON_KEY: 'wp'}) as s:
        s['lang'] = lang
        if user_id:
            s['_user_id'] = str(user_id)
            s['_fresh'] = True
    return client


def _member(db, **values):
    from tests.test_tenant_isolation import _user
    with tenants.activate('wp'):
        user = _user(db)
        for key, value in values.items():
            setattr(user, key, value)
        db.session.commit()
        return user.id


def _get_user(db, user_id=None, email=None):
    from app.models import User
    with tenants.activate('wp'):
        db.session.expire_all()
        return db.session.get(User, user_id) if user_id else User.query.filter_by(email=email).first()


def _signup(client, name, **extra):
    data = {'username': name, 'email': f'{name}@example.org', 'password': PASSWORD,
            'password_confirm': PASSWORD, 'accept_rules': '1', 'confirm_age': '1'}
    data.update(extra)
    return client.post('/aanmelden', data=data, base_url=WP)


@pytest.fixture()
def no_mail(monkeypatch):
    import sys
    monkeypatch.setattr(sys.modules['app.routes.social'], '_send_verify_email', lambda *a, **k: True)


# ── The settings of the two brands ──────────────────────────────────────────

def test_global_union_keeps_what_it_had(app, client):
    from app import user_country
    with app.test_request_context('/'):
        assert user_country.required() is False and user_country.visibility() == 'never'
        assert not user_country.in_account() and user_country.privacy_text(True) is None
    page = client.get('/aanmelden').get_data(as_text=True)
    assert 'name="country"' not in page
    privacy = client.get('/privacy').get_data(as_text=True)
    assert 'We vragen in welk land je woont' not in privacy


def test_wikipolitics_requires_the_country_and_shows_it(app, wikipolitics):
    from app import user_country
    with tenants.activate('wp'), app.test_request_context('/', base_url=WP):
        assert user_country.required() is True and user_country.visibility() == 'choice_on'
        assert user_country.in_account() and user_country.default_show()


# ── Signing up ──────────────────────────────────────────────────────────────

def test_the_sign_up_of_wikipolitics_asks_the_country(app, wikipolitics, db, no_mail):
    client = _client(app)
    page = client.get('/aanmelden', base_url=WP).get_data(as_text=True)
    assert 'In welk land woon je?' in page and 'name="country"' in page and 'data-required' in page
    field = page[page.index('id="countryField"'):page.index('id="countryError"')]
    assert 'Liever niet zeggen' not in field and 'value="na"' not in field
    assert 'Toon mijn land naast mijn naam' in page and re.search(r'id="show_country"[^>]*checked', page)

    name = f'land_{_tag()}'
    response = _signup(client, name)          # no country: back to the form, no account
    assert response.status_code == 303
    assert _get_user(db, email=f'{name}@example.org') is None
    page = client.get('/aanmelden', base_url=WP).get_data(as_text=True)
    assert 'Kies het land waar je woont.' in page and 'aria-invalid="true"' in page

    response = _signup(client, name, country='DE', show_country='1')
    assert response.status_code in (302, 303)
    user = _get_user(db, email=f'{name}@example.org')
    try:
        assert user.country == 'DE' and user.show_country is True and user.country_always is False
        assert user.country_confirmed_at is not None
    finally:
        with tenants.activate('wp'):
            remove_users([user.id])


def test_an_unticked_box_keeps_the_country_hidden(app, wikipolitics, db, no_mail):
    client = _client(app)
    name = f'stil_{_tag()}'
    _signup(client, name, country='NL')
    user = _get_user(db, email=f'{name}@example.org')
    try:
        assert user.country == 'NL' and user.show_country is False
    finally:
        with tenants.activate('wp'):
            remove_users([user.id])


def test_a_country_outside_the_list_is_refused(app, wikipolitics, db, no_mail):
    response = _signup(_client(app), f'x_{_tag()}', country='XX')
    assert response.status_code == 400


def test_a_new_google_account_gives_its_country_with_its_username(app, wikipolitics, db):
    user_id = _member(db, username=f'user_{_tag()}', rules_accepted_at=None)
    client = _client(app, user_id)
    page = client.get('/kies-gebruikersnaam', base_url=WP).get_data(as_text=True)
    assert 'In welk land woon je?' in page
    name = f'goog_{_tag()}'
    response = client.post('/kies-gebruikersnaam', base_url=WP, data={
        'username': name, 'accept_rules': '1', 'confirm_age': '1', 'country': 'FR'})
    assert response.status_code in (302, 303)
    user = _get_user(db, user_id)
    try:
        assert user.username == name and user.country == 'FR' and user.country_confirmed_at is not None
        assert user.show_country is False       # the box was not sent
    finally:
        with tenants.activate('wp'):
            remove_users([user_id])


# ── The one-time step ───────────────────────────────────────────────────────

@pytest.mark.country_step
def test_an_existing_account_confirms_its_country_once(app, wikipolitics, db):
    user_id = _member(db, country='BE', show_country=False)
    client = _client(app, user_id)
    response = client.get('/gesprekken?thema=wonen', base_url=WP, headers={'Accept': 'text/html'})
    assert response.status_code == 302
    assert '/kies-land?next=' in response.headers['Location']
    step = client.get(response.headers['Location'], base_url=WP).get_data(as_text=True)
    assert 'Je land' in step and re.search(r'<option value="BE" selected>', step)
    assert not re.search(r'id="show_country"[^>]*checked', step)     # stays off until they switch it on
    answer = client.post('/kies-land?next=/gesprekken%3Fthema%3Dwonen', base_url=WP, data={'country': 'BE'})
    assert answer.status_code == 303 and answer.headers['Location'].endswith('/gesprekken?thema=wonen')
    user = _get_user(db, user_id)
    try:
        assert user.country == 'BE' and user.show_country is False and user.country_confirmed_at is not None
        assert client.get('/gesprekken', base_url=WP, headers={'Accept': 'text/html'}).status_code == 200
    finally:
        with tenants.activate('wp'):
            remove_users([user_id])


@pytest.mark.country_step
def test_the_step_needs_a_country_and_a_post_is_not_done_later(app, wikipolitics, db):
    user_id = _member(db)
    client = _client(app, user_id)
    response = client.post('/profiel/naamweergave', base_url=WP, data={'show_real_name': '0'})
    assert response.status_code == 302 and response.headers['Location'].endswith('/kies-land')
    answer = client.post('/kies-land', base_url=WP, data={'country': ''})
    assert answer.status_code == 303
    page = client.get('/kies-land', base_url=WP).get_data(as_text=True)
    assert 'Kies het land waar je woont.' in page
    assert _get_user(db, user_id).country_confirmed_at is None
    with tenants.activate('wp'):
        remove_users([user_id])


@pytest.mark.country_step
def test_demo_accounts_skip_the_step(app, wikipolitics, db):
    from app.brand_demo import DEMO_DOMAIN
    name = f'demo_{_tag()}'
    user_id = _member(db, email=f'{name}@{DEMO_DOMAIN}')
    from app import user_country
    with tenants.activate('wp'), app.test_request_context('/', base_url=WP):
        from app.models import User
        assert not user_country.needs_step(db.session.get(User, user_id))
    with tenants.activate('wp'):
        remove_users([user_id])


@pytest.mark.country_step
def test_global_union_has_no_step(app, db, client):
    from tests.test_tenant_isolation import _user
    gu_user = _user(db)
    with client.session_transaction() as s:
        s['_user_id'] = str(gu_user.id)
        s['_fresh'] = True
    assert client.get('/gesprekken', headers={'Accept': 'text/html'}).status_code == 200
    remove_users([gu_user.id])


# ── The profile and the voluntary questions ─────────────────────────────────

def test_the_profile_changes_the_country_but_never_empties_it(app, wikipolitics, db):
    user_id = _member(db, country='NL', show_country=True, country_confirmed_at=datetime.utcnow())
    client = _client(app, user_id)
    page = client.get('/profile', base_url=WP).get_data(as_text=True)
    assert 'id="guCountry"' in page and '<option value="NL" selected>' in page
    assert client.post('/profiel/land', base_url=WP, data={'country': ''}).status_code == 303
    assert _get_user(db, user_id).country == 'NL'
    client.post('/profiel/land', base_url=WP, data={'country': 'AT'})
    user = _get_user(db, user_id)
    try:
        assert user.country == 'AT' and user.show_country is False      # the box was not ticked
    finally:
        with tenants.activate('wp'):
            remove_users([user_id])


def test_the_voluntary_questions_leave_the_country_to_the_account(app, wikipolitics, db):
    from app import participants
    from app.models import User
    user_id = _member(db, country='NL', show_country=True)
    with tenants.activate('wp'), app.test_request_context('/', base_url=WP):
        user = db.session.get(User, user_id)
        assert participants.form_context(user, 'nl')['ask_country'] is False
        participants.save(user, {'birth_year': '1990', 'gender': 'f', 'education': '', 'country': 'DE'})
        assert user.country == 'NL'
        participants.clear(user)
        assert user.country == 'NL'
        db.session.rollback()
        remove_users([user_id])


def test_global_union_keeps_the_country_among_the_voluntary_questions(app, db):
    from app import participants
    from tests.test_tenant_isolation import _user
    user = _user(db)
    with app.test_request_context('/'):
        assert participants.form_context(user, 'nl')['ask_country'] is True
        participants.save(user, {'birth_year': '', 'gender': '', 'education': '', 'country': 'DE'})
        assert user.country == 'DE'
        participants.clear(user)
        assert user.country is None
    db.session.rollback()
    remove_users([user.id])


# ── Next to the name ────────────────────────────────────────────────────────

def test_the_country_follows_the_name(app, wikipolitics, db):
    from app import issues
    from app.models import User
    title = f'Landtest {_tag()}'
    shown = _member(db, country='DE', show_country=True)
    hidden = _member(db, country='FR', show_country=False)
    with tenants.activate('wp'):
        issue = issues.create({'title': title, 'intro': 'Een inleiding.', 'kind': 'online',
                               'support_threshold': 2}, db.session.get(User, shown), lang='nl')
        db.session.commit()
        issue_id = issue.id
    try:
        page = _client(app).get(f'/vraagstuk/{issue_id}', base_url=WP).get_data(as_text=True)
        assert '<abbr title="Duitsland" aria-hidden="true">DE</abbr><span class="gu-sr-only">Duitsland</span>' in page
        overview = _client(app).get(f'/gesprekken?q={title.split()[-1]}', base_url=WP).get_data(as_text=True)
        assert re.search(r'ingebracht door @\w+ <span class="gu-country"><span aria-hidden="true">·</span> '
                         r'<abbr title="Duitsland" aria-hidden="true">DE</abbr>', overview)
        with tenants.activate('wp'), app.test_request_context('/', base_url=WP):
            from app import user_country
            assert user_country.tag(db.session.get(User, hidden)) is None
    finally:
        with tenants.activate('wp'):
            from app.models import Issue
            issues.purge(db.session.get(Issue, issue_id))
            db.session.commit()
            remove_users([shown, hidden])


def test_the_choice_under_always(app, wikipolitics, db, monkeypatch):
    """Under 'always' a new account shows its country without a choice; an account from before
    keeps its checkbox."""
    from app import user_country
    from app.models import User
    monkeypatch.setattr(user_country, 'visibility', lambda: 'always')
    old = _member(db, country='NL', show_country=False)
    with tenants.activate('wp'), app.test_request_context('/', base_url=WP):
        new = User(username=f'n_{_tag()}', email=f'n_{_tag()}@example.org', password_hash='x')
        assert not user_country.offers_choice(None)
        user_country.apply_new(new, 'NL', None)
        assert new.show_country is True and new.country_always is True
        before = db.session.get(User, old)
        assert user_country.offers_choice(before) and not user_country.shown(before)
        remove_users([old])


# ── The privacy statement ───────────────────────────────────────────────────

@pytest.mark.parametrize('lang, text', [
    ('nl', 'We vragen in welk land je woont. Dat is verplicht. Anderen zien het naast je naam, tenzij je dat in '
           'je profiel uitzet.'),
    ('nl', 'Je kunt je land altijd wijzigen in je profiel.'),
    ('en', 'We ask which country you live in. That is required. Others see it next to your name, unless you '
           'switch that off in your profile.'),
    ('de', 'Du kannst dein Land jederzeit in deinem Profil ändern.'),
    ('es', 'Puedes cambiar tu país en cualquier momento en tu perfil.'),
    ('fr', 'Vous pouvez toujours modifier votre pays dans votre profil.'),
])
def test_the_privacy_statement_of_wikipolitics_names_the_country(app, wikipolitics, lang, text):
    page = _client(app, lang=lang).get('/privacy', base_url=WP).get_data(as_text=True)
    assert text in ' '.join(page.split())


@pytest.mark.parametrize('required, seen, expected', [
    (True, 'never', 'Nobody else sees it.'),
    (True, 'choice_off', 'Others only see it next to your name if you switch that on in your profile.'),
    (True, 'always', 'That is required. Others see it next to your name.'),
    (False, 'choice_on', 'That is voluntary. Others see it next to your name, unless'),
    (False, 'always', 'If you fill it in, others see it next to your name.'),
])
def test_a_fixed_paragraph_per_combination(app, monkeypatch, required, seen, expected):
    from app import user_country
    monkeypatch.setattr(user_country, 'required', lambda: required)
    monkeypatch.setattr(user_country, 'visibility', lambda: seen)
    with app.test_request_context('/'):
        from flask_babel import force_locale
        with force_locale('en'):
            text = user_country.privacy_text(True)
    assert expected in text and text.endswith('You can always change your country in your profile.')
    assert 'totals per country' in text
