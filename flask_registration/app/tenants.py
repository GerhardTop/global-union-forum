"""
Brands (tenants) of the Open Democracy Platform: the only place in the code
that knows them (docs/open-democracy-platform.md, docs/multitenant-plan.md).

A brand is an immutable Tenant: its slug, its primary domain and its other
domains, the names of the environment variables with its database and its
secret, and its settings. The register lives in this module for now, with
only "gu"; `set_source` replaces where it comes from (later the central
database, in the tests a register with a second brand).

The brand of a request follows from its domain, in a WSGI layer right after
ProxyFix (`HostCheck`), before Flask opens the session:

- an unknown domain gets a bare 404 (no session, no database, no template);
- another domain of a brand is sent on to its primary domain (308, with path
  and query), except /health and /intern/tik;
- /health answers on every domain, also an unknown one;
- GET or HEAD /livez answers first of all, on every address, with nothing but
  "the process runs": no brand, session, rate limit or database. It is the
  health check of Render, which calls it all the time; /health (with the
  database) is for the hourly check after the tick, so Neon can sleep;
- GET /intern/domeinen (main domain, secret of the tick) gives the brands
  that are on with their domains, also from memory: the uptime check calls
  /livez on each, without any database query;
- HOST_CHECK=0 switches the check and the redirect off (emergency brake).

Links in mails use the primary domain of the brand in production
(`external_url`), also from the hourly tick, whatever domain the request came
in on.
"""
from __future__ import annotations

from flask_babel import lazy_pgettext
import contextlib
from datetime import date
import contextvars
import hmac
import json
import os
import threading
from weakref import WeakKeyDictionary
from dataclasses import dataclass, field
from collections.abc import MutableMapping
from types import MappingProxyType
from typing import Callable, Mapping, Optional
from urllib.parse import quote, urlunsplit

from flask_sqlalchemy import SQLAlchemy
from flask import Config, Flask, current_app, has_app_context, has_request_context, request, url_for

DEFAULT = 'gu'

# Hosts that serve the default brand outside production (the development
# server and the tests), on any port.
DEV_HOSTS = ('localhost', '127.0.0.1')

# Paths that work on every domain of a brand without being sent on.
NO_REDIRECT_PATHS = ('/health', '/intern/tik')
# Render's health check: "the process runs", without the database (HostCheck).
LIVE_PATH = '/livez'   # not /live: that is the bell's background request (routes/profile.py)
# The domains of the brands that are on, for the uptime check (HostCheck._domains).
DOMAINS_PATH = '/intern/domeinen'

# The environment variables of gu's database and secret: no other brand may
# name them.
GU_DATABASE_ENV = 'DATABASE_URL'
GU_SECRET_ENV = 'SECRET_KEY'

# Where the WSGI layer puts the slug of the request's brand.
ENVIRON_KEY = 'guf.tenant'


@dataclass(frozen=True)
class Tenant:
    """A brand. database_env and secret_env name the environment variables
    of its database and secret; they have no default, and only gu may name
    DATABASE_URL and SECRET_KEY (check_databases)."""
    slug: str
    primary_domain: str
    database_env: str
    secret_env: str
    other_domains: tuple = ()
    settings: Mapping = field(default_factory=lambda: MappingProxyType({}))

    @property
    def domains(self):
        return (self.primary_domain,) + tuple(self.other_domains)


def _code_source():
    """The register in the code: Global Union Forum and (step 4) Wikipolitics.
    With MULTITENANT off only gu is on (`started`): another brand gets no
    page, no migration and no command."""
    others = ['www.globalunionforum.org', 'global-union-forum-1.onrender.com']
    render_host = normalize_host(os.environ.get('RENDER_EXTERNAL_HOSTNAME', ''))
    if render_host and render_host not in others and render_host != 'globalunionforum.org':
        others.append(render_host)
    return (Tenant(slug=DEFAULT, primary_domain='globalunionforum.org', other_domains=tuple(others),
                   database_env=GU_DATABASE_ENV, secret_env=GU_SECRET_ENV,
                   settings=_gu_settings()),
            wikipolitics())


_source: Callable[[], tuple] = _code_source
_cache: Optional[tuple] = None


def set_source(source=None):
    """Replace where the brands come from (a callable returning Tenants);
    None restores the register in the code."""
    global _source, _cache
    _source = source or _code_source
    _cache = None


def all_tenants():
    global _cache
    if _cache is None:
        _cache = tuple(_source())
    return _cache


def get(slug):
    for tenant in all_tenants():
        if tenant.slug == slug:
            return tenant
    return None


def normalize_host(host):
    """A domain without port and in lower case ('' for nothing). IPv6
    addresses in brackets keep their brackets."""
    host = (host or '').strip().lower().rstrip('.')
    if host.startswith('['):
        end = host.find(']')
        return host[:end + 1] if end != -1 else host
    return host.split(':', 1)[0]


def by_domain(host, production=True):
    """(tenant, is_primary) for a domain, or (None, False) when no brand has
    it. Outside production localhost and 127.0.0.1 serve the default brand."""
    host = normalize_host(host)
    if not host:
        return None, False
    for tenant in all_tenants():
        if host == tenant.primary_domain:
            return tenant, True
        if host in tenant.other_domains:
            return tenant, False
    if not production and host in DEV_HOSTS:
        return get(DEFAULT), True
    return None, False


# ── The brand of a request, a thread or a command ────────────────────────

# The brand outside a request: a thread (spawn), a command (--tenant), the
# start of the app (the migrations per brand) or a test.
_active = contextvars.ContextVar('guf_tenant', default=None)


class NoTenant(RuntimeError):
    """With MULTITENANT on, something asked for the brand where there is none."""


def multitenant():
    return bool(has_app_context() and current_app.config.get('MULTITENANT'))


def _requested_slug():
    if has_request_context() and ENVIRON_KEY in request.environ:
        return request.environ[ENVIRON_KEY]
    return _active.get()


