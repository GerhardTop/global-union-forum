"""
Herontwerp, bouwstap 1: het vraagstuk (Issue) als container voor voorstellen.

Een vraagstuk is een vraag met een eerste bericht, online of als event, met
een planning per fase (in dagen) en de stemregels. Voorstellen hangen er via
proposals.issue_id onder.

- Backfill: elk bestaand voorstel zonder vraagstuk krijgt een eigen
  vraagstuk, met de stelling als vraag, het openingsbericht als eerste
  bericht en de fase en datums van het voorstel. Idempotent: alleen
  voorstellen met issue_id NULL, dus veilig bij elke start.
- Een nieuw voorstel via het oude startformulier krijgt meteen zo'n
  vraagstuk (wrap), zodat elk voorstel er een heeft.
- Een nieuw vraagstuk via /gesprekken/nieuw start in de feitenfase, met
  een eigen gesprek (het eerste bericht als openingsbericht).
- Stap 2: issues.thread_id wijst naar het gesprek met de gedeelde
  discussie. Bij een ingepakt voorstel is dat het gesprek van het voorstel;
  de backfill vult het ook voor vraagstukken uit stap 1.

De fase-automatiek (de tik) draait in deze stap nog op het voorstel; de
fasevelden van een vraagstuk worden hier gezet en getoond, niet bijgewerkt.
"""
import math
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from app import content_i18n, db, i18n
from app.models import ISSUE_KINDS, THREAD_EYEBROWS, Issue, IssueProposal, Post, Proposal, Thread

# Grenzen voor het startformulier.
DAYS_MIN, DAYS_MAX = 1, 365
SUPPORT_MIN, SUPPORT_MAX = 0, 1000  # P4: 0 = meteen op de stemlijst
THRESHOLD_MIN, THRESHOLD_MAX = 50, 99
TITLE_MAX, LOCATION_MAX = 300, 200
DAY_FIELDS = (('days_facts', 21), ('days_adjust', 5), ('days_vote', 7))


# ── Backfill en het inpakken van een voorstel ────────────────────────────

def _thread_title(thread, lang):
    prefix, accent, suffix = thread.title(lang or i18n.default_language())
    return ''.join((prefix or '', f' {accent}' if accent else '', suffix or '')).strip()


def _days(minutes, default):
    return max(1, math.ceil(minutes / (24 * 60))) if minutes else default


def wrap(proposal):
    """Maak een eigen vraagstuk voor een voorstel en koppel het. Doet niets
    als het voorstel al een vraagstuk heeft. Commit niet zelf."""
    if proposal.issue_id is not None or proposal.issue is not None:
        return proposal.issue
    thread = proposal.thread
    op = (Post.query.filter_by(thread_id=thread.id, is_op=True).order_by(Post.id).first()
          if thread is not None and thread.id is not None else None)
    lang = op.source_lang if op is not None else None
    phase_start, phase_end = proposal.window(proposal.phase)
    issue = Issue(
        title=(_thread_title(thread, lang) if thread is not None else '')[:TITLE_MAX] or '?',
        intro=content_i18n.reader_view(op, 'body', lang)[0] if op is not None else None,
        kind='online' if proposal.kind == 'publiek' else 'event',
        voting_deadline=proposal.stemmen_end.date() if proposal.stemmen_end else None,
        days_facts=_days(proposal.feiten_minutes, 21),
        days_adjust=_days(proposal.bijstellen_minutes, 5),
        days_vote=_days(proposal.stemmen_minutes, 7),
        proposal_threshold_pct=proposal.threshold_pct,
        show_interim=bool(proposal.show_live_tally),
        phase=proposal.phase,
        phase_started_at=proposal.phase_changed_at or phase_start or proposal.started_at,
        phase_deadline=None if proposal.phase == 'vervolg' else phase_end,
        created_by_id=proposal.host_id,
        created_at=proposal.started_at or proposal.created_at or datetime.utcnow(),
        lang=lang,
        is_closed=bool(thread.is_closed) if thread is not None else False,
        thread=thread,
    )
    db.session.add(issue)
    proposal.issue = issue
    # Events step 1b: an event issue always has an event (kind 'event'
    # exactly when event_id is set).
    from app import events
    events.attach_legacy(issue)
    return issue


def _open_thread(issue, user):
    """Een eigen gesprek voor een vraagstuk, met het eerste bericht als
    openingsbericht. Geeft het openingsbericht terug. Commit niet zelf."""
    # The conversation takes the issue's title, in the issue's language.
    thread = Thread(title_prefix=issue.title, source_lang=i18n.normalize(issue.lang),
                    is_closed=bool(issue.is_closed))
    db.session.add(thread)
    db.session.flush()
    content_i18n.set_label(thread, 'eyebrow', THREAD_EYEBROWS['issue'])
    issue.thread = thread
    op = Post(thread_id=thread.id, user_id=user.id,
              author_name=f'{user.first_name} {user.last_name}' if user.first_name else '',
              author_username=user.username, author_role='member', body=issue.intro or issue.title,
              source_lang=issue.lang or 'nl', is_op=True)
    db.session.add(op)
    return op


def backfill():
    """Elk voorstel zonder vraagstuk in een eigen vraagstuk, en elk vraagstuk
    zonder gesprek een gesprek: dat van zijn (eerste) voorstel, anders een
    eigen gesprek. Idempotent. Geeft het aantal aangepaste rijen."""
    loose = Proposal.query.filter(Proposal.issue_id.is_(None)).order_by(Proposal.id).all()
    for proposal in loose:
        wrap(proposal)
    db.session.flush()
    threadless = Issue.query.filter(Issue.thread_id.is_(None)).order_by(Issue.id).all()
    changed = len(loose)
    for issue in threadless:
        first = min(issue.proposals, key=lambda p: p.id, default=None)
        if first is not None:
            issue.thread_id = first.thread_id
        elif issue.created_by is not None:
            _open_thread(issue, issue.created_by)
        else:
            continue  # zonder maker geen openingsbericht; blijft zonder discussie
        changed += 1
    if changed:
        db.session.commit()
    return changed


def detach_threads(thread_ids):
    """Vóór het verwijderen van gesprekken: vraagstukken laten los. Commit niet zelf."""
    if thread_ids:
        Issue.query.filter(Issue.thread_id.in_(thread_ids)).update({Issue.thread_id: None},
                                                                     synchronize_session=False)


