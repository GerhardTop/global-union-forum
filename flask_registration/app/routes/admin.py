from datetime import datetime, timedelta

from flask import Blueprint, render_template, redirect, url_for, request, abort, jsonify, flash
from flask_babel import gettext, get_locale
from sqlalchemy import or_
from flask_login import login_required, current_user

from app import tenants
from app import db, i18n
from app.forms import AdminActionForm
from app.models import ROLES, User, Thread, Post, PostLike, QualityAward, QualityReport
from app.utils import mark_saved, _pop_form_state, _stash_form_state

admin_bp = Blueprint("admin", __name__)


@admin_bp.route('/admin')
@login_required
def admin_dashboard():
    if not current_user.is_admin:
        abort(403)

    week_ago      = datetime.utcnow() - timedelta(days=7)
    total_users   = User.query.count()
    new_this_week = User.query.filter(User.created_at >= week_ago).count()

    active_threads = Thread.query.filter_by(is_closed=False).count()
    closed_threads = Thread.query.filter_by(is_closed=True).count()
    total_posts    = Post.query.count()
    demo_posts     = Post.query.filter_by(is_demo=True).count()

    users = User.query.order_by(User.created_at.desc()).all()

    return render_template(
        'admin/dashboard.html',
        total_users=total_users,
        new_this_week=new_this_week,
        active_threads=active_threads,
        closed_threads=closed_threads,
        total_posts=total_posts,
        demo_posts=demo_posts,
        users=users,
        admin_action_form=AdminActionForm(),
    )


def _phase_issues():
    from app import issue_lifecycle as lifecycle
    from app import issue_proposals as ip
    found = lifecycle.manageable_issues()
    # One query for all of them, and none when no issue is about to go to the final vote.
    summaries = ip.with_summary(i.id for i in found if i.phase == 'samenvatten' and i.has_final_phase)
    return [(i, lifecycle.next_phase(i, summaries), lifecycle.can_step(i, current_user),
             lifecycle.can_reopen(i, current_user)) for i in found]


MOD_STREAMS = ('alle', 'meldingen', 'ai', 'bezwaren', 'zonder')
# The bin extras (docs/design/main.html): sort keys, and rows per section.
MOD_SORTS = ('wachtend', 'nieuwste', 'meldingen', 'vraagstuk')
MOD_SECTION_LIMIT = 10


def _post_issue(post):
    thread = post.thread if post is not None else None
    issues = getattr(thread, 'issues', None) or []
    return issues[0] if issues else None


def _context_title(issue, post=None):
    """The vraagstuk title an item belongs to (the issue, else its old-style
    thread: the original and every translation, so a search finds it in any
    language), or '' when there is none."""
    if issue is not None:
        return issue.title or ''
    thread = post.thread if post is not None else None
    if thread is None:
        return ''
    from app import content_i18n
    return ' '.join(content_i18n.all_texts(thread, thread.TITLE_FIELDS))


def _arrange(items, title_of, at_of, count_of=None, zoek='', sorteer='wachtend', show_all=False):
    """Search, sort and limit one bin section. Returns (shown, total), where
    total is the number after searching (before the limit). The default
    'wachtend' is longest waiting first (oldest first)."""
    rows = [(item, title_of(item) or '') for item in items]
    if zoek:
        needle = zoek.casefold()
        rows = [(item, t) for item, t in rows if t and needle in t.casefold()]
    oldest = datetime.min
    if sorteer == 'wachtend':
        rows.sort(key=lambda r: at_of(r[0]) or oldest)
    elif sorteer == 'nieuwste':
        rows.sort(key=lambda r: at_of(r[0]) or oldest, reverse=True)
    elif sorteer == 'meldingen':
        rows.sort(key=lambda r: at_of(r[0]) or oldest)
        if count_of is not None:
            rows.sort(key=lambda r: count_of(r[0]), reverse=True)
    elif sorteer == 'vraagstuk':
        rows.sort(key=lambda r: at_of(r[0]) or oldest)
        rows.sort(key=lambda r: (not r[1], r[1].casefold()))
    total = len(rows)
    shown = [item for item, _t in rows]
    return (shown if show_all else shown[:MOD_SECTION_LIMIT]), total


def _phase_labels():
    """De leesbare naam van elke vraagstukfase (overzicht en beoordeelscherm).
    Step 1o4: the names of the phase bar (issue_lifecycle.PHASE_LABELS)."""
    from app import issue_lifecycle
    return {code: issue_lifecycle.phase_name(code) for code in issue_lifecycle.PHASE_LABELS}