@contextlib.contextmanager
def as_brand_in_request(slug_):
    """Inside a request: work as brand slug_ in a fresh app context (its own
    session, its own g), then go back to the brand of the domain. Only for
    the platform's own tasks over every brand (the hourly tick)."""
    if get(slug_) is None:
        raise NoTenant(f'unknown brand {slug_!r}')
    environ = request.environ
    before = environ.get(ENVIRON_KEY)
    environ[ENVIRON_KEY] = slug_
    try:
        with current_app.app_context():
            yield get(slug_)
    finally:
        environ[ENVIRON_KEY] = before


def current():
    """The brand of the request, the thread or the command. With MULTITENANT
    off always gu; with it on a brand must be known, never silently gu."""
    if not has_app_context():
        # A thread before its app context (tenants.spawn): the brand it was
        # started with; nothing else runs without an app context.
        return get(_active.get() or DEFAULT)
    if not multitenant():
        return get(DEFAULT)
    slug = _requested_slug()
    tenant = get(slug) if slug else None
    if tenant is None:
        raise NoTenant('no brand for this request, thread or command')
    return tenant


def slug():
    return current().slug


@contextlib.contextmanager
def activate(slug_):
    """Work as brand `slug_` outside a request (a thread, a command, the
    start, a test)."""
    if get(slug_) is None:
        raise NoTenant(f'unknown brand {slug_!r}')
    token = _active.set(slug_)
    try:
        yield get(slug_)
    finally:
        _active.reset(token)


# ── Threads ─────────────────────────────────────────────────────────────────

def spawn(target, *args, name=None):
    """Start target(*args) in a daemon thread that works as the current
    brand. The only place that starts a thread (tests/test_tenant_isolation.py
    guards it). Without a brand (MULTITENANT on, outside a request, thread or
    command) nothing starts: NoTenant."""
    brand = slug()

    def _run():
        with activate(brand):
            target(*args)

    thread = threading.Thread(target=_run, daemon=True, name=name)
    thread.start()
    return thread


# ── Commands ────────────────────────────────────────────────────────────────
# Every flask command works as one brand: `flask --app run <command> --tenant
# <slug>`, default gu. The commands that delete (REQUIRE_TENANT) have no
# default and ask to type the slug again before they delete.

REQUIRE_TENANT = ('reset-content', 'reset-for-test')


def add_tenant_option(group):
    """Give every command of the group (and of its subgroups) --tenant."""
    import click
    for command in list(group.commands.values()):
        if isinstance(command, click.Group):
            add_tenant_option(command)
        elif not any(p.name == 'tenant_slug' for p in command.params):
            _with_tenant(command, command.name in REQUIRE_TENANT)


def _with_tenant(command, required):
    import functools
    import click
    command.params.append(click.Option(
        ['--tenant', 'tenant_slug'], metavar='SLUG', required=required,
        default=None if required else DEFAULT, show_default=not required,
        help='The brand to work on.' + (' Required.' if required else '')))
    callback = command.callback

    @functools.wraps(callback)
    def run(*args, tenant_slug, **kwargs):
        if get(tenant_slug) is None:
            raise click.BadParameter(f'unknown brand {tenant_slug!r}', param_hint='--tenant')
        if not is_on(tenant_slug):
            # With MULTITENANT off the command would work on gu's database.
            raise click.ClickException(f'Brand {tenant_slug} is not on here (MULTITENANT is off); nothing done.')
        with activate(tenant_slug):
            return callback(*args, **kwargs)

    command.callback = run


def confirm_tenant():
    """Before deleting: type the slug of the brand again."""
    import click
    expected = slug() if multitenant() else (_active.get() or DEFAULT)
    typed = click.prompt(f'\nBrand {expected}. Type its name ({expected}) to go on')
    if typed != expected:
        raise click.ClickException('The brand does not match; nothing is deleted.')


def describe():
    """The brands for `flask tenants list`: slug, domains and which
    settings they set; whether a database and a secret are configured, never
    their values."""
    rows = []
    for tenant in all_tenants():
        if tenant.slug == DEFAULT:
            has_db = bool(os.environ.get('DATABASE_URL')) or has_app_context()
            has_secret = bool(has_app_context() and dict.get(current_app.config, 'SECRET_KEY'))
        else:
            has_db = bool(os.environ.get(tenant.database_env))
            has_secret = bool(os.environ.get(tenant.secret_env))
        rows.append({'slug': tenant.slug, 'domains': tenant.domains, 'settings': sorted(tenant.settings),
                     'database': has_db, 'secret': has_secret, 'broken': is_broken(tenant.slug)})
    return rows


# ── The secret of a brand ───────────────────────────────────────────────────
# Every brand has a secret of its own, never derived from another: gu the
# SECRET_KEY of the configuration, another brand the environment variable its
# entry names. The configuration gives it as SECRET_KEY (TenantConfig), so the
# session, CSRF, the remember cookie, the Google sign-in and every signed token (email verification, password reset, notification links,
# the event cookie) use secret(), so nothing signed for one brand is valid
# for another.

class NoSecret(RuntimeError):
    """A brand without a secret, or two brands with the same one."""


def secret(tenant=None):
    tenant = tenant or current()
    if tenant.slug == DEFAULT:
        value = dict.get(current_app.config, 'SECRET_KEY')
    else:
        value = os.environ.get(tenant.secret_env)
    if not value:
        raise NoSecret(f'Brand {tenant.slug} has no secret ({tenant.secret_env})')
    return value


def check_secrets(app):
    """At start, with MULTITENANT on: every brand has a secret and no two
    brands share one. Raises NoSecret; the app does not start. Step 4: a
    brand other than gu without a secret in the environment does not stop
    gu: it answers 503 (mark_broken)."""
    if not app.config.get('MULTITENANT'):
        return
    seen = {}
    with app.app_context():
        for tenant in all_tenants():
            try:
                value = secret(tenant)
            except NoSecret as exc:
                if tenant.slug == DEFAULT:
                    raise
                mark_broken(tenant.slug, exc)
                continue
            if value in seen:
                raise NoSecret(f'Brands {seen[value]} and {tenant.slug} have the same secret')
            seen[value] = tenant.slug


class BadBrand(RuntimeError):
    """A brand that would share gu's database or secret, or two brands with
    the same database."""


