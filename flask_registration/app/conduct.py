"""
Fase D: handhaving van de gedragsregels.

De AI geeft in dezelfde aanroep als het kwaliteitsoordeel ook een
handhavingsoordeel (zie quality.judge_post). Dit module voert het uit en
bevat de handelingen van moderators:

- geen overtreding: niets.
- duidelijke overtreding: de bijdrage gaat uit het gesprek naar de openbare
  achtergrondpagina (/achtergrond), met de regel en de uitleg. Niets wordt
  verwijderd; de tekst wordt als momentopname bewaard.
- spam of grof misbruik: volledig verborgen, niet op de achtergrondpagina. The
  moderators get a notification, and a copy of the text stays COPY_DAYS days
  for them (SpamCopy), also when the author deletes the contribution.
- twijfel: niets verbergen, alleen gemarkeerd voor een moderator.

The opening post of an issue gets no verdict of the AI here: the AI never
removes an issue; quality.judge_item checks it and reports a doubt.

De auteur en moderators blijven een verplaatste of verborgen bijdrage zien,
gemarkeerd met de reden. De auteur kan binnen zeven dagen één keer bezwaar
maken; een senior moderator (of admin) beslist, niet degene die het besluit
nam en niet de auteur.
"""
from datetime import datetime, timedelta

from flask_babel import gettext

from app import db
from app.models import (CONDUCT_RULES, REMOVING_ACTIONS, ConductCase, ConductObjection, Post)

# Van het AI-schema naar de interne regelnaam.
AI_RULES = {'respect': 'respect', 'on_topic': 'onderwerp'}


def mod_view(user):
    """Is deze gebruiker een ingelogde moderator? Voor de werkbalk van een
    gesprek, de link naar gesloten gesprekken en de betwiste feiten. Het
    beoordelen van bijdragen loopt via het moderator-overzicht (fase 2c)."""
    return getattr(user, 'is_authenticated', False) and user.can_moderate()


def rule_short(rule):
    """Polijststap P7: een korte regelnaam voor de kop van een markering."""
    if rule == 'respect':
        return gettext('Respect')
    if rule == 'onderwerp':
        return gettext('On topic')
    return gettext('Spam')


def rule_label(rule):
    """De naam van een gedragsregel in de taal van de lezer (catalogus)."""
    if rule == 'respect':
        return gettext('About the idea, not the person')
    if rule == 'onderwerp':
        return gettext('On topic')
    return gettext('Spam or abuse')


# ── Zichtbaarheid ────────────────────────────────────────────────────────

def is_privileged(post, user):
    """Alleen de auteur ziet een verplaatste of verborgen bijdrage nog. Een
    moderator ziet het gesprek zoals een deelnemer (fase 2c) en beoordeelt
    via het moderator-overzicht."""
    if not getattr(user, 'is_authenticated', False):
        return False
    return post.user_id == user.id


def removed_for(post, case, user):
    """Is deze bijdrage voor deze lezer uit het gesprek (verplaatst of verborgen)?"""
    return case is not None and case.removes_from_thread and not is_privileged(post, user)


def is_removed_for(post, user):
    return removed_for(post, post.conduct_case, user)


def cases_for(post_ids):
    post_ids = list(post_ids)
    if not post_ids:
        return {}
    return {c.post_id: c for c in ConductCase.query.filter(ConductCase.post_id.in_(post_ids))}


def removed_post_ids(user, thread_ids=None):
    """Ids van bijdragen die voor deze lezer uit het gesprek zijn."""
    q = (db.session.query(ConductCase.post_id, Post.user_id, Post.thread_id, Post.is_op)
         .join(Post, ConductCase.post_id == Post.id)
         .filter(ConductCase.action.in_(REMOVING_ACTIONS)))
    if thread_ids is not None:
        q = q.filter(Post.thread_id.in_(list(thread_ids)))
    uid = user.id if getattr(user, 'is_authenticated', False) else None
    removed, hidden_threads = set(), set()
    for post_id, author_id, thread_id, is_op in q:
        if author_id is not None and author_id == uid:
            continue
        removed.add(post_id)
        if is_op:
            hidden_threads.add(thread_id)
    return removed, hidden_threads


# ── Handelingen ──────────────────────────────────────────────────────────

