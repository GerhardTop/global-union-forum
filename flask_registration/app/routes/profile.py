from datetime import datetime

from flask import Blueprint, current_app, render_template, redirect, url_for, flash, request, jsonify, abort, session
from flask_login import login_required, current_user
from flask_babel import gettext as _, get_locale

from app import db, bcrypt, i18n, limiter, user_country
from app.utils import real_client_ip
from app.forms import ForumActionForm
from app.utils import _password_strong, _stash_form_state, _pop_form_state, mark_saved, safe_next

profile_bp = Blueprint("profile", __name__)


@profile_bp.route("/dashboard")
@login_required
def dashboard():
    return render_template("landing.html")


@profile_bp.route("/profile", methods=["GET", "POST"])
@login_required
def profile():
    from app.forms import ChangePasswordForm
    form = ChangePasswordForm()

    if request.method == "POST":
        if form.validate_on_submit():
            if not bcrypt.check_password_hash(current_user.password_hash, form.current_password.data):
                flash(_('Current password is incorrect.'), "error")
                return redirect(url_for("profile.profile"))
            current_user.password_hash = bcrypt.generate_password_hash(
                form.new_password.data
            ).decode("utf-8")
            current_user.password_changed_at = datetime.utcnow()
            db.session.commit()
            # Step 1r (C1): "Saved" next to the button instead of a message.
            mark_saved("password")
            return redirect(url_for("profile.profile") + "#guPasswordForm", code=303)

        elif form.is_submitted():
            # Expliciet, los van WTForms' .errors berekend — zelfde aanpak als
            # auth.py/wachtwoord_reset() en social.py/aanmelden(), zodat er
            # nooit een ruwe validator-sleutel op het scherm kan belanden.
            # novalidate staat op ELK formulier in dit project (zie memory) —
            # 'required' wordt daardoor nooit native afgedwongen, dus een leeg
            # current_password is gewoon bereikbaar via een normale klik op
            # "Opslaan", geen exotisch geval.
            new_pw = form.new_password.data or ""
            confirm_pw = form.confirm_new_password.data or ""
            _stash_form_state("profile", {
                "kind": "password",
                "current_password_empty": not form.current_password.data,
                "password_weak": bool(new_pw and not _password_strong(new_pw)),
                "password_mismatch": bool(confirm_pw and new_pw != confirm_pw),
            })
            return redirect(url_for("profile.profile"), code=303)

    # GET (or the PRG redirect above): one shared form_state key for the
    # page; the password form and the name form (profiel_naamweergave) both
    # come back here. Which error set applies follows from the keys.
    errors, data = _pop_form_state("profile")
    return render_template(
        "profile.html", form=form,
        name_errors=errors.get("name_errors", []), name_data=data if errors.get("name_errors") else {},
        password_weak=errors.get("password_weak", False),
        password_mismatch=errors.get("password_mismatch", False),
        current_password_empty=errors.get("current_password_empty", False),
        about_me=_about_me_context(),
        cf=user_country.field_context(current_user, data.get("country") if errors.get("country") else None,
                                      data.get("show_country") if errors.get("country") else None,
                                      'country' if errors.get("country") else None),
        **_status_context(),
    )


def _about_me_context():
    """Representativeness 1b: the questions of About me, only with
    PARTICIPANT_PROFILE on (else None: no section)."""
    from app import i18n, participants
    if not participants.enabled():
        return None
    return participants.form_context(current_user, i18n.normalize(str(get_locale())))


@profile_bp.route("/profiel/over-mij", methods=["POST"])
@login_required
def over_mij():
    """Save or clear the voluntary answers (docs/representativiteit.md).
    Without JavaScript: a plain form, back to the section."""
    from app import participants
    if not participants.enabled():
        abort(404)
    if not ForumActionForm().validate_on_submit():
        abort(400)
    # Step 1c: the card after the first vote posts here too, with next (the
    # proposal page). Only an internal path counts; else back to the profile.
    back = safe_next(request.form.get("next"), None)
    action = request.form.get("action")
    if action == "save":
        participants.save(current_user, request.form)
    elif action == "clear":
        participants.clear(current_user)
    elif action != "skip":   # skip: nothing to save, asked_at is already set
        abort(400)
    db.session.commit()
    if not back:
        mark_saved("about_me")   # step 1r (C1)
    if back:
        # The proposal page shows the thank-you line in the vote block, once.
        if action == "save":
            from app.routes.issues import PP_SAVED
            session[PP_SAVED] = back.split("#")[0].split("?")[0]
        return redirect(back, code=303)
    # Step 1o3 (R1): back to the section, where the answers show; no message.
    return redirect(url_for("profile.profile") + "#over-mij", code=303)