def _database_identity(url):
    """Host, port and database name of a database address (no password)."""
    from sqlalchemy.engine import make_url
    parsed = make_url(url)
    name = parsed.database or ''
    if parsed.drivername.startswith('sqlite') and name not in ('', ':memory:'):
        name = os.path.realpath(name)
    return (parsed.get_backend_name(), (parsed.host or '').lower(), parsed.port, name)


def check_databases(app):
    """At start, with MULTITENANT on: only gu names DATABASE_URL and
    SECRET_KEY, and no two brands have the same database (host, port and
    name). Raises BadBrand; the app does not start. Step 4: a brand other
    than gu without a database in the environment does not stop gu: it
    answers 503 (mark_broken)."""
    if not app.config.get('MULTITENANT'):
        return
    seen = {}
    for tenant in all_tenants():
        if tenant.slug != DEFAULT and (tenant.database_env == GU_DATABASE_ENV
                                       or tenant.secret_env == GU_SECRET_ENV):
            raise BadBrand(f'Brand {tenant.slug} names the database or secret of {DEFAULT}')
        if tenant.slug == DEFAULT:
            url = dict.get(app.config, 'SQLALCHEMY_DATABASE_URI') or ''
        else:
            try:
                url = database_url(tenant)
            except NoTenant as exc:
                mark_broken(tenant.slug, exc)
                continue
        identity = _database_identity(url)
        if identity in seen:
            raise BadBrand(f'Brands {seen[identity]} and {tenant.slug} have the same database')
        seen[identity] = tenant.slug


class TenantConfig(Config):
    """The configuration of the app, in which SECRET_KEY is the secret of
    the current brand when MULTITENANT is on. Flask (sessions,
    app.secret_key), Flask-WTF (CSRF), Flask-Login (the remember cookie)
    and authlib (the Google sign-in, through the session) all read it here."""

    def __getitem__(self, key):
        if key == 'SECRET_KEY' and dict.get(self, 'MULTITENANT'):
            return secret()
        return dict.__getitem__(self, key)

    def get(self, key, default=None):
        if key == 'SECRET_KEY' and dict.get(self, 'MULTITENANT'):
            return secret()
        return dict.get(self, key, default)


class TenantFlask(Flask):
    """Flask with TenantConfig."""
    config_class = TenantConfig


# ── The database of a brand ─────────────────────────────────────────────────
# gu uses the database of the configuration (SQLALCHEMY_DATABASE_URI) with
# its own pool, unchanged. Another brand has a database of its own, from the
# environment variable its entry names, with a small pool, made the first
# time the brand needs it. db.session, Model.query, db.engine and
# db.create_all follow the brand: the session is scoped per app context and
# brand, the engines are those of the brand.

# A small pool for the database of another brand (PostgreSQL).
TENANT_POOL = {'pool_size': 2, 'max_overflow': 2}


def database_url(tenant):
    """The address of the database of another brand (never gu's)."""
    url = os.environ.get(tenant.database_env, '')
    if url.startswith('postgres://'):
        url = 'postgresql://' + url[len('postgres://'):]
    if not url:
        raise NoTenant(f'Brand {tenant.slug} has no database ({tenant.database_env})')
    return url


def session_scope():
    """The scope of db.session: the app context and the brand."""
    from flask_sqlalchemy.session import _app_ctx_id
    return (_app_ctx_id(), _requested_slug() if multitenant() else None)


class TenantSQLAlchemy(SQLAlchemy):
    """Flask-SQLAlchemy whose engines are those of the current brand."""

    def __init__(self, *args, **kwargs):
        kwargs.setdefault('session_options', {}).setdefault('scopefunc', session_scope)
        super().__init__(*args, **kwargs)
        self._tenant_engines = WeakKeyDictionary()   # {app: {slug: {None: engine}}}
        self._tenant_lock = threading.Lock()

    @property
    def engines(self):
        base = super().engines
        if not multitenant():
            return base
        tenant = current()
        if tenant.slug == DEFAULT:
            return base
        app = current_app._get_current_object()
        with self._tenant_lock:
            per_app = self._tenant_engines.setdefault(app, {})
            engines = per_app.get(tenant.slug)
            if engines is None:
                engines = per_app[tenant.slug] = {None: self._make_tenant_engine(app, tenant)}
        return engines

    def _make_tenant_engine(self, app, tenant):
        from config import engine_options
        url = database_url(tenant)
        options = dict(engine_options(url))
        if url.startswith('postgresql'):
            options.update(TENANT_POOL)
        options['url'] = url
        options.setdefault('echo', app.config.get('SQLALCHEMY_ECHO', False))
        options.setdefault('echo_pool', app.config.get('SQLALCHEMY_ECHO', False))
        self._apply_driver_defaults(options, app)
        return self._make_engine(None, options, app)

    def all_engines(self, app):
        """Every engine of the app: gu's and those of the brands made so far."""
        found = list(self._app_engines.get(app, {}).values())
        for engines in self._tenant_engines.get(app, {}).values():
            found.extend(engines.values())
        return found

    def _teardown_session(self, exc):
        """Remove the sessions of every brand of this app context."""
        from flask_sqlalchemy.session import _app_ctx_id
        ctx = _app_ctx_id()
        registry = self.session.registry.registry
        for key in [k for k in list(registry) if isinstance(k, tuple) and k[0] == ctx]:
            session = registry.pop(key, None)
            if session is not None:
                session.close()


def started(app):
    """The brands that are on: gu alone with MULTITENANT off, else every
    brand in the register. Only these get a page, a migration, a command,
    the hourly tick and the uptime check."""
    if not app.config.get('MULTITENANT'):
        return (get(DEFAULT),)
    return all_tenants()


def is_on(slug_, app=None):
    """Whether brand slug_ is on (started)."""
    return any(t.slug == slug_ for t in started(app or current_app))


# ── A brand whose database failed at the start ──────────────────────────────

_broken = {}


def mark_broken(slug_, exc):
    """The start of brand slug_ failed: it answers 503 until the next start.
    Logged and mailed; the other brands go on."""
    import logging
    _broken[slug_] = type(exc).__name__
    logging.getLogger(__name__).error('Brand %s: the start failed (%s); it answers 503',
                                      slug_, type(exc).__name__, exc_info=exc)
    try:
        from app.mail import report_error
        report_error(exc, task=f'start of brand {slug_}')
    except Exception:  # noqa: BLE001  the other brands must start
        pass


