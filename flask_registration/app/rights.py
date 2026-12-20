"""Rights (decision Gerhard, 20 December 2026): admin and moderator rights
are only given on purpose, with the command line (flask rechten, app/cli.py)
or on the admin page, never automatically at start-up. Every change is
written to the log role_changes (RoleChange): who, which account, the old
and the new rights, when and how. The last admin cannot lose that right.
"""
from datetime import datetime

from app import db
from app.models import ROLES, RoleChange, User

ADMIN = 'admin'
VIA_COMMAND = 'command'
VIA_ADMIN_PAGE = 'admin_page'


class LastAdminError(Exception):
    """Taking away the right of the last admin."""


def current(user):
    """The rights of `user` as one word: admin, or the content role."""
    return ADMIN if user.is_admin else (user.role or 'contributor')


def admin_count():
    return User.query.filter(User.is_admin.is_(True)).count()


def change(user, new, *, via, actor=None, actor_label=None):
    """Give `user` the rights `new` (admin, or one of ROLES) and log it.
    Returns (old, new). Raises LastAdminError for the last admin, ValueError
    for an unknown value. Commits."""
    if new != ADMIN and new not in ROLES:
        raise ValueError(f'unknown rights: {new}')
    old = current(user)
    if old == new:
        return old, new
    if user.is_admin and new != ADMIN and admin_count() <= 1:
        raise LastAdminError(user.email)
    if new == ADMIN:
        user.is_admin = True
        user.is_moderator = True
    else:
        user.is_admin = False
        user.set_role(new)
    db.session.add(RoleChange(user_id=user.id, username=user.username, old_rights=old, new_rights=new,
                              via=via, actor_id=actor.id if actor is not None else None,
                              actor_label=actor_label or (actor.username if actor is not None else None),
                              created_at=datetime.utcnow()))
    db.session.commit()
    return old, new


def detach_user(user_id):
    """An account that goes: its log rows stay, without the link."""
    RoleChange.query.filter_by(user_id=user_id).update({RoleChange.user_id: None}, synchronize_session=False)
    RoleChange.query.filter_by(actor_id=user_id).update({RoleChange.actor_id: None}, synchronize_session=False)
