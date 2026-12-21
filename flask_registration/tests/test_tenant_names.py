"""Multi-tenant steps 2 and 3, part A: a new brand can never get gu's
database or secret.

A Tenant has no default for database_env and secret_env; only gu names
DATABASE_URL and SECRET_KEY. With MULTITENANT on the app does not start
when another brand names them, or when two brands have the same database
(host, port and database name, without the password).
"""
import ast
import dataclasses
import pathlib

import pytest

from app import tenants

APP_DIR = pathlib.Path(__file__).resolve().parent.parent / 'app'


def _with(app, monkeypatch, *brands):
    gu = tenants._code_source()[0]
    tenants.set_source(lambda: (gu,) + brands)
    monkeypatch.setitem(app.config, 'MULTITENANT', True)


@pytest.fixture
def restore_source():
    yield
    tenants.set_source(None)


def test_a_brand_has_no_default_database_or_secret():
    with pytest.raises(TypeError):
        tenants.Tenant(slug='x', primary_domain='x.example')
    gu = tenants.get('gu')
    assert (gu.database_env, gu.secret_env) == ('DATABASE_URL', 'SECRET_KEY')


def test_the_brands_of_the_tests_pass(app, two_brands):
    tenants.check_databases(app)


@pytest.mark.parametrize('field, value', [('database_env', 'DATABASE_URL'), ('secret_env', 'SECRET_KEY')])
def test_no_other_brand_may_name_gus_database_or_secret(app, two_brands, monkeypatch, restore_source,
                                                       field, value):
    _with(app, monkeypatch, dataclasses.replace(two_brands, **{field: value}))
    with pytest.raises(tenants.BadBrand):
        tenants.check_databases(app)


def test_no_brand_on_gus_database_under_another_name(app, two_brands, monkeypatch, restore_source):
    from sqlalchemy.engine import make_url
    gu_url = make_url(dict.get(app.config, 'SQLALCHEMY_DATABASE_URI'))
    # The same database with another password (and another query) is the same database.
    if gu_url.drivername.startswith('sqlite'):
        same = gu_url.render_as_string(hide_password=False)
    else:
        same = gu_url.set(password='other').update_query_dict({'sslmode': 'require'}) \
            .render_as_string(hide_password=False)
    monkeypatch.setenv('TEST2_DATABASE_URL', same)
    _with(app, monkeypatch, two_brands)
    with pytest.raises(tenants.BadBrand) as err:
        tenants.check_databases(app)
    assert 'other' not in str(err.value) and 'test2' in str(err.value)


def test_no_two_brands_on_one_database(app, two_brands, monkeypatch, restore_source):
    test3 = dataclasses.replace(two_brands, slug='test3', primary_domain='test3.example', other_domains=(),
                                database_env='TEST3_DATABASE_URL', secret_env='TEST3_SECRET_KEY')
    import os
    monkeypatch.setenv('TEST3_DATABASE_URL', os.environ['TEST2_DATABASE_URL'])
    _with(app, monkeypatch, two_brands, test3)
    with pytest.raises(tenants.BadBrand):
        tenants.check_databases(app)


def test_without_multitenant_nothing_is_checked(app, monkeypatch, restore_source):
    gu = tenants._code_source()[0]
    bad = tenants.Tenant(slug='bad', primary_domain='bad.example', database_env='DATABASE_URL',
                         secret_env='SECRET_KEY')
    tenants.set_source(lambda: (gu, bad))
    tenants.check_databases(app)


def test_create_app_checks_the_databases_before_anything_else():
    tree = ast.parse((APP_DIR / '__init__.py').read_text())
    create_app = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == 'create_app')
    calls = [ast.unparse(n.func) for n in ast.walk(create_app) if isinstance(n, ast.Call)]
    assert calls.index('tenants.check_databases') < calls.index('db.init_app')