def is_broken(slug_):
    return slug_ in _broken


# ── Memory of the process per brand ──────────────────────────────────────

class PerTenant(MutableMapping):
    """A dict in the memory of the process with its own contents per brand:
    every read and write goes to the dict of the current brand."""

    def __init__(self, initial=None):
        self._initial = dict(initial or {})
        self._by_brand = {}

    def _data(self):
        return self._by_brand.setdefault(slug(), dict(self._initial))

    def __getitem__(self, key):
        return self._data()[key]

    def __setitem__(self, key, value):
        self._data()[key] = value

    def __delitem__(self, key):
        del self._data()[key]

    def __iter__(self):
        return iter(list(self._data()))

    def __len__(self):
        return len(self._data())


# ── Settings per brand ────────────────────────────────────────────────────

# The settings a brand can have (B12): a brand without its own value uses the
# configuration of the installation (config.py, the environment).
# The settings a brand can have. The switches (the first line) fall back to
# the configuration of the app; the identity of a brand (the rest) to
# BRAND_DEFAULTS, a neutral brand.
SETTINGS = ('EVENTS', 'BACKGROUND_FIGURES', 'EUROSTAT_FIGURES', 'EXPLAINER_VIDEO', 'PARTICIPANT_PROFILE',
            'NEW_MARKERS', 'AI_MONTHLY_TOKEN_LIMIT', 'ENABLED_LANGUAGES', 'DEMO_CONTENT',
            'SITE_NAME', 'SITE_SHORT_NAME', 'FEATURES', 'STATUS', 'COLORS', 'STYLE_ELEMENT',
            'MAIL_FROM', 'MAIL_REPLY_TO', 'FEEDBACK_ADDRESS', 'CONTACT_ADDRESS', 'PRIVACY_ADDRESS',
            'PLACE', 'SYSTEM_NAME', 'SYSTEM_USERNAME', 'GOOGLE_ENV', 'FAQ_THEMES', 'OLD_FILE_PATHS',
            'THEMES', 'AREA_SCOPES', 'PLACE_SUGGESTIONS', 'HOME_COUNTRY', 'PHASES', 'PHASE_GUIDE',
            'PRIVACY_UPDATED')

# Statuses of a brand: live, or in preparation (noindex everywhere, robots.txt refuses all).
STATUS_LIVE = 'live'
STATUS_PREPARATION = 'voorbereiding'

# A neutral brand: what a brand has when it does not set it itself.
BRAND_DEFAULTS = MappingProxyType({
    'DEMO_CONTENT': False,
    'FEATURES': (),
    'STATUS': STATUS_LIVE,
    'COLORS': None,                     # the tokens of colors_and_type.css
    'STYLE_ELEMENT': MappingProxyType({'shape': 'none', 'colors': ()}),
    'MAIL_REPLY_TO': None,
    'PLACE': None,
    'FAQ_THEMES': None,                 # None: the shared themes only
    'OLD_FILE_PATHS': (),               # addresses under /static/ from before static/brands/
    'THEMES': (),                       # step 3b (B, app/themes.py): (code, name); empty: no themes
    # Step 3b (C, app/areas.py): the kinds of area, in this order (what gu has had since step 1t).
    'AREA_SCOPES': ('world', 'region', 'country', 'local'),
    'PLACE_SUGGESTIONS': False,         # step 3b (C): suggest places used before for a local issue
    # The country (ISO code) the area filter Country starts with in Have your say, for a brand
    # without the regions of the world; None: all countries.
    'HOME_COUNTRY': None,
    # Step 3b (E): the phases of the brand, from the blocks in app/phases.py, in their order.
    'PHASES': ('feiten', 'bijstellen', 'stemmen', 'samenvatten', 'vervolg'),
    # Step 4 (D, app/phase_guide.py): the block "Now", "What can you do?" and "Next" under the
    # phase bar of an issue, and the support bar of a proposal.
    'PHASE_GUIDE': False,
    # Step 4 (E): the date of the last change to the brand's own pieces of the privacy statement.
    'PRIVACY_UPDATED': None,
})


def _gu_settings():
    """The settings of gu: what the code had fixed until step 3, so nothing
    changes for globalunionforum.org."""
    return MappingProxyType({
        'DEMO_CONTENT': True,
        'SITE_NAME': 'Global Union Forum',
        'SITE_SHORT_NAME': 'Global Union',
        # manifest: /manifest and the country list; founder: /gerhardtop; motion: /motie_d66;
        # think_tank: the invitation mail presents the platform as a think tank.
        'FEATURES': ('manifest', 'founder', 'motion', 'think_tank'),
        'STATUS': STATUS_LIVE,
        'COLORS': None,
        # The arrows in the colours of the continents (tokens of colors_and_type.css).
        'STYLE_ELEMENT': MappingProxyType({'shape': 'arrows', 'colors': (
            'var(--gu-europe)', 'var(--gu-asia)', 'var(--gu-americas)', 'var(--gu-africa)', 'var(--gu-oceania)')}),
        'MAIL_FROM': 'Global Union Forum <noreply@globalunionforum.org>',
        'FEEDBACK_ADDRESS': 'feedback@globalunionforum.org',
        'CONTACT_ADDRESS': 'info@globalunionforum.org',
        'PRIVACY_ADDRESS': 'privacy@globalunionforum.org',
        'PLACE': 'Amsterdam',
        'SYSTEM_NAME': 'Global Union Forum',
        'SYSTEM_USERNAME': 'global.union',
        'GOOGLE_ENV': ('GOOGLE_CLIENT_ID', 'GOOGLE_CLIENT_SECRET'),
        'FAQ_THEMES': ('gu',),
        # Its files were under /static/ until step 3: those addresses send on (301) to static/brands/gu/.
        'OLD_FILE_PATHS': ('assets/', 'downloads/', 'video/', 'favicon.ico', 'favicon.svg', 'favicon-96x96.png',
                           'apple-touch-icon.png', 'web-app-manifest-192x192.png', 'web-app-manifest-512x512.png',
                           'site.webmanifest'),
    })


