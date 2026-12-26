"""The demo content of a brand (step 4, part F).

A brand with a file app/brands/<slug>/demo.json (Wikipolitics: six issues,
approved by Gerhard on 26 December 2026) gets that content once, when its
database is migrated (migrations.migrate_current); there is no command of its
own. An AppSetting row marks it as made, so an issue a moderator deletes does
not come back. The English text is in demo.en.json next to it ({Dutch: English});
it is stored as a handwritten translation, so no AI is called: no translation,
no quality assessment (demo posts are skipped) and no background figures (no
selection is started).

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
import os
import secrets
from datetime import datetime, timedelta

from app import db, tenants

DEMO_DOMAIN = 'demo.invalid'
MARKER = 'brand_demo_seeded'
SUPPORT_THRESHOLD = 3       # the demo has up to five supporters per recommendation
TEST_DAYS = 21              # the current phase lasts this long from the moment the demo is made
NEXT_DAYS = 7               # every later phase


def is_demo_address(address):
    return bool(address) and address.strip().lower().endswith('@' + DEMO_DOMAIN)


def is_demo_account(user):
    return is_demo_address(getattr(user, 'email', None))


def _folder(slug=None):
    return os.path.join(os.path.dirname(__file__), 'brands', slug or tenants.slug())


def has_demo(slug=None):
    return os.path.exists(os.path.join(_folder(slug), 'demo.json'))


def seed_once(now=None):
    """Make the demo of the current brand, once. Returns the number of issues made."""
    from app.models import AppSetting
    if not has_demo() or db.session.get(AppSetting, MARKER) is not None:
        return 0
    with open(os.path.join(_folder(), 'demo.json'), encoding='utf-8') as f:
        data = json.load(f)
    english_path = os.path.join(_folder(), 'demo.en.json')
    english = {}
    if os.path.exists(english_path):
        with open(english_path, encoding='utf-8') as f:
            english = json.load(f)
    now = now or datetime.utcnow()
    people = {name: _account(name) for name in data['gebruikers']}
    for index, item in enumerate(data['vraagstukken']):
        # One minute apart, so the overview shows them in the order of the file (newest first: the last).
        _issue(item, people, english, now - timedelta(minutes=len(data['vraagstukken']) - index))
    db.session.add(AppSetting(key=MARKER, value=1, updated_at=now))
    db.session.commit()
    return len(data['vraagstukken'])


def _account(name):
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
        db.session.flush()
    return user


def _translate(obj, field, text, english):
    from app import content_i18n
    if text and text in english:
        content_i18n.set_translation(obj, field, 'en', english[text])


def _schedule(phase, start):
    """(starts, adjust starts, voting starts, voting ends): the phase `phase` runs from `start` for TEST_DAYS."""
    order = ('feiten', 'bijstellen', 'stemmen')
    position = order.index(phase) if phase in order else 0
    edges, moment = [], start - timedelta(days=NEXT_DAYS * position)
    for step in range(4):
        edges.append(moment)
        moment += timedelta(days=TEST_DAYS if step == position else NEXT_DAYS)
    return edges


def _post(thread, user, when, body, english, **values):
    from app.models import Post
    post = Post(thread_id=thread.id, user_id=user.id, author_name=user.username, author_username=user.username,
                author_role='member', body=body, source_lang='nl', is_demo=True, vote_count=0,
                created_at=when, **values)
    db.session.add(post)
    db.session.flush()
    _translate(post, 'body', body, english)
    return post


def _issue(item, people, english, now):
    from app import content_i18n, districts, phases as _phases
    from app.models import (THREAD_EYEBROWS, Issue, IssueProposal, IssueProposalSupport, IssueProposalVersion,
                            Thread)
    phase = item['fase']
    edges = _schedule(phase, now)
    position = ('feiten', 'bijstellen', 'stemmen').index(phase)
    author = people[item['door']]
    area = dict(item.get('gebied') or {})
    district = area.pop('area_district', None)
    issue = Issue(title=item['titel'], intro=item['inleiding'], kind='online', phase=phase, lang='nl',
                  created_by_id=author.id, created_at=edges[0], theme=item.get('thema'),
                  support_threshold=SUPPORT_THRESHOLD, proposal_threshold_pct=50, show_interim=True,
                  final_vote=True, phase_set=_phases.encode(_phases.of_brand()),
                  starts_at=edges[0], adjust_starts_at=edges[1], vote_starts_at=edges[2], vote_ends_at=edges[3],
                  phase_started_at=edges[position], phase_deadline=edges[position + 1], **area)
    if district:
        issue.area_district_id = districts.get_or_create(district).id
    db.session.add(issue)
    db.session.flush()
    _translate(issue, 'title', issue.title, english)
    _translate(issue, 'intro', issue.intro, english)
    thread = Thread(title_prefix=issue.title, source_lang='nl', is_demo=True, created_at=edges[0])
    db.session.add(thread)
    db.session.flush()
    content_i18n.set_label(thread, 'eyebrow', THREAD_EYEBROWS['issue'])
    _translate(thread, 'title_prefix', issue.title, english)
    issue.thread_id = thread.id
    _post(thread, author, edges[0], issue.intro, english, is_op=True)

    # The facts, the dialogue and the recommendations, spread over the time the issue has run.
    when = edges[0] + timedelta(hours=2)
    step = max((now - edges[0]) / 12, timedelta(minutes=5)) if now > edges[0] else timedelta(minutes=5)
    for fact in item.get('feiten', ()):
        source = fact['bron'] + (f', {fact["link"]}' if fact.get('link') else '')
        post = _post(thread, people[fact['door']], when, fact['tekst'], english, kind='feit',
                     fact_direction=fact.get('richting', 'neutraal'), fact_type='feit', fact_source=source,
                     fact_title=fact['titel'])
        _translate(post, 'fact_title', fact['titel'], english)
        when += step
    for opening in item.get('dialoog', ()):
        top = _post(thread, people[opening['door']], when, opening['tekst'], english)
        when += step / 2
        for answer in opening.get('antwoorden', ()):
            _post(thread, people[answer['door']], when, answer['tekst'], english, parent_id=top.id)
            when += step / 2
    for rec in item.get('aanbevelingen', ()):
        user = people[rec['door']]
        proposal = IssueProposal(issue_id=issue.id, statement=rec['stelling'], explanation=rec.get('toelichting'),
                                 created_by_id=user.id, created_at=when, lang='nl')
        db.session.add(proposal)
        db.session.flush()
        version = IssueProposalVersion(proposal_id=proposal.id, number=1, statement=proposal.statement,
                                       explanation=proposal.explanation, created_at=when)
        db.session.add(version)
        db.session.flush()
        for obj in (proposal, version):
            _translate(obj, 'statement', proposal.statement, english)
            _translate(obj, 'explanation', proposal.explanation, english)
        for name in rec.get('steun', ()):
            db.session.add(IssueProposalSupport(proposal_id=proposal.id, user_id=people[name].id,
                                                created_at=when + timedelta(hours=1)))
        when += step
    db.session.flush()
    return issue