@admin_bp.route('/moderator')
@login_required
def moderator_dashboard():
    if not current_user.can_moderate():
        abort(403)

    active_threads = Thread.query.filter_by(is_closed=False).count()

    today = datetime.utcnow().date()
    start_of_day = datetime(today.year, today.month, today.day)
    end_of_day = start_of_day + timedelta(days=1)
    posts_today = Post.query.filter(
        Post.created_at >= start_of_day,
        Post.created_at < end_of_day,
    ).count()

    closed_threads = Thread.query.filter_by(is_closed=True).order_by(Thread.created_at.desc()).all()

    # Kwaliteit (alleen een beloning): open meldingen "geen kwaliteit" door
    # anderen, en recente bijdragen zonder oordeel (bijvoorbeeld omdat de AI
    # faalde). Er is geen bezwaarstroom meer.
    live = Post.body != Post.DELETED_BODY
    open_reports = (QualityReport.query.filter(QualityReport.decision.is_(None))
                    .order_by(QualityReport.created_at).all())
    # Fase 2c: een verplaatste of verborgen bijdrage hoort hier niet (geen
    # publieke context meer, de link liep dood); die staat bij de gedragsregels.
    from app.models import ConductCase, ConductObjection, SpamCopy
    removed = (db.session.query(ConductCase.id)
               .filter(ConductCase.post_id == Post.id,
                       ConductCase.action.in_(('verplaatst', 'verborgen')))
               .exists())
    unjudged_posts = (Post.query.outerjoin(QualityAward, QualityAward.post_id == Post.id)
                      .filter(QualityAward.id.is_(None), Post.is_demo.is_(False), live, ~removed,
                              or_(Post.kind.is_(None), Post.kind != 'feit'))  # feiten: geen keurmerk
                      .order_by(Post.created_at.desc()).limit(20).all())

    # Fase D: gedragsregels. Twijfelgevallen (blijven staan tot een moderator
    # oordeelt) en openstaande bezwaren tegen een verplaatsing of verberging.
    doubt_cases = (ConductCase.query.join(Post, ConductCase.post_id == Post.id)
                   .filter(ConductCase.action == 'twijfel', live)
                   .order_by(ConductCase.created_at).all())
    # Fase 2c: wat de AI zelf verplaatste of verborg (geen moderator), zodat
    # een moderator dat vanaf het overzicht kan terugplaatsen.
    ai_removed = (ConductCase.query.join(Post, ConductCase.post_id == Post.id)
                  .filter(ConductCase.acted_by_id.is_(None),
                          ConductCase.action.in_(('verplaatst', 'verborgen')), live)
                  .order_by(ConductCase.created_at).all())
    # The copies of hidden spam whose author deleted it (31 December 2026), not your own.
    from app import conduct
    ai_removed += [c for c in conduct.copies_of_deleted() if c.user_id != current_user.id]
    open_conduct_objections = (ConductObjection.query.filter(ConductObjection.decision.is_(None))
                               .order_by(ConductObjection.created_at).all())
    # Herontwerp stap 3: betwiste feiten (het feit blijft staan tot een moderator oordeelt).
    from app import facts
    fact_disputes = [(row, facts.fact_url(row.fact)) for row in facts.open_disputes() if row.fact is not None]

    # Fase 2: de meldknop-meldingen (bijdragen, feiten en voorstellen), gebundeld
    # per item, plus kengetallen en recente vraagstukken waar de moderator aan werkte.
    from app import reports
    from app.models import Issue
    meldingen = reports.open_meldingen()
    open_meldingen_all = list(meldingen)
    # Step 1q (E): the doubts of the AI about an issue or a proposal (tab "By the AI").
    ai_meldingen = reports.open_ai_meldingen()
    handled_total, handled_mine = reports.handled_counts(current_user)
    from app import issues as issues_mod
    manage_issues, manage_more = issues_mod.manageable_issues(current_user)
    manageable = {}

    def can_manage(issue):
        """The vraagstuk label on a melding leads to the manage screen when this viewer may open it."""
        if issue.id not in manageable:
            manageable[issue.id] = issues_mod.can_manage_issue(current_user, issue)
        return manageable[issue.id]
    oldest_at = reports.oldest_open_at()

    # Fase 2c: één bak met tabbladen; ?stroom= filtert welke groepen je ziet.
    stroom = request.args.get('stroom')
    if stroom not in MOD_STREAMS:
        stroom = 'alle'
    stream_counts = {
        'meldingen': len(meldingen) + len(open_reports) + len(fact_disputes),
        'ai': len(doubt_cases) + len(ai_removed) + len(ai_meldingen),
        'bezwaren': len(open_conduct_objections),
        'zonder': len(unjudged_posts),
    }
    stream_counts['alle'] = sum(stream_counts.values())

    # The bin extras: ?zoek= (vraagstuk title), ?sorteer=, ?alle=1 (no limit).
    # The tab counts above stay the real totals (the backlog).
    zoek = (request.args.get('zoek') or '').strip()[:100]
    sorteer = request.args.get('sorteer')
    if sorteer not in MOD_SORTS:
        sorteer = 'wachtend'
    show_all = request.args.get('alle') == '1'

    # The bin is searched by the vraagstuk title, else (an item from a
    # conversation without an issue) by the conversation's title in every
    # language (_context_title): those titles in one query, not per conversation.
    from app import content_i18n
    bin_posts = ([m.item for m in meldingen if m.kind == 'post'] + [r.award.post for r in open_reports]
                 + [fd[0].fact for fd in fact_disputes] + [o.case.post for o in open_conduct_objections]
                 + [c.post for c in doubt_cases + ai_removed if not isinstance(c, SpamCopy)]
                 + list(unjudged_posts))
    loose_threads = {p.thread for p in bin_posts
                     if p is not None and p.thread is not None and _post_issue(p) is None}
    content_i18n.preload(list(loose_threads), *Thread.TITLE_FIELDS)

    def arrange(items, post_of, at_of, count_of=None, issue_of=None):
        issue_of = issue_of or (lambda item: _post_issue(post_of(item)))
        return _arrange(items, lambda item: _context_title(issue_of(item), post_of(item)), at_of,
                        count_of, zoek, sorteer, show_all)

    def copy_issue(copy):
        return db.session.get(Issue, copy.issue_id) if copy.issue_id is not None else None

    section_total = {}
    meldingen, section_total['meldingen'] = arrange(
        meldingen, lambda m: m.item if m.kind == 'post' else None, lambda m: m.oldest_at,
        count_of=lambda m: m.count, issue_of=lambda m: m.issue)
    open_reports, section_total['kwaliteit'] = arrange(
        open_reports, lambda r: r.award.post, lambda r: r.created_at)
    fact_disputes, section_total['betwist'] = arrange(
        fact_disputes, lambda fd: fd[0].fact, lambda fd: fd[0].created_at)
    # Step 1t (C3): a chart disputed as not relevant by NOT_RELEVANT_MIN participants on top, with the number.
    not_relevant = facts.not_relevant_counts(fd[0].fact_post_id for fd in fact_disputes)
    fact_disputes = sorted(fact_disputes, key=lambda fd: fd[0].fact_post_id not in not_relevant)
    open_conduct_objections, section_total['bezwaren'] = arrange(
        open_conduct_objections, lambda o: o.case.post, lambda o: o.created_at)
    doubt_cases, section_total['twijfel'] = arrange(
        doubt_cases, lambda c: c.post, lambda c: c.created_at)
    ai_meldingen, ai_total = arrange(ai_meldingen, lambda m: None, lambda m: m.oldest_at,
                                     issue_of=lambda m: m.issue)
    section_total['twijfel'] += ai_total
    ai_removed, section_total['ai-verwijderd'] = arrange(
        ai_removed, lambda c: None if isinstance(c, SpamCopy) else c.post, lambda c: c.created_at,
        issue_of=lambda c: copy_issue(c) if isinstance(c, SpamCopy) else _post_issue(c.post))
    copy_issues = {c.id: copy_issue(c) for c in ai_removed if isinstance(c, SpamCopy)}
    unjudged_posts, section_total['zonder'] = arrange(
        unjudged_posts, lambda p: p, lambda p: p.created_at)
    shown_groups = {'alle': section_total.keys(),
                    'meldingen': ('meldingen', 'kwaliteit', 'betwist'), 'bezwaren': ('bezwaren',),
                    'ai': ('twijfel', 'ai-verwijderd'), 'zonder': ('zonder',)}[stroom]
    bin_matches = sum(section_total[k] for k in shown_groups)
    phase_issues = _phase_issues()
    # Multilingual phase 2c: the translated titles of every issue on this page
    # (rows, management list, phases) in one query.
    from app import content_i18n
    content_i18n.preload([obj for obj in list(db.session.identity_map.values()) if isinstance(obj, Issue)], 'title')
    # Disputed facts in the moderator's language, and the notes (on request).
    content_i18n.preload([row.fact for row, _url in fact_disputes], 'fact_title', 'body')
    content_i18n.preload([row for row, _url in fact_disputes], 'note')

    from app.routes.forum import _auto_translate
    from app import events as _events
    # Events step 1j (K19): an issue of an event has no phase button of its
    # own here, but a link to its event (the codes in one query).
    from app.models import Event
    event_ids = {i.event_id for i, *_rest in phase_issues if i.event_id is not None}
    phase_events = ({e.id: e.code for e in Event.query.filter(Event.id.in_(event_ids))}
                    if event_ids and _events.enabled() else {})
    return render_template(
        'moderator/dashboard.html',
        auto_translate=_auto_translate(),  # the dispute notes: "always translate"
        not_relevant=not_relevant,  # step 1t (C3)
        meldingen=meldingen,
        stroom=stroom,
        stream_counts=stream_counts,
        zoek=zoek, sorteer=sorteer, show_all=show_all,
        section_total=section_total, bin_matches=bin_matches,
        handled_total=handled_total,
        handled_mine=handled_mine,
        oldest_wait=reports.wait_bucket(oldest_at),
        wait_bucket=reports.wait_bucket,  # fase 2c: leeftijd-pill per rij
        open_issues=Issue.query.filter(Issue.is_closed.is_(False), Issue.archived_at.is_(None)).count(),
        # Delete rights step 2: "Vraagstukken beheren" (replaces "Recente vraagstukken").
        manage_issues=manage_issues, manage_more=manage_more,
        manage_open=reports.open_counts_by_issue(open_meldingen_all),
        manage_section=bool(manage_issues) or current_user.is_senior_moderator,
        can_manage=can_manage,
        open_reports=open_reports,
        unjudged_posts=unjudged_posts,
        doubt_cases=doubt_cases, ai_meldingen=ai_meldingen,
        ai_removed=ai_removed, copy_issues=copy_issues,
        open_conduct_objections=open_conduct_objections,
        fact_disputes=fact_disputes,
        fact_can_resolve=lambda row: facts.can_resolve(row, current_user),
        # Polijststap P7: de fasen van vraagstukken beheren moderators hier.
        phase_issues=phase_issues, phase_events=phase_events,
        phase_labels_all=_phase_labels(),
        active_threads=active_threads,
        posts_today=posts_today,
        closed_threads=closed_threads,
    )


