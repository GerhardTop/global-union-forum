"""AI usage: one row per AI call, on one central place.

Every call to the AI goes through create() (tests/test_ai_usage.py checks
that no other module calls messages.create): it makes the call and writes a
row in ai_usage (time, purpose, model, input and output tokens, tenant) over
its own connection, apart from the caller's transaction, so a rollback there
does not lose it. When writing the row fails, the call still succeeds (a
warning in the log). No user and no text in the table.

AI_MONTHLY_TOKEN_LIMIT (config): above it the tasks that can wait
(OPTIONAL: background figures, determining the area) are skipped
(LimitReached); translation, the quality assessment and the conduct check
always go on. The page /admin/ai-gebruik shows the use per month and purpose
with an estimated price (PRICES).
"""
import logging
from datetime import datetime, timedelta

from flask import current_app

from app import tenants
from app import db

log = logging.getLogger(__name__)


TRANSLATION = 'translation'
QUALITY = 'quality'
ENFORCEMENT = 'enforcement'
BACKGROUND_FIGURES = 'background_figures'
AREA = 'area'
CHECK = 'check'
PURPOSES = (TRANSLATION, QUALITY, ENFORCEMENT, BACKGROUND_FIGURES, AREA, CHECK)
# The tasks that can wait: skipped above the monthly limit.
OPTIONAL = frozenset({BACKGROUND_FIGURES, AREA})

KEEP_MONTHS = 24

# List prices in US dollars per million tokens (input, output), from
# Anthropic's price list of 3 November 2026. An estimate: no cache
# discounts. A model that is not here is counted at the Opus price.
PRICES_DATE = '2026-11-03'
PRICES = {
    'claude-opus-5-5': (4.00, 20.00),
    'claude-sonnet-5-5': (2.00, 10.00),
    'claude-haiku-4-5': (1.00, 5.00),
    'claude-haiku-4-5-20251001': (1.00, 5.00),
}
_FALLBACK_PRICE = PRICES['claude-opus-5-5']


class LimitReached(RuntimeError):
    """The monthly token limit is reached; an optional task is skipped."""


def _table():
    from app.models import AiUsage
    return AiUsage.__table__


def month_start(now=None):
    now = now or datetime.utcnow()
    return datetime(now.year, now.month, 1)


def limit():
    value = tenants.setting('AI_MONTHLY_TOKEN_LIMIT')
    return int(value) if value else None


def tokens_this_month(now=None, tenant=None):
    tenant = tenant or tenants.slug()
    t = _table()
    query = (db.select(db.func.coalesce(db.func.sum(t.c.input_tokens + t.c.output_tokens), 0))
             .where(t.c.created_at >= month_start(now), t.c.tenant == tenant))
    # Its own connection: no autoflush of the caller's session.
    with db.engine.connect() as conn:
        return int(conn.execute(query).scalar() or 0)


def over_limit(now=None):
    """True when a monthly limit is set and this month's tokens reach it.
    False when the count fails: the limit never breaks the site."""
    cap = limit()
    if not cap:
        return False
    try:
        return tokens_this_month(now) >= cap
    except Exception:
        log.warning('AI usage: could not count this month', exc_info=True)
        return False


def record(purpose, model, response, tenant=None):
    """One row for one call. Never raises."""
    tenant = tenant or tenants.slug()
    try:
        usage = getattr(response, 'usage', None)
        row = {'created_at': datetime.utcnow(), 'purpose': purpose, 'model': (model or '')[:80],
               'input_tokens': int(getattr(usage, 'input_tokens', 0) or 0),
               'output_tokens': int(getattr(usage, 'output_tokens', 0) or 0), 'tenant': tenant}
        _insert(row)
    except Exception:
        log.warning('AI usage: could not record a %s call', purpose, exc_info=True)


def _insert(row):
    """Over its own connection, so a rollback of the caller keeps the row.
    SQLite (development and tests) locks the whole file: when the caller's
    own transaction holds the write lock, the row goes into that transaction
    at once instead of waiting for the lock."""
    insert = _table().insert().values(**row)
    if db.engine.dialect.name != 'sqlite':
        with db.engine.begin() as conn:
            conn.execute(insert)
        return
    from sqlalchemy.exc import OperationalError
    try:
        with db.engine.begin() as conn:
            conn.exec_driver_sql('PRAGMA busy_timeout = 0')
            try:
                conn.execute(insert)
            finally:
                conn.exec_driver_sql('PRAGMA busy_timeout = 5000')
    except OperationalError:
        db.session.execute(insert)


