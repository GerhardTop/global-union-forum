"""
Events step 1c (docs/events.md, K3, K4, K5, K7, K13): making and managing an
event. Only with EVENTS on; otherwise every route here is a 404.

/events/nieuw              the form "New event"
/events/<code>/instellingen   the event settings: the same form, filled in,
                              and the issues of the event with Up and Down
/events/<code>/volgorde       POST: move an issue one place up or down

Step 1d (K2, K2b, K10):
/<code>                       the event page, for everyone with the link
/events?code=...              the field "Do you have an event code?"
/events/<code>/qr.svg, qr.png the QR code of the link (made here, no network)
/events/<code>/nieuwe-link    a new code; the old link stops working
/events/<code>/delen          POST: make public, not now, or no longer public (K10)

Step 1g (K14, K15):
/events                       the page Events: the event code, Your events, and
                              without the right "Organise an event yourself?"
/events/verzoek               POST: a request for the right to organise events
/events/verzoek/wijzigen      change the open request
/events/verzoek/intrekken     withdraw it (with a confirmation first)

Step 1i (K2, K18): the event page is the bare code (/<code>, the converter
eventcode of app/events.py; fixed addresses of the site always win), the
rest is under /events. The old addresses with /e are gone, without redirect.

Step 1j (K19, K20):
/events/<code>/volgende-fase  GET: the confirmation; POST: all issues of the
                              event to the next phase

Step 1o3 (K24):
/events/<code>/niet-meer-meedoen  GET: the confirmation without JavaScript;
                                  POST: stop taking part, back to /events
"""
from datetime import timedelta

from flask import Blueprint, Response, abort, flash, redirect, render_template, request, url_for
from flask_babel import gettext
from flask_login import current_user, login_required

from app import content_i18n, db, events, i18n, issues, limiter
from app.routes.forum import _require_csrf, _rules_first_redirect, refuse_if_suspended
from app.utils import _pop_form_state, _stash_form_state, real_client_ip, safe_next
from app import tenants

events_bp = Blueprint('events', __name__)


@events_bp.before_request
def _only_when_enabled():
    if not events.enabled():
        abort(404)
    return refuse_if_suspended()


@events_bp.after_app_request
def _remember_events(response):
    """Step 1j (K20): the cookie with the events opened in this browser."""
    return events.write_cookie(response)


def _form_data(form):
    data = {k: form.get(k, '') for k in events.FORM_FIELDS}
    data.update({k: form.getlist(k) for k in events.FORM_LISTS})
    return data


def _data_of(event):
    """The settings form filled in from the stored event (times in the time zone of the event)."""
    days = [(events.to_event_time(event, d.starts_at), events.to_event_time(event, d.ends_at)) for d in event.days]
    return {
        'name': event.name, 'note': event.note or '', 'format': event.format,
        'location': event.location or '', 'timezone': event.timezone or events.DEFAULT_TIMEZONE,
        'online_between': '1' if event.online_between else '',
        'open_for_issues': '1' if event.open_for_issues else '',
        'everyone_votes': '1' if event.everyone_votes else '',
        'support_threshold': str(event.support_threshold), 'proposal_threshold_pct': str(event.proposal_threshold_pct),
        'show_interim': '1' if event.show_interim else '', 'final_vote': '1' if event.final_vote else '',
        'after_end': event.after_end or 'later',
        'event_day': [b.date().isoformat() for b, _e in days] or [''],
        'event_from': [b.strftime('%H:%M') for b, _e in days] or ['09:00'],
        # An end at 00:00 belongs to the day before: shown as 24:00 would not
        # parse, so the end of the day is 23:59.
        'event_to': [(e - timedelta(minutes=1) if e.date() > b.date() else e).strftime('%H:%M')
                     for b, e in days] or ['17:00'],
    }