# Wikipolitics: in the register since step 4 (_code_source), on only with
# MULTITENANT (docs/wikipolitics-livegang.md).
WIKIPOLITICS = 'wp'


def _wp_settings():
    return MappingProxyType({
        'SITE_NAME': 'Wikipolitics',
        'SITE_SHORT_NAME': 'Wikipolitics',
        'STATUS': STATUS_PREPARATION,
        # The five languages of config.py (ENABLED_LANGUAGES not set), as gu; its own words are in
        # app/brands/wp/translations/ in each of them (27 December 2026).
        'EVENTS': True,
        # Step 4: no explainer video yet (docs/uitlegvideo.md: a brand without its files has none).
        'EXPLAINER_VIDEO': False,
        'PHASE_GUIDE': True,
        # Step 4 (G): its own monthly AI limit, for about 20 testers. Above it only the tasks that can
        # wait stop (background figures, the area of an issue); translation, the quality assessment
        # and the conduct check go on (app/ai_usage.py, docs/wikipolitics-livegang.md, step 12).
        'AI_MONTHLY_TOKEN_LIMIT': 3_000_000,
        # Step 4 (E): one address for everything.
        'MAIL_FROM': 'Wikipolitics <noreply@wikipolitics.nl>',
        'MAIL_REPLY_TO': 'info@wikipolitics.nl',
        'FEEDBACK_ADDRESS': 'info@wikipolitics.nl',
        'CONTACT_ADDRESS': 'info@wikipolitics.nl',
        'PRIVACY_ADDRESS': 'info@wikipolitics.nl',
        'FAQ_THEMES': ('wp',),
        'PRIVACY_UPDATED': date(2026, 12, 26),
        # Step 4, design 2: blue, red and yellow, with dark blue text on a light blue page. The
        # yellow (1.45 to 1 on white) is only a surface or decoration, never text (highlight).
        'COLORS': MappingProxyType({'primary': '#1b45d6', 'accent': '#1b45d6', 'accent2': '#e5322d',
                                    'ink': '#14203a', 'surface': '#e4eafc', 'highlight': '#ffd21f'}),
        'STYLE_ELEMENT': MappingProxyType({'shape': 'dots', 'colors': ('#1b45d6', '#e5322d', '#ffd21f')}),
        'PLACE': 'Amsterdam',
        # Twenty themes (27 December 2026), in the order of the home page and every list; the codes of
        # the first six stay, so existing issues keep their theme. 'anders' is always the last.
        # TRANSLATORS: a theme of an issue (Wikipolitics): housing.
        'THEMES': (('wonen', lazy_pgettext('theme', 'Housing')),
                   # TRANSLATORS: a theme of an issue (Wikipolitics): education.
                   ('onderwijs', lazy_pgettext('theme', 'Education')),
                   # TRANSLATORS: a theme of an issue (Wikipolitics): health care and wellbeing.
                   ('zorg', lazy_pgettext('theme', 'Care and wellbeing')),
                   # TRANSLATORS: a theme of an issue (Wikipolitics): the climate and energy.
                   ('klimaat', lazy_pgettext('theme', 'Climate and energy')),
                   # TRANSLATORS: a theme of an issue (Wikipolitics): work and income.
                   ('werk', lazy_pgettext('theme', 'Work and income')),
                   # TRANSLATORS: a theme of an issue (Wikipolitics): traffic and transport.
                   ('verkeer', lazy_pgettext('theme', 'Transport')),
                   # TRANSLATORS: a theme of an issue (Wikipolitics): safety and security.
                   ('veiligheid', lazy_pgettext('theme', 'Safety')),
                   # TRANSLATORS: a theme of an issue (Wikipolitics): nature, farming and food.
                   ('natuur', lazy_pgettext('theme', 'Nature, farming and food')),
                   # TRANSLATORS: a theme of an issue (Wikipolitics): the economy and money.
                   ('economie', lazy_pgettext('theme', 'Economy and money')),
                   # TRANSLATORS: a theme of an issue (Wikipolitics): migration and living together in society.
                   ('migratie', lazy_pgettext('theme', 'Migration and living together')),
                   # TRANSLATORS: a theme of an issue (Wikipolitics): digital matters and privacy.
                   ('digitaal', lazy_pgettext('theme', 'Digital and privacy')),
                   # TRANSLATORS: a theme of an issue (Wikipolitics): democracy and government.
                   ('democratie', lazy_pgettext('theme', 'Democracy and government')),
                   # TRANSLATORS: a theme of an issue (Wikipolitics): cooperation between countries.
                   ('internationaal', lazy_pgettext('theme', 'International cooperation')),
                   # TRANSLATORS: a theme of an issue (Wikipolitics): public space (streets, squares, parks).
                   ('openbare-ruimte', lazy_pgettext('theme', 'Public space')),
                   # TRANSLATORS: a theme of an issue (Wikipolitics): youth and family.
                   ('jeugd', lazy_pgettext('theme', 'Youth and family')),
                   # TRANSLATORS: a theme of an issue (Wikipolitics): culture and sport.
                   ('cultuur', lazy_pgettext('theme', 'Culture and sport')),
                   # TRANSLATORS: a theme of an issue (Wikipolitics): law and justice.
                   ('recht', lazy_pgettext('theme', 'Law and justice')),
                   # TRANSLATORS: a theme of an issue (Wikipolitics): defence.
                   ('defensie', lazy_pgettext('theme', 'Defence')),
                   # TRANSLATORS: a theme of an issue (Wikipolitics): spatial planning and water management.
                   ('ruimte-water', lazy_pgettext('theme', 'Land use and water')),
                   # TRANSLATORS: the last theme of an issue (Wikipolitics), for anything else; keep the three dots.
                   ('anders', lazy_pgettext('theme', 'Something else entirely ...'))),
        # Step 3b (C): a place, a free region (district), a country, the world.
        'AREA_SCOPES': ('local', 'district', 'country', 'world'),
        'PLACE_SUGGESTIONS': True,
        'HOME_COUNTRY': 'NL',
    })


def wikipolitics():
    """The entry of Wikipolitics (slug wp), with its own database and secret."""
    return Tenant(slug=WIKIPOLITICS, primary_domain='wikipolitics.nl', other_domains=('www.wikipolitics.nl',),
                  database_env='DATABASE_URL_WP', secret_env='SECRET_KEY_WP', settings=_wp_settings())


