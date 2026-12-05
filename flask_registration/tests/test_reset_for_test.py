"""
Step O1 (6 December 2026): `flask reset-for-test` (app/cli.py). The dry-run
changes nothing and reports per table; --execute keeps only the named
accounts, the demo characters and the settings of the platform, and deletes
everything else (demo content and events too) in one transaction; the safety
nets (an unknown username, no username, a wrong confirmation) delete nothing.

Own app with its own SQLite database with foreign keys ON (the fixture of
tests/test_reset_content.py), so a wrong order of deleting fails the test.
"""
from datetime import datetime, timedelta

from sqlalchemy import func, select

from app import bcrypt, db
from app.models import (AppSetting, Event, EventDay, EventParticipant, Issue, Notification, ParticipantProfile,
                        Post, Thread, User)
from app.routes.forum import DEMO_USER_EMAILS
from tests.test_reset_content import app  # noqa: F401  (fixture)


def _user(username, **kw):
    u = User(username=username, first_name=username.capitalize(), last_name='Test',
             email=f'{username}@example.com',
             password_hash=bcrypt.generate_password_hash('Sterk1!ww').decode('utf-8'), verified=True, **kw)
    db.session.add(u)
    db.session.flush()
    return u


def _world():
    """gt01 (admin, may organise events), gt021, two other members, the demo
    issues, an event with a day and a participant, a notification, answers on
    the questions of representativeness, and a setting changed by a member."""
    from app import demo_seed
    gt01 = _user('gt01', is_admin=True, can_organise_events=True)
    gt021 = _user('gt021')
    anna, bram = _user('anna'), _user('bram')
    db.session.commit()
    demo_seed.seed_demo_issues()
    event = Event(code='ABCDEFGH', name='Avond', created_by_id=anna.id, timezone='Europe/Amsterdam')
    db.session.add(event)
    db.session.flush()
    db.session.add(EventDay(event_id=event.id, starts_at=datetime.utcnow() + timedelta(days=3),
                            ends_at=datetime.utcnow() + timedelta(days=3, hours=2)))
    db.session.add(EventParticipant(event_id=event.id, user_id=bram.id))
    db.session.add(Notification(user_id=bram.id, category='test'))
    db.session.add_all([ParticipantProfile(user_id=gt01.id), ParticipantProfile(user_id=anna.id)])
    db.session.add(AppSetting(key='test_setting', value=1, updated_by_id=anna.id))
    db.session.commit()
    return gt01


def _count(model):
    return db.session.execute(select(func.count()).select_from(model)).scalar()


def _run(app, *args, input=None):
    return app.test_cli_runner().invoke(args=['reset-for-test', *args], input=input)


def test_every_table_is_in_the_plan(app):
    from app import cli
    names = {t.name for t in cli._reset_tables()}
    assert names == {t.name for t in db.metadata.sorted_tables}
    assert set(cli.RESET_KEEP_TABLES) <= names and set(cli.RESET_USER_TABLES) <= names


def test_the_dry_run_changes_nothing_and_reports_per_table(app):
    _world()
    before = {t.name: _count(t) for t in db.metadata.sorted_tables}
    result = _run(app, '--keep-username', 'gt01', '--keep-username', 'GT021')
    assert result.exit_code == 0, result.output
    assert {t.name: _count(t) for t in db.metadata.sorted_tables} == before
    out = result.output
    assert 'DRY-RUN' in out and '@gt01' in out and '@gt021' in out and '@anna' not in out
    for email in DEMO_USER_EMAILS.values():
        assert email in out
    users = next(line for line in out.splitlines() if line.startswith('users '))
    assert users.split()[1:] == [str(before['users']), str(before['users'] - 8), '8']
    issues = next(line for line in out.splitlines() if line.startswith('issues '))
    assert issues.split()[1:] == [str(before['issues']), str(before['issues']), '0']
    settings = next(line for line in out.splitlines() if line.startswith('app_settings '))
    assert settings.split()[2] == '0'


def test_execute_keeps_the_accounts_the_demo_characters_and_the_settings(app):
    gt01 = _world()
    settings = _count(AppSetting)
    result = _run(app, '--keep-username', 'gt01', '--keep-username', 'gt021', '--execute', '--yes')
    assert result.exit_code == 0, result.output
    names = {u.username for u in User.query}
    assert {'gt01', 'gt021'} <= names and 'anna' not in names and 'bram' not in names and len(names) == 8
    assert {u.email.lower() for u in User.query} >= {e.lower() for e in DEMO_USER_EMAILS.values()}
    for model in (Issue, Thread, Post, Event, EventDay, EventParticipant, Notification):
        assert _count(model) == 0, model.__tablename__
    assert _count(AppSetting) == settings
    assert db.session.get(AppSetting, 'test_setting').updated_by_id is None
    assert [p.user_id for p in ParticipantProfile.query] == [gt01.id]
    kept = db.session.get(User, gt01.id)
    assert kept.is_admin and kept.can_organise_events
    from app.models import ContentTranslation
    assert _count(ContentTranslation) == 0