@admin_bp.route('/moderator/vraagstuk/<int:issue_id>/beheer')
@login_required
def issue_manage(issue_id):
    """Delete rights step 2: the manage screen of one issue (docs/design/beheer.html).
    Hide, show or delete its proposals, archive or delete the issue, each only
    when this viewer has that right; plus who may do what and the log."""
    from app import issues
    from app.models import Issue
    issue = db.session.get(Issue, issue_id)
    if issue is None:
        abort(404)
    # Step 1t (A1.4): a moderator may open it to change the area, also without another right.
    if not (issues.can_manage_issue(current_user, issue) or issues.can_edit_area(current_user, issue)):
        abort(403)
    return issue_manage_page(issue)


def issue_manage_page(issue, back_url=None, after_delete=None):
    """The manage screen of one issue, for /moderator and (step 1q2) for the
    organiser under /events/<code>/beheer/<issue_id>: back_url is then the
    link back "‹ Manage", after_delete where deleting leads."""
    from app import issue_proposals as ip
    from app import issues, reports
    from app.models import IssueProposal, time_ago
    proposals = (IssueProposal.query.filter_by(issue_id=issue.id)
                 .order_by(IssueProposal.is_final.desc(), IssueProposal.created_at, IssueProposal.id).all())
    ids = [p.id for p in proposals]
    supports = ip.support_counts(ids)
    reactions = dict(db.session.query(Post.issue_proposal_id, db.func.count(Post.id))
                     .filter(Post.issue_proposal_id.in_(ids)).group_by(Post.issue_proposal_id).all()) if ids else {}
    rows = [{'p': p, 'version': ip.current_version(p), 'reactions': reactions.get(p.id, 0),
             'on_list': ip.on_list(p, supports.get(p.id, 0)),
             'can_hide': issues.can_hide_proposal(current_user, p),
             'can_delete': issues.can_delete_proposal(current_user, p)} for p in proposals]
    shown = request.args.get('toon')
    if shown not in ('zichtbaar', 'verborgen'):
        shown = 'alle'
    tally = {'alle': len(rows), 'verborgen': sum(1 for r in rows if r['p'].is_hidden)}
    tally['zichtbaar'] = tally['alle'] - tally['verborgen']
    if shown != 'alle':
        rows = [r for r in rows if r['p'].is_hidden == (shown == 'verborgen')]
    discussion = 0
    if issue.thread_id:
        discussion = (Post.query.filter(Post.thread_id == issue.thread_id, Post.issue_proposal_id.is_(None),
                                        Post.is_op.isnot(True), or_(Post.kind.is_(None), Post.kind != 'feit'))
                      .count())
    log = issues.manage_log(issue)
    # Names for the log and for "hidden by": one query.
    people_ids = {a.actor_id for a in log if a.actor_id} | {p.hidden_by_id for p in proposals if p.hidden_by_id}
    people = {u.id: u for u in User.query.filter(User.id.in_(people_ids))} if people_ids else {}
    # Step 1t (A1.4): the area, with the values and errors of a failed save.
    from app import participants
    from app.utils import _pop_form_state
    # Step 3b (B): the theme first; the area takes whatever else is kept.
    from app.utils import _pop_form_state_if
    theme_errors, theme_data = _pop_form_state_if('issue_theme')
    area_errors, area_data = _pop_form_state('issue_area')
    from app import areas
    area_values = area_data or areas.form_values(issue)
    area_countries = participants.country_choices(i18n.current()) if issues.can_edit_area(current_user, issue) else []
    theme_values = theme_data or {'theme': issue.theme or ''}
    return render_template('moderator/beheer.html', issue=issue, rows=rows, shown=shown, tally=tally,
                           area_values=area_values, area_errors=area_errors or {}, area_countries=area_countries,
                           theme_values=theme_values, theme_errors=theme_errors or {},
                           discussion_count=discussion, rights=issues.rights_on(current_user, issue),
                           open_count=reports.open_counts_by_issue().get(issue.id, 0),
                           phase_labels_all=_phase_labels(), log=log, people=people,
                           here=request.full_path.rstrip('?'), ago=time_ago, back_url=back_url,
                           after_delete=after_delete or request.full_path.rstrip('?'))


# Delete rights step 4: the two delete-rights switches, admin only.
RIGHTS_SWITCHES = ('delete.senior_can_delete_issues', 'delete.moderator_can_delete_own_issue_proposals')


@admin_bp.route('/moderator/rechten', methods=['GET', 'POST'])
@login_required
def rights_settings():
    """Delete rights step 4: the admin turns the two delete-rights settings on
    or off (AppSetting, see app.issues.DELETE_SETTINGS). A checkbox that is
    not sent is off."""
    from app import issues
    if not current_user.is_admin:
        abort(403)
    form = AdminActionForm()
    if request.method == 'POST':
        if not form.validate_on_submit():
            abort(400)
        for key in RIGHTS_SWITCHES:
            issues.set_delete_setting(key, request.form.get(key) == '1', user_id=current_user.id)
        db.session.commit()
        mark_saved('rights')   # step 1r (C1)
        return redirect(url_for('admin.rights_settings'), code=303)
    return render_template('moderator/rechten.html', admin_action_form=form,
                           settings={key: issues.delete_setting(key) for key in RIGHTS_SWITCHES})


def _month(n):
    """The abbreviated month name (1-12) in the current language."""
    from flask_babel import pgettext
    return (pgettext('month', 'Jan'), pgettext('month', 'Feb'), pgettext('month', 'Mar'), pgettext('month', 'Apr'),
            pgettext('month', 'May'), pgettext('month', 'Jun'), pgettext('month', 'Jul'), pgettext('month', 'Aug'),
            pgettext('month', 'Sep'), pgettext('month', 'Oct'), pgettext('month', 'Nov'), pgettext('month', 'Dec'))[n - 1]


