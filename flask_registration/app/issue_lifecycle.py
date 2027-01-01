"""
Herontwerp, bouwstap 7: de levenscyclus van een vraagstuk.

Fasen: feiten, bijstellen, stemmen, vervolg; polijstronde P6: met
'samenvatten' tussen stemmen en vervolg als final_vote aanstaat (Issue.phases).
In die fase stelt de initiatiefnemer het samenvattende voorstel op (binnen
days_adjust dagen) en loopt de nieuwe stemming erover (days_vote dagen vanaf
het aanmaken). Daarna, of zonder samenvattend voorstel na de opsteltijd, gaat
het vraagstuk naar het vervolg: de nazorg.

- Online: de uurtaak (digest.tick, POST /intern/tik) zet een vraagstuk naar
  de volgende fase zodra de deadline van de huidige fase is verstreken. Bij
  elke overgang worden phase, phase_started_at en phase_deadline opnieuw
  gezet uit days_facts, days_adjust en days_vote. Een overgang op de
  deadline begint op die deadline (de planning blijft kloppen, ook als een
  tik wordt gemist); zo nodig schuiven meerdere fasen in één tik door.
- De feitenfase sluit ook eerder: na een stilte van N dagen (standaard 5,
  instelbaar door de admin) zonder nieuw keurmerk in het gesprek van het
  vraagstuk. De stilte telt vanaf het begin van de feitenfase of het laatste
  keurmerk, wat later is.
- Event: geen automatiek en geen deadlines. De initiatiefnemer of een
  moderator zet de fasen met de hand door ("naar de volgende fase"); die
  actie bestaat ook bij online, om een fase vroegtijdig af te sluiten.
- Uit de vervolgfase gaat niets automatisch verder. Daar schrijft de
  initiatiefnemer of een moderator gedateerde updates (de vervolgtijdlijn,
  IssueFollowup), en kan het vraagstuk
  (ook als het gesloten is) opnieuw worden opengesteld: terug naar de
  feitenfase, met een nieuwe planning.
- Een vraagstuk dat een oud voorstel inpakt (Proposal, een voorstel is een
  gesprek) heeft geen eigen automatiek en geen handmatige overgangen: zijn
  fase volgt die van het oude voorstel, dat zijn eigen tik heeft. Zo lopen
  ze niet uit elkaar en komen er geen dubbele meldingen.

Meldingen: digest_items levert per vraagstuk de belangrijke veranderingen
voor de bestaande dagelijkse samenvatting (app/digest.py); de ontvangers zijn
de initiatiefnemer en wie heeft bijgedragen (participants), en (polijstronde
P3) wie het vraagstuk volgt (IssueFollow).
"""
from datetime import datetime, timedelta

from sqlalchemy import func

from flask_babel import lazy_gettext

from app import db
from app.phases import FINAL
from app.models import (AppSetting, Issue, IssueFollow, IssueProposal, IssueProposalSupport, IssueProposalVote,
                        Post, QualityAward)


# Step 1o4: the names of the phases, as on the phase bar (issues/_steps.html),
# also in the notifications, the emails and the summary (in quotes, T11).
PHASE_LABELS = {'feiten': lazy_gettext('Making proposals'),
                'bijstellen': lazy_gettext('Adjust the proposals'),
                'stemmen': lazy_gettext('Voting'),
                'samenvatten': lazy_gettext('Summary proposal'),
                # TRANSLATORS: the name of a phase: the vote on the summary proposal, after the phase "Summary proposal".
                'eindstemming': lazy_gettext('Final vote'),
                'vervolg': lazy_gettext('Follow-up')}
# The phase 'stemmen' with FINAL_VOTE_PHASE on, next to the phase "Final vote".
# TRANSLATORS: the name of a phase: the vote on the proposals on the voting list, next to the later phase "Final vote".
VOTING_LABEL = lazy_gettext('Voting on proposals')


