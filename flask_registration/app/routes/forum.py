import secrets
from collections import deque
from datetime import datetime, timedelta

from flask import Blueprint, render_template, redirect, url_for, request, session, jsonify, abort, current_app, flash, g
from flask_babel import gettext, ngettext
from flask_login import login_required, current_user
from sqlalchemy import func, or_

from app import db, bcrypt, limiter, i18n
from app.forms import ForumActionForm, ForumReplyForm
from app.models import (FACT_DIRECTIONS, FACT_KIND, FACT_LEGACY_TYPES, FACT_SYSTEM_TYPES, FACT_TYPES, STANCES, QUALITY_CRITERIA, User, Thread, Post,
                        PostLike, QualityAward, QualityReport, THREAD_EYEBROWS, time_ago)
from app import conduct, content_i18n, quality
from app.models import PostReport
from app.utils import _pop_form_state, _stash_form_state, safe_next

forum_bp = Blueprint("forum", __name__)


@forum_bp.app_context_processor
def _inject_forum_action_form():
    # Lui gebruikt: het token wordt pas gemaakt als een template het rendert.
    from app import status
    return {'forum_action_form': ForumActionForm(), 'quality_labels': quality.CRITERIA_LABELS,
            # Fase C2: statuslabels en (lui) de ongeziene promotie voor de melding.
            'status_labels': status.STATUS_LABELS,
            'pending_promotion': lambda: status.pending_promotion(current_user),
            # Fase D: gedragsregels.
            'conduct_rule_label': conduct.rule_label,
            'conduct_rule_short': conduct.rule_short,
            # Moderator-werkbalk en betwiste feiten (beoordelen via het overzicht).
            'mod_view': conduct.mod_view(current_user),
            'conduct_can_decide': lambda case: conduct.can_decide_objection(case, current_user),
            # Fase E: statuslabel van een voorstel, host en bijstellen.
            'proposal_status': _proposal_status,
            'proposal_is_host': lambda p: _proposals().is_host(p, current_user),
            'proposal_can_revise': lambda p: _proposals().can_revise(p, current_user),
            'proposal_for_pct': lambda f, a: _proposals().for_pct(f, a),
            'proposal_following': lambda p: _digest().is_following(p, current_user),
            'proposal_can_open_round': lambda p: _proposals().can_open_round(p, current_user),
            'digest_dt': lambda s: datetime.fromisoformat(s) if s else None}


def _digest():
    from app import digest
    return digest


def _proposals():
    from app import proposals
    return proposals


def _round_max_days(thread):
    """Het maximum voor een nieuwe ronde, alleen nodig in het vervolg."""
    proposal = thread.proposal
    if proposal is None or proposal.phase != 'vervolg':
        return None
    return _proposals().get_max_days()['stemmen']


def _proposal_status(proposal):
    from app import proposals
    return proposals.status(proposal)


def suspended_notice(user):
    """'Je bent geschorst tot <datum>' (en: 'You are suspended until <date>')."""
    from app import issues
    until = issues.to_local(user.suspended_until).strftime('%d-%m-%Y %H:%M')
    return gettext('You are suspended until %(until)s. You can read, but not contribute or vote.', until=until)


# Contribution actions a suspended user may not take (POST). Reading,
# following, reporting and objecting to a removal stay possible.
SUSPENDED_BLOCKED = {
    'forum.forum_thread', 'forum.forum_nieuw', 'forum.forum_post_bewerken', 'forum.forum_stance',
    'forum.fact_add', 'forum.fact_edit', 'forum.fact_dispute', 'forum.proposal_revise',
    'forum.proposal_vote', 'forum.proposal_open_round',
    'issues.new', 'issues.proposal_new', 'issues.proposal_support', 'issues.proposal_revise',
    'issues.proposal_link', 'issues.proposal_new_fact', 'issues.proposal_unlink',
    'issues.proposal_vote', 'issues.final_new',
    'events.new', 'events.settings', 'events.order',   # events step 1c
}


def refuse_if_suspended():
    """before_request for the forum and issues blueprints: a suspended user's
    contribution POST is refused with the notice (JSON 403 for the stance
    button, otherwise a flash and a redirect back)."""
    if (request.method != 'POST' or request.endpoint not in SUSPENDED_BLOCKED
            or not current_user.is_authenticated or not current_user.is_suspended):
        return None
    notice = suspended_notice(current_user)
    if request.endpoint == 'forum.forum_stance':
        return jsonify({'error': 'suspended', 'message': notice}), 403
    flash(notice, 'error')
    return redirect(_suspended_back())


def _suspended_back():
    """Back to the page the user came from (same site only), else the issues.
    Never the requested page itself, so a GET guard cannot loop."""
    back = request.referrer or ''
    if back.startswith(request.host_url):
        back = '/' + back[len(request.host_url):]
    back = safe_next(back, url_for('issues.index'))
    return url_for('issues.index') if back.split('?')[0] == request.path else back


forum_bp.before_request(refuse_if_suspended)


@forum_bp.before_request
def _event_access():
    """Events step 1d (K2b): the conversation of an issue of an event that is
    not shared, and every post in it, only with access. Nothing with EVENTS off."""
    from app import events
    if not events.enabled() or not request.view_args:
        return None
    from app import facts
    thread_id = request.view_args.get('thread_id')
    post_id = request.view_args.get('post_id')
    if thread_id is None and post_id is not None:
        post = db.session.get(Post, post_id)
        thread_id = post.thread_id if post is not None else None
    if thread_id is None:
        return None
    events.check_view(facts.issue_for_thread(thread_id), current_user)
    return None


def _rules_first_redirect():
    """Ingelogd maar (nog) geen akkoord op de gedragsregels: eerst naar de
    spelregelpagina (daar staat de akkoordknop). A suspended user gets the
    suspension notice instead."""
    if current_user.is_authenticated and current_user.is_suspended:
        flash(suspended_notice(current_user), 'error')
        return redirect(_suspended_back())
    flash(gettext('Accept the conduct rules first to take part.'), 'error')
    return redirect(url_for('main.spelregels', next=request.path))


def _auto_translate():
    """Vertaalvoorkeur van de lezer: vertaalknoppen bij het laden automatisch
    aanklikken. Gebruikt door de threadpagina en de kwaliteitsdiscussie."""
    return current_user.is_authenticated and (
        current_user.auto_translate is True
        or (current_user.auto_translate is None and i18n.auto_translate_default(i18n.current()))
    )


def _require_csrf():
    """CSRF per actie, zelfde aanpak als /feedback en de reactie-stroom:
    leeg FlaskForm, 400 bij een ontbrekend of ongeldig token."""
    if not ForumActionForm().validate_on_submit():
        abort(400)

# Maximale diepte van de gelaagde weergave: openingsbericht = niveau 1,
# reacties niveau 2 tot 4; dieper via een doorlink (forum_branch).
MAX_LEVEL = 4

# De demo-accounts die _seed_forum() aanmaakt. Ook gebruikt door het
# beheer-commando `flask reset-content` (app/cli.py) als keep-set.
DEMO_USER_EMAILS = {
    'jan':    'jan.hofman.demo@globalunionforum.org',
    'fatima': 'fatima.elidrissi.demo@globalunionforum.org',
    'sarah':  'sarah.chen.demo@globalunionforum.org',
    'marcus': 'marcus.osei.demo@globalunionforum.org',
    'henk':   'henk.veenstra.demo@globalunionforum.org',
    'noa':    'noa.dewit.demo@globalunionforum.org',
}


def _get_or_create_demo_user(first_name, last_name, email, username):
    user = User.query.filter_by(email=email).first()
    if not user:
        pw = bcrypt.generate_password_hash(secrets.token_hex(24)).decode('utf-8')
        user = User(
            username=username,
            first_name=first_name,
            last_name=last_name,
            email=email,
            password_hash=pw,
            verified=True,
            linkedin_url=None,
        )
        user.accept_rules()  # demo-accounts zijn bijdragers, net als na de migratie
        user.show_real_name = True  # demo-personages tonen bewust hun (demo)naam
        db.session.add(user)
        db.session.flush()
    return user


def _demo_post(translations=None, **values):
    """A demo post: the original in body in its source
    language, plus handwritten translations {(field, lang): text}."""
    post = Post(**values)
    db.session.add(post)
    db.session.flush()
    for (field, lang), value in (translations or {}).items():
        content_i18n.set_translation(post, field, lang, value)
    return post


def _demo_thread(translations=None, **values):
    """A demo conversation: the Dutch title as the original, plus handwritten
    translations {(field, lang): text}."""
    thread = Thread(**values)
    db.session.add(thread)
    db.session.flush()
    for (field, lang), value in (translations or {}).items():
        content_i18n.set_translation(thread, field, lang, value)
    return thread


# Step O1: set once the demo conversations were made (or were there already).
FORUM_DEMO_SEEDED = 'forum_demo_seeded'


