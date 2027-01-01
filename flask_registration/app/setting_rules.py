"""The rules of the settings of a brand: one list (29 December 2026).

Every setting a brand can have (tenants.SETTINGS) has one rule here: its
type, the values it may take, its default, its kind and whether a paragraph
of the privacy statement depends on it. tenants.py takes the names and the
defaults from this list, the start of the app checks every brand against it
(tenants.check_settings: a brand that breaks a rule does not start), the tests
do the same, and a later admin screen can build its fields from it.

Kinds:
- 'gewoon': an ordinary setting;
- 'privacy': the privacy statement changes with it. Together they make the
  fingerprint of a brand (fingerprint), stored next to PRIVACY_UPDATED: a
  test fails when they change without a new date and fingerprint;
- 'geheim': a secret. Only the NAME of the environment variable is here and
  in the register, never a value (the database, the key, the Google client).

A default is a value, CONFIG (the switch falls back to the configuration of
the installation: config.py and the environment) or DERIVED (made from the
brand's domain or name, tenants._brand_default).
"""
import hashlib
import json
import re
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from types import MappingProxyType

CONFIG = 'config'
DERIVED = 'derived'
KINDS = ('gewoon', 'privacy', 'geheim')

# The country of the people (COUNTRY_VISIBILITY): never shown; shown if you choose so, with the
# box ticked at sign-up; the same, not ticked; always (no choice for a new account).
VISIBILITY = ('never', 'choice_on', 'choice_off', 'always')


@dataclass(frozen=True)
class Rule:
    name: str
    type: str                      # one of _CHECKS
    default: object = None
    kind: str = 'gewoon'
    allowed: tuple = ()            # for 'choice' and 'codes': the values that may occur
    privacy_text: bool = False     # a paragraph of the privacy statement depends on it
    on_tenant: str = ''            # a field of tenants.Tenant instead of a setting (the secrets)


def _status():
    from app.tenants import STATUS_LIVE, STATUS_PREPARATION
    return (STATUS_LIVE, STATUS_PREPARATION)


def _scopes():
    from app.areas import SCOPES
    return SCOPES


def _phases():
    from app.phases import BLOCKS
    return BLOCKS


def _languages():
    import config
    return tuple(config.LANGUAGES)