def delete_wrappers(issue_ids):
    """Na het verwijderen van voorstellen: hun vraagstuk weg als er geen
    voorstel meer onder hangt. Commit niet zelf."""
    issue_ids = {i for i in issue_ids if i is not None}
    if not issue_ids:
        return
    still_used = {i for (i,) in db.session.query(Proposal.issue_id).filter(Proposal.issue_id.in_(issue_ids))}
    # Stap 4: een vraagstuk met eigen voorstellen blijft ook staan.
    from app.models import IssueProposal
    still_used |= {i for (i,) in db.session.query(IssueProposal.issue_id).filter(IssueProposal.issue_id.in_(issue_ids))}
    empty = issue_ids - still_used
    if empty:
        from app import issue_lifecycle
        from app.models import IssueEventDay
        issue_lifecycle.delete_follows(issue_ids=empty)  # polijstronde P3
        issue_lifecycle.delete_followups(empty)
        from app import notifications
        notifications.delete_for_issues(empty)
        IssueEventDay.query.filter(IssueEventDay.issue_id.in_(empty)).delete(synchronize_session=False)
        from app import participants
        for issue_id in empty:
            participants.delete_for_issue(issue_id)
        event_ids = {i for (i,) in db.session.query(Issue.event_id).filter(Issue.id.in_(empty))}
        Issue.query.filter(Issue.id.in_(empty)).delete(synchronize_session=False)
        from app import events
        events.delete_empty(event_ids)  # an event without issues goes along


# ── Een nieuw vraagstuk ──────────────────────────────────────────────────
# Polijstronde P4: de tijden in het formulier zijn Nederlandse tijd
# (LOCAL_TZ); opgeslagen wordt UTC, zoals de rest van de app (utcnow).
# Online: per fase een begindatum met een tijd; elke fase begint standaard
# om 00:00 en het stemmen sluit standaard om 23:59 (een leeg tijdveld krijgt
# dezelfde standaard; 24:00, het einde van de dag, mag nog). Event: een naam, een toelichting, één of meer dagen met een
# van-tot-tijd en de keuze of online bijdragen tussen de eerste en de
# laatste dag openstaan; de initiatiefnemer verzet de fasen zelf.

LOCAL_TZ = ZoneInfo('Europe/Amsterdam')
EVENT_DAYS_MAX = 14
NEW_FACTS_MAX = 10
NAME_MAX = 200
# (veld, standaardtijd) per moment van de online planning.
SCHEDULE_FIELDS = (('starts_at', '00:00'), ('adjust_starts_at', '00:00'), ('vote_starts_at', '00:00'),
                   ('vote_ends_at', '23:59'))
# Step 3b (E): the moment that starts a phase; vote_ends_at ends the last timed phase.
_FIELD_PHASE = {'adjust_starts_at': 'bijstellen', 'vote_starts_at': 'stemmen'}
# With the final vote as a phase of its own: these come in the place of vote_ends_at
# (voting on the proposals closes where the phase of the summary proposal begins).
SUMMARY_FIELDS = (('summary_starts_at', '00:00'), ('final_vote_starts_at', '00:00'),
                  ('final_vote_ends_at', '23:59'))


def schedule_fields(phase_list=None):
    """The moments of the form for the phases of the brand (step 3b, E): the
    start of each timed phase it has, and the end (of voting, or without
    voting the start of the follow-up)."""
    from app import phases as _phases
    own = _phases.of_brand() if phase_list is None else phase_list
    return tuple((name, t) for name, t in SCHEDULE_FIELDS if name not in _FIELD_PHASE or _FIELD_PHASE[name] in own)


def summary_schedule_fields(fields=None):
    """The moments of an issue that ends with a summary proposal and a final vote."""
    fields = schedule_fields() if fields is None else fields
    return tuple(f for f in fields if f[0] != 'vote_ends_at') + SUMMARY_FIELDS


def form_schedule_fields():
    """All the rows of the form: with the final vote as a phase also those of
    the summary proposal; the checkbox decides which ones count."""
    from app import phases as _phases
    return schedule_fields() + (SUMMARY_FIELDS if _phases.brand_has(_phases.FINAL) else ())


def to_utc(local, tz=None):
    """Een naïeve Nederlandse tijd naar een naïeve UTC-tijd. Events step 1h:
    with `tz` a time in that time zone (the time zone of the event, K16)."""
    return local.replace(tzinfo=tz or LOCAL_TZ).astimezone(timezone.utc).replace(tzinfo=None)


def to_local(moment):
    """Een naïeve UTC-tijd naar een naïeve Nederlandse tijd (voor de weergave)."""
    if moment is None:
        return None
    if not isinstance(moment, datetime):
        return moment
    return moment.replace(tzinfo=timezone.utc).astimezone(LOCAL_TZ).replace(tzinfo=None)


def _int(raw, low, high, default):
    raw = (raw or '').strip()
    if not raw:
        return default
    if not raw.isdigit() or not low <= int(raw) <= high:
        return None
    return int(raw)


def _moment(day, time, default_time):
    """Een datum (JJJJ-MM-DD) en een tijd (UU:MM, leeg is de standaard; 24:00
    is het einde van de dag) als Nederlandse tijd, of None als ongeldig."""
    try:
        day = date.fromisoformat((day or '').strip())
    except ValueError:
        return None
    time = (time or '').strip() or default_time
    if time == '24:00':
        return datetime.combine(day, datetime.min.time()) + timedelta(days=1)
    try:
        return datetime.combine(day, datetime.strptime(time, '%H:%M').time())
    except ValueError:
        return None


def default_schedule(today=None, summary=False):
    """De standaardplanning voor het formulier: {veld: (datum, tijd)}, met de
    standaard doorlooptijden (21, 5 en 7 dagen) vanaf vandaag 00:00 en de
    standaardtijden van SCHEDULE_FIELDS ingevuld: elke fase begint om 00:00,
    het stemmen sluit op de laatste dag om 23:59. Met `summary`
    (FINAL_VOTE_PHASE) ook de drie momenten van het samenvattende voorstel en de eindstemming."""
    today = today or to_local(datetime.utcnow()).date()
    days = dict(DAY_FIELDS)
    adjust = today + timedelta(days=days['days_facts'])
    vote = adjust + timedelta(days=days['days_adjust'])
    last = vote + timedelta(days=days['days_vote'] - 1)
    times = dict(SCHEDULE_FIELDS + SUMMARY_FIELDS)
    schedule = {'starts_at': (today.isoformat(), times['starts_at']),
                'adjust_starts_at': (adjust.isoformat(), times['adjust_starts_at']),
                'vote_starts_at': (vote.isoformat(), times['vote_starts_at']),
                'vote_ends_at': (last.isoformat(), times['vote_ends_at'])}
    from app.phases import FINAL, FINAL_DAYS
    if not summary:
        return schedule
    made = last + timedelta(days=1)
    final = made + timedelta(days=FINAL_DAYS['samenvatten'])
    final_last = final + timedelta(days=FINAL_DAYS[FINAL] - 1)
    return {**schedule,
            'summary_starts_at': (made.isoformat(), times['summary_starts_at']),
            'final_vote_starts_at': (final.isoformat(), times['final_vote_starts_at']),
            'final_vote_ends_at': (final_last.isoformat(), times['final_vote_ends_at'])}


def _days_between(start, end):
    return max(DAYS_MIN, min(DAYS_MAX, math.ceil((end - start).total_seconds() / 86400)))


