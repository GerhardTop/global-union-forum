"""Step 1q2 (K26, docs/design/event-beheer.html): the manage page of an event
(/events/<code>/beheer) for its organiser, and for the moderators.

The organiser of a non-public, non-archived event moderates its content
(events.organiser_moderates). This page gathers what is open in the event,
oldest first: reports by participants on contributions, facts and proposals,
doubts of the AI (contributions, facts, issues, proposals), open objections
and disputed facts. Never on the page of whoever looks at it: a report on
their own item, a doubt about their own item, an objection to their own
decision (then a moderator of the site decides, as before).

Every list is loaded in a fixed number of queries, however many reports or
issues the event has.
"""
from datetime import datetime

from sqlalchemy.orm import selectinload

from app import db


def can_open(event, user):
    """The organiser while the event is not archived, and the moderators of the
    site (also after Make public or archiving). Step 1r: the page also holds
    Invite, Phase and the share card, so the organiser keeps it after Make
    public; the reports only for whoever moderates (moderates)."""
    from app import events
    if event is None or not events.enabled() or not getattr(user, 'is_authenticated', False):
        return False
    if getattr(user, 'is_deleted', False):
        return False
    if user.can_moderate():
        return True
    return (not getattr(user, 'is_suspended', False) and event.created_by_id is not None
            and event.created_by_id == user.id and event.archived_at is None)


def moderates(event, user):
    """Step 1r: sees the section Reports on the manage page: a moderator of the
    site, or the organiser while the event is not public (K26)."""
    return can_open(event, user) and (user.can_moderate() or is_organiser_now(event, user))


def is_organiser_now(event, user):
    """The organiser moderates this event now (the event level of
    events.organiser_moderates)."""
    from app import events
    return (events.enabled() and event is not None and getattr(user, 'is_authenticated', False)
            and not getattr(user, 'is_deleted', False) and not getattr(user, 'is_suspended', False)
            and event.created_by_id is not None and event.created_by_id == user.id
            and event.shared_at is None and event.archived_at is None)


class Row:
    """One open item on the page. kind: 'report' (a Melding: reports on a
    contribution, fact, proposal or issue, by participants or the AI), 'doubt'
    (a doubt of the AI about a contribution or fact), 'objection' or
    'dispute'. at: the oldest moment, for the order and the age."""

    def __init__(self, kind, obj, at, issue):
        self.kind, self.obj, self.at, self.issue = kind, obj, at, issue


def issues_of(event):
    """The issues of the event in the order of the event page, with their makers."""
    from app.models import Issue
    return (Issue.query.options(selectinload(Issue.created_by)).filter(Issue.event_id == event.id)
            .order_by(Issue.event_position, Issue.id).all())


def proposal_counts(issue_ids):
    """{issue_id: number of proposals (the summary proposal not counted)}, one query."""
    from app.models import IssueProposal
    if not issue_ids:
        return {}
    return dict(db.session.query(IssueProposal.issue_id, db.func.count(IssueProposal.id))
                .filter(IssueProposal.issue_id.in_(issue_ids), IssueProposal.is_final.isnot(True))
                .group_by(IssueProposal.issue_id).all())


