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
/events/<code>/volgen         POST: follow the event, or no longer
"""
from datetime import timedelta

from flask import Blueprint, Response, abort, flash, redirect, render_template, request, url_for
from flask_babel import gettext
from flask_login import current_user, login_required

from app import content_i18n, db, events, i18n, issues, limiter
from app.routes.forum import _require_csrf, _rules_first_redirect, refuse_if_suspended
from app.utils import _pop_form_state, _stash_form_state, real_client_ip, safe_next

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
        'event_day': [b.date().isoformat() for b, _e in days] or [''],
        'event_from': [b.strftime('%H:%M') for b, _e in days] or ['09:00'],
        # An end at 00:00 belongs to the day before: shown as 24:00 would not
        # parse, so the end of the day is 23:59.
        'event_to': [(e - timedelta(minutes=1) if e.date() > b.date() else e).strftime('%H:%M')
                     for b, e in days] or ['17:00'],
    }


def _render(event, errors, data):
    from app import status
    from app.routes.issues import _inject_phase_labels
    rows = events._ordered(event) if event is not None else []
    if event is not None:
        content_i18n.preload([event], 'name', 'note')
        content_i18n.preload(rows, 'title')
    # Step 1j: the section Visibility not in "New event"; in the settings only
    # after the last day, or when the event is public.
    visibility = event is not None and (event.shared_at is not None or events.state(event) == 'finished')
    return render_template('events/form.html', event=event, errors=errors or {}, form_data=data or {},
                           fresh=not data, rows=rows, locked=events.votes_locked(event),
                           voter_min=status.get_thresholds()['voter_min'], visibility=visibility,
                           add_issue=events.can_add_issue(event, current_user) if event is not None else False,
                           event_days_max=issues.EVENT_DAYS_MAX, can_share=events.can_share(event, current_user)
                           if event is not None else False, timezones=events.timezone_choices(),
                           default_timezone=events.DEFAULT_TIMEZONE,
                           can_delete=events.can_delete(event, current_user) if event is not None else False,
                           **_inject_phase_labels())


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
        # TRANSLATORS: message after making a new event.
        flash(gettext('Event created.'), 'success')
        return redirect(url_for('events.page', code=event.code), code=303)
    errors, data = _pop_form_state('event_new')
    return _render(None, errors, data)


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
    if request.method == 'POST':
        _require_csrf()
        values, errors = events.parse_form(request.form)
        if errors:
            _stash_form_state(key, errors, _form_data(request.form))
            return redirect(url_for('events.settings', code=event.code), code=303)
        events.update(event, values)
        db.session.commit()
        # TRANSLATORS: message on the event page after saving its settings.
        flash(gettext('Settings saved.'), 'success')
        return redirect(url_for('events.page', code=event.code), code=303)
    errors, data = _pop_form_state(key)
    return _render(event, errors, data or _data_of(event))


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


@events_bp.route('/events/verlaten')
def leave():
    """K9: "See the issues outside this event": the session forgets the
    current event (the access to its issues stays) and Have your say opens."""
    events.leave()
    return redirect(url_for('issues.index'))


@events_bp.route('/<eventcode:code>')
# Step 1i: the rate limit of the field for a code also for unknown codes in the address (only misses count).
@limiter.limit('10 per minute', key_func=real_client_ip, deduct_when=lambda resp: resp.status_code == 404,
               exempt_when=lambda: not events.enabled())
def page(code):
    from app import issue_lifecycle  # noqa: F401  (participants in the counts)
    from app.models import Issue
    from app.routes.issues import _inject_phase_labels
    from sqlalchemy.orm import selectinload
    event = events.by_code(code)
    if event is None:
        return _gone()
    if event.code != code:   # step 1i: lower case, permanently to the address in upper case
        return redirect(url_for('events.page', code=event.code), code=301)
    events.grant(event)
    if not events.is_shared(event):
        events.mark_noindex()
    events.enter(event)   # step 1e: the bar and the current event (not for a shared or archived event)
    rows = Issue.query.options(selectinload(Issue.created_by)).filter(Issue.event_id == event.id) \
        .order_by(Issue.event_position, Issue.id).all()
    content_i18n.preload([event], 'name', 'note')
    content_i18n.preload(rows, 'title')
    counted = events.issue_rows(rows)
    archived = event.archived_at is not None
    manage = events.can_manage(event, current_user) and not archived
    unfinished = [i for i in rows if not issues.is_finished(i)]
    labels = _inject_phase_labels()
    phases = []
    for issue in unfinished:
        label = labels['phase_labels'].get(issue.phase, issue.phase)
        if label not in phases:
            phases.append(label)
    link = url_for('events.page', code=event.code, _external=True)
    lang = i18n.current()
    logged_in = current_user.is_authenticated
    can_follow = events.can_follow(event, current_user) and not archived
    return render_template(
        'events/page.html', event=event, rows=counted, archived=archived, manage=manage,
        add_issue=events.can_add_issue(event, current_user), share_card=events.share_card(event, current_user),
        unfinished=unfinished, unfinished_phases=', '.join(str(p) for p in phases),
        # Step 1j (K19, K20): the phase of the event, the line per state, following.
        event_phase=events.current_phase(event), event_phases=event.phases,
        next_phase=events.next_phase(event), can_step=events.can_step(event, current_user) and bool(rows),
        state_line=None if archived else events.state_line(event),
        can_follow=can_follow, following=events.is_following(event, current_user) if can_follow else False,
        logged_in=logged_in,
        where=events.where(event), link=link, when=events.when_lines(event, lang),
        local_days=events.local_days(event) if event.format in ('online', 'hybrid') else None,
        invitation=events.invitation_text(event, lang) if manage else None, **labels)


@events_bp.route('/events')
@limiter.limit('10 per minute', key_func=real_client_ip, exempt_when=lambda: 'code' not in request.args)
def lookup():
    """Step 1g (K15): the page Events. With ?code= the field "Do you have an
    event code?" of step 1d: upper case, spaces and hyphens do not matter."""
    if 'code' in request.args:
        event = events.by_code(request.args.get('code'))
        if event is None or event.archived_at is not None:
            # TRANSLATORS: after typing an event code that does not exist.
            flash(gettext('We do not know this event code. Check the code or ask the organiser.'), 'error')
            return redirect(url_for('events.lookup') + '#eventcode')
        return redirect(url_for('events.page', code=event.code))
    logged_in = current_user.is_authenticated
    request_block = logged_in and events.can_request(current_user)
    errors, data = _pop_form_state('event_request') if request_block else ({}, {})
    return render_template(
        'events/index.html', can_create=events.can_create(current_user),
        your_events=events.your_events(current_user) if logged_in else [],
        request_block=request_block, last=events.last_request(current_user) if request_block else None,
        errors=errors or {}, form_data=data or {})