def _brand_default(tenant, name):
    """The neutral value of an identity setting a brand did not set."""
    if name in BRAND_DEFAULTS:
        return BRAND_DEFAULTS[name]
    host = tenant.primary_domain
    return {
        'SITE_NAME': tenant.slug.capitalize(),
        'SITE_SHORT_NAME': None,          # the full name
        'MAIL_FROM': f'noreply@{host}',
        'FEEDBACK_ADDRESS': f'feedback@{host}',
        'CONTACT_ADDRESS': f'info@{host}',
        'PRIVACY_ADDRESS': f'privacy@{host}',
        'SYSTEM_NAME': None,              # the site name
        'SYSTEM_USERNAME': f'{tenant.slug}.system',   # a dot: registration never allows it
        'GOOGLE_ENV': (f'GOOGLE_CLIENT_ID_{tenant.slug.upper()}', f'GOOGLE_CLIENT_SECRET_{tenant.slug.upper()}'),
    }.get(name, _MISSING)


_MISSING = object()

# The identity of a brand: no fallback to the configuration of the app.
_IDENTITY = SETTINGS[SETTINGS.index('SITE_NAME'):]


def setting(name, app=None, default=_MISSING):
    """The value of a setting for the current brand: its own value, else
    `default`, else (identity) the neutral default or (switch) the
    configuration of the app."""
    if name not in SETTINGS:
        raise KeyError(name)
    tenant = current()
    value = tenant.settings.get(name, _MISSING)
    if value is not _MISSING:
        return value
    if default is not _MISSING:
        return default
    if name in _IDENTITY or name == 'DEMO_CONTENT':
        value = _brand_default(tenant, name)
        if value is _MISSING:
            raise KeyError(name)
        if value is None and name == 'SITE_SHORT_NAME':
            return setting('SITE_NAME')
        if value is None and name == 'SYSTEM_NAME':
            return setting('SITE_NAME')
        return value
    return (app or current_app).config.get(name)


def named(text):
    """`text` with the name of the current brand for {site} and {site_short}:
    the prompts and other fixed texts in code that name the platform; and the
    words of the brand, in English, for {proposal}, {proposals}, {Proposal},
    {Proposals} and {discussion} (i18n.prompt_words)."""
    text = text.replace('{site_short}', setting('SITE_SHORT_NAME')).replace('{site}', setting('SITE_NAME'))
    if '{proposal' in text or '{Proposal' in text or '{discussion}' in text:
        # Step 3b: a prompt whose outcome a participant reads gets the words of the brand.
        from app import i18n
        for key, word in i18n.prompt_words().items():
            text = text.replace(key, word)
    return text


def has_feature(name):
    """Whether the current brand has a function of its own (FEATURES)."""
    return name in (setting('FEATURES') or ())


def feature_required(name):
    """A route only for brands with this function: 404 for the others."""
    import functools

    def decorate(view):
        @functools.wraps(view)
        def wrapped(*args, **kwargs):
            if not has_feature(name):
                from flask import abort
                abort(404)
            return view(*args, **kwargs)
        return wrapped
    return decorate


def in_preparation():
    return setting('STATUS') == STATUS_PREPARATION


# ── The colours of a brand ──────────────────────────────────────────────────
# Three colours on top of the tokens of colors_and_type.css: the main colour
# (buttons and links), an accent and a second accent. The app works out the
# tints. Only a brand that differs from the standard gets a <style> in
# base.html. A palette under WCAG AA is refused at the start.

DEFAULT_COLORS = MappingProxyType({'primary': '#0077cc', 'accent': '#3ab0f0', 'accent2': '#0077cc'})
WHITE = '#ffffff'


class BadPalette(BadBrand):
    """The colours of a brand do not meet WCAG AA."""


def _rgb(hex_colour):
    value = hex_colour.lstrip('#')
    if len(value) == 3:
        value = ''.join(ch * 2 for ch in value)
    if len(value) != 6:
        raise ValueError(f'not a colour: {hex_colour!r}')
    return tuple(int(value[i:i + 2], 16) for i in (0, 2, 4))


def _hex(rgb):
    return '#' + ''.join(f'{max(0, min(255, round(c))):02x}' for c in rgb)


def mix(colour, other, share):
    """`colour` with `share` (0 to 1) of `other` mixed in."""
    a, b = _rgb(colour), _rgb(other)
    return _hex(tuple(x * (1 - share) + y * share for x, y in zip(a, b)))