@admin_bp.route('/moderator/gebruiker/<int:user_id>')
@login_required
def gebruiker(user_id):
    """User moderation (docs/design/gebruiker.html): the dossier of one user
    (identity, figures, enforcement history, recent contributions) and the
    measures. Step 2 builds only the warning; suspending and deleting follow."""
    if not current_user.can_moderate():
        abort(403)
    user = db.session.get(User, user_id)
    if user is None:
        abort(404)
    from app import content_i18n, facts, users
    from app.models import time_ago
    from app.routes.forum import post_url

    def item_url(c):
        case = c.post.conduct_case
        if c.status in ('verplaatst', 'verborgen'):
            return (url_for('forum.achtergrond') + f'#zaak-{case.id}') if case.on_background else None
        return facts.fact_url(c.post) if c.post.is_fact else post_url(c.post)

    contributions = [(c, item_url(c)) for c in users.recent_contributions(user)]
    # Facts show in the moderator's language: their translations in one query.
    content_i18n.preload([c.post for c, _url in contributions if c.post.is_fact], 'fact_title', 'body')
    since = None
    if user.created_at:
        since = f'{_month(user.created_at.month)} {user.created_at.year}'
    return render_template(
        'moderator/gebruiker.html', user=user, stats=users.user_stats(user),
        history=users.moderation_history(user), contributions=contributions,
        initials=users.initials(user), member_since=since, time_ago=time_ago,
    )


@admin_bp.route('/moderator/gebruiker/<int:user_id>/waarschuwing', methods=['POST'])
@login_required
def gebruiker_waarschuwing(user_id):
    """Send a warning: a Warning row that shows in the user's history."""
    if not current_user.can_moderate():
        abort(403)
    from app.routes.forum import _require_csrf
    _require_csrf()
    user = db.session.get(User, user_id)
    if user is None:
        abort(404)
    if user.id == current_user.id:
        abort(403)
    message = (request.form.get('message') or '').strip()
    if not message:
        flash(gettext('Write a message to the user first.'), 'error')
    else:
        from app import notifications
        from app.models import Warning
        warning = Warning(user_id=user.id, by_id=current_user.id, message=message[:2000])
        db.session.add(warning)
        db.session.commit()
        # Notifications step 4: always, in the app and by email, after the commit.
        notifications.notify_system(user, 'waarschuwing', warning=warning)
        flash(gettext('The warning has been sent.'), 'success')
    return redirect(url_for('admin.gebruiker', user_id=user.id))


SUSPENSION_DAYS = (7, 30)


@admin_bp.route('/moderator/gebruiker/<int:user_id>/schorsen', methods=['POST'])
@login_required
def gebruiker_schorsen(user_id):
    """Suspend a user for 7 or 30 days (senior moderators and the admin). The
    suspension lifts by itself when suspended_until passes."""
    if not current_user.is_senior_moderator:
        abort(403)
    from app.routes.forum import _require_csrf
    _require_csrf()
    user = db.session.get(User, user_id)
    if user is None:
        abort(404)
    if user.id == current_user.id or user.is_admin:
        abort(403)
    try:
        days = int(request.form.get('duur') or 0)
    except ValueError:
        days = 0
    reason = (request.form.get('reason') or '').strip()
    if days not in SUSPENSION_DAYS:
        flash(gettext('Choose 7 or 30 days.'), 'error')
    elif not reason:
        flash(gettext('Write the reason for the suspension first.'), 'error')
    else:
        from app import notifications
        from app.models import Suspension
        until = datetime.utcnow() + timedelta(days=days)
        suspension = Suspension(user_id=user.id, by_id=current_user.id, reason=reason[:2000], until=until)
        db.session.add(suspension)
        user.suspended_until = until
        db.session.commit()
        # Notifications step 4: always, in the app and by email, after the commit.
        notifications.notify_system(user, 'schorsing', suspension=suspension)
        flash(gettext('@%(username)s has been suspended for %(days)s days.', username=user.username, days=days), 'success')
    return redirect(url_for('admin.gebruiker', user_id=user.id))


def _deletable_user_or_abort(user_id):
    """The account a senior moderator or admin may delete: not your own, not an
    admin, not one already deleted (403/404 otherwise)."""
    if not current_user.is_senior_moderator:
        abort(403)
    user = db.session.get(User, user_id)
    if user is None or user.is_deleted:
        abort(404)
    if user.id == current_user.id or user.is_admin:
        abort(403)
    return user


@admin_bp.route('/moderator/gebruiker/<int:user_id>/verwijderen', methods=['GET', 'POST'])
@login_required
def gebruiker_verwijderen(user_id):
    """Delete an account (docs/design/verwijderen.html, adapted): a confirmation
    screen, then anonymise. The row stays so all contributions keep working."""
    user = _deletable_user_or_abort(user_id)
    from app import users
    reason = (request.values.get('reden') or '').strip()[:2000]
    if request.method == 'POST':
        from app.routes.forum import _require_csrf
        _require_csrf()
        typed = (request.form.get('confirm_username') or '').strip().lstrip('@')
        if typed != user.username:
            flash(gettext('The username does not match. Nothing was deleted.'), 'error')
            return redirect(url_for('admin.gebruiker_verwijderen', user_id=user.id, reden=reason or None))
        old = user.username
        users.anonymise(user, current_user, reason or None)
        db.session.commit()
        from app.models import deleted_label
        from app.i18n import quoted as _quoted
        # TRANSLATORS: after deleting an account; %(label)s is the label shown instead of the name ("Former account").
        flash(gettext('The account @%(username)s has been deleted. Its contributions now show as %(label)s.',
                      username=old, label=_quoted(deleted_label())),
              'success')
        return redirect(url_for('admin.moderator_dashboard'))
    return render_template('moderator/gebruiker_verwijderen.html', user=user, reason=reason,
                           effects=users.deletion_effects(user))


@admin_bp.route('/moderator/melding/<kind>/<int:item_id>', methods=['GET', 'POST'])
@login_required
def melding_beoordelen(kind, item_id):
    """Een gemeld item beoordelen: de bijdrage of het voorstel in context, de
    redenen van de melders, en een besluit (niets doen, verplaatsen, verbergen).
    Verplaatsen en verbergen gelden alleen voor een bijdrage of feit."""
    if not current_user.can_moderate():
        abort(403)
    from app import conduct, reports
    if kind in ('bijdrage', 'feit', 'post'):
        kind = 'post'
    elif kind in ('voorstel', 'proposal'):
        kind = 'proposal'
    elif kind in ('vraagstuk', 'issue'):
        kind = 'issue'   # step 1q (E): a doubt of the AI about an issue
    else:
        abort(404)
    melding = reports.find(kind, item_id)
    if melding is None:
        abort(404)

    if request.method == 'POST':
        from app.routes.forum import _require_csrf
        _require_csrf()
        if kind == 'post' and melding.item.user_id == current_user.id:
            abort(403)
        if kind in ('proposal', 'issue') and melding.item.created_by_id == current_user.id:
            abort(403)
        action = request.form.get('action')
        note = (request.form.get('note') or '').strip()
        rule = request.form.get('rule')
        lang = i18n.current()
        if action == 'verplaatsen' and kind == 'post':
            conduct.move(melding.item, rule if rule in ('respect', 'onderwerp') else 'respect',
                         note, lang, actor=current_user)
            reports.resolve(melding, 'verplaatst', note, current_user)
        elif action == 'verbergen' and kind == 'post':
            conduct.hide(melding.item, note, lang, actor=current_user)
            reports.resolve(melding, 'verborgen', note, current_user)
        elif action == 'handhaven':
            reports.resolve(melding, 'handhaven', note, current_user)
        else:
            flash(gettext('Choose what to do with this report.'), 'error')
            return redirect(url_for('admin.melding_beoordelen', kind=kind, item_id=item_id))
        db.session.commit()
        flash(gettext('The report has been handled.'), 'success')
        return redirect(url_for('admin.moderator_dashboard'))

    if melding.kind == 'post':
        from app.routes.forum import post_url
        context_url = post_url(melding.item)
    elif melding.kind == 'issue':
        context_url = url_for('issues.show', issue_id=melding.item.id)
    elif melding.issue is not None:
        context_url = url_for('issues.proposal', issue_id=melding.issue.id, proposal_id=melding.item.id)
    else:
        context_url = '#'
    # Fase 2c: het gesprek eromheen (de eerste zichtbare reactie eronder) en de
    # meldcijfers bij de namen van de auteur en de melders.
    reply = None
    if melding.kind == 'post':
        from app.models import ConductCase
        removed = (db.session.query(ConductCase.id)
                   .filter(ConductCase.post_id == Post.id,
                           ConductCase.action.in_(('verplaatst', 'verborgen')))
                   .exists())
        reply = (Post.query.filter(Post.parent_id == melding.item.id,
                                   Post.body != Post.DELETED_BODY, ~removed)
                 .order_by(Post.created_at, Post.id).first())
    author = melding.item.author if melding.kind == 'post' else melding.item.created_by
    activity = {}
    for user in [author] + [r.reporter for r in melding.reports]:
        if user is not None and user.id not in activity:
            activity[user.id] = reports.user_activity(user)
    return render_template('moderator/melding_beoordelen.html', m=melding, context_url=context_url,
                           phase_labels=_phase_labels(), reply=reply,
                           author_activity=activity.get(author.id) if author is not None else None,
                           activity=activity)


