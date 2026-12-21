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

import os
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Callable, Mapping, Optional
from urllib.parse import quote, urlunsplit

DEFAULT = 'gu'

# Hosts that serve the default brand outside production (the development
# server and the tests), on any port.
DEV_HOSTS = ('localhost', '127.0.0.1')

# Paths that work on every domain of a brand without being sent on.
NO_REDIRECT_PATHS = ('/health', '/intern/tik')

# Where the WSGI layer puts the slug of the request's brand.
ENVIRON_KEY = 'guf.tenant'


@dataclass(frozen=True)
class Tenant:
    slug: str
    primary_domain: str
    other_domains: tuple = ()
    database_env: str = 'DATABASE_URL'
    secret_env: str = 'SECRET_KEY'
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
    return (Tenant(slug=DEFAULT, primary_domain='globalunionforum.org', other_domains=tuple(others)),)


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


# ── The brand of a request ───────────────────────────────────────────────

def current():
    """The brand of the request (or of the thread or command)."""
    from flask import has_request_context, request
    slug = request.environ.get(ENVIRON_KEY) if has_request_context() else None
    return get(slug) or get(DEFAULT)


def external_url(endpoint, **values):
    """An absolute link for a mail or a text to paste: in production on the
    primary domain of the brand (https), whatever domain the request came in
    on; outside production on the host of the request, as url_for does."""
    from flask import current_app, url_for
    if not current_app.config.get('TENANT_URLS'):
        return url_for(endpoint, _external=True, **values)
    anchor = values.pop('_anchor', None)
    values.pop('_scheme', None)
    adapter = current_app.url_map.bind(current().primary_domain, url_scheme='https')
    url = adapter.build(endpoint, values, force_external=True)
    return url + (f'#{anchor}' if anchor else '')


# ── The WSGI layer ────────────────────────────────────────────────────────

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
                environ[ENVIRON_KEY] = None
                return self.wsgi_app(environ, start_response)
            return _bare_404(start_response)
        environ[ENVIRON_KEY] = tenant.slug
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