def _seed_forum():
    """Seed 4 demo threads with demo users on first run. Alleen bij het
    opstarten (create_app), niet per verzoek: dat kostte op elke forumpagina
    een databaseronde. reset-content laat de democontent staan.

    Step O1: only once per database (the setting FORUM_DEMO_SEEDED, kept by
    reset-for-test), so the conversations do not come back after a reset."""
    from app.models import AppSetting
    if db.session.get(AppSetting, FORUM_DEMO_SEEDED) is not None:
        return
    if Thread.query.filter_by(is_demo=True).first():
        db.session.add(AppSetting(key=FORUM_DEMO_SEEDED, value=1))
        db.session.commit()
        return
    db.session.add(AppSetting(key=FORUM_DEMO_SEEDED, value=1))

    old = Thread.query.filter_by(eyebrow='Het idee · scorecard').first()
    if old:
        PostLike.query.filter(PostLike.post_id.in_(
            db.session.query(Post.id).filter_by(thread_id=old.id)
        )).delete(synchronize_session=False)
        quality.delete_for_posts(p.id for p in Post.query.filter_by(thread_id=old.id).with_entities(Post.id))
        Post.query.filter_by(thread_id=old.id).delete()
        db.session.delete(old)
        db.session.flush()

    now = datetime.utcnow()

    jan     = _get_or_create_demo_user('Jan',    'Hofman (demo)',       DEMO_USER_EMAILS['jan'],    'jan_h')
    fatima  = _get_or_create_demo_user('Fatima', 'El Idrissi (demo)',   DEMO_USER_EMAILS['fatima'], 'fatima_e')
    sarah   = _get_or_create_demo_user('Sarah',  'Chen (demo)',         DEMO_USER_EMAILS['sarah'],  'sarah_c')
    marcus  = _get_or_create_demo_user('Marcus', 'Osei (demo)',         DEMO_USER_EMAILS['marcus'], 'marcus_o')

    # ── Thread 1: Scorecard manipulatie ──────────────────────────────
    t1 = _demo_thread(
        translations={
            ('eyebrow', 'en'): 'The idea · principle 1',
            ('title_prefix', 'en'): 'What if countries start',
            ('title_accent', 'en'): 'gaming the scorecard',
            ('title_suffix', 'en'): '?',
        },
        source_lang='nl',
        eyebrow='Het idee · principe 1',
        title_prefix='Wat als landen de scorecard gaan',
        title_accent='manipuleren',
        title_suffix='?',
        is_demo=True,
        created_at=now - timedelta(days=6),
    )
    db.session.add(t1)
    db.session.flush()

    p1_op = _demo_post(
        translations={
            ('body', 'en'): (
                "I support the idea of the scorecard, but I'm worried about Goodhart's Law: once "
                "a measure becomes a target, it ceases to be a good measure.\n\n"
                "China has already been cited: spectacular anti-corruption numbers, while being one "
                "of the most repressive regimes in the world. But this isn't a Chinese problem — "
                "Western countries do this too. Greece manipulated its budget figures for years to "
                "meet EU requirements.\n\n"
                "My question: does Global Union need a mechanism to penalise countries that "
                "demonstrably manipulate the figures? And if so, who decides that manipulation has occurred?"
            ),
        },
        thread_id=t1.id, user_id=jan.id,
        author_name='Jan Hofman (demo)', author_username='jan_h', author_role='member', author_age=52,
        source_lang='nl', is_op=True, vote_count=0, is_demo=True,
        body=(
            "Ik steun het idee van de scorecard, maar ik maak me zorgen over de wet van Goodhart: "
            "zodra een maatstaf een doel wordt, houdt het op een goede maatstaf te zijn.\n\n"
            "China werd al eerder aangehaald: spectaculaire anticorruptiecijfers, ondertussen een "
            "van de meest onderdrukkende regimes ter wereld. Maar dit is geen Chinees probleem — "
            "ook westerse landen vertonen dit gedrag. Griekenland heeft jarenlang zijn "
            "begrotingscijfers mooier gemaakt voor de EU.\n\n"
            "Mijn vraag: heeft Global Union een mechanisme nodig dat landen bestraft die "
            "aantoonbaar de cijfers manipuleren? En zo ja, wie stelt vast dat er gemanipuleerd is?"
        ),
        created_at=now - timedelta(days=6),
    )
    db.session.add(p1_op)
    db.session.flush()

    p1_r1 = _demo_post(
        translations={
        },
        thread_id=t1.id, user_id=sarah.id, parent_id=p1_op.id,
        author_name='Sarah Chen (demo)', author_username='sarah_c', author_role='expert', author_age=34,
        source_lang='en', vote_count=31, is_demo=True,
        body=(
            "Jan raises exactly the right concern. The technical term is 'metric gaming' "
            "and it's endemic to any scoring system.\n\n"
            "One partial solution: an independent verification body with investigative powers "
            "— not unlike a Global Audit Court. Countries submit their figures, but the body "
            "can cross-check against satellite data, NGO reports, academic studies. Not "
            "perfect, but much harder to game than self-reported statistics.\n\n"
            "The real question is mandate and funding. Who appoints its members? If wealthy "
            "member states control the budget, smaller countries will never trust it."
        ),
        created_at=now - timedelta(days=5, hours=3),
    )
    db.session.add(p1_r1)
    db.session.flush()

    p1_r2 = Post(
        thread_id=t1.id, user_id=marcus.id, parent_id=p1_op.id,
        author_name='Marcus Osei (demo)', author_username='marcus_o', author_role='member', author_age=31,
        source_lang='en', vote_count=18, is_demo=True,
        body=(
            "The independent body idea is appealing but circular: you need trust to create "
            "the body, and the body is supposed to create trust. This is exactly where the "
            "EU got stuck with Hungary.\n\n"
            "Maybe start smaller: a temporary 'red flag' system. If three or more member "
            "states formally challenge a country's score, an automatic third-party audit "
            "kicks in. Puts the burden of proof on challengers, not on the body itself."
        ),
        created_at=now - timedelta(days=4, hours=8),
    )
    db.session.add(p1_r2)

    # ── Thread 2: Handelszone, beperkt vrij personenverkeer ──────────
    t2 = _demo_thread(
        translations={
            ('eyebrow', 'en'): 'The idea · principle 4',
            ('title_prefix', 'en'): 'A single trade zone, limited free movement of people -',
            ('title_accent', 'en'): 'is that sustainable',
            ('title_suffix', 'en'): '?',
        },
        source_lang='nl',
        eyebrow='Het idee · principe 4',
        title_prefix='Eén handelszone, beperkt vrij verkeer van personen -',
        title_accent='is dat houdbaar',
        title_suffix='?',
        is_demo=True,
        created_at=now - timedelta(days=4),
    )
    db.session.add(t2)
    db.session.flush()

    p2_op = _demo_post(
        translations={
            ('body', 'en'): (
                "Principle 4 introduces an interesting hybrid: no full free movement of people, "
                "but no closed borders either. Temporary work visas for scarce talent — from GU "
                "countries as well as non-GU countries — linked to a circular idea: knowledge and "
                "experience flow back to the country of origin.\n\n"
                "I see the appeal of this model. But I have three critical questions.\n\n"
                "First: how realistic is the circular assumption? In migration economics, "
                "'temporary' is rarely truly temporary. Once someone puts down roots — career, "
                "networks, children in school — the incentive to return fades. Without firm "
                "commitments or positive incentives, temporary becomes permanent.\n\n"
                "Second: who decides what counts as 'high-value'? This is a politically loaded "
                "concept. In practice, wealthier member states define the demand, poorer countries "
                "supply the talent. That sits uneasily with the partnership the GU aims to embody.\n\n"
                "Third: the training programmes and remote-work facilitation sound promising — but "
                "are these supplements to, or substitutes for, real mobility? If that is where the "
                "ambitions lie, it requires a much more concrete implementation framework."
            ),
        },
        thread_id=t2.id, user_id=fatima.id,
        author_name='Fatima El Idrissi (demo)', author_username='fatima_e', author_role='expert', author_age=38,
        source_lang='nl', is_op=True, vote_count=0, is_demo=True,
        body=(
            "Principe 4 introduceert een interessante hybride: geen volledig vrij "
            "personenverkeer, maar ook geen gesloten grenzen. Tijdelijke werkvisa voor schaars "
            "talent — uit GU-landen én daarbuiten — gekoppeld aan een circulaire gedachte: "
            "kennis en ervaring vloeien terug naar het land van herkomst.\n\n"
            "Ik zie de aantrekkingskracht van dit model. Maar ik heb drie kritische vragen.\n\n"
            "Ten eerste: hoe realistisch is de circulaire aanname? In de migratie-economie is "
            "'tijdelijk' zelden echt tijdelijk. Zodra iemand geworteld raakt — carrière, "
            "netwerk, kinderen op school — vervalt de terugkeerprikkel. Zonder harde afspraken "
            "of positieve incentives wordt tijdelijk structureel.\n\n"
            "Ten tweede: wie bepaalt wat 'hoogwaardig' is? Dit begrip is politiek geladen. In "
            "de praktijk bepalen rijkere lidstaten de vraag, armere landen leveren het aanbod. "
            "Dat verhoudt zich slecht tot het partnerschap dat de GU beoogt.\n\n"
            "Ten derde: de opleidingsprogramma's en remote-werkfaciliteiten klinken "
            "veelbelovend — maar zijn dat aanvullingen op, of vervangers van, echte mobiliteit? "
            "Als de ambities daar liggen, vraagt dat om een veel concreter uitvoeringskader."
        ),
        created_at=now - timedelta(days=4),
    )
    db.session.add(p2_op)
    db.session.flush()

    p2_r1 = Post(
        thread_id=t2.id, user_id=jan.id, parent_id=p2_op.id,
        author_name='Jan Hofman (demo)', author_username='jan_h', author_role='member', author_age=52,
        source_lang='nl', vote_count=14, is_demo=True,
        body=(
            "Fatima stelt de juiste vragen. Laat me ze één voor één langslopen.\n\n"
            "Over de circulaire aanname: je hebt gelijk dat 'tijdelijk' zelden vanzelf "
            "tijdelijk blijft. Maar het manifest koppelt de visa juist aan terugkeerincentives "
            "— de investeringen in opleidingsprogramma's en remote-werkmogelijkheden zijn "
            "bedoeld om terugkeer aantrekkelijk te maken, niet alleen moreel te verwachten. "
            "Ierland en India laten zien dat diaspora's onder de juiste omstandigheden wél "
            "kennis en netwerken terugbrengen. Dat is geen utopie, het is beleid.\n\n"
            "Over 'hoogwaardig': je punt over machtsverhoudingen is scherp. Maar het hoeft "
            "niet te betekenen dat armere landen uitgeleverd zijn. Een scorecard-logica — "
            "vergelijkbaar met hoe de GU handelstarieven bepaalt — kan ook hier als basis "
            "dienen: transparant, meetbaar, voor iedereen dezelfde criteria.\n\n"
            "Over remote werk als vervanging: ik lees het andersom. Remote werk is geen "
            "substituut voor mobiliteit, maar een manier om de waarde van tijdelijke mobiliteit "
            "te verlengen. Iemand die terugkeert maar remote blijft bijdragen is zowel "
            "economisch als kennismatig waardevoller dan iemand die definitief emigreert."
        ),
        created_at=now - timedelta(days=3, hours=5),
    )
    db.session.add(p2_r1)

    # ── Thread 3: Onafhankelijke media ───────────────────────────────
    t3 = _demo_thread(
        translations={
            ('eyebrow', 'en'): 'The idea · principle 3',
            ('title_prefix', 'en'): 'Independent media as a Global Union instrument —',
            ('title_accent', 'en'): 'does the BBC model work',
            ('title_suffix', 'en'): '?',
        },
        source_lang='nl',
        eyebrow='Het idee · principe 3',
        title_prefix='Onafhankelijke media als Global Union-instrument —',
        title_accent='werkt het BBC-model',
        title_suffix='?',
        is_demo=True,
        created_at=now - timedelta(days=2),
    )
    db.session.add(t3)
    db.session.flush()

    p3_op = _demo_post(
        translations={
        },
        thread_id=t3.id, user_id=sarah.id,
        author_name='Sarah Chen (demo)', author_username='sarah_c', author_role='expert', author_age=34,
        source_lang='en', is_op=True, vote_count=0, is_demo=True,
        body=(
            "Principle 3 proposes independent journalism in local languages, modelled on the "
            "BBC. I work in media policy and I find this the most promising — and the most "
            "underspecified — part of the proposal.\n\n"
            "The BBC works because of three things: public funding (licence fee), statutory "
            "independence (Royal Charter), and brand trust built over decades. Replicating "
            "that globally means answering:\n\n"
            "1. Who funds it? A Global Union levy? Voluntary contributions from member "
            "states? Both are vulnerable to political capture.\n"
            "2. Who protects it legally? A charter is only as strong as the body that "
            "enforces it.\n"
            "3. How does it operate in countries where the state controls internet "
            "infrastructure?\n\n"
            "I'm genuinely enthusiastic about this idea, but it needs a full governance "
            "model before it can be taken seriously."
        ),
        created_at=now - timedelta(days=2),
    )
    db.session.add(p3_op)
    db.session.flush()

    p3_r1 = Post(
        thread_id=t3.id, user_id=jan.id, parent_id=p3_op.id,
        author_name='Jan Hofman (demo)', author_username='jan_h', author_role='member', author_age=52,
        source_lang='nl', vote_count=9, is_demo=True,
        body=(
            "Goed punt over de financiering. Maar misschien hoeft het geen BBC te worden. "
            "Er is al een ecosysteem van onafhankelijke media die internationaal actief zijn: "
            "Deutsche Welle, Radio Free Europe, France 24.\n\n"
            "Wat als Global Union deze bestaande organisaties versterkt en coördineert, "
            "in plaats van een nieuw instituut te bouwen? Dat is sneller, goedkoper, en "
            "heeft al bewezen geloofwaardig te zijn in autocratische contexten."
        ),
        created_at=now - timedelta(days=1, hours=14),
    )
    db.session.add(p3_r1)
    db.session.flush()

    p3_r2 = _demo_post(
        translations={
        },
        thread_id=t3.id, user_id=fatima.id, parent_id=p3_r1.id,
        author_name='Fatima El Idrissi (demo)', author_username='fatima_e', author_role='expert', author_age=38,
        source_lang='nl', vote_count=22, is_demo=True,
        body=(
            "Jan's suggestie is pragmatisch, maar die bestaande organisaties zijn niet "
            "neutraal — ze worden gesponsord door nationale overheden met eigen geopolitieke "
            "belangen. Radio Free Europe is al decennia de facto een Amerikaans "
            "buitenlandsinstrument.\n\n"
            "Als Global Union geloofwaardig wil zijn als niet-westerse doctrine, moet ze "
            "financiering en governance echt onafhankelijk maken. Dat is juist het "
            "moeilijkste deel — en het meest noodzakelijke."
        ),
        created_at=now - timedelta(days=1, hours=8),
    )
    db.session.add(p3_r2)

    # ── Thread 4: Toetreding — wie beslist ───────────────────────────
    t4 = _demo_thread(
        translations={
            ('eyebrow', 'en'): 'The idea · accession',
            ('title_prefix', 'en'): 'Who gets in first, and',
            ('title_accent', 'en'): 'who decides',
            ('title_suffix', 'en'): '?',
        },
        source_lang='nl',
        eyebrow='Het idee · toetreding',
        title_prefix='Wie mogen er als eerste bij, en',
        title_accent='wie beslist dat',
        title_suffix='?',
        is_demo=True,
        created_at=now - timedelta(hours=18),
    )
    db.session.add(t4)
    db.session.flush()

    p4_op = Post(
        thread_id=t4.id, user_id=marcus.id,
        author_name='Marcus Osei (demo)', author_username='marcus_o', author_role='member', author_age=31,
        source_lang='en', is_op=True, vote_count=0, is_demo=True,
        body=(
            "The manifesto describes Global Union as open to 'functioning democracies'. "
            "But who decides when a country qualifies?\n\n"
            "The EU has a formal accession process: the Commission assesses, the Council "
            "approves by qualified majority. It's slow, political, and — as we've seen "
            "with Western Balkans countries waiting 20+ years — often gridlocked.\n\n"
            "Global Union could do it differently. Some options:\n"
            "- An independent accreditation body, like a global democracy audit\n"
            "- Existing member states vote by qualified majority (80%? 85%?)\n"
            "- Self-certification against the scorecard, with a mandatory review period\n\n"
            "Each has obvious weaknesses. But the question matters enormously: the "
            "credibility of the whole system depends on whether the criteria are applied "
            "consistently, or whether big members can block candidates they find inconvenient."
        ),
        created_at=now - timedelta(hours=18),
    )
    db.session.add(p4_op)
    db.session.flush()

    p4_r1 = _demo_post(
        translations={
        },
        thread_id=t4.id, user_id=fatima.id, parent_id=p4_op.id,
        author_name='Fatima El Idrissi (demo)', author_username='fatima_e', author_role='expert', author_age=38,
        source_lang='nl', vote_count=19, is_demo=True,
        body=(
            "De vergelijking met de EU-uitbreidingsprocedure is treffend maar ook een "
            "waarschuwing. De EU heeft 'kopenhaagencriteria' — democratie, rechtsstaat, "
            "mensenrechten, markteconomie. Op papier helder. In de praktijk heeft politieke "
            "wil meer bepaald dan juridische haalbaarheid.\n\n"
            "Mijn voorstel: combineer een scorecard-drempel (objectief) met een peer review "
            "door bestaande leden (democratisch draagvlak). Landen kunnen pas lid worden als "
            "ze beide halen. Dat voorkomt dat grote leden democratische kandidaten blokkeren "
            "op basis van economisch eigenbelang."
        ),
        created_at=now - timedelta(hours=11),
    )
    db.session.add(p4_r1)
    db.session.flush()

    p4_r2 = Post(
        thread_id=t4.id, user_id=jan.id, parent_id=p4_r1.id,
        author_name='Jan Hofman (demo)', author_username='jan_h', author_role='member', author_age=52,
        source_lang='nl', vote_count=8, is_demo=True,
        body=(
            "Ik ben voor een zo objectief mogelijke drempel, maar Fatima's punt over "
            "politieke blokkades is reëel. Misschien helpt een 'kandidaatstatus' — zoals "
            "de EU dat ook kent.\n\n"
            "Landen die aan de minimumscore voldoen krijgen direct handelsprivileges, ook "
            "als ze nog niet volledig lid zijn. Dat geeft een incentive zonder dat je "
            "vastloopt in politieke onderhandelingen over volwaardig lidmaatschap."
        ),
        created_at=now - timedelta(hours=4),
    )
    db.session.add(p4_r2)

    db.session.commit()


def _thread_list(closed=False):
    last_post_sq = (
        db.session.query(Post.thread_id, func.max(Post.created_at).label('last_at'))
        .group_by(Post.thread_id)
        .subquery()
    )
    rows = (
        Thread.query
        .filter(Thread.is_closed == closed)
        .outerjoin(last_post_sq, Thread.id == last_post_sq.c.thread_id)
        .add_columns(last_post_sq.c.last_at)
        .order_by(last_post_sq.c.last_at.desc().nulls_last(), Thread.created_at.desc())
        .all()
    )
    # Fase D: wat voor deze lezer uit het gesprek is (verplaatst of verborgen)
    # telt niet mee, en een gesprek met zo'n openingsbericht staat er niet in.
    removed, hidden_threads = conduct.removed_post_ids(current_user)
    # Fase E: publieke voorstellen waarvan de fase is afgelopen schuiven door
    # (lichte guard: de voorstellen zijn al geladen, geen extra query).
    from app import proposals
    proposals.advance_loaded([thread.proposal for thread, _ in rows if thread.proposal])
    # Eén query voor de berichten van alle gesprekken (geen query per gesprek);
    # alleen id, gesprek en tijdstip, meer is voor het overzicht niet nodig.
    thread_ids = [thread.id for thread, _ in rows]
    visible_times = {}
    if thread_ids:
        for post_id, thread_id, created_at in (
                db.session.query(Post.id, Post.thread_id, Post.created_at)
                .filter(Post.thread_id.in_(thread_ids), or_(Post.kind.is_(None), Post.kind != FACT_KIND))
                .order_by(Post.created_at, Post.id)):
            if post_id not in removed:
                visible_times.setdefault(thread_id, []).append(created_at)
    # One query for the translated titles and eyebrows of the whole list.
    content_i18n.preload([thread for thread, _ in rows], 'eyebrow', *Thread.TITLE_FIELDS)
    result = []
    # Events step 1d: the conversations of issues of an event that is not shared stay out of the list.
    from app import events
    hidden_threads = set(hidden_threads) | events.hidden_thread_ids()
    for thread, _ in rows:
        if thread.id in hidden_threads:
            continue
        times = visible_times.get(thread.id, [])
        result.append({
            'thread': thread,
            'reply_count': len(times),
            'last_time_ago': time_ago(times[-1]) if times else None,
        })
    return result


