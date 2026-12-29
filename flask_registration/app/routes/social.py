from datetime import date, datetime, timezone

from flask import Blueprint, render_template, redirect, url_for, flash, request, session, current_app, jsonify, abort
from flask_babel import gettext
from flask_login import current_user, login_required

from sqlalchemy.exc import IntegrityError

from app import tenants
from app import db, bcrypt, limiter, i18n, user_country
from app.forms import FeedbackForm, InvitationForm, AanmeldenForm
from app.mail import send_email, with_home_footer
from app.models import User
from app.utils import (MAIL_GLOBAL_RATE_LIMIT, MAIL_GLOBAL_SCOPE, _password_strong, remember_return,
                       _send_verify_email, _stash_form_state, _pop_form_state,
                       is_username_valid_format, is_username_blacklisted,
                       is_username_available, mail_global_key)

social = Blueprint("social", __name__)


# ── TIJDELIJKE bypass e-mailverificatie (Resend-maandquotum bereikt) ────────
# Reden: gastgebruikerstest op 2026-09-08, Resend kan geen mails meer
# versturen (quotum op). Nieuwe accounts worden t/m _VERIFY_BYPASS_DEADLINE
# direct als geverifieerd aangemaakt, zonder verificatiemail-poging, zodat
# gasten meteen kunnen inloggen.
#
# Bewust een harde datum in code i.p.v. een env-var: een env-var kan na de
# test vergeten worden teruggezet, deze grens niet — na de deadline werkt
# alles vanzelf weer normaal.
#
# Andere mail-afhankelijke flows (wachtwoord-vergeten, verificatiemail
# opnieuw versturen) zijn hier bewust NIET in meegenomen — die blijven
# gewoon proberen te versturen en falen zolang het quotum op is. Geaccepteerd
# voor deze test.
#
# OPRUIMEN: zodra _VERIFY_BYPASS_DEADLINE gepasseerd is, is de bypass-tak in
# aanmelden() (en deze constante + de twee helpers eronder) dode code — mag
# in een latere sessie weg.
_VERIFY_BYPASS_DEADLINE = date(2026, 9, 8)  # t/m einde van deze dag (UTC)


def _today_utc():
    """Losse functie i.p.v. een inline datetime.now()-aanroep, zodat tests
    'vandaag' kunnen simuleren via monkeypatch — zonder de systeemklok aan
    te raken."""
    return datetime.now(timezone.utc).date()


def _verify_bypass_active():
    return _today_utc() <= _VERIFY_BYPASS_DEADLINE


@social.app_context_processor
def _inject_social_forms():
    return {'feedback_form': FeedbackForm(), 'invitation_form': InvitationForm()}


