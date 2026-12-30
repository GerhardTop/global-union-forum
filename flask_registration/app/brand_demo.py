"""The demo content of a brand (step 4, part F; version 2 of 29 December 2026).

A brand with a file app/brands/<slug>/demo.json (Wikipolitics: eight issues,
docs/demo-wikipolitics-v2.md, approved by Gerhard on 29 December 2026) gets
that content once, when its database is migrated (migrations.migrate_current);
there is no command of its own. An AppSetting row (MARKER) marks it as made,
so an issue a moderator deletes does not come back. The marker of the first
version (OLD_MARKERS) does not stop the second and never makes the first again.

The file, per text one object with every enabled language:
  gebruikers     {name: {"land": ISO2, "taal": language}}: every account has a
                 country it shows next to its name, and writes in its language;
  vraagstukken   [{titel, inleiding, thema, gebied, fase, door, feiten, dialoog,
                 aanbevelingen}]: titel, inleiding, the title and text of a fact,
                 the text of a dialogue item and the statement and explanation of
                 a recommendation are {language: text}. The original of a text is
                 in the language of the account that wrote it; the other
                 languages are stored as handwritten translations, so no AI is
                 called: no translation, no quality assessment (demo posts are
                 skipped) and no background figures (no selection is started).
                 The source of a fact (bron) is one string, in the author's language.

Before the new content is made, the demo issues of an earlier version go
(remove_old): an issue made by a demo account goes with issues.purge, unless a
real account took part in it (a post, a fact, a reaction, a like, a
recommendation, support or a vote); then it stays as it is and the log says
which and why. A demo account of an earlier version that is not in the file
and has nothing left goes too.

The accounts of the demo have an address under DEMO_DOMAIN, a domain that
cannot receive mail: nobody can log in with them (a random password, no
reset mail, no Google account), mail.send_email sends them nothing, the
monthly figures leave them out, they cannot get a moderating role and they
cannot vote.

The phases are counted from the moment the content is made, so that the
current phase of every issue lasts three more weeks (TEST_DAYS): long enough
for a test with a group.
"""
import json
import logging
import os
import secrets
from datetime import datetime, timedelta

import sqlalchemy as sa

from app import db, tenants

log = logging.getLogger(__name__)

DEMO_DOMAIN = 'demo.invalid'
MARKER = 'brand_demo_seeded_v2'
OLD_MARKERS = ('brand_demo_seeded',)
SUPPORT_THRESHOLD = 3       # the demo has up to five supporters per recommendation
TEST_DAYS = 21              # the current phase lasts this long from the moment the demo is made
NEXT_DAYS = 7               # every later phase
PHASE_ORDER = ('feiten', 'bijstellen', 'stemmen')

# The texts of the file: per issue, per fact, per dialogue item and per recommendation.
ISSUE_TEXTS = ('titel', 'inleiding')
FACT_TEXTS = ('titel', 'tekst')
POST_TEXTS = ('tekst',)
RECOMMENDATION_TEXTS = ('stelling', 'toelichting')

# What a demo account may still have when it goes: its own reading marks, follows and notifications.
_CLEARABLE = (('role_changes', 'user_id'), ('issue_follows', 'user_id'), ('issue_reads', 'user_id'),
              ('issue_proposal_reads', 'user_id'), ('notifications', 'user_id'), ('notifications', 'actor_id'),
              ('digests', 'user_id'), ('participant_profiles', 'user_id'), ('event_follows', 'user_id'))


def is_demo_address(address):
    return bool(address) and address.strip().lower().endswith('@' + DEMO_DOMAIN)


def is_demo_account(user):
    return is_demo_address(getattr(user, 'email', None))


def _folder(slug=None):
    return os.path.join(os.path.dirname(__file__), 'brands', slug or tenants.slug())


def has_demo(slug=None):
    return os.path.exists(os.path.join(_folder(slug), 'demo.json'))


def load(slug=None):
    with open(os.path.join(_folder(slug), 'demo.json'), encoding='utf-8') as f:
        return json.load(f)


def seed_once(now=None):
    """Make the demo of the current brand, once: first the old demo goes
    (remove_old), then the new content comes. Returns the number of issues made."""
    from app.models import AppSetting
    if not has_demo() or db.session.get(AppSetting, MARKER) is not None:
        return 0
    data = load()
    now = now or datetime.utcnow()
    remove_old(keep_accounts=set(data['gebruikers']))
    people = {name: _account(name, info, now) for name, info in data['gebruikers'].items()}
    for index, item in enumerate(data['vraagstukken']):
        # One minute apart, so the overview shows them in the order of the file (newest first: the last).
        _issue(item, people, now - timedelta(minutes=len(data['vraagstukken']) - index))
    db.session.add(AppSetting(key=MARKER, value=1, updated_at=now))
    db.session.commit()
    log.info('Brand %s: demo version 2 made (%d issues)', tenants.slug(), len(data['vraagstukken']))
    return len(data['vraagstukken'])


