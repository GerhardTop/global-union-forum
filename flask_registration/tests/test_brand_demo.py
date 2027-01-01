"""The demo of Wikipolitics (app/brand_demo.py, app/brands/wp/demo.json): step 4,
part F, and version 2 of 29 December 2026 (docs/demo-wikipolitics-v2.md).

Migrating the database of a brand with a demo file makes the content once
(the test database of wp is migrated when it is made, so the demo is there);
a deleted demo issue does not come back, and the marker of the first version
does not make anything again. Every text is in every enabled language, the
original in the language of the account that wrote it; no AI is called. The
accounts of the demo show their country, cannot log in, get no mail, do not
count in the monthly figures, cannot moderate and cannot vote. The demo of an
earlier version goes, unless a real account took part in it.
"""
import logging
import os
import re
from datetime import datetime, timedelta

import pytest

import config
from app import brand_demo, content_i18n, db as _db, issue_proposals as ip, tenants
from app.models import AppSetting, Issue, Post, User
from app.sources import countries
from tests.test_themes import _client, _get

DEMO = brand_demo.load('wp')
LANGUAGES = tuple(config.ENABLED_LANGUAGES)
CLOSING = {
    'nl': 'Dit is een voorbeeld: de bijdragen zijn verzonnen, de feiten hebben een bron.',
    'en': 'This is an example: the contributions are made up, the facts have a source.',
    'de': 'Dies ist ein Beispiel: Die Beiträge sind erfunden, die Fakten haben eine Quelle.',
    'es': 'Esto es un ejemplo: las aportaciones son inventadas, los hechos tienen una fuente.',
    'fr': 'Ceci est un exemple\u00a0: les contributions sont inventées, les faits ont une source.',
    'ja': 'これは例です。投稿は架空のもので、事実には出典があります。',
    'pt': 'Isto é um exemplo: as contribuições são inventadas, os factos têm uma fonte.',
    'it': 'Questo è un esempio: i contributi sono inventati, i fatti hanno una fonte.',
}


def _source_title(item):
    return item['titel'][DEMO['gebruikers'][item['door']]['taal']]


TITLES = [_source_title(item) for item in DEMO['vraagstukken']]


def _demo_issues():
    return Issue.query.filter(Issue.title.in_(TITLES)).order_by(Issue.id).all()


def _texts(item):
    """Every text of an issue of the file, with its author: [(where, author, {lang: text})]."""
    found = [(f'{k}', item['door'], item[k]) for k in brand_demo.ISSUE_TEXTS]
    for n, fact in enumerate(item['feiten']):
        found += [(f'fact {n} {k}', fact['door'], fact[k]) for k in brand_demo.FACT_TEXTS]
    for n, opening in enumerate(item['dialoog']):
        found.append((f'dialogue {n}', opening['door'], opening['tekst']))
        found += [(f'dialogue {n}.{m}', a['door'], a['tekst']) for m, a in enumerate(opening['antwoorden'])]
    for n, rec in enumerate(item['aanbevelingen']):
        found += [(f'recommendation {n} {k}', rec['door'], rec[k]) for k in brand_demo.RECOMMENDATION_TEXTS]
    return found


# ── the file ──────────────────────────────────────────────────────────────

def test_only_a_brand_with_a_file_has_a_demo(app):
    assert brand_demo.has_demo('wp') and not brand_demo.has_demo('gu')
    assert not os.path.exists(os.path.join(os.path.dirname(brand_demo.__file__), 'brands', 'wp', 'demo.en.json'))