def _render(event, errors, data, back=None):
    from app import status
    from app.routes.issues import _inject_phase_labels
    rows = events._ordered(event) if event is not None else []
    if event is not None:
        content_i18n.preload([event], 'name', 'note')
        content_i18n.preload(rows, 'title')
    # Step 1r (K27): the choices "After the event" this viewer may pick now.
    from app import event_manage
    after_allowed = [c for c in events.AFTER_END if events.after_end_allowed(event, c)]
    return render_template('events/form.html', event=event, errors=errors or {}, form_data=data or {},
                           fresh=not data, rows=rows, locked=events.votes_locked(event),
                           voter_min=status.get_thresholds()['voter_min'], after_allowed=after_allowed,
                           manage_back=event is not None and event_manage.can_open(event, current_user),
                           share_now=(event is not None and event.shared_at is None and events.may_be_shared(event)
                                      and events.can_share(event, current_user) and events.has_ended(event)),
                           add_issue=events.can_add_issue(event, current_user) if event is not None else False,
                           event_days_max=issues.EVENT_DAYS_MAX, can_share=events.can_share(event, current_user)
                           if event is not None else False, timezones=events.timezone_choices(),
                           default_timezone=events.DEFAULT_TIMEZONE,
                           can_delete=events.can_delete(event, current_user) if event is not None else False,
                           cancel_url=back, manual_close=events.manual_close(), **_inject_phase_labels())


@events_bp.route('/events/nieuw', methods=['GET', 'POST'])
@login_required
def new():
    if not events.can_create(current_user):
        # Step 1j: without the right a 404 (the button is not shown either); with
        # the right but without accepting the conduct rules first the rules.
        if events.has_right(current_user) and not current_user.can_contribute():
            return _rules_first_redirect()
        abort(404)
    if request.method == 'POST':
        _require_csrf()
        values, errors = events.parse_form(request.form)
        if errors:
            _stash_form_state('event_new', errors, _form_data(request.form))
            return redirect(url_for('events.new'), code=303)
        event = events.create(values, current_user, lang=i18n.current())
        db.session.commit()
        # Step 1o3 (R1): straight to the event, no message (the event is the result).
        return redirect(url_for('events.page', code=event.code), code=303)
    errors, data = _pop_form_state('event_new')
    return _render(None, errors, data)


def _manage_or_page(event):
    """Step 1r: the manage page when this viewer may open it, else the event page."""
    from app import event_manage
    if event_manage.can_open(event, current_user):
        return url_for('events.manage', code=event.code)
    return url_for('events.page', code=event.code)


def _managed_event(code):
    event = events.by_code(code)
    if event is None:
        abort(404)
    if not events.can_manage(event, current_user):
        abort(403)
    return event


@events_bp.route('/events/<code>/instellingen', methods=['GET', 'POST'])
@login_required
def settings(code):
    event = _managed_event(code)
    key = f'event_settings_{event.id}'
    # Step 1r (R1, B3): Cancel and Save lead to the manage page, one level up
    # (the event page for whoever cannot open it); no message.
    back = _manage_or_page(event)
    if request.method == 'POST':
        _require_csrf()
        values, errors = events.parse_form(request.form)
        if errors:
            _stash_form_state(key, errors, _form_data(request.form))
            return redirect(url_for('events.settings', code=event.code), code=303)
        events.update(event, values)
        db.session.commit()
        return redirect(back, code=303)
    errors, data = _pop_form_state(key)
    return _render(event, errors, data or _data_of(event), back=back)


@events_bp.route('/events/<code>/verwijderen', methods=['GET', 'POST'])
@login_required
def delete(code):
    """Events step 1m (K21, docs/design/event-verwijderen.html B): delete the
    event with all its issues, behind a confirmation where the name is typed
    over. Only for whoever events.can_delete allows (404 otherwise). Cancel
    goes back to ?next (internal paths only), else to the settings."""
    event = events.by_code(code)
    if event is None or not events.can_delete(event, current_user):
        abort(404)
    raw = request.values.get('next')
    back = safe_next(raw, None) if raw else None
    key = f'event_delete_{event.id}'
    if request.method == 'POST':
        _require_csrf()
        typed = (request.form.get('confirm_name') or '').strip()
        if typed != (event.name or '').strip():
            _stash_form_state(key, {'confirm_name': True}, {'confirm_name': request.form.get('confirm_name', '')})
            return redirect(url_for('events.delete', code=event.code, next=back), code=303)
        events.delete(event, current_user)
        # TRANSLATORS: message on the page Events after deleting an event with its issues.
        flash(gettext('The event has been deleted.'), 'success')
        return redirect(url_for('events.lookup'), code=303)
    errors, data = _pop_form_state(key)
    content_i18n.preload([event], 'name')
    return render_template('events/delete.html', event=event, counts=events.delete_counts(event),
                           role=events.delete_role(event, current_user), errors=errors or {},
                           form_data=data or {}, back_url=back or url_for('events.settings', code=event.code))