@admin_bp.route('/admin/gebruiker/<int:user_id>/rol', methods=['POST'])
@login_required
def admin_set_rol(user_id):
    if not current_user.is_admin:
        abort(403)
    if not AdminActionForm().validate_on_submit():
        return jsonify({'error': 'invalid csrf token'}), 400
    if user_id == current_user.id:
        return jsonify({'error': 'cannot change own role'}), 400
    user = User.query.get_or_404(user_id)
    role = request.form.get('role', '')
    # Forum fase A: handmatig de contentrol zetten (vervangt de automatische
    # promotie tot fase C). 'gebruiker' is de oude waarde voor contributor.
    if role == 'gebruiker':
        role = 'contributor'
    if role != 'admin' and role not in ROLES:
        return jsonify({'error': 'invalid role'}), 400
    # Through app/rights.py: logged (role_changes), never the last admin.
    from app import rights
    try:
        rights.change(user, role, via=rights.VIA_ADMIN_PAGE, actor=current_user)
    except rights.LastAdminError:
        return jsonify({'error': 'last admin'}), 400
    return jsonify({'ok': True, 'role': role})


@admin_bp.route('/admin/gebruiker/<int:user_id>/verwijder', methods=['POST'])
@login_required
def admin_verwijder_gebruiker(user_id):
    if not current_user.is_admin:
        abort(403)
    if not AdminActionForm().validate_on_submit():
        abort(400)
    user = User.query.get_or_404(user_id)
    if user.is_admin:
        abort(400)

    uid = user.id
    from app import quality
    quality.detach_user(uid)
    PostLike.query.filter_by(user_id=uid).delete()
    user_post_ids = [
        p.id for p in Post.query.filter_by(user_id=uid).with_entities(Post.id).all()
    ]
    if user_post_ids:
        PostLike.query.filter(
            PostLike.post_id.in_(user_post_ids)
        ).delete(synchronize_session=False)
        Post.query.filter(Post.parent_id.in_(user_post_ids)).update(
            {Post.parent_id: None}, synchronize_session=False
        )
        quality.delete_for_posts(user_post_ids)
        Post.query.filter_by(user_id=uid).delete(synchronize_session=False)

    from app import participants
    participants.delete_for_user(uid)
    db.session.delete(user)
    db.session.commit()
    return redirect(url_for('admin.admin_dashboard'))


# ── Forum fase C2: drempels en taal-monitor ───────────────────────────────

@admin_bp.route('/admin/drempels', methods=['GET', 'POST'])
@login_required
def admin_thresholds():
    """Admin stelt de drempels voor de verdiende status in. Gelden vanaf het
    opslaan; er wordt niemand herberekend (promotie blijft alleen omhoog)."""
    from app import status
    if not current_user.is_admin:
        abort(403)
    form = AdminActionForm()
    errors = {}
    if request.method == 'POST':
        if not form.validate_on_submit():
            abort(400)
        values = {}
        for key in status.DEFAULT_THRESHOLDS:
            raw = (request.form.get(key) or '').strip()
            if not raw.isdigit() or not (1 <= int(raw) <= 100000):
                errors[key] = True
            else:
                values[key] = int(raw)
        if not errors:
            status.set_thresholds(values, user_id=current_user.id)
            mark_saved('thresholds')   # step 1r (C1)
            return redirect(url_for('admin.admin_thresholds'), code=303)
    return render_template('admin/thresholds.html', thresholds=status.get_thresholds(),
                           labels=status.THRESHOLD_LABELS, defaults=status.DEFAULT_THRESHOLDS,
                           errors=errors, form_values=request.form if errors else None,
                           admin_action_form=form)


@admin_bp.route('/admin/voorstellen', methods=['GET', 'POST'])
@login_required
def admin_proposal_limits():
    """Fase E: de admin stelt per fase de maximale doorlooptijd van een
    publiek voorstel in (vangrail; standaard 60, 10 en 14 dagen). Gelden voor
    nieuwe voorstellen; bestaande planningen veranderen niet."""
    from app import proposals
    if not current_user.is_admin:
        abort(403)
    form = AdminActionForm()
    errors = {}
    if request.method == 'POST':
        if not form.validate_on_submit():
            abort(400)
        values = {}
        for phase in proposals.DEFAULT_MAX_DAYS:
            raw = (request.form.get(phase) or '').strip()
            if not raw.isdigit() or not (1 <= int(raw) <= 365):
                errors[phase] = True
            else:
                values[phase] = int(raw)
        if not errors:
            proposals.set_max_days(values, user_id=current_user.id)
            mark_saved('proposal_limits')   # step 1r (C1)
            return redirect(url_for('admin.admin_proposal_limits'), code=303)
    from app import issue_lifecycle
    return render_template('admin/proposal_limits.html', max_days=proposals.get_max_days(),
                           defaults=proposals.DEFAULT_MAX_DAYS, errors=errors,
                           form_values=request.form if errors else None, admin_action_form=form,
                           silence_days=issue_lifecycle.get_silence_days(),
                           silence_default=issue_lifecycle.DEFAULT_SILENCE_DAYS)


@admin_bp.route('/admin/vraagstukken/stilte', methods=['POST'])
@login_required
def admin_issue_silence():
    """Herontwerp stap 7: na hoeveel dagen zonder nieuw keurmerk de
    feitenfase van een online vraagstuk sluit (standaard 5)."""
    from app import issue_lifecycle
    if not current_user.is_admin:
        abort(403)
    if not AdminActionForm().validate_on_submit():
        abort(400)
    raw = (request.form.get('silence_days') or '').strip()
    if not raw.isdigit() or not issue_lifecycle.SILENCE_MIN <= int(raw) <= issue_lifecycle.SILENCE_MAX:
        flash(gettext('Enter a whole number from 1 to 365.'), 'error')
    else:
        issue_lifecycle.set_silence_days(int(raw), user_id=current_user.id)
        mark_saved('silence')   # step 1r (C1)
    return redirect(url_for('admin.admin_proposal_limits') + '#stilte', code=303)


