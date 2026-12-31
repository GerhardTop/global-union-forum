"""Judgements that still have to be made, so none gets lost.

Every new or edited contribution, fact, issue and proposal goes past the AI
right after saving, in a background thread (quality.schedule_judgement and
schedule_item_judgement). A row in judge_queue is made first and goes away
when the judgement is there. When the AI fails (no credit, a broken key, a
fault) or the process restarts, the row stays and the hourly tick
(/intern/tik) does it after all: catch_up(), oldest first, at most
MAX_PER_TICK per tick and TIME_BUDGET seconds. Issues of an event, also one
that is not public, are in the same queue.

Nothing is judged twice: there is one row per item, a run claims it first
(claimed_at, one UPDATE, so two runs never take the same row), the row of an
edited text is a new one (queued_at), and an item a moderator decided on in
the meantime is left alone. quality.judge_post itself never judges a post
that has a judgement.
"""
import logging
import time
from datetime import datetime, timedelta

from app import db

log = logging.getLogger(__name__)
log.setLevel(logging.INFO)

KINDS = ('post', 'issue', 'proposal')
MAX_PER_TICK = 20
TIME_BUDGET = 45.0                   # seconds; the tick as a whole has 120
WAIT = timedelta(minutes=15)         # the background thread first
CLAIM = timedelta(minutes=30)        # a run that died gives its row back
MAX_ATTEMPTS = 24                    # then it is given up (an ERROR line in the log)
MAX_FAILED_IN_A_ROW = 3              # the AI is down: the next tick tries again


def add(kind, item_id, now=None):
    """The item has to be judged (again): one row, with the moment as its
    token. Commits. Returns the token, or None when the row could not be made
    (the judgement itself then still runs)."""
    from app.models import JudgeQueue
    now = now or datetime.utcnow()
    try:
        JudgeQueue.query.filter_by(kind=kind, item_id=item_id).delete(synchronize_session=False)
        db.session.add(JudgeQueue(kind=kind, item_id=item_id, queued_at=now, attempts=0))
        db.session.commit()
        return now
    except Exception:   # never the request of the author
        db.session.rollback()
        log.error('judge queue: no row for %s %s', kind, item_id, exc_info=True)
        return None


def _claim(kind, item_id, token, now):
    from app.models import JudgeQueue
    taken = (JudgeQueue.query.filter(JudgeQueue.kind == kind, JudgeQueue.item_id == item_id,
                                     JudgeQueue.queued_at == token,
                                     db.or_(JudgeQueue.claimed_at.is_(None), JudgeQueue.claimed_at < now - CLAIM))
             .update({JudgeQueue.claimed_at: now, JudgeQueue.attempts: JudgeQueue.attempts + 1},
                     synchronize_session=False))
    db.session.commit()
    return bool(taken)


def _done(kind, item_id, token):
    from app.models import JudgeQueue
    JudgeQueue.query.filter_by(kind=kind, item_id=item_id, queued_at=token).delete(synchronize_session=False)
    db.session.commit()


def run(kind, item_id, token=None, now=None):
    """Judge one item. True: judged, or nothing (left) to judge; False: the AI
    failed and the row stays; None: another run has it."""
    if token is not None and not _claim(kind, item_id, token, now or datetime.utcnow()):
        return None
    settled = _nothing_to_judge(kind, item_id, token) or _judge(kind, item_id)
    if settled and token is not None:
        _done(kind, item_id, token)
    return settled


def _judge(kind, item_id):
    from app import quality
    from app.models import QualityAward
    if kind != 'post':
        return quality.judge_item(kind, item_id) is not None
    return (quality.judge_post(item_id) is not None
            or QualityAward.query.filter_by(post_id=item_id).first() is not None)


def _nothing_to_judge(kind, item_id, token):
    """The item is gone, deleted by its author, a demo, already judged, or a
    moderator decided on it since it was queued."""
    from app.models import (Issue, IssueProposal, IssueReport, Post, PostReport, ProposalReport)

    def since(moment):
        return token is not None and moment is not None and moment >= token

    if kind == 'post':
        post = db.session.get(Post, item_id)
        if (post is None or post.is_demo or post.is_deleted_body or not (post.body or '').strip()
                or post.quality_award is not None):
            return True
        case = post.conduct_case
        if case is not None and ((case.acted_by_id is not None and since(case.acted_at))
                                 or since(case.confirmed_at) or since(case.restored_at)):
            return True
        reports = PostReport.query.filter_by(post_id=post.id)
    else:
        item = db.session.get(Issue if kind == 'issue' else IssueProposal, item_id)
        if item is None or (item.archived_at if kind == 'issue' else item.hidden_at) is not None:
            return True
        reports = (IssueReport.query.filter_by(issue_id=item.id) if kind == 'issue'
                   else ProposalReport.query.filter_by(proposal_id=item.id))
    return any(since(report.decided_at) for report in reports)