def _status_context():
    """Fase C2: verdiende status voor de profielpagina, met de voortgang."""
    from app import status
    count, topics = status.quality_counts(current_user.id)
    return {'quality_count': count, 'quality_topics': topics, 'thresholds': status.get_thresholds()}


NAME_MAX = 50        # users.first_name / users.last_name (String(50))
LINKEDIN_MAX = 255   # users.linkedin_url (String(255))
LINKEDIN_PREFIX = "https://www.linkedin.com/"


def _linkedin_valid(url):
    return not url or (url.startswith(LINKEDIN_PREFIX) and len(url) <= LINKEDIN_MAX)


@profile_bp.route("/profiel/naamweergave", methods=["POST"])
@login_required
def profiel_naamweergave():
    """How you appear in the forum (docs/design/profiel.html): under your
    username (the default) or under your real name, with first name, last
    name and LinkedIn in the same form. The real name needs a first and a
    last name, and the checkbox (confirm=1) when you now still appear under
    your username; who already shows the real name can change name and
    LinkedIn without it. Back to the username is always possible: name and
    LinkedIn stay stored and are not shown."""
    if not ForumActionForm().validate_on_submit():
        abort(400)
    is_xhr = request.headers.get('X-Requested-With') == 'XMLHttpRequest'
    want_real = request.form.get("show_real_name") == "1"
    first = (request.form.get("first_name") or "").strip()[:NAME_MAX]
    last = (request.form.get("last_name") or "").strip()[:NAME_MAX]
    linkedin = (request.form.get("linkedin_url") or "").strip()
    errors = []
    if want_real:
        if not first:
            errors.append("first_name")
        if not last:
            errors.append("last_name")
        if not _linkedin_valid(linkedin):
            errors.append("linkedin")
        if not current_user.shows_real_name and request.form.get("confirm") != "1":
            errors.append("not_confirmed")
    if errors:
        if is_xhr:
            return jsonify({'ok': False, 'errors': errors}), 422
        _stash_form_state("profile", {"kind": "name_display", "name_errors": errors},
                          {"show_real_name": "1", "first_name": first, "last_name": last,
                           "linkedin_url": linkedin})
        return redirect(url_for("profile.profile") + "#guNameDisplay", code=303)
    if want_real:
        current_user.first_name, current_user.last_name = first, last
        current_user.linkedin_url = linkedin or None
    current_user.show_real_name = want_real
    db.session.commit()
    if is_xhr:
        return jsonify({'ok': True, 'show_real_name': want_real})
    mark_saved("name")   # step 1r (C1)
    return redirect(url_for("profile.profile") + "#guNameDisplay", code=303)


@profile_bp.route("/profiel/land", methods=["POST"])
@login_required
def profiel_land():
    """The country where you live and whether others see it next to your name
    (app/user_country.py), when the brand asks it in the account."""
    if not user_country.in_account():
        abort(404)
    if not ForumActionForm().validate_on_submit():
        abort(400)
    try:
        country, show, error = user_country.parse(request.form, current_user)
    except ValueError:
        abort(400)
    if error:
        _stash_form_state("profile", {"country": True}, {"country": country, "show_country": show})
        return redirect(url_for("profile.profile") + "#guCountry", code=303)
    user_country.apply_existing(current_user, country, show)
    db.session.commit()
    mark_saved("country")
    return redirect(url_for("profile.profile") + "#guCountry", code=303)


@profile_bp.route("/profiel/promotie-gezien", methods=["POST"])
@login_required
def promotie_gezien():
    """Sluit de eenmalige promotiemelding (fase C2)."""
    from app import status
    if not ForumActionForm().validate_on_submit():
        abort(400)
    status.mark_promotions_seen(current_user.id)
    return redirect(safe_next(request.form.get("next"), url_for("main.index")))


@profile_bp.route("/profiel/vertaalvoorkeur", methods=["POST"])
@login_required
def profiel_vertaalvoorkeur():
    # CSRF zoals bij de forum-acties (de knop staat ook onder forumberichten).
    if not ForumActionForm().validate_on_submit():
        abort(400)
    current_user.auto_translate = request.form.get("auto_translate") == "1"
    db.session.commit()
    if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        return jsonify({'ok': True})
    mark_saved("translate")   # step 1r (C1): without JavaScript, shown on the profile
    # Alleen interne paden: anders valt de redirect terug op het profiel.
    return redirect(safe_next(request.form.get('next'), url_for("profile.profile")))


