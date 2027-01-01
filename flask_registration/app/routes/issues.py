"""
Herontwerp, bouwstap 1: de vraagstukken (Issue).

/gesprekken          het overzicht achter "Denk mee" (polijstronde P1: filters)
/gesprekken/nieuw    startformulier voor een vraagstuk
/vraagstuk/<id>      de cockpit (stap 2): context en feiten links, de gedeelde
                     discussie in het midden, voorstellen en stemrecht rechts
/vraagstuk/<id>/feiten
                     redirect to the enlarged facts in the cockpit (page
                     consolidation step 4; the list itself is gone)
/vraagstuk/<id>/voorstellen, /voorstellen/nieuw, /voorstel/<pid>
                     voorstellen onder het vraagstuk (stap 4): doen, steunen,
                     bijstellen, de lijst en het detail; stap 5 feiten
                     koppelen; stap 6 stemmen (/voorstel/<pid>/stemmen)
/vraagstuk/<id>/samenvattend-voorstel
                     het samenvattende voorstel van de initiatiefnemer (stap 6)
/vraagstuk/<id>/volgende-fase, /vervolg, /heropenen
                     de levenscyclus met de hand (stap 7): een fase verder,
                     de vervolgtijdlijn (updates toevoegen, de nieuwste
                     bewerken of verwijderen), opnieuw openstellen
/vraagstuk/<id>/volgen
                     volgen aan of uit (polijstronde P3)
"""
from datetime import datetime, timedelta

from flask import Blueprint, abort, flash, jsonify, redirect, render_template, request, session, url_for
from flask_babel import gettext
from flask_login import current_user, login_required

from app import conduct, content_i18n, db, events, i18n, issues, limiter, notifications, participants
from app import facts as fact_signals
from app import issue_lifecycle as lifecycle
from app import issue_proposals as ip
from app import phase_guide, phases
from app.models import FACT_DIRECTIONS, FACT_KIND, Issue, IssueFollowup, IssueProposal, Post
from sqlalchemy.orm import joinedload
from app.routes.forum import (_auto_translate, _fact_form, _fact_phase_open, _new_fact, _require_csrf,
                              _rules_first_redirect, _thread_context, dialogue_on, refuse_if_suspended)
from app.utils import _pop_form_state, _pop_form_state_if, _stash_form_state, safe_next

issues_bp = Blueprint("issues", __name__)
issues_bp.before_request(refuse_if_suspended)

# Zoveel feiten in de linkerkolom; de rest via "Alle feiten en onderzoek".
FACTS_SHOWN = 10
# Zoveel voorstellen in de rechterkolom; de rest via de voorstellenpagina.
COCKPIT_PROPOSALS = 5
# Zoveel feiten en voorstellen in de linkerkolom van het voorstel; dan "Toon meer".
RAIL_SHOWN = 10
FOLLOWUP_MAX = 5000


@issues_bp.context_processor
def _inject_phase_labels():
    # Per request, so in the reader's language; the keys stay the phase codes.
    return {'phase_labels': {code: lifecycle.phase_name(code) for code in lifecycle.PHASE_LABELS},
            'ip_status': ip.status,
            'ip_can_support': lambda p, n, supported: ip.can_support(p, current_user, n, supported)}

@issues_bp.app_template_filter('local')
def _local_time(moment):
    """Polijstronde P4: een UTC-moment in Nederlandse tijd voor de weergave."""
    return issues.to_local(moment)


@issues_bp.app_template_filter('end_day')
def _end_day(local):
    """Een einde om 00:00 (het begin van de volgende fase, of ingevoerd als
    24:00) hoort bij de dag ervoor; zo toont een datum zonder tijd de laatste
    dag van de fase. Een einde om 23:59 is al de laatste dag."""
    if local is not None and not (local.hour or local.minute):
        return local - timedelta(minutes=1)
    return local


_FORM_FIELDS = ('title', 'intro', 'kind', 'event_id', 'event_name', 'event_note', 'event_location', 'event_online_between',
                'support_threshold', 'proposal_threshold_pct', 'show_interim', 'final_vote',
                'area_scope', 'area_region', 'area_country', 'area_place', 'area_district', 'theme') + tuple(
                f'{name}_{part}' for name, _t in issues.SCHEDULE_FIELDS + issues.SUMMARY_FIELDS for part in ('date', 'time'))
_FORM_LISTS = ('event_day', 'event_from', 'event_to')
_NEW_FACT_KEYS = ('text', 'direction', 'source', 'type')


def _new_issue_facts(form):
    """Polijstronde P4: de feiten die bij het aanmaken al zijn ingevuld
    (rijen fact_<i>_...). Geeft (feiten, fouten per rij, ingevulde rijen)."""
    facts, errors, rows = [], {}, []
    for i in range(issues.NEW_FACTS_MAX):
        prefix = f'fact_{i}_'
        if not any((form.get(prefix + k) or '').strip() for k in ('text', 'source')):
            continue
        data, row_errors = _fact_form(prefix)
        rows.append(data)
        if row_errors:
            errors[str(len(rows) - 1)] = row_errors  # sessie-JSON: tekst als sleutel
        else:
            facts.append(data)
    return facts, errors, rows


def _preload_translations(issue, proposal=None):
    """Multilingual phase 2c: the translations an issue page or a proposal
    page shows (titles, statements, versions, follow-up) in a fixed number of
    queries, however many proposals there are. The facts of the issue (in its
    conversation) too: they are translated right away."""
    proposals = IssueProposal.query.filter_by(issue_id=issue.id).all()
    _preload_facts(issue)
    from app import events
    if events.enabled() and issue.event_id is not None and issue.event is not None:
        # Events step 1e: the name of the event (bar and label) in the same query.
        content_i18n.preload([issue, issue.event], 'title', 'intro', 'name')
    else:
        content_i18n.preload([issue], 'title', 'intro')
    content_i18n.preload(proposals, 'statement', 'explanation')
    content_i18n.preload(list(issue.followups), 'body')
    if proposal is not None:
        content_i18n.preload(list(proposal.version_rows), 'statement', 'explanation')


def _preload_facts(issue):
    """The translations of every fact of the issue (title and text), in one query."""
    if issue.thread_id is not None:
        facts = Post.query.filter_by(thread_id=issue.thread_id, kind=FACT_KIND).all()
        content_i18n.preload(facts, 'fact_title', 'body')


@issues_bp.route('/gesprekken')
def index():
    """Het overzicht achter "Denk mee". Step 1t (A2, docs/design/zoeken-filteren.html):
    search, area, country, status and order in one form (GET), 25 at a time,
    every choice in the address. A fixed number of queries."""
    choices = issues.overview_args(request.args)
    lang = i18n.current()
    rows, total = issues.overview(choices, lang)
    content_i18n.preload([row[0] for row in rows], 'title')  # the translated titles in one query
    from app import events
    if events.enabled():
        # Events step 1c: the label reads the event (name, days, location),
        # loaded with its days and translated names in a fixed number of queries.
        from app.models import Event
        from sqlalchemy.orm import selectinload
        ids = {row[0].event_id for row in rows if row[0].event_id is not None}
        # Kept in a variable: the session's identity map holds objects weakly.
        loaded = Event.query.options(selectinload(Event.days)).filter(Event.id.in_(ids)).all() if ids else []
        content_i18n.preload(loaded, 'name')
    else:
        loaded = []
    # Step 1q (D): the dot before what is new, in one query (behind NEW_MARKERS).
    from app import new_markers
    new_states = new_markers.states([row[0] for row in rows], current_user)
    filtered = bool(choices['q'] or choices['gebied'] or choices['land'] or choices['thema'] or choices['regio']
                    or choices['stand'] != 'alle')
    # The address of the list without the count, for the links (status, Show more).
    keep = {k: v for k, v in choices.items() if v and k != 'aantal' and
            not (k == 'stand' and v == 'alle') and not (k == 'sorteer' and v == 'actief')}
    from app import areas, districts
    if choices['gebied'] == 'country' and not choices['land'] and not areas.has_world_regions():
        keep['land'] = ''   # every country, not the brand's own (HOME_COUNTRY)
    return render_template('issues/index.html', rows=rows, total=total, choices=choices, keep=keep,
                           where=issues.overview_where(choices, lang), wider=issues.overview_wider(choices),
                           new_args=issues.overview_new_args(choices),
                           filtered=filtered, loaded_events=loaded, new_states=new_states,
                           countries=participants.country_choices(lang)
                           if areas.has_world_regions() or choices['gebied'] == 'country' else [],
                           districts_list=districts.choices() if 'district' in areas.scopes() else [])


