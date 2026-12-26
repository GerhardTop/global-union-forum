"""GET /health (app/routes/intern.py) and the uptime check that calls it
(.github/workflows/uptime.yml): 200 with a short JSON answer when the app runs
and the database answers, else 503; nothing about users, versions or secrets;
no rate limit, no activity for the session and no session cookie.
"""
import os
import re

from app import sessions
from tests.test_issue_polish import _req, make_user  # noqa: F401  (fixture)
from tests.test_session_timeout import Clock, _signed_in

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def test_healthy_answers_200_with_only_the_status(client):
    resp = client.get('/health')
    assert resp.status_code == 200
    assert resp.get_json() == {'status': 'ok'}
    assert resp.headers['Cache-Control'] == 'no-store'
    assert 'Set-Cookie' not in resp.headers


def test_without_the_database_it_answers_503(client, monkeypatch):
    from app import db

    def down(*a, **k):
        raise RuntimeError('database is down')
    monkeypatch.setattr(db.session, 'execute', down)
    resp = client.get('/health')
    assert resp.status_code == 503
    assert resp.get_json() == {'status': 'unavailable'}
    assert 'database is down' not in resp.get_data(as_text=True)


def test_no_session_cookie_and_no_activity_for_a_signed_in_browser(app, make_user, monkeypatch):
    clock = Clock(monkeypatch)
    member = make_user()
    client = _signed_in(app, member)
    with client.session_transaction() as s:
        started = s[sessions.LAST_ACTIVE]
    clock.advance(3600)
    resp = client.get('/health')
    assert resp.status_code == 200
    assert 'Set-Cookie' not in resp.headers
    with client.session_transaction() as s:
        assert s[sessions.LAST_ACTIVE] == started and s['_user_id'] == str(member.id)


def test_no_rate_limit():
    from app import limiter
    import app.routes.intern  # noqa: F401  (registers the exemption)
    # Flask-Limiter keeps the exempt views under a name made of the module and the view.
    assert any(name.startswith('app.routes.intern.') and name.endswith('.health')
               for name in limiter._route_exemptions)


def _workflow():
    with open(os.path.join(ROOT, '.github', 'workflows', 'uptime.yml'), encoding='utf-8') as f:
        return f.read()


def test_the_uptime_workflow_runs_every_15_minutes_and_by_hand_only():
    wf = _workflow()
    on = re.search(r'^on:\n(.*?)^\S', wf, re.S | re.M).group(1)
    triggers = re.findall(r'^  (\w+):', on, re.M)
    assert triggers == ['schedule', 'workflow_dispatch']   # never on push: Render must not wait for it
    assert "- cron: '*/15 * * * *'" in on
    assert re.search(r'^permissions:\n  contents: read$', wf, re.M)
    # Since 27 December 2026 only /livez (no database); the script does the attempts.
    assert 'run: flask_registration/scripts/ci/uptime_check.sh' in wf
    assert '/health' not in wf.split('name: Uptime', 1)[1]
