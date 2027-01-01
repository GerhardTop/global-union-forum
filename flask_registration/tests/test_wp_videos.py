"""The explainer videos of Wikipolitics (1 January 2027, docs/uitlegvideo.md): more than one per brand.

"home" on the home page, "over" and "vraag" on About, "vraag" at the phase bar of an issue, nothing on
the overview. Each opens its own window with its own video, subtitles, transcript and poster. A language
without files shows nothing. Global Union keeps its one video (tests/test_explainer.py). In the browser:
keyboard, a click on the poster, no sideways scroll, the pointer under the current phase."""
import html as html_lib
import json
import os
import re
import subprocess

import pytest

import config
from app import explainer, tenants
from app.models import Issue
from tests.conftest import WP
from tests.test_mobile_overflow import HERE, PROJECT
from tests.test_phases import _use_phases
from tests.test_themes import _client, _get
from tests.test_wikipolitics_lokaal import local_view  # noqa: F401  (fixture)

FOLDER = os.path.join(PROJECT, 'app', 'static', 'brands', 'wp', 'video', 'uitleg')
NAMES = ('home', 'over', 'vraag')
WITH = [lang for lang in config.ENABLED_LANGUAGES if os.path.isfile(os.path.join(FOLDER, 'home', f'{lang}.mp4'))]
WITHOUT = [lang for lang in config.ENABLED_LANGUAGES if lang not in WITH]


def _data(name, lang):
    with open(os.path.join(FOLDER, name, f'{lang}.json'), encoding='utf-8') as f:
        return json.load(f)


def _issue_path():
    with tenants.activate('wp'):
        return f'/vraagstuk/{Issue.query.filter(Issue.title.like("%(demo)")).order_by(Issue.id).first().id}'


def _links(html):
    return re.findall(r'<a [^>]*data-explainer="([^"]*)"', html)


def _windows(html):
    return re.findall(r'id="guExplainer-?([^"]*)" hidden role="dialog"', html)


def test_every_video_has_all_its_files():
    assert {'nl', 'en', 'de', 'es', 'ja'} <= set(WITH)
    for name in NAMES:
        for file in ('poster.jpg', 'poster_thumb.jpg', *[f'{lang}.{ext}' for lang in WITH for ext in ('mp4', 'vtt', 'json')]):
            assert os.path.getsize(os.path.join(FOLDER, name, file)) > 0, (name, file)


@pytest.mark.parametrize('lang', WITH)
def test_the_right_video_in_each_place(app, wikipolitics, lang):
    client = _client(app, lang=lang)
    for path, names in (('/', ['home']), ('/about', ['over', 'vraag']), (_issue_path(), ['vraag'])):
        html = _get(client, path)
        assert _links(html) == names and _windows(html) == names, path
        assert html.count('js/explainer.js') == 1
        for name in names:
            window = html[html.index(f'id="guExplainer-{name}"'):]
            window = window[:window.index('<div class="gu-modal-overlay"', 10) if '<div class="gu-modal-overlay"' in window[10:] else None]
            base = f'/static/brands/wp/video/uitleg/{name}/'
            assert re.search(rf'data-src="{base}{lang}\.mp4\?v=\d+"', window)
            assert re.search(rf'<track kind="subtitles" src="{base}{lang}\.vtt\?v=\d+" srclang="{lang}"', window)
            assert all(p in html_lib.unescape(window) for p in _data(name, lang)['transcript'])
            video = re.search(r'<video[^>]*>', window).group(0)
            assert 'autoplay' not in video and 'preload="none"' in video and ' src=' not in video
            assert re.search(rf'data-explainer="{name}" data-start="0" data-poster="{base}poster\.jpg\?v=\d+"', html)


@pytest.mark.parametrize('lang', WITHOUT)
def test_a_language_without_a_video_shows_nothing(app, wikipolitics, lang):
    client = _client(app, lang=lang)
    for path in ('/', '/about', _issue_path()):
        html = _get(client, path)
        assert not _links(html) and not _windows(html), path
        for part in ('data-explainer', 'explainer.js', 'wp-video', 'wp-about__video', 'gu-phasebar__wrap'):
            assert part not in html, (path, part)
    assert 'wp-about__motto' in _get(client, '/about')   # the drawing and the motto stay


def test_the_texts(app, wikipolitics):
    client = _client(app)
    home, about, issue = (_get(client, path) for path in ('/', '/about', _issue_path()))
    assert home.index('wp-home__themesblock') < home.index('wp-home__video') < home.index('wp-home__points')
    assert 'wp-home__photo' in home and '>Wat is Wikipolitics?</h2>' in home
    assert 'Samen praten over politiek, zonder ruzie. Zo werkt dat bij ons.' in home
    assert 'wp-about__motto' not in about
    assert about.index('wp-about__steplist') < about.index('Van vraag naar aanbeveling') < about.index('wp-about__everyone')
    assert 'Een voorbeeld van begin tot eind.' in about and 'Huizen of een park?' not in about.split('id="guExplainer')[0]
    assert re.search(r'</svg>\s*Hoe werkt het\? \(1 min\)</a>', issue)


