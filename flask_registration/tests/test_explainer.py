"""
Step 1u: the explainer video (docs/uitlegvideo.md, docs/design/uitlegvideo.html).

The switch EXPLAINER_VIDEO off: nothing on the home page or an issue. On, in
Dutch: the card under the title of the home page (start 0), the link at the
phase bar of an issue and a proposal (start at join_at), and exactly one
window, without autoplay, preload none, Dutch subtitles by default and the
transcript. In a language without a video: nothing. The mp4 answers a
range request (206), which iPhones need.
"""
import json
import os
import re

import pytest

from app import explainer
from tests.test_background_figures import _issue, _proposal, made  # noqa: F401  (fixture)
from tests.test_forum_conduct import make_thread, make_user  # noqa: F401  (fixtures)
from tests.test_forum_facts import proposal_thread  # noqa: F401  (fixture)
from tests.test_forum_nested import _login, _req
from tests.test_step_1t_d import people  # noqa: F401  (fixture)

FOLDER = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'app', 'static', 'brands', 'gu', 'video', 'uitleg')


def _nl():
    with open(os.path.join(FOLDER, 'nl.json'), encoding='utf-8') as f:
        return json.load(f)


@pytest.fixture
def switch(app, monkeypatch):
    def _set(on):
        monkeypatch.setitem(app.config, 'EXPLAINER_VIDEO', on)
    return _set


def _page(client, path, lang='nl'):
    _req(client, 'GET', f'/lang/{lang}')
    resp = _req(client, 'GET', path)
    assert resp.status_code == 200, (path, resp.status_code)
    return resp.get_data(as_text=True)


def _nothing(page):
    assert 'gu-hero__video' not in page
    assert 'gu-phasebar__video' not in page
    assert 'guExplainer' not in page
    assert 'explainer.js' not in page


def test_switch_off_changes_nothing(app, db, switch, people, made):
    switch(False)
    issue = _issue(db, people[0], made)
    client = app.test_client()
    _nothing(_page(client, '/'))
    _nothing(_page(client, f'/vraagstuk/{issue.id}'))


def test_the_card_on_the_home_page(app, switch):
    switch(True)
    page = _page(app.test_client(), '/')
    card = re.search(r'<a class="gu-hero__video" href="([^"]+)" data-explainer data-start="0"', page)
    assert card and '/static/brands/gu/video/uitleg/nl.mp4' in card.group(1)
    # Right under the title, before the rows and the steps.
    assert page.index('</h1>') < page.index('gu-hero__video') < page.index('gu-hero__rows')
    assert 'Hoe werkt het?' in page and f'{_nl()["minutes"]} min' in page
    assert page.count('id="guExplainer"') == 1
    video = re.search(r'<video[^>]*>', page).group(0)
    assert 'autoplay' not in video and 'preload="none"' in video and 'src=' not in video.replace('data-src=', '')
    track = re.search(r'<track[^>]*>', page).group(0)
    assert 'srclang="nl"' in track and 'default' in track and 'kind="subtitles"' in track
    assert 'Uitgeschreven tekst' in page and _nl()['transcript'][0] in page
    assert 'aria-label="Uitlegvideo"' in page and 'explainer.js' in page
    # The small picture loads lazily; nothing else of the video loads before the click.
    assert re.search(r'<img src="[^"]*poster_thumb\.jpg[^"]*" alt="" loading="lazy"', page)


def test_the_subtitle_stands_under_the_video(app, switch):
    """30 December 2026: the active subtitle as plain text right under the video and before the
    transcript (explainer.js fills it), not on the picture; the track stays as it was."""
    switch(True)
    page = _page(app.test_client(), '/')
    window = page[page.index('id="guExplainer"'):]
    assert window.count('gu-video__cue') == 1
    cue = re.search(r'<p class="gu-video__cue"[^>]*></p>', window).group(0)
    assert 'aria-hidden="true"' in cue and 'hidden' in cue.replace('aria-hidden', '')
    assert window.index('</video></div>') < window.index('gu-video__cue') < window.index('gu-video__transcript')
    track = re.search(r'<track[^>]*>', window).group(0)
    assert 'kind="subtitles"' in track and re.search(r'\sdefault(\s|>)', track)


def test_the_transcript_opens_from_a_small_button(app, switch):
    """30 December 2026: the written-out text behind a small button on the row of the cross, the
    text itself under the subtitle and hidden at first; no <details> any more. No picture in
    picture on the video."""
    switch(True)
    page = _page(app.test_client(), '/')
    window = page[page.index('id="guExplainer"'):]
    window = window[:window.index('<script')]   # the window only, up to the scripts after it
    button = re.search(r'<button type="button" class="gu-video__textbtn"[^>]*>([^<]*)</button>', window)
    assert button and button.group(1) == 'Uitgeschreven tekst'
    assert 'aria-expanded="false"' in button.group(0) and 'aria-controls="guExplainerText"' in button.group(0)
    # The button and the cross share the top row, the button first (the order for Tab).
    top = re.search(r'<div class="gu-video__top">(.*?)</div>', window, re.S).group(1)
    assert top.index('gu-video__textbtn') < top.index('gu-modal__close')
    text = re.search(r'<div class="gu-video__transcript" id="guExplainerText"([^>]*)>', window)
    assert text and re.search(r'\shidden(\s|$)', text.group(1))
    assert window.count('id="guExplainerText"') == 1 and _nl()['transcript'][0] in window
    assert '<details' not in window and '<summary' not in window
    assert window.index('gu-video__cue') < window.index('id="guExplainerText"')
    assert 'disablepictureinpicture' in re.search(r'<video[^>]*>', window).group(0)