@forum_bp.route('/forum')
def forum():
    return render_template('forum/index.html', threads=_thread_list(closed=False))


@forum_bp.route('/forum/gesloten')
@login_required
def forum_gesloten():
    if not current_user.can_moderate():
        abort(403)
    return render_template('forum/closed.html', threads=_thread_list(closed=True))


@forum_bp.route('/forum/<int:thread_id>', methods=['GET', 'POST'])
# Rate limits alleen op POST (reageren) en alleen voor ingelogde gebruikers:
# een anonieme POST doet niets (zie hieronder), net zoals @login_required
# op /feedback en /uitnodiging anoniem verkeer buiten de limiter houdt. De
# GET van de threadpagina blijft publiek, dus @login_required kan hier niet.
#
# Volgorde zoals bij /uitnodiging: smalste limiet (per gebruiker) dichtst
# bij def, bredere (per IP) erboven. Flask-Limiter stopt bij de eerste
# overschrijding, dus een verzoek dat al op de per-gebruiker-limiet stuk
# loopt, verhoogt de per-IP-teller niet meer. Persistente SQL-opslag, zie
# app/rate_limit_storage.py.
@limiter.limit("100 per hour", methods=["POST"],
               exempt_when=lambda: not current_user.is_authenticated)
@limiter.limit("5 per minute", methods=["POST"],
               key_func=lambda: f"forum-reply-user-{current_user.get_id()}",
               exempt_when=lambda: not current_user.is_authenticated)
def forum_thread(thread_id):
    if request.method == 'GET':
        from app import notifications
        notifications.mark_read_for_thread(current_user, thread_id)   # step M1, before anything is loaded
    thread = Thread.query.get_or_404(thread_id)
    reply_form = ForumReplyForm()
    if request.method == 'POST' and current_user.is_authenticated and not thread.is_closed:
        _abort_if_thread_removed(thread)
        if not current_user.can_contribute():
            return _rules_first_redirect()
        # Polijstronde P4: bij een vraagstuk alleen als het platform open is
        # (online vanaf het geplande begin, event op de eventdagen).
        if thread.proposal is None:
            from app import facts, issues
            issue = facts.issue_for_thread(thread.id)
            if issue is not None and not issues.is_open_now(issue):
                flash(gettext('The platform is not open for contributions to this issue right now.'), 'error')
                return redirect(url_for('issues.show', issue_id=issue.id))
        # CSRF, zelfde aanpak als /feedback: leeg FlaskForm, 400 bij een
        # ontbrekend of ongeldig token. Geen honeypot: reageren vereist login.
        if not reply_form.validate_on_submit():
            abort(400)
        body      = request.form.get('body', '').strip()
        parent_id = request.form.get('parent_id', type=int)
        anchor    = 'composer'
        # parent_id komt uit de form en moet daadwerkelijk bij dit thread_id
        # horen — anders kan een reply-koppeling naar een post in een ander
        # thread wijzen (geen IDOR, alle posts zijn al publiek, maar wel een
        # corrupte reply-boomstructuur).
        parent = Post.query.filter_by(id=parent_id, thread_id=thread_id).first() if parent_id is not None else None
        dialogue = dialogue_on()
        # PROPOSAL_DIALOGUE: the proposal of the parent's branch (worked out
        # from the parent, never from the form), and the proposal page the
        # form says it comes from; they must be the same proposal.
        parent_proposal = _proposal_of(parent) if parent is not None else None
        from_proposal = (_reply_proposal(thread, request.form.get('issue_proposal_id', type=int))
                         if dialogue else None)
        if dialogue and from_proposal is not None and not _proposal_visible(from_proposal):
            abort(404)
        if parent is not None and (parent.is_fact or conduct.is_removed_for(parent, current_user)):
            # een feit, of uit het gesprek voor deze lezer: alsof hij niet bestaat
            parent = None
        elif parent is not None and not dialogue and parent_proposal is not None:
            # een reactie bij een voorstel (die staat niet in de discussie)
            parent = None
        elif parent is not None and dialogue and (
                (parent_proposal.id if parent_proposal else None) != (from_proposal.id if from_proposal else None)):
            # a reply in the discussion of a proposal only from the page of that
            # proposal; one in the discussion of the issue only from there
            parent = None
        if parent is not None and parent.user_id == current_user.id:
            # Punt 7: niet reageren op je eigen bericht (de knop is ook verborgen).
            flash(
                gettext('You cannot reply to your own post.'),
                'error'
            )
            if dialogue and parent_proposal is not None:
                return redirect(post_url(parent))
            # Polijststap P7: vanuit de cockpit terug naar de cockpit.
            return redirect(_issue_post_url(request.form.get('return_to', type=int), thread, parent)
                            or url_for('forum.forum_thread', thread_id=thread_id) + f'#post-{parent.id}')
        if parent_id is not None and parent is None:
            flash(
                gettext('Invalid reply: the post you are replying to does not exist in this conversation.'),
                'error'
            )
            if from_proposal is not None:
                return redirect(url_for('issues.proposal', issue_id=from_proposal.issue_id,
                                        proposal_id=from_proposal.id) + '#reacties')
            return redirect(url_for('forum.forum_thread', thread_id=thread_id) + '#composer')
        # Afbeeldingen bijvoegen kan niet meer (testronde punt 5); bestaande
        # afbeeldingen bij oude berichten blijven zichtbaar.
        if body:
            post = Post(
                thread_id=thread_id,
                user_id=current_user.id,
                author_name=(f'{current_user.first_name} {current_user.last_name}'
                             if current_user.first_name else ''),
                author_username=current_user.username,
                author_role='member',
                body=body or None,
                source_lang=i18n.current(),
                parent_id=parent_id,
            )
            # Polijstronde P5: een reactie bij een voorstel van het vraagstuk
            # van dit gesprek, met de versie waarop ze slaat.
            if dialogue and parent is not None:
                # A reply goes with the proposal and the version of the top
                # reaction of its branch: it stays with the version where the
                # conversation began (none in old data: then the current one).
                linked = parent_proposal
                top = _proposal_top(parent) if linked is not None else None
                if top is not None:
                    post.issue_proposal_id = top.issue_proposal_id
                    post.proposal_version = top.proposal_version
            else:
                linked = _reply_proposal(thread, request.form.get('issue_proposal_id', type=int))
                if linked is not None:
                    from app import issue_proposals
                    post.issue_proposal_id = linked.id
                    post.proposal_version = issue_proposals.current_version(linked)
            db.session.add(post)
            # Notifications step 3a-1: the author of the post replied to hears
            # about it (in the app). A top-level post notifies nobody.
            if parent is not None and parent.user_id is not None and parent.user_id != current_user.id:
                from app import notifications
                db.session.flush()
                notifications.notify(db.session.get(User, parent.user_id), 'reactie', thread_id=thread_id,
                                     post_id=post.id, actor_id=current_user.id)
            elif parent is None and linked is not None:
                # PROPOSAL_DIALOGUE: a first-level reaction at a proposal, to its maker.
                from app import notifications
                db.session.flush()
                notifications.notify_reaction(linked, post, current_user.id)
            db.session.commit()
            # Fase E, stap 5b: wie meedoet aan een publiek voorstel gaat het volgen.
            if thread.proposal is not None:
                from app import digest
                if digest.auto_follow(thread.proposal, current_user) is not None:
                    db.session.commit()
            # Kwaliteit (fase C1): AI-suggestie op de achtergrond, best-effort.
            quality.schedule_judgement(post.id)
            # Naar de weergave waar de nieuwe reactie staat (ook voorbij niveau 4);
            # vanuit de cockpit van een vraagstuk terug naar de cockpit, vanaf
            # een voorstel terug naar het voorstel.
            if linked is not None and dialogue:
                return redirect(post_url(post))   # the proposal page, or the branch view past level 4
            if linked is not None and request.form.get('return_proposal') == '1':
                return redirect(url_for('issues.proposal', issue_id=linked.issue_id, proposal_id=linked.id)
                                + f'#post-{post.id}')
            return redirect(_issue_post_url(request.form.get('return_to', type=int), thread, post)
                            or post_url(post))
        return redirect(url_for('forum.forum_thread', thread_id=thread_id) + f'#{anchor}')

    return _render_thread(thread)


# ── Gelaagde weergave (threading) ─────────────────────────────────────────
# Niveau 1 is het openingsbericht; reacties zijn niveau 2, 3 en 4. Reacties
# op het hoogste niveau (via de composer onderaan, zonder parent) horen ook
# op niveau 2, onder het openingsbericht. Dieper dan niveau 4 wordt niet
# ingesprongen: onder een niveau-4-bericht staat een doorlink naar een eigen
# weergave (forum_branch) met dat bericht als niveau 1, met dezelfde regels.

def _tree(all_posts):
    """(openingsbericht of None, kinderen per post-id) voor de weergave."""
    children = {}
    for p in all_posts:
        if p.parent_id is not None:
            children.setdefault(p.parent_id, []).append(p)
    op = next((p for p in all_posts if p.is_op), None)
    if op is not None:
        extra = [p for p in all_posts if p.parent_id is None and p.id != op.id]
        if extra:
            children[op.id] = sorted(children.get(op.id, []) + extra, key=lambda x: (x.created_at, x.id))
    for kids in children.values():
        kids.sort(key=lambda x: (x.created_at, x.id))
    return op, children


def _full_level(post):
    """Niveau van een bijdrage in de volledige weergave (openingsbericht = 1)."""
    chain = [post]
    seen = {post.id}
    while chain[-1].parent_id is not None:
        parent = db.session.get(Post, chain[-1].parent_id)
        if parent is None or parent.id in seen:
            break
        chain.append(parent)
        seen.add(parent.id)
    root = chain[-1]
    return len(chain) if root.is_op else len(chain) + 1, chain


def post_url(post):
    """Waar een bijdrage staat: in het gesprek zelf (niveau 1 tot 4), of in de
    doorlinkweergave van zijn voorouder op niveau 4, 7, 10, ... (die daar
    niveau 1 is, zodat de bijdrage op niveau 2 tot 4 valt)."""
    if not post.is_op and not post.is_fact:
        proposal = _proposal_of(post)
        if proposal is not None and dialogue_on():
            # PROPOSAL_DIALOGUE: the reactions at a proposal are replies to the
            # proposal (level 2), as those to an opening post; past level 4 the
            # branch view, as in the discussion of the issue.
            level, chain = _full_level(post)
            if level > MAX_LEVEL:
                return _branch_url(post, level, chain)
        if proposal is not None:
            return (url_for('issues.proposal', issue_id=proposal.issue_id, proposal_id=proposal.id)
                    + f'#post-{post.id}')
    level, chain = _full_level(post)
    if post.is_op or level <= MAX_LEVEL:
        return url_for('forum.forum_thread', thread_id=post.thread_id) + f'#post-{post.id}'
    return _branch_url(post, level, chain)


