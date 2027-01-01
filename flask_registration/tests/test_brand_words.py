"""Step 3b, part A: the words of a brand.

Wikipolitics says "aanbeveling" (recommendation) instead of "voorstel"
(proposal) and "dialoog" (dialogue) instead of "discussie" (discussion), in
its own small catalogue (app/brands/wp/translations/). These tests check the
catalogues of every brand (only existing msgids, the same placeholders, no
empty or fuzzy items), that every shared text with these words has a version
of Wikipolitics, and that no page, mail or notification of Wikipolitics shows
the shared words in nl or en, outside what participants wrote themselves."""
import re
from html.parser import HTMLParser
from pathlib import Path
from types import SimpleNamespace

import pytest

import config
from babel.messages.pofile import read_po
from flask import g

from app import i18n, tenants

ROOT = Path(__file__).resolve().parent.parent
SHARED = ROOT / 'app' / 'translations'
BRANDS = ROOT / 'app' / 'brands'
WP = 'http://wikipolitics.nl'

# The shared words a brand replaces, per language: (brand, language) -> pattern.
WORDS = {
    ('wp', 'nl'): re.compile(r'voorstel|discussie', re.I),
    ('wp', 'en'): re.compile(r'proposal|discussion', re.I),
    # 27 December 2026: Wikipolitics in five languages (Empfehlung, recomendación, recommandation; Dialog,
    # diálogo, dialogue).
    ('wp', 'de'): re.compile(r'vorschl|diskus|diskut', re.I),
    ('wp', 'es'): re.compile(r'propuesta|discusi[oó]n|discut|debat', re.I),
    ('wp', 'fr'): re.compile(r'proposition|discussion|discut|débat', re.I),
    # 30 December 2026: Japanese (提言 for 提案, 対話 for 議論).
    ('wp', 'ja'): re.compile(r'提案|議論'),
    # January 2027: Portuguese (recomendação for proposta, diálogo for discussão).
    ('wp', 'pt'): re.compile(r'propost|discuss|discut|debat', re.I),
    # January 2027: Italian (raccomandazione for proposta, dialogo for discussione).
    ('wp', 'it'): re.compile(r'propost|propor|discuss|discut|dibatt', re.I),
}
LANGUAGES = list(config.ENABLED_LANGUAGES)

# Shared texts with these words that need no version of Wikipolitics: (msgid start, reason).
NOT_FOR_WP = [
    ('The manifesto from March 2026', 'the FAQ theme Manifesto, only for gu (FAQ_THEMES)'),
    ('No membership. No fees.', 'the about page of gu (templates/brands/gu/about.html)'),
    ('Share knowledge, highlight interesting developments', 'the about page of gu'),
    ('The conversation is held with respect', 'the about page of gu'),
    ('At the end of my student years the Wall fell.', 'the founder page of gu'),
    ('Discussions and votes take place online.', 'the manifesto of gu'),
    ('Global Union is the idea and the movement.', 'the FAQ theme of gu (FAQ_THEMES)'),
    ('This is a writing exercise, a first attempt.', 'the manifesto of gu'),
    ('We make suggestions and improve them', 'step 3 on the page About of wp: the Dutch text of Gerhard (30 December 2026)'),
]

PLACEHOLDER = re.compile(r'%\([a-z_]+\)[sd]|%%')


def _catalogue(path):
    with open(path, 'rb') as f:
        return read_po(f)


def _key(message):
    context = message.context.decode() if isinstance(message.context, bytes) else message.context
    return (context, tuple(message.id) if isinstance(message.id, (list, tuple)) else message.id)


def _string(message):
    return tuple(message.string) if isinstance(message.string, (list, tuple)) else message.string


def _brand_catalogues():
    return sorted(BRANDS.glob('*/translations/*/LC_MESSAGES/messages.po'))


def test_there_is_a_catalogue_of_wikipolitics_in_every_language():
    found = {(p.parts[-5], p.parts[-3]) for p in _brand_catalogues()}
    assert {('wp', lang) for lang in LANGUAGES} <= found


