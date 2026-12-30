"""
Step 1r2: points from the live test of 1q2 and 1r (9 December 2026).

1: one form for the messages at the top: the promotion is a gu-alert in the
   column of the small messages, closed with the X, also without JavaScript.
2: no exclamation mark in the interface texts (house style), guarded here.
3: the flag next to Follow centred on the height of the button.
4: the name of a phase breaks only between words.
5: no "Take part" for a visitor once the event is over.
6: visible labels (Search, Your contribution, Your reply, Country).

Shared conftest app (CSRF off); every test makes its own data with unique
texts. make_user removes the users with their issues and events.
"""
import html
import os
import re
from datetime import datetime, timedelta

import pytest
from babel.messages.pofile import read_po

import config
from app import db as _db
from app.models import EventDay, QualityPromotion
from tests.test_delete_issue import _clean_session  # noqa: F401  (autouse fixture)
from tests.test_events_manage import _event, _issue_in, _uid
from tests.test_issue_polish import _client, _req, make_user  # noqa: F401  (fixture)

ROOT = os.path.join(os.path.dirname(__file__), '..', 'app')
LANGS = config.ENABLED_LANGUAGES
# Texts that may keep an exclamation mark, with the reason.
EXCLAMATION_ALLOWED = {
    # The personal story of the initiator on /initiatiefnemer ("Goosebumps!"): his own words, not interface.
    'At the end of my student years the Wall fell.',
}


@pytest.fixture
def on(app, monkeypatch):
    monkeypatch.setitem(app.config, 'EVENTS', True)


def _get(client, path):
    resp = _req(client, 'GET', path)
    return resp.status_code, html.unescape(resp.get_data(as_text=True))


def _flashes(page):
    if '<div class="gu-flashes">' not in page:
        return ''
    return page.split('<div class="gu-flashes">')[1].split('<div class="gu-container')[0]


# ── 1. The promotion in the form of the small messages ───────────────────

def test_the_promotion_is_a_message_with_the_x_and_works_without_javascript(app, make_user):
    user = make_user()
    _db.session.add(QualityPromotion(user_id=user.id, level='voter'))
    _db.session.commit()
    try:
        client = _client(app, user)
        page = _get(client, '/forum')[1]
        top = _flashes(page)
        box = re.search(r'<div class="gu-alert gu-alert--success gu-flash gu-promotion-banner" role="status">(.*?)</form>',
                        top, re.S)
        assert box, top[:500]
        assert 'Gefeliciteerd. Op basis van je kwaliteitsbijdragen heb je nu de status' in box.group(1)
        # The X is the submit button of the form (no JavaScript needed), with the same name as the X of a message.
        assert 'action="/profiel/promotie-gezien"' in box.group(1)
        assert re.search(r'<button type="submit" class="gu-flash__close" aria-label="Sluiten">', box.group(1))
        assert 'data-delay' not in box.group(0) and '>Sluiten</button>' not in page
        resp = _req(client, 'POST', '/profiel/promotie-gezien', data={'next': '/forum'})
        assert resp.status_code == 302 and resp.headers['Location'].endswith('/forum')
        assert 'gu-promotion-banner' not in _get(client, '/forum')[1]
    finally:
        QualityPromotion.query.filter_by(user_id=user.id).delete()
        _db.session.commit()


def test_the_other_messages_at_the_top_have_the_same_form(app, make_user):
    user = make_user()
    user.verified = False
    _db.session.commit()
    page = _get(_client(app, user), '/forum')[1]
    top = _flashes(page)
    assert 'class="gu-alert gu-alert--warn gu-flash gu-verify-banner"' in top
    assert 'class="gu-flash__form" method="POST" action="/' in top and 'gu-btn gu-btn--ghost gu-btn--sm' in top
    for name in ('gu-verify-banner', 'gu-suspended-banner', 'gu-promotion-banner'):
        with open(os.path.join(ROOT, 'static', 'css', 'kit.css'), encoding='utf-8') as f:
            assert f'.{name}' not in f.read(), name   # no form of its own any more
    # The flash script leaves a box without a close button of type button alone.
    with open(os.path.join(ROOT, 'templates', '_flash_script.html'), encoding='utf-8') as f:
        assert "button.gu-flash__close[type=button]" in f.read()


# ── 2. No exclamation mark ───────────────────────────────────────────────

