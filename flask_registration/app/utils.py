import hmac
import ipaddress
import os
import re
from urllib.parse import urlparse
from markupsafe import escape, Markup
from flask import url_for, session, request
from itsdangerous import URLSafeTimedSerializer
from app import tenants

_URL_RE = re.compile(r'(https?://[^\s<>"\']+)', re.IGNORECASE)


# ── Echt client-IP (sleutel voor de rate limiter en de logs) ───────────────
#
# Productieketen: bezoeker -> Cloudflare -> Render -> gunicorn. Het socket-
# adres (REMOTE_ADDR) is daar een proxy, en X-Forwarded-For is (deels) door de
# client zelf aan te leveren. Daarom vertrouwen we alleen Cloudflare's
# CF-Connecting-IP, en dat alleen als het verzoek bewijsbaar via Cloudflare
# kwam:
#
#   * Cloudflare (Rules > Transform Rules > Modify Request Header) zet op elk
#     verzoek de header X-GU-Origin-Verify met een geheime waarde.
#   * Render krijgt dezelfde waarde als omgevingsvariabele ORIGIN_VERIFY_SECRET.
#
# Met secret: juiste header + CF-Connecting-IP -> dat IP; anders (direct op
# *.onrender.com, header mogelijk vervalst) het ruwe socket-adres.
# Zonder secret (hardening nog niet ingesteld): CF-Connecting-IP als die er
# is, anders het ruwe socket-adres.
ORIGIN_VERIFY_HEADER = 'X-GU-Origin-Verify'


def _socket_ip():
    """Het ruwe verbindingsadres. ProxyFix bewaart het origineel voordat hij
    REMOTE_ADDR eventueel herschrijft; dat gebruiken we als het er is."""
    orig = request.environ.get('werkzeug.proxy_fix.orig') or {}
    return orig.get('REMOTE_ADDR') or request.environ.get('REMOTE_ADDR') or '127.0.0.1'


def _valid_ip(value):
    value = (value or '').strip()
    try:
        ipaddress.ip_address(value)
    except ValueError:
        return None
    return value


def real_client_ip():
    """Het IP van de bezoeker; zie de toelichting hierboven."""
    secret = os.environ.get('ORIGIN_VERIFY_SECRET', '')
    cf_ip = _valid_ip(request.headers.get('CF-Connecting-IP'))
    if secret:
        given = request.headers.get(ORIGIN_VERIFY_HEADER, '')
        if cf_ip and hmac.compare_digest(given.encode('utf-8'), secret.encode('utf-8')):
            return cf_ip
        return _socket_ip()
    return cf_ip or _socket_ip()


def safe_next(target, fallback):
    """Geef `target` terug als het een pad binnen de eigen site is, anders
    `fallback`. Tegen open redirects via een next-veld of -parameter.

    Alleen een pad dat met precies één "/" begint mag. Geweigerd: lege
    waarden, "//host" en "///host" (protocol-relatief), elke backslash
    (browsers lezen "/\\host" als "//host"), witruimte en stuurtekens, en
    alles met een scheme of host volgens urlparse.
    """
    if not target or not isinstance(target, str):
        return fallback
    if not target.startswith('/') or target.startswith('//'):
        return fallback
    if '\\' in target or any(c.isspace() or ord(c) < 32 or ord(c) == 127 for c in target):
        return fallback
    parsed = urlparse(target)
    if parsed.scheme or parsed.netloc:
        return fallback
    return target

# ── Username-validatie (pseudoniem-model, fase 1) ────────────────────────────
#
# Herbruikbaar op meerdere plekken: registratie, de blur-check, toekomstige
# moderator-wijzigingen van een username, en de migratie-backfill.
USERNAME_BLACKLIST = {"admin", "administrator", "moderator", "beheerder", "mod"}
_USERNAME_RE = re.compile(r'^[A-Za-z0-9_-]{3,20}$')


def is_username_valid_format(username):
    return bool(_USERNAME_RE.match(username or ""))


def is_username_blacklisted(username):
    """Exacte match, hoofdletter-ongevoelig — geen substring-matching."""
    return (username or "").strip().lower() in USERNAME_BLACKLIST


def is_username_available(username, exclude_user_id=None):
    """Hoofdletter-ongevoelige uniciteitscheck tegen bestaande gebruikers."""
    from app import db
    from app.models import User
    q = User.query.filter(db.func.lower(User.username) == (username or "").lower())
    if exclude_user_id:
        q = q.filter(User.id != exclude_user_id)
    return q.first() is None