@pytest.mark.parametrize('lang', WITH)
def test_the_names_for_screen_readers(app, wikipolitics, lang):
    """One link per video that says which one; the name begins with the text on the button."""
    client = _client(app, lang=lang)
    names = []
    for path in ('/', '/about'):
        for label, inside in re.findall(r'<a [^>]*data-explainer="[^"]+"[^>]*aria-label="([^"]+)"[^>]*>(.*?)</a>', _get(client, path), re.S):
            text = re.sub(r'<[^>]+>', '', inside).strip()
            assert label.startswith(text) and len(label) > len(text)
            names.append(label)
    assert len(names) == len(set(names)) == 3


def test_no_video_on_the_overview(app, wikipolitics):
    html = _get(_client(app), '/gesprekken')
    assert 'data-explainer' not in html and '<video' not in html and 'explainer.js' not in html


def test_a_video_without_a_chapter_starts_at_the_beginning(app, wikipolitics):
    with tenants.activate('wp'), app.test_request_context('/', base_url=WP):
        ex = explainer.for_language('nl', name='vraag')
        assert ex['join_at'] == 0 and ex['join_minutes'] == ex['minutes'] == 1
        assert explainer.for_language('nl') is None                # no video without a name
        assert explainer.for_language('nl', name='../home') is None and explainer.for_language('nl', name='anders') is None


def test_no_video_at_an_issue_without_a_vote(app, wikipolitics):
    """In "vraag" people talk about voting: a brand without that phase has no link at the phase bar."""
    _use_phases(('feiten', 'bijstellen', 'vervolg'))
    client = _client(app)
    html = _get(client, _issue_path())
    assert 'gu-phasebar' in html
    assert _links(html) == _windows(html) == [] and 'js/explainer.js' not in html
    assert _links(_get(client, '/about')) == ['over', 'vraag']
    _use_phases(('feiten', 'stemmen', 'vervolg'))
    assert _links(_get(client, _issue_path())) == ['vraag']


def test_gu_keeps_its_link_without_a_vote(app, monkeypatch):
    monkeypatch.setitem(app.config, 'EXPLAINER_VIDEO', True)
    monkeypatch.setattr('app.phases.of_brand', lambda: ('feiten', 'vervolg'))
    with app.test_request_context('/'), tenants.activate('gu'):
        assert explainer.for_issue() == explainer.for_language() is not None


def test_gu_has_only_its_own_video(app, wikipolitics, monkeypatch):
    monkeypatch.setitem(app.config, 'EXPLAINER_VIDEO', True)
    with tenants.activate('gu'), app.test_request_context('/'):
        assert tenants.setting('EXPLAINER_ISSUE_VIDEO') is None
        assert explainer.for_language('nl', name='home') is None
        assert explainer.for_language('nl')['video'].startswith('/static/brands/gu/video/uitleg/nl.mp4')


def test_the_videos_in_the_browser(local_view):
    base, node_path = local_view
    run = subprocess.run(['node', os.path.join(HERE, 'browser', 'wp_videos.js'), base],
                         env={**os.environ, 'NODE_PATH': node_path}, capture_output=True, text=True, timeout=120)
    assert run.returncode == 0, run.stderr
    out = json.loads(run.stdout)
    for path, names in (('/', ['home']), ('/about', ['over', 'vraag']), ('/_vraagstuk/1', ['vraag'])):
        assert len(out['windows'][path]) == len(names)
        for name, found in zip(names, out['windows'][path]):
            assert found['byKey'] == found['byClick'] and len(found['byKey']) == 1, (path, name)   # one window
            window = found['byKey'][0]
            assert window['id'] == f'guExplainer-{name}' and window['video'] == f'{name}/nl.mp4'
            assert window['track'] == f'{name}/nl.vtt' and window['poster'] == f'{name}/poster.jpg'
            assert window['text'] == ''.join(_data(name, 'nl')['transcript'])
            assert window['mode'] == 'showing' and window['autoplay'] is False
            assert found['back'] is True                           # the focus returns to the link
    assert out['windows']['/'][0]['askedBefore'] == 0              # no mp4 before the click
    assert out['subtitlesOff'] == [['guExplainer-vraag', 'disabled']]
    # The link leaves the phase bar its width: the pointer stays under the phase (hidden when narrow).
    assert out['pointer']['800'] is None and out['pointer']['1024'] <= 2 and out['pointer']['1280'] <= 2
    for at, seen in out['widths'].items():
        assert seen['page'] == int(at.split()[0]), at
        assert len(seen['cards']) == (1 if at.endswith(' /') else 2)
        assert all(card == {'above': True, 'full': True} for card in seen['cards']), at