@pytest.mark.parametrize('lang', [lang for lang in LANGUAGES if lang not in ('nl', 'en')])
def test_every_text_of_wikipolitics_in_dutch_is_also_in_this_language(lang):
    """Each own text of wp in nl has its own version in every other enabled language: filled in and not fuzzy."""
    dutch = {_key(m) for m in _catalogue(BRANDS / 'wp' / 'translations' / 'nl' / 'LC_MESSAGES' / 'messages.po') if m.id}
    own = {_key(m): m for m in _catalogue(BRANDS / 'wp' / 'translations' / lang / 'LC_MESSAGES' / 'messages.po')
           if m.id}
    assert sorted(dutch - set(own), key=str) == []
    for key in dutch:
        m = own[key]
        strings = m.string if isinstance(m.string, tuple) else (m.string,)
        assert not m.fuzzy and all((s or '').strip() for s in strings), key


@pytest.mark.parametrize('path', _brand_catalogues(), ids=lambda p: f'{p.parts[-5]}-{p.parts[-3]}')
def test_a_brand_catalogue_only_overrides_existing_texts(path):
    lang = path.parts[-3]
    shared = {_key(m): m for m in _catalogue(SHARED / lang / 'LC_MESSAGES' / 'messages.po') if m.id}
    own = [m for m in _catalogue(path) if m.id]
    assert own, path
    problems = []
    for m in own:
        base = shared.get(_key(m))
        if base is None:
            problems.append(f'not in the shared catalogue: {m.context!r} {m.id!r}')
            continue
        if isinstance(m.id, tuple) != isinstance(base.id, tuple) or (isinstance(m.id, tuple) and m.id != base.id):
            problems.append(f'plural differs: {m.id!r}')
        if m.fuzzy:
            problems.append(f'fuzzy: {m.id!r}')
        ids = m.id if isinstance(m.id, tuple) else (m.id,)
        strings = m.string if isinstance(m.string, tuple) else (m.string,)
        for i, text in enumerate(strings):
            if not text:
                problems.append(f'empty: {m.id!r}')
            elif sorted(PLACEHOLDER.findall(text)) != sorted(PLACEHOLDER.findall(ids[min(i, len(ids) - 1)])):
                problems.append(f'placeholders differ: {m.id!r} -> {text!r}')
            if '\u2013' in text or '\u2014' in text:
                problems.append(f'a long or short dash: {text!r}')
    assert not problems, '\n'.join(problems)


@pytest.mark.parametrize('path', _brand_catalogues(), ids=lambda p: f'{p.parts[-5]}-{p.parts[-3]}')
def test_the_compiled_brand_catalogue_is_current(path):
    from babel.messages.mofile import read_mo
    with open(path.with_suffix('.mo'), 'rb') as f:
        compiled = {_key(m): _string(m) for m in read_mo(f) if m.id}
    source = {_key(m): _string(m) for m in _catalogue(path) if m.id}
    assert compiled == source, f'run: pybabel compile -d {path.parents[2].relative_to(ROOT)}'


@pytest.mark.parametrize('lang', LANGUAGES)
def test_every_shared_text_with_the_words_has_a_version_of_wikipolitics(lang):
    """A new shared text that says proposal or discussion needs its own version (CLAUDE.md)."""
    words = WORDS[('wp', lang)]
    own = {_key(m) for m in _catalogue(BRANDS / 'wp' / 'translations' / lang / 'LC_MESSAGES' / 'messages.po')
           if m.id}
    missing = []
    for m in _catalogue(SHARED / lang / 'LC_MESSAGES' / 'messages.po'):
        if not m.id:
            continue
        ids = ' '.join(m.id) if isinstance(m.id, tuple) else m.id
        strings = ' '.join(m.string) if isinstance(m.string, tuple) else m.string
        if not (words.search(strings) or (lang == 'en' and words.search(ids))):
            continue
        if any(ids.startswith(start) for start, _reason in NOT_FOR_WP):
            continue
        if _key(m) not in own:
            missing.append(f'{m.context!r} {ids!r}')
    assert not missing, ('no version of Wikipolitics (app/brands/wp/translations/' + lang + '):\n'
                         + '\n'.join(missing))


# ── What a reader of Wikipolitics sees ──────────────────────────────────────