def test_no_exclamation_mark_in_the_catalogs():
    found = []
    for lang in LANGS:
        with open(os.path.join(ROOT, 'translations', lang, 'LC_MESSAGES', 'messages.po'), 'rb') as f:
            catalog = read_po(f)
        for message in catalog:
            if not message.id:
                continue
            ids = message.id if isinstance(message.id, tuple) else (message.id,)
            if any(i.startswith(tuple(EXCLAMATION_ALLOWED)) for i in ids):
                continue
            strings = message.string if isinstance(message.string, tuple) else (message.string,)
            for text in ids + strings:
                if any(mark in (text or '') for mark in ('!', '¡', '！')):
                    found.append((lang, ids[0][:60], text[:80]))
    assert found == []


def test_no_exclamation_mark_after_the_name_on_the_welcome_page():
    with open(os.path.join(ROOT, 'templates', 'success.html'), encoding='utf-8') as f:
        assert '{{ name }}!' not in f.read()


# ── 3 and 4. The flag next to Follow, the name of a phase ─────────────────

def _kit():
    with open(os.path.join(ROOT, 'static', 'css', 'kit.css'), encoding='utf-8') as f:
        return f.read()


def test_the_actions_of_the_cockpit_are_centred():
    rule = re.search(r'\n\.gu-cockpit__actions \{([^}]*)\}', _kit()).group(1)
    assert 'align-items: center' in rule
    assert re.search(r'\n\.gu-cockpit__followform \{ margin: 0; \}', _kit())


def test_the_name_of_a_phase_breaks_only_between_words():
    kit = _kit()
    rule = re.search(r'\n\.gu-proposal-steps__title \{ overflow-wrap[^}]*\}', kit).group(0)
    assert 'hyphens: manual' in rule and '-webkit-hyphens: manual' in rule and 'overflow-wrap: normal' in rule
    for m in re.finditer(r'([^{}\n]*proposal-steps__title[^{}]*)\{([^}]*)\}', kit):
        assert 'hyphens: auto' not in m.group(2) and 'anywhere' not in m.group(2), m.group(0)


# ── 5. No "Take part" after the event ────────────────────────────────────

def _days(event, start):
    for day in EventDay.query.filter_by(event_id=event.id).all():
        _db.session.delete(day)
    _db.session.flush()
    _db.session.add(EventDay(event_id=event.id, starts_at=start, ends_at=start + timedelta(hours=3)))
    _db.session.commit()


def test_no_take_part_after_the_event(app, make_user, on):
    organiser = make_user(organise=True)
    event = _event(organiser)
    _issue_in(event, organiser, f'Vraag {_uid()}')
    _days(event, datetime.utcnow() + timedelta(days=2))
    page = _get(_client(app), f'/{event.code}')[1]
    assert 'id="joinTitle"' in page and 'Account aanmaken' in page
    _days(event, datetime.utcnow() - timedelta(hours=1))
    assert 'id="joinTitle"' in _get(_client(app), f'/{event.code}')[1]   # running: still
    _days(event, datetime.utcnow() - timedelta(days=1))
    page = _get(_client(app), f'/{event.code}')[1]
    assert 'id="joinTitle"' not in page and 'Account aanmaken' not in page.split('<main')[1].split('</main>')[0]


# ── 6. Visible labels ────────────────────────────────────────────────────

def test_the_search_field_in_moderator_has_a_visible_label(app, make_user):
    page = _get(_client(app, make_user('moderator')), '/moderator')[1]
    assert '<label class="gu-mod-bin__searchlabel" for="modSearch">Zoeken</label>' in page
    assert 'id="modSearch" name="zoek"' in page


def test_the_contribution_and_reply_fields_have_a_visible_label(app, make_user, on):
    organiser, member = make_user(organise=True), make_user()
    event = _event(organiser)
    issue = _issue_in(event, organiser, f'Vraag {_uid()}')
    _days(event, datetime.utcnow() - timedelta(hours=1))
    from tests.test_step_1q import _join, _post
    _join(app, member, event)
    post = _post(issue, organiser, f'Bijdrage {_uid()}')
    page = _get(_client(app, member), f'/vraagstuk/{issue.id}')[1]
    assert '<label class="gu-composer__label" for="composerBody">Je bijdrage</label>' in page
    assert f'<label class="gu-composer__label" for="reply-body-{post.id}">Je reactie</label>' in page
    composer = page.split('id="composerBody"')[1].split('</textarea>')[0]
    assert 'aria-label' not in composer


def test_the_country_field_is_labelled_country(app, make_user, monkeypatch):
    monkeypatch.setitem(app.config, 'PARTICIPANT_PROFILE', True)
    page = _get(_client(app, make_user()), '/profile')[1]
    assert re.search(r'<label class="gu-pp__label" for="pp-country">Land</label>', page)
    assert 'In welk land woon je?' not in page