@events_bp.route('/events/<code>/volgorde', methods=['POST'])
@login_required
def order(code):
    event = _managed_event(code)
    _require_csrf()
    # Step 1o: the buttons in the settings send move=<issue id>:<up|down>; issue_id and direction still work.
    raw_id, _sep, direction = (request.form.get('move') or '').partition(':')
    if not raw_id:
        raw_id, direction = request.form.get('issue_id'), request.form.get('direction')
    try:
        issue_id = int(raw_id or 0)
    except ValueError:
        abort(400)
    if not events.move(event, issue_id, direction):
        abort(400)
    db.session.commit()
    return redirect(url_for('events.settings', code=event.code) + '#vraagstukken', code=303)


# ── Step 1d: the event page ──────────────────────────────────────────────

def _gone():
    """An unknown code (also an old one after a new link): 404 with K2's message."""
    # TRANSLATORS: shown for an event link or code that does not exist (any more).
    message = gettext('This link no longer works. Ask the organiser for the new link.')
    # Step 1g (K15, Nielsen: recover from an error): the field for an event code right away.
    events.mark_noindex()
    return render_template('events/notice.html', message=message, code_form=True), 404


@events_bp.route('/<eventcode:code>')
# Step 1i: the rate limit of the field for a code also for unknown codes in the address (only misses count).
@limiter.limit('10 per minute', key_func=real_client_ip, deduct_when=lambda resp: resp.status_code == 404,
               exempt_when=lambda: not events.enabled())
def page(code):
    from app import issue_lifecycle, new_markers  # noqa: F401  (participants in the counts)
    from app.models import Issue
    from app.routes.issues import _inject_phase_labels
    from sqlalchemy.orm import selectinload
    event = events.by_code(code)
    if event is None:
        return _gone()
    if event.code != code:   # step 1i: lower case, permanently to the address in upper case
        return redirect(url_for('events.page', code=event.code), code=301)
    events.grant(event)
    # Step 1o3 (K24): a logged in visitor takes part from now on (the link, the QR code or the code).
    # Step 1o4: not a moderator or admin; they take part by typing the code on /events.
    if events.join(event, current_user):
        db.session.commit()
    if not events.is_shared(event):
        events.mark_noindex()
    rows = Issue.query.options(selectinload(Issue.created_by)).filter(Issue.event_id == event.id) \
        .order_by(Issue.event_position, Issue.id).all()
    content_i18n.preload([event], 'name', 'note')
    content_i18n.preload(rows, 'title')
    counted = events.issue_rows(rows)
    archived = event.archived_at is not None
    # Step 1q2, step 1r (K27): the page is the same for everyone; whoever may open
    # the manage page only gets the button Manage, with the number of open reports.
    from app import event_manage
    can_open_manage = event_manage.can_open(event, current_user)
    manage_count = (len(event_manage.open_rows(event, current_user, rows))
                    if event_manage.moderates(event, current_user) else 0)
    labels = _inject_phase_labels()
    lang = i18n.current()
    logged_in = current_user.is_authenticated
    return render_template(
        'events/page.html', event=event, rows=counted, archived=archived,
        add_issue=events.can_add_issue(event, current_user),
        # Step 1j (K19, K20): the phase of the event and the line per state.
        event_phase=events.current_phase(event), event_phases=event.phases,
        state_line=None if archived else events.state_line(event),
        after_end=None if archived else events.after_end_label(event),
        # Step 1r2 (5, R5): "Take part" only while taking part is still possible (before the end of the last day).
        join_open=not events.has_ended(event),
        logged_in=logged_in, city=events.city(event, lang),
        where=events.where(event), when=events.when_lines(event, lang, zone=False),
        local_days=events.local_days(event) if event.format in ('online', 'hybrid') else None,
        # Step 1q (D): the dot before what is new (one query), and the semi-live list.
        new_states=new_markers.states(rows, current_user), live=new_markers.on_for(current_user),
        can_open_manage=can_open_manage, manage_count=manage_count, **labels)


