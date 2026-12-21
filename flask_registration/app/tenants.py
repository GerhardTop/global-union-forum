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
- HOST_CHECK=0 switches the check and the redirect off (emergency brake).

Links in mails use the primary domain of the brand in production
(`external_url`), also from the hourly tick, whatever domain the request came
in on.
"""
from __future__ import annotations

import contextlib
import contextvars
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
    """The register in the code: only Global Union Forum."""
    others = ['www.globalunionforum.org', 'global-union-forum-1.onrender.com']
    render_host = normalize_host(os.environ.get('RENDER_EXTERNAL_HOSTNAME', ''))
    if render_host and render_host not in others and render_host != 'globalunionforum.org':
        others.append(render_host)
    return (Tenant(slug=DEFAULT, primary_domain='globalunionforum.org', other_domains=tuple(others),
                   database_env=GU_DATABASE_ENV, secret_env=GU_SECRET_ENV,
                   settings=MappingProxyType({'DEMO_CONTENT': True})),)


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
    brands share one. Raises NoSecret; the app does not start."""
    if not app.config.get('MULTITENANT'):
        return
    seen = {}
    with app.app_context():
        for tenant in all_tenants():
            value = secret(tenant)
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
    name). Raises BadBrand; the app does not start."""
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
            url = database_url(tenant)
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
    """The brands whose database the start prepares: gu alone with
    MULTITENANT off, else every brand in the register."""
    if not app.config.get('MULTITENANT'):
        return (get(DEFAULT),)
    return all_tenants()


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
SETTINGS = ('EVENTS', 'BACKGROUND_FIGURES', 'EUROSTAT_FIGURES', 'EXPLAINER_VIDEO', 'PARTICIPANT_PROFILE',
            'NEW_MARKERS', 'AI_MONTHLY_TOKEN_LIMIT', 'ENABLED_LANGUAGES', 'DEMO_CONTENT')

_MISSING = object()


def setting(name, app=None, default=_MISSING):
    """The value of a setting for the current brand: its own value, else
    `default`, else the configuration of the app."""
    if name not in SETTINGS:
        raise KeyError(name)
    value = current().settings.get(name, _MISSING)
    if value is not _MISSING:
        return value
    if default is not _MISSING:
        return default
    return (app or current_app).config.get(name)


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

    def __init__(self, wsgi_app, production, enabled=True):
        self.wsgi_app = wsgi_app
        self.production = production
        self.enabled = enabled

    def __call__(self, environ, start_response):
        host = environ.get('HTTP_HOST') or environ.get('SERVER_NAME', '')
        tenant, primary = by_domain(host, self.production)
        path = environ.get('PATH_INFO') or '/'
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