def test_the_file_has_eight_issues_and_accounts_with_a_country_and_a_language(app):
    with app.test_request_context():
        assert len(DEMO['vraagstukken']) == 8
        known = set(countries.all_codes())
        for name, info in DEMO['gebruikers'].items():
            assert re.fullmatch(r'[a-z][a-z0-9_]+', name), name
            assert info['taal'] in LANGUAGES, name
            assert info['land'] in known, name
        used = set()
        for item in DEMO['vraagstukken']:
            assert item['fase'] in brand_demo.PHASE_ORDER
            used |= {item['door']} | {who for _, who, _ in _texts(item)}
            used |= {s for rec in item['aanbevelingen'] for s in rec['steun']}
            for rec in item['aanbevelingen']:
                assert rec['door'] not in rec['steun'] and len(set(rec['steun'])) == len(rec['steun'])
            for fact in item['feiten']:
                assert fact['bron'].strip() and fact['link'].startswith('https://')
                assert fact['richting'] in ('voor', 'tegen', 'neutraal')
        assert used == set(DEMO['gebruikers'])


def test_every_text_of_the_file_is_in_every_enabled_language(app):
    for item in DEMO['vraagstukken']:
        for lang in LANGUAGES:
            assert item['titel'][lang].endswith(' (demo)'), (item['titel']['nl'], lang)
            assert item['inleiding'][lang].endswith(CLOSING[lang]), (item['titel']['nl'], lang)
        for where, _who, texts in _texts(item):
            assert set(texts) >= set(LANGUAGES), (item['titel']['nl'], where)
            for lang, text in texts.items():
                assert text.strip() == text and text, (item['titel']['nl'], where, lang)
                assert '\u2013' not in text and '\u2014' not in text, (where, lang, text)
                assert '!' not in text and '！' not in text, (where, lang, text)
                if lang == 'fr':
                    assert not re.search(r'\S[?!:;]', text.replace('://', '')), (where, text)
            # The other languages differ from the original (a translation was written).
            assert len({texts[lang] for lang in LANGUAGES}) >= 3, (item['titel']['nl'], where)


def test_the_themes_and_areas_of_the_file_are_those_of_wikipolitics(app, wikipolitics):
    with tenants.activate('wp'):
        from app import areas, themes
        for item in DEMO['vraagstukken']:
            assert item['thema'] in themes.codes()
            assert item['gebied']['area_scope'] in areas.scopes()


# ── made once, in every enabled language ─────────────────────────────────────

def test_migrating_wp_made_the_eight_issues_once(app, wikipolitics):
    with tenants.activate('wp'):
        issues = _demo_issues()
        assert [i.title for i in issues] == TITLES
        assert _db.session.get(AppSetting, brand_demo.MARKER) is not None
        assert brand_demo.seed_once() == 0          # once
        assert len(_demo_issues()) == 8
        for item, issue in zip(DEMO['vraagstukken'], issues):
            assert issue.phase == item['fase'] and issue.theme == item['thema']
            assert issue.created_by.username == item['door']
            assert issue.lang == DEMO['gebruikers'][item['door']]['taal']
            assert len(issue.issue_proposals) == len(item['aanbevelingen'])
            supports = sorted(len(p.supports) for p in issue.issue_proposals)
            assert supports == sorted(len(r['steun']) for r in item['aanbevelingen'])
            facts = [p for p in issue.thread.posts if p.kind == 'feit']
            assert len(facts) == len(item['feiten']) and all(p.is_demo for p in issue.thread.posts)
            area = item['gebied']
            assert issue.area_scope == area['area_scope']
            if 'area_district' in area:
                assert issue.area_district.name == area['area_district']
            for post in issue.thread.posts:   # the original in the language of its author
                assert post.source_lang == DEMO['gebruikers'][post.author_username]['taal']
            for proposal in issue.issue_proposals:
                assert proposal.lang == DEMO['gebruikers'][proposal.created_by.username]['taal']
    with tenants.activate('gu'):
        assert Issue.query.filter(Issue.title.in_(TITLES)).count() == 0


