"""The rules of the settings of a brand (app/setting_rules.py, 29 December 2026): one
list for tenants.py, the start of the app and the tests; a brand against the rules
does not start; secrets only as names; the fingerprint of the 'privacy' settings
next to PRIVACY_UPDATED."""
from dataclasses import replace
from types import MappingProxyType

import pytest

from app import setting_rules, tenants


def _brand(base, **settings):
    merged = dict(base.settings)
    merged.update(settings)
    return replace(base, settings=MappingProxyType(merged))


def test_every_setting_has_one_rule():
    assert tenants.SETTINGS == setting_rules.SETTINGS
    names = [rule.name for rule in setting_rules.RULES]
    assert len(names) == len(set(names))
    for rule in setting_rules.RULES:
        assert rule.kind in setting_rules.KINDS, rule
        assert rule.type, rule
    assert {'COUNTRY_REQUIRED', 'COUNTRY_VISIBILITY', 'PRIVACY_FINGERPRINT'} <= set(tenants.SETTINGS)


def test_the_defaults_come_from_the_rules():
    assert tenants.BRAND_DEFAULTS['COUNTRY_REQUIRED'] is False
    assert tenants.BRAND_DEFAULTS['COUNTRY_VISIBILITY'] == 'never'
    assert tenants.BRAND_DEFAULTS['AREA_SCOPES'] == ('world', 'region', 'country', 'local')
    for name in ('EVENTS', 'SITE_NAME', 'MAIL_FROM'):      # the configuration, or made from the domain
        assert name not in tenants.BRAND_DEFAULTS


def test_the_secrets_are_only_names():
    """A secret is in the list and the register as the name of an environment variable, never as a value."""
    secrets_ = [rule for rule in setting_rules.RULES if rule.kind == 'geheim']
    assert {rule.name for rule in secrets_} == {'GOOGLE_ENV', 'DATABASE_ENV', 'SECRET_ENV'}
    for tenant in tenants._code_source():
        for rule in secrets_:
            value = getattr(tenant, rule.on_tenant) if rule.on_tenant else tenant.settings.get(rule.name)
            for name in ((value,) if isinstance(value, str) else (value or ())):
                assert name.isupper() and ' ' not in name and len(name) < 40, (tenant.slug, rule.name)


def test_every_brand_of_the_register_meets_the_rules(app):
    for tenant in tenants._code_source():
        assert setting_rules.problems(tenant, app) == [], tenant.slug


@pytest.mark.parametrize('settings, why', [
    ({'COUNTRY_VISIBILITY': 'sometimes'}, 'COUNTRY_VISIBILITY'),
    ({'COUNTRY_REQUIRED': 'yes'}, 'COUNTRY_REQUIRED'),
    ({'AREA_SCOPES': ('world', 'galaxy')}, 'AREA_SCOPES'),
    ({'HOME_COUNTRY': 'XX'}, 'HOME_COUNTRY'),
    ({'STATUS': 'almost'}, 'STATUS'),
    ({'COLOUR': 'blue'}, 'unknown setting COLOUR'),
    ({'COUNTRY_REQUIRED': True, 'COUNTRY_VISIBILITY': 'always'}, 'not allowed'),
])
def test_a_brand_against_the_rules_does_not_start(app, monkeypatch, settings, why):
    wp = tenants.wikipolitics()          # its AREA_SCOPES has 'world'
    bad = _brand(wp, **settings)
    found = setting_rules.problems(bad, app)
    assert any(why in problem for problem in found), found
    monkeypatch.setitem(app.config, 'MULTITENANT', True)
    tenants.set_source(lambda: (tenants._code_source()[0], bad))
    try:
        with pytest.raises(tenants.BadBrand, match='settings against the rules'):
            tenants.check_settings(app)
    finally:
        tenants.set_source(None)


def test_required_and_always_is_allowed_without_the_world(app):
    wp = tenants.wikipolitics()
    local = _brand(wp, COUNTRY_REQUIRED=True, COUNTRY_VISIBILITY='always', AREA_SCOPES=('local', 'country'))
    assert setting_rules.problems(local, app) == []


def test_the_privacy_statement_follows_the_privacy_settings():
    """Change a 'privacy' setting of a brand and its privacy statement changes:
    then PRIVACY_UPDATED gets a new date and PRIVACY_FINGERPRINT the new value."""
    for tenant in tenants._code_source():
        stored = tenant.settings.get('PRIVACY_FINGERPRINT')
        now = setting_rules.fingerprint(tenant)
        assert stored == now, (
            f'The privacy settings of {tenant.slug} changed: give PRIVACY_UPDATED in app/tenants.py the date of '
            f'today (gu: PRIVACY_UPDATED in app/routes/main.py) and PRIVACY_FINGERPRINT the value {now!r}.')


def test_the_fingerprint_changes_with_a_privacy_setting_only():
    wp = tenants.wikipolitics()
    assert setting_rules.fingerprint(_brand(wp, COUNTRY_VISIBILITY='choice_off')) != setting_rules.fingerprint(wp)
    assert setting_rules.fingerprint(_brand(wp, PLACE='Utrecht')) == setting_rules.fingerprint(wp)