# The phase bar of an old public proposal in the forum (forum/_proposal_steps.html).
FORUM_PHASE_LABELS = {'feiten': lazy_gettext('Facts and discussion'),
                      'bijstellen': lazy_gettext('Revise the proposal'),
                      'stemmen': lazy_gettext('Voting'),
                      'vervolg': lazy_gettext('Follow-up')}


def phase_name(code, forum=False):
    """The name of a phase in the current language, as on the phase bar
    (forum: the bar of an old public proposal)."""
    labels = FORUM_PHASE_LABELS if forum else PHASE_LABELS
    from app import phases
    if code == 'stemmen' and not forum and phases.final_vote_phase():
        return str(VOTING_LABEL)
    return str(labels[code]) if code in labels else (code or '')


def quoted_phase(code, forum=False):
    """The name of a phase in quotes, for running text (T11)."""
    from app import i18n
    return i18n.quoted(phase_name(code, forum))


SILENCE_KEY = 'issue_facts_silence_days'
DEFAULT_SILENCE_DAYS = 5
SILENCE_MIN, SILENCE_MAX = 1, 365
def _following(issue):
    """De fase na de huidige, of None (vervolg, of een onbekende fase)."""
    phases = issue.phases
    if issue.phase not in phases or issue.phase == phases[-1]:
        return None
    return phases[phases.index(issue.phase) + 1]


def next_phase(issue, with_summary=None):
    """The phase this issue goes to next, or None: the final vote only with a
    summary proposal to vote on, otherwise the follow-up. with_summary: the
    issue ids that have one, for a list (ip.with_summary, one query)."""
    upcoming = _following(issue)
    if upcoming == FINAL:
        from app import issue_proposals as ip
        has = ip.final_proposal(issue) is not None if with_summary is None else issue.id in with_summary
        if not has:
            return 'vervolg'
    return upcoming
CLOSING_SOON = timedelta(hours=24)


# ── Instelling: de stilte-drempel van de feitenfase ──────────────────────

def get_silence_days():
    row = db.session.get(AppSetting, SILENCE_KEY)
    return row.value if row is not None else DEFAULT_SILENCE_DAYS


def set_silence_days(days, user_id=None):
    row = db.session.get(AppSetting, SILENCE_KEY)
    if row is None:
        db.session.add(AppSetting(key=SILENCE_KEY, value=int(days), updated_by_id=user_id))
    else:
        row.value, row.updated_by_id = int(days), user_id
    db.session.commit()


# ── Fasen ────────────────────────────────────────────────────────────────

def is_wrapper(issue):
    """Pakt dit vraagstuk een oud voorstel in (stap 1)?"""
    return bool(issue.proposals)


def _deadline(issue, phase, start):
    if issue.kind != 'online':
        return None  # een event heeft geen vaste datums
    if phase == 'samenvatten' and not issue.has_final_phase:
        # Opsteltijd voor het samenvattende voorstel; zodra het er is, loopt
        # de fase tot het einde van de stemming erover (zie summary_made).
        return start + timedelta(days=issue.days_adjust or 5)
    # Polijstronde P4: met een planning in momenten het geplande einde van
    # de fase, zolang dat na het begin ligt (anders de doorlooptijd).
    planned = issue.plan().get(phase) if issue.starts_at is not None else None
    if planned is not None and planned[1] > start:
        return planned[1]
    days = issue.days(phase)
    return start + timedelta(days=days) if days else None