def test_safety_nets_delete_nothing(app):
    _world()
    before = {t.name: _count(t) for t in db.metadata.sorted_tables}
    assert _run(app, '--keep-username', 'gt01', '--keep-username', 'nobody', '--execute', '--yes').exit_code != 0
    assert _run(app, '--execute', '--yes').exit_code != 0
    result = _run(app, '--keep-username', 'gt01', '--execute', input='verkeerd\n')
    assert result.exit_code != 0 and 'nothing is deleted' in result.output
    assert {t.name: _count(t) for t in db.metadata.sorted_tables} == before


def test_a_failing_step_deletes_nothing(app, monkeypatch):
    _world()
    before = {t.name: _count(t) for t in db.metadata.sorted_tables}
    # Everything is deleted, then the last step fails: the rollback undoes it all.
    def fail():
        raise RuntimeError('the commit fails')
    monkeypatch.setattr(db.session, 'commit', fail)
    result = _run(app, '--keep-username', 'gt01', '--execute', '--yes')
    assert result.exit_code != 0
    monkeypatch.undo()
    db.session.remove()
    assert {t.name: _count(t) for t in db.metadata.sorted_tables} == before


# ── The two demo issues for the test (app/demo_test.py) ─────────────────

class _FakeTranslator:
    def __init__(self):
        self.messages = self
        self.calls = 0

    def create(self, **kw):
        from types import SimpleNamespace
        self.calls += 1
        prompt = kw['messages'][0]['content']
        source = prompt.split('<source>\n', 1)[1].rsplit('\n</source>', 1)[0]
        return SimpleNamespace(content=[SimpleNamespace(text=f'[x] {source}')])


def test_the_two_test_issues_after_the_reset(app):
    from app import demo_test, issue_proposals as ip
    from app.models import IssueProposal, IssueProposalVote
    _world()
    assert _run(app, '--keep-username', 'gt01', '--execute', '--yes').exit_code == 0
    now = datetime.utcnow()
    fake = _FakeTranslator()
    summary = demo_test.seed_test_issues(now=now, client=fake)
    assert 'Translations still missing: 0' in summary and fake.calls > 0, summary
    a = Issue.query.filter_by(title=demo_test.TITLE_A).one()
    b = Issue.query.filter_by(title=demo_test.TITLE_B).one()
    assert Issue.query.count() == 2 and Event.query.count() == 0
    assert a.kind == b.kind == 'online' and a.event_id is None and b.event_id is None
    # A: making proposals, at least seven days to go, also counted from the silence of the facts phase.
    from app import issue_lifecycle as lifecycle
    assert a.phase == 'feiten' and a.phase_deadline - now >= timedelta(days=7)
    assert lifecycle.due(a, now + timedelta(days=4)) is None
    # Three proposals in different stages of support (the threshold is 3).
    counts = ip.support_counts([p.id for p in IssueProposal.query.filter_by(issue_id=a.id)])
    assert sorted(counts.get(p.id, 0) for p in IssueProposal.query.filter_by(issue_id=a.id)) == [0, 1, 3]
    assert Post.query.filter_by(thread_id=a.thread_id, kind='feit').count() >= 3
    assert Post.query.filter(Post.thread_id == a.thread_id, Post.kind.is_(None), Post.parent_id.isnot(None)).count() >= 2
    # B: voting, at least seven days to go, four proposals on the voting list with votes, the interim result on.
    assert b.phase == 'stemmen' and b.phase_deadline - now >= timedelta(days=7) and b.show_interim
    on_list = [p for p in IssueProposal.query.filter_by(issue_id=b.id) if ip.voting_open(p)]
    assert len(on_list) == 4
    assert IssueProposalVote.query.filter(IssueProposalVote.proposal_id.in_([p.id for p in on_list])).count() >= 10
    assert all(p.is_demo for p in Post.query) and all(t.is_demo for t in Thread.query)
    # Idempotent.
    assert 'nothing done' in demo_test.seed_test_issues(client=fake)
