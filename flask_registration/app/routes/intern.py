"""
Interne endpoints voor periodieke taken (fase E, stap 5b).

POST /intern/tik draait elk uur (GitHub Actions, .github/workflows/tik.yml):
de faseovergangen van publieke voorstellen en de dagelijkse samenvatting, en
het vangnet voor de vertalingen van vraagstukken, voorstellen en feiten
(content_jobs.backfill; het aantal gedaan en mislukt staat in de uitvoer), en
het vastleggen van de maandcijfers van de vorige maand (app/metrics.py). Ook
haalt hij gemiste oordelen van de AI in (app/judge_queue.py) en antwoordt hij
503 als het tegoed bij de AI op is of de sleutel niet werkt (ai_usage.check).
Alleen met het juiste geheim: de omgevingsvariabele TICK_SECRET, meegestuurd
als "Authorization: Bearer <geheim>". Is TICK_SECRET niet gezet, dan staat
het endpoint uit (403), zodat het nooit onbeschermd open staat.

GET /health is open: 200 when the app runs and the database answers, else
503, for the uptime check (.github/workflows/uptime.yml). GET /health/all
does the same for every brand that is on (step 4); GET /intern/merken (with
the secret) lists them for the tick, which then calls POST /intern/tik?merk=<slug>
once per brand. No user data,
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
    if not _database_answers():
        return _no_store(jsonify(status='unavailable'), 503)
    return _no_store(jsonify(status='ok'), 200)


def _no_store(response, status):
    response.status_code = status
    response.headers['Cache-Control'] = 'no-store'
    return response


def _brands_on():
    """(slug, primary domain, broken) of every brand that is on."""
    from app import tenants
    return [(t.slug, t.primary_domain, tenants.is_broken(t.slug)) for t in tenants.started(current_app)]


def _database_answers():
    try:
        db.session.execute(text('SELECT 1'))
        return True
    except Exception as exc:  # noqa: BLE001  any failure means: not healthy
        db.session.rollback()
        current_app.logger.error('Health check: database did not answer: %s', type(exc).__name__)
        return False


@intern.route('/health/all')
@limiter.exempt
def health_all():
    """Step 4: every brand that is on, each with its own database, for the
    uptime check (.github/workflows/uptime.yml calls this on the main domain,
    then /health on the domain of every other brand). 200 when all answer,
    else 503; a brand that failed at the start counts as unavailable."""
    from app import tenants
    if tenants.slug() != tenants.DEFAULT:
        abort(404)          # only the main domain names the other brands
    brands = []
    for slug, domain, broken in _brands_on():
        ok = False
        if not broken:
            with tenants.as_brand_in_request(slug):
                ok = _database_answers()
        brands.append({'slug': slug, 'domain': domain, 'status': 'ok' if ok else 'unavailable'})
    healthy = all(b['status'] == 'ok' for b in brands)
    return _no_store(jsonify(status='ok' if healthy else 'unavailable', brands=brands), 200 if healthy else 503)


@intern.route('/intern/merken')
def brands_list():
    """Step 4: the brands the hourly tick has to do (.github/workflows/tik.yml):
    those that are on; a brand that failed at the start is listed apart."""
    from app import tenants
    if not _authorized():
        abort(403)
    if tenants.slug() != tenants.DEFAULT:
        abort(404)
    on = _brands_on()
    return jsonify(brands=[slug for slug, _d, broken in on if not broken],
                   broken=[slug for slug, _d, broken in on if broken])


@intern.route('/intern/tik', methods=['POST'])
def tik():
    """The tick of the brand of the domain, or (step 4) of the brand in
    ?merk=<slug>, when it is on: the workflow calls it once per brand, so a
    failure of one brand never stops another."""
    if not _authorized():
        abort(403)
    from app import tenants
    wanted = request.args.get('merk')
    if not wanted:
        return _tick()
    found = {slug: broken for slug, _d, broken in _brands_on()}
    if wanted not in found:
        abort(404)
    if found[wanted]:
        return _no_store(jsonify(status='unavailable'), 503)
    with tenants.as_brand_in_request(wanted):
        return _tick()


def _tick():
    """The work of the hour. Everything that does not need the AI always
    runs; without credit or a working key the answer is a 503 at the end, so
    the run on GitHub turns red and its owner gets a mail."""
    from app import ai_usage, conduct, content_jobs, digest, judge_queue
    result = digest.tick()
    # The copies of hidden spam: gone after 90 days (app/conduct.py).
    result['spam_copies_removed'] = conduct.purge_copies()
    result['ai'] = ai_usage.check()
    ai_works = result['ai'] != ai_usage.ACCOUNT
    # Judgements that were missed (app/judge_queue.py), before the translations: they matter more.
    if ai_works:
        result.update(judge_queue.catch_up())
    else:
        result.update(judgements=0, judgements_waiting=judge_queue.waiting())
    # Multilingual phase 2: the safety net for the content translated right
    # away (what the background thread missed). Skipped while the backlog run
    # of /admin/vertalingen is busy: it does the same work.
    if not ai_works:
        result['translations'] = result['translations_failed'] = 0
        result['translations_skipped'] = result['ai']
    elif content_jobs.backlog_running():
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
    result['charts'], result['charts_failed'] = background_figures.backfill() if ai_works else (0, 0)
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
    try:
        result['ai_usage_removed'] = ai_usage.purge()
    except Exception:   # never the tick itself
        current_app.logger.warning('AI usage: purge failed', exc_info=True)
        result['ai_usage_removed'] = 0
    from app import old_deleted_texts   # the numbers of the one run; goes with that module
    result['old_deleted_texts'] = old_deleted_texts.counts()
    return _no_store(jsonify(result), 200 if ai_works else 503)