RULES = (
    # The switches: without a value of its own a brand has the configuration of the installation.
    Rule('EVENTS', 'bool', CONFIG, kind='privacy', privacy_text=True),
    Rule('BACKGROUND_FIGURES', 'bool', CONFIG),
    Rule('EUROSTAT_FIGURES', 'bool', CONFIG),
    Rule('EXPLAINER_VIDEO', 'bool', CONFIG),
    # The name of the video at the phase bar of an issue, for a brand with more than one (app/explainer.py).
    Rule('EXPLAINER_ISSUE_VIDEO', 'text_or_none', None),
    Rule('PARTICIPANT_PROFILE', 'bool', CONFIG, kind='privacy', privacy_text=True),
    Rule('NEW_MARKERS', 'bool', CONFIG),
    Rule('PROPOSAL_DIALOGUE', 'bool', CONFIG),
    Rule('EVENT_MANUAL_CLOSE', 'bool', CONFIG),
    Rule('FINAL_VOTE_PHASE', 'bool', CONFIG),
    Rule('AI_MONTHLY_TOKEN_LIMIT', 'int_or_none', CONFIG),
    Rule('ENABLED_LANGUAGES', 'codes', CONFIG, allowed=_languages),
    Rule('DEMO_CONTENT', 'bool', False),
    # The identity of a brand.
    Rule('SITE_NAME', 'text', DERIVED),
    Rule('SITE_SHORT_NAME', 'text_or_none', DERIVED),
    Rule('FEATURES', 'texts', ()),
    Rule('STATUS', 'choice', 'live', allowed=_status),
    Rule('COLORS', 'mapping_or_none', None),
    Rule('STYLE_ELEMENT', 'mapping', MappingProxyType({'shape': 'none', 'colors': ()})),
    Rule('MAIL_FROM', 'text', DERIVED),
    Rule('MAIL_REPLY_TO', 'text_or_none', None),
    Rule('FEEDBACK_ADDRESS', 'text', DERIVED),
    Rule('CONTACT_ADDRESS', 'text', DERIVED),
    Rule('PRIVACY_ADDRESS', 'text', DERIVED),
    Rule('PLACE', 'text_or_none', None),
    Rule('SYSTEM_NAME', 'text_or_none', DERIVED),
    Rule('SYSTEM_USERNAME', 'text', DERIVED),
    Rule('GOOGLE_ENV', 'env_names', DERIVED, kind='geheim'),
    Rule('FAQ_THEMES', 'texts_or_none', None),
    Rule('OLD_FILE_PATHS', 'texts', ()),
    Rule('THEMES', 'pairs', ()),
    Rule('AREA_SCOPES', 'codes', ('world', 'region', 'country', 'local'), allowed=_scopes),
    Rule('PLACE_SUGGESTIONS', 'bool', False),
    Rule('HOME_COUNTRY', 'country_or_none', None),
    Rule('PHASES', 'codes', ('feiten', 'bijstellen', 'stemmen', 'samenvatten', 'vervolg'), allowed=_phases),
    Rule('PHASE_GUIDE', 'bool', False),
    Rule('PRIVACY_UPDATED', 'date_or_none', None),
    # The country where you live (app/user_country.py): required at sign-up, and who sees it.
    Rule('COUNTRY_REQUIRED', 'bool', False, kind='privacy', privacy_text=True),
    Rule('COUNTRY_VISIBILITY', 'choice', 'never', kind='privacy', allowed=VISIBILITY, privacy_text=True),
    # The fingerprint of the 'privacy' settings when PRIVACY_UPDATED was last set (fingerprint).
    Rule('PRIVACY_FINGERPRINT', 'text_or_none', None),
    # The secrets: the names of the environment variables, never their values.
    Rule('DATABASE_ENV', 'env_name', None, kind='geheim', on_tenant='database_env'),
    Rule('SECRET_ENV', 'env_name', None, kind='geheim', on_tenant='secret_env'),
)

BY_NAME = MappingProxyType({rule.name: rule for rule in RULES})
# The names tenants.setting knows, in the order of the list.
SETTINGS = tuple(rule.name for rule in RULES if not rule.on_tenant)


def static_defaults():
    """The defaults that are a value (not CONFIG or DERIVED): tenants.BRAND_DEFAULTS."""
    return {rule.name: rule.default for rule in RULES
            if not rule.on_tenant and rule.default not in (CONFIG, DERIVED)}


# Combinations that are not allowed: (why, test on the values of a brand).
FORBIDDEN = (
    # A required country that everybody sees, on a platform for the whole world: in some countries
    # taking part in politics is a risk, and the country then always comes with your name.
    ('COUNTRY_REQUIRED True with COUNTRY_VISIBILITY always, on a brand with the area world',
     lambda v: v['COUNTRY_REQUIRED'] and v['COUNTRY_VISIBILITY'] == 'always' and 'world' in (v['AREA_SCOPES'] or ())),
)


# ── The checks ──────────────────────────────────────────────────────────────

_ENV_NAME = re.compile(r'^[A-Z][A-Z0-9_]*$')


def _allowed(rule):
    return rule.allowed() if callable(rule.allowed) else rule.allowed


def _texts(value):
    return isinstance(value, (tuple, list)) and all(isinstance(item, str) for item in value)


