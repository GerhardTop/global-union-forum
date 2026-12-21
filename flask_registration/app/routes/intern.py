"""
Interne endpoints voor periodieke taken (fase E, stap 5b).

POST /intern/tik draait elk uur (GitHub Actions, .github/workflows/tik.yml):
de faseovergangen van publieke voorstellen en de dagelijkse samenvatting, en
het vangnet voor de vertalingen van vraagstukken, voorstellen en feiten
(content_jobs.backfill; het aantal gedaan en mislukt staat in de uitvoer), en
het vastleggen van de maandcijfers van de vorige maand (app/metrics.py).
Alleen met het juiste geheim: de omgevingsvariabele TICK_SECRET, meegestuurd
als "Authorization: Bearer <geheim>". Is TICK_SECRET niet gezet, dan staat
het endpoint uit (403), zodat het nooit onbeschermd open staat.

GET /health is open: 200 when the app runs and the database answers, else
503, for the uptime check (.github/workflows/uptime.yml). No user data,
versions or secrets in the answer; no rate limit, no activity for the session
(app/sessions.py) and no session cookie (NO_SESSION_ENDPOINTS in app/__init__.py).
"""
import hmac
import os

from flask import Blueprint, abort, current_app, jsonify, request
from sqlalchemy import text

from app import db, limiter

intern = Blueprint('intern', __name__)


def _authorized():
    secret = os.environ.get('TICK_SECRET', '')
    if not secret:
        return False
    header = request.headers.get('Authorization', '')
    expected = f'Bearer {secret}'
    return hmac.compare_digest(header.encode('utf-8'), expected.encode('utf-8'))


@intern.route('/health')
@limiter.exempt
def health():
    try:
        db.session.execute(text('SELECT 1'))
    except Exception as exc:  # noqa: BLE001  any failure means: not healthy
        db.session.rollback()
        current_app.logger.error('Health check: database did not answer: %s', type(exc).__name__)
        return _no_store(jsonify(status='unavailable'), 503)
    return _no_store(jsonify(status='ok'), 200)


def _no_store(response, status):
    response.status_code = status
    response.headers['Cache-Control'] = 'no-store'
    return response


@intern.route('/intern/tik', methods=['POST'])
def tik():
    if not _authorized():
        abort(403)
    from app import content_jobs, digest
    result = digest.tick()
    # Multilingual phase 2: the safety net for the content translated right
    # away (what the background thread missed). Skipped while the backlog run
    # of /admin/vertalingen is busy: it does the same work.
    if content_jobs.backlog_running():
        result['translations'] = 0
        result['translations_failed'] = 0
        result['translations_skipped'] = 'backlog run busy'
    else:
        tally = content_jobs.Tally()
        result['translations'] = content_jobs.backfill(tally=tally)
        tally.log('tick')
        result['translations_failed'] = tally.failed
    # Background figures: selection rounds that waited or failed (behind
    # BACKGROUND_FIGURES; with the switch off this does nothing).
    from app import background_figures
    result['charts'], result['charts_failed'] = background_figures.backfill()
    # Step 3a: the catalogue of Eurostat's main tables, once a week.
    result['eurostat_catalog'] = background_figures.refresh_eurostat_catalog()
    # Monthly figures (app/metrics.py): the previous month is closed on the
    # first tick of a new month; the page views of this process are written.
    from app import metrics
    try:
        result['monthly_metrics'] = metrics.close_previous()
        metrics.flush()
    except Exception:   # never the tick itself
        current_app.logger.warning('Monthly figures: closing failed', exc_info=True)
        result['monthly_metrics'] = 0
    # AI usage (app/ai_usage.py): rows older than 24 months go.
    from app import ai_usage
    try:
        result['ai_usage_removed'] = ai_usage.purge()
    except Exception:   # never the tick itself
        current_app.logger.warning('AI usage: purge failed', exc_info=True)
        result['ai_usage_removed'] = 0
    return jsonify(result)