def _branch_url(post, level, chain):
    """The branch view of the ancestor of a post on level 4, 7, 10, ... (that is
    level 1 there, so the post falls on level 2 to 4)."""
    root_level = MAX_LEVEL + (MAX_LEVEL - 1) * ((level - MAX_LEVEL - 1) // (MAX_LEVEL - 1))
    root = chain[level - root_level]
    return url_for('forum.forum_branch', thread_id=post.thread_id, post_id=root.id) + f'#post-{post.id}'


def without_proposal_branches(posts):
    """De berichten zonder de reacties bij een voorstel: een bericht met een
    issue_proposal_id valt weg, en daarmee ook alle reacties eronder (op elk
    niveau), zodat een tak bij een voorstel niet in de discussie lekt."""
    by_id = {p.id: p for p in posts}
    tied = {}

    def is_tied(post):
        chain = []
        while post is not None and post.id not in tied:
            if post.issue_proposal_id is not None:
                tied[post.id] = True
                break
            chain.append(post)
            post = by_id.get(post.parent_id) if post.parent_id is not None else None
        result = tied.get(post.id, False) if post is not None else False
        for p in chain:
            tied[p.id] = result
        return result

    return [p for p in posts if not is_tied(p)]


def _proposal_of(post):
    """Het voorstel waar deze reactie (of de tak waarin ze staat) bij hoort, of None."""
    seen = set()
    while post is not None and post.id not in seen:
        if post.issue_proposal_id is not None:
            from app.models import IssueProposal
            return db.session.get(IssueProposal, post.issue_proposal_id)
        seen.add(post.id)
        post = db.session.get(Post, post.parent_id) if post.parent_id is not None else None
    return None


def _reply_proposal(thread, proposal_id):
    """Polijstronde P5: het voorstel waarbij een reactie hoort, alleen als
    het bij het vraagstuk van dit gesprek hoort; anders None."""
    if proposal_id is None:
        return None
    from app.models import IssueProposal
    proposal = db.session.get(IssueProposal, proposal_id)
    if proposal is None or proposal.issue is None or proposal.issue.thread_id != thread.id:
        return None
    return proposal


def _proposal_top(post):
    """The top-most post with an issue_proposal_id in the branch of this post
    (the reaction where the conversation at the proposal began), or None."""
    top, seen = None, set()
    while post is not None and post.id not in seen:
        if post.issue_proposal_id is not None:
            top = post
        seen.add(post.id)
        post = db.session.get(Post, post.parent_id) if post.parent_id is not None else None
    return top


def _proposal_visible(proposal):
    """May the reader see this proposal (and so its discussion)? The issue
    (an event the reader may not see: 404 from events.check_view) and a hidden
    proposal, only for whoever may hide it, as on the proposal page."""
    from app import events, issues
    if proposal.issue is None:
        return False
    events.check_view(proposal.issue, current_user)
    return not proposal.is_hidden or issues.can_hide_proposal(current_user, proposal)


def _issue_post_url(issue_id, thread, post):
    """De plek van een reactie in de cockpit van het vraagstuk bij dit gesprek,
    of None (geen of een ander vraagstuk, of dieper dan de cockpit toont)."""
    if issue_id is None:
        return None
    from app.models import Issue
    issue = db.session.get(Issue, issue_id)
    if issue is None or issue.thread_id != thread.id:
        return None
    url = post_url(post)
    if not url.startswith(url_for('forum.forum_thread', thread_id=thread.id) + '#'):
        return None
    return url_for('issues.show', issue_id=issue.id) + f'#post-{post.id}'


def thread_issue(thread):
    """Step 1o3 (B1): the issue a conversation belongs to (its own discussion,
    or the conversation of a proposal's issue), or None for a plain one."""
    from app import facts
    issue = facts.issue_for_thread(thread.id)
    if issue is None and getattr(thread, 'proposal', None) is not None:
        issue = getattr(thread.proposal, 'issue', None)
    return issue


def post_back(post):
    """Step 1o3 (B1): the page of a contribution for the link back on its
    quality page: ('proposal', proposal, url), ('issue', issue, url) or
    ('thread', thread, url)."""
    url = post_url(post)
    if not post.is_op and not post.is_fact:
        proposal = _proposal_of(post)
        if proposal is not None:
            return 'proposal', proposal, url
    issue = thread_issue(post.thread)
    if issue is not None:
        return 'issue', issue, url_for('issues.show', issue_id=issue.id) + f'#post-{post.id}'
    return 'thread', post.thread, url


@forum_bp.app_context_processor
def _inject_post_url():
    return {'post_url': post_url, 'post_back': post_back, 'thread_issue': thread_issue}


def _abort_if_thread_removed(thread):
    """Fase D: is het openingsbericht verplaatst of verborgen, dan is het hele
    gesprek weg voor anderen; de auteur en moderators zien het wel. Voor het
    reageren; de weergave doet dezelfde controle in _render_thread."""
    op = next((p for p in thread.posts if p.is_op), None)
    if op is not None and conduct.is_removed_for(op, current_user):
        abort(404)


@forum_bp.route('/forum/<int:thread_id>/tak/<int:post_id>')
def forum_branch(thread_id, post_id):
    """Doorlinkweergave: een bijdrage (in de volledige weergave op niveau 4)
    als nieuwe bovenkant, met de telling weer vanaf 1."""
    thread = Thread.query.get_or_404(thread_id)
    if dialogue_on():
        root = Post.query.filter_by(id=post_id, thread_id=thread.id).first()
        proposal = _proposal_of(root) if root is not None and not root.is_fact else None
        if proposal is not None:
            return _render_proposal_branch(thread, proposal, root.id)
    return _render_thread(thread, branch_root_id=post_id)


def _render_thread(thread, branch_root_id=None):
    """De gesprekspagina (of een tak)."""
    # One query for the issue: the link back (step 1o3) and the buttons to contribute (step 1o5).
    issue = thread_issue(thread)
    own = issue if issue is not None and issue.thread_id == thread.id else None
    return render_template('forum/thread.html', page_issue=issue, **_thread_context(thread, branch_root_id, issue=own))


def _render_proposal_branch(thread, proposal, root_id):
    """PROPOSAL_DIALOGUE: a branch of the discussion of a proposal past level 4,
    with one link back, to the proposal. Not for whoever may not see the
    proposal (an event the reader may not see, a hidden proposal)."""
    if not _proposal_visible(proposal):
        abort(404)
    _abort_if_thread_removed(thread)
    ctx = _thread_context(thread, root_id, proposal=proposal)
    return render_template('forum/thread.html', page_issue=proposal.issue, back_proposal=proposal, **ctx)


def _contrib_open(issue):
    """Step 1o5: may one contribute to this issue now (None: a plain conversation)?"""
    from app import issues
    return issue is None or issues.is_open_now(issue)


DISCUSSION_ORDERS = ('beste', 'tijd')
BEST_FROM = 10   # Step 1t (D4): from this many contributions on, Best is the default


def discussion_sort(asked, count):
    """The order of a discussion: the reader's choice in the address, else
    Time below BEST_FROM contributions and Best from there."""
    if asked in DISCUSSION_ORDERS:
        return asked
    return 'beste' if count >= BEST_FROM else 'tijd'


def best_order(posts, quality_awards, conduct_cases, stance_counts, viewer):
    """Step 1t (D2, decision Gerhard): first the contributions with a mark of
    quality, then those without; in both groups the most agree minus disagree
    on top; at an equal score the newest first."""
    def marked(p):
        qa = quality_awards.get(p.id)
        case = (conduct_cases or {}).get(p.id)
        return bool(qa and qa.status == 'toegekend' and not p.is_deleted_body
                     and not (case is not None and case.removes_from_thread))

    def key(p):
        c = stance_counts.get(p.id) or {}
        return (0 if marked(p) else 1, -(c.get('eens', 0) - c.get('oneens', 0)),
                -(p.created_at.timestamp() if p.created_at else 0), -p.id)
    return sorted(posts, key=key)


def dialogue_on():
    """The dialogue at a proposal (PROPOSAL_DIALOGUE): replies, branches and
    Best or Time at a proposal, as in the discussion of the issue."""
    from app import tenants
    return bool(tenants.setting('PROPOSAL_DIALOGUE'))


def proposal_branches(posts, proposal_id):
    """The posts of the discussion of one proposal: a post with this
    issue_proposal_id and everything under it, on every level (the
    complement of without_proposal_branches for one proposal)."""
    by_id = {p.id: p for p in posts}
    owner = {}

    def of(post):
        chain = []
        while post is not None and post.id not in owner:
            if post.issue_proposal_id is not None:
                owner[post.id] = post.issue_proposal_id
                break
            chain.append(post)
            post = by_id.get(post.parent_id) if post.parent_id is not None else None
        result = owner.get(post.id) if post is not None else None
        for p in chain:
            owner[p.id] = result
        return result

    return [p for p in posts if not p.is_fact and of(p) == proposal_id]


def _discussion_lookups(everything, all_posts):
    """What a discussion shows next to its posts, in a fixed number of queries
    whatever its size: the marks of quality, the conduct cases (and so what is
    moved or hidden for this reader), agree and disagree, the reader's own
    choices and open reports, and the own fresh posts that wait for a judgement.
    One place for the discussion of an issue and for that of a proposal."""
    all_ids = [p.id for p in all_posts]
    every_id = [p.id for p in everything]
    posts_by_id = {p.id: p for p in everything}
    # Kwaliteit is alleen een beloning: niets wordt op kwaliteit verborgen.
    quality_awards = {a.post_id: a for a in
                      QualityAward.query.filter(QualityAward.post_id.in_(every_id)).all()} if every_id else {}
    # Fase D: gedragsregels. Voor anderen is een verplaatste bijdrage een
    # verwijzing naar de achtergrondpagina en een verborgen bijdrage weg (of
    # een neutrale placeholder als er zichtbare reacties onder staan). De
    # auteur en moderators zien ze gemarkeerd met de reden.
    conduct_cases = conduct.cases_for(every_id)
    removed_ids = {pid for pid, case in conduct_cases.items()
                   if conduct.removed_for(posts_by_id[pid], case, current_user)}
    moved_ids = {pid for pid in removed_ids if conduct_cases[pid].action == 'verplaatst'}
    return dict(all_ids=all_ids, every_id=every_id, posts_by_id=posts_by_id, quality_awards=quality_awards,
                conduct_cases=conduct_cases, removed_ids=removed_ids, moved_ids=moved_ids,
                hidden_ids=removed_ids - moved_ids)


def _reader_lookups(everything, lk):
    """The reader's own side of a discussion (after the tree is known): open
    reports on contributions and marks, agree or disagree, and the own fresh
    contributions that wait for their judgement (point 8)."""
    quality_awards, every_id, all_ids = lk['quality_awards'], lk['every_id'], lk['all_ids']
    my_quality_reports = set()
    if current_user.is_authenticated and quality_awards:
        my_quality_reports = {r.award_id for r in QualityReport.query.filter(
            QualityReport.reporter_id == current_user.id,
            QualityReport.award_id.in_([a.id for a in quality_awards.values()]),
            QualityReport.decision.is_(None)).all()}
    my_reported_ids = set()
    if current_user.is_authenticated and every_id:
        my_reported_ids = {r.post_id for r in PostReport.query.filter(
            PostReport.reporter_id == current_user.id,
            PostReport.post_id.in_(every_id),
            PostReport.decision.is_(None)).all()}
    my_stances = {}
    if current_user.is_authenticated and all_ids:
        my_stances = {
            pl.post_id: pl.stance for pl in
            PostLike.query.filter(
                PostLike.post_id.in_(all_ids),
                PostLike.user_id == current_user.id
            ).all()
        }
    # Punt 8: eigen, verse bijdragen zonder oordeel worden gepold tot het
    # (best-effort) oordeel er is. Ouder dan 2 minuten: niet meer wachten.
    poll_ids = set()
    if current_user.is_authenticated:
        fresh = datetime.utcnow() - timedelta(minutes=2)
        # Ook na een bewerking (edited_at): dan loopt de beoordeling opnieuw.
        poll_ids = {p.id for p in everything
                    if p.user_id == current_user.id and p.id not in quality_awards and not p.is_demo
                    and not p.is_deleted_body
                    and (p.edited_at or p.created_at) and (p.edited_at or p.created_at) >= fresh}
    return dict(my_quality_reports=my_quality_reports, my_reported_ids=my_reported_ids,
                my_stances=my_stances, poll_ids=poll_ids)


def _branch_counts(top_posts, tree_children, removed_ids, hidden_ids):
    """Aantal zichtbare onderliggende reacties per bericht (alle niveaus), voor
    "n reacties verborgen" en de doorlink, en het aantal dat iets toont: zichtbaar,
    of een verwijzing naar de achtergrondpagina, of een placeholder boven
    zichtbare reacties. Breedte-eerst, zonder recursie."""
    order, queue = [], deque(top_posts)
    while queue:
        p = queue.popleft()
        order.append(p)
        queue.extend(tree_children.get(p.id, []))
    descendant_counts = {}
    for p in reversed(order):
        descendant_counts[p.id] = sum((0 if c.id in removed_ids else 1) + descendant_counts.get(c.id, 0)
                                      for c in tree_children.get(p.id, []))
    shown_counts = {}
    for p in reversed(order):
        shown_counts[p.id] = sum(
            (0 if (c.id in hidden_ids and not descendant_counts.get(c.id)) else 1) + shown_counts.get(c.id, 0)
            for c in tree_children.get(p.id, []))
    return descendant_counts, shown_counts


def _thread_context(thread, branch_root_id=None, issue=None, proposal=None, version_numbers=None):
    """De templatecontext van de discussie (de gesprekspagina, een tak of de
    cockpit van een vraagstuk). De berichten en de handhavingsgegevens worden
    hier één keer opgehaald en overal hergebruikt.

    With a proposal (PROPOSAL_DIALOGUE): the discussion of that proposal
    instead, with the same rules (levels, counts, marks, conduct, agree and
    disagree, the order). On its page (no branch_root_id) the top reactions are
    split per version (version_numbers, oldest first): proposal_versions, each
    with its own top posts, order and count; the current (last) version sorts
    on Best or Time, earlier ones on Time."""
    # Fase E: een publiek voorstel waarvan de fase is afgelopen schuift door
    # (het voorstel is al met het gesprek geladen, dus normaal geen query).
    if thread.proposal is not None:
        from app import proposals
        proposals.advance_loaded([thread.proposal])
    reply_form = ForumReplyForm()
    # Eén query voor alle bijdragen; de feiten (fase E) staan in een eigen
    # blok en buiten de discussieboom, de tellingen en eens/oneens.
    everything = Post.query.filter_by(thread_id=thread.id).order_by(Post.created_at).all()
    content_i18n.preload(everything, 'body', 'fact_title')  # one query for the translations on this page
    if proposal is None:
        # Discussie stap 2: reacties bij een voorstel (en wat eronder hangt) staan
        # alleen bij dat voorstel, niet in de gedeelde discussie van het vraagstuk.
        everything = without_proposal_branches(everything)
    else:
        everything = proposal_branches(everything, proposal.id)
    facts = [p for p in everything if p.is_fact]
    all_posts = [p for p in everything if not p.is_fact]
    op, tree_children = _tree(all_posts)
    lk = _discussion_lookups(everything, all_posts)
    posts_by_id, quality_awards, conduct_cases = lk['posts_by_id'], lk['quality_awards'], lk['conduct_cases']
    removed_ids, moved_ids, hidden_ids = lk['removed_ids'], lk['moved_ids'], lk['hidden_ids']
    branch_root = None
    if branch_root_id is not None:
        branch_root = posts_by_id.get(branch_root_id)
        if branch_root is None or branch_root.is_fact:
            abort(404)

    # Een verplaatst of verborgen openingsbericht verbergt het hele gesprek
    # voor anderen (zelfde regel als _abort_if_thread_removed, zonder extra query's).
    if op is not None and op.id in removed_ids:
        abort(404)

    # Step 1r (F): the discussion of an issue (the cockpit, the enlarged
    # conversation and the conversation page) starts with the replies: the
    # opening post is the intro, which stays only under the title. Replies to
    # it stay; they keep their level (level_offset) for the link "Continue".
    # The reactions at a proposal are replies to the proposal, so they start at
    # level 2 as well.
    drop_op = op is not None and branch_root is None and issue is not None
    if branch_root is not None:
        top_posts = [branch_root]
    elif drop_op:
        top_posts = list(tree_children.get(op.id, []))
    elif op is not None:
        top_posts = [op]
    else:  # geen openingsbericht (oude data, of een voorstel): de hoofdberichten zelf bovenaan
        top_posts = [p for p in all_posts if p.parent_id is None]

    # Step 1t (D, docs/design/discussie-sorteren.html): the order of the first
    # replies, Best or Time; replies to them stay in the order of posting.
    stance_counts = _stance_counts(lk['all_ids'])
    proposal_versions = None
    if proposal is not None and branch_root is None:
        proposal_versions = _proposal_version_rows(top_posts, tree_children, version_numbers or [1],
                                                   lk, stance_counts)
        discussion_order = proposal_versions[-1]['order']
    else:
        discussion_count = sum(1 for p in all_posts if p.id not in removed_ids and not p.is_op)
        discussion_order = discussion_sort(request.args.get('sorteer'), discussion_count)
    if branch_root is None and proposal is None and discussion_order == 'beste':
        firsts = top_posts if (drop_op or op is None) else tree_children.get(op.id, [])
        ranked = best_order(firsts, quality_awards, conduct_cases, stance_counts, current_user)
        if drop_op or op is None:
            top_posts = ranked
        else:
            tree_children = dict(tree_children)
            tree_children[op.id] = ranked

    descendant_counts, shown_counts = _branch_counts(top_posts, tree_children, removed_ids, hidden_ids)
    if branch_root is not None and branch_root.id in hidden_ids and not descendant_counts.get(branch_root.id):
        abort(404)

    # Stemmen (fase E, stap 4): alleen in de stemfase de tussenstand en je eigen stem.
    # Stap 5c: loopt er een extra publieke ronde, dan gaat het stemmen daarover.
    vote_tally, vote_mine, vote_round = None, None, None
    if thread.proposal is not None and proposal is None:
        from app import proposals
        vote_round = thread.proposal.open_round
        if vote_round is not None:
            vote_tally = proposals.round_tally(vote_round)
            vote_mine = proposals.my_round_vote(vote_round, current_user)
        elif thread.proposal.phase == 'stemmen':
            vote_tally = proposals.tally(thread.proposal)
            vote_mine = proposals.my_vote(thread.proposal, current_user)
    # Feitenblok (fase E): fouten en ingevulde waarden van een geweigerd feit (PRG).
    fact_errors, fact_data = (_pop_form_state(f'feit-{thread.id}') if thread.proposal and proposal is None
                              else ({}, {}))
    # Herontwerp stap 3: nuttig en betwisten op de feiten.
    from app import facts as fact_signals
    fact_ids = [f.id for f in facts]
    reader = _reader_lookups(everything, lk)
    return dict(
        thread=thread,
        reply_form=reply_form,
        posts=[p for p in all_posts if p.id not in removed_ids],  # zichtbare tellingen
        poll_ids=reader['poll_ids'],
        facts=facts,
        vote_tally=vote_tally,
        vote_mine=vote_mine,
        vote_round=vote_round,
        round_max_days=_round_max_days(thread),
        visible_fact_count=sum(1 for f in facts if f.id not in removed_ids),
        fact_errors=fact_errors,
        fact_data=fact_data,
        fact_marks=fact_signals.marked_ids(fact_ids) if proposal is None else set(),  # polijstronde P2: het kwaliteitsmerk
        fact_my_disputed=fact_signals.my_disputed(fact_ids, current_user) if proposal is None else set(),
        conduct_cases=conduct_cases,
        moved_ids=moved_ids,
        hidden_ids=hidden_ids,
        top_posts=top_posts,
        discussion_order=discussion_order,
        discussion_sortable=branch_root is None,
        level_offset=1 if (drop_op or (proposal is not None and branch_root is None)) else 0,
        tree_children=tree_children,
        branch_root=branch_root,
        posts_by_id=posts_by_id,
        descendant_counts=descendant_counts,
        shown_counts=shown_counts,
        max_level=MAX_LEVEL,
        stance_counts=stance_counts,
        my_stances=reader['my_stances'],
        quality_awards=quality_awards,
        my_quality_reports=reader['my_quality_reports'],
        my_reported_ids=reader['my_reported_ids'],
        auto_translate=_auto_translate(),
        # Step 1o5 (T13, R5): while the platform of the issue is closed (an event
        # between its days, an online issue before its start) no buttons to contribute.
        contrib_open=_contrib_open(issue if proposal is None else proposal.issue),
        proposal_versions=proposal_versions,
        reply_proposal=proposal.id if proposal is not None else None,
        **(_live_context(thread, branch_root, discussion_order) if proposal is None else {'live_url': None}),
    )


def _proposal_version_rows(top_posts, tree_children, numbers, lk, stance_counts):
    """The discussion of a proposal per version, oldest first: each top
    reaction goes with the version it was made on (a reaction without a known
    version, from older data, with the current one), and its replies with it.
    [{'number', 'top_posts', 'order', 'count'}]; count is every visible
    contribution in it, replies included. The current version sorts on Best or
    Time (the reader's choice, else the default of the discussion), earlier
    versions always on Time."""
    newest = numbers[-1]
    groups = {n: [] for n in numbers}
    for post in top_posts:
        groups[post.proposal_version if post.proposal_version in groups else newest].append(post)
    removed_ids = lk['removed_ids']
    rows = []
    for n in numbers:
        tops = groups[n]
        count, queue = 0, deque(tops)
        while queue:
            p = queue.popleft()
            count += 0 if p.id in removed_ids else 1
            queue.extend(tree_children.get(p.id, []))
        order = discussion_sort(request.args.get('sorteer'), count) if n == newest else 'tijd'
        if order == 'beste':
            tops = best_order(tops, lk['quality_awards'], lk['conduct_cases'], stance_counts, current_user)
        rows.append({'number': n, 'top_posts': tops, 'order': order, 'count': count})
    return rows


# ── Step 1t2 (B): the discussion refreshes by itself ──────────────────────────

def _live_context(thread, branch_root, order):
    """For a signed in reader of a whole discussion (not a branch): the address
    the page asks, the moment of loading (for the blue dot) and the ETag of what
    is on the page now, so the first question is already answered with 304."""
    if not current_user.is_authenticated or branch_root is not None:
        return {'live_url': None}
    since = datetime.utcnow().replace(microsecond=0).isoformat()
    return {'live_url': url_for('forum.discussion_live', thread_id=thread.id, sorteer=order, sinds=since),
            'live_since': since, 'live_etag': discussion_etag(thread.id, order, since)}


def discussion_etag(thread_id, order, since):
    """Step 1t2 (B2): the state of a discussion in one indexed query: the
    contributions (number, highest id, last edit, deleted ones), agree and
    disagree (number, agree, highest id) and the conduct cases (number, removed,
    last action, last restore). Together with the reader, the language, the
    order and the moment of loading it is the ETag."""
    import hashlib
    from sqlalchemy import case, select
    from app.models import ConductCase, REMOVING_ACTIONS
    in_thread = select(Post.id).where(Post.thread_id == thread_id).scalar_subquery()
    def one(col, model, where):
        return select(col).select_from(model).where(where).scalar_subquery()
    likes = PostLike.post_id.in_(in_thread)
    cases = ConductCase.post_id.in_(in_thread)
    row = db.session.query(
        one(func.count(Post.id), Post, Post.thread_id == thread_id),
        one(func.max(Post.id), Post, Post.thread_id == thread_id),
        one(func.max(Post.edited_at), Post, Post.thread_id == thread_id),
        one(func.sum(case((Post.body == Post.DELETED_BODY, 1), else_=0)), Post, Post.thread_id == thread_id),
        one(func.count(PostLike.id), PostLike, likes),
        one(func.sum(case((PostLike.stance == 'eens', 1), else_=0)), PostLike, likes),
        one(func.max(PostLike.id), PostLike, likes),
        one(func.count(ConductCase.id), ConductCase, cases),
        one(func.sum(case((ConductCase.action.in_(REMOVING_ACTIONS), 1), else_=0)), ConductCase, cases),
        one(func.max(ConductCase.acted_at), ConductCase, cases),
        one(func.max(ConductCase.restored_at), ConductCase, cases),
    ).one()
    parts = [str(current_user.get_id()), str(i18n.current()), str(order), str(since)] + [str(v) for v in row]
    return 'd' + hashlib.sha256('|'.join(parts).encode()).hexdigest()[:32]


@forum_bp.route('/forum/<int:thread_id>/live')
# Per signed in reader: every 5 seconds is 12 a minute, plus a check on coming back to the tab.
@limiter.limit("30 per minute", key_func=lambda: f"discussion-live-user-{current_user.get_id()}",
               exempt_when=lambda: not current_user.is_authenticated)
def discussion_live(thread_id):
    """Step 1t2 (B): whether the discussion changed since the page asked last.
    Nothing changed: 304 with an empty body, after one query. Otherwise the
    tree as the page would show it now (forum/_tree.html); the page puts new
    contributions in place, updates agree and disagree and removes what is gone,
    without moving anything (the script in forum/_live_discussion.html)."""
    if not current_user.is_authenticated:
        return ('', 204)
    order = request.args.get('sorteer') if request.args.get('sorteer') in DISCUSSION_ORDERS else 'tijd'
    since_raw = (request.args.get('sinds') or '')[:19]
    try:
        since = datetime.fromisoformat(since_raw)
    except ValueError:
        abort(400)
    etag = discussion_etag(thread_id, order, since_raw)
    if request.if_none_match.contains(etag):
        resp = current_app.response_class(status=304)
        resp.set_etag(etag)
        resp.headers['Cache-Control'] = 'private, no-cache'
        return resp
    thread = Thread.query.get_or_404(thread_id)
    issue = thread_issue(thread)
    own = issue if issue is not None and issue.thread_id == thread.id else None
    ctx = _thread_context(thread, issue=own)
    ctx['live_url'] = None
    from app import new_markers
    previous = since if new_markers.on_for(current_user) else None
    html = render_template('forum/_tree.html', return_to=own.id if own else None, new_previous=previous, **ctx)
    known = request.args.get('na', type=int)
    added = sum(1 for p in ctx['posts'] if known is not None and p.id > known and not p.is_op and p.user_id != current_user.id)
    # TRANSLATORS: for screen readers, once, when contributions of others appear in the discussion by themselves.
    announce = ngettext('%(num)d new reaction', '%(num)d new reactions', added) if added else ''
    resp = jsonify({'html': html, 'announce': announce})
    resp.set_etag(etag)
    resp.headers['Cache-Control'] = 'private, no-cache'
    return resp


@forum_bp.route('/forum/translate/<int:post_id>', methods=['POST'])
@login_required
# Per gebruiker (de route vereist login) en alleen echte API-aanroepen tellen
# mee: een vertaling uit de cache (content_translations) is gratis. Voorheen per
# IP en elke klik telde: achter de proxy van Render delen bezoekers dan één
# IP, en de automatische vertaling bij het laden van een pagina klikt alle
# vertaalknoppen tegelijk, waardoor het budget voor iedereen snel op was.
@limiter.limit("30 per hour",
               key_func=lambda: f"forum-translate-user-{current_user.get_id()}",
               deduct_when=lambda response: g.get('translation_api_called', False))
def forum_translate(post_id):
    _require_csrf()
    post = Post.query.get_or_404(post_id)
    if conduct.is_removed_for(post, current_user):
        abort(404)
    if post.is_deleted_body:   # the stored code is never machine translated
        return jsonify({'error': 'no content'}), 400
    return _translate_json(post, 'body')


def _translate_json(obj, field):
    """The translation on request of one field into the reader's language, as
    JSON for the label script (_mt_script.html): from the cache, else one AI
    call (counted for the rate limit of the route)."""
    user_lang = i18n.current()

    if user_lang == content_i18n.source_lang(obj):
        return jsonify({'error': 'no translation needed'}), 400

    cached = content_i18n.text_for(obj, field, user_lang)
    if cached is not None:
        return jsonify({'translation': cached})

    if not (content_i18n.original(obj, field) or '').strip():
        return jsonify({'error': 'no content'}), 400

    api_key = current_app.config.get('ANTHROPIC_API_KEY', '')
    if not api_key:
        return jsonify({'error': 'translation unavailable'}), 503

    g.translation_api_called = True  # telt mee voor de rate limit hierboven
    try:
        translation = content_i18n.translate(obj, field, user_lang)
        return jsonify({'translation': translation})
    except Exception as e:
        current_app.logger.error('Translation error: %s', e)
        return jsonify({'error': 'translation failed'}), 500


def _stance_counts(post_ids):
    """{post_id: {'eens': n, 'oneens': m}} voor de gegeven bijdragen."""
    counts = {pid: {'eens': 0, 'oneens': 0} for pid in post_ids}
    if post_ids:
        rows = (db.session.query(PostLike.post_id, PostLike.stance, func.count(PostLike.id))
                .filter(PostLike.post_id.in_(post_ids))
                .group_by(PostLike.post_id, PostLike.stance).all())
        for pid, stance, n in rows:
            if stance in STANCES:
                counts[pid][stance] = n
    return counts


@forum_bp.route('/forum/stance/<int:post_id>', methods=['POST'])
@login_required
# Eens/oneens (forum fase B, vervangt de like). Per gebruiker begrensd, zelfde
# patroon als reageren; @login_required staat erboven, dus anoniem verkeer
# raakt de limiter niet. Een verzoek dat al op de limiet stukloopt, telt niet.
@limiter.limit("30 per minute",
               key_func=lambda: f"forum-stance-user-{current_user.get_id()}")
def forum_stance(post_id):
    """Klik op Eens of Oneens: geen eerdere keuze maakt een nieuwe, de andere
    richting wisselt de bestaande rij, dezelfde richting nog eens trekt de
    keuze in. Eén rij per gebruiker per bijdrage."""
    _require_csrf()
    post = Post.query.get_or_404(post_id)
    if post.is_fact or conduct.is_removed_for(post, current_user):
        abort(404)
    if not current_user.can_contribute():
        return jsonify({'error': 'not allowed'}), 403
    if post.user_id == current_user.id:
        return jsonify({'error': 'cannot vote on own post'}), 400
    # Step 1o5: not while the platform of its issue is closed (an event between its days).
    from app import facts
    if not _contrib_open(facts.issue_for_thread(post.thread_id)):
        return jsonify({'error': 'not open'}), 403
    stance = request.form.get('stance', '')
    if stance not in STANCES:
        return jsonify({'error': 'invalid stance'}), 400
    existing = PostLike.query.filter_by(post_id=post_id, user_id=current_user.id).first()
    if existing is None:
        db.session.add(PostLike(post_id=post_id, user_id=current_user.id, stance=stance))
        mine = stance
    elif existing.stance == stance:
        db.session.delete(existing)
        mine = None
    else:
        existing.stance = stance
        mine = stance
    db.session.commit()
    return jsonify({**_stance_counts([post_id])[post_id], 'mine': mine})


@forum_bp.route('/forum/<int:thread_id>/close', methods=['POST'])
@login_required
def forum_close(thread_id):
    from app import issues
    from app.models import Issue
    thread = Thread.query.get_or_404(thread_id)
    issue = Issue.query.filter_by(thread_id=thread.id).first()
    if not issues.can_moderate_content(current_user, issue):   # step 1q (F): also the organiser
        abort(403)
    _require_csrf()
    thread.is_closed = True
    if issue is not None:
        issues.log_action(current_user, 'close_issue', 'issue', issue.id, issue.title)
    db.session.commit()
    return redirect(url_for('forum.forum_thread', thread_id=thread_id))


@forum_bp.route('/forum/<int:thread_id>/reopen', methods=['POST'])
@login_required
def forum_reopen(thread_id):
    from app import issues
    from app.models import Issue
    thread = Thread.query.get_or_404(thread_id)
    issue = Issue.query.filter_by(thread_id=thread.id).first()
    if not issues.can_moderate_content(current_user, issue):   # step 1q (F): also the organiser
        abort(403)
    _require_csrf()
    thread.is_closed = False
    if issue is not None:
        issues.log_action(current_user, 'reopen_issue', 'issue', issue.id, issue.title)
    db.session.commit()
    return redirect(url_for('forum.forum_thread', thread_id=thread_id))


@forum_bp.route('/forum/nieuw', methods=['GET', 'POST'])
@login_required
def forum_nieuw():
    """Een nieuw gesprek starten: een gewoon gesprek, of een voorstel (fase E)
    met een stelling als titel en een levenscyclus in vier fasen."""
    from app import proposals
    if not current_user.can_contribute():
        return _rules_first_redirect()
    max_days = proposals.get_max_days()
    if request.method == 'POST':
        _require_csrf()
        title     = request.form.get('title', '').strip()
        body      = request.form.get('body', '').strip()
        is_proposal = request.form.get('type') == 'voorstel'
        kind = request.form.get('kind')
        minutes, errors = {}, {}
        threshold = proposals.DEFAULT_THRESHOLD_PCT
        if is_proposal:
            if kind not in ('publiek', 'event'):
                errors['kind'] = 'invalid'
            elif kind == 'publiek':
                minutes, errors = proposals.parse_durations(request.form, max_days)
            threshold = proposals.parse_threshold(request.form.get('drempel'))
            if threshold is None:
                errors['threshold'] = 'invalid'
        if errors:
            # PRG: fouten en ingevulde waarden een GET lang bewaren.
            keep = ('title', 'body', 'type', 'kind', 'live', 'drempel')
            data = {k: request.form.get(k, '') for k in keep}
            for phase in minutes.keys() | errors.keys() | set(proposals.DEFAULT_MAX_DAYS):
                data[f'duur_{phase}'] = request.form.get(f'duur_{phase}', '')
                data[f'eenheid_{phase}'] = request.form.get(f'eenheid_{phase}', 'dagen')
            _stash_form_state('forum_nieuw', errors, data)
            return redirect(url_for('forum.forum_nieuw'), code=303)
        if title and body:
            # The title as written, in the writer's language; the eyebrow is a
            # fixed label in every enabled language.
            thread = Thread(title_prefix=title, source_lang=i18n.current())
            db.session.add(thread)
            db.session.flush()
            content_i18n.set_label(thread, 'eyebrow', THREAD_EYEBROWS['proposal' if is_proposal else 'conversation'])
            if is_proposal:
                proposal = proposals.create(thread, kind, current_user, minutes=minutes,
                                            show_live_tally=request.form.get('live') == '1', threshold=threshold)
                db.session.flush()
                from app import digest
                digest.follow(proposal, current_user)  # de indiener volgt zijn eigen (publieke) voorstel
            post = Post(
                thread_id=thread.id,
                user_id=current_user.id,
                author_name=(f'{current_user.first_name} {current_user.last_name}'
                             if current_user.first_name else ''),
                author_username=current_user.username,
                author_role='member',
                body=body or None,
                source_lang=i18n.current(),
                is_op=True,
            )
            db.session.add(post)
            if is_proposal:
                from app import issues
                issues.wrap(proposal)  # herontwerp: elk voorstel hangt onder een vraagstuk
            db.session.commit()
            quality.schedule_judgement(post.id)
            return redirect(url_for('forum.forum_thread', thread_id=thread.id) + '#post-' + str(post.id))
    errors, data = _pop_form_state('forum_nieuw')
    return render_template('forum/new_thread.html', errors=errors, form_data=data, max_days=max_days)


# ── Bewerken en verwijderen door de auteur ────────────────────────────────
# Alleen de auteur, nooit een moderator (die verplaatst, verbergt, plaatst
# terug of geeft vrij, zie fase D). Bewerken kan alleen zolang er nog geen
# reacties zijn (ongeacht hun status) en niet bij een verplaatst of verborgen
# bericht (daarvoor is er de bezwaarstroom). Na een bewerking loopt de
# AI-beoordeling (kwaliteit en handhaving) opnieuw op de nieuwe tekst.

def _has_replies(post):
    """Heeft dit bericht reacties? Bij het openingsbericht telt elke andere
    bijdrage in het gesprek (reacties zonder parent horen eronder)."""
    if post.is_op:
        return Post.query.filter(Post.thread_id == post.thread_id, Post.id != post.id).first() is not None
    return Post.query.filter_by(parent_id=post.id).first() is not None


def _edit_refusal(post):
    """None als de huidige gebruiker dit bericht mag bewerken, anders de
    reden: 'forbidden', 'removed' of 'replies'."""
    if (post.user_id is None or post.user_id != current_user.id or post.is_deleted_body
            or post.is_fact):
        return 'forbidden'
    case = post.conduct_case
    if case is not None and case.removes_from_thread:
        return 'removed'
    if _has_replies(post):
        return 'replies'
    return None


def _edit_refusal_message(reason):
    if reason == 'proposal':
        return gettext('The statement of a proposal can only be changed in the revision phase.')
    if reason == 'replies':
        return gettext('This post already has replies, so it can no longer be edited.')
    return gettext('A moved or hidden post cannot be edited. You can object instead.')


def _delete_thread(thread):
    """Het hele gesprek weg, met de opruimlogica van de rest van de app: de
    AI-oordelen, meldingen, handhavingsgegevens en bezwaren via
    quality.delete_for_posts, daarna eens/oneens, de berichten en het gesprek."""
    post_ids = [pid for (pid,) in Post.query.filter_by(thread_id=thread.id).with_entities(Post.id)]
    quality.delete_for_posts(post_ids)
    if post_ids:
        PostLike.query.filter(PostLike.post_id.in_(post_ids)).delete(synchronize_session=False)
        Post.query.filter(Post.id.in_(post_ids)).delete(synchronize_session=False)
    # Ook in bulk: een ORM-delete zou de (al verwijderde) berichten nog bijwerken.
    from app import proposals
    proposals.delete_for_threads([thread.id])
    from app import notifications
    notifications.delete_for_threads([thread.id])
    content_i18n.delete_for('threads', [thread.id])   # a bulk delete passes the ORM cleanup
    Thread.query.filter_by(id=thread.id).delete(synchronize_session=False)
    db.session.commit()


def _apply_edit(post, body):
    from app import content_jobs
    post.body = body
    post.edited_at = datetime.utcnow()
    quality.reset_for_edit(post)  # drops the translations of the body
    content_jobs.schedule(post)   # a fact: new translations right away (an ordinary post is skipped)
    db.session.commit()
    quality.schedule_judgement(post.id)


@forum_bp.route('/forum/<int:thread_id>/bewerken', methods=['GET', 'POST'])
@login_required
@limiter.limit("10 per hour", methods=["POST"],
               key_func=lambda: f"forum-edit-user-{current_user.get_id()}")
def forum_bewerken(thread_id):
    """De auteur van het openingsbericht bewerkt titel en opening, zolang er
    nog geen reacties zijn."""
    thread = Thread.query.get_or_404(thread_id)
    op = next((p for p in thread.posts if p.is_op), None)
    if op is None:
        abort(404)
    reason = _edit_refusal(op)
    if reason == 'forbidden':
        abort(403)
    if reason is None and thread.proposal is not None and thread.proposal.phase != 'feiten':
        reason = 'proposal'  # daarna alleen nog het eenmalige bijstellen
    if reason is not None:
        flash(_edit_refusal_message(reason), 'error')
        return redirect(url_for('forum.forum_thread', thread_id=thread_id) + f'#post-{op.id}')
    if request.method == 'POST':
        _require_csrf()
        title = request.form.get('title', '').strip()
        body  = request.form.get('body', '').strip()
        if title and body:
            thread.set_title(title)  # the original; its translations go
            _apply_edit(op, body)
        return redirect(url_for('forum.forum_thread', thread_id=thread_id) + f'#post-{op.id}')
    title = thread.title_prefix
    return render_template('forum/edit_thread.html', thread=thread, op_body=op.body or '', title=title)


@forum_bp.route('/forum/post/<int:post_id>/bewerken', methods=['POST'])
@login_required
@limiter.limit("10 per hour", key_func=lambda: f"forum-edit-user-{current_user.get_id()}")
def forum_post_bewerken(post_id):
    post = Post.query.get_or_404(post_id)
    reason = _edit_refusal(post)
    if reason == 'forbidden':
        abort(403)
    _require_csrf()
    if reason is not None:
        return jsonify({'error': reason, 'message': _edit_refusal_message(reason)}), 409
    body = request.form.get('body', '').strip()
    if body:
        _apply_edit(post, body)
    return jsonify({
        'body': post.body,
        'edited': gettext('edited %(when)s', when=post.edited_ago) if post.edited_at else None,
        # De nieuwe beoordeling verschijnt via de statuspoll, net als bij een nieuw bericht.
        'poll_url': url_for('forum.forum_quality_status', post_id=post.id),
    })


@forum_bp.route('/forum/post/<int:post_id>/verwijderen', methods=['POST'])
@login_required
def forum_post_verwijderen(post_id):
    """De auteur verwijdert zijn eigen bericht (ook met reacties, ook als het
    verplaatst of verborgen is). Zijn openingsbericht alleen zolang er geen
    andere bijdragen zijn (welke status ook): dan verdwijnt het hele gesprek.
    Moderators nooit."""
    post = Post.query.get_or_404(post_id)
    if post.user_id is None or post.user_id != current_user.id or post.is_fact:
        abort(403)
    if post.is_op and _has_replies(post):
        abort(403)
    _require_csrf()
    thread_id = post.thread_id
    if post.is_op:
        _delete_thread(post.thread)
        return redirect(url_for('forum.forum'))
    # PROPOSAL_DIALOGUE: back to where the post is (the proposal page or a
    # branch of it), worked out before the delete takes the author away.
    back = post_url(post) if dialogue_on() and _proposal_of(post) is not None else None
    post.body = Post.DELETED_BODY
    quality.forget_text(post)
    post.user_id = None
    # Gedeelde placeholder i.p.v. per-post gok — zelfde principe als de
    # migratie-backfill van bestaande tombstones (zie _migrate_username_and_backfill).
    post.author_username = 'deleted_user'
    db.session.commit()
    return redirect(back or url_for('forum.forum_thread', thread_id=thread_id))


# ── Kwaliteit (forum fase C1) ─────────────────────────────────────────────

def _quality_back(post):
    return redirect(safe_next(request.form.get('next'), post_url(post)))


@forum_bp.route('/forum/kwaliteit/<int:post_id>/besluit', methods=['POST'])
@login_required
def forum_quality_decide(post_id):
    """Moderator kent het keurmerk handmatig toe of haalt het weg (bijvoorbeeld
    als de AI geen oordeel gaf, of om K3 toe te kennen). Nooit op een eigen
    bijdrage. Weghalen verbergt niets: de bijdrage heeft dan alleen geen medaille."""
    if not current_user.can_moderate():
        abort(403)
    _require_csrf()
    post = Post.query.get_or_404(post_id)
    if post.user_id == current_user.id:
        abort(403)
    if post.is_fact:
        abort(400)  # het kwaliteitskeurmerk geldt niet voor feiten
    action = request.form.get('action')
    criterion = request.form.get('criterion') or None
    note = (request.form.get('explanation') or '').strip()[:400]
    award = post.quality_award
    if action == 'toekennen' and criterion not in QUALITY_CRITERIA:
        abort(400)
    if action not in ('toekennen', 'afwijzen'):
        abort(400)
    if award is None:
        award = QualityAward(post_id=post.id, source='moderator', post_lang=post.source_lang)
        db.session.add(award)
    award.status = 'toegekend' if action == 'toekennen' else 'afgewezen'
    award.criterion = criterion if action == 'toekennen' else award.criterion
    if note:
        # Een AI-oordeel blijft ongewijzigd in de discussie staan; de notitie
        # hoort bij de huidige stand. Bij een eigen oordeel is het de uitleg.
        if award.source == 'ai':
            award.moderator_note = note
        else:
            award.explanation = note
            content_i18n.invalidate(award, 'explanation')
    award.decided_by_id = current_user.id
    award.decided_at = datetime.utcnow()
    db.session.commit()
    quality._recalc_author(post)  # fase C2, alleen omhoog
    return _quality_back(post)


def _quality_page_visible(post, award):
    """Alleen een toegekend keurmerk heeft een (openbare) discussiepagina.
    Zonder keurmerk is er niets te tonen: geen reden, geen bezwaar. Een
    bijdrage die wegens de gedragsregels uit het gesprek is, heeft geen
    keurmerk (fase D), dus ook geen pagina."""
    case = post.conduct_case
    return (award is not None and award.status == 'toegekend' and not post.is_fact and not post.is_deleted_body
            and not (case is not None and case.removes_from_thread))




@forum_bp.route('/forum/kwaliteit/<int:post_id>')
def forum_quality_page(post_id):
    """Openbare discussiepagina bij een toegekend keurmerk: waarom het is
    toegekend, met de gebruikte prompt, de bevindingen en de uitleg."""
    post = Post.query.get_or_404(post_id)
    award = post.quality_award
    if not _quality_page_visible(post, award):
        abort(404)
    return render_template('forum/quality.html', post=post, award=award,
                           prompt=quality.without_earlier(award.prompt_text),
                           auto_translate=_auto_translate())


def _translate_ai_text(obj, field, src_lang):
    """Vertaal een AI-tekst (uitleg of reactie) naar de taal van de lezer, op
    verzoek en precies zoals forum_translate een bericht vertaalt: dezelfde
    vertaalhelper, alleen echte API-aanroepen tellen voor de rate limit, en de
    vertaling gecachet in content_translations (het origineel blijft staan)."""
    user_lang = i18n.current()
    if src_lang is None or user_lang == src_lang:
        return jsonify({'error': 'no translation needed'}), 400
    cached = content_i18n.text_for(obj, field, user_lang)
    if cached is not None:
        return jsonify({'translation': cached})
    if not (content_i18n.original(obj, field) or '').strip():
        return jsonify({'error': 'no content'}), 400
    if not current_app.config.get('ANTHROPIC_API_KEY', ''):
        return jsonify({'error': 'translation unavailable'}), 503
    g.translation_api_called = True  # telt mee voor de rate limit
    try:
        translation = content_i18n.translate(obj, field, user_lang)
        return jsonify({'translation': translation})
    except Exception as e:
        current_app.logger.error('Translation error: %s', e)
        return jsonify({'error': 'translation failed'}), 500


@forum_bp.route('/forum/kwaliteit/<int:post_id>/vertaal', methods=['POST'])
@login_required
@limiter.limit("30 per hour",
               key_func=lambda: f"forum-translate-user-{current_user.get_id()}",
               deduct_when=lambda response: g.get('translation_api_called', False))
def forum_quality_translate(post_id):
    """Vertaal de uitleg van het kwaliteitsoordeel (zelfde knop als bij posts)."""
    _require_csrf()
    post = Post.query.get_or_404(post_id)
    award = post.quality_award
    if not _quality_page_visible(post, award):
        abort(404)
    return _translate_ai_text(award, 'explanation', award.text_lang)


@forum_bp.route('/forum/kwaliteit/<int:post_id>/status')
@login_required
@limiter.limit("120 per minute", key_func=lambda: f"forum-quality-status-user-{current_user.get_id()}")
def forum_quality_status(post_id):
    """Punt 8: lichte statuspoll na het plaatsen. Alleen of de medaille
    verschijnt: pending (nog geen oordeel), toegekend (met de HTML van het
    keurmerkblok) of geen (geen keurmerk, en geen reden)."""
    post = Post.query.get_or_404(post_id)
    if conduct.is_removed_for(post, current_user):
        abort(404)
    qa = post.quality_award
    if qa is None:
        return jsonify({'status': 'pending'})
    is_own = post.user_id == current_user.id
    case = post.conduct_case
    removed = case is not None and case.removes_from_thread
    q_awarded = qa.status == 'toegekend' and not post.is_deleted_body and not removed
    reported = {qa.id} if QualityReport.query.filter_by(
        award_id=qa.id, reporter_id=current_user.id, decision=None).first() else set()
    html = render_template('forum/_quality_block.html', post=post, qa=qa, q_awarded=q_awarded,
                           is_own=is_own, my_quality_reports=reported,
                           return_path=url_for('forum.forum_thread', thread_id=post.thread_id))
    result = {'status': 'toegekend' if q_awarded else 'geen',
              'criterion': qa.criterion if q_awarded else None, 'html': html, 'conduct': None}
    # Fase D: de handhavingsuitkomst voor de auteur (en moderators), zonder
    # verversen; anderen krijgen deze bijdrage dan al niet meer (404 hierboven).
    if removed:
        result['conduct'] = {
            'action': case.action,
            'html': render_template('forum/_conduct_notice.html', post=post, case=case,
                                    return_path=url_for('forum.forum_thread', thread_id=post.thread_id)),
        }
    return jsonify(result)


@forum_bp.route('/forum/bijdrage/<int:post_id>/melden', methods=['POST'])
@login_required
@limiter.limit("10 per hour", key_func=lambda: f"forum-report-user-{current_user.get_id()}")
def forum_report_post(post_id):
    """Meld een bijdrage of feit aan een moderator, met een verplichte reden.
    Niet op een eigen bijdrage, één open melding per persoon."""
    _require_csrf()
    post = Post.query.get_or_404(post_id)
    if post.user_id == current_user.id or conduct.is_removed_for(post, current_user):
        abort(403)
    nxt = safe_next(request.form.get('next'), url_for('forum.forum_thread', thread_id=post.thread_id))
    reason = (request.form.get('reason') or '').strip()
    if not reason:
        flash(gettext('Give a reason for your report.'), 'error')
        return redirect(nxt)
    already = PostReport.query.filter_by(post_id=post.id, reporter_id=current_user.id, decision=None).first()
    if already is None:
        db.session.add(PostReport(post_id=post.id, reporter_id=current_user.id, reason=reason[:500]))
        from app import notifications
        notifications.emit('melding', notifications.moderators(), post_id=post.id, thread_id=post.thread_id,
                           actor_id=current_user.id)
        from app import event_manage   # step 1q2: the organiser of a non-public event
        event_manage.notify_organiser(event_manage.issue_of_post(post), actor_id=current_user.id,
                                      author_id=post.user_id, post_id=post.id)
        db.session.commit()
        # TRANSLATORS: small message after reporting a contribution, fact, proposal or issue (step 1r: one text everywhere).
        flash(gettext('Thanks. A moderator will look at it and remove it if needed.'), 'success')
    return redirect(nxt)


@forum_bp.route('/forum/kwaliteit/<int:post_id>/melden', methods=['POST'])
@login_required
@limiter.limit("10 per hour", key_func=lambda: f"forum-quality-report-user-{current_user.get_id()}")
def forum_quality_report(post_id):
    """Meld een toegekende kwaliteitsbijdrage als "geen kwaliteit". Gaat naar
    een moderator. Niet op een eigen bijdrage, één open melding per persoon."""
    _require_csrf()
    post = Post.query.get_or_404(post_id)
    award = post.quality_award
    if post.user_id == current_user.id or not _quality_page_visible(post, award):
        abort(403)
    already = QualityReport.query.filter_by(award_id=award.id, reporter_id=current_user.id,
                                            decision=None).first()
    if already is None:
        db.session.add(QualityReport(award_id=award.id, reporter_id=current_user.id))
        db.session.commit()
    return _quality_back(post)


@forum_bp.route('/forum/kwaliteit/melding/<int:report_id>/besluit', methods=['POST'])
@login_required
def forum_quality_report_decide(report_id):
    """Moderator beslist over een melding: handhaven of intrekken. Besluit,
    naam en tijdstip worden vastgelegd; open meldingen op dezelfde
    toekenning krijgen hetzelfde besluit."""
    if not current_user.can_moderate():
        abort(403)
    _require_csrf()
    report = QualityReport.query.get_or_404(report_id)
    award = report.award
    if award.post.user_id == current_user.id:
        abort(403)
    decision = request.form.get('decision')
    if decision not in ('handhaven', 'intrekken'):
        abort(400)
    note = (request.form.get('note') or '').strip()[:400]
    now = datetime.utcnow()
    for r in QualityReport.query.filter_by(award_id=award.id, decision=None):
        r.decision, r.decision_note, r.decided_by_id, r.decided_at = decision, note or None, current_user.id, now
    if decision == 'intrekken':
        award.status = 'afgewezen'
        if note:
            award.moderator_note = note
        award.decided_by_id = current_user.id
        award.decided_at = now
    db.session.commit()
    quality._recalc_author(award.post)  # fase C2, alleen omhoog (nooit lager)
    return redirect(safe_next(request.form.get('next'), url_for('admin.moderator_dashboard')))


# ── Fase D: handhaving van de gedragsregels ───────────────────────────────

@forum_bp.route('/achtergrond')
def achtergrond():
    """Openbare achtergrondpagina: bijdragen die wegens een gedragsregel uit
    het gesprek zijn verplaatst, met regel, status en uitleg. De auteur blijft
    anoniem. Spam, misbruik en open twijfelgevallen staan hier niet."""
    cases = conduct.background_cases()
    # "In context bekijken" alleen als het gesprek voor deze lezer zichtbaar is.
    _removed, hidden_threads = conduct.removed_post_ids(current_user)
    return render_template('forum/achtergrond.html', cases=cases, hidden_threads=hidden_threads)


def _conduct_back(post):
    return redirect(safe_next(request.form.get('next'), post_url(post)))


def _post_issue(post):
    from app.models import Issue
    return Issue.query.filter_by(thread_id=post.thread_id).first() if post.thread_id else None


def _moderator_for(post):
    """Een moderator handelt niet op zijn eigen bijdrage. Step 1q (F, K26): the
    organiser of a non-public event moderates the content of its issues too.
    Returns the issue of the post (or None)."""
    from app import issues
    issue = _post_issue(post)
    if not issues.can_moderate_content(current_user, issue):
        abort(403)
    _require_csrf()
    if post.user_id == current_user.id:
        abort(403)
    return issue


def _log_conduct(action, post, issue):
    """Step 1q (F): a conduct action on an issue in the log (ModerationAction)."""
    if issue is not None:
        from app import issues
        issues.log_action(current_user, action, 'post', post.id, (post.body or '')[:300], issue_id=issue.id)


def _moderator_note():
    return (request.form.get('note') or '').strip()[:1000]


@forum_bp.route('/forum/handhaving/<int:post_id>/verplaatsen', methods=['POST'])
@login_required
def conduct_move(post_id):
    """Moderator verplaatst een bijdrage naar de achtergrondpagina, met een
    regel en een uitleg (die staat openbaar op de achtergrondpagina)."""
    post = Post.query.get_or_404(post_id)
    issue = _moderator_for(post)
    rule, note = request.form.get('rule'), _moderator_note()
    if rule not in ('respect', 'onderwerp') or not note or post.is_deleted_body:
        abort(400)
    conduct.move(post, rule, note, i18n.current(), actor=current_user)
    _log_conduct('move_post', post, issue)
    db.session.commit()
    return _conduct_back(post)


@forum_bp.route('/forum/handhaving/<int:post_id>/verbergen', methods=['POST'])
@login_required
def conduct_hide(post_id):
    """Moderator verbergt spam of grof misbruik volledig."""
    post = Post.query.get_or_404(post_id)
    issue = _moderator_for(post)
    conduct.hide(post, _moderator_note() or None, i18n.current(), actor=current_user)
    _log_conduct('hide_post', post, issue)
    db.session.commit()
    return _conduct_back(post)


@forum_bp.route('/forum/handhaving/<int:post_id>/terugplaatsen', methods=['POST'])
@login_required
def conduct_restore(post_id):
    """Moderator plaatst een verplaatste of verborgen bijdrage terug."""
    post = Post.query.get_or_404(post_id)
    issue = _moderator_for(post)
    case = post.conduct_case
    if case is None or not case.removes_from_thread:
        abort(400)
    conduct.restore(case, current_user, _moderator_note() or None)
    _log_conduct('restore_post', post, issue)
    db.session.commit()
    return _conduct_back(post)


@forum_bp.route('/forum/handhaving/<int:post_id>/vrijgeven', methods=['POST'])
@login_required
def conduct_release(post_id):
    """Moderator beoordeelt een twijfelgeval als geen overtreding."""
    post = Post.query.get_or_404(post_id)
    _moderator_for(post)
    case = post.conduct_case
    if case is None or case.action != 'twijfel':
        abort(400)
    conduct.release(case, current_user)
    db.session.commit()
    return _conduct_back(post)


@forum_bp.route('/forum/handhaving/<int:post_id>/bezwaar', methods=['POST'])
@login_required
@limiter.limit("5 per hour", key_func=lambda: f"conduct-objection-user-{current_user.get_id()}")
def conduct_object(post_id):
    """De auteur maakt binnen zeven dagen bezwaar tegen een verplaatsing of
    verberging, met een korte toelichting. Eén bezwaar per besluit."""
    _require_csrf()
    post = Post.query.get_or_404(post_id)
    case = post.conduct_case
    if post.user_id != current_user.id or case is None or not case.removes_from_thread:
        abort(403)
    if case.current_objections:
        abort(409)
    if not case.can_object():
        abort(400)  # termijn verlopen
    text = (request.form.get('text') or '').strip()[:2000]
    if not text:
        abort(400)
    conduct.object_to(case, current_user, text)
    db.session.commit()
    return _conduct_back(post)


@forum_bp.route('/forum/handhaving/bezwaar/<int:objection_id>/besluit', methods=['POST'])
@login_required
def conduct_objection_decide(objection_id):
    """Een senior moderator (of de admin) beslist over een bezwaar: handhaven
    of terugplaatsen. Niet de auteur en niet wie het besluit nam."""
    from app.models import ConductObjection
    _require_csrf()
    objection = ConductObjection.query.get_or_404(objection_id)
    case = objection.case
    if objection.decision is not None or not conduct.can_decide_objection(case, current_user):
        abort(403)
    decision, note = request.form.get('decision'), _moderator_note()[:400] or None
    if decision == 'handhaven':
        conduct.confirm(case, current_user, note)
    elif decision == 'terugplaatsen':
        conduct.restore(case, current_user, note)
        _log_conduct('restore_post', case.post, _post_issue(case.post))   # step 1q2: in the log, as elsewhere
    else:
        abort(400)
    db.session.commit()
    return redirect(safe_next(request.form.get('next'), url_for('admin.moderator_dashboard')))


# ── Fase E: feiten bij een voorstel ───────────────────────────────────────
# Een feit is een Post met kind 'feit', een richting (voor, tegen, neutraal
# ten opzichte van de stelling) en een bron. Alleen tijdens de feitenfase toe
# te voegen, te bewerken en te verwijderen; daarna een vaste lijst. Geen
# auteur in beeld (intern wel bewaard). Dezelfde AI-aanroep doet de
# handhaving van de gedragsregels; het kwaliteitskeurmerk geldt niet.

_FACT_MAX = 1000
_FACT_TITLE_MAX = 80


def _fact_form(prefix=''):
    """(waarden, fouten) uit het feitformulier. Met prefix (bijvoorbeeld
    'fact_') voor een feitblok binnen een ander formulier (stap 5)."""
    form = request.form
    data = {'title': (form.get(f'{prefix}title') or '').strip(),
            'text': (form.get(f'{prefix}text') or '').strip(),
            'direction': form.get(f'{prefix}direction') or '',
            'source': (form.get(f'{prefix}source') or '').strip(),
            # One of the five kinds (step 2), default a fact. The legacy 'media'
            # is still accepted, so an old form or an old fact keeps working.
            'type': (form.get(f'{prefix}type') if form.get(f'{prefix}type') in FACT_TYPES + FACT_LEGACY_TYPES
                     else 'feit')}
    errors = {}
    if not data['text'] or len(data['text']) > _FACT_MAX:
        errors['text'] = True
    if data['direction'] not in FACT_DIRECTIONS:
        errors['direction'] = True
    if not data['source'] or len(data['source']) > 500:
        errors['source'] = True
    if not data['title'] or len(data['title']) > _FACT_TITLE_MAX:
        errors['title'] = True
    return data, errors


def _fact_phase_open(thread):
    """Feiten toevoegen, bewerken en verwijderen: tijdens de feitenfase van het
    voorstel, of (herontwerp stap 3) bij een gesprek van een vraagstuk zonder
    voorstel tijdens de feitenfase van het vraagstuk."""
    if thread.is_closed:
        return False
    proposal = thread.proposal
    if proposal is not None:
        return proposal.phase == 'feiten'
    from app import facts
    return facts.issue_phase_open(facts.issue_for_thread(thread.id))


def _fact_back(thread, anchor=''):
    """Where to after a fact action: the issue (from return_to, or the issue
    of a conversation without a proposal) with the facts enlarged and the fact
    in view (page consolidation step 4: the facts list is gone); otherwise the
    conversation."""
    from app import facts
    from app.models import Issue
    issue_id = request.form.get('return_to', type=int)
    issue = db.session.get(Issue, issue_id) if issue_id is not None else None
    if issue is None or issue.thread_id != thread.id:
        issue = facts.issue_for_thread(thread.id) if thread.proposal is None else None
    if issue is not None:
        return _fact_back_in_page(issue, anchor)
    return url_for('forum.forum_thread', thread_id=thread.id) + anchor


def _fact_back_in_page(issue, anchor):
    """Page consolidation steps 2 to 4: after a fact action (add, edit,
    delete, dispute). Back to the page it came from (the issue page, or a
    proposal page of this issue via return_proposal) with the facts enlarged.
    After an add error the add form opens again (nieuw-feit=1); otherwise the
    fact itself is in view (#post-<id>, its card in the enlarged facts)."""
    from app.models import IssueProposal
    args = {'vergroot': 'feiten'}
    target = '#panel-facts'
    if request.endpoint == 'forum.fact_add' and anchor == '#feiten':  # an input error: reopen the form
        args['nieuw-feit'] = '1'
    elif anchor.startswith('#post-'):
        target = anchor
    proposal_id = request.form.get('return_proposal', type=int)
    proposal = db.session.get(IssueProposal, proposal_id) if proposal_id is not None else None
    if proposal is not None and proposal.issue_id == issue.id:
        return url_for('issues.proposal', issue_id=issue.id, proposal_id=proposal.id, **args) + target
    return url_for('issues.show', issue_id=issue.id, **args) + target


@forum_bp.route('/forum/<int:thread_id>/feiten', methods=['POST'])
@login_required
@limiter.limit("5 per minute", key_func=lambda: f"forum-fact-user-{current_user.get_id()}")
def fact_add(thread_id):
    from app import facts
    thread = Thread.query.get_or_404(thread_id)
    if thread.proposal is None and facts.issue_for_thread(thread.id) is None:
        abort(404)
    _abort_if_thread_removed(thread)
    if not current_user.can_contribute():
        return _rules_first_redirect()
    _require_csrf()
    if not _fact_phase_open(thread):
        abort(403)  # alleen tijdens de feitenfase
    data, errors = _fact_form()
    if errors:
        _stash_form_state(f'feit-{thread.id}', errors, data)
        return redirect(_fact_back(thread, '#feiten'), code=303)
    fact = _new_fact(thread, data)
    db.session.commit()
    quality.schedule_judgement(fact.id)  # handhaving van de gedragsregels, zie quality.judge_post
    return redirect(_fact_back(thread, f'#post-{fact.id}'))


def _new_fact(thread, data):
    """Een nieuw feit van de huidige gebruiker in dit gesprek (de fase en de
    invoer zijn al gecontroleerd). Commit niet zelf; daarna
    quality.schedule_judgement voor de handhaving."""
    fact = Post(thread_id=thread.id, user_id=current_user.id, author_username=current_user.username,
                author_name='', author_role='member', body=data['text'], source_lang=i18n.current(),
                kind=FACT_KIND, fact_direction=data['direction'], fact_source=data['source'],
                fact_type=data.get('type') or 'feit', fact_title=data.get('title'))
    db.session.add(fact)
    from app import content_jobs
    content_jobs.schedule(fact)  # multilingual phase 2: a fact is translated right away
    if thread.proposal is not None:
        from app import digest
        digest.auto_follow(thread.proposal, current_user)  # meedoen is volgen (fase E, stap 5b)
    db.session.flush()
    return fact


def _own_fact_in_open_phase(post_id):
    fact = Post.query.get_or_404(post_id)
    if not fact.is_fact or fact.user_id is None or fact.user_id != current_user.id:
        abort(403)
    if fact.fact_type in FACT_SYSTEM_TYPES or fact.is_system:
        abort(403)  # a background figure: nobody edits it, only a moderator removes it
    if not _fact_phase_open(fact.thread):
        abort(403)  # na de feitenfase staan de feiten vast
    return fact


@forum_bp.route('/forum/feit/<int:post_id>/bewerken', methods=['POST'])
@login_required
@limiter.limit("10 per hour", key_func=lambda: f"forum-edit-user-{current_user.get_id()}")
def fact_edit(post_id):
    """De inbrenger bewerkt zijn feit zolang de feitenfase loopt, maar niet als
    het verplaatst of verborgen is (daarvoor is de bezwaarstroom). De
    handhaving loopt opnieuw op de nieuwe tekst."""
    fact = _own_fact_in_open_phase(post_id)
    _require_csrf()
    case = fact.conduct_case
    if case is not None and case.removes_from_thread:
        abort(409)
    data, errors = _fact_form()
    if errors:
        _stash_form_state(f'feit-{fact.thread_id}', {f'edit-{fact.id}': errors}, {f'edit-{fact.id}': data})
        return redirect(_fact_back(fact.thread, f'#post-{fact.id}'), code=303)
    fact.fact_direction, fact.fact_source, fact.fact_type = data['direction'], data['source'], data['type']
    fact.fact_title = data['title']
    content_i18n.invalidate(fact, 'fact_title')
    _apply_edit(fact, data['text'])
    return redirect(_fact_back(fact.thread, f'#post-{fact.id}'))


@forum_bp.route('/forum/feit/<int:post_id>/verwijderen', methods=['POST'])
@login_required
def fact_delete(post_id):
    """De inbrenger verwijdert zijn feit zolang de feitenfase loopt, met de
    bestaande opruimlogica (oordeel, handhaving, bezwaren)."""
    fact = _own_fact_in_open_phase(post_id)
    _require_csrf()
    back = _fact_back(fact.thread, '#feiten')
    quality.delete_for_posts([fact.id])
    db.session.delete(fact)
    db.session.commit()
    return redirect(back)


@forum_bp.route('/forum/feit/<int:post_id>/grafiek-verwijderen', methods=['POST'])
@login_required
def chart_delete(post_id):
    """Background figures (step 1e): a moderator removes a chart the AI chose,
    in any phase. Cleans up like fact_delete; the chart is remembered so the
    AI does not choose it again for this issue (ChartBlock 'slug'), and the
    action is logged. Only for chart facts (fact_type 'cijfer')."""
    fact = Post.query.get_or_404(post_id)
    if not current_user.can_moderate() or not fact.is_fact or fact.fact_type not in FACT_SYSTEM_TYPES:
        abort(403)
    _require_csrf()
    back = _fact_back(fact.thread, '#feiten')
    from app import facts, issues
    issue = facts.issue_for_thread(fact.thread_id)
    issues.log_action(current_user, 'delete_chart', 'fact', fact.id, snapshot=fact.fact_title,
                      issue_id=issue.id if issue is not None else None)
    quality.delete_for_posts([fact.id])
    db.session.delete(fact)
    db.session.commit()
    return redirect(back)


# ── Herontwerp stap 3: betwisten op een feit ─────────────────────────────
# Zie app/facts.py. Werkt zonder JavaScript (formulier met next). Het oude
# nuttig-signaal is in polijstronde P2 vervangen door het kwaliteitsmerk.

def _live_fact(post_id):
    fact = Post.query.get_or_404(post_id)
    if not fact.is_fact or conduct.is_removed_for(fact, current_user):
        abort(404)
    return fact


def _fact_next(fact):
    return safe_next(request.form.get('next'), _fact_back(fact.thread, f'#post-{fact.id}'))


@forum_bp.route('/forum/feit/<int:post_id>/betwisten', methods=['POST'])
@login_required
@limiter.limit("10 per hour", key_func=lambda: f"forum-dispute-user-{current_user.get_id()}")
def fact_dispute(post_id):
    from app import facts
    _require_csrf()
    fact = _live_fact(post_id)
    if not facts.can_dispute(fact, current_user):
        abort(403)
    reason, note, errors = facts.parse_dispute(request.form)
    if errors:
        flash(gettext('Choose a reason (and keep the note under 500 characters).'), 'error')
    elif facts.has_open_dispute(fact, current_user):
        flash(gettext('You already disputed this fact; a moderator will look at it.'), 'info')
    else:
        facts.dispute(fact, current_user, reason, note, lang=i18n.current())
        db.session.commit()
        flash(gettext('Thank you. A moderator will look at your objection; the fact stays visible meanwhile.'),
              'success')
    return redirect(_fact_next(fact))


@forum_bp.route('/forum/feit/betwisting/<int:dispute_id>/vertalen', methods=['POST'])
@login_required
@limiter.limit("30 per hour",
               key_func=lambda: f"forum-translate-user-{current_user.get_id()}",
               deduct_when=lambda response: g.get('translation_api_called', False))
def fact_dispute_translate(dispute_id):
    """The note with a fact dispute, translated on request for a moderator
    (the same label as a post; multilingual phase 2)."""
    from app.models import FactDispute
    _require_csrf()
    if not current_user.can_moderate():
        abort(403)
    row = FactDispute.query.get_or_404(dispute_id)
    return _translate_json(row, 'note')


@forum_bp.route('/forum/feit/betwisting/<int:dispute_id>/afhandelen', methods=['POST'])
@login_required
def fact_dispute_resolve(dispute_id):
    from app import facts
    from app.models import FactDispute
    _require_csrf()
    row = FactDispute.query.get_or_404(dispute_id)
    if not facts.can_resolve(row, current_user):
        abort(403)
    if row.status == 'open':
        facts.resolve(row, current_user)
        issue = _post_issue(row.fact)
        if issue is not None:   # step 1q (F): in the log, also when the organiser handles it
            from app import issues
            issues.log_action(current_user, 'resolve_dispute', 'post', row.fact.id,
                              row.fact.fact_title or (row.fact.body or '')[:300], issue_id=issue.id)
        db.session.commit()
    return redirect(safe_next(request.form.get('next'), url_for('admin.moderator_dashboard') + '#betwist'))


# ── Fase E, stap 3: faseovergangen (event) en bijstellen ──────────────────

@forum_bp.route('/forum/<int:thread_id>/voorstel/fase', methods=['POST'])
@login_required
def proposal_step(thread_id):
    """De host van een event (de indiener of een moderator) zet het voorstel
    een fase vooruit of terug. Een publiek voorstel volgt zijn vaste datums."""
    from app import proposals
    thread = Thread.query.get_or_404(thread_id)
    proposal = thread.proposal
    if proposal is None:
        abort(404)
    if not proposals.is_host(proposal, current_user):
        abort(403)
    _require_csrf()
    if proposal.kind != 'event':
        abort(400)
    if not proposals.step(proposal, request.form.get('direction')):
        abort(400)
    db.session.commit()
    return redirect(url_for('forum.forum_thread', thread_id=thread.id) + '#voorstel')


@forum_bp.route('/forum/<int:thread_id>/voorstel/bijstellen', methods=['POST'])
@login_required
def proposal_revise(thread_id):
    """De indiener stelt in de bijstelfase de stelling één keer bij; daarna
    staat hij vast. Anderen kunnen dat niet."""
    from app import proposals
    thread = Thread.query.get_or_404(thread_id)
    proposal = thread.proposal
    if proposal is None:
        abort(404)
    if not proposals.can_revise(proposal, current_user):
        abort(403)
    _require_csrf()
    statement = (request.form.get('statement') or '').strip()
    current = thread.title_text()
    if not statement or len(statement) > proposals.STATEMENT_MAX or statement == current:
        # Zelfde sleutel als het feitenformulier: de pagina leest één formulierstatus.
        _stash_form_state(f'feit-{thread.id}', {'statement': True}, {'statement': statement})
        return redirect(url_for('forum.forum_thread', thread_id=thread.id) + '#voorstel', code=303)
    proposals.revise(proposal, statement)
    db.session.commit()
    return redirect(url_for('forum.forum_thread', thread_id=thread.id) + '#voorstel')


# ── Fase E, stap 4: stemmen ───────────────────────────────────────────────

@forum_bp.route('/forum/<int:thread_id>/voorstel/stem', methods=['POST'])
@login_required
@limiter.limit("30 per minute", key_func=lambda: f"proposal-vote-user-{current_user.get_id()}")
def proposal_vote(thread_id):
    """Een stemgerechtigde brengt in de stemfase één stem uit (voor, tegen of
    onthouding), te wijzigen tot het stemmen sluit. Buiten de stemfase of
    zonder stemrecht geweigerd."""
    from app import proposals
    from app.models import VOTE_CHOICES
    thread = Thread.query.get_or_404(thread_id)
    proposal = thread.proposal
    if proposal is None:
        abort(404)
    _abort_if_thread_removed(thread)
    _require_csrf()
    # Eerst de vaste datums bijwerken: na de einddatum kan er niet meer gestemd worden.
    proposals.advance_loaded([proposal])
    rnd = proposal.open_round  # stap 5c: een lopende extra publieke ronde
    if rnd is None and proposal.phase != 'stemmen':
        abort(403)
    if not current_user.can_vote():
        abort(403)
    choice = request.form.get('choice')
    if choice not in VOTE_CHOICES:
        abort(400)
    if rnd is not None:
        proposals.cast_round_vote(rnd, current_user, choice)
    else:
        proposals.cast_vote(proposal, current_user, choice)
    from app import digest
    digest.auto_follow(proposal, current_user)  # meedoen is volgen (fase E, stap 5b)
    db.session.commit()
    return redirect(url_for('forum.forum_thread', thread_id=thread.id) + '#stemmen')


# ── Fase E, stap 5b: volgen ───────────────────────────────────────────────

@forum_bp.route('/forum/<int:thread_id>/voorstel/volgen', methods=['POST'])
@login_required
def proposal_follow(thread_id):
    """Volg een publiek voorstel, of ontvolg het. Volgen geeft hoogstens één
    samenvatting per dag; bij een event is iedereen live bij."""
    from app import digest
    thread = Thread.query.get_or_404(thread_id)
    proposal = thread.proposal
    if proposal is None or not proposal.is_public:
        abort(404)
    _abort_if_thread_removed(thread)
    _require_csrf()
    if request.form.get('action') == 'ontvolgen':
        digest.unfollow(proposal, current_user)
    else:
        digest.follow(proposal, current_user)
    db.session.commit()
    return redirect(url_for('forum.forum_thread', thread_id=thread.id) + '#voorstel')


# ── Fase E, stap 5c: een extra publieke stemronde ─────────────────────────

@forum_bp.route('/forum/<int:thread_id>/voorstel/ronde', methods=['POST'])
@login_required
def proposal_open_round(thread_id):
    """De indiener of een admin opent in het vervolg een nieuwe, altijd
    publieke stemronde op dezelfde stelling, met een vaste stemperiode.
    Feiten en discussie blijven staan."""
    from app import digest, proposals
    thread = Thread.query.get_or_404(thread_id)
    proposal = thread.proposal
    if proposal is None:
        abort(404)
    _abort_if_thread_removed(thread)
    proposals.advance_loaded([proposal])
    if not proposals.can_open_round(proposal, current_user):
        abort(403)
    _require_csrf()
    minutes, error = proposals.parse_round_duration(request.form, proposals.get_max_days())
    if error:
        _stash_form_state(f'feit-{thread.id}', {'round': error},
                          {'duur_ronde': request.form.get('duur_ronde', ''),
                           'eenheid_ronde': request.form.get('eenheid_ronde', 'dagen')})
        return redirect(url_for('forum.forum_thread', thread_id=thread.id) + '#voorstel', code=303)
    proposals.open_round(proposal, current_user, minutes)
    db.session.flush()
    digest.follow(proposal, current_user)  # nu publiek: de opener volgt het voorstel
    db.session.commit()
    return redirect(url_for('forum.forum_thread', thread_id=thread.id) + '#stemmen')