@issues_bp.route('/gesprekken/nieuw', methods=['GET', 'POST'])
@login_required
def new():
    if not current_user.can_contribute():
        return _rules_first_redirect()
    # Events step 1j (K19, docs/design/event-vraagstuk.html): with ?event=<code>
    # the form of an issue inside that event, only for whoever may add one
    # (else a 404, no form). The kind and the event are fixed by the server.
    from app import events
    form_event = None
    if events.enabled() and request.args.get('event'):
        form_event = events.by_code(request.args.get('event'))
        if form_event is not None and events.has_ended(form_event):   # the code itself gives access (K2)
            # Step 1o: no new issues once the event has ended; back to the event page with a short message.
            # TRANSLATORS: message on the event page after trying to add an issue to an event that has ended.
            flash(gettext('This event has ended. You can no longer add new issues.'), 'error')
            return redirect(url_for('events.page', code=form_event.code), code=303)
        if form_event is None or not events.can_add_issue(form_event, current_user):
            abort(404)
        if not events.is_shared(form_event):
            events.mark_event_context(form_event)   # step 1o4: the menu item for events is active here
    back_args = {'event': form_event.code} if form_event is not None else {}
    if request.method == 'POST':
        _require_csrf()
        form = request.form
        if form_event is not None:
            form = request.form.copy()
            form['kind'] = 'event'
            form['event_id'] = str(form_event.id)
        values, errors = issues.parse_form(form, current_user)
        new_facts, fact_errors, fact_rows = _new_issue_facts(request.form)
        if fact_errors:
            errors['facts'] = fact_errors
        if errors:
            # PRG: fouten en ingevulde waarden een GET lang bewaren.
            data = {k: request.form.get(k, '') for k in _FORM_FIELDS}
            data.update({k: request.form.getlist(k) for k in _FORM_LISTS})
            data['facts'] = fact_rows
            _stash_form_state('issue_new', errors, data)
            return redirect(url_for('issues.new', **back_args), code=303)
        issue = issues.create(values, current_user, lang=i18n.current())
        db.session.flush()
        made = [_new_fact(issue.thread, data) for data in new_facts]
        db.session.commit()
        op = issues.opening_post(issue)
        from app import quality
        for post in ([op] if op is not None else []) + made:
            quality.schedule_judgement(post.id)
        quality.schedule_item_judgement('issue', issue.id)  # step 1q (E): the conduct rules, in the background
        # Step 1o3 (R1): to the new issue, also inside an event, without a message.
        return redirect(url_for('issues.show', issue_id=issue.id))
    errors, data = _pop_form_state('issue_new')
    if not data and form_event is None:
        # From Have your say (an empty result, the link under the list): the theme and the area filled in.
        data = issues.form_prefill(request.args)
    # Events step 1c: with EVENTS on an event issue chooses an existing event.
    # Step 1j: the choice Event only when there is an event to choose.
    event_choices, preselected = [], None
    if form_event is not None:
        content_i18n.preload([form_event], 'name')
    elif events.enabled():
        event_choices = events.choices_for(current_user)
        content_i18n.preload(event_choices, 'name')
    return render_template('issues/new.html', errors=errors, form_data=data, form_event=form_event,
                           can_create_event=events.enabled() and events.can_create(current_user),
                           event_choices=event_choices, preselected=preselected,
                           schedule=issues.default_schedule(summary=phases.final_vote_phase()),
                           schedule_fields=issues.form_schedule_fields(),
                           new_facts_max=issues.NEW_FACTS_MAX, event_days_max=issues.EVENT_DAYS_MAX,
                           area_countries=participants.country_choices(i18n.current()))


@issues_bp.route('/vraagstuk/<int:issue_id>')
def show(issue_id):
    # Step M1: opened directly, the notifications that point here are read
    # (first, so the commit expires nothing that is loaded below).
    notifications.mark_read_for_issue(current_user, issue_id)
    issue = _issue_or_404(issue_id)
    # Step 1q (D): the previous visit (for the dots on this page), then this visit is kept.
    from app import new_markers
    new_previous = new_markers.mark_seen(issue, current_user)
    if new_markers.on_for(current_user):
        db.session.commit()
    # De middenkolom hergebruikt de discussie van de gesprekspagina, met
    # dezelfde context (boom, keurmerken, eens/oneens, handhaving, feiten).
    discussion = _thread_context(issue.thread, issue=issue) if issue.thread is not None else {}
    visible = [f for f in discussion.get('facts', ())
               if f.id not in discussion['hidden_ids'] and f.id not in discussion['moved_ids']]
    top = fact_signals.listing(visible, order='kwaliteit')  # kwaliteit eerst: merk, dan een link als bron
    proposal_rows = ip.listing(issue, order='stemlijst')
    my_reported_proposal_ids = _reported_proposal_ids([p.id for p, _c in proposal_rows])
    issue_reported = _reported_issue(issue)
    reaction_counts, new_discussion = _reaction_stats([p for p, _c in proposal_rows])
    big = _enlarged_proposals(issue, {p.id: ip.current_version(p) for p, _c in proposal_rows})
    _preload_translations(issue)
    # Background figures: the chart cards of the facts, in a fixed number of queries.
    from app import background_figures
    chart_views = background_figures.chart_cards(visible, i18n.current())
    # The enlarged facts column (add form, card actions) overrides the
    # discussion's fact context: same facts, plus the edit state.
    discussion.update(_fact_box(issue, visible))
    # Representativeness 1d: who voted, frozen at the end of the voting phase (one query).
    stats = participants.stats_for(issue.id)
    participation = participants.stats_view(stats, i18n.current()) if stats is not None else None
    final = ip.final_proposal(issue)
    voting_right = issues.voting_right(current_user, issue)
    can_add_fact = _can_add_fact(issue)
    can_propose = ip.can_propose(issue, current_user)
    can_make_final = ip.can_make_final(issue, current_user)
    following = lifecycle.is_following(issue, current_user)
    # Step 4 (D): the block under the phase bar and the support bars, for a brand with PHASE_GUIDE.
    guide = phase_guide.guide(issue, current_user, fact=can_add_fact, talk=_can_talk(issue), propose=can_propose,
                              final=can_make_final, following=following, voting_right=voting_right)
    return render_template('issues/show.html', issue=issue, has_discussion=bool(discussion),
                           phase_guide=guide, support_bars=phase_guide.support_bars(issue, proposal_rows),
                           participation=participation,
                           vote_tallies=_vote_tallies([p for p, _c in proposal_rows] + ([final] if final else [])),
                           big_facts=_enlarged_facts(visible),
                           top_facts=top, facts_shown=FACTS_SHOWN, fact_total=len(visible),
                           remaining=issues.remaining(issue), voting_right=voting_right,
                           proposal_rows=proposal_rows, proposals_shown=COCKPIT_PROPOSALS,
                           reaction_counts=reaction_counts, new_discussion=new_discussion, big=big,
                           proposal_total=ip.regular_query(issue).count(),
                           final=final, can_make_final=can_make_final,
                           can_propose=can_propose,
                           # P7: "Fasen beheren" in de cockpit alleen voor de initiatiefnemer.
                           can_step=lifecycle.can_step(issue, current_user) and lifecycle.is_initiator(issue, current_user),
                           next_phase=lifecycle.next_phase(issue),
                           # Events step 1j (K19): no phase buttons for an issue of an event.
                           can_reopen=(lifecycle.can_reopen(issue, current_user) and lifecycle.is_initiator(issue, current_user)
                                       and not lifecycle.in_event(issue)),
                           can_add_followup=lifecycle.can_add_followup(issue, current_user),
                           following=following,
                           can_add_fact=can_add_fact, open_now=issues.is_open_now(issue),
                           # Step 1o5 (T13): the state of the event, small after the maker under the title.
                           cockpit_state=events.cockpit_state(issue),
                           return_to=issue.id, chart_views=chart_views, new_previous=new_previous,
                           my_reported_proposal_ids=my_reported_proposal_ids, issue_reported=issue_reported,
                           **_chart_request_context(issue), **discussion)


@issues_bp.route('/vraagstuk/<int:issue_id>/feiten')
def facts(issue_id):
    """Page consolidation step 4: the separate facts list is gone; the
    enlarged facts column in the cockpit is the one view (add, dispute, edit,
    delete, report, filter and sort). Old links, bookmarks and notifications
    land there: ?richting= becomes the column's ?filter=, ?sorteer= stays,
    ?n= is dropped. The #post-<id> anchor of a browser stays on the redirect."""
    issue = _issue_or_404(issue_id)
    args = {'vergroot': 'feiten'}
    direction = request.args.get('richting')
    if direction in FACT_DIRECTIONS:
        args['filter'] = direction
    order = request.args.get('sorteer')
    if order in fact_signals.ORDERS:
        args['sorteer'] = order
    return redirect(url_for('issues.show', issue_id=issue.id, **args, _anchor='panel-facts'))


# ── Stap 4: voorstellen onder een vraagstuk ──────────────────────────────