@admin_bp.route('/admin/taalmonitor')
@login_required
def language_monitor():
    """Toekenningspercentage van de AI per taal van de bijdrage (source_lang),
    met periodefilter en een steekproeflijst voor handmatige controle."""
    from app import status
    if not current_user.can_moderate():
        abort(403)
    period = request.args.get('periode', '30')
    if period not in status.PERIODS:
        period = '30'
    sample_lang = request.args.get('taal')
    if not i18n.is_enabled(sample_lang):
        sample_lang = None
    return render_template('admin/language_monitor.html', period=period,
                           stats=status.language_monitor(period),
                           sample=status.monitor_sample(sample_lang), sample_lang=sample_lang)


# ── AI usage (app/ai_usage.py) ──────────────────────────────────────────────

_AI_PURPOSE_LABELS = {
    # TRANSLATORS: AI usage page (admin): what the AI was used for.
    'translation': lambda: gettext('Translation'),
    # TRANSLATORS: AI usage page: the quality assessment of a contribution.
    'quality': lambda: gettext('Quality assessment'),
    # TRANSLATORS: AI usage page: the check of issues and proposals against the conduct rules.
    'enforcement': lambda: gettext('Conduct check'),
    # TRANSLATORS: AI usage page: the charts the AI selects (background figures).
    'background_figures': lambda: gettext('Background figures'),
    # TRANSLATORS: AI usage page: determining the area (world, region, country, place) of an issue.
    'area': lambda: gettext('Area'),
    # TRANSLATORS: AI usage page: the check, every hour, whether the AI answers.
    'check': lambda: gettext('Hourly check'),
}


@admin_bp.route('/admin/ai-gebruik')
@login_required
def ai_usage_page():
    """Per month and purpose the AI calls, the tokens and an estimated price;
    whether the monthly limit is reached (app/ai_usage.py)."""
    from datetime import date
    from babel.dates import format_date
    from app import ai_usage
    if not current_user.is_admin:
        abort(403)
    locale = i18n.format_locale(i18n.current())
    months = []
    for (year, month), data in ai_usage.summary():
        purposes = [(_AI_PURPOSE_LABELS.get(p, lambda p=p: p)(), p, data['purposes'][p])
                    for p in ai_usage.PURPOSES if p in data['purposes']]
        purposes += [(p, p, line) for p, line in data['purposes'].items() if p not in ai_usage.PURPOSES]
        months.append((format_date(date(year, month, 1), i18n.date_pattern('LLLL yyyy', locale), locale=locale), data, purposes))
    cap = ai_usage.limit()
    used = ai_usage.tokens_this_month()
    return render_template('admin/ai_usage.html', months=months, cap=cap, used=used,
                           reached=bool(cap) and used >= cap, prices_date=format_date(
                               date.fromisoformat(ai_usage.PRICES_DATE), 'long', locale=locale),
                           keep_months=ai_usage.KEEP_MONTHS)


# ── Monthly figures (app/metrics.py) ─────────────────────────────────────────

_METRIC_BLOCK_LABELS = {
    # TRANSLATORS: figures page (admin), the heading of a block: visitors, new accounts, active participants.
    'reach': lambda: gettext('Reach'),
    # TRANSLATORS: figures page, the heading of a block: issues, contributions, facts, proposals, votes and more.
    'activity': lambda: gettext('Activity'),
    # TRANSLATORS: figures page, the heading of a block: quality marks, reports and enforcement.
    'quality': lambda: gettext('Quality'),
    # TRANSLATORS: figures page, the heading of a block: AI costs and fixed costs.
    'costs': lambda: gettext('Costs'),
}

_METRIC_LABELS = {
    # TRANSLATORS: figures page: page views per month, counted on the server.
    'page_views': lambda: gettext('Page views'),
    # TRANSLATORS: figures page: accounts created in the month.
    'new_accounts': lambda: gettext('New accounts'),
    # TRANSLATORS: figures page: accounts that contributed, voted or supported something in the month.
    'active_participants': lambda: gettext('Active participants'),
    # TRANSLATORS: figures page: issues started in the month.
    'new_issues': lambda: gettext('New issues'),
    # TRANSLATORS: figures page: contributions to conversations in the month (facts not included).
    'contributions': lambda: gettext('Contributions'),
    # TRANSLATORS: figures page: facts added in the month.
    'facts': lambda: gettext('Facts'),
    # TRANSLATORS: figures page: proposals made in the month.
    'proposals': lambda: gettext('Proposals'),
    # TRANSLATORS: figures page: votes cast in the month.
    'votes': lambda: gettext('Votes'),
    # TRANSLATORS: figures page: events created in the month.
    'events': lambda: gettext('Events'),
    # TRANSLATORS: figures page: follow-up updates of issues (media, politics) in the month.
    'followups': lambda: gettext('Follow-up updates'),
    # TRANSLATORS: figures page: people who voted in the month and answered the questions about who takes part (only the number).
    'representativeness': lambda: gettext('Voters who answered the questions about who takes part'),
    # TRANSLATORS: figures page: the percentage of the contributions of the month with a quality mark.
    'quality_share': lambda: gettext('Share of contributions with a quality mark'),
    # TRANSLATORS: figures page: reports by people in the month.
    'reports': lambda: gettext('Reports'),
    # TRANSLATORS: figures page: contributions moved or hidden, issues and proposals hidden or deleted, warnings and suspensions.
    'enforcements': lambda: gettext('Enforcement'),
    # TRANSLATORS: figures page: the estimated price of the AI, in US dollars.
    'ai_costs': lambda: gettext('AI costs (USD)'),
    # TRANSLATORS: figures page: the fixed costs entered below, in euro.
    'fixed_costs': lambda: gettext('Fixed costs (EUR)'),
}

_FIXED_COST_LABELS = {
    # TRANSLATORS: figures page, a kind of fixed cost.
    'hosting': lambda: gettext('Hosting'),
    # TRANSLATORS: figures page, a kind of fixed cost.
    'database': lambda: gettext('Database'),
    # TRANSLATORS: figures page, a kind of fixed cost.
    'email': lambda: gettext('Email'),
    # TRANSLATORS: figures page, a kind of fixed cost.
    'domains': lambda: gettext('Domains'),
    # TRANSLATORS: figures page, a kind of fixed cost.
    'other': lambda: gettext('Other'),
}


def _metric_text(metric, value, locale):
    """A figure as text in the reader's language."""
    from babel.numbers import format_currency, format_decimal
    from app import metrics
    if value is None:
        return None
    if metric.unit == metrics.USD:
        return format_currency(value, 'USD', locale=locale)
    if metric.unit == metrics.EUR:
        return format_currency(value, 'EUR', locale=locale)
    if metric.unit == metrics.PERCENT:
        return format_decimal(value, format='#,##0.0', locale=locale) + '%'
    return format_decimal(value, format='#,##0', locale=locale)