@events_bp.route('/events')
@limiter.limit('10 per minute', key_func=real_client_ip, exempt_when=lambda: 'code' not in request.args)
def lookup():
    """Step 1g (K15), step 1o3 (K24): the page Events. With ?code= the field
    "Event code" (upper case, spaces and hyphens do not matter): on to the
    event page, where a logged in visitor takes part. Below it the list of
    your events."""
    if 'code' in request.args:
        event = events.by_code(request.args.get('code'))
        if event is None or event.archived_at is not None:
            # TRANSLATORS: after typing an event code that does not exist.
            flash(gettext('We do not know this event code. Check the code or ask the organiser.'), 'error')
            return redirect(url_for('events.lookup') + '#eventcode')
        # Step 1o4 (K24): typing the code is how a moderator or admin takes part (opening a page is not).
        if events.join(event, current_user, by_code=True):
            db.session.commit()
        return redirect(url_for('events.page', code=event.code))
    from app import event_manage
    rows = events.your_events(current_user)
    # Step 1r (A4): the pencil goes to the manage page, for whoever may open it.
    return render_template('events/index.html', can_create=events.can_create(current_user), your_events=rows,
                           can_manage=lambda ev: event_manage.can_open(ev, current_user))


def _qr(code, kind):
    event = _managed_event(code)
    data = events.qr(tenants.external_url('events.page', code=event.code), kind)
    mimetype = 'image/svg+xml' if kind == 'svg' else 'image/png'
    resp = Response(data, mimetype=mimetype)
    resp.headers['Cache-Control'] = 'private, max-age=300'
    return resp


@events_bp.route('/events/<code>/qr.svg')
def qr_svg(code):
    return _qr(code, 'svg')


@events_bp.route('/events/<code>/qr.png')
def qr_png(code):
    return _qr(code, 'png')


@events_bp.route('/events/<code>/nieuwe-link', methods=['GET', 'POST'])
@login_required
def new_link(code):
    event = _managed_event(code)
    if request.method == 'POST':
        _require_csrf()
        events.renew_code(event, current_user)
        db.session.commit()
        # Step 1r (R1): the new link is under Invite on the manage page; no message.
        return redirect(_manage_or_page(event), code=303)
    from app import event_manage
    content_i18n.preload([event], 'name')
    return render_template('events/new_link.html', event=event,
                           manage_back=event_manage.can_open(event, current_user))


@events_bp.route('/events/<code>/delen', methods=['POST'])
@login_required
def share(code):
    """K10: "Make public", "Not now", or "No longer public"; only the organiser."""
    event = events.by_code(code)
    if event is None:
        abort(404)
    if not events.can_share(event, current_user):
        abort(403)
    _require_csrf()
    action = request.form.get('action')
    if action == 'share' and not events.may_be_shared(event):
        abort(403)   # step 1r (K27): "Only for participants" was promised beforehand
    if action == 'share' and events.manual_close() and event.closed_at is None:
        abort(403)   # K28: public only once the event is closed
    if action == 'share' and event.shared_at is None:
        events.share(event, current_user)
    elif action == 'later':
        events.dismiss_share(event)
    elif action == 'unshare' and event.shared_at is not None:
        events.unshare(event, current_user)
    else:
        abort(400)
    db.session.commit()
    back = request.form.get('back')
    # Step 1r: the card is on the manage page, "No longer public" in the settings.
    target = url_for('events.settings', code=event.code) if back == 'settings' else _manage_or_page(event)
    return redirect(target, code=303)


# ── Step 1j: one phase for the whole event (K19) ─────────────────────────

@events_bp.route('/events/<code>/volgende-fase', methods=['GET', 'POST'])
@login_required
def next_phase(code):
    """All issues of the event to the next phase at once: GET the
    confirmation (its own page with an h1), POST does it. Only whoever
    manages the event; a 404 without a next phase or without issues."""
    from app.routes.issues import _inject_phase_labels
    event = _managed_event(code)
    if not events.can_step(event, current_user):
        abort(404)
    labels = _inject_phase_labels()['phase_labels']
    upcoming = events.next_phase(event)
    label = labels.get(upcoming, upcoming)
    if request.method == 'POST':
        _require_csrf()
        events.step_forward(event, current_user)
        db.session.commit()
        # Step 1r (R1): the button and the phase bar are on the manage page; no message.
        return redirect(_manage_or_page(event), code=303)
    content_i18n.preload([event], 'name')
    # Step 1k (artboard 1f): what changes per step; a stronger warning before Voting.
    from app import event_manage
    return render_template('events/next_phase.html', event=event, phase_label=label, upcoming=upcoming,
                           manage_back=event_manage.can_open(event, current_user),
                           current=events.current_phase(event), to_voting=upcoming == 'stemmen',
                           # The final vote: the issues without a summary proposal go to the follow-up.
                           passed_over=events.without_summary(event) if upcoming == 'eindstemming' else 0)


