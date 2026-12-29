import secrets

from datetime import datetime, timezone

from flask import Blueprint, render_template, redirect, url_for, flash, request, session, jsonify, current_app, abort
from markupsafe import escape
from flask_babel import gettext
from flask_login import logout_user, login_required, current_user
from itsdangerous import URLSafeTimedSerializer, SignatureExpired, BadSignature

from sqlalchemy.exc import IntegrityError

from app import tenants
from app import db, bcrypt, limiter, oauth, i18n, sessions, user_country
from app.forms import (LoginForm, WachtwoordVergetenForm, WachtwoordResetForm,
                       KiesGebruikersnaamForm, DeleteAccountForm,
                       VerifyResendForm, ForumActionForm)
from app.mail import send_email, with_home_footer
from app.models import User
from app.utils import (real_client_ip, MAIL_GLOBAL_RATE_LIMIT, MAIL_GLOBAL_SCOPE, _send_verify_email,
                       _password_strong, _stash_form_state, _pop_form_state, mail_global_key,
                       is_username_valid_format, is_username_blacklisted, is_username_available,
                       pop_return, remember_return, safe_next)

auth = Blueprint("auth", __name__)


# ── Wachtwoord reset helpers ─────────────────────────────────────────────────

def _make_reset_token(email):
    s = URLSafeTimedSerializer(tenants.secret())
    return s.dumps(email, salt='password-reset')


def _verify_reset_token(token):
    s = URLSafeTimedSerializer(tenants.secret())
    try:
        email, issued_at = s.loads(
            token, salt='password-reset', max_age=3600, return_timestamp=True
        )
        return email, issued_at, None
    except SignatureExpired:
        return None, None, 'expired'
    except BadSignature:
        return None, None, 'invalid'


def _send_reset_email(user, reset_url, lang):
    # In the language of the request (lang), Dutch when unknown.
    with i18n.force(lang):
        site = tenants.setting('SITE_NAME')
        # TRANSLATORS: subject of the mail to reset a password; %(site)s is the name of the platform.
        subject = gettext('%(site)s: reset your password', site=site)
        # gettext outside the f-strings, so pybabel extract finds the msgids.
        lines = (gettext('Hi %(name)s,', name=user.first_name),
                 gettext('You requested a password reset. Click the link below to choose a new password:'),
                 gettext('This link expires in 1 hour.'),
                 gettext('If you did not request this, you can safely ignore this email.'))
        html = (
            f"<p>{lines[0]}</p>"
            f"<p>{lines[1]}</p>"
            f"<p><a href='{reset_url}'>{reset_url}</a></p>"
            f"<p>{lines[2]}</p>"
            f"<p>{lines[3]}</p>"
            f"<p>{escape(site)}</p>"
        )
    ok = send_email(user.email, subject, with_home_footer(html, lang))
    if not ok:
        current_app.logger.error(
            f"Wachtwoord-reset e-mail naar {user.email} mislukt."
        )
    return ok


# ── Routes ───────────────────────────────────────────────────────────────────

@auth.route("/register")
def register():
    return redirect(url_for("social.aanmelden"))


