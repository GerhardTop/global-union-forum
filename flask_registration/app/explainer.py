"""Step 1u: the explainer video (docs/uitlegvideo.md, docs/design/uitlegvideo.html).

The files of one language sit in the files of the brand,
app/static/brands/<slug>/video/uitleg/: <lang>.mp4,
<lang>.vtt, <lang>.json (duration, minutes, join_at, join_minutes,
transcript) and, optionally, poster_vraagstuk_<lang>.jpg; poster_start.jpg and
poster_thumb.jpg serve every language. A language is added by adding its
files, without code. No database, no network: the JSON is read once per
process per language (cached on path and mtime). A brand without these
files has no video.
"""
import json
import os

from flask import current_app

from app import tenants
from app import i18n

FOLDER = os.path.join('video', 'uitleg')   # under static/brands/<slug>/


def _folder():
    return os.path.join(tenants.BRAND_TEMPLATES, tenants.slug(), FOLDER)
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


def for_language(lang=None):
    """The video of this language (default: the language of the request) as a
    dict for the templates, or None: switch off, or no video or JSON."""
    if not enabled():
        return None
    lang = str(lang or i18n.current())
    if not i18n.is_enabled(lang):
        return None
    if not os.path.isfile(_static(f'{lang}.mp4')) or not os.path.isfile(_static(f'{lang}.json')):
        return None
    data = _read(_static(f'{lang}.json'))
    issue_poster = f'poster_vraagstuk_{lang}.jpg'
    return {
        'video': _url(f'{lang}.mp4'),
        'vtt': _url(f'{lang}.vtt'),
        'lang': lang,
        'minutes': data.get('minutes'),
        'join_at': data.get('join_at', 0),
        'join_minutes': data.get('join_minutes'),
        'transcript': list(data.get('transcript') or []),
        'poster_start': _url('poster_start.jpg'),
        'poster_thumb': _url('poster_thumb.jpg'),
        'poster_issue': _url(issue_poster if os.path.isfile(_static(issue_poster)) else 'poster_start.jpg'),
    }


def use(ex):
    """A card or link on this page opens the video: base.html then renders the
    window and the script once, at the end of the page (used). Kept on the
    request itself, so it never carries over to another page."""
    from flask import request
    if ex:
        request.environ['guf.explainer'] = ex
    return ''


def used():
    from flask import request
    return request.environ.get('guf.explainer')