def test_every_text_is_stored_in_every_enabled_language(app, wikipolitics):
    with tenants.activate('wp'):
        for item, issue in zip(DEMO['vraagstukken'], _demo_issues()):
            posts = issue.thread.posts
            facts = sorted((p for p in posts if p.kind == 'feit'), key=lambda p: p.id)
            rest = sorted((p for p in posts if p.kind != 'feit' and not p.is_op), key=lambda p: p.id)
            opening = [p for p in posts if p.is_op][0]
            dialogue = [t for d in item['dialoog'] for t in [d['tekst']] + [a['tekst'] for a in d['antwoorden']]]
            proposals = sorted(issue.issue_proposals, key=lambda p: p.id)
            assert len(rest) == len(dialogue)
            for lang in LANGUAGES:
                assert content_i18n.text_for(issue, 'title', lang) == item['titel'][lang]
                assert content_i18n.text_for(issue, 'intro', lang) == item['inleiding'][lang]
                assert content_i18n.text_for(issue.thread, 'title_prefix', lang) == item['titel'][lang]
                assert content_i18n.text_for(opening, 'body', lang) == item['inleiding'][lang]
                for post, fact in zip(facts, item['feiten']):
                    assert content_i18n.text_for(post, 'fact_title', lang) == fact['titel'][lang]
                    assert content_i18n.text_for(post, 'body', lang) == fact['tekst'][lang]
                for post, text in zip(rest, dialogue):
                    assert content_i18n.text_for(post, 'body', lang) == text[lang]
                for proposal, rec in zip(proposals, item['aanbevelingen']):
                    assert content_i18n.text_for(proposal, 'statement', lang) == rec['stelling'][lang]
                    assert content_i18n.text_for(proposal, 'explanation', lang) == rec['toelichting'][lang]
                    version = proposal.versions[0] if hasattr(proposal, 'versions') else None
                    if version is not None:
                        assert content_i18n.text_for(version, 'statement', lang) == rec['stelling'][lang]


@pytest.mark.parametrize('lang', ['de', 'fr'])
def test_the_page_shows_the_handwritten_text_without_a_pending_translation(app, wikipolitics, lang):
    with tenants.activate('wp'):
        issue_id = _demo_issues()[0].id
    page = _get(_client(app, lang=lang), f'/vraagstuk/{issue_id}')
    item = DEMO['vraagstukken'][0]
    assert item['titel'][lang] in page and item['feiten'][0]['titel'][lang] in page
    assert 'Translation pending' not in page and 'Vertaling volgt' not in page


def test_the_accounts_show_their_country(app, wikipolitics):
    with tenants.activate('wp'):
        for user in User.query.filter(User.username.in_(list(DEMO['gebruikers']))).all():
            info = DEMO['gebruikers'][user.username]
            assert (user.country, user.lang, user.show_country) == (info['land'], info['taal'], True)
        issue = next(i for i, item in zip(_demo_issues(), DEMO['vraagstukken'])
                     if DEMO['gebruikers'][item['door']]['land'] != 'NL')
        issue_id, country = issue.id, issue.created_by.country
    page = _get(_client(app, lang='nl'), f'/vraagstuk/{issue_id}')
    assert f'>{country}</abbr>' in page


def test_the_current_phase_lasts_three_weeks_from_the_start(app, wikipolitics):
    with tenants.activate('wp'):
        for issue in _demo_issues():
            assert issue.phase_deadline - issue.phase_started_at == timedelta(days=brand_demo.TEST_DAYS)
            assert issue.phase_deadline > datetime.utcnow() + timedelta(days=brand_demo.TEST_DAYS - 2)
            assert issue.plan()[issue.phase] == (issue.phase_started_at, issue.phase_deadline)


def test_a_deleted_demo_issue_does_not_come_back_and_the_old_marker_makes_nothing(app, wikipolitics):
    from app import issues
    with tenants.activate('wp'):
        issue = _demo_issues()[-1]
        title = issue.title
        old = _db.session.get(AppSetting, brand_demo.OLD_MARKERS[0])
        if old is None:
            _db.session.add(AppSetting(key=brand_demo.OLD_MARKERS[0], value=1, updated_at=datetime.utcnow()))
            _db.session.commit()
        try:
            issues.purge(issue)
            assert brand_demo.seed_once() == 0
            assert Issue.query.filter_by(title=title).count() == 0
            assert len(_demo_issues()) == 7
        finally:
            # Put it back for the other tests: make only that issue again, with the accounts of the file.
            data = brand_demo.load('wp')
            now = datetime.utcnow()
            people = {n: brand_demo._account(n, info, now) for n, info in data['gebruikers'].items()}
            brand_demo._issue(data['vraagstukken'][-1], people, now)
            if old is None:
                _db.session.delete(_db.session.get(AppSetting, brand_demo.OLD_MARKERS[0]))
            _db.session.commit()
        assert len(_demo_issues()) == 8


