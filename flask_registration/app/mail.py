import os
import re

import resend as _resend
from flask import has_request_context
from app import tenants



def sender():
    """The sender of a mail of the current brand (MAIL_FROM)."""
    return tenants.setting('MAIL_FROM')


def central_sender():
    """The sender of the error mail: central, that of the first brand in the register."""
    return tenants.get(tenants.DEFAULT).settings['MAIL_FROM']


def _client_ip() -> str:
    """
    IP van de aanvrager, voor traceerbaarheid in de mail-logs (analyse van
    Resend-quotumgebruik). Buiten een request-context (bv. een los script)
    is er geen aanvrager — dan 'n.v.t.' i.p.v. laten crashen.
    """
    if not has_request_context():
        return "n.v.t."
    from app.utils import real_client_ip
    return real_client_ip() or "onbekend"


def home_footer(lang=None) -> str:
    """Step 1r (I): the link to the home page at the bottom of every email,
    in the recipient's language (lang; the language of the request when
    unknown). One template (email/_home_link.html); every caller of
    send_email passes its html through with_home_footer."""
    from flask import render_template, url_for
    from app import i18n
    with i18n.force(lang if lang else i18n.current()):
        return render_template('email/_home_link.html', home_url=tenants.external_url('main.index'))


def with_home_footer(html: str, lang=None) -> str:
    try:
        return html + home_footer(lang)
    except Exception as e:  # noqa: BLE001  never let the footer stop a mail
        print(f"[MAIL] footer mislukt: {e}", flush=True)
        return html


def send_email(to: str, subject: str, html: str) -> bool:
    from app import brand_demo
    if brand_demo.is_demo_address(to):
        return False    # step 4 (F): an account of the demo gets no mail
    api_key = os.environ.get("RESEND_API_KEY", "")
    if not api_key:
        print("[MAIL] RESEND_API_KEY niet ingesteld — e-mail niet verstuurd", flush=True)
        return False
    _resend.api_key = api_key
    try:
        message = {"from": sender(), "to": [to], "subject": subject, "html": html}
        reply_to = tenants.setting('MAIL_REPLY_TO')
        if reply_to:
            message["reply_to"] = reply_to
        _resend.Emails.send(message)
        print(f"[MAIL] OK → {to} (IP: {_client_ip()})", flush=True)
        return True
    except Exception as e:
        print(f"[MAIL] FOUT → {to} (IP: {_client_ip()}): {e}", flush=True)
        return False


# ── Error mail ───────────────────────────────────────────────────────────────
# One mail per kind of error (the exception's type name) per brand per cooldown window
# (_should_send_error_mail in app/__init__.py), for a crash in a request (the
# 500 handler) and for a failure in a background task (translations after
# saving, the hourly tick, the daily digest). The address comes from
# ERROR_MAIL_TO; without it no mail, only a log line. No personal data in the
# mail: the path, the method, the type of error, a user id and the traceback,
# never form contents, cookies, query strings or email addresses.

# The subjects name the brand where the error happened (its SITE_NAME).
ERROR_SUBJECT = "{site}: 500 error"
TASK_ERROR_SUBJECT = "{site}: error in a background task"


def error_subject(task=None):
    template = TASK_ERROR_SUBJECT if task else ERROR_SUBJECT
    try:
        return tenants.named(template)
    except Exception:  # noqa: BLE001  the error mail must work without a brand too
        return template.replace('{site}', 'Open Democracy Platform')

_EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+(\.[\w-]+)+")
# SQLAlchemy puts the bound values of a failed statement in its message.
_SQL_PARAMS_RE = re.compile(r"\[parameters: .*?\](?=\n|$)", re.S)


def scrub(text: str) -> str:
    """Leave out what may be personal data: the values of a failed SQL
    statement and anything that looks like an email address."""
    text = _SQL_PARAMS_RE.sub("[parameters: left out]", text or "")
    return _EMAIL_RE.sub("[email]", text)


def _error_details(exc, task=None):
    """The rows of the mail: (label, value), without personal data."""
    rows = [("Brand", _brand())]
    if task:
        rows.append(("Task", task))
    if has_request_context():
        from flask import request
        rows.append(("Request", f"{request.method} {request.path}"))
        try:
            from flask_login import current_user
            if current_user.is_authenticated:
                rows.append(("User id", str(current_user.get_id())))
        except Exception:  # noqa: BLE001  no user loader or no session: leave it out
            pass
    rows.append(("Error", type(exc).__name__))
    return rows


def send_error_email(exc, task=None) -> bool:
    """Send the error mail for `exc` to ERROR_MAIL_TO; True when it went out.
    Call report_error, which also applies the one-mail-per-kind limit."""
    from flask import current_app
    import html as _html
    import traceback as _tb
    to = (current_app.config.get("ERROR_MAIL_TO") or "").strip()
    kind = type(exc).__name__
    if not to:
        current_app.logger.error("Error %s%s: no mail, ERROR_MAIL_TO is not set",
                                 kind, f" in {task}" if task else "")
        return False
    api_key = os.environ.get("RESEND_API_KEY", "")
    if not api_key:
        current_app.logger.error("Error %s: no mail, RESEND_API_KEY is not set", kind)
        return False
    _resend.api_key = api_key
    trace = scrub("".join(_tb.format_exception(type(exc), exc, exc.__traceback__)))
    rows = "".join(f"<tr><th align='left'>{_html.escape(k)}</th><td>{_html.escape(v)}</td></tr>"
                   for k, v in _error_details(exc, task))
    body = (
        f"<h2>{_html.escape(error_subject(task))}</h2>"
        f"<table>{rows}</table>"
        f"<p><strong>Message:</strong> {_html.escape(scrub(str(exc)))}</p>"
        f"<pre style='background:#f5f5f5;padding:16px;font-size:12px;'>{_html.escape(trace)}</pre>"
    )
    try:
        _resend.Emails.send({
            "from": central_sender(),
            "to": [to],
            "subject": error_subject(task),
            "html": body,
        })
        current_app.logger.info("Error mail sent: %s", kind)
        return True
    except Exception as e:  # noqa: BLE001  the mail must never cause a second error
        current_app.logger.error("Error mail failed (%s): %s", kind, e)
        return False


def _brand():
    """The slug of the brand where the error happened ("-" when none is known)."""
    try:
        return tenants.slug()
    except Exception:  # noqa: BLE001  the error mail must work without a brand too
        return "-"


def report_error(exc, task=None) -> bool:
    """Mail `exc` (at most one mail per kind of error per brand per cooldown
    window). `task` names the background task; leave it out in a request.
    Never raises."""
    try:
        from app import _should_send_error_mail
        if not _should_send_error_mail(f"{_brand()}:{type(exc).__name__}"):
            return False
        return send_error_email(exc, task=task)
    except Exception as e:  # noqa: BLE001
        print(f"[MAIL] report_error failed: {e}", flush=True)
        return False