def open_rows(event, viewer, issue_list=None):
    """The open items of the event for this viewer, oldest first."""
    from app import reports
    from app.models import (ConductCase, ConductObjection, FactDispute, IssueProposal, IssueReport, Post,
                            PostReport, ProposalReport)
    issue_list = issues_of(event) if issue_list is None else issue_list
    if not issue_list:
        return []
    by_id = {i.id: i for i in issue_list}
    by_thread = {i.thread_id: i for i in issue_list if i.thread_id is not None}
    me = getattr(viewer, 'id', None)
    live = Post.body != Post.DELETED_BODY
    rows = []

    # Reports on contributions and facts (participants), bundled per post.
    post_reports = []
    if by_thread:
        post_reports = (PostReport.query.join(Post, PostReport.post_id == Post.id)
                        .filter(PostReport.decision.is_(None), Post.thread_id.in_(list(by_thread)))
                        .options(selectinload(PostReport.reporter),
                                 selectinload(PostReport.post).selectinload(Post.conduct_case))
                        .order_by(PostReport.created_at.desc()).all())
    posts = {r.post.id: r.post for r in post_reports if r.post is not None}
    for m in reports._group(post_reports, posts, lambda p: by_thread.get(p.thread_id), 'post'):
        if m.item.user_id != me:
            rows.append(Row('report', m, m.oldest_at, m.issue))

    # Reports on proposals (participants and the AI), bundled per proposal.
    prop_reports = (ProposalReport.query.join(IssueProposal, ProposalReport.proposal_id == IssueProposal.id)
                    .filter(ProposalReport.decision.is_(None), IssueProposal.issue_id.in_(list(by_id)))
                    .options(selectinload(ProposalReport.reporter),
                             selectinload(ProposalReport.proposal).selectinload(IssueProposal.created_by))
                    .order_by(ProposalReport.created_at.desc()).all())
    props = {r.proposal.id: r.proposal for r in prop_reports if r.proposal is not None}
    for m in reports._group(prop_reports, props, lambda p: by_id.get(p.issue_id), 'proposal'):
        if m.item.created_by_id != me:
            rows.append(Row('report', m, m.oldest_at, m.issue))

    # Doubts of the AI about an issue.
    issue_reports = (IssueReport.query.filter(IssueReport.decision.is_(None), IssueReport.issue_id.in_(list(by_id)))
                     .options(selectinload(IssueReport.reporter))
                     .order_by(IssueReport.created_at.desc()).all())
    for m in reports._group(issue_reports, by_id, lambda i: i, 'issue'):
        if m.item.created_by_id != me:
            rows.append(Row('report', m, m.oldest_at, m.issue))

    if by_thread:
        # Doubts of the AI about a contribution or a fact.
        for case in (ConductCase.query.join(Post, ConductCase.post_id == Post.id)
                     .filter(ConductCase.action == 'twijfel', live, Post.thread_id.in_(list(by_thread)))
                     .options(selectinload(ConductCase.post)).all()):
            if case.post.user_id != me:
                rows.append(Row('doubt', case, case.created_at, by_thread.get(case.post.thread_id)))
        # Open objections, not to the viewer's own decision nor on their own contribution.
        for obj in (ConductObjection.query.join(ConductCase, ConductObjection.case_id == ConductCase.id)
                    .join(Post, ConductCase.post_id == Post.id)
                    .filter(ConductObjection.decision.is_(None), Post.thread_id.in_(list(by_thread)))
                    .options(selectinload(ConductObjection.case).selectinload(ConductCase.post)).all()):
            case = obj.case
            if case.post.user_id != me and case.acted_by_id != me:
                rows.append(Row('objection', obj, obj.created_at, by_thread.get(case.post.thread_id)))
        # Disputed facts.
        for row in (FactDispute.query.join(Post, FactDispute.fact_post_id == Post.id)
                    .filter(FactDispute.status == 'open', Post.thread_id.in_(list(by_thread)))
                    .options(selectinload(FactDispute.user),
                             selectinload(FactDispute.fact).selectinload(Post.conduct_case)).all()):
            if row.fact is not None and row.fact.user_id != me:
                rows.append(Row('dispute', row, row.created_at, by_thread.get(row.fact.thread_id)))

    rows.sort(key=lambda r: r.at or datetime.min)
    return rows


def open_count(event, viewer):
    """The number in the button Manage on the event page (0 when the viewer may not open the page)."""
    if not can_open(event, viewer):
        return 0
    return len(open_rows(event, viewer))


# ── The notification for the organiser (the bell) ─────────────────────────

def notify_organiser(issue, *, actor_id=None, author_id=None, decided_by_id=None, post_id=None):
    """Something new to handle in the event of this issue: a report by a
    participant, a doubt of the AI, an objection, a disputed fact. Only while
    the organiser moderates the event, and never about their own item
    (author_id) or their own decision (decided_by_id): those are for a
    moderator of the site and are not on their page. Commit niet zelf."""
    from app import events, notifications
    if issue is None or issue.event_id is None or not events.enabled():
        return None
    event = issue.event
    organiser = event.created_by if event is not None else None
    if organiser is None or not is_organiser_now(event, organiser):
        return None
    if organiser.id in (author_id, decided_by_id):
        return None
    return notifications.notify(organiser, notifications.EVENT_REPORT, issue_id=issue.id,
                                thread_id=issue.thread_id, post_id=post_id, actor_id=actor_id)


def issue_of_post(post):
    from app.models import Issue
    if post is None or post.thread_id is None:
        return None
    return Issue.query.filter_by(thread_id=post.thread_id).first()