# ── no AI, and the old demo goes (in the separate database of test2) ──────

@pytest.fixture()
def demo_on_test2(app, two_brands, monkeypatch):
    """The demo file of wp, made in the empty database of test2, with the AI
    and every background thread forbidden; cleaned up afterwards."""
    from app import content_jobs, quality

    def forbidden(*args, **kwargs):
        raise AssertionError('no AI or background work while the demo is made')

    wp_folder = brand_demo._folder('wp')
    monkeypatch.setattr(brand_demo, '_folder', lambda slug=None: wp_folder)
    monkeypatch.setattr(quality, '_client', forbidden)
    monkeypatch.setattr(content_jobs, 'schedule', forbidden)
    monkeypatch.setattr(tenants, 'spawn', forbidden)
    with tenants.activate('test2'):
        assert brand_demo.seed_once() == 8
        yield
        _db.session.rollback()
        brand_demo.remove_old(keep_accounts=())
        marker = _db.session.get(AppSetting, brand_demo.MARKER)
        if marker is not None:
            _db.session.delete(marker)
        _db.session.commit()
        assert User.query.filter(User.email.like('%@' + brand_demo.DEMO_DOMAIN)).count() == 0


def test_the_demo_is_made_without_ai(app, demo_on_test2):
    assert Issue.query.filter(Issue.title.in_(TITLES)).count() == 8
    assert brand_demo.seed_once() == 0


def test_the_old_demo_goes_unless_a_real_account_took_part(app, demo_on_test2, caplog):
    from app.models import IssueProposalSupport
    from tests.test_tenant_isolation import _user
    issues = Issue.query.filter(Issue.title.in_(TITLES)).order_by(Issue.id).all()
    talked, supported = issues[0], next(i for i in issues if i.issue_proposals)
    if supported.id == talked.id:
        supported = next(i for i in issues[1:] if i.issue_proposals)
    real = _user(_db)
    _db.session.add(Post(thread_id=talked.thread_id, user_id=real.id, author_name=real.username,
                         author_username=real.username, author_role='member', body='Echt.', source_lang='nl'))
    _db.session.add(IssueProposalSupport(proposal_id=supported.issue_proposals[0].id, user_id=real.id))
    # An old demo account of an earlier version, with nothing left.
    gone = User(username='oud_demo_account', email='oud_demo_account@' + brand_demo.DEMO_DOMAIN,
                password_hash='x', verified=True)
    _db.session.add(gone)
    _db.session.commit()
    kept_titles = {talked.title, supported.title}
    with caplog.at_level(logging.INFO, logger='app.brand_demo'):
        removed, kept = brand_demo.remove_old(keep_accounts=set(DEMO['gebruikers']))
    assert {t for t, _ in kept} == kept_titles and len(removed) == 6
    assert dict(kept)[talked.title] == ['1 posts'] and dict(kept)[supported.title] == ['1 supports']
    assert Issue.query.filter(Issue.title.in_(TITLES)).count() == 2
    assert User.query.filter_by(username='oud_demo_account').count() == 0
    log = caplog.text
    assert 'kept: real accounts took part (1 posts)' in log and 'old demo account oud_demo_account removed' in log
    # Clean up what the real account made; the fixture removes the rest.
    from tests.conftest import remove_users
    for issue in Issue.query.filter(Issue.title.in_(TITLES)).all():
        from app import issues as _issues
        _issues.purge(issue)
    remove_users([real.id])


# ── what demo accounts cannot do ──────────────────────────────────────────