# ── K28 (EVENT_MANUAL_CLOSE): closing an event by hand, and opening it again ──

@events_bp.route('/events/<code>/sluiten', methods=['GET', 'POST'])
@login_required
def close(code):
    """GET the confirmation (its own page, as the next phase), POST closes.
    Whoever manages the event, from the start of the first day; a 404
    otherwise. A second click changes nothing and goes back to Manage."""
    event = _managed_event(code)
    if request.method == 'POST':
        _require_csrf()
        if events.close(event, current_user):
            db.session.commit()
        return redirect(_manage_or_page(event), code=303)
    if not events.can_close(event, current_user):
        abort(404)
    content_i18n.preload([event], 'name')
    from app import event_manage
    return render_template('events/close.html', event=event, stops_vote=events.closing_stops_vote(event),
                           manage_back=event_manage.can_open(event, current_user))


@events_bp.route('/events/<code>/weer-openen', methods=['POST'])
@login_required
def reopen(code):
    """Open the event again at once (no confirmation, no message), in the same
    phase; not once it is public. A second click changes nothing."""
    event = _managed_event(code)
    _require_csrf()
    if events.reopen(event, current_user):
        db.session.commit()
    return redirect(_manage_or_page(event), code=303)


# ── Step 1q2: the manage page of an event (K26, docs/design/event-beheer.html) ──

def _manage_event(code):
    """The event whose manage page this viewer may open (event_manage.can_open), else 404."""
    from app import event_manage
    event = events.by_code(code)
    if event is None or not event_manage.can_open(event, current_user):
        abort(404)
    return event


@events_bp.route('/events/<code>/beheer')
@login_required
def manage(code):
    """Step 1q2, step 1r (K26, K27; docs/design/familietest-2.html E1 to E3):
    in this order the share card (after the event), Invite (open until the
    first day begins), Phase with the button to the next phase, the open
    reports (for whoever moderates) and the issues, each with a link to its
    manage screen. The organiser of a non-archived event and the moderators."""
    from app import event_manage, reports
    from app.routes.issues import _inject_phase_labels
    event = _manage_event(code)
    if event.code != code:
        return redirect(url_for('events.manage', code=event.code), code=301)
    issue_list = event_manage.issues_of(event)
    moderates = event_manage.moderates(event, current_user)
    rows = event_manage.open_rows(event, current_user, issue_list) if moderates else []
    # Step 1t (C3): a chart disputed as not relevant by NOT_RELEVANT_MIN participants on top, with the number.
    from app import facts as facts_mod
    not_relevant = facts_mod.not_relevant_counts(r.obj.fact_post_id for r in rows if r.kind == 'dispute')
    rows.sort(key=lambda r: not (r.kind == 'dispute' and r.obj.fact_post_id in not_relevant))
    organiser = event_manage.is_organiser_now(event, current_user)
    manageable = (set(i.id for i in issue_list) if organiser
                  else issues.manageable_issue_ids(current_user, issue_list))
    content_i18n.preload([event], 'name', 'note')
    content_i18n.preload(issue_list, 'title')
    content_i18n.preload([r.obj.fact for r in rows if r.kind == 'dispute'], 'fact_title', 'body')
    content_i18n.preload([r.obj for r in rows if r.kind == 'dispute'], 'note')
    from app.routes.forum import _auto_translate
    labels = _inject_phase_labels()
    archived = event.archived_at is not None
    share_card = events.share_card(event, current_user)
    # K28: a public event stays closed, so no line that everyone can still take part.
    unfinished = ([i for i in issue_list if not issues.is_finished(i)]
                  if share_card and not events.manual_close() else [])
    phases = []
    for issue in unfinished:
        label = labels['phase_labels'].get(issue.phase, issue.phase)
        if label not in phases:
            phases.append(label)
    lang = i18n.current()
    invite = events.can_manage(event, current_user) and not archived
    return render_template(
        'events/manage.html', event=event, rows=rows, issue_list=issue_list, moderates=moderates, not_relevant=not_relevant,
        proposal_counts=event_manage.proposal_counts([i.id for i in issue_list]),
        wait_bucket=reports.wait_bucket, can_manage=lambda issue: False,
        auto_translate=_auto_translate(),
        may_hide_proposal=lambda p: issues.can_hide_proposal(current_user, p),
        may_delete_proposal=lambda p: issues.can_delete_proposal(current_user, p),
        may_delete_issue=lambda i: issues.can_delete_issue(current_user, i),
        may_manage_issue=lambda i: i.id in manageable,
        archived=archived, share_card=share_card, unfinished=unfinished,
        unfinished_phases=', '.join(str(p) for p in phases),
        # Step 1r (A2b): Invite is open until the first day begins; nothing is remembered.
        invite=invite, invite_open=events.has_not_begun(event),
        link=tenants.external_url('events.page', code=event.code),
        invitation=events.invitation_text(event, lang) if invite else None,
        event_phase=events.current_phase(event), event_phases=event.phases,
        next_phase=events.next_phase(event),
        can_step=events.can_step(event, current_user) and bool(issue_list) and not archived,
        can_close=events.can_close(event, current_user), can_reopen=events.can_reopen(event, current_user),
        settings=events.can_manage(event, current_user) and not archived, **labels)