@auth.route("/login", methods=["GET", "POST"])
@limiter.limit("5 per minute", methods=["POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("main.index"))
    remember_return(request.args.get("next"))
    form = LoginForm()
    login_error = False
    # Gevuld i.p.v. ingelogd wanneer credentials kloppen maar het account nog
    # niet bevestigd is (Blokker 1). Step 1o4: login.html shows a small error
    # message at the top of the content (no window), with the resend button.
    unverified_email = None
    if form.validate_on_submit():
        user = User.query.filter_by(email=form.email.data.lower().strip()).first()
        if user and not user.is_deleted and bcrypt.check_password_hash(user.password_hash, form.password.data):
            if not user.verified:
                unverified_email = user.email
            else:
                lang = i18n.current()
                back = pop_return()
                session.clear()
                session['lang'] = lang
                sessions.login(user)
                return redirect(safe_next(request.args.get("next"), back or url_for("main.index")))
        else:
            login_error = True
    return render_template("login.html", form=form, login_error=login_error,
                           unverified_email=unverified_email)


@auth.route('/wachtwoord-vergeten', methods=['GET', 'POST'])
# Smalste limiet (per-IP) dichtst bij def, gedeelde limiet daarboven — zie
# de uitgebreide toelichting bij /uitnodiging in social.py. Zonder deze
# volgorde verhoogt een verzoek dat al door de per-route-limiet geblokkeerd
# wordt, alsnog de gedeelde teller. methods=["POST"] op allebei: de GET
# hieronder rendert alleen het formulier en verstuurt niets.
@limiter.shared_limit(MAIL_GLOBAL_RATE_LIMIT, MAIL_GLOBAL_SCOPE, key_func=mail_global_key, methods=["POST"])
@limiter.limit("3 per hour", methods=["POST"])
def wachtwoord_vergeten():
    if current_user.is_authenticated:
        return redirect(url_for('main.index'))
    lang = i18n.current()
    form = WachtwoordVergetenForm()
    is_xhr = request.headers.get('X-Requested-With') == 'XMLHttpRequest'

    if request.method == 'POST':
        if form.validate_on_submit():
            email = form.email.data.strip().lower()
            user = User.query.filter_by(email=email).first()
            if user:
                reset_url = tenants.external_url('auth.wachtwoord_reset', token=_make_reset_token(email))
                mail_ok = _send_reset_email(user, reset_url, lang)
                if not mail_ok:
                    flash(
                        gettext('Failed to send email. Please try again later.'),
                        'error'
                    )
                    if is_xhr:
                        return jsonify({'ok': False})
                    return redirect(url_for('auth.wachtwoord_vergeten'), code=303)
            if is_xhr:
                return jsonify({'ok': True})
            # PRG: 'sent' is hier een eenmalig succes-signaal, geen veldfout —
            # zelfde form_state-mechanisme als de andere formulieren, alleen
            # met een ander soort payload.
            _stash_form_state("wachtwoord_vergeten", {"sent": True})
            return redirect(url_for('auth.wachtwoord_vergeten'), code=303)

        if is_xhr:
            # 422 i.p.v. de vorige (impliciete) 200 — consistent met de
            # andere XHR-paden in dit project.
            return jsonify({'ok': False, 'error': 'invalid_form'}), 422
        return redirect(url_for('auth.wachtwoord_vergeten'), code=303)

    errors, _unused = _pop_form_state("wachtwoord_vergeten")
    return render_template('wachtwoord_vergeten.html', sent=errors.get("sent", False), form=form)


@auth.route('/wachtwoord-reset/<token>', methods=['GET', 'POST'])
def wachtwoord_reset(token):
    if current_user.is_authenticated:
        return redirect(url_for('main.index'))
    lang = i18n.current()
    email, issued_at, token_error = _verify_reset_token(token)
    if not email:
        if token_error == 'expired':
            current_app.logger.info("Verlopen wachtwoord-reset token gebruikt (geen aanval).")
        else:
            current_app.logger.warning("Ongeldig of geforgeerd wachtwoord-reset token.")
        return render_template('wachtwoord_reset.html', token_invalid=True, token=token)
    user = User.query.filter_by(email=email).first_or_404()
    # Token ongeldig als het wachtwoord ná uitgifte al is gewijzigd.
    # issued_at van itsdangerous 2.2+ is timezone-aware; password_changed_at is naive.
    # Strip tzinfo zodat de vergelijking niet crasht.
    if user.password_changed_at and issued_at:
        issued_naive = issued_at.replace(tzinfo=None) if issued_at.tzinfo else issued_at
        if user.password_changed_at > issued_naive:
            return render_template('wachtwoord_reset.html', token_invalid=True, token=token)
    form = WachtwoordResetForm()
    # Expliciet, los van WTForms' .errors berekend — zo kan er nooit een ruwe,
    # onvertaalde validator-sleutel op het scherm belanden (zie ook profile.py
    # en social.py: dezelfde aanpak, voor identiek gedrag over alle drie de
    # wachtwoordbevestigings-formulieren).
    if form.validate_on_submit():
        pw = form.password.data
        user.password_hash = bcrypt.generate_password_hash(pw).decode('utf-8')
        user.password_changed_at = datetime.now(timezone.utc).replace(tzinfo=None)
        db.session.commit()
        session.clear()
        session['lang'] = lang
        sessions.login(user)
        flash(
            gettext('Password changed. You are now logged in.'),
            'success'
        )
        return redirect(url_for('main.index'))
    elif form.is_submitted():
        pw = form.password.data or ""
        pw_confirm = form.password_confirm.data or ""
        password_weak = bool(pw and not _password_strong(pw))
        password_mismatch = bool(pw_confirm and pw != pw_confirm)
        # PRG: geen wachtwoorden bewaren (die zijn hier niet eens onderdeel van
        # form_data), alleen de foutvlaggen — dan 303 terug naar dezelfde
        # reset-URL zodat 'back'/'refresh' geen POST-resubmit-melding geeft.
        _stash_form_state("wachtwoord_reset", {
            "password_weak": password_weak,
            "password_mismatch": password_mismatch,
        })
        return redirect(url_for('auth.wachtwoord_reset', token=token), code=303)

    errors, _unused_data = _pop_form_state("wachtwoord_reset")
    return render_template('wachtwoord_reset.html', token_invalid=False, token=token,
                           form=form, password_weak=errors.get("password_weak", False),
                           password_mismatch=errors.get("password_mismatch", False))


GOOGLE_METADATA_URL = 'https://accounts.google.com/.well-known/openid-configuration'


def _google_credentials():
    """The client id and secret of the current brand (GOOGLE_ENV names their
    variables; gu's are in the configuration), or None without both."""
    import os
    id_name, secret_name = tenants.setting('GOOGLE_ENV')
    values = [current_app.config.get(name) or os.environ.get(name, '') for name in (id_name, secret_name)]
    return tuple(values) if all(v.strip() for v in values) else None


def google_enabled():
    """Whether the brand signs in with Google: the button and the routes."""
    return _google_credentials() is not None


def google_client():
    """The Google client of the current brand: gu's is oauth.google (its
    configuration), another brand gets one of its own; 404 without credentials."""
    credentials = _google_credentials()
    if credentials is None:
        abort(404)
    if tenants.setting('GOOGLE_ENV') == ('GOOGLE_CLIENT_ID', 'GOOGLE_CLIENT_SECRET'):
        return oauth.google
    name = f'google_{tenants.slug()}'
    if name not in oauth._registry:
        oauth.register(name=name, client_id=credentials[0], client_secret=credentials[1],
                       server_metadata_url=GOOGLE_METADATA_URL, client_kwargs={'scope': 'openid email profile'})
    return oauth.create_client(name)


@auth.route('/auth/google')
@limiter.limit("20 per minute", key_func=real_client_ip)
def auth_google():
    client = google_client()
    redirect_uri = url_for('auth.auth_google_callback', _external=True)
    return client.authorize_redirect(redirect_uri)


@auth.route('/auth/google/callback')
@limiter.limit("20 per minute", key_func=real_client_ip)
def auth_google_callback():
    client = google_client()
    lang = i18n.current()
    oauth_error = request.args.get('error')
    if oauth_error:
        current_app.logger.warning(f"Google OAuth geweigerd: {oauth_error}")
        flash(
            gettext('Google sign-in cancelled.'),
            'warning'
        )
        return redirect(url_for('auth.login'))
    try:
        token = client.authorize_access_token()
    except Exception as exc:
        current_app.logger.error(
            f"Google OAuth token-uitwisseling mislukt: {type(exc).__name__}: {exc}"
        )
        flash(
            gettext('Google sign-in failed. Please try again.'),
            'error'
        )
        return redirect(url_for('auth.login'))

    userinfo = token.get('userinfo')
    if not userinfo:
        flash(
            gettext('No user information received from Google.'),
            'error'
        )
        return redirect(url_for('auth.login'))

    email = userinfo.get('email', '').lower().strip()
    google_id = userinfo.get('sub', '')
    first_name = userinfo.get('given_name', '')
    last_name = userinfo.get('family_name', '')

    if not email:
        flash(
            gettext('No email address received from Google.'),
            'error'
        )
        return redirect(url_for('auth.login'))

    if not userinfo.get('email_verified'):
        current_app.logger.warning(
            f"Google OAuth geweigerd: e-mailadres niet geverifieerd bij Google ({email})."
        )
        flash(
            gettext('Your Google email address is not verified. Please verify it with Google first.'),
            'error'
        )
        return redirect(url_for('auth.login'))

    user = User.query.filter_by(email=email).first()
    if user:
        changed = False
        if not user.google_id:
            user.google_id = google_id
            changed = True
        # Blokker 2: Google's email_verified is hierboven al hard gecontroleerd
        # (regel ~239), dus een bestaand account dat via Google inlogt is per
        # definitie bevestigd. Zonder dit zou Blokker 1 (verificatie afdwingen
        # bij e-mail/wachtwoord-login) bestaande, legitieme Google-gebruikers
        # alsnog buitensluiten als hun 'verified' nog False stond.
        if not user.verified:
            user.verified = True
            changed = True
        if changed:
            db.session.commit()
        sessions.login(user)
        return redirect(pop_return() or url_for('main.index'))

    pw_hash = bcrypt.generate_password_hash(secrets.token_hex(32)).decode('utf-8')
    reg_lang = lang
    # Placeholder-username, zelfde 'user_'-prefixschema als de migratie-
    # backfill (_backfill_usernames) — zodat één simpele check
    # (username.startswith('user_')) overal betrouwbaar herkent dat er nog
    # een echte keuze gemaakt moet worden. Botsingskans met token_hex(6) is
    # verwaarloosbaar, maar de retry-lus maakt 'm hard in plaats van hopen.
    placeholder = f'user_{secrets.token_hex(6)}'
    while User.query.filter(db.func.lower(User.username) == placeholder.lower()).first():
        placeholder = f'user_{secrets.token_hex(6)}'
    user = User(
        username=placeholder,
        first_name=first_name or None,
        last_name=last_name or None,
        email=email,
        password_hash=pw_hash,
        google_id=google_id,
        verified=True,
        auto_translate=True if i18n.auto_translate_default(reg_lang) else None,
        lang=i18n.normalize(reg_lang),  # stored language preference
    )
    db.session.add(user)
    db.session.commit()
    sessions.login(user)
    return redirect(url_for('auth.kies_gebruikersnaam'))


@auth.route('/kies-gebruikersnaam', methods=['GET', 'POST'])
@login_required
def kies_gebruikersnaam():
    """
    Verplichte stap voor accounts met een placeholder-username (het
    'user_'-prefixschema — zie _backfill_usernames() en
    auth_google_callback()). Zolang current_user.username met 'user_'
    begint, stuurt de before_request-hook (app/__init__.py) elke andere
    pagina automatisch hierheen — deze route is dus de enige uitweg.
    """
    if not (current_user.username or '').startswith('user_'):
        return redirect(url_for('main.index'))
    form = KiesGebruikersnaamForm()
    # Nieuwe Google-accounts komen hier na registratie: dit is hun
    # aanmeldformulier, dus hier staat ook het verplichte akkoord op de
    # spelregels (forum fase A). Gegrandfatherde accounts zien het vinkje niet.
    needs_rules = current_user.rules_accepted_at is None
    if form.validate_on_submit():
        username = form.username.data.strip()
        accept_rules = request.form.get("accept_rules") == "1"
        confirm_age = request.form.get("confirm_age") == "1"
        if not username:
            errors = {"username_empty": True}   # artboard 20: its own message
        elif not is_username_valid_format(username):
            errors = {"username_format": True}
        elif is_username_blacklisted(username):
            errors = {"username_blacklisted": True}
        elif not is_username_available(username, exclude_user_id=current_user.id):
            errors = {"username_taken": True}
        else:
            errors = {}
        if needs_rules and not accept_rules:
            errors["rules"] = True
        # Artboard 20: 16 or older, required for a new account (with the rules).
        if needs_rules and not confirm_age:
            errors["age"] = True
        # 29 December 2026: a new Google account gives its country here, as at sign-up.
        asks_country = needs_rules and user_country.in_account()
        country = show_country = None
        if asks_country:
            try:
                country, show_country, country_error = user_country.parse(request.form, None)
            except ValueError:
                abort(400)
            if country_error:
                errors["country"] = True
        if errors:
            _stash_form_state("kies_gebruikersnaam", errors,
                              {"username": username, "accept_rules": accept_rules,
                               "confirm_age": confirm_age, "country": country, "show_country": show_country})
            return redirect(url_for('auth.kies_gebruikersnaam'), code=303)
        current_user.username = username
        if needs_rules:
            current_user.accept_rules()
            current_user.confirm_age()
        if asks_country:
            user_country.apply_new(current_user, country, show_country)
        try:
            db.session.commit()
        except IntegrityError:
            # Race condition, zelfde aanpak als /aanmelden.
            db.session.rollback()
            _stash_form_state("kies_gebruikersnaam", {"username_taken": True}, {"username": username})
            return redirect(url_for('auth.kies_gebruikersnaam'), code=303)
        flash(
            gettext('Username set.'),
            'success'
        )
        return redirect(pop_return() or url_for('main.index'))
    elif form.is_submitted():
        # An empty name fails the form (DataRequired): its own message (artboard 20).
        empty = not (request.form.get("username") or "").strip()
        _stash_form_state("kies_gebruikersnaam", {"username_empty" if empty else "username_format": True},
                          {"accept_rules": request.form.get("accept_rules") == "1",
                           "confirm_age": request.form.get("confirm_age") == "1"})
        return redirect(url_for('auth.kies_gebruikersnaam'), code=303)

    errors, stashed_data = _pop_form_state("kies_gebruikersnaam")
    form_data = {"username": stashed_data.get("username", ""),
                 "accept_rules": stashed_data.get("accept_rules", False),
                 "confirm_age": stashed_data.get("confirm_age", False)}
    cf = user_country.field_context(None, stashed_data.get("country"), stashed_data.get("show_country"),
                                    'country' if errors.get("country") else None) if needs_rules else None
    return render_template('kies_gebruikersnaam.html', errors=errors, form_data=form_data, form=form,
                           needs_rules=needs_rules, cf=cf)


@auth.route('/kies-land', methods=['GET', 'POST'])
@login_required
def kies_land():
    """The one-time step of a brand with COUNTRY_REQUIRED (app/user_country.py):
    a member confirms the country where they live (filled in when they gave it
    before), and goes on to the page they asked for. The before_request hook
    in app/__init__.py sends every other page here until it is done."""
    back = safe_next(request.args.get('next'), None)
    if not user_country.needs_step(current_user):
        return redirect(back or url_for('main.index'))
    form = ForumActionForm()
    if request.method == 'POST':
        if not form.validate_on_submit():
            abort(400)
        try:
            country, show, error = user_country.parse(request.form, current_user)
        except ValueError:
            abort(400)
        if error:
            _stash_form_state('kies_land', {'country': True}, {'country': country, 'show_country': show})
            return redirect(url_for('auth.kies_land', next=back), code=303)
        user_country.apply_existing(current_user, country, show)
        db.session.commit()
        return redirect(back or url_for('main.index'), code=303)
    errors, data = _pop_form_state('kies_land')
    cf = user_country.field_context(current_user, data.get('country'), data.get('show_country'),
                                    'country' if errors.get('country') else None)
    return render_template('kies_land.html', cf=cf, form=form, back=back)


@auth.route("/logout")
@login_required
def logout():
    lang = i18n.current()
    logout_user()
    session.clear()
    session['lang'] = lang
    return redirect(url_for("main.index"))


@auth.app_context_processor
def _inject_verify_resend_form():
    return {'verify_resend_form': VerifyResendForm()}


@auth.route("/verify/<token>")
@limiter.limit("10 per hour")
def verify_email(token):
    s = URLSafeTimedSerializer(tenants.secret())
    lang = i18n.current()
    try:
        email = s.loads(token, salt='email-verify', max_age=86400)
    except SignatureExpired:
        flash(
            gettext('This verification link has expired. Request a new one.'),
            "error"
        )
        return redirect(url_for('main.index'))
    except BadSignature:
        flash(
            gettext('Invalid verification link.'),
            "error"
        )
        return redirect(url_for('main.index'))

    user = User.query.filter_by(email=email).first_or_404()
    was_unverified = not user.verified
    back = pop_return()
    if tenants.setting('EVENTS'):
        back = safe_next(request.args.get('next'), back)
    if was_unverified:
        user.verified = True
        db.session.commit()
        if not current_user.is_authenticated:
            session.clear()
            session['lang'] = lang
            sessions.login(user)
        # Step 1o4: a small message at the top of the content, no window (also back at the event, step 1g).
        # TRANSLATORS: message at the top of the page after clicking the confirmation link in the email.
        flash(gettext('Email address confirmed. You are now logged in.'), 'success')
    return redirect(back or url_for('main.index'))


@auth.route("/verify/resend", methods=["POST"])
@login_required
# Smalste limiet (per-IP) dichtst bij def, gedeelde limiet daarboven — zie
# de uitgebreide toelichting bij /uitnodiging in social.py.
@limiter.shared_limit(MAIL_GLOBAL_RATE_LIMIT, MAIL_GLOBAL_SCOPE, key_func=mail_global_key)
@limiter.limit("3 per hour")
def verify_resend():
    form = VerifyResendForm()
    if not form.validate_on_submit():
        abort(400)
    lang = i18n.current()
    if current_user.verified:
        return redirect(url_for('main.index'))
    _send_verify_email(current_user, lang)
    flash(
        gettext('Verification email resent: check your inbox.'),
        "success"
    )
    return redirect(request.referrer or url_for('main.index'))


@auth.route("/verify/resend-onbevestigd", methods=["POST"])
# Smalste limiet (per-IP) dichtst bij def, gedeelde limiet daarboven — zie
# de uitgebreide toelichting bij /uitnodiging in social.py.
@limiter.shared_limit(MAIL_GLOBAL_RATE_LIMIT, MAIL_GLOBAL_SCOPE, key_func=mail_global_key)
@limiter.limit("3 per hour")
def verify_resend_onbevestigd():
    """
    Verificatiemail opnieuw versturen voor een gebruiker die NOG NIET is
    ingelogd: het pad vanuit de melding die login() toont wanneer credentials
    kloppen maar het account niet bevestigd is (Blokker 1). Bewust GEEN
    @login_required: 'verify_resend' hierboven werkt hier niet, want de
    gebruiker mag op dit punt per ontwerp nog niet ingelogd zijn.

    Reageert ALTIJD hetzelfde (ok: True) ongeacht of het account bestaat of
    al bevestigd is — zelfde anti-enumeration-aanpak als wachtwoord_vergeten().
    Step 1o5: a plain form in login.html. With JavaScript (fetch) a JSON
    answer; without JavaScript back to the login page with a small message at
    the top (the result is not visible, so R1 allows it).
    """
    xhr = request.headers.get('X-Requested-With') == 'XMLHttpRequest'
    form = VerifyResendForm()
    if not form.validate_on_submit():
        if xhr:
            return jsonify({'ok': False}), 400
        abort(400)
    lang = i18n.current()
    email = (request.form.get('email') or '').strip().lower()
    user = User.query.filter_by(email=email).first()
    if user and not user.verified:
        _send_verify_email(user, lang)
    if xhr:
        return jsonify({'ok': True})
    # TRANSLATORS: message at the top of the login page after the confirmation email was sent again.
    flash(gettext('Confirmation email resent.'), 'success')
    return redirect(url_for('auth.login'), code=303)


@auth.route("/account/verwijderen", methods=["POST"])
@login_required
def account_verwijderen():
    form = DeleteAccountForm()
    if not form.validate_on_submit():
        abort(400)
    lang = i18n.current()
    if current_user.is_admin:
        flash(
            gettext('Admin accounts cannot be deleted.'),
            "error"
        )
        return redirect(url_for("profile.profile"))

    # Anonymise instead of wiping (privacy statement): the account row stays
    # without anything personal, so contributions, facts, proposals, votes and
    # likes keep working under deleted_label(). Login becomes impossible.
    try:
        from app import users
        user = db.session.get(User, current_user.id)
        users.anonymise(user, actor=user, reason='self')
        db.session.commit()
    except Exception:
        db.session.rollback()
        flash(
            gettext('An error occurred. Please try again.'),
            "error"
        )
        return redirect(url_for("profile.profile"))

    logout_user()
    session.clear()
    session['lang'] = lang

    flash(
        gettext('Your account has been deleted.'),
        "success"
    )
    return redirect(url_for("main.index"))