# ── Step 1g: the request to organise events (K14) ────────────────────────

def _request_error(code):
    if code == 'empty':
        # TRANSLATORS: error under the field of a request to organise events: it is empty.
        return gettext('Write what you want to organise an event for.')
    # TRANSLATORS: error under the field of a request to organise events: more than 500 characters.
    return gettext('Use at most 500 characters.')


@events_bp.route('/events/verzoek', methods=['POST'])
@login_required
def request_new():
    _require_csrf()
    if not events.can_request(current_user):
        abort(403)
    text, error = events.parse_request(request.form.get('text'))
    if error:
        _stash_form_state('event_request', {'text': _request_error(error)}, {'text': text})
        return redirect(url_for('events.lookup') + '#organiseren', code=303)
    if events.submit_request(current_user, text, lang=i18n.current()) is None:
        return redirect(url_for('events.lookup') + '#organiseren', code=303)
    db.session.commit()
    # TRANSLATORS: message after sending a request to organise events.
    flash(gettext('Your request has been sent.'), 'success')
    return redirect(url_for('events.lookup') + '#organiseren', code=303)


def _open_request_or_back():
    req = events.open_request(current_user)
    return req, (None if req is not None else redirect(url_for('events.lookup') + '#organiseren'))


@events_bp.route('/events/verzoek/wijzigen', methods=['GET', 'POST'])
@login_required
def request_edit():
    req, back = _open_request_or_back()
    if back is not None:
        return back
    if request.method == 'POST':
        _require_csrf()
        text, error = events.parse_request(request.form.get('text'))
        if error:
            _stash_form_state('event_request_edit', {'text': _request_error(error)}, {'text': text})
            return redirect(url_for('events.request_edit'), code=303)
        req.text = text
        req.lang = i18n.current()
        content_i18n.invalidate(req)
        db.session.commit()
        # TRANSLATORS: message after changing a request to organise events.
        flash(gettext('Your request has been changed.'), 'success')
        return redirect(url_for('events.lookup') + '#organiseren', code=303)
    errors, data = _pop_form_state('event_request_edit')
    return render_template('events/request_edit.html', req=req, errors=errors or {},
                           text=(data or {}).get('text', req.text))