# ── Fase E, stap 5b: de dagelijkse samenvatting ──────────────────────────

def _came_from(fallback, this_page):
    """The page to go back to after saving: ?next (or the hidden field next),
    else the referrer if it is a page of this site, else fallback. Never this
    page itself."""
    from urllib.parse import urlparse
    raw = request.values.get('next')
    if not raw and request.referrer:
        ref = urlparse(request.referrer)
        if ref.netloc == request.host:
            raw = ref.path + (f'?{ref.query}' if ref.query else '')
    target = safe_next(raw, None)
    if not target or target.split('?')[0] == this_page:
        return fallback
    return target


@profile_bp.route("/profiel/meldingen", methods=["GET", "POST"])
@login_required
def notificaties():
    """Notification settings (docs/design/notificaties.html): per category a
    switch for in-app and for email, and the summary frequency. Saving only;
    nothing sends notifications yet."""
    from app import notifications
    from app.routes.forum import _require_csrf
    # Step 1o4 (R1): after saving back to the page you came from (a safe ?next or
    # the referrer within this site, the same way as the event settings), else
    # the page Notifications, where the button Settings is.
    back = _came_from(url_for("profile.meldingen"), url_for("profile.notificaties"))
    if request.method == "POST":
        _require_csrf()
        notifications.save_from_form(current_user, request.form)
        db.session.commit()
        return redirect(back, code=303)
    allowed = set(notifications.allowed_categories(current_user))
    return render_template(
        "notificaties.html", back_url=back,
        categories=[c for c in notifications.CATEGORIES if c[0] in allowed],
        prefs=notifications.effective_prefs(current_user),
        frequency=notifications.summary_frequency(current_user),
    )


@profile_bp.route("/live")
@limiter.limit("12 per minute", key_func=lambda: f"live-user-{current_user.get_id() or real_client_ip()}")
def live():
    """Step 1q (D, semi-live): whether the bell (and, with ?event=<code>, the
    list of the event page) changed. The ETag comes from the number of unread
    notifications and, for an event, the number of its issues and their latest
    activity; nothing changed: 304 without building the list. Behind NEW_MARKERS,
    for a signed in user, with the rate limit of the app (its storage)."""
    import hashlib
    from flask_babel import ngettext
    from sqlalchemy import func
    from app import events, i18n, new_markers, notifications
    from app.models import Issue
    if not new_markers.enabled():
        abort(404)
    if not current_user.is_authenticated:
        return ('', 204)
    unread = notifications.unread_total(current_user)
    parts = [str(current_user.id), str(i18n.current()), str(unread)]
    event = None
    code = (request.args.get('event') or '').strip()
    if code:
        event = events.by_code(code)
        if event is None or not events.enabled():
            abort(404)
        count, last = (db.session.query(func.count(Issue.id), func.max(Issue.last_activity_at))
                       .filter(Issue.event_id == event.id).one())
        parts += [event.code, str(count), str(last)]
    etag = hashlib.sha256('|'.join(parts).encode()).hexdigest()[:32]
    if request.if_none_match.contains(etag):
        resp = current_app.response_class(status=304)
        resp.set_etag(etag)
        resp.headers['Cache-Control'] = 'private, no-cache'
        return resp
    payload = {'unread': unread, 'badge': ('9+' if unread > 9 else str(unread)) if unread else '',
               'bell_label': (ngettext('Notifications, %(num)d new', 'Notifications, %(num)d new', unread)
                              if unread else _('Notifications'))}
    if event is not None:
        from sqlalchemy.orm import selectinload
        from app import content_i18n
        from app.routes.issues import _inject_phase_labels
        rows = (Issue.query.options(selectinload(Issue.created_by)).filter(Issue.event_id == event.id)
                .order_by(Issue.event_position, Issue.id).all())
        content_i18n.preload(rows, 'title')
        payload['count'] = len(rows)
        payload['list'] = render_template('events/_issue_list.html', rows=events.issue_rows(rows),
                                          new_states=new_markers.states(rows, current_user),
                                          **_inject_phase_labels())
        known = request.args.get('known', type=int)
        added = len(rows) - known if known is not None else 0
        # TRANSLATORS: for screen readers on the event page, when new issues appear in the list.
        payload['announce'] = ngettext('%(num)d new issue', '%(num)d new issues', added) if added > 0 else ''
    resp = jsonify(payload)
    resp.set_etag(etag)
    resp.headers['Cache-Control'] = 'private, no-cache'
    return resp