@issues_bp.route('/vraagstuk/<int:issue_id>/cijfer/<int:post_id>')
def chart_page(issue_id, post_id):
    """Background figures (step 1f, docs/design/achtergrondcijfers-uitgeklapt.html):
    one chart enlarged. Readable by visitors and on closed or archived issues,
    like the issue page. ?weergave=grafiek|tabel, ?periode=5|10|alles,
    ?verberg=<keys>, ?zet=<one change> (the buttons; without JavaScript the
    page redirects to the plain URL), ?fragment=1 (only the block with the
    controls, the chart or table and the source line, for static/js/chart_page.js).
    A fixed number of queries however many proposals are linked."""
    from flask_babel import format_date
    from app import background_figures as bf
    from app.models import ChartSelectionRun, IssueProposalFact
    from app.sources import eurostat
    issue = _issue_or_404(issue_id)
    fact = db.session.get(Post, post_id)
    if (fact is None or issue.thread_id is None or fact.thread_id != issue.thread_id or not fact.is_fact
            or fact.fact_type != 'cijfer' or conduct.is_removed_for(fact, current_user)):
        abort(404)
    found = bf.charts_for([fact]).get(fact.id)
    if found is None:
        abort(404)
    chart, snapshot = found
    state = bf.page_state(request.args, chart, snapshot)
    url = url_for('issues.chart_page', issue_id=issue.id, post_id=fact.id, **state.params())
    fragment = request.args.get('fragment') == '1'
    if state.change is not None and not fragment:
        return redirect(url)
    lang = i18n.current()
    content_i18n.preload([fact], 'fact_title', 'body')
    content_i18n.preload([chart], 'average_name')
    label_fields = content_i18n.label_fields(snapshot)   # step 3c: selection and flags (Eurostat)
    content_i18n.preload([snapshot], 'definition', 'unit', *label_fields)
    view = bf.page_view(chart, snapshot, state, lang)
    eurostat_chart = chart.source == 'eurostat'
    updated = eurostat.last_update(snapshot.metadata_raw) if eurostat_chart else None
    names, average = bf.display_names(chart, snapshot, lang)
    countries = [k for k in state.keys if k != chart.average_key]
    shown = [k for k in countries if k not in state.hidden]
    ctx = dict(issue=issue, fact=fact, chart=chart, snapshot=snapshot, state=state, view=view, url=url,
               names=names, average=average, countries=countries, shown=shown,
               countries_text=_list_text([names.get(k, k) for k in shown], lang),
               citation=snapshot.citation or bf.short_citation(snapshot),
               fetched=format_date(snapshot.fetched_at, 'medium') if snapshot.fetched_at else '',
               frozen=format_date(snapshot.frozen_at, 'medium') if snapshot.frozen_at else '',
               chosen=format_date(fact.created_at, 'medium') if fact.created_at else '',
               source_name=bf.source_name(chart), eurostat_chart=eurostat_chart, code=chart.slug,
               updated=format_date(updated, 'medium') if updated else '',
               flag_text={f: content_i18n.display(snapshot, f'label:flag:{f}', lang) for f in view.flags},
               has_selection='label:selection' in label_fields,
               base_url=url_for('issues.chart_page', issue_id=issue.id, post_id=fact.id))
    if fragment:
        return render_template('issues/_chart_block.html', **ctx)
    # Linked to: every proposal linked now (by the AI or a member), not hidden.
    linked = [row.proposal for row in IssueProposalFact.query.filter_by(fact_post_id=fact.id)
              .options(joinedload(IssueProposalFact.proposal)).order_by(IssueProposalFact.id)
              if row.proposal is not None and row.proposal.hidden_at is None]
    linkable = []
    if current_user.is_authenticated:
        linked_ids = {p.id for p in linked}
        linkable = [p for p in ip.regular_query(issue).order_by(IssueProposal.id)
                    if p.id not in linked_ids and ip.can_link(p, current_user)]
    content_i18n.preload(linked + linkable, 'statement')
    from app import facts as fact_signals_mod
    # Step 1t (B8): a chart chosen on request: who asked, when, and the question.
    request_run = db.session.get(ChartSelectionRun, chart.request_run_id) if chart.request_run_id else None
    if request_run is not None and request_run.question:
        content_i18n.preload([request_run], 'question')
    return render_template('issues/chart.html', linked=linked, linkable=linkable, request_run=request_run,
                           requested_on=format_date(chart.created_at, 'long') if chart.created_at else '',
                           asked_now=request.args.get('gezocht') == '1', **_chart_request_context(issue),
                           fact_my_disputed=fact_signals_mod.my_disputed([fact.id], current_user),
                           my_reported_ids=_reported_fact_ids([fact.id]), **ctx)


def _list_text(items, lang):
    """Names joined in the reader's language ("Poland, France and Germany")."""
    from babel.lists import format_list
    return format_list(items, locale=lang) if items else ''


def _issue_or_404(issue_id):
    issue = db.session.get(Issue, issue_id)
    if issue is None:
        abort(404)
    from app import events
    events.check_view(issue, current_user)  # events step 1d (K2b)
    return issue


def _proposal_or_404(issue, proposal_id):
    proposal = db.session.get(IssueProposal, proposal_id)
    if proposal is None or proposal.issue_id != issue.id:
        abort(404)
    # Delete rights step 3: a hidden proposal is not public. Whoever may hide
    # it (moderator of the issue, senior moderator, admin) still sees it.
    if proposal.is_hidden and not issues.can_hide_proposal(current_user, proposal):
        abort(404)
    return proposal


def _reported_fact_ids(fact_ids):
    """Welke van deze feiten (posts) de huidige gebruiker open heeft gemeld."""
    from app.models import PostReport
    fact_ids = list(fact_ids)
    if not current_user.is_authenticated or not fact_ids:
        return set()
    return {r.post_id for r in PostReport.query.filter(
        PostReport.reporter_id == current_user.id,
        PostReport.post_id.in_(fact_ids), PostReport.decision.is_(None))}


def _reported_proposal_ids(proposal_ids):
    """Welke van deze voorstellen de huidige gebruiker open heeft gemeld."""
    from app.models import ProposalReport
    proposal_ids = list(proposal_ids)
    if not current_user.is_authenticated or not proposal_ids:
        return set()
    return {r.proposal_id for r in ProposalReport.query.filter(
        ProposalReport.reporter_id == current_user.id,
        ProposalReport.proposal_id.in_(proposal_ids), ProposalReport.decision.is_(None))}


def _reported_issue(issue):
    """Step 1r (E4): has this viewer an open report on this issue (one query, none when logged out)?"""
    from app.models import IssueReport
    if not current_user.is_authenticated or issue.created_by_id == current_user.id:
        return False
    return IssueReport.query.filter_by(issue_id=issue.id, reporter_id=current_user.id,
                                       decision=None).first() is not None


@issues_bp.route('/vraagstuk/<int:issue_id>/melden', methods=['POST'])
@login_required
@limiter.limit("10 per hour", key_func=lambda: f"issue-report-user-{current_user.get_id()}")
def report_issue(issue_id):
    """Step 1r (E4): report an issue to a moderator, with a reason, the same as
    a proposal: not your own issue, one open report per person. The report
    (IssueReport, no source) is in /moderator, on the manage page of its event
    and in the bell of the organiser of a non-public event."""
    from app.models import IssueReport
    _require_csrf()
    issue = _issue_or_404(issue_id)
    if issue.created_by_id == current_user.id:
        abort(403)
    nxt = safe_next(request.form.get('next'), url_for('issues.show', issue_id=issue.id))
    reason = (request.form.get('reason') or '').strip()
    if not reason:
        flash(gettext('Give a reason for your report.'), 'error')
        return redirect(nxt)
    already = IssueReport.query.filter_by(issue_id=issue.id, reporter_id=current_user.id, decision=None).first()
    if already is None:
        db.session.add(IssueReport(issue_id=issue.id, reporter_id=current_user.id, reason=reason[:1000]))
        from app import event_manage
        event_manage.notify_organiser(issue, actor_id=current_user.id, author_id=issue.created_by_id)
        db.session.commit()
        # TRANSLATORS: small message after reporting a contribution, fact, proposal or issue (step 1r: one text everywhere).
        flash(gettext('Thanks. A moderator will look at it and remove it if needed.'), 'success')
    return redirect(nxt)


@issues_bp.route('/vraagstuk/<int:issue_id>/voorstel/<int:proposal_id>/melden', methods=['POST'])
@login_required
@limiter.limit("10 per hour", key_func=lambda: f"issue-report-user-{current_user.get_id()}")
def report_proposal(issue_id, proposal_id):
    """Meld een voorstel aan een moderator, met een verplichte reden.
    Niet op een eigen voorstel, één open melding per persoon."""
    from app.models import ProposalReport
    _require_csrf()
    issue = _issue_or_404(issue_id)
    proposal = _proposal_or_404(issue, proposal_id)
    if proposal.created_by_id == current_user.id:
        abort(403)
    nxt = safe_next(request.form.get('next'), url_for('issues.show', issue_id=issue.id))
    reason = (request.form.get('reason') or '').strip()
    if not reason:
        flash(gettext('Give a reason for your report.'), 'error')
        return redirect(nxt)
    already = ProposalReport.query.filter_by(proposal_id=proposal.id, reporter_id=current_user.id, decision=None).first()
    if already is None:
        db.session.add(ProposalReport(proposal_id=proposal.id, reporter_id=current_user.id, reason=reason[:500]))
        from app import event_manage   # step 1q2: the organiser of a non-public event
        event_manage.notify_organiser(issue, actor_id=current_user.id, author_id=proposal.created_by_id)
        db.session.commit()
        # TRANSLATORS: small message after reporting a contribution, fact, proposal or issue (step 1r: one text everywhere).
        flash(gettext('Thanks. A moderator will look at it and remove it if needed.'), 'success')
    return redirect(nxt)