# ── A language switched on later (30 December 2026) ──────────────────────────

def add_languages():
    """Give the demo that is already made the texts of a language switched on later
    (its handwritten translation from the file), at every migration: idempotent. An
    issue, fact, post or recommendation is found by its author (an account of the
    demo) and its original text; one that is gone or edited stays as it is, and so does
    a handwritten translation that is there (a machine translation is replaced).
    Nothing is made or removed. Returns the number of texts added."""
    from app.models import AppSetting, Issue, IssueProposal, IssueProposalVersion, Post, Thread, User
    if not has_demo() or db.session.get(AppSetting, MARKER) is None:
        return 0
    data = load()
    people = {u.username: u for u in User.query.filter(User.email.like('%@' + DEMO_DOMAIN))}
    added = 0

    def give(obj, field, texts):
        nonlocal added
        from app import content_i18n, i18n
        if obj is None:
            return
        for code in i18n.enabled_codes():
            if texts.get(code) and content_i18n.view(obj, field, code).kind in ('pending', 'machine'):
                content_i18n.set_translation(obj, field, code, texts[code])
                added += 1

    for item in data['vraagstukken']:
        author = people.get(item['door'])
        if author is None:
            continue
        issue = Issue.query.filter_by(created_by_id=author.id, title=item['titel'][author.lang]).first()
        if issue is None:
            continue
        give(issue, 'title', item['titel'])
        give(issue, 'intro', item['inleiding'])
        thread = db.session.get(Thread, issue.thread_id) if issue.thread_id else None
        if thread is None:
            continue
        give(thread, 'title_prefix', item['titel'])

        def post(name, texts, **where):
            user = people.get(name)
            if user is None:
                return None
            return Post.query.filter_by(thread_id=thread.id, user_id=user.id, body=texts[user.lang],
                                        **where).first()
        give(post(item['door'], item['inleiding'], is_op=True), 'body', item['inleiding'])
        for fact in item.get('feiten', ()):
            found = post(fact['door'], fact['tekst'], kind='feit')
            give(found, 'body', fact['tekst'])
            give(found, 'fact_title', fact['titel'])
        for opening in item.get('dialoog', ()):
            give(post(opening['door'], opening['tekst']), 'body', opening['tekst'])
            for answer in opening.get('antwoorden', ()):
                give(post(answer['door'], answer['tekst']), 'body', answer['tekst'])
        for rec in item.get('aanbevelingen', ()):
            user = people.get(rec['door'])
            if user is None:
                continue
            proposal = IssueProposal.query.filter_by(issue_id=issue.id, created_by_id=user.id,
                                                     statement=rec['stelling'][user.lang]).first()
            if proposal is None:
                continue
            versions = IssueProposalVersion.query.filter_by(proposal_id=proposal.id,
                                                            statement=proposal.statement).all()
            for obj in [proposal, *versions]:
                give(obj, 'statement', rec['stelling'])
                if obj.explanation:
                    give(obj, 'explanation', rec.get('toelichting') or {})
    if added:
        db.session.commit()
        log.info('Brand %s: demo texts added in a new language (%d texts)', tenants.slug(), added)
    return added


# ── The old demo ─────────────────────────────────────────────────────────────

def _demo_user_ids():
    from app.models import User
    return {uid for (uid,) in db.session.query(User.id).filter(User.email.like('%@' + DEMO_DOMAIN))}


