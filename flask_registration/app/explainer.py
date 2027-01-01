"""Step 1u: the explainer video (docs/uitlegvideo.md, docs/design/uitlegvideo.html).

A brand has one video or more. One video (gu): its files sit in
app/static/brands/<slug>/video/uitleg/: <lang>.mp4, <lang>.vtt, <lang>.json
(duration, minutes, join_at, join_minutes, transcript) and, optionally,
poster_vraagstuk_<lang>.jpg; poster_start.jpg and poster_thumb.jpg serve every
language. More videos (wp): each has a name and a folder with that name there,
with the same files per language and poster.jpg and poster_thumb.jpg. A
language is added by adding its files, without code. No database, no network:
the JSON is read once per process per language (cached on path and mtime). A
brand without these files has no video.
"""
import json
import os
import re

from flask import current_app

from app import tenants
from app import i18n
from app import phases

FOLDER = os.path.join('video', 'uitleg')   # under static/brands/<slug>/


def _folder():
    return os.path.join(tenants.BRAND_TEMPLATES, tenants.slug(), FOLDER)
_NAME = re.compile(r'^[a-z]+$')
_cache = {}   # path -> (mtime, data)


def enabled(app=None):
    return bool(tenants.setting('EXPLAINER_VIDEO', app))


def _static(name):
    return os.path.join(current_app.static_folder, _folder(), name)


def _url(name):
    from flask import url_for
    try:
        mtime = int(os.path.getmtime(_static(name)))
    except OSError:
        mtime = 0
    return url_for('static', filename=f'{_folder()}/{name}'.replace(os.sep, '/'), v=mtime)


def _read(path):
    mtime = os.path.getmtime(path)
    hit = _cache.get(path)
    if hit is None or hit[0] != mtime:
        with open(path, encoding='utf-8') as f:
            hit = (mtime, json.load(f))
        _cache[path] = hit
    return hit[1]


def for_language(lang=None, name=''):
    """A video of the brand in this language (default: the language of the
    request) as a dict for the templates, or None: switch off, or no video or
    JSON. name: the folder of the video, for a brand with more than one; without
    a name the one video of a brand like gu."""
    if not enabled():
        return None
    lang = str(lang or i18n.current())
    if not i18n.is_enabled(lang) or (name and not _NAME.match(name)):
        return None
    folder = f'{name}/' if name else ''
    if not os.path.isfile(_static(f'{folder}{lang}.mp4')) or not os.path.isfile(_static(f'{folder}{lang}.json')):
        return None
    data = _read(_static(f'{folder}{lang}.json'))
    poster = f'{folder}poster.jpg' if name else 'poster_start.jpg'
    issue_poster = f'{folder}poster_vraagstuk_{lang}.jpg'
    return {
        'name': name,
        'video': _url(f'{folder}{lang}.mp4'),
        'vtt': _url(f'{folder}{lang}.vtt'),
        'lang': lang,
        'minutes': data.get('minutes'),
        # Without a chapter of its own the link at an issue starts at the beginning.
        'join_at': data.get('join_at', 0),
        'join_minutes': data.get('join_minutes', data.get('minutes')),
        'transcript': list(data.get('transcript') or []),
        'poster_start': _url(poster),
        'poster_thumb': _url(f'{folder}poster_thumb.jpg'),
        'poster_issue': _url(issue_poster if os.path.isfile(_static(issue_poster)) else poster),
    }


def for_issue():
    """The video behind "How does it work?" at the phase bar: the one the brand
    chose (EXPLAINER_ISSUE_VIDEO), else its one video. A chosen video talks about
    voting (wp: "vraag"), so a brand without the phase stemmen has no link there."""
    name = tenants.setting('EXPLAINER_ISSUE_VIDEO') or ''
    if name and 'stemmen' not in phases.of_brand():
        return None
    return for_language(name=name)


def use(ex, title=''):
    """A card or link on this page opens the video: base.html then renders its
    window, once per video, and the script once, at the end of the page (used).
    title: what the video is about, the name of the window. Kept on the request
    itself, so it never carries over to another page."""
    from flask import request
    if ex:
        request.environ.setdefault('guf.explainers', {}).setdefault(ex['name'], {**ex, 'title': title})
    return ''


def used():
    """The videos this page opens, in the order of the page."""
    from flask import request
    return list(request.environ.get('guf.explainers', {}).values())