def _metric_diff(metric, value, before, locale):
    from babel.numbers import format_decimal
    from app import metrics
    if value is None or before is None:
        return None
    pattern = '+#,##0.00;-#,##0.00' if metric.unit in (metrics.USD, metrics.EUR) else (
        '+#,##0.0;-#,##0.0' if metric.unit == metrics.PERCENT else '+#,##0;-#,##0')
    return format_decimal(value - before, format=pattern, locale=locale)


def _metrics_page(errors=None, form_values=None, status=200):
    from datetime import date
    from types import SimpleNamespace
    from babel.dates import format_date
    from app import charts, metrics
    from app.models import FixedCost
    locale = i18n.format_locale(i18n.current())
    show_all = request.args.get('periode') == 'alle'
    months = metrics.overview_months(all_months=show_all)
    data = metrics.series(months)

    def month_date(month):
        return date(int(month[:4]), int(month[5:7]), 1)
    short = [format_date(month_date(m), i18n.date_pattern('MMM yyyy', locale), locale=locale) for m in months]
    long = [format_date(month_date(m), i18n.date_pattern('LLLL yyyy', locale), locale=locale) for m in months]
    # The last finished month and the one before it, for the numbers under each chart.
    now = metrics.current_month()
    last_i = len(months) - 2 if months and months[-1] == now else len(months) - 1
    blocks = []
    for block in metrics.BLOCKS:
        cards, columns = [], []
        for metric in (m for m in metrics.METRICS if m.block == block):
            name = _METRIC_LABELS[metric.key]()
            values = data[metric.key]
            view = charts.layout({'years': list(range(len(months))), 'series': {metric.key: values},
                                  'names': {metric.key: name}}, [metric.key], size=charts.SMALL, locale=locale,
                                 short_unit='%' if metric.unit == metrics.PERCENT else '')
            for label in view.x_labels:
                label.label = short[int(label.label)]
            value = values[last_i] if last_i >= 0 else None
            before = values[last_i - 1] if last_i >= 1 else None
            diff = _metric_diff(metric, value, before, locale)
            cards.append(SimpleNamespace(
                key=metric.key, name=name, view=view,
                month=long[last_i] if last_i >= 0 else None,
                previous=long[last_i - 1] if last_i >= 1 else None,
                value=_metric_text(metric, value, locale), diff=diff,
                # A difference that shows as 0 reads "equal to <month>", not "+0".
                same=diff is not None and not any(c in '123456789' for c in diff)))
            columns.append((metric, name))
        table = SimpleNamespace(
            table_columns=[(m.key, name) for m, name in columns], table_flags=[],
            table_rows=[(long[i], [_metric_text(m, data[m.key][i], locale) for m, _name in columns])
                        for i in range(len(months) - 1, -1, -1)])
        blocks.append(SimpleNamespace(key=block, title=_METRIC_BLOCK_LABELS[block](), cards=cards, table=table))
    costs = (FixedCost.query.filter_by(tenant=tenants.slug())
             .order_by(FixedCost.month.desc(), FixedCost.id.desc()).all())
    from babel.numbers import format_decimal
    return render_template('admin/metrics.html', blocks=blocks, show_all=show_all, costs=costs,
                           kinds=[(k, _FIXED_COST_LABELS[k]()) for k in metrics.FIXED_COST_KINDS],
                           amount_text=lambda a: format_decimal(a, format='0.00', locale=locale),
                           errors=errors or {}, form_values=form_values or {}, this_month=now,
                           admin_action_form=AdminActionForm()), status


def _fixed_cost_values():
    """The month, kind and amount from the form, and the errors."""
    from decimal import Decimal, InvalidOperation
    from app import metrics
    month = (request.form.get('month') or '').strip()
    kind = (request.form.get('kind') or '').strip()
    raw = (request.form.get('amount') or '').strip().replace(' ', '')
    if ',' in raw:
        raw = raw.replace('.', '').replace(',', '.')
    errors = {}
    if not metrics.MONTH_RE.match(month):
        errors['month'] = True
    if kind not in metrics.FIXED_COST_KINDS:
        errors['kind'] = True
    try:
        amount = Decimal(raw).quantize(Decimal('0.01'))
        if not (Decimal('0') <= amount <= Decimal('1000000')):
            raise InvalidOperation
    except (InvalidOperation, ValueError):
        amount, errors['amount'] = None, True
    return month, kind, amount, errors


@admin_bp.route('/admin/cijfers')
@login_required
def metrics_page():
    """Reach, activity, quality and costs per month, with the fixed costs
    (app/metrics.py)."""
    if not current_user.is_admin:
        abort(403)
    return _metrics_page()


@admin_bp.route('/admin/cijfers/export')
@login_required
def metrics_export():
    """Every month and every figure as CSV (a point as the decimal sign)."""
    from flask import Response
    from app import metrics
    if not current_user.is_admin:
        abort(403)
    return Response(metrics.csv_text(), mimetype='text/csv',
                    headers={'Content-Disposition': f'attachment; filename="cijfers-{metrics.current_month()}.csv"'})


@admin_bp.route('/admin/cijfers/kosten', methods=['POST'])
@admin_bp.route('/admin/cijfers/kosten/<int:cost_id>', methods=['POST'])
@login_required
def metrics_fixed_cost(cost_id=None):
    """Add a fixed cost, or save a changed one."""
    from app import metrics
    from app.models import FixedCost
    if not current_user.is_admin:
        abort(403)
    if not AdminActionForm().validate_on_submit():
        abort(400)
    cost = None
    if cost_id is not None:
        cost = FixedCost.query.filter_by(id=cost_id, tenant=tenants.slug()).first_or_404()
    month, kind, amount, errors = _fixed_cost_values()
    if errors:
        key = str(cost_id) if cost_id else 'new'
        return _metrics_page(errors={key: errors}, form_values={key: request.form}, status=422)
    months = {month}
    if cost is None:
        db.session.add(FixedCost(tenant=tenants.slug(), month=month, kind=kind, amount=amount))
    else:
        months.add(cost.month)
        cost.month, cost.kind, cost.amount = month, kind, amount
    db.session.flush()
    for changed in months:
        metrics.refresh_fixed_costs(changed)
    db.session.commit()
    mark_saved(f'cost-{cost_id}' if cost_id else 'cost-new')
    return redirect(url_for('admin.metrics_page', **({'periode': 'alle'} if request.args.get('periode') == 'alle' else {}))
                    + '#vaste-kosten', code=303)


@admin_bp.route('/admin/cijfers/kosten/<int:cost_id>/verwijderen', methods=['POST'])
@login_required
def metrics_fixed_cost_delete(cost_id):
    from app import metrics
    from app.models import FixedCost
    if not current_user.is_admin:
        abort(403)
    if not AdminActionForm().validate_on_submit():
        abort(400)
    cost = FixedCost.query.filter_by(id=cost_id, tenant=tenants.slug()).first_or_404()
    month = cost.month
    db.session.delete(cost)
    db.session.flush()
    metrics.refresh_fixed_costs(month)
    db.session.commit()
    # TRANSLATORS: figures page, after deleting a line of fixed costs (the line is gone, so a short message).
    flash(gettext('Fixed cost deleted.'), 'success')
    return redirect(url_for('admin.metrics_page') + '#vaste-kosten', code=303)