def set_phase(issue, phase, start):
    """Zet de fase met een nieuw begin en een nieuwe deadline. Commit niet zelf.
    The final vote needs a visible summary proposal: without one the issue
    goes on to the follow-up at the same moment, without a result."""
    old = issue.phase
    from app import issue_proposals as ip
    if phase == FINAL and ip.final_proposal(issue) is None:
        phase = 'vervolg'
    if phase == FINAL:
        issue.final_vote_starts_at = start
        if issue.kind != 'online' or (issue.final_vote_ends_at is not None and issue.final_vote_ends_at <= start):
            issue.final_vote_ends_at = None
    elif old == FINAL:
        # The moment the final vote really ended: closing the event may have stopped it earlier.
        issue.final_vote_ends_at = issue.vote_stopped_at if ip.vote_stopped(issue) else start
    elif phase == 'vervolg' and issue.has_final_phase:
        issue.final_vote_starts_at = issue.final_vote_ends_at = start   # passed over: no vote, no result
    issue.phase = phase
    issue.phase_started_at = start
    from app import new_markers
    new_markers.touch(issue, start)   # step 1q (D): a next phase is news for the others
    issue.phase_deadline = _deadline(issue, phase, start)
    if phase == 'stemmen' and issue.phase_deadline is not None:
        issue.voting_deadline = issue.phase_deadline.date()
    elif old == 'stemmen' and start is not None and issue.voting_deadline is not None:
        # Voting is over: the date is the day it closed ("voting closed on"),
        # also when it closed before the planned deadline.
        from app.issues import to_local
        closed = to_local(start - timedelta(seconds=1)).date()
        if closed < issue.voting_deadline:
            issue.voting_deadline = closed
    if phase in ('stemmen', 'samenvatten', FINAL):
        # Events step 1f (K7): "Everyone may vote" is fixed from the first vote on.
        from app import events
        events.lock_votes(issue, start)
    if phase == 'stemmen':
        # Background figures: everyone votes on the same figures.
        from app import background_figures
        background_figures.freeze_for_issue(issue.id, now=start)   # the moment voting started
    # Representativeness 1d: who voted, frozen once when the voting phase ends
    # (forward, not a reopen); an old wrapped proposal gets no block.
    phases = issue.phases
    if (old == 'stemmen' and phase in phases and phases.index(phase) > phases.index('stemmen')
            and not is_wrapper(issue)):
        from app import participants
        participants.freeze_for_issue(issue, now=start)


def last_quality_at(issue):
    """Het moment van het laatste keurmerk in het gesprek van het vraagstuk."""
    if issue.thread_id is None:
        return None
    return (db.session.query(func.max(func.coalesce(QualityAward.decided_at, QualityAward.created_at)))
            .join(Post, QualityAward.post_id == Post.id)
            .filter(Post.thread_id == issue.thread_id, QualityAward.status == 'toegekend').scalar())


def silence_end(issue):
    """Wanneer de feitenfase door stilte sluit, of None."""
    if issue.phase != 'feiten' or issue.phase_started_at is None:
        return None
    anchor = max(m for m in (issue.phase_started_at, last_quality_at(issue)) if m is not None)
    return anchor + timedelta(days=get_silence_days())


def due(issue, now=None):
    """(volgende fase, begin) als een online vraagstuk nu moet doorschuiven, anders None."""
    now = now or datetime.utcnow()
    if issue.kind != 'online' or issue.is_closed or _following(issue) is None or is_wrapper(issue):
        return None
    candidates = []
    if issue.phase_deadline is not None and now >= issue.phase_deadline:
        candidates.append(issue.phase_deadline)
    quiet = silence_end(issue)
    if quiet is not None and now >= quiet:
        candidates.append(quiet)
    if not candidates:
        return None
    return next_phase(issue), min(candidates)


def advance(issue, now=None):
    """Schuif een online vraagstuk door zolang er een overgang verschuldigd is.
    Geeft True als de fase veranderde. Commit niet zelf."""
    now = now or datetime.utcnow()
    moved = False
    for _guard in range(len(issue.phases)):
        step = due(issue, now)
        if step is None:
            break
        set_phase(issue, *step)
        moved = True
    return moved


