"""
Step 1o7 (5 December 2026): every page in the middle. The content is in one
column with a fixed maximum width and margin-inline auto, from one class in
kit.css (or charts.css, or for a page of one brand its brand.css); narrow pages use the column of 720px of the forum
pages; no inline max-width in a template.

These checks read the templates and the stylesheets; the measurement in a
browser (1440px and 390px) is in the report of step 1o7.
"""
import glob
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TEMPLATES = os.path.join(ROOT, 'app', 'templates')
# Step 4 (part C): a page of one brand may take its column from the brand's own stylesheet.
CSS = ([os.path.join(ROOT, 'app', 'static', 'css', name) for name in ('kit.css', 'charts.css')]
       + sorted(glob.glob(os.path.join(ROOT, 'app', 'static', 'brands', '*', 'brand.css'))))

# A column centred by flexbox instead of margin-inline (the login, password and username pages).
FLEX_CENTRED = {'gu-auth-page'}


def _rules():
    text = re.sub(r'/\*.*?\*/', '', ''.join(open(path, encoding='utf-8').read() for path in CSS), flags=re.S)
    for selectors, body in re.findall(r'([^{}]+)\{([^{}]*)\}', text):
        for selector in selectors.split(','):
            yield selector.strip(), body


def _centred_columns():
    """The classes with a rule of their own that sets a maximum width and centres with auto margins."""
    found = set()
    for selector, body in _rules():
        if re.fullmatch(r'\.[\w-]+', selector) and re.search(r'max-(width|inline-size)\s*:', body) \
                and re.search(r'margin(-inline)?\s*:\s*(0\s+)?auto\b', body):
            found.add(selector[1:])
    return found


def _pages():
    for path in sorted(glob.glob(os.path.join(TEMPLATES, '**', '*.html'), recursive=True)):
        name = os.path.relpath(path, TEMPLATES)
        if name == 'base.html' or name.startswith('email' + os.sep) or os.path.basename(name).startswith('_'):
            continue
        text = open(path, encoding='utf-8').read()
        if '{% block content' in text:
            yield name, text


def test_every_page_has_a_column_in_the_middle():
    centred = _centred_columns() | FLEX_CENTRED
    assert {'gu-container', 'gu-forum__inner', 'gu-profile'} <= centred
    wrong = []
    for name, text in _pages():
        if '{% block content_outer %}' not in text:
            continue   # base.html puts the content in .gu-container
        body = text[text.index('{% block content_outer %}'):]
        classes = {c for group in re.findall(r'class="([^"]*)"', body) for c in group.split()}
        if not classes & centred:
            wrong.append(name)
    assert not wrong, f'pages without a centred column: {wrong}'


def test_narrow_pages_use_the_column_of_the_forum():
    rules = {}
    for selector, body in _rules():
        rules.setdefault(selector, body)   # the main rule, not a media query after it
    for selector in ('.gu-forum__inner', '.gu-profile'):
        body = rules[selector]
        assert re.search(r'max-(width|inline-size)\s*:\s*720px', body), selector
        assert re.search(r'margin(-inline)?\s*:\s*(0\s+)?auto\b', body), selector
    # The inbox is a .gu-profile page and has no width of its own.
    assert not any(selector == '.gu-inbox' and 'max-' in body for selector, body in _rules())


def test_no_inline_width_in_a_template():
    found = []
    for path in glob.glob(os.path.join(TEMPLATES, '**', '*.html'), recursive=True):
        name = os.path.relpath(path, TEMPLATES)
        if name.startswith('email' + os.sep):
            continue   # e-mail needs inline styles
        for style in re.findall(r'style="([^"]*)"', open(path, encoding='utf-8').read()):
            if re.search(r'max-(width|inline-size)', style):
                found.append(name)
    assert not found, f'inline max-width in {sorted(set(found))}'


def test_the_wide_overview_is_the_only_exception():
    """Decision Gerhard, 27 December 2026: Have your say (/gesprekken) is 960px wide because of its
    filters (gu-forum__inner--wide in kit.css), and only that page uses the class."""
    kit = re.sub(r'/\*.*?\*/', '', open(CSS[0], encoding='utf-8').read(), flags=re.S)
    rules = re.findall(r'(?:^|\})\s*\.gu-forum__inner--wide\s*\{([^{}]*)\}', kit)
    assert rules and all(re.search(r'max-width\s*:\s*960px\s*;', body) for body in rules), rules
    users = [os.path.relpath(path, TEMPLATES)
             for path in glob.glob(os.path.join(TEMPLATES, '**', '*.html'), recursive=True)
             if 'gu-forum__inner--wide' in open(path, encoding='utf-8').read()]
    assert users == [os.path.join('issues', 'index.html')], users