@social.route("/uitnodiging", methods=["POST"])
# @login_required vóór de rate-limit-decorators (dus buitenste wrapper,
# loopt als eerste): een niet-ingelogde aanvrager wordt meteen naar de
# loginpagina gestuurd zonder ooit de limiter aan te raken. Zo verbruikt
# anonieme bottraffic geen budget van de rate limits hieronder (die immers
# nu alleen nog voor ingelogde leden gelden).
@login_required
# Volgorde van de drie limieten hieronder is BEWUST: smalste (dus de
# limiet die het snelst/goedkoopst een misbruiker afwijst) dichtst bij
# def, breedste bovenaan. Flask-Limiter evalueert decorators van binnen
# naar buiten (dichtst-bij-def eerst) en stopt bij de eerste overschrijding
# (fail_on_first_breach, standaard) — dus een verzoek dat al door de
# per-IP-limiet wordt geblokkeerd, raakt de bredere lagen daarboven nooit
# meer aan. Zonder deze volgorde verhoogt een reeds-geblokkeerd verzoek
# gewoon de bredere tellers, en verbruikt een bot die op de per-IP-limiet
# stukloopt alsnog het budget van álle andere mail-routes (empirisch
# bevestigd — zie tests/test_mail_global_ratelimit.py). Dit is industry
# best practice bij gelaagde rate limits (vgl. APISIX: "a request
# rejected by any plugin does not consume quota in subsequent plugins").
#
# Structureel vangnet over de HELE app heen (zie app/utils.py:mail_global_key):
# gedeeld met /feedback, /aanmelden, /wachtwoord-vergeten en de
# verify-resend-routes — welk mail-formulier een misbruiker ook vindt, het
# totaal aantal verstuurde mails per uur kan nooit boven deze ene grens uit.
@limiter.shared_limit(MAIL_GLOBAL_RATE_LIMIT, MAIL_GLOBAL_SCOPE, key_func=mail_global_key)
# Globale (niet per-IP) vangnet, alleen voor déze route: een bot die met
# IP-rotatie werkt omzeilt de per-IP-limiet hieronder, maar deelt met alle
# andere aanvragers op /uitnodiging deze ene gedeelde teller. Persistente
# SQL-backed opslag (zie app/rate_limit_storage.py) — overleeft dus ook een
# container-herstart.
@limiter.limit("20 per hour", key_func=lambda: "uitnodiging-global")
@limiter.limit("5 per hour")
def uitnodiging():
    lang = request.form.get('lang', i18n.current())
    form = InvitationForm()
    if not form.validate_on_submit():
        if form.csrf_token.errors:
            abort(400)
        flash(
            gettext('Please enter a valid email address.'),
            "error"
        )
        return redirect(url_for("main.index"))

    # Honeypot: bots vullen dit verborgen veld vaak automatisch in, mensen
    # zien het nooit. Doe stil alsof het gelukt is — geen mail versturen,
    # geen foutmelding — zodat bots niet leren dat ze gefilterd worden.
    # Zelfde patroon als /feedback en /aanmelden.
    if request.form.get('website', '').strip():
        flash(
            gettext('Invitation sent.'),
            "success"
        )
        return redirect(url_for("main.index"))

    invite_email = form.invite_email.data.strip()
    invite_message = (form.invite_message.data or '').strip()

    register_url = tenants.external_url('social.aanmelden')
    # Geen fallback meer nodig: @login_required hierboven garandeert dat
    # current_user hier altijd een ingelogde gebruiker is.
    sender_name = f"{current_user.first_name} {current_user.last_name}"

    # In the inviter's language at the moment of sending (form or session).
    with i18n.force(lang):
        site = tenants.setting('SITE_NAME')
        # TRANSLATORS: subject of the invitation mail; %(site)s is the name of the platform.
        subject = gettext('Invitation: join the %(site)s conversation', site=site)
        if tenants.has_feature('think_tank'):
            # TRANSLATORS: in the invitation mail; %(site)s is the name of the platform (a think tank).
            pitch = gettext('%(sender)s invites you to join %(site)s, a think tank exploring whether the '
                            'success of the European Union can be replicated worldwide.', sender=sender_name, site=site)
        else:
            # TRANSLATORS: in the invitation mail of a platform without a pitch of its own; %(site)s is its name.
            pitch = gettext('%(sender)s invites you to join the conversation on %(site)s.', sender=sender_name, site=site)
        body = gettext('Hi,') + "\n\n" + pitch + "\n\n"
        if invite_message:
# TRANSLATORS: in the invitation mail, above the message of the sender; %(sender)s is their name. fr: %(sender)s brings its own "de" or "d'" (fr_of), so leave "de" out before it.
            body += gettext('Personal message from %(sender)s:', sender=i18n.fr_of(sender_name)) + f'\n"{invite_message}"\n\n'
        body += gettext('Create a free account here:') + f"\n{register_url}\n\n{site}"

    html = body.replace("\n", "<br>")
    ok = send_email(invite_email, subject, with_home_footer(html, lang))
    if ok:
        flash(
            gettext('Invitation sent.'),
            "success"
        )
    else:
        flash(
            gettext('Something went wrong. Please try again later.'),
            "error"
        )
    return redirect(url_for("main.index"))


@social.route("/feedback", methods=["POST"])
# Zelfde volgorde-redenering als /uitnodiging: @login_required buiten de
# rate-limit-decorators, zodat een anonieme aanvraag nooit de limiter (en
# dus ook nooit de gedeelde mail-global-teller) raakt.
@login_required
# Smalste limiet (per-IP) dichtst bij def, gedeelde limiet daarboven — zie
# de uitgebreide toelichting bij /uitnodiging hierboven. Zonder deze
# volgorde verhoogt een verzoek dat al door de per-IP-limiet geblokkeerd
# wordt, alsnog de gedeelde teller.
@limiter.shared_limit(MAIL_GLOBAL_RATE_LIMIT, MAIL_GLOBAL_SCOPE, key_func=mail_global_key)
@limiter.limit("5 per hour")
def feedback():
    form = FeedbackForm()
    if not form.validate_on_submit():
        abort(400)


    # Honeypot: bots vullen dit verborgen veld vaak automatisch in, mensen
    # zien het nooit. Doe stil alsof het gelukt is — geen mail versturen,
    # geen foutmelding — zodat bots niet leren dat ze gefilterd worden.
    if request.form.get('website', '').strip():
        flash(
            gettext('Thanks for your feedback.'),
            "success"
        )
        return redirect(url_for("main.index"))

    # Geen anonieme tak meer nodig: @login_required hierboven garandeert dat
    # current_user hier altijd een ingelogde gebruiker is.
    name = f"{current_user.first_name} {current_user.last_name}".strip()
    email = current_user.email
    message = request.form.get('feedback_message', '').strip()

    if not (name and email and message):
        flash(
            gettext('Please fill in all fields.'),
            "error"
        )
        return redirect(url_for("main.index"))

    subject = f"Feedback van {name} via {tenants.setting('SITE_NAME')}"
    html = (
        f"<p><strong>Naam:</strong> {name}</p>"
        f"<p><strong>E-mail:</strong> {email}</p>"
        f"<p><strong>Bericht:</strong><br>{message.replace(chr(10), '<br>')}</p>"
    )
    ok = send_email(tenants.setting('FEEDBACK_ADDRESS'), subject, with_home_footer(html))
    if ok:
        flash(
            gettext('Thanks for your feedback.'),
            "success"
        )
    else:
        flash(
            gettext('Something went wrong. Please try again later.'),
            "error"
        )
    return redirect(url_for("main.index"))