@issues_bp.route('/vraagstuk/<int:issue_id>/voorstellen')
def proposals(issue_id):
    """Page consolidation step 1: the separate proposals list is gone; the
    enlarged proposals column in the cockpit is the one view (all proposals,
    filter and sort from more than ip.FILTER_MIN). Old links and bookmarks land
    there, with their ?filter= and ?sorteer=."""
    issue = _issue_or_404(issue_id)
    keep = {key: request.args.get(key) for key in ('filter', 'sorteer') if request.args.get(key)}
    return redirect(url_for('issues.show', issue_id=issue.id, vergroot='voorstellen', **keep,
                            _anchor='panel-proposals'))


@issues_bp.route('/vraagstuk/<int:issue_id>/voorstellen/nieuw', methods=['GET', 'POST'])
@login_required
@limiter.limit("10 per hour", methods=["POST"], key_func=lambda: f"issue-proposal-user-{current_user.get_id()}")
def proposal_new(issue_id):
    issue = _issue_or_404(issue_id)
    if not current_user.can_contribute():
        return _rules_first_redirect()
    form_key = f'voorstel-nieuw-{issue.id}'
    if request.method == 'POST':
        _require_csrf()
        if not ip.can_propose(issue, current_user):
            abort(403)
        statement, explanation, errors = ip.parse_form(request.form)
        # Stap 5: optioneel al feiten koppelen, en eventueel een nieuw feit (zelfde regel als elders).
        fact_ids = request.form.getlist('fact_ids', type=int)
        new_fact = None
        if any((request.form.get(k) or '').strip() for k in ('fact_text', 'fact_source')):
            if not _can_add_fact(issue):
                abort(403)
            new_fact, fact_errors = _fact_form('fact_')
            if fact_errors:
                errors['fact'] = fact_errors
        if errors:
            keep = ('statement', 'explanation', 'fact_title', 'fact_text', 'fact_direction', 'fact_source', 'fact_type')
            data = {k: request.form.get(k, '') for k in keep}
            data['fact_ids'] = fact_ids
            _stash_form_state(form_key, errors, data)
            return redirect(url_for('issues.proposal_new', issue_id=issue.id), code=303)
        proposal = ip.create(issue, current_user, statement, explanation, lang=i18n.current())
        db.session.flush()
        ip.link_ids(proposal, fact_ids, current_user)
        fact = _new_fact(issue.thread, new_fact) if new_fact is not None else None
        if fact is not None:
            ip.link(proposal, fact, current_user)
        db.session.commit()
        from app import quality
        if fact is not None:
            quality.schedule_judgement(fact.id)
        quality.schedule_item_judgement('proposal', proposal.id)  # step 1q (E)
        return redirect(url_for('issues.proposal', issue_id=issue.id, proposal_id=proposal.id))
    if not ip.can_propose(issue, current_user):
        # Step 1o6 (T13): no page and no message when proposing is not possible now.
        return redirect(url_for('issues.show', issue_id=issue.id), code=303)
    errors, data = _pop_form_state(form_key)
    _preload_facts(issue)  # the facts to link, in the reader's language
    return render_template('issues/proposal_new.html', issue=issue, errors=errors, form_data=data,
                           can_propose=ip.can_propose(issue, current_user),
                           issue_facts=ip.visible_issue_facts(issue, current_user),
                           can_add_fact=_can_add_fact(issue), open_now=issues.is_open_now(issue),
                           fact_marks=fact_signals.marked_ids(f.id for f in ip.visible_issue_facts(issue, current_user)))


@issues_bp.route('/vraagstuk/<int:issue_id>/voorstel/<int:proposal_id>')
def proposal(issue_id, proposal_id):
    """The proposal screen (docs/design/voorstel.html), in the same three-column
    frame as the issue page: facts on the left, the proposal with its earlier
    versions collapsed above the current one and the reactions grouped per
    version in the middle, the issue's proposals with their reaction counts on
    the right."""
    notifications.mark_read_for_proposal(current_user, proposal_id)   # step M1, before anything is loaded
    issue = _issue_or_404(issue_id)
    proposal = _proposal_or_404(issue, proposal_id)
    # Discussie stap 3: eerst het openen onthouden, zodat dit voorstel in de
    # eigen kolom rechts grijs staat. Before anything else is loaded: the
    # commit expires every loaded object, and reloading the rail's proposals
    # and their versions one by one cost two queries per proposal (N+1).
    ask_participant, participant_saved = _participant_flags(proposal)
    if current_user.is_authenticated:
        ip.mark_read(proposal, current_user)
        if ask_participant:
            participants.mark_asked(current_user)   # shown now: it does not come back
        db.session.commit()
    count = ip.support_counts([proposal.id]).get(proposal.id, 0)
    supported = proposal.id in ip.my_supports([proposal.id], current_user)
    # The facts column's own form state first (add or edit a fact).
    fact_state = _fact_state(issue)
    # Eén formulierstaat per detailpagina: errors['revise'] of errors['fact'].
    errors, data = _pop_form_state(f'voorstel-{proposal.id}')
    links = ip.linked(proposal, current_user)
    linked_ids = {fact.id for _link, fact in links}
    issue_facts = ip.visible_issue_facts(issue, current_user)
    issue_fact_ids = [f.id for f in issue_facts]
    fact_box = _fact_box(issue, issue_facts, fact_state)
    # The rail: the same proposals as the cockpit (voting list first), with
    # the summary proposal on top when there is one.
    rail_proposals = ip.listing(issue, order='stemlijst')
    final = ip.final_proposal(issue)
    if final is not None:
        rail_proposals.insert(0, (final, ip.support_counts([final.id]).get(final.id, 0)))
    reaction_counts, new_discussion = _reaction_stats([p for p, _c in rail_proposals])
    rail_versions = {p.id: ip.current_version(p) for p, _c in rail_proposals}
    vote_tallies = _vote_tallies([p for p, _c in rail_proposals] + [proposal])
    _preload_translations(issue, proposal)  # after the last commit (a commit empties the cache)
    from app import background_figures
    chart_views = background_figures.chart_cards(issue_facts, i18n.current())
    # PROPOSAL_DIALOGUE: the discussion of this proposal, per version, with the
    # code of the discussion of the issue (forum._thread_context).
    discussion, versions = {}, None
    if dialogue_on() and issue.thread is not None:
        version_rows = ip.versions(proposal)
        discussion = _thread_context(issue.thread, proposal=proposal,
                                     version_numbers=[v.number for v in version_rows] or [1])
        by_number = {row['number']: row for row in discussion['proposal_versions']}
        versions = [{'version': v, 'discussion': by_number[v.number]} for v in version_rows]
        discussion['my_reported_ids'] = discussion['my_reported_ids'] | _reported_fact_ids(issue_fact_ids)
    else:
        discussion['my_reported_ids'] = _reported_fact_ids(issue_fact_ids)
    discussion.update(fact_box)
    for key in ('auto_translate', 'fact_marks'):   # the page passes its own
        discussion.pop(key, None)
    # Step 3b (E): without voting no number of supporters.
    return render_template('issues/proposal.html', issue=issue, proposal=proposal, dialogue=versions is not None,
                           count=count if issue.has_voting else None,
                           chart_views=chart_views,
                           auto_translate=_auto_translate(),
                           supported=supported, can_support=ip.can_support(proposal, current_user, count, supported),
                           can_revise=ip.can_revise(proposal, current_user), errors=errors, form_data=data,
                           can_withdraw=_can_withdraw(proposal),
                           withdraw_until_vote=issues.voting_ends_withdrawing(proposal),
                           links=links, can_link=ip.can_link(proposal, current_user),
                           can_unlink=lambda row: ip.can_unlink(row, current_user),
                           candidates=[f for f in issue_facts if f.id not in linked_ids],
                           can_add_fact=_can_add_fact(issue),
                           vote=_vote_context(proposal, count, ask_participant, participant_saved, vote_tallies),
                           vote_tallies=vote_tallies,
                           versions=versions if versions is not None else _versions_with_reactions(proposal),
                           current_version=ip.current_version(proposal),
                           can_react=_can_react(issue), remaining=issues.remaining(issue),
                           rail_facts=fact_signals.listing(issue_facts, order='kwaliteit'),
                           rail_proposals=rail_proposals, rail_shown=RAIL_SHOWN,
                           rail_versions=rail_versions, big=_enlarged_proposals(issue, rail_versions),
                           big_facts=_enlarged_facts(issue_facts),
                           can_propose=ip.can_propose(issue, current_user),
                           reaction_counts=reaction_counts, new_discussion=new_discussion,
                           fact_marks=fact_signals.marked_ids(issue_fact_ids), **discussion)


