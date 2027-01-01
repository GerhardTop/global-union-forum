"""Serve the app on its own SQLite database with the demo content and one
logged-in admin/moderator, for the browser checks in tests/test_mobile_overflow.py
and tests/test_mt_toggle.py. The demo issues and proposals get fake machine
translations ("[EN] ...") in every language, so the pages carry the label.

Usage: python tests/browser/serve_demo.py DB_FILE PORT (from flask_registration/).
GET /_as_admin logs the browser in. Only for tests: never imported by the app.
"""
import os
import sys

sys.path.insert(0, os.getcwd())
db_file, port = sys.argv[1], int(sys.argv[2])
os.environ['DATABASE_URL'] = f'sqlite:///{db_file}'
for key, value in (('SECRET_KEY', 'test-only'), ('RESEND_API_KEY', 'fake'),
                   ('GOOGLE_CLIENT_ID', 'fake'), ('GOOGLE_CLIENT_SECRET', 'fake')):
    os.environ.setdefault(key, value)
# Never the AI, also not with the key the suite sets (conftest: "fake") or one
# from .env: without a key quality._client() makes no client, so a translation
# on request or after saving fails at once instead of waiting on the network
# (a slow answer kept the browser checks from reaching "networkidle").
os.environ['ANTHROPIC_API_KEY'] = ''

# GUF_ALL_LANGUAGES=1: every language of the register switched on, also those
# without a catalog yet (their texts in English), for the language choice with
# ten languages (tests/test_mobile_overflow.py).
import config  # noqa: E402
if os.environ.get('GUF_ALL_LANGUAGES') == '1':
    config.ENABLED_LANGUAGES = [language['code'] for language in config.LANGUAGES]

import app.quality as quality  # noqa: E402
quality.schedule_judgement = lambda *a, **k: None   # no AI calls

from app import bcrypt, create_app, db  # noqa: E402

app = create_app()
app.config.update(WTF_CSRF_ENABLED=False, RATELIMIT_ENABLED=False)
try:
    from app import limiter
    limiter.enabled = False
except ImportError:
    pass

with app.app_context():
    from app import demo_seed
    from app.models import User
    demo_seed.seed_demo_issues()
    admin = User(username='browser_admin', email='browser_admin@example.com', verified=True, is_admin=True,
                 first_name='Browser', last_name='Admin',
                 password_hash=bcrypt.generate_password_hash('Sterk1!ww').decode())
    admin.set_role('moderator')
    admin.accept_rules()
    db.session.add(admin)
    db.session.commit()

    # Background figures: one chart fact on the first issue, from the OWID
    # fixture (no AI, no network), so the chart page can be checked too.
    import json as _json
    from app import background_figures
    from app.models import Issue
    from app.sources import owid
    _folder = os.path.join(os.getcwd(), 'tests', 'data', 'owid')
    _slug = 'military-spending-as-a-share-of-gdp-sipri'
    with open(os.path.join(_folder, f'{_slug}.csv'), encoding='utf-8') as _f:
        _csv = _f.read()
    with open(os.path.join(_folder, f'{_slug}.metadata.json'), encoding='utf-8') as _f:
        _meta = _json.load(_f)
    _parsed = owid.parse(_csv, _meta, slug=_slug)
    _issue = Issue.query.order_by(Issue.id).first()
    background_figures.publish(background_figures.Context(issue=_issue), background_figures.Outcome(
        status='done', accepted=[background_figures.Accepted(
            slug=_slug, parsed=_parsed, metadata=_meta, keys=['POL', 'FRA', 'DEU', 'NLD', 'ESP', 'USA'],
            average_key=None, year_from=2016, year_to=2025, proposal_ids=[],
            reason='The chart shows how much each country spends on its armed forces compared with its economy.')]))
    db.session.commit()

    # Multilingual phase 2: machine translations of the demo issues and
    # proposals, so the pages carry the label. A fake translator ("[EN] ..."),
    # never the AI.
    from types import SimpleNamespace
    from app import content_jobs

    class _FakeTranslator:
        def __init__(self):
            self.messages = self

        def create(self, **kw):
            prompt = kw['messages'][0]['content']
            language = kw['system'].split(' into ', 1)[1].split('.', 1)[0]
            code = {entry['english']: entry['code'].upper() for entry in config.LANGUAGES}[language]
            return SimpleNamespace(content=[SimpleNamespace(text=f'[{code}] ' + prompt.split('<source>\n', 1)[1].rsplit('\n</source>', 1)[0])])

    content_jobs.backfill(limit=100000, client=_FakeTranslator())


