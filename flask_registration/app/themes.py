"""Step 3b (B): the themes of a brand (THEMES in app/tenants.py): a list of
a fixed code and a name (through gettext). Empty by default: a brand
without themes (gu) shows nothing of themes anywhere. An issue keeps the
code (issues.theme, may be empty); a code the brand no longer has keeps
working and shows no theme."""
from app import tenants

THEME_MAX = 20   # issues.theme is VARCHAR(20)


def _themes():
    return tuple(tenants.setting('THEMES') or ())


def enabled():
    return bool(_themes())


def codes():
    return tuple(code for code, _label in _themes())


def choices():
    """[(code, name)] in the reader's language, in the order of the brand."""
    return [(code, str(label)) for code, label in _themes()]


def label(code):
    """The name of a theme of the brand; '' for none or a code it no longer has."""
    for own, name in _themes():
        if own == code:
            return str(name)
    return ''


def from_args(value):
    """The theme filter from the address (?thema=<code>): an unknown code is no filter."""
    return value if value and value in codes() else ''


def parse(form):
    """The theme from a form: ({'theme': code or None}, errors). Required when the brand has themes."""
    if not enabled():
        return {'theme': None}, {}
    code = (form.get('theme') or '').strip()
    if code not in codes():
        return {'theme': None}, {'theme': 'invalid'}
    return {'theme': code}, {}