class _Visible(HTMLParser):
    """The text a reader sees or hears: text nodes, and the attributes that
    carry text (title, aria-label, placeholder, alt, a button value, meta
    content, text in data attributes), and sentences in inline scripts. Not
    addresses, ids or classes: those do not change (step 3b, A6)."""
    TEXT_ATTRS = {'title', 'aria-label', 'placeholder', 'alt', 'content', 'aria-description'}
    CODE = re.compile(r'^[a-z0-9_\-/.:#?=&%{}\[\],"\' ]*$')

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts, self._in = [], []

    def handle_starttag(self, tag, attrs):
        self._in.append(tag)
        kind = dict(attrs).get('type', '')
        for name, value in attrs:
            if not value:
                continue
            if name in self.TEXT_ATTRS or (name == 'value' and tag == 'input' and kind in ('submit', 'button')) \
                    or (name.startswith('data-') and not self.CODE.match(value)):
                if name == 'content' and tag != 'meta':
                    continue
                self.parts.append(value)

    def handle_endtag(self, tag):
        if tag in self._in:
            while self._in and self._in.pop() != tag:
                pass

    def handle_data(self, data):
        if self._in and self._in[-1] == 'style':
            return
        if 'pre' in self._in:   # /ai: a prompt as it is sent; one that only judges keeps the shared words
            return
        if self._in and self._in[-1] == 'script':
            # Only sentences: string literals with a space and a capital or a full stop.
            self.parts += [s for s in re.findall(r'"([^"\\\n]{3,})"|\'([^\'\\\n]{3,})\'', data)
                           for s in s if s and ' ' in s and not self.CODE.match(s)]
            return
        self.parts.append(data)


def visible_text(html):
    parser = _Visible()
    parser.feed(html)
    return ' '.join(' '.join(parser.parts).split())


# The one sentence of Wikipolitics with a shared word, on its page About (30 December 2026).
ALLOWED_SENTENCE = 'We doen voorstellen en verbeteren ze met ieders inbreng.'

# The Spanish video on the home page says "there is soon an argument" (the written-out text of what is
# spoken, 1 January 2027): a quarrel, not the discussion of the platform.
SPOKEN_SENTENCE = 'Pero si hablas de política, enseguida hay discusión.'


def _hits(text, lang, where):
    text = text.replace(SPOKEN_SENTENCE, '')
    if where.endswith(' /about'):
        text = text.replace(ALLOWED_SENTENCE, '', 1)
    words = WORDS[('wp', lang)]
    return [f'{where}: ...{text[max(0, m.start() - 70):m.end() + 70]}...' for m in words.finditer(text)]


def _fresh_g():
    for key in list(vars(g)):
        g.pop(key, None)


@pytest.fixture()
def wp_world(app, wikipolitics, db):
    """In Wikipolitics: a member with an issue, a proposal, a fact, a conversation and an event,
    all with neutral texts of their own (none of them says the shared words)."""
    from app import events, issues
    from app.models import IssueProposal, Notification
    from tests.conftest import remove_users
    from tests.test_events_manage import _FakeForm, _form
    from tests.test_tenant_isolation import _user
    with tenants.activate('wp'):
        user = _user(db)
        user.first_name = 'Ann'
        admin = _user(db, admin=True)
        issue = issues.create({'title': 'Cheaper homes for young people', 'intro': 'An introduction.',
                               'kind': 'online', 'support_threshold': 2}, user, lang='en')
        db.session.flush()
        proposal = IssueProposal(issue_id=issue.id, statement='Build more small homes', created_by_id=user.id,
                                 lang='en')
        db.session.add(proposal)
        values, errors = events.parse_form(_FakeForm(_form(name='Evening in town')))
        assert not errors, errors
        event = events.create(values, user, lang='en')
        for category in ('voorstel', 'gevolgd', 'uitslag', 'reactie', 'event'):
            db.session.add(Notification(user_id=user.id, category=category, issue_id=issue.id, in_app=True,
                                        thread_id=issue.thread_id))
        db.session.commit()
        world = SimpleNamespace(user=user.id, admin=admin.id, issue=issue.id, proposal=proposal.id,
                                thread=issue.thread_id, event=event.code)
    yield world
    with tenants.activate('wp'):
        db.session.rollback()
        remove_users([world.user, world.admin])