def sync_wrapper(issue):
    """Een ingepakt oud voorstel: de fase van het vraagstuk volgt die van het
    voorstel (alleen lezen aan de kant van het voorstel). Commit niet zelf."""
    proposal = min(issue.proposals, key=lambda p: p.id)
    if issue.phase == proposal.phase:
        return False
    start, end = proposal.window(proposal.phase)
    issue.phase = proposal.phase
    issue.phase_started_at = proposal.phase_changed_at or start or proposal.started_at
    issue.phase_deadline = None if proposal.phase == 'vervolg' else end
    return True


def advance_due(now=None):
    """De uurtaak: alle open vraagstukken langs. Geeft het aantal dat veranderde."""
    now = now or datetime.utcnow()
    moved = 0
    for issue in Issue.query.filter(Issue.is_closed.is_(False), Issue.phase != 'vervolg').all():
        changed = sync_wrapper(issue) if is_wrapper(issue) else advance(issue, now)
        moved += int(changed)
    if moved:
        db.session.commit()
    return moved


# ── Handmatig: doorzetten, vervolgtekst, opnieuw openstellen ─────────────

def _is_host(issue, user):
    if not getattr(user, 'is_authenticated', False):
        return False
    if issue.created_by_id == user.id or user.can_moderate():
        return True
    from app import events   # step 1q (F, K26): the organiser of a non-public event
    return events.organiser_moderates(user, issue)


def is_initiator(issue, user):
    """Polijststap P7: "Fasen beheren" in de cockpit is alleen voor de
    initiatiefnemer; moderators doen het via hun eigen weergave."""
    return getattr(user, 'is_authenticated', False) and issue.created_by_id == user.id


def manageable_issues():
    """Voor de moderator-weergave: de vraagstukken met eigen fasen (geen
    ingepakt oud voorstel), nieuwste eerst."""
    return [i for i in Issue.query.filter(Issue.archived_at.is_(None))
            .order_by(Issue.created_at.desc(), Issue.id.desc()).all() if not is_wrapper(i)]


def in_event(issue):
    """Events step 1j (K19): with EVENTS on, the phases of an issue of an
    event move only with the event (events.step_forward), for all its issues
    at once; not per issue, also not for its initiator."""
    from app import events
    return issue.event_id is not None and events.enabled()


def is_event_host(issue, user):
    """Events step 1l (K19): inside an event its organiser, with moderators
    as the fallback (events.can_manage), may also make the summary proposal
    and the follow-up, next to the initiator. False outside an event and
    with EVENTS off. Not for reopening (off inside an event, step 1j)."""
    if not in_event(issue) or not getattr(user, 'is_authenticated', False):
        return False
    from app import events
    return events.can_manage(issue.event, user)


def can_step(issue, user):
    return (_is_host(issue, user) and not is_wrapper(issue) and not issue.is_closed
            and _following(issue) is not None and not in_event(issue))


def step_forward(issue, now=None):
    """Naar de volgende fase (event, of een online fase vroegtijdig afsluiten)."""
    set_phase(issue, next_phase(issue), now or datetime.utcnow())


def summary_made(issue, proposal):
    """Polijstronde P6: het samenvattende voorstel is gedaan; online loopt de
    fase nu tot het einde van de stemming erover. With the final vote as a
    phase of its own the planning stays. Commit niet zelf."""
    from app import issue_proposals as ip
    if issue.kind == 'online' and issue.phase == 'samenvatten' and not issue.has_final_phase:
        issue.phase_deadline = ip.final_voting_end(proposal)


def migrate_summary_phase():
    """Idempotent, bij de start: een vraagstuk dat vóór P6 in de vervolgfase
    een samenvattend voorstel kreeg waarvan de stemming nog loopt, gaat naar
    de fase samenvatten (zodat die stemming open blijft)."""
    from app import issue_proposals as ip
    now, moved = datetime.utcnow(), 0
    for issue in Issue.query.filter(Issue.phase == 'vervolg', Issue.is_closed.is_(False)).all():
        if issue.has_final_phase:
            continue
        final = ip.final_proposal(issue) if issue.final_vote else None
        end = ip.final_voting_end(final) if final is not None else None
        if final is not None and (end is None or now < end):
            issue.phase = 'samenvatten'
            issue.phase_deadline = ip.final_voting_end(final) if issue.kind == 'online' else None
            moved += 1
    if moved:
        db.session.commit()
    return moved


