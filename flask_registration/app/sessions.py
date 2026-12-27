"""Sessions (decision Gerhard, 17 December 2026).

A member is signed out after SESSION_IDLE_HOURS_MEMBER (24) hours without
activity, whoever can moderate or more (User.can_moderate: an admin, a
moderator or a senior moderator) after SESSION_IDLE_HOURS_MODERATOR (2) hours,
and everyone in any case SESSION_MAX_DAYS (7) days after signing in. The
session is permanent and its cookie lasts as long as that last limit
(PERMANENT_SESSION_LIFETIME); the limits themselves are checked here, on every
request, with two times in the session: when you signed in and when you were
last active.

Requests the page makes by itself (BACKGROUND_ENDPOINTS, and any request with
the header X-GU-Background) are not activity: otherwise an open tab would stay
signed in for ever.

After the limit (27 December 2026, both brands): a page that is open to
visitors is shown as a visitor, quietly, without a message; so is the page
after a background request found the session run out. A page that needs
signing in, and every POST, goes to the login page with the page to come back
to (next, and remember_return for signing in with Google), and only there one
short line says why. A POST is not carried out later: for a POST the page to
come back to is the page the form was on.
"""
from datetime import datetime, timedelta

from flask import current_app, flash, redirect, request, session, url_for
from flask_babel import gettext

LOGIN_AT = '_login_at'
LAST_ACTIVE = '_last_active'
# The page in which the session ran out: the drafts in the browser stay there
# (and on the login page), so the same member gets them back after signing in.
EXPIRED_NOW = 'guf.session_expired'
# A background request found the session run out: the next page is the page in which it ran out.
EXPIRED_PENDING = '_expired_pending'

# The requests the page makes by itself: the bell and the event page
# (profile.live), the live discussion (forum.discussion_live). The health
# check (NO_SESSION_ENDPOINTS in app/__init__.py) is skipped entirely. The automatic
# machine translations send X-GU-Background (_mt_script.html).
BACKGROUND_ENDPOINTS = frozenset({'profile.live', 'forum.discussion_live'})
BACKGROUND_HEADER = 'X-GU-Background'


def _now():
    return datetime.utcnow().timestamp()


def idle_limit(user):
    """The time without activity after which `user` is signed out."""
    hours = (current_app.config['SESSION_IDLE_HOURS_MODERATOR'] if user.can_moderate()
             else current_app.config['SESSION_IDLE_HOURS_MEMBER'])
    return timedelta(hours=hours)


def max_age():
    return timedelta(days=current_app.config['SESSION_MAX_DAYS'])


def login(user):
    """Sign `user` in: a permanent session with the time of signing in. Every
    place that signs in uses this, not login_user itself."""
    from flask_login import login_user
    session.permanent = True
    now = _now()
    session[LOGIN_AT] = now
    session[LAST_ACTIVE] = now
    login_user(user)


def is_background():
    return request.endpoint in BACKGROUND_ENDPOINTS or request.headers.get(BACKGROUND_HEADER) == '1'


def expired(user, now=None):
    now = _now() if now is None else now
    login_at = session.get(LOGIN_AT)
    last = session.get(LAST_ACTIVE)
    if login_at is None or last is None:
        return False
    return (now - last > idle_limit(user).total_seconds()
            or now - login_at > max_age().total_seconds())


def _return_path():
    """The page to come back to: for a GET the page itself, for a POST the
    page the form was on (the Referer, only a path of this site)."""
    from app.utils import safe_next
    if request.method == 'GET':
        return safe_next(request.full_path.rstrip('?'), None)
    ref = request.referrer or ''
    if ref.startswith(request.host_url):
        return safe_next('/' + ref[len(request.host_url):], None)
    return None


def _mark_expired():
    """The session ran out in this request: the drafts stay on this page (no message here)."""
    request.environ[EXPIRED_NOW] = True


def _tell_expired():
    """The line on the login page, only when someone is sent there after the session ran out."""
    from app import login_manager
    # TRANSLATORS: on the login page, after being signed out for not being active for a while and then sending a form or opening a page for members.
    flash(gettext('You were logged out because you were not active for a while. Log in again to continue.'),
          login_manager.login_message_category)


def enforce():
    """before_request: sign out after the limits; otherwise note the activity."""
    from flask_login import current_user, logout_user
    from app import i18n
    from app import NO_SESSION_ENDPOINTS
    from app.utils import remember_return
    if request.endpoint in NO_SESSION_ENDPOINTS:
        return None   # the health check: no activity, nothing changes
    if not current_user.is_authenticated:
        if session.get(EXPIRED_PENDING) and not is_background():
            session.pop(EXPIRED_PENDING)
            _mark_expired()
        return None
    now = _now()
    if session.get(LOGIN_AT) is None:
        # A session from before these rules: it counts from now.
        session.permanent = True
        session[LOGIN_AT] = now
        session.setdefault(LAST_ACTIVE, now)
    if not expired(current_user, now):
        if not is_background():
            session[LAST_ACTIVE] = now
        return None
    lang = i18n.current()
    logout_user()
    session.clear()
    session['lang'] = lang
    if is_background():
        # A background request has nothing to show: the next page is where it ran out.
        session[EXPIRED_PENDING] = True
        return None
    _mark_expired()
    if request.method in ('GET', 'HEAD'):
        # The request goes on as a visitor, without a message: a page for
        # visitors simply shows, a page that needs signing in goes to the login
        # page with next and the line (unauthorized below).
        return None
    _tell_expired()
    back = _return_path()
    remember_return(back, always=True)
    return redirect(url_for('auth.login', next=back) if back else url_for('auth.login'))


def unauthorized():
    """Flask-Login's unauthorized handler: to the login page with next (a
    path of this site), and remember_return for signing in with Google. When
    the session just ran out, the line that says so instead of its message."""
    from app import login_manager
    from app.utils import remember_return
    if request.environ.get(EXPIRED_NOW):
        _tell_expired()
    else:
        flash(str(login_manager.login_message), login_manager.login_message_category)
    back = _return_path()
    remember_return(back, always=True)
    return redirect(url_for('auth.login', next=back) if back else url_for('auth.login'))