def luminance(colour):
    def channel(c):
        c = c / 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (channel(c) for c in _rgb(colour))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a, b):
    la, lb = sorted((luminance(a), luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


# Step 4: optional colours a brand may add to its three (docs/toegankelijkheid.md):
# the text colour (--gu-ink), a light page background for blocks of white
# panels (--gu-surface) and a colour only for surfaces and decoration, never
# text or the only carrier of meaning (--gu-highlight). Without them a brand
# keeps the values of colors_and_type.css (gu).
OPTIONAL_COLORS = ('ink', 'surface', 'highlight')


def palette():
    """The colours of the current brand: the three, and the optional ones it sets."""
    colours = setting('COLORS') or {}
    found = {key: colours.get(key, DEFAULT_COLORS[key]) for key in DEFAULT_COLORS}
    found.update({key: colours[key] for key in OPTIONAL_COLORS if colours.get(key)})
    return found


def _rgba(colour, alpha):
    r, g, b = _rgb(colour)
    return f'rgba({r}, {g}, {b}, {alpha})'


# The values of the brand tokens in colors_and_type.css (gu): what a brand
# with the standard colours has, also in a mail.
STANDARD_TOKENS = MappingProxyType({
    '--gu-action': '#0077cc', '--gu-action-hover': '#005ea3', '--gu-link': '#005ea3', '--gu-link-hover': '#004a80',
    '--gu-bg-invite': '#eaf2fb', '--gu-border-invite': '#c5dcf4',
    '--gu-bg-tint': '#f4faff', '--gu-bg-tint-2': '#f7fbff', '--gu-bg-tint-3': '#eef2fb',
    '--gu-accent-ink': '#1b74b8', '--gu-accent-ink-strong': '#1b5e9a',
    '--gu-globe': '#3ab0f0', '--gu-globe-deep': '#0077cc',
})


def palette_tokens(colours):
    """The tokens of colors_and_type.css that follow from three colours."""
    primary, accent, accent2 = colours['primary'], colours['accent'], colours['accent2']
    darker = mix(primary, '#000000', 0.2)
    return {
        '--gu-action': primary,
        '--gu-action-hover': darker,
        '--gu-link': darker,
        '--gu-link-hover': mix(primary, '#000000', 0.37),
        '--gu-bg-invite': mix(primary, WHITE, 0.91),
        '--gu-border-invite': mix(primary, WHITE, 0.77),
        '--gu-bg-tint': mix(primary, WHITE, 0.96),
        '--gu-bg-tint-2': mix(primary, WHITE, 0.97),
        '--gu-bg-tint-3': mix(primary, WHITE, 0.92),
        '--gu-accent-ink': primary,
        '--gu-accent-ink-strong': darker,
        '--gu-globe': accent,
        '--gu-globe-deep': accent2,
        '--gu-info': accent,
        '--gu-globe-soft': _rgba(accent, 0.08),
        '--gu-globe-ring': _rgba(accent, 0.15),
        '--gu-shadow-ring': f'0 0 0 4px {_rgba(accent, 0.2)}',
        '--gu-depth-1': primary,
        '--gu-depth-2': accent2,
        '--gu-depth-3': accent,
        '--gu-depth-4': mix(primary, '#000000', 0.4),
        **({'--gu-ink': colours['ink']} if colours.get('ink') else {}),
        **({'--gu-surface': colours['surface']} if colours.get('surface') else {}),
        **({'--gu-highlight': colours['highlight']} if colours.get('highlight') else {}),
    }


def tokens():
    """The brand tokens of the current brand, for a mail or a chart (no CSS there)."""
    colours = palette()
    return dict(STANDARD_TOKENS) if colours == dict(DEFAULT_COLORS) else palette_tokens(colours)


def theme_css():
    """The <style> of the current brand, or '' when it has the standard colours."""
    colours = palette()
    if colours == dict(DEFAULT_COLORS):
        return ''
    return ':root{' + ''.join(f'{k}:{v};' for k, v in palette_tokens(colours).items()) + '}'


BRAND_STYLESHEET = 'brand.css'


def stylesheet():
    """The path under static/ of the stylesheet of the current brand
    (static/brands/<slug>/brand.css: its header, footer, buttons and corners,
    in tokens only), or '' for a brand without one (gu)."""
    own = f'{BRAND_TEMPLATES}/{current().slug}/{BRAND_STYLESHEET}'
    return own if os.path.exists(os.path.join(current_app.static_folder, own)) else ''


def palette_problems(colours):
    """What in three colours does not meet WCAG AA: white text on a button
    and a link on white (4.5 to 1), the accents as a graphic on white (3 to 1)."""
    tokens = palette_tokens(colours)
    checks = [('primary with white text', colours['primary'], WHITE, 4.5),
              ('link', tokens['--gu-link'], WHITE, 4.5),
              ('link on the invite background', tokens['--gu-link'], tokens['--gu-bg-invite'], 4.5),
              ('accent', colours['accent'], WHITE, 3.0) if colours['accent'] != DEFAULT_COLORS['accent'] else None,
              ('second accent', colours['accent2'], WHITE, 3.0)]
    ink, surface, highlight = (colours.get(key) for key in OPTIONAL_COLORS)
    text = ink or '#1a1a1a'
    if ink:
        checks.append(('text', ink, WHITE, 4.5))
    if surface:
        checks += [('text on the surface', text, surface, 4.5), ('link on the surface', tokens['--gu-link'], surface, 4.5),
                   ('button on the surface', colours['primary'], surface, 3.0)]
    if highlight:
        # Never text on white; text and icons on it must be readable.
        checks.append(('text on the highlight', text, highlight, 4.5))
    return [f'{name}: {contrast(fg, bg):.2f} to 1 (needs {need})'
            for item in checks if item for name, fg, bg, need in [item] if contrast(fg, bg) < need]


def check_palettes(app):
    """At start: every brand's colours meet WCAG AA, or the app does not start."""
    brands = all_tenants() if app.config.get('MULTITENANT') else (get(DEFAULT),)
    for tenant in brands:
        colours = tenant.settings.get('COLORS')
        if not colours:
            continue
        full = {key: colours.get(key, DEFAULT_COLORS[key]) for key in DEFAULT_COLORS}
        full.update({key: colours[key] for key in OPTIONAL_COLORS if colours.get(key)})
        problems = palette_problems(full)
        if problems:
            raise BadPalette(f'Brand {tenant.slug}: colours under WCAG AA ({"; ".join(problems)})')


# ── Pages and files of a brand ──────────────────────────────────────────────
# A brand has its pages under names of its own (templates/brands/<slug>/...)
# and its files under static/brands/<slug>/. Not a ChoiceLoader per brand:
# Jinja keeps a loaded page by its name for the whole app, so a second brand
# would get the first brand's page.

BRAND_TEMPLATES = 'brands'
DEFAULT_ASSETS = 'default'     # static/brands/default/: the files of a brand without its own


def _templates(app):
    found = app.extensions.get('tenant_templates')
    if found is None:
        found = app.extensions['tenant_templates'] = frozenset(
            n for n in app.jinja_env.list_templates() if n.startswith(BRAND_TEMPLATES + '/'))
    return found


def page(name):
    """The page `name` of the current brand: its own (brands/<slug>/name), else the shared one."""
    own = f'{BRAND_TEMPLATES}/{current().slug}/{name}'
    return own if own in _templates(current_app._get_current_object()) else name


def asset_path(name):
    """The path under static/ of a file of the current brand, else of the neutral default."""
    root = current_app.static_folder
    own = f'{BRAND_TEMPLATES}/{current().slug}/{name}'
    if os.path.exists(os.path.join(root, own)):
        return own
    return f'{BRAND_TEMPLATES}/{DEFAULT_ASSETS}/{name}'


def asset(name):
    """The address of a file of the current brand (brand_asset in the templates)."""
    return url_for('static', filename=asset_path(name))


def old_file(filename):
    """Where an old address /static/<filename> of the brand's own files is now
    (OLD_FILE_PATHS: a file, or a folder ending in /), or None. Only a file the
    brand has itself under static/brands/<slug>/; site.webmanifest is a route."""
    from werkzeug.security import safe_join
    if not any(filename == old or (old.endswith('/') and filename.startswith(old))
               for old in setting('OLD_FILE_PATHS')):
        return None
    if filename == 'site.webmanifest':
        return url_for('main.webmanifest')
    own = f'{BRAND_TEMPLATES}/{current().slug}/{filename}'
    found = safe_join(current_app.static_folder, own)
    return url_for('static', filename=own) if found and os.path.isfile(found) else None


def external_url(endpoint, **values):
    """An absolute link for a mail or a text to paste: in production on the
    primary domain of the brand (https), whatever domain the request came in
    on; outside production on the host of the request, as url_for does."""
    if not current_app.config.get('TENANT_URLS'):
        return url_for(endpoint, _external=True, **values)
    anchor = values.pop('_anchor', None)
    values.pop('_scheme', None)
    adapter = current_app.url_map.bind(current().primary_domain, url_scheme='https')
    url = adapter.build(endpoint, values, force_external=True)
    return url + (f'#{anchor}' if anchor else '')


# ── The WSGI layer ────────────────────────────────────────────────────────

def _plain(start_response, status, body, content_type='text/plain; charset=utf-8'):
    start_response(status, [('Content-Type', content_type), ('Content-Length', str(len(body))),
                            ('Cache-Control', 'no-store')])
    return [body]


def _bare_404(start_response):
    body = b'Not Found'
    start_response('404 Not Found', [('Content-Type', 'text/plain; charset=utf-8'),
                                     ('Content-Length', str(len(body))), ('Cache-Control', 'no-store')])
    return [body]


class HostCheck:
    """Determines the brand from the domain, after ProxyFix and before Flask
    opens the session. See the module docstring."""

    def __init__(self, wsgi_app, production, enabled=True, multitenant=lambda: False, brands=lambda: ()):
        self.wsgi_app = wsgi_app
        self.production = production
        self.enabled = enabled
        # Whether MULTITENANT is on (read per request: a test switches it).
        self.multitenant = multitenant
        # (slug, primary domain, broken) of every brand that is on, from the memory of the
        # process (for /intern/domeinen).
        self.brands = brands

    def __call__(self, environ, start_response):
        if environ.get('PATH_INFO') == LIVE_PATH and environ.get('REQUEST_METHOD') in ('GET', 'HEAD'):
            # Render's health check: before the brand, the session, the rate limit and any
            # database connection, on every address, also with a brand that failed at the start.
            body = b'{"status":"ok"}'
            start_response('200 OK', [('Content-Type', 'application/json'), ('Content-Length', str(len(body))),
                                      ('Cache-Control', 'no-store')])
            return [b''] if environ['REQUEST_METHOD'] == 'HEAD' else [body]
        host = environ.get('HTTP_HOST') or environ.get('SERVER_NAME', '')
        tenant, primary = by_domain(host, self.production)
        path = environ.get('PATH_INFO') or '/'
        if path == DOMAINS_PATH and environ.get('REQUEST_METHOD') in ('GET', 'HEAD'):
            return self._domains(environ, start_response, tenant, primary)
        if tenant is not None and tenant.slug != DEFAULT and not self.multitenant():
            # A brand that is not on (MULTITENANT off) is an unknown domain,
            # also with the emergency brake: never gu's site on its domain.
            if path == '/health':
                return _plain(start_response, '200 OK', b'{"status":"ok"}', 'application/json')
            return _bare_404(start_response)
        if not self.enabled:
            # Emergency brake: no check and no redirect; the brand of a known
            # domain, else the default brand.
            environ[ENVIRON_KEY] = (tenant or get(DEFAULT)).slug
            return self.wsgi_app(environ, start_response)
        if tenant is None:
            if path == '/health':
                # Only "the app runs": no brand, so no database.
                return _plain(start_response, '200 OK', b'{"status":"ok"}', 'application/json')
            return _bare_404(start_response)
        environ[ENVIRON_KEY] = tenant.slug
        if is_broken(tenant.slug):
            return _plain(start_response, '503 Service Unavailable', b'Service Unavailable')
        if not primary and path not in NO_REDIRECT_PATHS:
            # The path as it came in (WSGI gives it decoded as latin-1), the query untouched.
            raw = (environ.get('SCRIPT_NAME', '') + path).encode('latin-1')
            scheme = 'https' if self.production else environ.get('wsgi.url_scheme', 'https')
            location = urlunsplit((scheme, tenant.primary_domain, quote(raw, safe="/%:@!$&'()*+,;=~"),
                                   environ.get('QUERY_STRING', ''), ''))
            start_response('308 Permanent Redirect', [('Location', location), ('Content-Length', '0'),
                                                      ('Cache-Control', 'no-store')])
            return [b'']
        return self.wsgi_app(environ, start_response)

    def _domains(self, environ, start_response, tenant, primary):
        """GET /intern/domeinen: the brands that are on with their primary
        domain, for the uptime check (.github/workflows/uptime.yml), which
        then calls /livez on each domain. Only on the main domain and with the
        secret of the tick; from the memory of the process, never the
        database, so the uptime check lets every database sleep."""
        if tenant is None or tenant.slug != DEFAULT or not primary:
            return _bare_404(start_response)
        secret = os.environ.get('TICK_SECRET', '')
        given = environ.get('HTTP_AUTHORIZATION', '')
        if not secret or not hmac.compare_digest(given.encode('utf-8'), f'Bearer {secret}'.encode('utf-8')):
            return _plain(start_response, '403 Forbidden', b'Forbidden')
        body = json.dumps({'brands': [{'slug': slug_, 'domain': domain, 'broken': bool(broken)}
                                      for slug_, domain, broken in self.brands()]}).encode('utf-8')
        answer = _plain(start_response, '200 OK', body, 'application/json')
        return [b''] if environ['REQUEST_METHOD'] == 'HEAD' else answer