@profile_bp.route("/meldingen")
@login_required
def meldingen():
    """Your notifications (step 3a-1; step M1, docs/meldingen.md): one list,
    newest first, each row opening its page via /meldingen/<id>/open; the
    latest summary is one row of the list too and opens /meldingen/samenvatting.
    Opening this page marks nothing as read."""
    from app import digest, notifications
    from app.models import time_ago
    lang = i18n.current()
    items = []
    for n in notifications.recent_notifications(current_user):
        text, _url = notifications.notification_line(n, lang)
        items.append({'category': n.category, 'text': text, 'url': url_for('profile.open_notification', notification_id=n.id),
                      'unread': n.read_at is None, 'when': time_ago(n.created_at), 'at': n.created_at})
    latest = digest.recent_for(current_user, limit=1)
    if latest:
        weekly = notifications.summary_frequency(current_user) == 'weekly'
        # TRANSLATORS: one row in the list of notifications that opens the latest summary.
        text = _('Your weekly summary.') if weekly else _('Your daily summary.')
        items.append({'category': 'samenvatting', 'text': text, 'url': url_for('profile.meldingen_samenvatting'),
                      'unread': bool(current_user.has_unread_digest), 'when': time_ago(latest[0].created_at),
                      'at': latest[0].created_at})
        items.sort(key=lambda i: i['at'], reverse=True)
    any_unread = any(i['unread'] for i in items) or notifications.unread_total(current_user) > 0
    return render_template("meldingen.html", notification_items=items, any_unread=any_unread)


@profile_bp.route("/meldingen/<int:notification_id>/open")
@login_required
def open_notification(notification_id):
    """Step M1: one notification read, then its page. Only your own."""
    from app import notifications
    from app.models import Notification
    n = db.session.get(Notification, notification_id)
    if n is None or n.user_id != current_user.id:
        abort(404)
    _text, url = notifications.notification_line(n, i18n.current())
    notifications.mark_one_read(n)
    db.session.commit()
    return redirect(url)


@profile_bp.route("/meldingen/alles-gelezen", methods=["POST"])
@login_required
def meldingen_alles_gelezen():
    """Step M1: "Mark all as read", then back to the page without a message (R1)."""
    from app import notifications
    if not ForumActionForm().validate_on_submit():
        abort(400)
    notifications.mark_all_read(current_user)  # also email-only rows (step 3b), so they never pile up
    current_user.has_unread_digest = False
    db.session.commit()
    return redirect(url_for("profile.meldingen"), code=303)


@profile_bp.route("/meldingen/samenvatting")
@login_required
def meldingen_samenvatting():
    """Step M1: the summaries of the proposals you follow (Fase E, stap 5b),
    on their own page under Notifications. Opening it reads the summary. The
    summaries are rendered in the user's stored language, like the email."""
    from markupsafe import Markup
    from app import digest
    digests = digest.recent_for(current_user)
    existing = digest.thread_exists({i['thread_id'] for d in digests for i in d.items})
    cards = None
    if digests:
        with i18n.force(digest.lang_for(current_user)):
            cards = Markup(render_template("forum/_digest_cards.html", digests=digests, existing_threads=existing))
    if current_user.has_unread_digest:
        current_user.has_unread_digest = False
        db.session.commit()
    return render_template("meldingen_samenvatting.html", digest_cards=cards)


@profile_bp.route("/m/<token>")
def open_from_email(token):
    """Step M1: the short link in an email (signed, 30 days). It marks the
    notification (or the summary) read, also without being logged in, and
    goes on to its page, which asks to log in as before when that is needed.
    An expired or unknown link goes to the page Notifications, without an
    error. Only a click counts: nothing tracks whether an email is opened."""
    from app import notifications
    from app.models import Digest, Notification, User
    data = notifications.read_token(token)
    target = url_for('profile.meldingen')
    if data and isinstance(data.get('n'), int):
        n = db.session.get(Notification, data['n'])
        if n is not None:
            owner = db.session.get(User, n.user_id)
            _text, target = notifications.notification_line(n, getattr(owner, 'lang', None) or i18n.current())
            notifications.mark_one_read(n)
            db.session.commit()
    elif data and isinstance(data.get('d'), int):
        d = db.session.get(Digest, data['d'])
        if d is not None:
            target = url_for('profile.meldingen_samenvatting')
            newest = Digest.query.filter_by(user_id=d.user_id).order_by(Digest.created_at.desc(), Digest.id.desc()).first()
            owner = db.session.get(User, d.user_id)
            if owner is not None and newest is not None and newest.id == d.id and owner.has_unread_digest:
                owner.has_unread_digest = False
                db.session.commit()
    return redirect(target)