def _check_value(rule, value):
    """None if `value` meets `rule`, else why not."""
    kind = rule.type
    if kind == 'bool':
        ok = isinstance(value, bool)
    elif kind == 'int_or_none':
        ok = value is None or (isinstance(value, int) and not isinstance(value, bool) and value >= 0)
    elif kind == 'text':
        ok = isinstance(value, str) and bool(value.strip())
    elif kind == 'text_or_none':
        ok = value is None or (isinstance(value, str) and bool(value.strip()))
    elif kind == 'texts':
        ok = _texts(value)
    elif kind == 'texts_or_none':
        ok = value is None or _texts(value)
    elif kind == 'choice':
        ok = value in _allowed(rule)
    elif kind == 'codes':
        ok = _texts(value) and bool(value) and len(set(value)) == len(value) and set(value) <= set(_allowed(rule))
    elif kind == 'mapping':
        ok = isinstance(value, Mapping)
    elif kind == 'mapping_or_none':
        ok = value is None or isinstance(value, Mapping)
    elif kind == 'pairs':
        ok = isinstance(value, (tuple, list)) and all(
            isinstance(pair, (tuple, list)) and len(pair) == 2 and isinstance(pair[0], str) for pair in value)
    elif kind == 'country_or_none':
        from app.sources import countries
        ok = value is None or value in countries.all_codes()
    elif kind == 'date_or_none':
        ok = value is None or isinstance(value, date)
    elif kind == 'env_name':
        ok = isinstance(value, str) and bool(_ENV_NAME.match(value))
    elif kind == 'env_names':
        ok = isinstance(value, (tuple, list)) and all(isinstance(n, str) and _ENV_NAME.match(n) for n in value)
    else:
        raise ValueError(f'unknown type of rule {rule.name}: {kind}')
    return None if ok else f'{rule.name} = {value!r} is not a valid {kind}'


def values(tenant, app):
    """Every setting of `tenant` as it works: its own value, else the default
    (the configuration of the app for CONFIG, the made value for DERIVED)."""
    from app import tenants
    out = {}
    for rule in RULES:
        if rule.on_tenant:
            out[rule.name] = getattr(tenant, rule.on_tenant)
            continue
        if rule.name in tenant.settings:
            out[rule.name] = tenant.settings[rule.name]
        elif rule.default == CONFIG:
            out[rule.name] = app.config.get(rule.name)
        elif rule.default == DERIVED:
            out[rule.name] = tenants._brand_default(tenant, rule.name)
        else:
            out[rule.name] = rule.default
    if out['SITE_SHORT_NAME'] is None:
        out['SITE_SHORT_NAME'] = out['SITE_NAME']
    if out['SYSTEM_NAME'] is None:
        out['SYSTEM_NAME'] = out['SITE_NAME']
    if out['ENABLED_LANGUAGES'] is not None:
        out['ENABLED_LANGUAGES'] = tuple(out['ENABLED_LANGUAGES'])
    return out


def problems(tenant, app):
    """What is wrong with the settings of `tenant`: unknown names, values
    against their rule and forbidden combinations. Empty: all good."""
    found = [f'unknown setting {name}' for name in tenant.settings if name not in SETTINGS]
    current = values(tenant, app)
    for rule in RULES:
        value = current[rule.name]
        if rule.default == CONFIG and value is None and rule.type != 'int_or_none':
            continue        # a switch the installation does not set (a test app): nothing to check
        why = _check_value(rule, value)
        if why:
            found.append(why)
    if not found:
        for why, test in FORBIDDEN:
            if test(current):
                found.append(f'not allowed: {why}')
    return found


def fingerprint(tenant):
    """The fingerprint of the 'privacy' settings of `tenant`, as the register
    sets them: its own value, else the default ("config" for a switch of the
    installation: the code cannot know the environment). Twelve characters."""
    data = {}
    for rule in RULES:
        if rule.kind != 'privacy':
            continue
        value = tenant.settings.get(rule.name, rule.default)
        data[rule.name] = list(value) if isinstance(value, tuple) else value
    text = json.dumps(data, sort_keys=True, default=str)
    return hashlib.sha256(text.encode('utf-8')).hexdigest()[:12]
