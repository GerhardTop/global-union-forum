import os
import resend as _resend
from flask import has_request_context

FROM_ADDRESS = "Global Union Forum <noreply@globalunionforum.org>"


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
    from flask_babel import force_locale
    from app import i18n
    with force_locale(i18n.normalize(lang) if lang else i18n.current()):
        return render_template('email/_home_link.html', home_url=url_for('main.index', _external=True))


def with_home_footer(html: str, lang=None) -> str:
    try:
        return html + home_footer(lang)
    except Exception as e:  # noqa: BLE001  never let the footer stop a mail
        print(f"[MAIL] footer mislukt: {e}", flush=True)
        return html


def send_email(to: str, subject: str, html: str) -> bool:
    api_key = os.environ.get("RESEND_API_KEY", "")
    if not api_key:
        print("[MAIL] RESEND_API_KEY niet ingesteld — e-mail niet verstuurd", flush=True)
        return False
    _resend.api_key = api_key
    try:
        _resend.Emails.send({
            "from": FROM_ADDRESS,
            "to": [to],
            "subject": subject,
            "html": html,
        })
        print(f"[MAIL] OK → {to} (IP: {_client_ip()})", flush=True)
        return True
    except Exception as e:
        print(f"[MAIL] FOUT → {to} (IP: {_client_ip()}): {e}", flush=True)
        return False


def send_error_email(error: str, traceback_str: str) -> None:
    api_key = os.environ.get("RESEND_API_KEY", "")
    if not api_key:
        print("[MAIL] send_error_email: RESEND_API_KEY niet ingesteld", flush=True)
        return
    _resend.api_key = api_key
    html = (
        f"<h2>500 error op Global Union Forum</h2>"
        f"<p><strong>Fout:</strong> {error}</p>"
        f"<pre style='background:#f5f5f5;padding:16px;font-size:12px;'>{traceback_str}</pre>"
    )
    try:
        _resend.Emails.send({
            "from": FROM_ADDRESS,
            "to": ["top.gerhard@gmail.com"],
            "subject": "⚠️ Global Union Forum — 500 error",
            "html": html,
        })
        print(f"[MAIL] send_error_email OK (IP: {_client_ip()})", flush=True)
    except Exception as e:
        print(f"[MAIL] send_error_email FOUT (IP: {_client_ip()}): {e}", flush=True)