def _short_label(url):
    """Return domain without www. prefix, truncated to 15 chars, plus '...'."""
    try:
        host = urlparse(url).netloc or url
    except Exception:
        host = url
    if host.startswith('www.'):
        host = host[4:]
    return host[:15] + '...'


def linkify(text):
    """Convert bare URLs in text to clickable <a> links. HTML-safe."""
    if not text:
        return Markup('')
    parts = _URL_RE.split(text)
    result = []
    for i, part in enumerate(parts):
        if i % 2 == 1:
            href = str(escape(part))
            label = str(escape(_short_label(part)))
            result.append(
                f'<a href="{href}" target="_blank" rel="noopener noreferrer">{label}</a>'
            )
        else:
            result.append(str(escape(part)))
    return Markup(''.join(result))


# ── Wachtwoord validatie (gedeeld door auth en social) ───────────────────────

_SPECIAL = re.compile(r'[^A-Za-z0-9]')


def _password_strong(pw):
    return (
        len(pw) >= 8 and
        len(pw.encode('utf-8')) <= 72 and  # bcrypt kapt stil af op 72 bytes
        bool(re.search(r'[A-Z]', pw)) and
        bool(re.search(r'[0-9]', pw)) and
        bool(_SPECIAL.search(pw))
    )


# ── PRG (Post/Redirect/Get) form-state ──────────────────────────────────────
#
# Een eenmalig-poppen-patroon in de sessie, voor formuliervalidatie: na een mislukte POST bewaren
# we fouten + niet-gevoelige old-input één GET lang, redirecten (303), en de
# GET popt het weer. Zo blijft de rest van de request-cyclus — inline rode
# velden, scroll-naar-fout, blur-JS — precies zoals bij de oude in-place
# render, alleen zonder dat de laatste geschiedenis-entry een POST is (wat
# de "Confirm Form Resubmission"-melding bij back/refresh veroorzaakte).

def mark_saved(form_key):
    """Step 1r (C1): this form was saved and the page shows it again: "Saved"
    next to its button, also without JavaScript (once, after the redirect)."""
    session['saved_form'] = form_key


def saved_form():
    """The form saved just before this page (popped once per request, the
    first time a template asks), or None."""
    from flask import request
    key = 'guf.saved_form'
    if key not in request.environ:
        request.environ[key] = session.pop('saved_form', None)
    return request.environ[key]


def _stash_form_state(form_key, errors, data=None):
    """Bewaar validatiefouten + old input (nooit wachtwoorden!) voor form_key."""
    session['form_state'] = {'form': form_key, 'errors': errors, 'data': data or {}}


def _pop_form_state(form_key):
    """
    Haal de eenmalige state voor form_key op. Popt ONVOORWAARDELIJK (ook als
    er niets voor form_key klaarstond) zodat state van een ander formulier
    nooit blijft hangen of op het verkeerde scherm verschijnt.
    """
    state = session.pop('form_state', None)
    if not state or state.get('form') != form_key:
        return {}, {}
    return state.get('errors', {}), state.get('data', {})


def _pop_form_state_if(form_key):
    """Like _pop_form_state, but only takes the state when it belongs to
    form_key; otherwise it stays for the next _pop_form_state on the page."""
    state = session.get('form_state')
    if not state or state.get('form') != form_key:
        return {}, {}
    return _pop_form_state(form_key)


# ── Gedeelde globale mail-rate-limit (gedeeld door auth en social) ─────────
#
# Structureel vangnet bovenop de bestaande per-route- en per-IP-limieten:
# welk formulier een bot ook vindt (feedback, uitnodiging, aanmelden,
# wachtwoord-vergeten, verificatiemail opnieuw versturen — elke route die
# send_email() aanroept), ze delen allemaal deze ENE teller. Toegepast via
# @limiter.shared_limit(...) (niet .limit()!) op elke route: .limit() zou
# de scope stilzwijgend per endpoint uitsplitsen (elke route krijgt dan
# alsnog zijn EIGEN teller, ondanks de vaste key_func hieronder) — pas
# .shared_limit() met een vaste scope-string maakt 'm écht route-
# onafhankelijk. Vaste key_func (dus geen per-IP-sleutel) maakt 'm ook
# IP-onafhankelijk. Samen: "max X mail-triggerende requests per uur over de
# HELE app", ongeacht welke route of welk IP.
MAIL_GLOBAL_RATE_LIMIT = "30 per hour"
MAIL_GLOBAL_SCOPE = "mail-global"