def _case(post):
    case = post.conduct_case
    if case is None:
        case = ConductCase(post_id=post.id, action='twijfel')
        db.session.add(case)
        post.conduct_case = case
    return case


def _decide_open_objection(case, decision, actor, now, note=None):
    obj = case.open_objection
    if obj is not None:
        obj.decision, obj.decided_by_id, obj.decided_at = decision, getattr(actor, 'id', None), now
        if note:
            obj.decision_note = note


# ── The copy of hidden spam (decision Gerhard, 31 December 2026) ──────────

COPY_DAYS = 90


def keep_copy(post, explanation, now=None):
    """The text the AI hides now. Commit niet zelf."""
    from app import event_manage
    from app.models import SpamCopy
    drop_copy(post.id)
    issue = event_manage.issue_of_post(post)
    db.session.add(SpamCopy(
        post_id=post.id, issue_id=issue.id if issue is not None else None, user_id=post.user_id,
        title=post.fact_title if post.is_fact else None, body=post.body or '',
        source=post.fact_source if post.is_fact else None, source_lang=post.source_lang,
        explanation=explanation, created_at=now or datetime.utcnow()))


def drop_copy(post_id):
    """The decision is reversed: the copy goes at once."""
    from app.models import SpamCopy
    SpamCopy.query.filter_by(post_id=post_id).delete(synchronize_session=False)


def detach_copies(post_ids):
    """Before the rows of posts go: their copies stay, without the post."""
    from app.models import SpamCopy
    SpamCopy.query.filter(SpamCopy.post_id.in_(list(post_ids))).update({SpamCopy.post_id: None},
                                                                     synchronize_session=False)


def _copy_limit(now=None):
    return (now or datetime.utcnow()) - timedelta(days=COPY_DAYS)


def purge_copies(now=None):
    """The hourly tick: copies older than COPY_DAYS go. Commits; the number."""
    from app.models import SpamCopy
    removed = SpamCopy.query.filter(SpamCopy.created_at <= _copy_limit(now)).delete(synchronize_session=False)
    db.session.commit()
    return removed


def copies_of_deleted(now=None):
    """The copies whose contribution its author deleted (a hidden one that is
    still there shows its own text), never one past its time."""
    from app.models import SpamCopy
    return (SpamCopy.query.outerjoin(Post, Post.id == SpamCopy.post_id)
            .filter(SpamCopy.created_at > _copy_limit(now),
                    db.or_(Post.id.is_(None), Post.body == Post.DELETED_BODY))
            .order_by(SpamCopy.created_at).all())


def move(post, rule, explanation, lang, actor=None):
    """Verplaats een bijdrage naar de achtergrondpagina (actor None = de AI)."""
    if rule not in CONDUCT_RULES:
        raise ValueError(f'onbekende gedragsregel: {rule}')
    now = datetime.utcnow()
    drop_copy(post.id)   # not (or no longer) spam
    case = _case(post)
    case.action, case.rule = 'verplaatst', rule
    case.source = 'ai' if actor is None else 'moderator'
    case.explanation, case.explanation_lang = explanation, lang
    case.body_snapshot = post.body
    case.on_background = True
    case.acted_at, case.acted_by_id = now, getattr(actor, 'id', None)
    case.confirmed_at = case.confirmed_by_id = None
    case.restored_at = case.restored_by_id = None
    _handle_reports(post, 'verplaatst', actor)
    return case


def hide(post, explanation, lang, actor=None):
    """Verberg spam of grof misbruik volledig (niet op de achtergrondpagina)."""
    now = datetime.utcnow()
    case = _case(post)
    case.action, case.rule = 'verborgen', None
    case.source = 'ai' if actor is None else 'moderator'
    case.explanation, case.explanation_lang = explanation, lang
    case.acted_at, case.acted_by_id = now, getattr(actor, 'id', None)
    case.confirmed_at = case.confirmed_by_id = None
    case.restored_at = case.restored_by_id = None
    _handle_reports(post, 'verborgen', actor)
    if actor is None:
        keep_copy(post, explanation, now)
        from app import notifications
        notifications.emit('hidden', [m for m in notifications.moderators() if m.id != post.user_id],
                           thread_id=post.thread_id, post_id=post.id)
    return case