def create(client, purpose, **kwargs):
    """client.messages.create(**kwargs), recorded. An optional purpose raises
    LimitReached above the monthly limit, before calling the AI."""
    if purpose in OPTIONAL and over_limit():
        raise LimitReached(f'monthly AI token limit reached: {purpose} skipped')
    response = client.messages.create(**kwargs)
    record(purpose, kwargs.get('model'), response)
    return response


def price(model, input_tokens, output_tokens):
    per_in, per_out = PRICES.get(model, _FALLBACK_PRICE)
    return (input_tokens * per_in + output_tokens * per_out) / 1_000_000


def summary(months=12, now=None, tenant=None):
    """Per month (newest first) and purpose: calls, input and output tokens
    and the estimated price, plus the month totals."""
    tenant = tenant or tenants.slug()
    t = _table()
    now = now or datetime.utcnow()
    start = month_start(now)
    for _ in range(months - 1):
        start = month_start(start - timedelta(days=1))
    query = (db.select(t.c.created_at, t.c.purpose, t.c.model, t.c.input_tokens, t.c.output_tokens)
             .where(t.c.created_at >= start, t.c.tenant == tenant))
    with db.engine.connect() as conn:
        rows = conn.execute(query).all()
    months_out = {}
    for created_at, purpose, model, tin, tout in rows:
        key = (created_at.year, created_at.month)
        month = months_out.setdefault(key, {'purposes': {}, 'calls': 0, 'input': 0, 'output': 0, 'price': 0.0})
        line = month['purposes'].setdefault(purpose, {'calls': 0, 'input': 0, 'output': 0, 'price': 0.0})
        cost = price(model, tin or 0, tout or 0)
        for target in (month, line):
            target['calls'] += 1
            target['input'] += tin or 0
            target['output'] += tout or 0
            target['price'] += cost
    return [(key, months_out[key]) for key in sorted(months_out, reverse=True)]


def purge(now=None):
    """Remove rows older than KEEP_MONTHS months (the hourly tick). Returns
    the number removed."""
    now = now or datetime.utcnow()
    cutoff = month_start(now)
    for _ in range(KEEP_MONTHS):
        cutoff = month_start(cutoff - timedelta(days=1))
    t = _table()
    with db.engine.begin() as conn:
        return conn.execute(t.delete().where(t.c.created_at < cutoff)).rowcount or 0


# ── The hourly check (the tick) ──────────────────────────────────────────────

OK, TEMPORARY, ACCOUNT = 'ok', 'temporary problem', 'no credit or key not working'
# This request is always the same and always valid, so a refusal is about the
# account: 400 no credit or the own spend limit, 401 key, 402 billing, 403
# permission, 404 no access to the model.
_ACCOUNT_STATUS = frozenset({400, 401, 402, 403, 404})
_SPEND_LIMIT = 'enforced_spend_limit_reached'   # a 429 that waiting does not solve


def problem(exc):
    """ACCOUNT or TEMPORARY, for an exception of the check."""
    if getattr(exc, 'status_code', None) in _ACCOUNT_STATUS:
        return ACCOUNT
    body = getattr(exc, 'body', None)
    error = body.get('error', body) if isinstance(body, dict) else {}
    details = error.get('details') if isinstance(error, dict) else None
    if isinstance(details, dict) and details.get('error_code') == _SPEND_LIMIT:
        return ACCOUNT
    return TEMPORARY


def check(client=None):
    """Does the AI answer? One call of one token, without any text of a
    participant (so no task on the page How AI helps); about a quarter of a
    dollar a year for two brands. Returns OK, TEMPORARY (a fault, busy, no connection) or ACCOUNT:
    somebody has to do something. Never raises."""
    from app import quality
    try:
        client = client or quality._client()
        if client is None:
            log.error('AI check: there is no key')
            return ACCOUNT
        create(client, CHECK, model=quality.JUDGE_MODEL, max_tokens=1, messages=[{'role': 'user', 'content': 'ok'}])
        return OK
    except Exception as exc:  # noqa: BLE001
        found = problem(exc)
        log.error('AI check: %s: %s: %s', found, type(exc).__name__, exc)
        return found