@events_bp.route('/events/verzoek/intrekken', methods=['GET', 'POST'])
@login_required
def request_withdraw():
    req, back = _open_request_or_back()
    if back is not None:
        return back
    if request.method == 'POST':
        _require_csrf()
        events.withdraw_request(req)
        db.session.commit()
        # TRANSLATORS: message after withdrawing a request to organise events.
        flash(gettext('Your request has been withdrawn.'), 'success')
        return redirect(url_for('events.lookup') + '#organiseren', code=303)
    return render_template('events/request_withdraw.html', req=req)


def _qr(code, kind):
    event = _managed_event(code)
    data = events.qr(url_for('events.page', code=event.code, _external=True), kind)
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
        # TRANSLATORS: after "Make a new link": the old link and QR code no longer work.
        flash(gettext('There is a new link. The old link and QR code no longer work.'), 'success')
        return redirect(url_for('events.page', code=event.code), code=303)
    content_i18n.preload([event], 'name')
    return render_template('events/new_link.html', event=event)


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
    if action == 'share' and event.shared_at is None:
        events.share(event, current_user)
        # TRANSLATORS: after "Make public": the issues of the event are now in the overview for everyone.
        flash(gettext('The issues are now publicly accessible.'), 'success')
    elif action == 'later':
        events.dismiss_share(event)
    elif action == 'unshare' and event.shared_at is not None:
        events.unshare(event, current_user)
        # TRANSLATORS: after "No longer public": the event is visible only to its participants again.
        flash(gettext('The event is only visible to its participants again.'), 'success')
    else:
        abort(400)
    db.session.commit()
    back = request.form.get('back')
    target = url_for('events.settings', code=event.code) if back == 'settings' else url_for('events.page', code=event.code)
    return redirect(target, code=303)


# ── Step 1j: one phase for the whole event (K19), following it (K20) ─────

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
        # TRANSLATORS: message on the event page after moving all its issues on; %(phase)s is the name of the phase.
        flash(gettext('All issues are now in the phase %(phase)s.', phase=label), 'success')
        return redirect(url_for('events.page', code=event.code), code=303)
    content_i18n.preload([event], 'name')
    # Step 1k (artboard 1f): what changes per step; a stronger warning before Voting.
    return render_template('events/next_phase.html', event=event, phase_label=label, upcoming=upcoming,
                           current=events.current_phase(event), to_voting=upcoming == 'stemmen')


@events_bp.route('/events/<code>/volgen', methods=['POST'])
@login_required
def follow(code):
    """"Follow this event" on or off (K20): logged in, not the organiser.
    Works without JavaScript (a form); back to the event page."""
    event = events.by_code(code)
    if event is None:
        abort(404)
    _require_csrf()
    if not events.can_follow(event, current_user) or (event.archived_at is not None
                                                      and not events.is_following(event, current_user)):
        abort(403)
    events.toggle_follow(event, current_user)
    db.session.commit()
    return redirect(url_for('events.page', code=event.code) + '#eventTitle', code=303)