def _handle_reports(post, decision, actor):
    """Step 1q2: a moderator or the organiser moved or hid the post (also from
    the conversation or the manage page of an event): its open reports are
    handled with that decision. Not by the AI."""
    if actor is not None:
        from app import reports
        reports.resolve_open('post', post.id, decision, actor)


def flag_doubt(post, rule, explanation, lang):
    """Twijfel: niets verbergen, alleen markeren voor een moderator."""
    case = _case(post)
    case.action = 'twijfel'
    case.rule = rule if rule in CONDUCT_RULES else None
    case.source = 'ai'
    case.explanation, case.explanation_lang = explanation, lang
    from app import event_manage   # step 1q2: the organiser of a non-public event
    event_manage.notify_organiser(event_manage.issue_of_post(post), author_id=post.user_id, post_id=post.id)
    return case


def restore(case, actor, note=None):
    """Terug in het gesprek. Een verplaatste bijdrage blijft op de
    achtergrondpagina staan, met de status teruggeplaatst."""
    now = datetime.utcnow()
    drop_copy(case.post_id)
    _decide_open_objection(case, 'terugplaatsen', actor, now, note)
    case.action = 'teruggeplaatst'
    case.restored_by_id, case.restored_at = actor.id, now
    return case


def release(case, actor):
    """Twijfel opgelost: geen overtreding, de bijdrage blijft gewoon staan."""
    case.action = 'vrijgegeven'
    case.confirmed_by_id, case.confirmed_at = actor.id, datetime.utcnow()
    return case


def confirm(case, actor, note=None):
    """Besluit gehandhaafd na een bezwaar."""
    now = datetime.utcnow()
    _decide_open_objection(case, 'handhaven', actor, now, note)
    case.confirmed_by_id, case.confirmed_at = actor.id, now
    return case


def can_decide_objection(case, user):
    """Bij voorkeur een senior moderator: senior moderators en de admin, niet
    de auteur en niet de moderator die het besluit nam. Step 1q2 (K26): also
    the organiser of a non-public event, for the contributions in its issues."""
    if not getattr(user, 'is_authenticated', False) or case.post is None:
        return False
    if case.post.user_id == user.id or case.acted_by_id == user.id:
        return False
    if user.is_senior_moderator:
        return True
    from app import event_manage, events
    return events.organiser_moderates(user, event_manage.issue_of_post(case.post))


def object_to(case, author, text):
    obj = ConductObjection(case_id=case.id, author_id=author.id, text=text)
    db.session.add(obj)
    # Notifications step 3a-1: senior moderators decide objections.
    from app import notifications
    notifications.emit('bezwaar', notifications.senior_moderators(), post_id=case.post_id,
                       thread_id=case.post.thread_id if case.post is not None else None, actor_id=author.id)
    # Step 1q2: the organiser of a non-public event, not about their own decision.
    from app import event_manage
    event_manage.notify_organiser(event_manage.issue_of_post(case.post), actor_id=author.id,
                                  author_id=case.post.user_id if case.post is not None else None,
                                  decided_by_id=case.acted_by_id, post_id=case.post_id)
    return obj


# ── Het AI-oordeel uitvoeren ─────────────────────────────────────────────

def apply_ai_verdict(post, verdict, ai_rule, explanation, lang):
    """Voer het handhavingsoordeel van de AI uit. Terughoudend: een
    overtreding zonder herkenbare regel wordt twijfel."""
    rule = AI_RULES.get(ai_rule)
    if verdict == 'violation':
        return move(post, rule, explanation, lang) if rule else flag_doubt(post, None, explanation, lang)
    if verdict == 'spam':
        return hide(post, explanation, lang)
    if verdict == 'doubt':
        return flag_doubt(post, rule, explanation, lang)
    return None


# ── Achtergrondpagina ────────────────────────────────────────────────────

def background_cases():
    """Verplaatste (en later teruggeplaatste) bijdragen, nieuwste eerst.
    Nooit spam of misbruik, nooit open twijfel, en niet als de auteur zijn
    bijdrage zelf verwijderde."""
    return (ConductCase.query.join(Post, ConductCase.post_id == Post.id)
            .filter(ConductCase.on_background.is_(True),
                    ConductCase.action.in_(('verplaatst', 'teruggeplaatst')),
                    Post.body != Post.DELETED_BODY)
            .order_by(ConductCase.acted_at.desc(), ConductCase.id.desc()).all())