# ── The follow-up as a timeline (IssueFollowup) ──────────────────────────

def can_add_followup(issue, user):
    return issue.phase == 'vervolg' and (_is_host(issue, user) or is_event_host(issue, user))


def add_followup(issue, text, author, now=None, lang=None):
    """A new dated update, in `lang` (the writer's language; default the
    issue's); the earlier ones stay. Does not commit."""
    from app import content_jobs
    from app.models import IssueFollowup
    update = IssueFollowup(
        issue_id=issue.id,
        author_id=getattr(author, 'id', None),
        body=text,
        created_at=now or datetime.utcnow(),
        lang=lang or issue.lang,
    )
    db.session.add(update)
    content_jobs.schedule(update)  # translated after the commit
    db.session.expire(issue, ['followups'])
    return update  # reload the timeline with the new update


def latest_followup(issue):
    # issue.followups is newest first (order_by in the backref)
    return issue.followups[0] if issue.followups else None


def can_manage_followup(update, user):
    """Only the newest update, in the follow-up phase, by a host."""
    issue = update.issue
    latest = latest_followup(issue)
    return (issue.phase == 'vervolg' and (_is_host(issue, user) or is_event_host(issue, user))
            and latest is not None and latest.id == update.id)


def edit_followup(update, text, now=None):
    from app import content_i18n, content_jobs
    update.body = text
    update.edited_at = now or datetime.utcnow()
    content_i18n.invalidate(update)
    content_jobs.schedule(update)


def delete_followup(update):
    db.session.delete(update)


def delete_followups(issue_ids):
    """Before deleting issues in bulk: their follow-up timeline goes too
    (a bulk delete passes the ORM cascade)."""
    from app.models import IssueFollowup
    issue_ids = list(issue_ids)
    if issue_ids:
        from app import content_i18n
        content_i18n.delete_for('issue_followups',
                                [f.id for f in IssueFollowup.query.filter(IssueFollowup.issue_id.in_(issue_ids))])
        IssueFollowup.query.filter(IssueFollowup.issue_id.in_(issue_ids)).delete(synchronize_session=False)


def migrate_followup_log():
    """Eenmalig: de oude vervolgtekst (Issue.followup_text) wordt één update
    in de tijdlijn. Daarna wordt followup_text leeggemaakt, zodat dit niet
    opnieuw gebeurt. Idempotent."""
    from app.models import IssueFollowup
    now, moved = datetime.utcnow(), 0
    for issue in Issue.query.filter(Issue.followup_text.isnot(None)).all():
        has = IssueFollowup.query.filter_by(issue_id=issue.id).first()
        if has is None:
            db.session.add(IssueFollowup(
                issue_id=issue.id, author_id=None, lang=issue.lang,
                body=issue.followup_text, created_at=issue.followup_at or now))
        issue.followup_text = None
        issue.followup_at = None
        moved += 1
    if moved:
        db.session.commit()
    return moved


def can_reopen(issue, user):
    return _is_host(issue, user) and not is_wrapper(issue) and (issue.is_closed or issue.phase == 'vervolg')


def reopen(issue, now=None):
    """Terug naar de discussie: de feitenfase met een nieuwe planning. De
    voorstellen, steun en stemmen blijven bewaard. Commit niet zelf."""
    issue.is_closed = False
    if issue.thread is not None:
        issue.thread.is_closed = False
    set_phase(issue, 'feiten', now or datetime.utcnow())
    issue.final_vote_starts_at = issue.final_vote_ends_at = None   # a new final vote has its own moments


# ── Meldingen voor de dagelijkse samenvatting ────────────────────────────