def _versions_with_reactions(proposal):
    """[{'version', 'reactions'}] oldest first: each version with the visible
    reactions made on it. A reaction without a version number (from before
    versions were recorded) goes with the current version."""
    rows = ip.versions(proposal)
    by_number = {v.number: [] for v in rows}
    newest = rows[-1].number if rows else 1
    for post in _visible_reactions(proposal):
        by_number.setdefault(post.proposal_version if post.proposal_version in by_number else newest, []).append(post)
    return [{'version': v, 'reactions': by_number.get(v.number, [])} for v in rows]


def _visible_to_reader(posts):
    """De berichten die deze lezer ziet (verplaatst of verborgen is weg, zoals in de discussie)."""
    cases = conduct.cases_for([p.id for p in posts])
    return [p for p in posts if p.id not in cases or not conduct.removed_for(p, cases[p.id], current_user)]


def _visible_reactions(proposal):
    """Polijstronde P5: de reacties bij dit voorstel die deze lezer ziet."""
    return _visible_to_reader(ip.reactions(proposal))


def _reaction_stats(proposals):
    """({proposal_id: n}, {proposal_id: nieuw}) in één ronde over de reacties
    die deze lezer ziet, over alle versies (dezelfde telling als op de
    voorstelpagina). Nieuw (discussie stap 3): een zichtbare reactie van na
    het laatste openen van het voorstel door deze lezer, of nooit geopend en er
    is minstens één reactie. Een anonieme bezoeker: nooit nieuw."""
    ids = [p.id for p in proposals]
    counts, latest = dict.fromkeys(ids, 0), {}
    if ids:
        for post in _visible_to_reader(ip.reactions_for(ids)):
            pid = post.issue_proposal_id
            counts[pid] += 1
            if post.created_at is not None and (pid not in latest or post.created_at > latest[pid]):
                latest[pid] = post.created_at
    new = dict.fromkeys(ids, False)
    if current_user.is_authenticated:
        seen = ip.last_seen(ids, current_user)
        for pid in ids:
            if counts[pid]:
                new[pid] = pid not in seen or (pid in latest and latest[pid] > seen[pid])
    return counts, new


def _can_react(issue):
    return (current_user.is_authenticated and current_user.can_contribute() and issue.thread is not None
            and not issue.thread.is_closed and issues.is_open_now(issue))


# Representativeness 1c: session flags of the card after the first vote.
# PP_ASK: the proposal id the card is due on; PP_SAVED: the path of the page
# that shows the thank-you line once (set by profile.over_mij).
PP_ASK = 'pp_ask'
PP_SAVED = 'pp_saved'


def _participant_flags(proposal):
    """(ask, saved) for this page, each at most once. No query: only the
    session (and the switch)."""
    if not participants.enabled() or not current_user.is_authenticated:
        return False, False
    ask = session.get(PP_ASK) == proposal.id
    if ask:
        session.pop(PP_ASK, None)
    saved = session.get(PP_SAVED) == request.path
    if saved:
        session.pop(PP_SAVED, None)
    return ask, saved


def _vote_tallies(proposals):
    """The vote counts of the proposals on a page whose voting is over, in one
    query (issue_proposals.tallies); None while nothing is over (no query)."""
    ids = {p.id for p in proposals if ip.voting_over(p)}
    return ip.tallies(ids) if ids else None


def _vote_context(proposal, count, ask_participant=False, participant_saved=False, tallies=None):
    """Alles voor de stemming op het detail (stap 6). Representativeness 1c:
    the questions of the card after the first vote (ask_participant) or the
    thank-you line after saving them (participant_saved)."""
    from app import status
    show = ip.show_tally(proposal, count)
    can_vote = ip.can_vote(proposal, current_user, count)
    over = ip.voting_over(proposal)
    # After voting the page's counts (one query for all its proposals), else this proposal's own.
    counts = (tallies or {}).get(proposal.id) or ip.tally(proposal)
    return {# Representativeness 1d: the line "n participants in this issue · Who voted"
            # under the result (one query; not for the summary proposal).
            'participation': (participants.stats_for(proposal.issue_id)
                              if over and not proposal.is_final else None),
            'ask_participant': (participants.form_context(current_user, i18n.current())
                                if ask_participant and can_vote else None),
            'participant_saved': participant_saved,
            'open': ip.voting_open(proposal, count), 'over': over,
            'on_list': ip.on_list(proposal, count), 'can_vote': can_vote,
            'mine': ip.my_vote(proposal, current_user), 'show': show,
            'result': ip.result(proposal, counts) if show else None,
            'voters': sum(counts.values()),
            'final_end': ip.final_voting_end(proposal) if proposal.is_final else None,
            'voter_min': status.get_thresholds()['voter_min']}


@issues_bp.route('/vraagstuk/<int:issue_id>/voorstel/<int:proposal_id>/steunen', methods=['POST'])
@login_required
@limiter.limit("60 per minute", key_func=lambda: f"issue-support-user-{current_user.get_id()}")
def proposal_support(issue_id, proposal_id):
    issue = _issue_or_404(issue_id)
    proposal = _proposal_or_404(issue, proposal_id)
    _require_csrf()
    back = safe_next(request.form.get('next'),
                     url_for('issues.proposal', issue_id=issue.id, proposal_id=proposal.id))
    count = ip.support_counts([proposal.id]).get(proposal.id, 0)
    if proposal.id in ip.my_supports([proposal.id], current_user):
        flash(gettext('You already support this proposal.'), 'info')
        return redirect(back)
    if not ip.can_support(proposal, current_user, count):
        abort(403)
    ip.support(proposal, current_user)
    db.session.commit()
    return redirect(back)


@issues_bp.route('/vraagstuk/<int:issue_id>/voorstel/<int:proposal_id>/bijstellen', methods=['POST'])
@login_required
def proposal_revise(issue_id, proposal_id):
    issue = _issue_or_404(issue_id)
    proposal = _proposal_or_404(issue, proposal_id)
    _require_csrf()
    if not ip.can_revise(proposal, current_user):
        abort(403)
    statement, explanation, errors = ip.parse_form(request.form)
    if not errors and statement == proposal.statement and explanation == proposal.explanation:
        errors['unchanged'] = True
    detail = url_for('issues.proposal', issue_id=issue.id, proposal_id=proposal.id)
    if errors:
        _stash_form_state(f'voorstel-{proposal.id}', {'revise': errors},
                          {'revise': {'statement': request.form.get('statement', ''),
                                      'explanation': request.form.get('explanation', '')}})
        return redirect(detail + '#bijstellen', code=303)
    ip.revise(proposal, statement, explanation)
    notifications.notify_new_version(proposal, current_user.id)   # PROPOSAL_DIALOGUE (step 2); nothing when off
    db.session.commit()
    from app import quality
    quality.schedule_item_judgement('proposal', proposal.id)  # step 1q (E): the new version
    return redirect(detail)


# ── Stap 5: feiten koppelen aan een voorstel ─────────────────────────────

def _can_talk(issue):
    """May the reader write in the discussion of the issue now (the rule of forum/_discussion.html)?"""
    from app.routes.forum import _contrib_open
    return (current_user.is_authenticated and current_user.can_contribute() and issue.thread is not None
            and not issue.thread.is_closed and bool(_contrib_open(issue)))


def _can_add_fact(issue):
    """Een nieuw feit toevoegen volgt de bestaande feitregel (de feitenfase)."""
    return (current_user.is_authenticated and current_user.can_contribute() and issue.thread is not None
            and _fact_phase_open(issue.thread))


def _basis_url(issue, proposal):
    return url_for('issues.proposal', issue_id=issue.id, proposal_id=proposal.id) + '#basis'


@issues_bp.route('/vraagstuk/<int:issue_id>/voorstel/<int:proposal_id>/koppelen', methods=['POST'])
@issues_bp.route('/vraagstuk/<int:issue_id>/koppelen', methods=['POST'], defaults={'proposal_id': None})
@login_required
@limiter.limit("60 per minute", key_func=lambda: f"issue-link-user-{current_user.get_id()}")
def proposal_link(issue_id, proposal_id):
    """Link facts to a proposal. Background figures (step 1f): the chart page
    picks the proposal in a list (proposal_id in the form, the second URL)
    and comes back to itself (next)."""
    issue = _issue_or_404(issue_id)
    if proposal_id is None:
        proposal_id = request.form.get('proposal_id', type=int)
        if proposal_id is None:
            abort(400)
    proposal = _proposal_or_404(issue, proposal_id)
    _require_csrf()
    if not ip.can_link(proposal, current_user):
        abort(403)
    if not ip.link_ids(proposal, request.form.getlist('fact_ids', type=int), current_user):
        flash(gettext('Choose at least one fact that is not linked yet.'), 'error')
    db.session.commit()
    return redirect(safe_next(request.form.get('next'), _basis_url(issue, proposal)))