@app.route('/_ready')
def _ready():
    """Which server this is (its database file): with pytest-xdist several
    demo servers run at once, each on its own port; the fixture waits for
    its own answer, not for any server on that port."""
    return db_file


@app.route('/_as_admin')
def _as_admin():
    from flask import redirect, request, session
    from flask_login import login_user
    login_user(User.query.filter_by(username='browser_admin').first())
    session['lang'] = request.args.get('lang', 'nl')
    return redirect('/')


@app.route('/_as_google')
def _as_google():
    """A new account from signing up with Google (placeholder username, rules
    not accepted yet), signed in: the page /kies-gebruikersnaam
    (tests/test_join_fields.py)."""
    import uuid
    from flask import redirect, request, session
    from flask_login import login_user
    code = uuid.uuid4().hex[:10]
    user = User(username=f'user_{code}', email=f'g_{code}@example.com', google_id=code, verified=True,
                password_hash=bcrypt.generate_password_hash(code).decode())
    db.session.add(user)
    db.session.commit()
    login_user(user)
    session['lang'] = request.args.get('lang', 'nl')
    return redirect('/kies-gebruikersnaam')


@app.route('/_expire')
def _expire():
    """The session runs out: signed in and last active three days ago
    (for the drafts check, tests/test_drafts_browser.py)."""
    from flask import redirect, session
    from app import sessions
    session[sessions.LOGIN_AT] = session[sessions.LAST_ACTIVE] = sessions._now() - 3 * 24 * 3600
    return redirect('/')


@app.route('/_chart')
def _chart():
    """The chart page of the demo chart (its id depends on the seed)."""
    from flask import redirect, request, url_for
    from app.models import FactChart
    chart = FactChart.query.order_by(FactChart.id).first()
    return redirect(url_for('issues.chart_page', issue_id=chart.issue_id, post_id=chart.post_id, **request.args))



@app.route('/_discussion')
def _discussion():
    """The conversation of the demo issue with the most first replies (for the live discussion)."""
    from flask import redirect, request, url_for
    from app.models import Issue, Post

    def firsts(issue):
        posts = Post.query.filter_by(thread_id=issue.thread_id).all()
        ops = {p.id for p in posts if p.is_op}
        return sum(1 for p in posts if p.parent_id in ops and not p.is_fact and p.issue_proposal_id is None)
    best = max((i for i in Issue.query.all() if i.thread_id), key=firsts)
    return redirect(url_for('forum.forum_thread', thread_id=best.thread_id, **request.args))


_DIALOGUE = {}


@app.route('/_dialogue')
def _dialogue():
    """PROPOSAL_DIALOGUE and EVENT_MANUAL_CLOSE (tests/test_dialogue_browser.py):
    once per server a proposal of browser_admin with two versions, a reaction
    with a reply on version 1 and a branch of five levels on version 2, and two
    events of browser_admin that began (one in the voting phase). JSON."""
    import json as _j
    from datetime import datetime as _dt, timedelta as _td
    from flask import Response
    from app import events, issue_lifecycle, issue_proposals as ip, issues
    from app.models import EventDay, Post
    if not _DIALOGUE:
        admin = User.query.filter_by(username='browser_admin').first()
        admin.can_organise_events = True
        people = []
        for n in range(3):
            u = User(username=f'dialoog_{n}', email=f'dialoog_{n}@example.com', verified=True,
                     password_hash=bcrypt.generate_password_hash('Sterk1!ww').decode())
            u.accept_rules()
            db.session.add(u)
            people.append(u)
        db.session.commit()
        issue = issues.create({'title': 'Dialoog bij een voorstel', 'intro': 'Uitleg.', 'kind': 'online'},
                              admin, lang='nl')
        db.session.commit()
        proposal = ip.create(issue, admin, 'Een stelling over bomen')
        db.session.commit()

        def post(user, body, parent=None, version=None):
            row = Post(thread_id=issue.thread_id, user_id=user.id, author_name='', author_username=user.username,
                       body=body, source_lang='nl', issue_proposal_id=proposal.id,
                       proposal_version=version or ip.current_version(proposal),
                       parent_id=parent.id if parent else None)
            db.session.add(row)
            db.session.commit()
            return row
        old_top = post(people[0], 'Reactie op de eerste versie')
        old_reply = post(people[1], 'Antwoord onder de eerste versie', parent=old_top)
        ip.revise(proposal, 'Een stelling over bomen en struiken', 'Nieuwe toelichting.')
        issue.phase = 'bijstellen'
        db.session.commit()
        chain, parent = [], None
        for level in range(5):
            parent = post(people[level % 3], f'Niveau {level + 1} van de tak', parent=parent)
            chain.append(parent.id)

        def event(code, voting):
            values, errors = events.parse_form(_Form({
                'name': f'Avond {code}', 'note': '', 'format': 'location', 'location': 'Forum', 'online_url': '',
                'event_day': '2027-01-15', 'event_from': '19:00', 'event_to': '22:00', 'everyone_votes': '1'}))
            ev = events.create(values, admin, lang='nl')
            ev.code = code
            now = _dt.utcnow()
            ev.days = [EventDay(starts_at=now - _td(hours=2), ends_at=now + _td(hours=2))]
            db.session.commit()
            i = issues.create({'title': f'Vraag bij {code}', 'intro': 'Uitleg.', 'kind': 'event', 'event_id': ev.id},
                              admin, lang='nl')
            db.session.commit()
            if voting:
                i.support_threshold = 1
                p = ip.create(i, admin, 'Stelling om over te stemmen')
                db.session.flush()
                ip.support(p, people[0])
                issue_lifecycle.set_phase(i, 'stemmen', now - _td(minutes=30))
                ev.phase = 'stemmen'
                db.session.commit()
            return code
        _DIALOGUE.update(proposal=f'/vraagstuk/{issue.id}/voorstel/{proposal.id}', old_reply=old_reply.id,
                         old_top=old_top.id, chain=chain, thread=issue.thread_id,
                         plain=event('DLGPLAN2', False), voting=event('DLGVOTE2', True))
    return Response(_j.dumps(_DIALOGUE), mimetype='application/json')