def participants(issue):
    """De initiatiefnemer en wie heeft bijgedragen: berichten en feiten in het
    gesprek, voorstellen, steun en stemmen."""
    ids = {issue.created_by_id}
    if issue.thread_id is not None:
        ids |= {u for (u,) in db.session.query(Post.user_id).filter(Post.thread_id == issue.thread_id).distinct()}
    proposal_ids = db.session.query(IssueProposal.id).filter(IssueProposal.issue_id == issue.id)
    ids |= {u for (u,) in db.session.query(IssueProposal.created_by_id).filter(IssueProposal.issue_id == issue.id)}
    ids |= {u for (u,) in db.session.query(IssueProposalSupport.user_id)
            .filter(IssueProposalSupport.proposal_id.in_(proposal_ids))}
    ids |= {u for (u,) in db.session.query(IssueProposalVote.user_id)
            .filter(IssueProposalVote.proposal_id.in_(proposal_ids))}
    ids.discard(None)
    return ids


def followers(issue):
    return {u for (u,) in db.session.query(IssueFollow.user_id).filter(IssueFollow.issue_id == issue.id)}


def recipients(issue):
    """Wie de meldingen van een vraagstuk krijgt: de betrokkenen en de volgers."""
    return participants(issue) | followers(issue)


def participant_counts(issues):
    """{issue_id: number of participants} for many issues at once, the same
    people as participants() (initiator, posts in the conversation,
    proposals, support, votes), in four queries however many issues."""
    issues = [i for i in issues if i.id is not None]
    people = {i.id: {i.created_by_id} for i in issues}
    if not issues:
        return {}
    by_thread = {i.thread_id: i.id for i in issues if i.thread_id is not None}
    if by_thread:
        for thread_id, user_id in db.session.query(Post.thread_id, Post.user_id) \
                .filter(Post.thread_id.in_(list(by_thread))).distinct():
            people[by_thread[thread_id]].add(user_id)
    ids = list(people)
    for issue_id, user_id in db.session.query(IssueProposal.issue_id, IssueProposal.created_by_id) \
            .filter(IssueProposal.issue_id.in_(ids)):
        people[issue_id].add(user_id)
    for model in (IssueProposalSupport, IssueProposalVote):
        for issue_id, user_id in db.session.query(IssueProposal.issue_id, model.user_id) \
                .join(model, model.proposal_id == IssueProposal.id).filter(IssueProposal.issue_id.in_(ids)).distinct():
            people[issue_id].add(user_id)
    return {issue_id: len(users - {None}) for issue_id, users in people.items()}


def is_following(issue, user):
    return (getattr(user, 'is_authenticated', False)
            and IssueFollow.query.filter_by(issue_id=issue.id, user_id=user.id).first() is not None)


def toggle_follow(issue, user):
    """Volgen aan of uit. Geeft True als de gebruiker nu volgt. Commit niet zelf."""
    row = IssueFollow.query.filter_by(issue_id=issue.id, user_id=user.id).first()
    if row is not None:
        db.session.delete(row)
        return False
    db.session.add(IssueFollow(issue_id=issue.id, user_id=user.id))
    return True


def delete_follows(issue_ids=None, user_id=None):
    """Opruimen vóór het verwijderen van vraagstukken of een gebruiker."""
    query = IssueFollow.query
    if issue_ids is not None:
        query = query.filter(IssueFollow.issue_id.in_(list(issue_ids)))
    if user_id is not None:
        query = query.filter(IssueFollow.user_id == user_id)
    query.delete(synchronize_session=False)


def notifiable_issues():
    """Vraagstukken met eigen meldingen (de ingepakte volgen het oude voorstel)."""
    return [i for i in Issue.query.all() if not is_wrapper(i)]


def _iso(moment):
    return moment.isoformat() if moment else None


