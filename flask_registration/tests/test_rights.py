"""Rights only on purpose (decision Gerhard, 20 December 2026; app/rights.py):
a start-up gives nobody rights (ADMIN_EMAIL, MODERATOR_EMAIL and
ADMIN_LINKEDIN_URL are no longer read); whoever is admin or moderator now
keeps it; the commands flask rechten beheerder, moderator and intrekken ask
for confirmation, show the rights before and after and write to the log
role_changes, as the admin page does; the last admin cannot lose the right.
"""
import uuid

import pytest
from flask_babel import refresh
from flask import g

from app import bcrypt, db, rights
from app.models import RoleChange, User


@pytest.fixture
def people(app):
    made = []

    def _make(admin=False, role='contributor', linkedin=None):
        name = f'r_{uuid.uuid4().hex[:8]}'
        u = User(username=name, email=f'{name}@example.com', verified=True, is_admin=admin,
                 linkedin_url=linkedin,
                 password_hash=bcrypt.generate_password_hash('Sterk1!ww').decode('utf-8'))
        u.set_role(role)
        if admin:
            u.is_moderator = True
        u.accept_rules()
        db.session.add(u)
        db.session.commit()
        made.append(u.id)
        return u

    yield _make
    from tests.conftest import remove_users
    remove_users(made)
    RoleChange.query.filter(RoleChange.username.like('r\\_%')).delete(synchronize_session=False)
    db.session.commit()


def _cli(app, *args, input=None):
    return app.test_cli_runner().invoke(args=['rechten', *args], input=input)


def _log(user):
    return RoleChange.query.filter_by(username=user.username).order_by(RoleChange.id).all()


def test_a_restart_gives_nobody_rights_and_keeps_the_rights_there_are(app, people, monkeypatch):
    # A copy of the situation in production: an admin and a moderator in the
    # database, and the old variables still set in the environment.
    admin = people(admin=True, linkedin='https://www.linkedin.com/in/bestaand')
    moderator = people(role='moderator')
    named, named_mod = people(), people()
    monkeypatch.setenv('ADMIN_EMAIL', named.email)
    monkeypatch.setenv('MODERATOR_EMAIL', named_mod.email)
    monkeypatch.setenv('ADMIN_LINKEDIN_URL', 'https://www.linkedin.com/in/uit-de-omgeving')
    from app import create_app
    create_app()   # a start: migrations and seeds on this database
    db.session.expire_all()
    assert db.session.get(User, admin.id).is_admin
    assert db.session.get(User, admin.id).linkedin_url == 'https://www.linkedin.com/in/bestaand'
    assert db.session.get(User, moderator.id).can_moderate()
    assert not db.session.get(User, named.id).is_admin and not db.session.get(User, named.id).can_moderate()
    assert not db.session.get(User, named_mod.id).can_moderate()
    assert db.session.get(User, named.id).linkedin_url is None


def test_the_commands_ask_show_and_log(app, people):
    people(admin=True)   # there is always another admin
    member = people()
    no = _cli(app, 'moderator', member.email, input='n\n')
    assert 'Nu:       lid' in no.output and 'Wordt:    moderator' in no.output and 'Afgebroken' in no.output
    db.session.expire_all()
    assert not db.session.get(User, member.id).can_moderate() and _log(member) == []

    yes = _cli(app, 'moderator', member.email.upper(), input='y\n')
    assert yes.exit_code == 0, yes.output
    assert 'Na:       moderator' in yes.output
    db.session.expire_all()
    assert db.session.get(User, member.id).role == 'moderator'

    assert _cli(app, 'beheerder', member.email, '--yes').exit_code == 0
    db.session.expire_all()
    assert db.session.get(User, member.id).is_admin
    assert _cli(app, 'intrekken', member.email, '--yes').exit_code == 0
    db.session.expire_all()
    back = db.session.get(User, member.id)
    assert not back.is_admin and back.role == 'contributor' and not back.can_moderate()

    log = _log(member)
    assert [(r.old_rights, r.new_rights, r.via) for r in log] == [
        ('contributor', 'moderator', 'command'), ('moderator', 'admin', 'command'),
        ('admin', 'contributor', 'command')]
    assert all(r.user_id == member.id and r.actor_id is None and r.actor_label.startswith('command')
               and r.created_at is not None for r in log)
    shown = app.test_cli_runner().invoke(args=['rechten', 'logboek']).output
    assert f'@{member.username}: beheerder naar lid, via commando' in shown


def test_an_unknown_address_changes_nothing(app):
    result = _cli(app, 'beheerder', 'niemand-hier@example.com', '--yes')
    assert result.exit_code != 0 and 'Geen account' in result.output


def test_the_last_admin_keeps_the_right(app, people):
    admins = User.query.filter(User.is_admin.is_(True)).all()
    for other in admins:   # this test needs exactly one admin
        other.is_admin = False
    db.session.commit()
    try:
        last = people(admin=True)
        result = _cli(app, 'intrekken', last.email, '--yes')
        assert result.exit_code != 0 and 'laatste beheerder' in result.output
        with pytest.raises(rights.LastAdminError):
            rights.change(last, 'moderator', via=rights.VIA_ADMIN_PAGE)
        db.session.expire_all()
        assert db.session.get(User, last.id).is_admin and _log(last) == []
    finally:
        for other in admins:
            db.session.get(User, other.id).is_admin = True
        db.session.commit()


def test_the_admin_page_logs_too(app, people):
    admin, member = people(admin=True), people()
    client = app.test_client()
    with client.session_transaction() as s:
        s['_user_id'] = str(admin.id)
        s['_fresh'] = True
        s['lang'] = 'nl'
    g.pop('_login_user', None)
    refresh()
    resp = client.post(f'/admin/gebruiker/{member.id}/rol', data={'role': 'senior_moderator'})
    assert resp.status_code == 200, resp.get_data(as_text=True)
    log = _log(member)
    assert [(r.old_rights, r.new_rights, r.via, r.actor_id, r.actor_label) for r in log] == [
        ('contributor', 'senior_moderator', 'admin_page', admin.id, admin.username)]


def test_the_log_stays_when_an_account_goes(app, people):
    people(admin=True)
    member = people()
    rights.change(member, 'moderator', via=rights.VIA_COMMAND, actor_label='command (test)')
    username = member.username
    from app import quality
    quality.detach_user(member.id)
    db.session.delete(member)
    db.session.commit()
    row = RoleChange.query.filter_by(username=username).one()
    assert row.user_id is None and row.new_rights == 'moderator'