def parse_event_days(form, errors, tz=None):
    """De dagen van een event: [(begin, eind)] in UTC, gesorteerd. Events
    step 1h: entered in `tz` (the time zone of the event); without it Dutch time."""
    days = []
    dates, starts, ends = form.getlist('event_day'), form.getlist('event_from'), form.getlist('event_to')
    for i, raw in enumerate(dates[:EVENT_DAYS_MAX]):
        if not (raw or '').strip():
            continue
        begin = _moment(raw, starts[i] if i < len(starts) else '', '09:00')
        end = _moment(raw, ends[i] if i < len(ends) else '', '17:00')
        if begin is None or end is None or end <= begin:
            errors['event_days'] = 'invalid'
            continue
        days.append((to_utc(begin, tz), to_utc(end, tz)))
    if not days and 'event_days' not in errors:
        errors['event_days'] = 'missing'
    return sorted(days)


def parse_form(form, user=None):
    """De velden uit het startformulier: (waarden, fouten). Events step 1c:
    with EVENTS on an event issue chooses an existing event (event_id) that
    `user` may add to, and has no event fields of its own."""
    from app import events
    from app import phases as _phases
    values, errors = {}, {}
    # Step 3b (E): the summary proposal only for a brand that has that phase.
    values['final_vote'] = form.get('final_vote') == '1' and _phases.brand_has('samenvatten')
    values['title'] = (form.get('title') or '').strip()
    values['intro'] = (form.get('intro') or '').strip()
    if not values['title'] or len(values['title']) > TITLE_MAX:
        errors['title'] = 'invalid'
    if not values['intro']:
        errors['intro'] = 'invalid'
    kind = form.get('kind')
    if kind not in ISSUE_KINDS:
        errors['kind'] = 'invalid'
    values['kind'] = kind

    values['event_location'] = (form.get('event_location') or '').strip()[:LOCATION_MAX] or None
    values['event_date'] = values['voting_deadline'] = None
    values['event_name'] = values['event_note'] = None
    values['event_online_between'] = None
    values['event_days'] = []
    for name, _default in SCHEDULE_FIELDS:
        values[name] = None
    days = dict(DAY_FIELDS)
    if kind == 'event' and events.enabled():
        values['event_location'] = None
        event = None
        raw = (form.get('event_id') or '').strip()
        if raw.isdigit():
            from app.models import Event
            event = db.session.get(Event, int(raw))
        if event is None or not events.can_add_issue(event, user):
            errors['event'] = 'invalid'
        else:
            values['event_id'] = event.id
    elif kind == 'event':
        values['event_name'] = (form.get('event_name') or '').strip()[:NAME_MAX] or None
        if not values['event_name']:
            errors['event_name'] = 'invalid'
        values['event_note'] = (form.get('event_note') or '').strip() or None
        values['event_online_between'] = form.get('event_online_between') == '1'
        values['event_days'] = parse_event_days(form, errors)
        if values['event_days']:
            values['event_date'] = values['event_days'][0][0]
    elif kind == 'online':
        values['event_location'] = None
        moments = []
        final_phase = values['final_vote'] and _phases.brand_has(_phases.FINAL)
        shown = summary_schedule_fields() if final_phase else schedule_fields()
        for name, default_time in shown:
            local = _moment(form.get(f'{name}_date'), form.get(f'{name}_time'), default_time)
            if local is None:
                errors[name] = 'invalid'
            moments.append(local)
        if 'starts_at' not in errors:
            # Elke fase begint na de vorige; het stemmen sluit na zijn begin.
            for (name, _t), prev, cur in zip(shown[1:], moments, moments[1:]):
                if prev is not None and cur is not None and cur <= prev:
                    errors[name] = 'order'
        if not errors.keys() & {n for n, _t in shown}:
            found = dict(zip((n for n, _t in shown), (to_utc(m) for m in moments)))
            closing = 'summary_starts_at' if final_phase else 'vote_ends_at'
            if found[closing] <= datetime.utcnow():
                errors[closing] = 'past'
            if final_phase:
                found['vote_ends_at'] = found['summary_starts_at']
                values['final_vote_starts_at'] = found['final_vote_starts_at']
                values['final_vote_ends_at'] = found['final_vote_ends_at']
            # Step 3b (E): a phase the brand does not have takes no time: it
            # starts where the next one starts.
            found.setdefault('vote_starts_at', found['vote_ends_at'])
            found.setdefault('adjust_starts_at', found['vote_starts_at'])
            utc = [found[name] for name, _t in SCHEDULE_FIELDS]
            for (name, _t), moment in zip(SCHEDULE_FIELDS, utc):
                values[name] = moment
            days = {'days_facts': _days_between(utc[0], utc[1]), 'days_adjust': _days_between(utc[1], utc[2]),
                    'days_vote': _days_between(utc[2], utc[3])}
    values.update(days)
    values['support_threshold'] = _int(form.get('support_threshold'), SUPPORT_MIN, SUPPORT_MAX, 5)
    if values['support_threshold'] is None:
        errors['support_threshold'] = 'invalid'
    values['proposal_threshold_pct'] = _int(form.get('proposal_threshold_pct'), THRESHOLD_MIN, THRESHOLD_MAX, 50)
    if values['proposal_threshold_pct'] is None:
        errors['proposal_threshold_pct'] = 'invalid'
    values['show_interim'] = form.get('show_interim') == '1'
    # Step 1t (A1.3): the area, required.
    from app import areas
    area, area_errors = areas.parse(form, user, create=False)
    values.update(area)
    errors.update(area_errors)
    # Step 3b (B): the theme, required when the brand has themes.
    from app import themes
    theme, theme_errors = themes.parse(form)
    values.update(theme)
    errors.update(theme_errors)
    # Step 3b (C): a new district only for a form without errors.
    if not errors and values.get('area_scope') == 'district':
        values['area_district_id'] = areas.district_id(form, user)
    return values, errors