@events_bp.route('/events/<code>/beheer/melding/<kind>/<int:item_id>', methods=['POST'])
@login_required
def manage_report(code, kind, item_id):
    """A report on the manage page: "Do nothing" (or "No violation") for a
    contribution, fact, proposal or issue, and "Close issue" for an issue.
    Moving, hiding and deleting go through their own routes, as in /moderator."""
    from app import event_manage, reports
    event = _manage_event(code)
    _require_csrf()
    kind = {'bijdrage': 'post', 'feit': 'post', 'voorstel': 'proposal', 'vraagstuk': 'issue'}.get(kind)
    melding = reports.find(kind, item_id) if kind else None
    if melding is None or melding.issue is None or melding.issue.event_id != event.id:
        abort(404)
    if not issues.can_moderate_content(current_user, melding.issue) or melding.author_id == current_user.id:
        abort(403)
    action = request.form.get('action')
    if action == 'handhaven':
        reports.resolve(melding, 'handhaven', None, current_user)
    elif action == 'sluiten' and kind == 'issue':
        issue = melding.issue
        issue.is_closed = True
        if issue.thread is not None:
            issue.thread.is_closed = True
        issues.log_action(current_user, 'close_issue', 'issue', issue.id, issue.title)
        reports.resolve(melding, 'gesloten', None, current_user)
    else:
        abort(400)
    db.session.commit()
    return redirect(url_for('events.manage', code=event.code) + '#meldingen', code=303)


@events_bp.route('/events/<code>/beheer/<int:issue_id>')
@login_required
def manage_issue(code, issue_id):
    """The manage screen of one issue of the event (moderator/beheer.html), with
    the link back to the manage page of the event and only the buttons this
    viewer may use."""
    from app import event_manage
    from app.models import Issue
    from app.routes.admin import issue_manage_page
    event = _manage_event(code)
    issue = db.session.get(Issue, issue_id)
    if issue is None or issue.event_id != event.id:
        abort(404)
    if not (event_manage.is_organiser_now(event, current_user) or issues.can_manage_issue(current_user, issue)):
        abort(404)
    back = url_for('events.manage', code=event.code)
    return issue_manage_page(issue, back_url=back, after_delete=back)


@events_bp.route('/events/<code>/niet-meer-meedoen', methods=['GET', 'POST'])
@login_required
def stop(code):
    """Step 1o3 (K24): "Stop taking part". With JavaScript the question
    appears in the row on /events; without it this small confirmation page.
    POST removes the participation and goes back to /events without a
    message (R1: the event is gone from the list). Not for the organiser."""
    event = events.by_code(code)
    if event is None:
        abort(404)
    if not events.can_stop(event, current_user):
        abort(403)
    if request.method == 'POST':
        _require_csrf()
        events.stop(event, current_user)
        db.session.commit()
        return redirect(url_for('events.lookup'), code=303)
    content_i18n.preload([event], 'name')
    return render_template('events/stop.html', event=event)