def _paths(app, world, admin=False):
    skip = {'static', 'auth.auth_google', 'auth.auth_google_callback', 'auth.logout', 'intern.tick'}
    paths = set()
    for rule in app.url_map.iter_rules():
        if 'GET' in rule.methods and not rule.arguments and rule.endpoint not in skip \
                and not rule.endpoint.startswith('test_') \
                and (admin or not rule.endpoint.startswith(('admin.', 'moderator.'))):
            paths.add(rule.rule)
    i, p, e = world.issue, world.proposal, world.event
    paths |= {f'/vraagstuk/{i}', f'/vraagstuk/{i}?vergroot=voorstellen', f'/vraagstuk/{i}?vergroot=feiten',
              f'/vraagstuk/{i}?vergroot=discussie', f'/vraagstuk/{i}/voorstel/{p}', f'/vraagstuk/{i}/voorstellen',
              f'/vraagstuk/{i}/voorstellen/nieuw', f'/vraagstuk/{i}/feiten', f'/forum/{world.thread}', f'/{e}',
              f'/events/{e}/beheer', f'/events/{e}/instellingen', f'/events/{e}/verwijderen',
              f'/events/{e}/volgende-fase', f'/events/{e}/niet-meer-meedoen', f'/events/{e}/nieuwe-link',
              f'/gesprekken/nieuw?event={e}', f'/vraagstuk/{i}/voorstel/{p}/verwijderen'}
    if admin:
        paths |= {f'/moderator/vraagstuk/{i}/beheer', f'/vraagstuk/{i}/verwijderen',
                  f'/moderator/gebruiker/{world.user}', f'/vraagstuk/{i}/samenvattend-voorstel'}
    return sorted(paths)


def _login(app, user_id, lang):
    client = app.test_client()
    with client.session_transaction(base_url=WP, environ_overrides={tenants.ENVIRON_KEY: 'wp'}) as s:
        s['lang'] = lang
        if user_id:
            s['_user_id'] = str(user_id)
            s['_fresh'] = True
    return client


@pytest.mark.parametrize('lang', LANGUAGES)
def test_no_page_of_wikipolitics_says_proposal_or_discussion(app, wp_world, lang):
    found, checked = [], 0
    for who, user_id in (('visitor', None), ('member', wp_world.user), ('admin', wp_world.admin)):
        client = _login(app, user_id, lang)
        for path in _paths(app, wp_world, admin=who == 'admin'):
            _fresh_g()
            response = client.get(path, base_url=WP)
            if response.status_code != 200 or 'html' not in response.content_type:
                continue
            checked += 1
            found += _hits(visible_text(response.get_data(as_text=True)), lang, f'{who} {path}')
    assert checked > 80, checked
    assert not found, '\n'.join(found[:60])


@pytest.fixture()
def sent(monkeypatch):
    import resend
    mails = []
    monkeypatch.setenv('RESEND_API_KEY', 'test-key')
    monkeypatch.setattr(resend.Emails, 'send', staticmethod(lambda params: mails.append(params) or {'id': 'x'}))
    return mails


@pytest.mark.parametrize('lang', LANGUAGES)
def test_no_mail_or_notification_of_wikipolitics_says_proposal_or_discussion(app, wp_world, sent, db, lang):
    from flask import render_template
    from app import digest, mail, notifications
    from app.models import Notification, User
    from app.routes.auth import _send_reset_email
    from app.utils import _send_verify_email
    found = []
    with tenants.activate('wp'), app.test_request_context('/', base_url=WP,
                                                          environ_overrides={tenants.ENVIRON_KEY: 'wp'}):
        user = db.session.get(User, wp_world.user)
        _send_verify_email(user, lang)
        _send_reset_email(user, 'https://wikipolitics.nl/reset', lang)
        items = digest.build(user) or []
        subject, html = digest._email(items, lang)
        mail.send_email('a@example.org', subject, mail.with_home_footer(html, lang))
        for n in Notification.query.filter_by(user_id=user.id).all():
            text, _url = notifications.notification_line(n, lang)
            found += _hits(text, lang, f'notification {n.category}')
            with i18n.force(lang):
                html = render_template('email/notification.html', lang=lang, text=text, url='https://x',
                                       note=None, system=False, settings_url='https://x/settings')
            found += _hits(visible_text(html), lang, f'notification mail {n.category}')
        with i18n.force(lang):
            for key, line in notifications._LINES.items():
                found += _hits(str(line), lang, f'notification line {key}')
            for _key, _section, label, sub, _senior in notifications.CATEGORIES:
                found += _hits(str(label), lang, f'notification setting {_key}')
    client = _login(app, wp_world.user, lang)
    for path, data in (('/uitnodiging', {'invite_email': 'friend@example.org', 'invite_message': 'Come',
                                         'lang': lang}),
                       ('/feedback', {'feedback_message': 'Fine'})):
        _fresh_g()
        assert client.post(path, base_url=WP, data=data).status_code in (302, 303), path
    assert len(sent) >= 5, [m['subject'] for m in sent]
    for m in sent:
        found += _hits(f"{m['subject']} {visible_text(m['html'])}", lang, f"mail {m['subject']}")
    assert not found, '\n'.join(found[:60])