_FINAL = {}


@app.route('/_final_vote')
def _final_vote():
    """FINAL_VOTE_PHASE (tests/test_final_vote_browser.py): once per server an
    issue of browser_admin in the phase of the summary proposal and one in the
    final vote, each with its summary proposal, and an event before the step to
    the final vote with two issues, one without a summary proposal. JSON."""
    import json as _j
    from datetime import datetime as _dt, timedelta as _td
    from flask import Response
    from app import events, issue_lifecycle, issue_proposals as ip, issues
    from app.models import EventDay
    if not _FINAL:
        admin = User.query.filter_by(username='browser_admin').first()
        admin.can_organise_events = True
        now = _dt.utcnow().replace(microsecond=0)

        def planned(title, start, phase):
            issue = issues.create({
                'title': title, 'intro': 'Uitleg.', 'kind': 'online', 'final_vote': True,
                'starts_at': start - _td(days=21), 'adjust_starts_at': start - _td(days=14),
                'vote_starts_at': start - _td(days=7), 'vote_ends_at': start,
                'final_vote_starts_at': start + _td(days=7), 'final_vote_ends_at': start + _td(days=14)}, admin, lang='nl')
            db.session.commit()
            issue_lifecycle.set_phase(issue, 'samenvatten', start)
            final = ip.create_final(issue, admin, 'Plant in elke straat bomen', 'De toelichting.')
            db.session.flush()
            if phase == 'eindstemming':
                issue_lifecycle.set_phase(issue, phase, start + _td(days=7))
            db.session.commit()
            return {'issue': f'/vraagstuk/{issue.id}', 'proposal': f'/vraagstuk/{issue.id}/voorstel/{final.id}'}
        _FINAL['summary'] = planned('Hoe wordt de straat groener?', now - _td(days=2), 'samenvatten')
        _FINAL['vote'] = planned('Hoe wordt het plein groener?', now - _td(days=9), 'eindstemming')
        values, errors = events.parse_form(_Form({
            'name': 'Avond over bomen', 'note': '', 'format': 'location', 'location': 'Forum', 'online_url': '',
            'event_day': '2027-01-15', 'event_from': '19:00', 'event_to': '22:00', 'everyone_votes': '1',
            'final_vote': '1'}))
        ev = events.create(values, admin, lang='nl')
        ev.code = 'FNLVTE22'
        ev.days = [EventDay(starts_at=now - _td(hours=2), ends_at=now + _td(hours=2))]
        db.session.commit()
        for n in range(2):
            i = issues.create({'title': f'Vraag {n} over bomen', 'intro': 'Uitleg.', 'kind': 'event', 'event_id': ev.id},
                              admin, lang='nl')
            db.session.commit()
            issue_lifecycle.set_phase(i, 'samenvatten', now - _td(minutes=30))
            if n:
                ip.create_final(i, admin, 'Plant bomen op het plein')
        ev.phase = 'samenvatten'
        db.session.commit()
        _FINAL['event'] = f'/events/{ev.code}/beheer'
        _FINAL['confirm'] = f'/events/{ev.code}/volgende-fase'
    return Response(_j.dumps(_FINAL), mimetype='application/json')