@issues_bp.route('/vraagstuk/<int:issue_id>/voorstel/<int:proposal_id>/feit', methods=['POST'])
@login_required
@limiter.limit("5 per minute", key_func=lambda: f"forum-fact-user-{current_user.get_id()}")
def proposal_new_fact(issue_id, proposal_id):
    """Een nieuw feit in de gedeelde lijst van het vraagstuk, meteen gekoppeld."""
    issue = _issue_or_404(issue_id)
    proposal = _proposal_or_404(issue, proposal_id)
    _require_csrf()
    if not ip.can_link(proposal, current_user) or not _can_add_fact(issue):
        abort(403)
    data, errors = _fact_form()
    if errors:
        _stash_form_state(f'voorstel-{proposal.id}', {'fact': errors}, {'fact': data})
        return redirect(_basis_url(issue, proposal), code=303)
    fact = _new_fact(issue.thread, data)
    ip.link(proposal, fact, current_user)
    db.session.commit()
    from app import quality
    quality.schedule_judgement(fact.id)
    return redirect(_basis_url(issue, proposal))


@issues_bp.route('/vraagstuk/<int:issue_id>/voorstel/<int:proposal_id>/ontkoppelen/<int:link_id>',
                 methods=['POST'])
@login_required
def proposal_unlink(issue_id, proposal_id, link_id):
    from app.models import IssueProposalFact
    issue = _issue_or_404(issue_id)
    proposal = _proposal_or_404(issue, proposal_id)
    _require_csrf()
    row = db.session.get(IssueProposalFact, link_id)
    if row is None or row.proposal_id != proposal.id:
        abort(404)
    if not ip.can_unlink(row, current_user):
        abort(403)
    ip.unlink(row)
    db.session.commit()
    return redirect(_basis_url(issue, proposal))


# ── Stap 6: stemmen en het samenvattende voorstel ──────────────────────────────

@issues_bp.route('/vraagstuk/<int:issue_id>/voorstel/<int:proposal_id>/stemmen', methods=['POST'])
@login_required
@limiter.limit("60 per minute", key_func=lambda: f"issue-vote-user-{current_user.get_id()}")
def proposal_vote(issue_id, proposal_id):
    from app.models import VOTE_CHOICES
    issue = _issue_or_404(issue_id)
    proposal = _proposal_or_404(issue, proposal_id)
    _require_csrf()
    if not ip.can_vote(proposal, current_user):
        abort(403)
    choice = request.form.get('choice')
    if choice not in VOTE_CHOICES:
        abort(400)
    # Representativeness 1c: the card with the voluntary questions, once,
    # right after the first vote (K1, K2). Only a flag in the own session
    # here; the proposal page shows the card and marks it as asked.
    ask = (participants.enabled() and ip.my_vote(proposal, current_user) is None
           and participants.should_ask(current_user))
    ip.cast_vote(proposal, current_user, choice)
    db.session.commit()
    if ask:
        session[PP_ASK] = proposal.id
    return redirect(url_for('issues.proposal', issue_id=issue.id, proposal_id=proposal.id) + '#stemming')


@issues_bp.route('/vraagstuk/<int:issue_id>/samenvattend-voorstel', methods=['GET', 'POST'])
@login_required
def final_new(issue_id):
    """De initiatiefnemer doet in de fase samenvatten (P6) het samenvattende voorstel, op basis
    van alle voorstellen en de discussie, en kan daarbij de vraag en de
    toelichting van het vraagstuk aanpassen."""
    issue = _issue_or_404(issue_id)
    if not ip.can_make_final(issue, current_user):
        abort(403)
    form_key = f'ultiem-{issue.id}'
    if request.method == 'POST':
        _require_csrf()
        statement, explanation, errors = ip.parse_form(request.form)
        title = ' '.join((request.form.get('title') or '').split())
        intro = (request.form.get('intro') or '').strip()
        if not title or len(title) > issues.TITLE_MAX:
            errors['title'] = True
        if errors:
            _stash_form_state(form_key, errors, {k: request.form.get(k, '')
                                                 for k in ('statement', 'explanation', 'title', 'intro')})
            return redirect(url_for('issues.final_new', issue_id=issue.id), code=303)
        edited_issue = title != issue.title or (bool(intro) and intro != (issue.intro or ''))
        proposal = ip.create_final(issue, current_user, statement, explanation, lang=i18n.current(),
                                   title=title if title != issue.title else None,
                                   intro=intro if intro != (issue.intro or '') else None)
        db.session.flush()
        lifecycle.summary_made(issue, proposal)  # P6: de fase loopt tot het einde van de stemming
        db.session.commit()
        # Step 1q (E): the summary proposal, and the issue when its question or introduction changed.
        from app import quality
        quality.schedule_item_judgement('proposal', proposal.id)
        if edited_issue:
            quality.schedule_item_judgement('issue', issue.id)
        return redirect(url_for('issues.proposal', issue_id=issue.id, proposal_id=proposal.id))
    errors, data = _pop_form_state(form_key)
    rows = ip.listing(issue, order='stemlijst')
    return render_template('issues/final_new.html', issue=issue, errors=errors,
                           form_data=data or {'title': issue.title, 'intro': issue.intro or ''}, rows=rows)


# ── Polijstronde P3: een vraagstuk volgen ────────────────────────────────

@issues_bp.route('/vraagstuk/<int:issue_id>/volgen', methods=['POST'])
@login_required
@limiter.limit("30 per minute", key_func=lambda: f"issue-follow-user-{current_user.get_id()}")
def follow(issue_id):
    """Volgen aan of uit; volgers krijgen de meldingen in de dagelijkse
    samenvatting. Met X-Requested-With JSON, anders terug naar de cockpit."""
    issue = _issue_or_404(issue_id)
    _require_csrf()
    following = lifecycle.toggle_follow(issue, current_user)
    db.session.commit()
    if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        return jsonify({'following': following})
    return redirect(url_for('issues.show', issue_id=issue.id))


# ── Stap 7: de levenscyclus met de hand ──────────────────────────────────

@issues_bp.route('/vraagstuk/<int:issue_id>/volgende-fase', methods=['POST'])
@login_required
def next_phase(issue_id):
    """De initiatiefnemer of een moderator zet het vraagstuk een fase verder:
    bij een event de gewone weg, bij online om een fase vroeg af te sluiten."""
    issue = _issue_or_404(issue_id)
    _require_csrf()
    if not lifecycle.can_step(issue, current_user):
        abort(403)
    lifecycle.step_forward(issue)
    db.session.commit()
    return redirect(safe_next(request.form.get('next'), url_for('issues.show', issue_id=issue.id)))


@issues_bp.route('/vraagstuk/<int:issue_id>/vervolg', methods=['POST'])
@login_required
def followup(issue_id):
    """Add a dated update to the follow-up timeline (the earlier ones stay)."""
    issue = _issue_or_404(issue_id)
    _require_csrf()
    if not lifecycle.can_add_followup(issue, current_user):
        abort(403)
    text = (request.form.get('followup_text') or '').strip()
    if not text:
        return redirect(url_for('issues.show', issue_id=issue.id) + '#vervolg', code=303)
    if len(text) > FOLLOWUP_MAX:
        flash(gettext('The text can be at most %(n)s characters.', n=FOLLOWUP_MAX), 'error')
        return redirect(url_for('issues.show', issue_id=issue.id) + '#vervolg', code=303)
    lifecycle.add_followup(issue, text, current_user, lang=i18n.current())
    db.session.commit()
    return redirect(url_for('issues.show', issue_id=issue.id) + '#vervolg')


@issues_bp.route('/vraagstuk/<int:issue_id>/vervolg/<int:update_id>/bewerken', methods=['POST'])
@login_required
def followup_edit(issue_id, update_id):
    """Edit the newest update (only that one; older ones stay as they were)."""
    issue = _issue_or_404(issue_id)
    _require_csrf()
    update = IssueFollowup.query.get_or_404(update_id)
    if update.issue_id != issue.id or not lifecycle.can_manage_followup(update, current_user):
        abort(403)
    text = (request.form.get('followup_text') or '').strip()
    if not text:
        return redirect(url_for('issues.show', issue_id=issue.id) + '#vervolg', code=303)
    if len(text) > FOLLOWUP_MAX:
        flash(gettext('The text can be at most %(n)s characters.', n=FOLLOWUP_MAX), 'error')
        return redirect(url_for('issues.show', issue_id=issue.id) + '#vervolg', code=303)
    lifecycle.edit_followup(update, text)
    db.session.commit()
    return redirect(url_for('issues.show', issue_id=issue.id) + '#vervolg')


