"""Multi-tenant step 1, part E: threads and commands per brand.

tenants.spawn starts every thread of the app and gives it the brand that
started it; without a brand nothing starts. Every flask command takes
--tenant <slug> (default gu); reset-content and reset-for-test require it and
ask to type the slug again. `flask tenants list` shows the brands without
passwords or addresses.
"""
import threading
import uuid

import click
import pytest

from app import tenants


def _uid():
    return uuid.uuid4().hex[:10]


def _make_user(db, name):
    from app.models import User
    user = User(email=f'{name}@example.org', first_name='T', last_name='Two', username=name,
                password_hash='x')
    db.session.add(user)
    db.session.commit()
    return user


def _remove_user(db, name):
    from app.models import User
    user = User.query.filter_by(username=name).first()
    if user is not None:
        db.session.delete(user)
        db.session.commit()


# ── threads ─────────────────────────────────────────────────────────────────

def _note_brand(app, seen):
    seen.append(tenants.slug())          # before the app context too
    with app.app_context():
        seen.append(tenants.slug())


def test_a_thread_works_as_the_brand_that_started_it(app, two_brands):
    seen = []
    for brand in ('test2', 'gu'):
        with tenants.activate(brand):
            tenants.spawn(_note_brand, app, seen, name='test-spawn').join(5)
    assert seen == ['test2', 'test2', 'gu', 'gu']


def test_without_a_brand_no_thread_starts(app, two_brands, monkeypatch):
    started = []
    monkeypatch.setattr(threading.Thread, 'start', lambda self: started.append(self))
    with pytest.raises(tenants.NoTenant):
        tenants.spawn(lambda: None)
    assert started == []


def test_the_threads_of_the_app_start_through_spawn(app, monkeypatch):
    """content_jobs, background_figures and quality start their work with
    tenants.spawn, with the brand of the request."""
    from app import background_figures, content_jobs, quality
    calls = []
    monkeypatch.setattr(tenants, 'spawn', lambda target, *args, name=None: calls.append(name))
    monkeypatch.setitem(app.config, 'ANTHROPIC_API_KEY', 'fake')
    monkeypatch.setattr(content_jobs, 'ai_available', lambda app=None: True)
    from tests.conftest import ORIGINALS
    ORIGINALS['content_jobs._start'](app, [('posts', 1, 'body')])
    content_jobs._spawn(lambda: None, ())
    background_figures._start(app, [1])
    monkeypatch.setattr(app, 'testing', False)
    monkeypatch.setitem(app.config, 'QUALITY_AI_INLINE', False)
    quality._schedule(lambda arg: None, 1, 'quality-judge')
    assert calls == ['content-translations', 'content-translations-backlog', 'background-figures',
                     'quality-judge-1']


# ── commands ────────────────────────────────────────────────────────────────

def _cli(app, *args, input=None):
    return app.test_cli_runner().invoke(args=list(args), input=input)


def test_every_command_takes_tenant(app):
    def leaves(group):
        for command in group.commands.values():
            if isinstance(command, click.Group):
                yield from leaves(command)
            else:
                yield command

    commands = list(leaves(app.cli))
    assert len(commands) > 10
    for command in commands:
        option = next(p for p in command.params if p.name == 'tenant_slug')
        if command.name in tenants.REQUIRE_TENANT:
            assert option.required and option.default is None
        else:
            assert option.default == 'gu' and not option.required


def test_a_command_works_on_the_brand_it_names(app, db, two_brands):
    name = f't2_{_uid()}'
    with tenants.activate('test2'):
        _make_user(db, name)
    try:
        on_test2 = _cli(app, 'reset-for-test', '--tenant', 'test2', '--keep-username', name)
        assert on_test2.exit_code == 0, on_test2.output
        assert 'DRY-RUN' in on_test2.output
        on_gu = _cli(app, 'reset-for-test', '--tenant', 'gu', '--keep-username', name)
        assert on_gu.exit_code != 0 and 'Accounts not found' in on_gu.output
    finally:
        with tenants.activate('test2'):
            _remove_user(db, name)


def test_the_deleting_commands_require_the_tenant(app):
    for command in ('reset-content', 'reset-for-test'):
        result = _cli(app, command)
        assert result.exit_code == 2 and '--tenant' in result.output


def test_an_unknown_brand_is_refused(app):
    result = _cli(app, 'tenants', 'list', '--tenant', 'nope')
    assert result.exit_code == 2 and 'unknown brand' in result.output


def test_deleting_asks_to_type_the_brand_again(app, db, two_brands):
    name = f't2_{_uid()}'
    with tenants.activate('test2'):
        _make_user(db, name)
    try:
        result = _cli(app, 'reset-for-test', '--tenant', 'test2', '--keep-username', name, '--execute',
                      input='gu\n')
        assert result.exit_code != 0 and 'The brand does not match; nothing is deleted.' in result.output
        with tenants.activate('test2'):
            from app.models import User
            assert User.query.filter_by(username=name).count() == 1
    finally:
        with tenants.activate('test2'):
            _remove_user(db, name)


def test_tenants_list_shows_no_passwords_or_addresses(app, two_brands):
    result = _cli(app, 'tenants', 'list')
    assert result.exit_code == 0, result.output
    assert 'gu: globalunionforum.org' in result.output
    assert 'test2: test2.example' in result.output
    assert 'database: set; secret: set' in result.output
    import os
    for secret in (dict.get(app.config, 'SECRET_KEY'), os.environ['TEST2_SECRET_KEY'],
                   os.environ['TEST2_DATABASE_URL'], os.environ.get('DATABASE_URL', '')):
        assert secret and secret not in result.output