# A very long word and a long link without spaces (tests/test_mobile_overflow.py):
# they must break, not widen the page. 120 letters, longer than 320 pixels in any font.
LONG_WORD = 'Arbeidsmarktontwikkelingsprogrammaverantwoordelijkheidsbesprekingsvoorbereidingscommissievergaderverslagenarchiefkasten'
LONG_LINK = 'https://voorbeeld.example/een/heel/lang/pad/zonder/spaties/' + 'document' * 12
_LONG = {}


@app.route('/_long')
def _long():
    """Once per server: the long word and link in everything users write (a
    title, an introduction, a fact, a contribution, a reply, a proposal and its
    explanation, a reaction, a conversation, an event, a report), and the pages
    that show them. JSON list of paths."""
    import json as _j
    from datetime import datetime as _dt, timedelta as _td
    from flask import Response
    from app import content_i18n, events, issue_proposals as ip, issues, tenants
    from app.models import EventDay, Post, PostReport, Thread
    if not _LONG:
        admin = User.query.filter_by(username='browser_admin').first()
        admin.can_organise_events = True
        writer = User(username='lang_woord', email='lang_woord@example.com', verified=True,
                      password_hash=bcrypt.generate_password_hash('Sterk1!ww').decode())
        writer.accept_rules()
        db.session.add(writer)
        db.session.commit()
        text = f'Tekst met {LONG_WORD} en een link {LONG_LINK} erin.'
        issue = issues.create({'title': f'Titel {LONG_WORD}', 'intro': text, 'kind': 'online'}, admin, lang='nl')
        db.session.commit()

        def post(thread_id, body, parent=None, **extra):
            row = Post(thread_id=thread_id, user_id=writer.id, author_name='', author_username=writer.username,
                       body=body, source_lang='nl', parent_id=parent.id if parent else None, **extra)
            db.session.add(row)
            db.session.commit()
            return row
        op = Post.query.filter_by(thread_id=issue.thread_id, is_op=True).first()
        fact = post(issue.thread_id, text, parent=op, kind='feit', fact_direction='voor', fact_type='onderzoek',
                    fact_source=LONG_LINK, fact_title=f'Feit {LONG_WORD[:90]}')
        first = post(issue.thread_id, text, parent=op)
        post(issue.thread_id, text, parent=first)
        proposal = ip.create(issue, writer, f'Stelling {LONG_WORD}', text)
        db.session.commit()
        post(issue.thread_id, text, issue_proposal_id=proposal.id, proposal_version=ip.current_version(proposal))
        thread = Thread(title_prefix=f'Gesprek {LONG_WORD}', source_lang='nl')
        db.session.add(thread)
        db.session.commit()
        content_i18n.set_label(thread, 'eyebrow', 'Conversation')
        start = post(thread.id, text, is_op=True)
        reply = post(thread.id, text, parent=start)
        db.session.add(PostReport(post_id=reply.id, reporter_id=admin.id, reason=text))
        event_paths = []
        if tenants.setting('EVENTS'):
            values, errors = events.parse_form(_Form({
                'name': f'Avond {LONG_WORD}', 'note': text, 'format': 'online', 'location': '', 'online_url': LONG_LINK,
                'event_day': '2027-01-15', 'event_from': '19:00', 'event_to': '22:00', 'everyone_votes': '1'}))
            assert not errors, errors
            ev = events.create(values, admin, lang='nl')
            now = _dt.utcnow()
            ev.days = [EventDay(starts_at=now - _td(hours=2), ends_at=now + _td(hours=2))]
            db.session.commit()
            asked = issues.create({'title': f'Vraag {LONG_WORD}', 'intro': text, 'kind': 'event', 'event_id': ev.id},
                                  admin, lang='nl')
            db.session.commit()
            event_paths = ['/events', f'/{ev.code}', f'/events/{ev.code}/beheer', f'/events/{ev.code}/instellingen',
                           f'/events/{ev.code}/beheer/{asked.id}', f'/vraagstuk/{asked.id}']
        base = f'/vraagstuk/{issue.id}'
        _LONG['paths'] = [base, f'{base}?vergroot=feiten', f'{base}?vergroot=voorstellen', f'{base}?vergroot=discussie',
                          f'{base}/voorstel/{proposal.id}', f'/moderator/vraagstuk/{issue.id}/beheer', '/gesprekken',
                          '/forum', f'/forum/{thread.id}', f'/forum/{thread.id}/tak/{reply.id}', '/moderator',
                          '/profile', *event_paths]
    return Response(_j.dumps(_LONG['paths']), mimetype='application/json')


class _Form(dict):
    def getlist(self, key):
        value = self.get(key)
        return value if isinstance(value, list) else ([] if value is None else [value])


app.run(port=port, use_reloader=False, threaded=True)