@issues_bp.route('/vraagstuk/<int:issue_id>/vervolg/<int:update_id>/verwijderen', methods=['POST'])
@login_required
def followup_delete(issue_id, update_id):
    """Delete the newest update (only that one)."""
    issue = _issue_or_404(issue_id)
    _require_csrf()
    update = IssueFollowup.query.get_or_404(update_id)
    if update.issue_id != issue.id or not lifecycle.can_manage_followup(update, current_user):
        abort(403)
    lifecycle.delete_followup(update)
    db.session.commit()
    return redirect(url_for('issues.show', issue_id=issue.id) + '#vervolg')


@issues_bp.route('/vraagstuk/<int:issue_id>/heropenen', methods=['POST'])
@login_required
def reopen(issue_id):
    """Opnieuw openstellen, terug naar de discussie; alleen met het vinkje
    ter bevestiging."""
    issue = _issue_or_404(issue_id)
    _require_csrf()
    if not lifecycle.can_reopen(issue, current_user):
        abort(403)
    back = safe_next(request.form.get('next'), url_for('issues.show', issue_id=issue.id))
    if request.form.get('confirm') != '1':
        flash(gettext('Tick the box to confirm that you want to reopen the issue.'), 'error')
        return redirect(back if request.form.get('next') else url_for('issues.show', issue_id=issue.id) + '#beheer',
                        code=303)
    lifecycle.reopen(issue)
    issues.log_action(current_user, 'reopen_issue', 'issue', issue.id, issue.title)   # step 1q (F)
    db.session.commit()
    return redirect(back)


# ── Archiving (delete flow step 1, Toegang.dc.html): admin only ───────

@issues_bp.route('/vraagstuk/<int:issue_id>/gebied', methods=['POST'])
@login_required
def set_area(issue_id):
    """Step 1t (A1.4): a moderator, or the organiser within their event,
    changes the area on the manage page. R1: back to that page; an error
    shows there, in the form."""
    from app import areas
    issue = _issue_or_404(issue_id)
    if not issues.can_edit_area(current_user, issue):
        abort(403)
    _require_csrf()
    back = safe_next(request.form.get('next'), url_for('admin.issue_manage', issue_id=issue.id))
    values, errors = areas.parse(request.form, current_user)
    if errors:
        _stash_form_state('issue_area', errors, {k: request.form.get(k, '') for k in areas.FIELDS})
        return redirect(back + '#gebied', code=303)
    for key, value in values.items():
        setattr(issue, key, value)
    db.session.commit()
    return redirect(back, code=303)


@issues_bp.route('/vraagstuk/<int:issue_id>/thema', methods=['POST'])
@login_required
def set_theme(issue_id):
    """Step 3b (B): the theme, changed where the area is changed, with the
    same rights; only for a brand with themes. R1: back to that page."""
    from app import themes
    issue = _issue_or_404(issue_id)
    if not themes.enabled():
        abort(404)
    if not issues.can_edit_area(current_user, issue):
        abort(403)
    _require_csrf()
    back = safe_next(request.form.get('next'), url_for('admin.issue_manage', issue_id=issue.id))
    values, errors = themes.parse(request.form)
    if errors:
        _stash_form_state('issue_theme', errors, {'theme': request.form.get('theme', '')})
        return redirect(back + '#thema', code=303)
    issue.theme = values['theme']
    db.session.commit()
    return redirect(back, code=303)


@issues_bp.route('/vraagstuk/<int:issue_id>/grafiek-vragen', methods=['POST'])
@login_required
def request_chart(issue_id):
    """Step 1t (B, docs/design/andere-grafiek.html): Andere grafiek (with
    vervangt=<post id of the chart>) or Grafiek vragen. The maker, the
    organiser of the event or a moderator, in the facts phase, at most
    REQUESTS_PER_DAY per issue in 24 hours; otherwise 403 (the buttons are
    not shown then). The round runs in the background; the requester gets a
    notification. Back to the chart page (with the line that a chart is being
    looked for) or to the facts column."""
    from app import background_figures as bf
    issue = _issue_or_404(issue_id)
    if not bf.can_request(current_user, issue) or bf.requests_left(issue.id) <= 0:
        abort(403)
    _require_csrf()
    replaces = None
    raw = request.form.get('vervangt') or ''
    if raw:
        replaces = db.session.get(Post, int(raw)) if raw.isdigit() else None
        if (replaces is None or replaces.thread_id != issue.thread_id or not replaces.is_fact
                or replaces.fact_type != 'cijfer' or replaces.chart is None):
            abort(404)
    elif bf.chart_count(issue.id) >= bf.MAX_CHARTS:
        abort(403)
    if replaces is not None:
        back = url_for('issues.chart_page', issue_id=issue.id, post_id=replaces.id)
        anchor = 'grafiek-vragen'
    else:
        back = url_for('issues.show', issue_id=issue.id)
        anchor = 'panel-facts'
    question = (request.form.get('vraag') or '').strip()
    if not question or len(question) > bf.QUESTION_MAX:
        # TRANSLATORS: error under the field "Which chart do you want?" (Other chart, Ask for a chart).
        _stash_form_state('chart_request', {'vraag': gettext('Write which chart you want, in at most %(num)d characters.', num=bf.QUESTION_MAX)},
                          {'vraag': question[:1000], 'vervangt': raw})
        return redirect(back + '#' + anchor, code=303)
    run_row = bf.schedule(issue, trigger='request', question=question, user=current_user, replaces=replaces,
                          lang=i18n.current())
    if run_row is None:
        abort(403)
    db.session.commit()
    if replaces is not None:
        return redirect(url_for('issues.chart_page', issue_id=issue.id, post_id=replaces.id, gezocht=1), code=303)
    return redirect(back + '#' + anchor, code=303)


def _chart_request_context(issue):
    """Step 1t (B): what the chart page and the facts column need for Andere
    grafiek and Grafiek vragen, in a fixed number of queries: may ask, how
    many requests are left today, the rounds still searching (by the chart
    they replace, None for Grafiek vragen), and the form state after an
    error."""
    from app import background_figures as bf
    may = bf.can_request(current_user, issue)
    left = bf.requests_left(issue.id) if may else 0
    pending = bf.pending_requests(issue.id) if bf.enabled() else {}
    errors, data = _pop_form_state_if('chart_request')
    return {'chart_ask': may and left > 0, 'chart_left': left, 'chart_pending': pending,
            'chart_room': may and left > 0 and bf.chart_count(issue.id) < bf.MAX_CHARTS,
            'chart_errors': errors or {}, 'chart_data': data or {}}


@issues_bp.route('/vraagstuk/<int:issue_id>/archiveren', methods=['POST'])
@login_required
def archive_issue(issue_id):
    """Archive an issue: hidden from the public listings, closed for new
    contributions, still reachable by its URL so an admin can restore it.
    Step 1q (F): also the organiser of a non-public event."""
    issue = _issue_or_404(issue_id)
    if not issues.can_archive_issue(current_user, issue):
        abort(403)
    _require_csrf()
    issues.log_action(current_user, 'archive_issue', 'issue', issue.id, issue.title)
    issue.archived_at = datetime.utcnow()
    issue.is_closed = True
    # The discussion checks the thread, not the issue: close it too, so no new
    # replies come in. Reopening (lifecycle.reopen) opens both again.
    if issue.thread is not None:
        issue.thread.is_closed = True
    db.session.commit()
    return redirect(url_for('issues.show', issue_id=issue.id))


@issues_bp.route('/vraagstuk/<int:issue_id>/terug-uit-archief', methods=['POST'])
@login_required
def unarchive_issue(issue_id):
    """Take an issue out of the archive. It stays closed; reopening is a
    separate step (Heropenen)."""
    issue = _issue_or_404(issue_id)
    if not issues.can_archive_issue(current_user, issue):
        abort(403)
    _require_csrf()
    issues.log_action(current_user, 'unarchive_issue', 'issue', issue.id, issue.title)
    issue.archived_at = None
    db.session.commit()
    return redirect(url_for('issues.show', issue_id=issue.id))


# ── Deleting (phase 3, rights from delete-rights step 1): type the title ──

@issues_bp.route('/vraagstuk/<int:issue_id>/verwijderen', methods=['GET', 'POST'])
@login_required
def delete_issue(issue_id):
    """Delete a whole issue for good, for whoever issues.can_delete_issue
    allows, behind a confirmation where the title is typed over."""
    issue = _issue_or_404(issue_id)
    if not issues.can_delete_issue(current_user, issue):
        abort(403)
    back = _local_next()
    if request.method == 'POST':
        _require_csrf()
        typed = (request.form.get('confirm_title') or '').strip()
        if typed != (issue.title or '').strip():
            flash(gettext('Type the exact title to confirm.'), 'error')
            return redirect(url_for('issues.delete_issue', issue_id=issue.id, next=back), code=303)
        target_id, title = issue.id, issue.title
        event_id, event_code = issue.event_id, issue.event.code if issue.event is not None else None
        issues.purge(issue)
        issues.log_action(current_user, 'delete_issue', 'issue', target_id, title)
        db.session.commit()
        from app.models import Event
        event_back = None
        if event_code is not None and not current_user.can_moderate():
            # The last issue takes the event along (events.delete_empty): then to the page Events.
            event_back = (url_for('events.page', code=event_code) if db.session.get(Event, event_id) is not None
                          else url_for('events.lookup'))
        flash(gettext('The issue has been deleted.'), 'success')
        # Step 1q2: from the manage page of an event back to that page, while the event exists.
        if (back and event_code is not None and back.startswith(f'/events/{event_code}/beheer')
                and db.session.get(Event, event_id) is not None):
            return redirect(url_for('events.manage', code=event_code) + '#vraagstukken')
        # From the manage screen back to the moderator overview (the screen itself is gone);
        # step 1q (F): the organiser, who has no moderator overview, to his event.
        if back and current_user.can_moderate():
            return redirect(url_for('admin.moderator_dashboard'))
        return redirect(event_back or url_for('issues.index'))
    return render_template('issues/verwijderen.html', target='issue', issue=issue,
                           counts=issues.purge_counts(issue), back_url=back)


