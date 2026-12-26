"""
Accessibility step 1 (docs/toegankelijkheid.md, WCAG 2.2 AA): the colour
pairs of the decision, computed from the tokens in colors_and_type.css. Fails
when someone later sets a token back to a colour without enough contrast.
"""
import os
import re

import pytest

CSS = os.path.join(os.path.dirname(__file__), '..', 'app', 'static', 'css', 'colors_and_type.css')
WHITE, GREY = '#ffffff', '#f1f4f7'


def _tokens():
    with open(CSS, encoding='utf-8') as f:
        root = f.read().split(':root', 1)[1].split('\n}', 1)[0]
    return dict(re.findall(r'(--gu-[\w-]+):\s*([^;]+);', root))


def _resolve(name, tokens):
    value = tokens[name].strip()
    for _ in range(10):
        m = re.fullmatch(r'var\((--gu-[\w-]+)\)', value)
        if not m:
            break
        value = tokens[m.group(1)].strip()
    assert re.fullmatch(r'#[0-9a-fA-F]{6}', value), (name, value)
    return value


def _luminance(hex_colour):
    channels = [int(hex_colour[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    lin = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def contrast(a, b):
    la, lb = sorted((_luminance(a), _luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def test_the_formula():
    assert contrast('#000000', '#ffffff') == pytest.approx(21)
    assert contrast('#ffffff', '#ffffff') == pytest.approx(1)


@pytest.mark.parametrize('foreground, background, minimum', [
    (WHITE, '--gu-action', 4.5),          # white text on the main button
    (WHITE, '--gu-action-hover', 4.5),
    ('--gu-link', WHITE, 4.5),
    ('--gu-link', GREY, 4.5),
    ('--gu-link-hover', WHITE, 4.5),
    ('--gu-link-hover', GREY, 4.5),
    ('--gu-fg-3', WHITE, 4.5),            # hints, eyebrows, secondary text
    ('--gu-fg-3', GREY, 4.5),
    ('--gu-border-field', WHITE, 3),      # borders of fields and white buttons
    ('--gu-action', WHITE, 3),            # the focus line
    ('--gu-fg-warn', '--gu-bg-warn', 4.5),          # events step 1k: text of gu-alert--warn
    ('--gu-fg-warn-strong', '--gu-bg-warn', 4.5),   # its bold sentence
    ('--gu-border-warn', '--gu-bg-warn', 3),        # its border and triangle icon
    ('--gu-fg-success', WHITE, 4.5),                # step 1r (C1): "Saved" next to a button
    ('--gu-fg-success', GREY, 4.5),
])
def test_the_pairs_of_the_decision(foreground, background, minimum):
    tokens = _tokens()
    fg = foreground if foreground.startswith('#') else _resolve(foreground, tokens)
    bg = background if background.startswith('#') else _resolve(background, tokens)
    assert contrast(fg, bg) >= minimum, (foreground, background, round(contrast(fg, bg), 2))


def test_the_values_of_the_decision():
    tokens = _tokens()
    assert {name: _resolve(name, tokens).lower() for name in
            ('--gu-action', '--gu-action-hover', '--gu-link', '--gu-link-hover', '--gu-fg-3', '--gu-border-field')} == {
        '--gu-action': '#0077cc', '--gu-action-hover': '#005ea3', '--gu-link': '#005ea3',
        '--gu-link-hover': '#004a80', '--gu-fg-3': '#5e6877', '--gu-border-field': '#8a95a3'}
    # The payoff grey and the globe blue stay, as accents only.
    assert _resolve('--gu-payoff', tokens).lower() == '#aaaaaa'
    assert _resolve('--gu-globe', tokens).lower() == '#3ab0f0'
    assert contrast(_resolve('--gu-globe', tokens), WHITE) < 4.5   # why it is never text


# ── Multi-tenant step 3 (D): the same pairs for the palette of every brand ──

def _brand_palettes():
    """(name, tokens) per brand: gu with the tokens of the stylesheet, every
    other brand with the tokens computed from its three colours."""
    from app import tenants
    from tests.conftest import _test2_brand
    yield 'gu', _tokens()
    for brand in (_test2_brand(), tenants.wikipolitics()):
        colours = dict(tenants.DEFAULT_COLORS, **brand.settings['COLORS'])
        tokens = _tokens()
        tokens.update(tenants.palette_tokens(colours))
        yield brand.slug, tokens


BRAND_PAIRS = [
    (WHITE, '--gu-action', 4.5), (WHITE, '--gu-action-hover', 4.5),
    ('--gu-link', WHITE, 4.5), ('--gu-link', GREY, 4.5), ('--gu-link-hover', WHITE, 4.5),
    ('--gu-link', '--gu-bg-invite', 4.5), ('--gu-accent-ink', WHITE, 4.5),
    ('--gu-accent-ink-strong', '--gu-bg-invite', 4.5), ('--gu-accent-ink-strong', '--gu-bg-tint-3', 4.5),
    ('--gu-action', WHITE, 3),
    # Step 4: text, links and buttons on the light page of a brand (--gu-surface), and text on its highlight.
    ('--gu-fg-1', '--gu-surface', 4.5), ('--gu-fg-2', '--gu-surface', 4.5), ('--gu-fg-3', '--gu-surface', 4.5),
    ('--gu-link', '--gu-surface', 4.5), ('--gu-action', '--gu-surface', 3), ('--gu-fg-1', '--gu-highlight', 4.5),
]


@pytest.mark.parametrize('brand, tokens', list(_brand_palettes()), ids=lambda v: v if isinstance(v, str) else '')
def test_the_pairs_for_every_brand(brand, tokens):
    for foreground, background, minimum in BRAND_PAIRS:
        fg = foreground if foreground.startswith('#') else _resolve(foreground, tokens)
        bg = background if background.startswith('#') else _resolve(background, tokens)
        assert contrast(fg, bg) >= minimum, (brand, foreground, background, round(contrast(fg, bg), 2))


def test_the_standard_tokens_are_those_of_the_stylesheet():
    """A mail and a chart (no stylesheet) use tenants.STANDARD_TOKENS: the same values as colors_and_type.css."""
    from app import tenants
    tokens = _tokens()
    assert {name: _resolve(name, tokens).lower() for name in tenants.STANDARD_TOKENS} == dict(tenants.STANDARD_TOKENS)