@social.route("/aanmelden/username-check", methods=["POST"])
@limiter.limit("30 per minute")
def username_check():
    """
    Blur-validatie voor het username-veld op /aanmelden. Zelfde regels als
    de server-side check bij submit (format/blacklist/uniciteit) — dit is
    puur een snellere, eerdere terugkoppeling, geen vervanging daarvan.
    """
    username = (request.form.get("username") or "").strip()
    if not is_username_valid_format(username):
        return jsonify({"ok": False, "reason": "format"})
    if is_username_blacklisted(username):
        return jsonify({"ok": False, "reason": "blacklisted"})
    if not is_username_available(username):
        return jsonify({"ok": False, "reason": "taken"})
    return jsonify({"ok": True})


@social.route("/aanmelden", methods=["GET", "POST"])
# methods=["POST"]: alleen een POST kan een verificatiemail versturen (de
# GET hieronder rendert alleen het formulier) — een GET mag dus niet
# meetellen voor het gedeelde mail-budget.
#
# Smalste limiet (per-IP) dichtst bij def, gedeelde limiet daarboven — zie
# de uitgebreide toelichting bij /uitnodiging in dit bestand. Zonder deze
# volgorde verhoogt een verzoek dat al door de per-route-limiet geblokkeerd
# wordt, alsnog de gedeelde teller.
@limiter.shared_limit(MAIL_GLOBAL_RATE_LIMIT, MAIL_GLOBAL_SCOPE, key_func=mail_global_key, methods=["POST"])
@limiter.limit("3 per hour", methods=["POST"])
def aanmelden():
    if current_user.is_authenticated:
        return redirect(url_for("main.index"))
    session.permanent = True
    # Events step 1g: from an event, back there after confirming (auth.verify_email).
    remember_return(request.args.get("next"))

    if request.method == "POST":
        form = AanmeldenForm()
        if not form.validate_on_submit():
            abort(400)

        # Honeypot: bots vullen dit verborgen veld vaak automatisch in, mensen
        # zien het nooit. Doe stil alsof het gelukt is — geen account
        # aanmaken, geen mail versturen — zodat bots niet leren dat ze
        # gefilterd worden. Zelfde patroon als /feedback.
        if request.form.get('website', '').strip():
            # Step 1o4: a small message at the top of the content, no window.
            flash(gettext('Check your inbox for a confirmation link.'), 'success')
            return redirect(url_for("main.index"))

        errors = {}
        form_data = {"username": "", "first_name": "", "last_name": "", "email": "", "linkedin_url": ""}
        form_data["username"]     = request.form.get("username", "").strip()
        form_data["first_name"]   = request.form.get("first_name", "").strip()
        form_data["last_name"]    = request.form.get("last_name", "").strip()
        form_data["email"]        = request.form.get("email", "").strip().lower()
        form_data["linkedin_url"] = request.form.get("linkedin_url", "").strip()
        form_data["accept_rules"] = request.form.get("accept_rules") == "1"
        form_data["confirm_age"]  = request.form.get("confirm_age") == "1"
        password         = request.form.get("password", "")
        password_confirm = request.form.get("password_confirm", "")

        # Username: formaat, blacklist en uniciteit zijn drie losse, elk
        # apart te tonen problemen — vandaar losse vlaggen i.p.v. één
        # generieke 'username'-fout (zelfde principe als email/email_in_use).
        if not form_data["username"]:
            errors["username_empty"] = True   # artboard 20: its own message
        elif not is_username_valid_format(form_data["username"]):
            errors["username_format"] = True
        elif is_username_blacklisted(form_data["username"]):
            errors["username_blacklisted"] = True
        elif not is_username_available(form_data["username"]):
            errors["username_taken"] = True
        # Voornaam/achternaam zijn een koppel: één zonder de ander is fout,
        # beide leeg of beide gevuld is prima (velden zijn optioneel).
        if bool(form_data["first_name"]) != bool(form_data["last_name"]):
            errors["name_pair"] = True
        if not form_data["email"] or "@" not in form_data["email"]:
            errors["email"] = True
        elif User.query.filter_by(email=form_data["email"]).first():
            errors["email_in_use"] = True
        # Onafhankelijke checks (geen elif): een te zwak wachtwoord en een
        # mismatch zijn twee losse problemen die allebei getoond moeten
        # worden, niet alleen de eerst-gevonden.
        if not _password_strong(password):
            errors["password"] = True
        if not password_confirm:
            errors["password_confirm_empty"] = True   # "Repeat your password."
        elif password != password_confirm:
            errors["password_mismatch"] = True
        if form_data["linkedin_url"] and not form_data["linkedin_url"].startswith("https://www.linkedin.com/"):
            errors["linkedin_url"] = True
        # Forum fase A: verplicht akkoord op de spelregels (/spelregels).
        if not form_data["accept_rules"]:
            errors["rules"] = True
        # Artboard 20: 16 or older, required (the browser checks it first).
        if not form_data["confirm_age"]:
            errors["age"] = True
        # 29 December 2026: the country where you live, when the brand asks it (app/user_country.py).
        country = show_country = None
        if user_country.in_account():
            try:
                country, show_country, country_error = user_country.parse(request.form, None)
            except ValueError:
                abort(400)
            if country_error:
                errors["country"] = True
            form_data["country"], form_data["show_country"] = country, show_country

        if not errors:
            password_hash = bcrypt.generate_password_hash(password).decode("utf-8")
            reg_lang = i18n.current()
            bypass_verificatie = _verify_bypass_active()
            user = User(
                username=form_data["username"],
                first_name=form_data["first_name"] or None,
                last_name=form_data["last_name"] or None,
                email=form_data["email"],
                password_hash=password_hash,
                linkedin_url=form_data["linkedin_url"] or None,
                auto_translate=True if i18n.auto_translate_default(reg_lang) else None,
                lang=i18n.normalize(reg_lang),  # stored language preference
                verified=bypass_verificatie,
            )
            user.accept_rules()  # wordt zo Contributor, zie errors["rules"] hierboven
            user.confirm_age()
            # Artboard 20: a name filled in means taking part under it, exactly
            # the choice "Under my real name" in the profile (LinkedIn with it).
            user.show_real_name = bool(form_data["first_name"] and form_data["last_name"])
            if user_country.in_account():
                user_country.apply_new(user, country, show_country)
            db.session.add(user)
            try:
                db.session.commit()
            except IntegrityError:
                # Race condition: iemand anders claimde deze username tussen
                # de blur-check/submit-check en deze commit. De unieke index
                # is de uiteindelijke waarheid — nette foutmelding i.p.v. 500.
                db.session.rollback()
                errors["username_taken"] = True
                _stash_form_state("aanmelden", errors, form_data)
                return redirect(url_for("social.aanmelden"), code=303)
            if bypass_verificatie:
                # Zie de TIJDELIJKE bypass-uitleg bovenaan dit bestand.
                current_app.logger.warning(
                    f"[TIJDELIJK] E-mailverificatie overgeslagen voor {user.email} "
                    f"- bypass actief tot {_VERIFY_BYPASS_DEADLINE.isoformat()}"
                )
            else:
                _send_verify_email(user, i18n.current(),
                                   next_path=session.get('return_to') if tenants.setting('EVENTS') else None)
            # Step 1o4: a small message at the top of the content, no window.
            flash(gettext('Check your inbox for a confirmation link.'), 'success')
            return redirect(url_for("main.index"))

        # PRG: fouten + old input (nooit het wachtwoord) één GET lang bewaren
        # en redirecten (303), zodat 'back'/'refresh' geen POST-resubmit-
        # melding meer geeft. De GET hieronder popt dit weer.
        _stash_form_state("aanmelden", errors, form_data)
        return redirect(url_for("social.aanmelden"), code=303)

    errors, stashed_data = _pop_form_state("aanmelden")
    form_data = {"username": "", "first_name": "", "last_name": "", "email": "", "linkedin_url": ""}
    form_data.update(stashed_data)
    cf = user_country.field_context(None, form_data.get("country"), form_data.get("show_country"),
                                    'country' if errors.get("country") else None)
    return render_template("aanmelden/aanmelden.html", form=AanmeldenForm(), form_data=form_data, errors=errors,
                           cf=cf)