@issues_bp.route('/vraagstuk/<int:issue_id>/voorstel/<int:proposal_id>/verwijderen', methods=['GET', 'POST'])
@login_required
def delete_proposal(issue_id, proposal_id):
    """Delete a single proposal for good (with its reactions), for whoever
    issues.can_delete_proposal allows, behind a confirmation where the
    statement is typed over."""
    issue = _issue_or_404(issue_id)
    proposal = _proposal_or_404(issue, proposal_id)
    if not issues.can_delete_proposal(current_user, proposal):
        abort(403)
    back = _local_next()
    if request.method == 'POST':
        _require_csrf()
        typed = (request.form.get('confirm_title') or '').strip()
        if typed != (proposal.statement or '').strip():
            flash(gettext('Type the exact text to confirm.'), 'error')
            return redirect(url_for('issues.delete_proposal', issue_id=issue.id, proposal_id=proposal.id, next=back),
                            code=303)
        target_id, statement = proposal.id, proposal.statement
        issues.purge_proposal(proposal)
        issues.log_action(current_user, 'delete_proposal', 'proposal', target_id, statement, issue_id=issue.id)
        db.session.commit()
        flash(gettext('The proposal has been deleted.'), 'success')
        return redirect(back or url_for('issues.show', issue_id=issue.id))
    return render_template('issues/verwijderen.html', target='proposal', issue=issue, proposal=proposal,
                           counts=issues.purge_proposal_counts(proposal), back_url=back)


def _local_next():
    """An optional ?next= / form next (a local path only, e.g. the manage screen), or None."""
    raw = request.values.get('next')
    return safe_next(raw, None) if raw else None


# The enlarged proposals view (docs/design/voorstel-vergroot.html), on the issue
# page and the proposal page. Same filter and sort as /voorstellen (ip.listing
# with ?filter= and ?sorteer=); ?vergroot=voorstellen reopens it enlarged.
# ?vergroot= in the URL (Dutch, like the other parameters) to the panel to enlarge.
ENLARGE_PANELS = {'feiten': 'facts', 'discussie': 'discussion', 'voorstel': 'proposal', 'voorstellen': 'proposals'}


ENLARGED_DEFAULT_ORDER = 'stemlijst'


def _enlarged_proposals(issue, versions):
    # ?filter= and ?sorteer= belong to the facts while those are enlarged.
    mine = request.args.get('vergroot') != 'feiten'
    which = request.args.get('filter') if mine else None
    which = which if which in ip.FILTERS else 'alle'
    order = request.args.get('sorteer') if mine else None
    # Without a choice the enlarged view keeps the order of the compact column
    # (voting list first), so enlarging does not reshuffle; the options and
    # their results are the same as /voorstellen had.
    order = order if order in ip.ORDERS else ENLARGED_DEFAULT_ORDER
    if not issue.has_voting:
        which, order = 'alle', 'nieuwste'   # step 3b (E): no voting list and no support
    everything = ip.listing(issue)
    on_list = sum(1 for p, c in everything if ip.on_list(p, c))
    rows = ip.listing(issue, which, order)
    versions = dict(versions)
    for p, _c in rows:
        if p.id not in versions:
            versions[p.id] = ip.current_version(p)
    expanded = ENLARGE_PANELS.get(request.args.get('vergroot'))
    return {'rows': rows, 'which': which, 'order': order, 'total': len(everything),
            'counts': {'alle': len(everything), 'stemlijst': on_list, 'steun': len(everything) - on_list},
            'filter_min': ip.FILTER_MIN, 'versions': versions, 'final': ip.final_proposal(issue),
            'expanded': expanded}


FACT_FILTERS = ('alle',) + FACT_DIRECTIONS


def _enlarged_facts(facts):
    """The facts column enlarged in the page (issues/_facts_big.html): every
    fact, filtered on direction and sorted with fact_signals.listing
    (fact_signals.listing). ?filter= and ?sorteer= count only with
    ?vergroot=feiten, so they do not mix with the enlarged proposals. The
    filter bar shows from more than ip.FILTER_MIN facts (counted before the
    filter), as with the proposals."""
    mine = request.args.get('vergroot') == 'feiten'
    which = request.args.get('filter') if mine else None
    which = which if which in FACT_DIRECTIONS else 'alle'
    order = request.args.get('sorteer') if mine else None
    order = order if order in fact_signals.ORDERS else fact_signals.DEFAULT_ORDER
    counts = {key: sum(1 for f in facts if f.fact_direction == key) for key in FACT_DIRECTIONS}
    counts['alle'] = len(facts)
    rows = fact_signals.listing(facts, None if which == 'alle' else which, order)
    return {'rows': rows, 'which': which, 'order': order, 'total': len(facts), 'counts': counts,
            'filter_min': ip.FILTER_MIN, 'filters': FACT_FILTERS}


def _fact_state(issue):
    """The form state of a rejected fact (forum.fact_add and forum.fact_edit
    stash it under feit-<thread id>): flat for the add form, per edit-<id>
    for an edit. Only taken when it is that state."""
    if issue.thread is None:
        return {}, {}
    return _pop_form_state_if(f'feit-{issue.thread.id}')


_ADD_FIELDS = ('title', 'text', 'direction', 'source')


def _fact_box(issue, facts, state=None):
    """The context of the enlarged facts column (what the old /feiten had):
    - step 2: the add form at the top, open with ?nieuw-feit=1 (the no-script
      "+" and the return after an input error), with the entered values;
    - step 3: the actions on each card (dispute; edit and delete your own fact
      while the facts phase is open and it is not removed), with the edit
      state per edit-<id>."""
    errors, data = state if state is not None else _fact_state(issue)
    add_errors = {key: errors[key] for key in _ADD_FIELDS if errors.get(key)}
    can_add = _can_add_fact(issue)
    ids = [f.id for f in facts]
    cases = conduct.cases_for(ids)
    return {'fact_add_open': can_add and (bool(add_errors) or request.args.get('nieuw-feit') == '1'),
            'fact_add_errors': add_errors if can_add else {},
            'fact_add_data': data if can_add and add_errors else {},
            'fact_errors': errors, 'fact_data': data,
            'fact_my_disputed': fact_signals.my_disputed(ids, current_user),
            'fact_phase_open': issue.thread is not None and _fact_phase_open(issue.thread),
            'fact_removed_ids': {fid for fid, case in cases.items() if case.removes_from_thread}}


def _can_withdraw(proposal):
    """Delete rights step 3: the author's own quiet "withdraw" on the public
    proposal page, only before the vote and while the proposal has no reactions at all. Moderators
    and admins delete from the manage screen, not here."""
    return (current_user.is_authenticated and proposal.created_by_id is not None
            and proposal.created_by_id == current_user.id
            and not issues.withdrawing_is_over(proposal)
            and issues.can_delete_proposal(current_user, proposal)
            and not Post.query.filter_by(issue_proposal_id=proposal.id).first())


def _hide_toggle(issue_id, proposal_id, hide):
    issue = _issue_or_404(issue_id)
    proposal = _proposal_or_404(issue, proposal_id)
    if not issues.can_hide_proposal(current_user, proposal):
        abort(403)
    _require_csrf()
    changed = issues.hide(proposal, current_user) if hide else issues.unhide(proposal, current_user)
    if changed:
        db.session.commit()
    return redirect(safe_next(request.form.get('next'),
                              url_for('issues.proposal', issue_id=issue.id, proposal_id=proposal.id)))


@issues_bp.route('/vraagstuk/<int:issue_id>/voorstel/<int:proposal_id>/verbergen', methods=['POST'])
@login_required
def hide_proposal(issue_id, proposal_id):
    """Soft-hide a proposal (delete-rights step 1; the manage screen uses it later)."""
    return _hide_toggle(issue_id, proposal_id, hide=True)


@issues_bp.route('/vraagstuk/<int:issue_id>/voorstel/<int:proposal_id>/zichtbaar', methods=['POST'])
@login_required
def unhide_proposal(issue_id, proposal_id):
    """Make a hidden proposal visible again."""
    return _hide_toggle(issue_id, proposal_id, hide=False)