def mail_global_key():
    return "mail-global"


# ── E-mail verificatie (gedeeld door auth en social) ────────────────────────

def _make_verify_token(email, secret_key=None):
    s = URLSafeTimedSerializer(secret_key or tenants.secret())
    return s.dumps(email, salt='email-verify')


def _send_verify_email(user, lang, secret_key=None, next_path=None):
    from app.mail import send_email, with_home_footer
    token = _make_verify_token(user.email, secret_key)
    # Events step 1g: the link brings you back to the event you signed up from,
    # also in another browser (only an internal path; see verify_email).
    next_path = safe_next(next_path, None)
    verify_url = (tenants.external_url('auth.verify_email', token=token, next=next_path) if next_path
                  else tenants.external_url('auth.verify_email', token=token))
    from flask_babel import gettext
    from app import i18n
    # In the language of the request (lang), Dutch when unknown.
    with i18n.force(lang):
        site = tenants.setting('SITE_NAME')
        # TRANSLATORS: subject of the mail to confirm an email address; %(site)s is the name of the platform.
        subject = gettext('%(site)s: confirm your email', site=site)
        # gettext outside the f-strings, so pybabel extract finds the msgids.
        lines = (gettext('Hi %(name)s,', name=user.first_name),
                 gettext('Please confirm your email address by clicking the link below:'),
                 gettext('This link expires in 24 hours.'),
                 gettext('If you did not create an account, you can ignore this email.'))
        html = (
            f"<p>{lines[0]}</p>"
            f"<p>{lines[1]}</p>"
            f"<p><a href='{verify_url}'>{verify_url}</a></p>"
            f"<p>{lines[2]}</p>"
            f"<p>{lines[3]}</p>"
            f"<p>{escape(site)}</p>"
        )
    send_email(user.email, subject, with_home_footer(html, lang))


# Events step 1g (K15): whoever comes from an event page or an issue of an
# event to log in or sign up returns there afterwards, also through the
# steps of confirming the email address and choosing a username. Only an
# internal path (safe_next); only with EVENTS on.
RETURN_KEY = 'return_to'


def remember_return(target, always=False):
    """Keep `target` (a ?next=) in the session when it is an internal path.
    Only with EVENTS on, unless `always` (the page to come back to after the
    session ran out, app/sessions.py, also for signing in with Google)."""
    from flask import current_app, session
    if not always and not tenants.setting('EVENTS'):
        return
    path = safe_next(target, None)
    if path:
        session[RETURN_KEY] = path


def pop_return():
    """The kept path (once), or None."""
    from flask import session
    return safe_next(session.pop(RETURN_KEY, None), None)


# After signing in: the path someone is sent back to. When this account may not
# open it (403), they go to the homepage instead (app/__init__.py).
LANDING_KEY = 'landing'
# Steps between signing in and that page; they do not use it up.
_LANDING_STEPS = {'auth.kies_gebruikersnaam', 'auth.kies_land'}


def land_on(path):
    """Right after signing in: where to, `path` (already safe) or the homepage."""
    from flask import session, url_for
    session.pop(LANDING_KEY, None)
    if not path:
        return url_for('main.index')
    session[LANDING_KEY] = path
    return path


def landing_refused(response):
    """after_request: the first page after signing in that this account may not
    open (403) becomes a redirect to the homepage. Any other page shown in
    between uses the kept path up. Only a redirect to our own homepage, never
    to the kept path."""
    from flask import redirect, request, session, url_for
    from app import sessions
    kept = session.get(LANDING_KEY)
    if kept is None or request.method != 'GET' or request.endpoint in (None, 'static') or sessions.is_background():
        return response
    if request.full_path.rstrip('?') == kept.split('#')[0].rstrip('?'):
        session.pop(LANDING_KEY)
        if response.status_code == 403:
            home = redirect(url_for('main.index'))
            home.headers['Cache-Control'] = 'no-store'
            return home
    elif response.status_code == 200 and request.endpoint not in _LANDING_STEPS:
        session.pop(LANDING_KEY)
    return response