def test_phases_and_columns_of_wikipolitics(app, wikipolitics):
    """The names Gerhard chose (25 and 26 December 2026)."""
    from flask_babel import gettext
    from app import issue_lifecycle
    with app.app_context(), tenants.activate('wp'):
        _fresh_g()
        with i18n.force('nl'):
            assert [str(issue_lifecycle.PHASE_LABELS[p]) for p in issue_lifecycle.PHASE_LABELS] == [
                'Aanbevelingen maken', 'Aanbevelingen aanpassen', 'Stemmen', 'Samenvattende aanbeveling',
                'Eindstemming', 'Vervolg']
            assert (gettext('Facts and background'), gettext('Discussion'), gettext('Proposals')) == (
                'Feiten en achtergrond', 'Dialoog', 'Aanbevelingen')
        _fresh_g()
        with i18n.force('en'):
            assert [str(issue_lifecycle.PHASE_LABELS[p]) for p in issue_lifecycle.PHASE_LABELS] == [
                'Making recommendations', 'Adjusting the recommendations', 'Voting', 'Summary recommendation',
                'Final vote', 'Follow-up']
    with app.app_context(), tenants.activate('gu'):
        _fresh_g()
        with i18n.force('nl'):
            assert str(issue_lifecycle.PHASE_LABELS['feiten']) == 'Voorstellen maken'


def test_a_prompt_whose_outcome_a_participant_reads_has_the_words_of_the_brand(app, wikipolitics):
    from app import background_figures, quality
    with app.app_context():
        for slug, word in (('gu', 'proposal'), ('wp', 'recommendation')):
            with tenants.activate(slug):
                _fresh_g()
                selection = tenants.named(background_figures._SELECTION_SYSTEM)
                judge = tenants.named(quality._ITEM_ON_TOPIC['proposal'])
                assert f'which {word} is better' in selection and f'a {word} answers' in judge, slug
                assert '{proposal' not in selection
                # The keys of the answer stay: the code reads them.
                assert '"proposal_ids"' in selection and '[proposal ids]' in selection


def test_wikipolitics_speaks_the_languages_of_the_platform(app, wikipolitics):
    """The language choice in the header and the footer, /lang/<code> with its cookie and the
    language of the browser: in Wikipolitics the enabled languages of config.py, as in gu."""
    env = {tenants.ENVIRON_KEY: 'wp'}
    with tenants.activate('wp'):
        assert [language['code'] for language in i18n.enabled_languages()] == LANGUAGES
    client = app.test_client()
    page = client.get('/', base_url=WP, environ_overrides=env).get_data(as_text=True)
    footer = page[page.index('wp-footer__lang'):]
    for code in LANGUAGES:
        assert f'hreflang="{code}">{code.upper()}</a>' in page
        assert f'hreflang="{code}">{code.upper()}</a>' in footer
    for code in [lang for lang in LANGUAGES if lang not in ('nl', 'en')]:
        client = app.test_client()
        response = client.get(f'/lang/{code}', base_url=WP, environ_overrides=env)
        assert response.status_code in (302, 303)
        assert f'lang={code}' in response.headers.get('Set-Cookie', '')
        page = client.get('/', base_url=WP, environ_overrides=env).get_data(as_text=True)
        assert f'<html lang="{code}"' in page
        assert 'class="is-active" aria-current="true" lang="%s"' % code in page
        browser = app.test_client().get('/', base_url=WP, environ_overrides=env,
                                        headers={'Accept-Language': f'{code},en;q=0.5'})
        assert f'<html lang="{code}"' in browser.get_data(as_text=True)