def changes(issue, since, now=None, lang=None):
    """De belangrijke veranderingen van een vraagstuk sinds `since`. Met `lang`
    staan de stellingen in die taal als de vertaling er is (meertaligheid
    fase 2c: het digest van een ontvanger), anders het origineel."""
    from app import content_i18n
    from app import issue_proposals as ip

    def statement(proposal):
        return content_i18n.display(proposal, 'statement', lang) if lang else proposal.statement
    now = now or datetime.utcnow()
    out = []
    started = issue.phase_started_at
    if started is not None and since < started <= now:
        if issue.phase == 'feiten':
            if issue.created_at is None or started - issue.created_at > timedelta(minutes=1):
                out.append({'type': 'issue_heropend'})
        elif issue.phase == 'bijstellen':
            out.append({'type': 'issue_bijstellen'})
        elif issue.phase == 'stemmen':
            out.append({'type': 'stemmen_open', 'until': _iso(issue.phase_deadline)})
        elif issue.phase == 'samenvatten' or (issue.phase == 'vervolg' and not issue.final_vote):
            # De uitslag van de voorstellen: bij het einde van het stemmen.
            results = []
            for proposal, count in ip.listing(issue, order='stemlijst'):
                if ip.on_list(proposal, count):
                    res = ip.result(proposal)
                    results.append({'statement': statement(proposal), 'adopted': res['adopted'], 'pct': res['pct_for']})
            out.append({'type': 'issue_uitslag', 'results': results})
            if issue.phase == 'samenvatten':
                # Events step 1l: inside an event the organiser may make it too.
                out.append(dict({'type': 'issue_samenvatten'}, **({'event': True} if in_event(issue) else {})))
        elif issue.phase == FINAL:
            pass  # the final vote: below, one line for the same transition
        elif issue.phase == 'vervolg':
            out.append({'type': 'issue_vervolg'})  # na het samenvattende voorstel: de nazorg
    if (issue.phase == 'stemmen' and not issue.is_closed and issue.phase_deadline
            and now < issue.phase_deadline <= now + CLOSING_SOON):
        out.append({'type': 'sluit_binnenkort', 'until': _iso(issue.phase_deadline)})
    final = ip.final_proposal(issue)
    if final is not None:
        end = ip.final_voting_end(final)
        if issue.has_final_phase:
            if issue.phase == 'samenvatten' and final.created_at and since < final.created_at <= now:
                out.append({'type': 'ultiem_gedaan', 'statement': statement(final)})
            if issue.phase == FINAL and started is not None and since < started <= now:
                out.append({'type': 'ultiem_open', 'statement': statement(final), 'until': _iso(end)})
        elif final.created_at and since < final.created_at <= now:
            out.append({'type': 'ultiem_open', 'statement': statement(final), 'until': _iso(end)})
        if end is not None and since < end <= now:
            res = ip.result(final)
            out.append({'type': 'ultiem_uitslag', 'statement': statement(final), 'adopted': res['adopted'],
                        'pct': res['pct_for']})
    # PROPOSAL_DIALOGUE (step 2): the proposals that got a new version, each
    # once however many versions, oldest change first; a hidden one not.
    from app import notifications
    if notifications.dialogue_enabled() and issue.id is not None:
        from app.models import IssueProposalVersion
        rows = (db.session.query(IssueProposal, func.min(IssueProposalVersion.created_at))
                .join(IssueProposalVersion, IssueProposalVersion.proposal_id == IssueProposal.id)
                .filter(IssueProposal.issue_id == issue.id, IssueProposal.hidden_at.is_(None),
                        IssueProposalVersion.number > 1, IssueProposalVersion.created_at > since,
                        IssueProposalVersion.created_at <= now)
                .group_by(IssueProposal.id).all())
        if rows:
            rows.sort(key=lambda r: (r[1], r[0].id))
            out.append({'type': 'voorstel_aangepast', 'statements': [statement(p) for p, _at in rows]})
    latest = issue.followups[0] if issue.followups else None
    if latest is not None and since < latest.created_at <= now:
        out.append(dict({'type': 'issue_vervolgtekst'}, **({'event': True} if in_event(issue) else {})))
    return out