def create(values, user, lang=None, now=None):
    """Een nieuw vraagstuk in de feitenfase. Online: met een planning in
    momenten begint de feitenfase op het geplande begin en loopt tot het
    begin van het bijstellen; zonder (tests, oude aanroepen) vanaf nu met de
    dagen. Het stemmen sluit aan het eind van de planning. Commit niet zelf."""
    from app.models import IssueEventDay
    now = now or datetime.utcnow()
    values = {**dict(DAY_FIELDS), **values}  # de planning is nodig vóór de flush
    if 'phase_set' not in values:
        # Step 3b (E): the phases of the brand now; an issue of an event takes those of the event.
        from app import phases as _phases
        values['phase_set'] = _phases.encode(_phases.of_brand())
    event_days = values.pop('event_days', None) or []
    issue = Issue(created_by_id=user.id, created_at=now, lang=lang, phase='feiten', **values)
    if issue.event_id is not None:
        # Events step 1c: at the bottom of the event's list.
        from app import events
        from app.models import Event
        issue.event_position = events.next_position(db.session.get(Event, issue.event_id))
    if issue.kind == 'online' and issue.starts_at is not None:
        issue.phase_started_at = issue.starts_at
        issue.phase_deadline = issue.adjust_starts_at
        issue.voting_deadline = to_local(issue.vote_ends_at - timedelta(seconds=1)).date()
    else:
        issue.phase_started_at = now
        issue.phase_deadline = now + timedelta(days=issue.days_facts) if issue.kind == 'online' else None
        if issue.kind == 'online':
            issue.voting_deadline = issue.plan()['stemmen'][1].date()
    db.session.add(issue)
    for begin, end in event_days:
        issue.event_days.append(IssueEventDay(starts_at=begin, ends_at=end))
    _open_thread(issue, user)
    if issue.event_id is not None:
        # Events step 1j (K19): the rules of the event, and the phase it is in
        # now (with EVENTS on); the followers of the event get a notification.
        from app import events
        from app.models import Event
        event = db.session.get(Event, issue.event_id)
        if event is not None:
            events.copy_rules(event, issue)
            if events.enabled():
                db.session.flush()
                events.start_issue(issue, event, now=now)
                events.notify_new_issue(issue, actor_id=user.id)
    from app import content_jobs
    content_jobs.schedule(issue)  # translated into the other languages after the commit
    # Events step 1b: until the form "New event" exists (step 1c) the issue
    # form is the source; an event issue gets its own event right away.
    from app import events
    event = events.attach_legacy(issue, now=now)
    if event is not None:
        content_jobs.schedule(event)
    from app import background_figures
    background_figures.schedule(issue, trigger='issue')  # behind BACKGROUND_FIGURES
    return issue


def is_open_now(issue, now=None):
    """Polijstronde P4: is het platform nu open voor bijdragen bij dit
    vraagstuk? Online: vanaf het geplande begin. Event: tijdens een dag van
    het event, en tussen de eerste en de laatste dag als dat aanstaat.
    Zonder planning of dagen (vraagstukken van vóór P4) altijd."""
    now = now or datetime.utcnow()
    if issue.kind == 'online':
        return issue.starts_at is None or now >= issue.starts_at
    # Events step 1b: with an event, its days and online_between (the
    # transition copies them, so the outcome is the same as before).
    event = issue.event if issue.event_id is not None else None
    if event is not None:
        from app import events
        return events.open_now(event, now)
    days = list(issue.event_days) if issue.id is not None else []
    online_between = issue.event_online_between
    if not days:
        return True
    if online_between and days[0].starts_at <= now <= days[-1].ends_at:
        return True
    return any(day.starts_at <= now <= day.ends_at for day in days)


def opening_post(issue):
    if issue.thread_id is None:
        return None
    return Post.query.filter_by(thread_id=issue.thread_id, is_op=True).order_by(Post.id).first()


# ── De cockpit (stap 2): alleen tonen ────────────────────────────────────