def test_a_member_sees_the_card_too(app, switch, people):
    switch(True)
    page = _page(_login(app, people[0]), '/')
    assert 'gu-hero__video' in page and page.count('id="guExplainer"') == 1


@pytest.mark.parametrize('where', ['issue', 'proposal'])
def test_the_link_at_an_issue_and_a_proposal(app, db, switch, people, made, where):
    switch(True)
    issue = _issue(db, people[0], made)
    path = f'/vraagstuk/{issue.id}'
    if where == 'proposal':
        proposal = _proposal(db, issue, people[0])
        path += f'/voorstel/{proposal.id}'
    page = _page(_login(app, people[1]), path)
    join = _nl()['join_at']
    link = re.search(r'<a class="gu-phasebar__video" href="([^"]+)" data-explainer data-start="([^"]+)" '
                     r'data-poster="([^"]+)">(.*?)</a>', page, re.S)
    assert link, where
    assert link.group(1).endswith(f'#t={join}') and float(link.group(2)) == join
    assert 'poster_vraagstuk_nl.jpg' in link.group(3)
    assert re.sub(r'<[^>]+>', '', link.group(4)).strip() == 'Hoe werkt het? (1 min)'
    assert page.count('id="guExplainer"') == 1
    assert 'gu-hero__video' not in page


@pytest.fixture
def without_english(monkeypatch):
    """A language without its files: the English video is out of sight."""
    real = explainer._static
    monkeypatch.setattr(explainer, '_static', lambda name: real('missing-' + name) if name.startswith('en.') else real(name))


def test_a_language_without_a_video_shows_nothing(app, db, switch, people, made, without_english):
    switch(True)
    issue = _issue(db, people[0], made)
    client = app.test_client()
    _nothing(_page(client, '/', 'en'))
    _nothing(_page(client, f'/vraagstuk/{issue.id}', 'en'))


def test_for_language(app, switch, without_english):
    switch(True)
    with app.test_request_context('/'):
        ex = explainer.for_language('nl')
        assert ex['lang'] == 'nl' and ex['join_at'] == _nl()['join_at'] and ex['join_minutes'] == 1
        assert ex['video'].startswith('/static/brands/gu/video/uitleg/nl.mp4?v=')
        assert 'poster_vraagstuk_nl.jpg' in ex['poster_issue'] and 'poster_start.jpg' in ex['poster_start']
        assert explainer.for_language('en') is None
        assert explainer.for_language('../nl') is None
    switch(False)
    with app.test_request_context('/'):
        assert explainer.for_language('nl') is None


def test_the_video_answers_a_range_request(app):
    resp = app.test_client().get('/static/brands/gu/video/uitleg/nl.mp4', headers={'Range': 'bytes=0-99'})
    assert resp.status_code == 206
    assert len(resp.get_data()) == 100
    assert resp.headers['Content-Type'] == 'video/mp4'
    resp.close()


def test_the_link_on_a_proposal_conversation(app, db, switch, proposal_thread):
    """forum/_proposal_steps.html is still a live page (a proposal started
    under /forum/nieuw): the same link and window."""
    switch(True)
    thread = proposal_thread()
    page = _page(app.test_client(), f'/forum/{thread.id}')
    assert 'class="gu-phasebar__video"' in page and page.count('id="guExplainer"') == 1
    switch(False)
    _nothing(_page(app.test_client(), f'/forum/{thread.id}'))


@pytest.mark.parametrize('lang', ['nl', 'en', 'de', 'es', 'fr'])
def test_every_language_has_its_own_video(app, switch, lang):
    """The home page in each language: its own video, subtitles and transcript."""
    switch(True)
    with open(os.path.join(FOLDER, f'{lang}.json'), encoding='utf-8') as f:
        data = json.load(f)
    page = _page(app.test_client(), '/', lang)
    assert re.search(rf'class="gu-hero__video" href="/static/brands/gu/video/uitleg/{lang}\.mp4\?v=\d+"', page)
    assert re.search(rf'data-src="/static/brands/gu/video/uitleg/{lang}\.mp4\?v=\d+"', page)
    assert re.search(rf'<track kind="subtitles" src="/static/brands/gu/video/uitleg/{lang}\.vtt\?v=\d+" srclang="{lang}"', page)
    import html
    text = html.unescape(page)
    assert all(p in text for p in data['transcript'])