def waiting():
    """The number of items without their judgement (all, also of the last minutes)."""
    from app.models import JudgeQueue
    return JudgeQueue.query.count()


def catch_up(limit=MAX_PER_TICK, now=None):
    """The hourly tick: judge what was missed. Returns the counts for the
    answer of the tick."""
    from app.models import JudgeQueue
    now = now or datetime.utcnow()
    deadline = time.monotonic() + TIME_BUDGET
    rows = [(r.kind, r.item_id, r.queued_at, r.attempts) for r in
            JudgeQueue.query.filter(JudgeQueue.queued_at <= now - WAIT,
                                    db.or_(JudgeQueue.claimed_at.is_(None), JudgeQueue.claimed_at < now - CLAIM))
            .order_by(JudgeQueue.attempts, JudgeQueue.queued_at, JudgeQueue.id).limit(limit)]
    done = failed = given_up = in_a_row = 0
    for kind, item_id, token, attempts in rows:
        if time.monotonic() >= deadline or in_a_row >= MAX_FAILED_IN_A_ROW:
            break
        settled = run(kind, item_id, token, now)
        if settled is None:
            continue
        if settled:
            done, in_a_row = done + 1, 0
            continue
        failed, in_a_row = failed + 1, in_a_row + 1
        if attempts + 1 >= MAX_ATTEMPTS:
            _done(kind, item_id, token)
            given_up += 1
            log.error('judge queue: given up on %s %s after %d attempts', kind, item_id, attempts + 1)
    result = {'judgements': done, 'judgements_failed': failed, 'judgements_given_up': given_up,
              'judgements_waiting': waiting()}
    if rows:
        log.info('judge queue (tick): %s', result)
    return result


def delete_for(kind, ids):
    from app.models import JudgeQueue
    ids = list(ids)
    if ids:
        JudgeQueue.query.filter(JudgeQueue.kind == kind, JudgeQueue.item_id.in_(ids)).delete(synchronize_session=False)


# ── 31 December 2026: the credit was empty ───────────────────────────────────
# Between 12:28 and 12:45 UTC (13:28 and 13:45 in Amsterdam) every call failed,
# before there was a queue. What was made or edited then goes into it once.

OUTAGE = (datetime(2026, 12, 31, 12, 28), datetime(2026, 12, 31, 12, 45))
OUTAGE_MARKER = 'judge_outage_20261231'


def queue_outage_once():
    """At the migration, once per brand (AppSetting OUTAGE_MARKER). Returns
    the number of rows added."""
    from app.models import AppSetting, Issue, IssueProposal, IssueProposalVersion, JudgeQueue, Post, QualityAward
    if db.session.get(AppSetting, OUTAGE_MARKER) is not None:
        return 0

    def within(column):
        return column.between(*OUTAGE)

    found = {}
    for post in (Post.query.outerjoin(QualityAward, QualityAward.post_id == Post.id)
                 .filter(QualityAward.id.is_(None), Post.is_demo.is_(False), Post.user_id.isnot(None),
                         db.or_(within(Post.created_at), within(Post.edited_at)))):
        if not post.is_system:
            found['post', post.id] = post.edited_at or post.created_at
    for issue in Issue.query.filter(within(Issue.created_at)):
        found['issue', issue.id] = issue.created_at
    versions = {pid: at for pid, at in db.session.query(IssueProposalVersion.proposal_id, IssueProposalVersion.created_at)
                .filter(within(IssueProposalVersion.created_at))}
    for proposal in IssueProposal.query.filter(db.or_(within(IssueProposal.created_at), within(IssueProposal.revised_at),
                                                      IssueProposal.id.in_(list(versions)))):
        at = versions.get(proposal.id) or proposal.revised_at or proposal.created_at
        found['proposal', proposal.id] = at
        if proposal.is_final:   # its form can change the question and the introduction too
            found.setdefault(('issue', proposal.issue_id), at)
    queued = {(r.kind, r.item_id) for r in JudgeQueue.query}
    new = {key: at for key, at in found.items() if key not in queued}
    for (kind, item_id), at in new.items():
        db.session.add(JudgeQueue(kind=kind, item_id=item_id, queued_at=at, attempts=0))
    db.session.add(AppSetting(key=OUTAGE_MARKER, value=len(new)))
    db.session.commit()
    log.info('judge queue: %d items of the outage of 31 December 2026 queued', len(new))
    return len(new)