def remaining(issue, now=None):
    """(aantal, eenheid) tot de deadline van de huidige fase: dagen, uren of
    minuten; ('verlopen', None) voorbij de deadline; None zonder deadline."""
    if issue.phase_deadline is None:
        return None
    left = issue.phase_deadline - (now or datetime.utcnow())
    if left.total_seconds() <= 0:
        return 0, 'over'
    if left >= timedelta(days=1):
        return left.days, 'days'
    if left >= timedelta(hours=1):
        return int(left.total_seconds() // 3600), 'hours'
    return max(1, int(left.total_seconds() // 60)), 'minutes'


def voting_right(user, issue=None):
    """Jouw stemrecht voor de rechterkolom: de bestaande verdiende status en
    de voortgang naar stemrecht (aantal keurmerken tegen de drempel). Events
    step 1f: with the right to vote through the event, can_vote and 100 for
    this issue; the status itself stays the earned one."""
    if not getattr(user, 'is_authenticated', False):
        return None
    from app import events, status
    count, _topics = status.quality_counts(user.id)
    needed = status.get_thresholds()['voter_min']
    right = events.has_vote_right(issue, user) if issue is not None else user.can_vote()
    return {'status': user.effective_status, 'can_vote': right, 'count': count, 'needed': needed,
            'pct': 100 if right else min(100, round(100 * count / needed)) if needed else 100}


# ── Het overzicht achter "Denk mee" (polijstronde P1) ────────────────────

# Step 1t (A2): the overview of Have your say: search, area, country, status and order,
# all in the address; 25 at a time.
OVERVIEW_STATES = ('alle', 'lopend', 'stemmen', 'afgerond')
OVERVIEW_ORDERS = ('actief', 'nieuwste', 'sluit')
OVERVIEW_PAGE = 25


def is_finished(issue):
    """Afgerond: gesloten, of in de vervolgfase (het beraad is voorbij)."""
    return bool(issue.is_closed) or issue.phase == 'vervolg'


def overview_args(args):
    """The choices of the overview from the address, cleaned: q, gebied, land,
    stand, sorteer, aantal. Old addresses (filter=online, filter=event) land
    on All; filter=lopend and filter=afgerond keep their meaning."""
    from app import areas, tenants
    from app.sources import countries
    q = ' '.join((args.get('q') or '').split())[:200]
    area = args.get('gebied') or ''
    area = area if area in areas.filter_values() else ''
    from app import districts
    try:
        district = int(args.get('regio') or 0) if 'district' in areas.scopes() else 0
    except ValueError:
        district = 0
    country = (args.get('land') or '').strip().upper()
    country = country if country in countries.all_codes() else ''
    if not areas.has_world_regions():
        # A brand without the regions of the world (Wikipolitics): a country only with the area
        # Country, at first its own country (HOME_COUNTRY); an empty ?land= is every country.
        if area != 'country':
            country = ''
        elif 'land' not in args:
            country = tenants.setting('HOME_COUNTRY') or ''
    state = args.get('stand') or ''
    if not state and args.get('filter') in ('lopend', 'afgerond'):
        state = args.get('filter')
    state = state if state in OVERVIEW_STATES else 'alle'
    order = args.get('sorteer') or ''
    order = order if order in OVERVIEW_ORDERS else 'actief'
    try:
        shown = int(args.get('aantal') or OVERVIEW_PAGE)
    except ValueError:
        shown = OVERVIEW_PAGE
    shown = max(OVERVIEW_PAGE, min(shown, 10000))
    shown -= shown % OVERVIEW_PAGE
    from app import themes
    if district:
        from app.models import District
        found = districts.resolve(db.session.get(District, district))
        district = found.id if found is not None else 0
    return {'q': q, 'gebied': area, 'land': country, 'thema': themes.from_args(args.get('thema')),
            'regio': district or '', 'stand': state, 'sorteer': order, 'aantal': shown}


def _like(word):
    return '%' + word.replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_') + '%'


def _district_name(district_id):
    from app import districts
    from app.models import District
    found = districts.resolve(db.session.get(District, district_id)) if district_id else None
    return found.name if found is not None else ''


def overview_where(choices, lang):
    """The area of the filter of Have your say as words after "an issue" ("in Netherlands",
    "worldwide", "in a town or city"); '' without an area. For the empty result and the link
    to a new issue under the list."""
    from flask_babel import gettext
    from app import areas
    name = _district_name(choices.get('regio')) if choices.get('regio') else ''
    if not name and choices.get('land'):
        from app.sources import countries
        # "in the Netherlands", "in den Niederlanden", "en los Países Bajos", "aux Pays-Bas" (our list).
        phrase = countries.in_phrase(choices['land'], lang)
        if phrase:
            return phrase
        name = countries.display_name(choices['land'], lang)
    if not name and choices.get('gebied') in areas.REGIONS:
        name = areas.region_label(choices['gebied'])
    if name:
        # TRANSLATORS: the area of a filter after "an issue" ("an issue about Defence in Netherlands"): a country, a region of the world or a region that participants named.
        return gettext('in %(name)s', name=name)
    area = choices.get('gebied')
    if area == 'world':
        # TRANSLATORS: the area World of a filter after "an issue" ("an issue about Defence worldwide").
        return gettext('worldwide')
    if area == 'country':
        # TRANSLATORS: the area Country of a filter, without a chosen country, after "an issue".
        return gettext('in a country')
    if area == 'district':
        # TRANSLATORS: the area Region (a region that participants name) of a filter, without a chosen region, after "an issue".
        return gettext('in a region')
    if area == 'local':
        # TRANSLATORS: the area Local of a filter after "an issue" ("an issue about Housing in a town or city").
        return gettext('in a town or city')
    return ''


def overview_wider(choices):
    """[(words, address arguments)]: the same theme in a wider area, for the empty result of
    Have your say: the region of the world of the country (gu), every country (a brand
    without the regions of the world), the world, and every area."""
    from flask_babel import gettext
    from app import areas
    base = {'thema': choices['thema']} if choices.get('thema') else {}
    narrow = bool(choices.get('land') or choices.get('regio') or choices.get('gebied'))
    links = []
    if choices.get('land') and areas.has_world_regions():
        region = areas.region_of(choices['land'])
        if region:
            links.append((gettext('in %(name)s', name=areas.region_label(region)), dict(base, gebied=region)))
    elif choices.get('land'):
        # TRANSLATORS: a link under an empty result in Have your say: the same theme, with the area Country and every country.
        links.append((gettext('in all countries'), dict(base, gebied='country', land='')))
    if narrow and choices.get('gebied') != 'world' and 'world' in areas.scopes():
        links.append((gettext('worldwide'), dict(base, gebied='world')))
    if narrow:
        # TRANSLATORS: a link under an empty result in Have your say: the same theme, whatever the area.
        links.append((gettext('in all areas'), base))
    return links


def overview_new_args(choices):
    """The address arguments of a new issue with the theme and the area of the filter (form_prefill)."""
    return {key: choices[key] for key in ('thema', 'gebied', 'land', 'regio') if choices.get(key)}


def form_prefill(args):
    """The values of the form New issue from the address (?thema, ?gebied, ?land, ?regio, as in
    Have your say): the theme and the area filled in already. Unknown values are left out."""
    from app import areas, themes
    from app.sources import countries
    data = {}
    theme = themes.from_args(args.get('thema'))
    if theme:
        data['theme'] = theme
    scopes = areas.scopes()
    area = args.get('gebied') or ''
    country = (args.get('land') or '').strip().upper()
    country = country if country in countries.all_codes() else ''
    if area in areas.REGIONS and 'region' in scopes:
        data.update(area_scope='region', area_region=area)
    elif area in scopes:
        data['area_scope'] = area
    elif country and 'country' in scopes:
        data['area_scope'] = 'country'
    if country and data.get('area_scope') in ('country', 'local'):
        data['area_country'] = country
    if data.get('area_scope') == 'district':
        try:
            name = _district_name(int(args.get('regio') or 0))
        except ValueError:
            name = ''
        if name:
            data['area_district'] = name
    return data


def overview(choices, lang):
    """(rows, total): [(issue, proposals, participants)] of the first
    choices['aantal'] issues that match, and how many match. Search: every
    word somewhere in the title, the introduction or the place, in the
    original or in the translation into `lang` (case does not matter).
    Area: what lies within the chosen area, never above it (decision Gerhard);
    a country decides over the area; issues without an area only under All
    areas. Events step 1d: no issues of an event that is not shared. A fixed
    number of queries, however many issues."""
    from sqlalchemy.orm import selectinload
    from app import events
    from app.models import ContentTranslation
    query = Issue.query.filter(Issue.archived_at.is_(None))  # archived: not listed publicly
    query = events.listed_filter(query)
    for word in choices['q'].split():
        pattern = _like(word)
        translated = db.session.query(ContentTranslation.object_id).filter(
            ContentTranslation.object_type == 'issues', ContentTranslation.lang == lang,
            ContentTranslation.field.in_(('title', 'intro')),
            ContentTranslation.text.ilike(pattern, escape='\\'))
        # Step 3b (C): the name of a district too.
        from app.models import District
        named = db.session.query(District.id).filter(District.name.ilike(pattern, escape='\\'))
        query = query.filter(db.or_(Issue.title.ilike(pattern, escape='\\'),
                                    Issue.intro.ilike(pattern, escape='\\'),
                                    Issue.area_place.ilike(pattern, escape='\\'),
                                    Issue.area_district_id.in_(named),
                                    Issue.id.in_(translated)))
    if choices.get('thema'):
        query = query.filter(Issue.theme == choices['thema'])
    if choices.get('regio'):
        query = query.filter(Issue.area_scope == 'district', Issue.area_district_id == choices['regio'])
    if choices['land'] and choices['gebied'] == 'country':
        # A brand without the regions of the world: the issues about that country as a whole.
        query = query.filter(Issue.area_scope == 'country', Issue.area_country == choices['land'])
    elif choices['land']:
        query = query.filter(Issue.area_scope.in_(('country', 'local')), Issue.area_country == choices['land'])
    elif choices['gebied'] == 'world':
        query = query.filter(Issue.area_scope == 'world')
    elif choices['gebied'] in ('country', 'local', 'district'):
        # Step 3b (C): a brand without the regions of the world filters on the kind itself.
        query = query.filter(Issue.area_scope == choices['gebied'])
    elif choices['gebied']:
        query = query.filter(Issue.area_scope.in_(('region', 'country', 'local')),
                             Issue.area_region == choices['gebied'])
    finished = db.or_(Issue.is_closed.is_(True), Issue.phase == 'vervolg')
    if choices['stand'] == 'lopend':
        query = query.filter(db.not_(finished))
    elif choices['stand'] == 'stemmen':
        query = query.filter(Issue.phase.in_(('stemmen', 'eindstemming')), Issue.is_closed.isnot(True))
    elif choices['stand'] == 'afgerond':
        query = query.filter(finished)
    total = query.order_by(None).count()
    if choices['sorteer'] == 'nieuwste':
        order = (Issue.created_at.desc(), Issue.id.desc())
    elif choices['sorteer'] == 'sluit':
        # The first deadline of the current phase first; without one, and finished, at the bottom.
        order = (db.case((finished, 1), else_=0), Issue.phase_deadline.is_(None), Issue.phase_deadline.asc(),
                 Issue.id.desc())
    else:
        order = (Issue.last_activity_at.is_(None), Issue.last_activity_at.desc(), Issue.created_at.desc(),
                 Issue.id.desc())
    found = query.options(selectinload(Issue.created_by), selectinload(Issue.area_district)) \
        .order_by(*order).limit(choices['aantal']).all()
    return with_counts(found), total


def with_counts(found):
    """[(issue, proposals, participants)]: the visible proposals (new and
    old) and the participants, in a fixed number of queries."""
    from app import issue_lifecycle
    from app.models import IssueProposal
    counts, old, people = {}, {}, {}
    if found:
        ids = [i.id for i in found]
        counts = dict(db.session.query(IssueProposal.issue_id, db.func.count(IssueProposal.id))
                      .filter(IssueProposal.issue_id.in_(ids),
                              IssueProposal.hidden_at.is_(None))  # hidden proposals are not public
                      .group_by(IssueProposal.issue_id).all())
        old = dict(db.session.query(Proposal.issue_id, db.func.count(Proposal.id))
                   .filter(Proposal.issue_id.in_(ids)).group_by(Proposal.issue_id).all())
        people = issue_lifecycle.participant_counts(found)
    return [(i, counts.get(i.id, 0) + old.get(i.id, 0), people.get(i.id, 0)) for i in found]


# ── Delete rights (step 1): settings, permissions, hiding, audit log ─────
# Admin can do everything. A senior moderator can hide and delete every
# proposal, and delete issues of their own (any issue with the setting
# below). A moderator can hide proposals of their own issue, delete them (with
# the setting below) and delete their own issue. The author of a proposal can
# delete it while nobody has reacted to it. Suspended users and anonymous
# visitors can do none of this.

DELETE_SETTINGS = {
    'delete.senior_can_delete_issues': False,
    'delete.moderator_can_delete_own_issue_proposals': True,
}


def delete_setting(key):
    """A delete-rights setting as a bool (the default when it is not stored)."""
    from app.models import AppSetting
    row = db.session.get(AppSetting, key)
    return DELETE_SETTINGS[key] if row is None else bool(row.value)


def set_delete_setting(key, on, user_id=None):
    """Store a delete-rights setting (AppSetting holds integers: 1 or 0). Does not commit."""
    from app.models import AppSetting
    if key not in DELETE_SETTINGS:
        raise KeyError(key)
    row = db.session.get(AppSetting, key)
    if row is None:
        db.session.add(AppSetting(key=key, value=int(bool(on)), updated_by_id=user_id))
    else:
        row.value, row.updated_by_id = int(bool(on)), user_id


def _acting(user):
    """A signed-in user who may act at all (not anonymous, not suspended)."""
    return bool(getattr(user, 'is_authenticated', False)) and not getattr(user, 'is_suspended', False)


def _is_senior(user):
    return user.is_senior_moderator  # also admin; False while suspended


def _is_moderator(user):
    return user.can_moderate()  # moderator and up, also the legacy is_moderator flag


def _owns_issue(user, issue):
    return issue is not None and issue.created_by_id is not None and issue.created_by_id == user.id


def _organiser(user, issue):
    """Step 1q (F, K26): the organiser of a non-public event moderates its content
    like a senior moderator (events.organiser_moderates)."""
    from app import events
    return events.organiser_moderates(user, issue)


def can_moderate_content(user, issue):
    """Step 1q (F): may act on the content of this issue as a moderator (conduct
    actions, disputed facts, closing and reopening): a moderator, or the organiser
    of its non-public event."""
    return _acting(user) and (user.can_moderate() or _organiser(user, issue))


def can_archive_issue(user, issue):
    """Archive or take out of the archive: an admin, or the organiser of a
    non-public event (step 1q, F)."""
    return _acting(user) and (bool(user.is_admin) or _organiser(user, issue))


def can_delete_issue(user, issue):
    if not _acting(user):
        return False
    if user.is_admin or _organiser(user, issue):   # step 1q (F): apart from the senior setting
        return True
    if _is_senior(user):
        return _owns_issue(user, issue) or delete_setting('delete.senior_can_delete_issues')
    if _is_moderator(user):
        return _owns_issue(user, issue)
    return False


def can_hide_proposal(user, proposal):
    if not _acting(user):
        return False
    if user.is_admin or _is_senior(user) or _organiser(user, proposal.issue):
        return True
    if _is_moderator(user):
        return _owns_issue(user, proposal.issue)
    return False


def voting_ends_withdrawing(proposal):
    """Whether whoever made this proposal loses the right to withdraw it when
    voting on it begins. Not without a voting phase, and not for a summary
    proposal without a phase of its own for the final vote (voted on from the start)."""
    return proposal.issue.has_final_phase if proposal.is_final else proposal.issue.has_voting


def withdrawing_is_over(proposal):
    """From the vote on it on, also in the phases after, a proposal stays as it
    is: whoever made it cannot withdraw it with the votes on it."""
    issue = proposal.issue
    if not voting_ends_withdrawing(proposal):
        return False
    if proposal.is_final:
        return issue.phase != 'samenvatten'
    return issue.phase == 'stemmen' or issue.voting_over


def can_delete_proposal(user, proposal):
    if not _acting(user):
        return False
    if user.is_admin or _is_senior(user) or _organiser(user, proposal.issue):
        return True
    if (_is_moderator(user) and _owns_issue(user, proposal.issue)
            and delete_setting('delete.moderator_can_delete_own_issue_proposals')):
        return True
    # The author, only before the vote and while nobody has reacted (any reaction counts, also hidden ones).
    if proposal.created_by_id is not None and proposal.created_by_id == user.id:
        if withdrawing_is_over(proposal):
            return False
        return Post.query.filter_by(issue_proposal_id=proposal.id).count() == 0
    return False


def log_action(actor, action, target_type, target_id, snapshot=None, issue_id=None, amount=None):
    """Write one audit row (ModerationAction). Does not commit."""
    from app.models import MODERATION_ACTIONS, ModerationAction
    if action not in MODERATION_ACTIONS:
        raise ValueError(action)
    if issue_id is None and target_type == 'issue':
        issue_id = target_id
    row = ModerationAction(actor_id=getattr(actor, 'id', None), action=action, target_type=target_type,
                           target_id=target_id, issue_id=issue_id, snapshot=(snapshot or '')[:300] or None,
                           amount=amount)
    db.session.add(row)
    return row


def hide(proposal, user, now=None):
    """Soft-hide a proposal and log it. Returns False when it was already hidden. Does not commit."""
    if proposal.hidden_at is not None:
        return False
    proposal.hidden_at = now or datetime.utcnow()
    proposal.hidden_by_id = getattr(user, 'id', None)
    log_action(user, 'hide', 'proposal', proposal.id, proposal.statement, issue_id=proposal.issue_id)
    if user is not None:   # step 1q2: its open reports are handled with it
        from app import reports
        reports.resolve_open('proposal', proposal.id, 'verborgen', user)
    return True


def unhide(proposal, user):
    """Make a hidden proposal visible again and log it. Returns False when it was not hidden. Does not commit."""
    if proposal.hidden_at is None:
        return False
    proposal.hidden_at = None
    proposal.hidden_by_id = None
    log_action(user, 'unhide', 'proposal', proposal.id, proposal.statement, issue_id=proposal.issue_id)
    return True


# ── Delete rights (step 2): the manage screen per issue ───────────────────

def can_manage_issue(user, issue):
    """May open the manage screen of this issue: a moderator (or higher) with
    at least one right on it (delete the issue, or hide or delete one of its
    proposals). A plain author who is no moderator never may."""
    if not _acting(user) or not user.can_moderate():
        return False
    if can_delete_issue(user, issue):
        return True
    return any(can_hide_proposal(user, p) or can_delete_proposal(user, p)
               for p in IssueProposal.query.filter_by(issue_id=issue.id))


def manageable_issue_ids(user, issue_list):
    """Step 1r (H): the ids of the issues in issue_list whose manage screen this
    viewer may open (can_manage_issue), in a fixed number of queries however
    many issues: the delete settings once, the proposals of the issues that
    the delete right does not settle in one query, and the reactions on the
    viewer's own proposals in one more."""
    from sqlalchemy import func
    if not issue_list or not _acting(user) or not user.can_moderate():
        return set()
    admin, senior = bool(user.is_admin), _is_senior(user)
    senior_any = senior and delete_setting('delete.senior_can_delete_issues')
    ids, rest = set(), []
    for issue in issue_list:
        if admin or _organiser(user, issue) or _owns_issue(user, issue) or senior_any:
            ids.add(issue.id)
        else:
            rest.append(issue.id)
    if not rest:
        return ids
    rows = (db.session.query(IssueProposal.id, IssueProposal.issue_id, IssueProposal.created_by_id)
            .filter(IssueProposal.issue_id.in_(rest)).all())
    if senior:   # a senior moderator may hide every proposal
        return ids | {issue_id for _pid, issue_id, _by in rows}
    own = {pid: issue_id for pid, issue_id, by in rows if by is not None and by == user.id}
    if own:
        reacted = {pid for (pid,) in db.session.query(Post.issue_proposal_id)
                   .filter(Post.issue_proposal_id.in_(list(own))).group_by(Post.issue_proposal_id)
                   .having(func.count(Post.id) > 0)}
        ids |= {issue_id for pid, issue_id in own.items() if pid not in reacted}
    return ids


def rights_on(user, issue):
    """What this viewer may do on this issue, by role (for "Wie mag wat"),
    independent of the proposals that happen to exist."""
    admin, senior = bool(user.is_admin), _is_senior(user)
    own = _owns_issue(user, issue)
    # Step 1q2 (K26): the organiser of a non-public event, like a senior moderator for its content.
    organiser = not admin and not senior and _organiser(user, issue)
    return {
        'admin': admin, 'senior': senior and not admin, 'own': own, 'organiser': organiser,
        'archive': can_archive_issue(user, issue),
        'hide_proposals': admin or senior or own or organiser,
        'delete_proposals': admin or senior or organiser
        or (own and delete_setting('delete.moderator_can_delete_own_issue_proposals')),
        'delete_issue': can_delete_issue(user, issue),
        'delete_any_issue': admin or (senior and delete_setting('delete.senior_can_delete_issues')),
        'edit_area': can_edit_area(user, issue),
    }


def can_edit_area(user, issue):
    """Step 1t (A1.4): may change the area of this issue on its manage page:
    a moderator who may open that page (can_manage_issue), or the organiser of
    its event (K26). Other moderators do not reach the page, so they get no
    second way in."""
    if not _acting(user) or issue is None:
        return False
    if user.can_moderate() and can_manage_issue(user, issue):
        return True
    if issue.event_id is None:
        return False
    from app import event_manage
    return event_manage.is_organiser_now(issue.event, user)


MANAGE_LIST_MAX = 6


def manageable_issues(user, limit=MANAGE_LIST_MAX):
    """(issues, more): the issues for "Vraagstukken beheren" on the moderator
    overview. A moderator: their own issues (archived last). A senior
    moderator or admin: the active issues they may manage. At most `limit`."""
    if not _acting(user) or not user.can_moderate():
        return [], False
    if not _is_senior(user):
        found = (Issue.query.filter(Issue.created_by_id == user.id)
                 .order_by(Issue.archived_at.isnot(None), Issue.created_at.desc()).all())
    else:
        active = (Issue.query.filter(Issue.is_closed.is_(False), Issue.archived_at.is_(None))
                  .order_by(Issue.created_at.desc()).all())
        found = active if user.is_admin else [i for i in active if can_manage_issue(user, i)]
    return found[:limit], len(found) > limit


def manage_log(issue, limit=8):
    """The latest audit rows for this issue and its proposals, newest first."""
    from app.models import ModerationAction
    from sqlalchemy import and_, or_
    prop_ids = [pid for (pid,) in db.session.query(IssueProposal.id).filter_by(issue_id=issue.id)]
    legacy = [and_(ModerationAction.issue_id.is_(None), ModerationAction.target_type == 'issue',
                   ModerationAction.target_id == issue.id)]
    if prop_ids:
        legacy.append(and_(ModerationAction.issue_id.is_(None), ModerationAction.target_type == 'proposal',
                           ModerationAction.target_id.in_(prop_ids)))
    return (ModerationAction.query.filter(or_(ModerationAction.issue_id == issue.id, *legacy))
            .order_by(ModerationAction.created_at.desc(), ModerationAction.id.desc()).limit(limit).all())


# ── Verwijderen (fase 3) ─────────────────────────────────────────────────

def purge_counts(issue):
    """What purge(issue) removes, for the delete screen (Verwijderen.dc.html):
    [(key, count)] in display order. Read-only."""
    from app.models import FACT_KIND, IssueFollow, IssueProposal, IssueProposalVersion
    prop_ids = [pid for (pid,) in db.session.query(IssueProposal.id).filter(IssueProposal.issue_id == issue.id)]
    versions = (IssueProposalVersion.query.filter(IssueProposalVersion.proposal_id.in_(prop_ids)).count()
                if prop_ids else 0)
    rows = [('proposals', len(prop_ids)), ('versions', versions)]
    if issue.thread_id:
        posts = Post.query.filter(Post.thread_id == issue.thread_id)
        facts = posts.filter(Post.kind == FACT_KIND).count()
        rows += [('messages', posts.count() - facts), ('facts', facts)]
    rows.append(('followers', IssueFollow.query.filter(IssueFollow.issue_id == issue.id).count()))
    return rows


def purge_proposal_counts(proposal):
    """What purge_proposal(proposal) removes, for the delete screen:
    [(key, count)] in display order. Read-only."""
    from app.models import IssueProposalSupport, IssueProposalVersion, IssueProposalVote, ProposalReport
    pid = proposal.id
    return [('versions', IssueProposalVersion.query.filter_by(proposal_id=pid).count()),
            ('support', IssueProposalSupport.query.filter_by(proposal_id=pid).count()),
            ('votes', IssueProposalVote.query.filter_by(proposal_id=pid).count()),
            ('reactions', Post.query.filter_by(issue_proposal_id=pid).count()),
            ('reports', ProposalReport.query.filter_by(proposal_id=pid).count())]


def purge(issue, commit=True):
    """Verwijder een heel vraagstuk definitief: de discussie (het gesprek en de
    bijdragen, reacties op voorstellen inbegrepen), alle voorstellen met hun
    versies, steun, stemmen, feitkoppelingen en meldingen, het oude voorstel dat
    dit gesprek deelt, de volgers en de eventdagen. Onomkeerbaar. Commit zelf,
    behalve met commit=False (events.delete: alle vraagstukken van een event in
    één transactie).

    Dezelfde foreign-key-volgorde als de demo-reset (demo_voorbeeld._remove_issue
    roept deze functie aan), zodat beide niet uit elkaar groeien."""
    from app import quality, issue_lifecycle, proposals
    from app.models import (IssueProposal, IssueProposalVersion, IssueProposalSupport,
                            IssueProposalVote, IssueProposalFact, ProposalReport,
                            PostLike, IssueEventDay, Proposal)
    thread_id = issue.thread_id
    prop_ids = [p.id for p in IssueProposal.query.filter_by(issue_id=issue.id)]
    post_ids = [p.id for p in Post.query.filter_by(thread_id=thread_id)] if thread_id else []
    # Eerst alles wat naar de berichten verwijst, dan de berichten, dan de voorstellen.
    if post_ids:
        quality.delete_for_posts(post_ids)  # merk, moderatie, feitsignalen, meldingen
        PostLike.query.filter(PostLike.post_id.in_(post_ids)).delete(synchronize_session=False)
        Post.query.filter(Post.parent_id.in_(post_ids)).update({Post.parent_id: None}, synchronize_session=False)
        Post.query.filter(Post.id.in_(post_ids)).delete(synchronize_session=False)
    from app import content_i18n
    # Background figures: the selection rounds and the memory of this issue
    # (the rounds point at its proposals, so before those go).
    from app import background_figures
    background_figures.delete_for_issue(issue.id)
    # Representativeness: the frozen totals of this issue.
    from app import participants
    participants.delete_for_issue(issue.id)
    if prop_ids:
        version_ids = [v.id for v in IssueProposalVersion.query.filter(IssueProposalVersion.proposal_id.in_(prop_ids))]
        content_i18n.delete_for('issue_proposal_versions', version_ids)
        content_i18n.delete_for('issue_proposals', prop_ids)
        for model in (IssueProposalVote, IssueProposalSupport, IssueProposalFact, IssueProposalVersion, ProposalReport):
            model.query.filter(model.proposal_id.in_(prop_ids)).delete(synchronize_session=False)
        from app import issue_proposals
        issue_proposals.delete_reads(prop_ids)
        IssueProposal.query.filter(IssueProposal.id.in_(prop_ids)).delete(synchronize_session=False)
    issue_lifecycle.delete_follows(issue_ids=[issue.id])
    from app.models import IssueReport
    IssueReport.query.filter_by(issue_id=issue.id).delete(synchronize_session=False)  # step 1q (E)
    from app import new_markers
    new_markers.delete_reads(issue_ids=[issue.id])  # step 1q (D)
    from app import notifications
    notifications.delete_for_issues([issue.id])
    IssueEventDay.query.filter_by(issue_id=issue.id).delete(synchronize_session=False)
    content_i18n.delete_for('issues', [issue.id])
    issue_lifecycle.delete_followups([issue.id])  # the follow-up timeline
    # Een oud voorstel met een eigen gesprek wordt alleen losgekoppeld; het oude
    # voorstel dat dit gesprek deelt, gaat via delete_for_threads mee weg.
    Proposal.query.filter(Proposal.issue_id == issue.id, Proposal.thread_id != thread_id) \
        .update({Proposal.issue_id: None}, synchronize_session=False)
    issue_id, event_id = issue.id, issue.event_id
    issue.thread_id = None
    db.session.flush()
    if thread_id:
        proposals.delete_for_threads([thread_id])
    Issue.query.filter_by(id=issue_id).delete(synchronize_session=False)
    from app import events
    events.delete_empty([event_id])  # the last issue of an event takes the event along
    if thread_id:
        notifications.delete_for_threads([thread_id])
        content_i18n.delete_for('threads', [thread_id])   # a bulk delete passes the ORM cleanup
        Thread.query.filter_by(id=thread_id).delete(synchronize_session=False)
    if commit:
        db.session.commit()


def purge_proposal(proposal):
    """Verwijder een los voorstel definitief: de reacties erop (bijdragen met
    issue_proposal_id), zijn versies, steun, stemmen, feitkoppelingen en
    meldingen. Het vraagstuk blijft staan. Commit zelf."""
    from app import quality
    from app.models import (IssueProposal, IssueProposalVersion, IssueProposalSupport,
                            IssueProposalVote, IssueProposalFact, ProposalReport, PostLike)
    pid = proposal.id
    reply_ids = [p.id for p in Post.query.filter_by(issue_proposal_id=pid)]
    if reply_ids:
        quality.delete_for_posts(reply_ids)
        PostLike.query.filter(PostLike.post_id.in_(reply_ids)).delete(synchronize_session=False)
        Post.query.filter(Post.parent_id.in_(reply_ids)).update({Post.parent_id: None}, synchronize_session=False)
        Post.query.filter(Post.id.in_(reply_ids)).delete(synchronize_session=False)
    from app import content_i18n
    content_i18n.delete_for('issue_proposal_versions',
                            [v.id for v in IssueProposalVersion.query.filter_by(proposal_id=pid)])
    content_i18n.delete_for('issue_proposals', [pid])
    for model in (IssueProposalVote, IssueProposalSupport, IssueProposalFact, IssueProposalVersion, ProposalReport):
        model.query.filter(model.proposal_id == pid).delete(synchronize_session=False)
    from app import background_figures, issue_proposals
    issue_proposals.delete_reads([pid])
    background_figures.detach_proposal(pid)
    IssueProposal.query.filter(IssueProposal.id == pid).delete(synchronize_session=False)
    db.session.commit()