# ── Multilingual phase 2: the translation backlog ─────────────────────────

_BACKLOG_KIND_LABELS = {
    'issues': lambda: gettext('Issues'),
    'issue_proposals': lambda: gettext('Proposals'),
    'issue_proposal_versions': lambda: gettext('Versions of a proposal'),
    'issue_followups': lambda: gettext('Follow-up updates'),
    'posts': lambda: gettext('Facts'),
    # TRANSLATORS: a row on the translation backlog page: the names and explanations of events.
    'events': lambda: gettext('Events'),
}


@admin_bp.route('/admin/vertalingen')
@login_required
def translations_backlog():
    """Per type of content and language the fields still missing or outdated,
    the failures since the last start, and the button that translates the
    backlog now (app/content_jobs.py)."""
    from app import content_i18n, content_jobs, i18n
    if not current_user.is_admin:
        abort(403)
    counts = content_jobs.backlog()
    langs = i18n.enabled_codes()
    rows = [(_BACKLOG_KIND_LABELS[kind](), kind, counts[kind], sum(counts[kind].values()))
            for kind in content_jobs.BACKLOG_KINDS]
    totals = {code: sum(counts[kind][code] for kind in counts) for code in langs}
    names = {code: i18n.language_name_in(code, get_locale()) for code in langs}
    return render_template('admin/translations.html', rows=rows, langs=langs, names=names, totals=totals,
                           total=sum(totals.values()), stats=content_jobs.stats(),
                           orphans=sum(content_i18n.orphans().values()),
                           ai_available=content_jobs.ai_available(),
                           per_tick=content_jobs.MAX_PER_TICK, limit=content_jobs.BACKLOG_LIMIT,
                           admin_action_form=AdminActionForm())


@admin_bp.route('/admin/vertalingen/achterstand', methods=['POST'])
@login_required
def translations_backlog_run():
    from flask import current_app
    from app import content_jobs
    if not current_user.is_admin:
        abort(403)
    if not AdminActionForm().validate_on_submit():
        abort(400)
    if not content_jobs.ai_available():
        flash(gettext('There is no AI key here, so nothing can be translated.'), 'error')
    elif content_jobs.start_backlog_run(current_app._get_current_object()):
        flash(gettext('Started: the backlog is being translated in the background.'), 'success')
    else:
        flash(gettext('A run is already busy.'), 'error')
    return redirect(url_for('admin.translations_backlog'))


# ── Events step 1g (docs/events.md, K14, K15) ────────────────────────────

def _events_moderator():
    """Only with EVENTS on (404 otherwise), only for moderators and admins."""
    from app import events
    if not events.enabled():
        abort(404)
    if not current_user.can_moderate():
        abort(403)


@admin_bp.route('/moderator/events')
@login_required
def moderator_events():
    """All events, newest first: name, organiser, first day, shared,
    number of issues, archived, with a link to each. A fixed number of queries."""
    _events_moderator()
    from app import events, issues
    from app.models import time_ago
    rows = events.all_events()
    # Step 1m (K21): the link "Delete" per event only for whoever may; the setting read once.
    senior = issues.delete_setting('delete.senior_can_delete_issues') if current_user.is_senior_moderator else False
    deletable = {ev.id for ev, _first, _n in rows if events.can_delete(ev, current_user, senior_setting=senior)}
    log = events.deleted_log()
    ids = {a.actor_id for a in log if a.actor_id}
    people = {u.id: u for u in User.query.filter(User.id.in_(ids))} if ids else {}
    return render_template('moderator/events.html', rows=rows, deletable=deletable, log=log, people=people,
                           ago=time_ago)


def _districts_moderator():
    """Step 3b (C7): only for a brand with the area kind 'district' (404
    otherwise), only for moderators and admins."""
    from app import areas
    if 'district' not in areas.scopes():
        abort(404)
    if not current_user.can_moderate():
        abort(403)


@admin_bp.route('/moderator/regios')
@login_required
def moderator_districts():
    """Step 3b (C7): the districts with their number of issues, to rename
    or merge, and the log of both."""
    _districts_moderator()
    from app import districts
    from app.models import time_ago
    errors, data = _pop_form_state('districts')
    log = districts.recent_actions()
    ids = {a.actor_id for a in log if a.actor_id}
    people = {u.id: u for u in User.query.filter(User.id.in_(ids))} if ids else {}
    return render_template('moderator/regios.html', rows=districts.choices(), counts=districts.issue_counts(),
                           errors=errors, data=data, log=log, people=people, ago=time_ago,
                           admin_action_form=AdminActionForm())


@admin_bp.route('/moderator/regios/<int:district_id>/naam', methods=['POST'])
@login_required
def district_rename(district_id):
    """Step 3b (C7): a new name for a district (R1: back on the list)."""
    _districts_moderator()
    from app import districts
    from app.models import District
    if not AdminActionForm().validate_on_submit():
        abort(400)
    district = db.session.get(District, district_id)
    if district is None or district.merged_into_id is not None:
        abort(404)
    error = districts.rename(district, request.form.get('name'), current_user)
    if error:
        db.session.rollback()
        _stash_form_state('districts', {'rename': error, 'id': district_id}, {'name': request.form.get('name', '')})
        return redirect(url_for('admin.moderator_districts') + f'#regio-{district_id}', code=303)
    db.session.commit()
    mark_saved(f'district-{district_id}')
    return redirect(url_for('admin.moderator_districts') + f'#regio-{district_id}', code=303)


@admin_bp.route('/moderator/regios/samenvoegen', methods=['POST'])
@login_required
def district_merge():
    """Step 3b (C7): merge one district into another; cannot be undone."""
    _districts_moderator()
    from app import districts
    from app.models import District
    if not AdminActionForm().validate_on_submit():
        abort(400)

    def pick(field):
        try:
            found = db.session.get(District, int(request.form.get(field) or 0))
        except ValueError:
            return None
        return found if found is not None and found.merged_into_id is None else None
    source, target = pick('source'), pick('target')
    if source is None or target is None or source.id == target.id:
        _stash_form_state('districts', {'merge': 'same' if source is not None and source is target else 'choose'},
                          {'source': request.form.get('source', ''), 'target': request.form.get('target', '')})
        return redirect(url_for('admin.moderator_districts') + '#samenvoegen', code=303)
    districts.merge(source, target, current_user)
    db.session.commit()
    mark_saved('district-merge')
    return redirect(url_for('admin.moderator_districts') + '#samenvoegen', code=303)


@admin_bp.route('/moderator/gebruiker/<int:user_id>/organiseren', methods=['POST'])
@login_required
def gebruiker_organiseren(user_id):
    """Give or take away the right "May organise events" (K14; the request
    flow went in step 1o3)."""
    _events_moderator()
    from app import events
    from app.routes.forum import _require_csrf
    _require_csrf()
    user = db.session.get(User, user_id)
    if user is None or user.is_deleted:
        abort(404)
    if user.can_moderate() or user.is_admin:
        abort(400)   # they have the right anyway
    action = request.form.get('action')
    if action == 'give' and not user.can_organise_events:
        events.grant_right(user, current_user)
        db.session.commit()
    elif action == 'revoke' and user.can_organise_events:
        events.revoke_right(user, current_user)
        db.session.commit()
    return redirect(url_for('admin.gebruiker', user_id=user.id) + '#organiseren', code=303)