def real_participation(issue, demo_ids=None):
    """What real accounts (not of the demo) did in this issue: a list of
    reasons, empty when nothing. System posts (phase changes, figures) do not count."""
    from app.models import (SYSTEM_ROLE, FactDispute, FactUsefulVote, IssueProposal, IssueProposalFact, IssueProposalSupport,
                            IssueProposalVote, Post, PostLike)
    demo_ids = _demo_user_ids() if demo_ids is None else demo_ids

    def real(column):
        return sa.or_(column.is_(None), column.notin_(demo_ids)) if demo_ids else sa.true()

    prop_ids = [pid for (pid,) in db.session.query(IssueProposal.id).filter(IssueProposal.issue_id == issue.id)]
    posts = Post.query.filter(sa.or_(Post.thread_id == issue.thread_id,
                                     Post.issue_proposal_id.in_(prop_ids) if prop_ids else sa.false()))
    post_ids = [pid for (pid,) in posts.with_entities(Post.id)]
    reasons = []
    count = posts.filter(real(Post.user_id), sa.or_(Post.author_role.is_(None), Post.author_role != SYSTEM_ROLE)).count()
    if count:
        reasons.append(f'{count} posts')
    if post_ids:
        count = PostLike.query.filter(PostLike.post_id.in_(post_ids), real(PostLike.user_id)).count()
        if count:
            reasons.append(f'{count} likes')
        count = FactUsefulVote.query.filter(FactUsefulVote.fact_post_id.in_(post_ids), real(FactUsefulVote.user_id)).count()
        if count:
            reasons.append(f'{count} fact votes')
        count = FactDispute.query.filter(FactDispute.fact_post_id.in_(post_ids), real(FactDispute.user_id)).count()
        if count:
            reasons.append(f'{count} fact disputes')
    if prop_ids:
        for label, model, column in (('recommendations', IssueProposal, IssueProposal.created_by_id),
                                     ('supports', IssueProposalSupport, IssueProposalSupport.user_id),
                                     ('votes', IssueProposalVote, IssueProposalVote.user_id),
                                     ('linked facts', IssueProposalFact, IssueProposalFact.linked_by_id)):
            key = model.id if model is IssueProposal else model.proposal_id
            query = model.query.filter(key.in_(prop_ids), real(column))
            if model is IssueProposalVote:
                query = query.filter(IssueProposalVote.user_id.isnot(None))
            count = query.count()
            if count:
                reasons.append(f'{count} {label}')
    return reasons


def remove_old(issues=None, keep_accounts=()):
    """Remove the demo issues of an earlier version: every issue made by a
    demo account (or the given ones), unless a real account took part in it.
    Then the demo accounts that are not in keep_accounts and have nothing
    left. Logs what went and what stayed, and why. Commits.
    Returns (removed titles, [(kept title, reasons)])."""
    from app import issues as _issues
    from app.models import Issue, User
    demo_ids = _demo_user_ids()
    if issues is None:
        issues = Issue.query.filter(Issue.created_by_id.in_(demo_ids)).order_by(Issue.id).all() if demo_ids else []
    removed, kept = [], []
    for issue in issues:
        reasons = real_participation(issue, demo_ids)
        if reasons:
            kept.append((issue.title, reasons))
            log.warning('Brand %s: old demo issue %d %r kept: real accounts took part (%s)',
                        tenants.slug(), issue.id, issue.title, ', '.join(reasons))
            continue
        removed.append(issue.title)
        log.info('Brand %s: old demo issue %d %r removed', tenants.slug(), issue.id, issue.title)
        _issues.purge(issue, commit=False)
    db.session.commit()
    for user in User.query.filter(User.id.in_(demo_ids)).order_by(User.id).all() if demo_ids else []:
        if user.username in keep_accounts:
            continue
        left = _references(user.id)
        if left:
            log.info('Brand %s: old demo account %s kept (%s)', tenants.slug(), user.username, ', '.join(left))
            continue
        for table, column in _CLEARABLE:
            if table in db.metadata.tables:
                t = db.metadata.tables[table]
                db.session.execute(t.delete().where(t.c[column] == user.id))
        db.session.delete(user)
        log.info('Brand %s: old demo account %s removed', tenants.slug(), user.username)
    db.session.commit()
    return removed, kept


def _references(user_id):
    """Which tables still point at this account, apart from _CLEARABLE."""
    clearable = set(_CLEARABLE)
    found = []
    for table in db.metadata.sorted_tables:
        for column in table.columns:
            if (table.name, column.name) in clearable:
                continue
            if any(fk.column.table.name == 'users' and fk.column.name == 'id' for fk in column.foreign_keys):
                if db.session.execute(sa.select(sa.func.count()).select_from(table)
                                      .where(column == user_id)).scalar():
                    found.append(f'{table.name}.{column.name}')
    return found


# ── The new demo ─────────────────────────────────────────────────────────────

def _account(name, info, now):
    from app import bcrypt
    from app.models import User
    email = f'{name}@{DEMO_DOMAIN}'
    user = User.query.filter_by(email=email).first()
    if user is None:
        user = User(username=name, email=email, verified=True,
                    password_hash=bcrypt.generate_password_hash(secrets.token_hex(24)).decode('utf-8'))
        user.set_role('contributor')
        user.accept_rules()
        user.digest_email = False
        db.session.add(user)
    user.country, user.lang = info['land'], info['taal']
    user.show_country, user.country_confirmed_at = True, now
    db.session.flush()
    return user


def _texts(obj, field, texts, src):
    """The other languages of `texts` as handwritten translations of obj.field (original in src)."""
    from app import content_i18n, i18n
    for code in i18n.enabled_codes():
        if code != src and texts.get(code):
            content_i18n.set_translation(obj, field, code, texts[code])