def test_the_accounts_of_the_demo(app, wikipolitics, monkeypatch):
    from app import mail, metrics
    with tenants.activate('wp'):
        accounts = User.query.filter(User.username.in_(list(DEMO['gebruikers']))).all()
        assert sorted(u.username for u in accounts) == sorted(DEMO['gebruikers'])
        assert all(brand_demo.is_demo_account(u) and u.email.endswith('@demo.invalid') for u in accounts)
        assert not any(u.digest_email or u.can_moderate() for u in accounts)
        sent = []
        monkeypatch.setenv('RESEND_API_KEY', 'test')
        monkeypatch.setattr(mail._resend.Emails, 'send', lambda message: sent.append(message))
        assert mail.send_email(accounts[0].email, 'Test', '<p>x</p>') is False and sent == []
        with pytest.raises(ValueError):
            accounts[0].set_role('moderator')
        _db.session.rollback()
        assert {u.id for u in accounts} <= metrics._excluded_user_ids()
        voting = next(i for i in _demo_issues() if i.phase == 'stemmen')
        proposal = voting.issue_proposals[0]
        accounts[0].is_authenticated  # noqa: B018  (a User is signed in for can_vote)
        assert not ip.can_vote(proposal, accounts[0])


def test_a_visitor_sees_the_demo(app, wikipolitics):
    page = _get(_client(app), '/gesprekken')
    for item in DEMO['vraagstukken']:
        assert item['titel']['nl'] in page


# ── a language switched on later (30 December 2026) ──────────────────────

def test_a_language_switched_on_later_gets_its_texts(app, demo_on_test2, monkeypatch):
    """The demo was made before Japanese was on: at the next migration every text of
    the file gets its Japanese, once; a machine translation gives way, an edited text
    keeps what it has, and nothing is made or removed."""
    item = DEMO['vraagstukken'][0]
    issues = Issue.query.filter(Issue.title.in_(TITLES)).order_by(Issue.id).all()
    first = issues[0]
    # Without Japanese, as before 30 December 2026.
    for obj, field in ((first, 'title'), (first, 'intro')):
        from app.models import ContentTranslation
        ContentTranslation.query.filter_by(object_type=content_i18n.object_type(obj), object_id=obj.id,
                                           field=field, lang='ja').delete()
    content_i18n.set_translation(first, 'intro', 'ja', 'machine', is_machine=True)
    # An edited issue (a moderator changed the title) keeps what it has.
    edited = issues[1]
    edited.title = edited.title + ' (edited)'
    _db.session.commit()
    content_i18n.clear_cache()
    count = len(issues)
    monkeypatch.setattr(config, 'ENABLED_LANGUAGES', list(dict.fromkeys(config.ENABLED_LANGUAGES + ['ja'])))
    assert brand_demo.add_languages() > 0
    content_i18n.clear_cache()
    assert content_i18n.view(first, 'title', 'ja') == (item['titel']['ja'], first.title, first.lang, 'handwritten')
    assert content_i18n.view(first, 'intro', 'ja').kind == 'handwritten'
    assert content_i18n.text_for(first, 'intro', 'ja') == item['inleiding']['ja']
    assert content_i18n.text_for(first.thread, 'title_prefix', 'ja') == item['titel']['ja']
    opening = [p for p in first.thread.posts if p.is_op][0]
    assert content_i18n.text_for(opening, 'body', 'ja') == item['inleiding']['ja']
    fact = sorted((p for p in first.thread.posts if p.kind == 'feit'), key=lambda p: p.id)[0]
    assert content_i18n.text_for(fact, 'fact_title', 'ja') == item['feiten'][0]['titel']['ja']
    proposal = sorted(first.issue_proposals, key=lambda p: p.id)[0]
    assert content_i18n.text_for(proposal, 'statement', 'ja') == item['aanbevelingen'][0]['stelling']['ja']
    assert content_i18n.view(edited, 'title', 'ja').kind == 'pending'
    # Once: nothing more to add, nothing made or removed.
    assert brand_demo.add_languages() == 0
    assert Issue.query.filter(Issue.id.in_([i.id for i in issues])).count() == count