def _schedule(phase, start):
    """(starts, adjust starts, voting starts, voting ends): the phase `phase` runs from `start` for TEST_DAYS."""
    position = PHASE_ORDER.index(phase) if phase in PHASE_ORDER else 0
    edges, moment = [], start - timedelta(days=NEXT_DAYS * position)
    for step in range(4):
        edges.append(moment)
        moment += timedelta(days=TEST_DAYS if step == position else NEXT_DAYS)
    return edges


def _post(thread, user, when, texts, **values):
    from app.models import Post
    src = user.lang
    post = Post(thread_id=thread.id, user_id=user.id, author_name=user.username, author_username=user.username,
                author_role='member', body=texts[src], source_lang=src, is_demo=True, vote_count=0,
                created_at=when, **values)
    db.session.add(post)
    db.session.flush()
    _texts(post, 'body', texts, src)
    return post


def _issue(item, people, now):
    from app import content_i18n, districts, phases as _phases
    from app.models import (THREAD_EYEBROWS, Issue, IssueProposal, IssueProposalSupport, IssueProposalVersion,
                            Thread)
    phase = item['fase']
    edges = _schedule(phase, now)
    position = PHASE_ORDER.index(phase)
    author = people[item['door']]
    src = author.lang
    area = dict(item.get('gebied') or {})
    district = area.pop('area_district', None)
    issue = Issue(title=item['titel'][src], intro=item['inleiding'][src], kind='online', phase=phase, lang=src,
                  created_by_id=author.id, created_at=edges[0], theme=item.get('thema'),
                  support_threshold=SUPPORT_THRESHOLD, proposal_threshold_pct=50, show_interim=True,
                  final_vote=True, phase_set=_phases.encode(_phases.of_brand()),
                  starts_at=edges[0], adjust_starts_at=edges[1], vote_starts_at=edges[2], vote_ends_at=edges[3],
                  phase_started_at=edges[position], phase_deadline=edges[position + 1], **area)
    if district:
        issue.area_district_id = districts.get_or_create(district).id
    db.session.add(issue)
    db.session.flush()
    _texts(issue, 'title', item['titel'], src)
    _texts(issue, 'intro', item['inleiding'], src)
    thread = Thread(title_prefix=issue.title, source_lang=src, is_demo=True, created_at=edges[0])
    db.session.add(thread)
    db.session.flush()
    content_i18n.set_label(thread, 'eyebrow', THREAD_EYEBROWS['issue'])
    _texts(thread, 'title_prefix', item['titel'], src)
    issue.thread_id = thread.id
    _post(thread, author, edges[0], item['inleiding'], is_op=True)

    # The facts, the dialogue and the recommendations, spread over the time the issue has run.
    when = edges[0] + timedelta(hours=2)
    step = max((now - edges[0]) / 12, timedelta(minutes=5)) if now > edges[0] else timedelta(minutes=5)
    for fact in item.get('feiten', ()):
        user = people[fact['door']]
        source = fact['bron'] + (f', {fact["link"]}' if fact.get('link') else '')
        post = _post(thread, user, when, fact['tekst'], kind='feit',
                     fact_direction=fact.get('richting', 'neutraal'), fact_type='feit', fact_source=source,
                     fact_title=fact['titel'][user.lang])
        _texts(post, 'fact_title', fact['titel'], user.lang)
        when += step
    for opening in item.get('dialoog', ()):
        top = _post(thread, people[opening['door']], when, opening['tekst'])
        when += step / 2
        for answer in opening.get('antwoorden', ()):
            _post(thread, people[answer['door']], when, answer['tekst'], parent_id=top.id)
            when += step / 2
    for rec in item.get('aanbevelingen', ()):
        user = people[rec['door']]
        code = user.lang
        explanation = rec.get('toelichting') or {}
        proposal = IssueProposal(issue_id=issue.id, statement=rec['stelling'][code],
                                 explanation=explanation.get(code) or None,
                                 created_by_id=user.id, created_at=when, lang=code)
        db.session.add(proposal)
        db.session.flush()
        version = IssueProposalVersion(proposal_id=proposal.id, number=1, statement=proposal.statement,
                                       explanation=proposal.explanation, created_at=when)
        db.session.add(version)
        db.session.flush()
        for obj in (proposal, version):
            _texts(obj, 'statement', rec['stelling'], code)
            if proposal.explanation:
                _texts(obj, 'explanation', explanation, code)
        for name in rec.get('steun', ()):
            db.session.add(IssueProposalSupport(proposal_id=proposal.id, user_id=people[name].id,
                                                created_at=when + timedelta(hours=1)))
        when += step
    db.session.flush()
    return issue
