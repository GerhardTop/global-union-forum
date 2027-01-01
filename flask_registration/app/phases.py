"""Step 3b (E): the phases per brand (PHASES).

A brand chooses from five building blocks, in this fixed order: feiten
(making proposals), bijstellen (adjusting them), stemmen (voting),
samenvatten (the summary proposal) and vervolg (follow-up). Rules, checked
at the start: feiten and vervolg are always there, samenvatten only with
stemmen, and each block at most once in the fixed order. The default (gu and
Wikipolitics) is all five; samenvatten then stays a choice per issue
(final_vote), as before.

An issue and an event store the phases of their brand when they are made
(phase_set, a comma list). Empty (everything made before step 3b) means all
five, as before; so changing the setting of a brand later never changes an
issue that already runs. Issue.phases and Event.phases give the phases of
one object: the stored ones, without samenvatten when final_vote is off.

Without bijstellen an issue goes from feiten straight on to the vote (or the
follow-up); without stemmen there is no support, no voting list, no voting
rules, no right to vote and no result, and no text mentions voting:
proposals and reactions stay.

The final vote (FINAL_VOTE_PHASE): with the switch on, whatever is made with
samenvatten also stores eindstemming, the vote on the summary proposal as a
phase of its own, between samenvatten and vervolg. Not a building block a
brand chooses: it comes with samenvatten. Empty or stored without it: the
vote runs in samenvatten, as before, also after the switch went on; stored
with it: the phase stays, also after the switch went off."""
from flask import has_app_context

from app import tenants

BLOCKS = ('feiten', 'bijstellen', 'stemmen', 'samenvatten', 'vervolg')
FINAL = 'eindstemming'
# Everything an issue or an event can store.
ALL = BLOCKS[:-1] + (FINAL,) + BLOCKS[-1:]
# The days of the two last phases of an issue without moments (made outside the form).
FINAL_DAYS = {'samenvatten': 7, FINAL: 7}
ALWAYS = ('feiten', 'vervolg')


def problem(phases, known=BLOCKS):
    """Why a list of phases breaks the rules, or None when it is good."""
    phases = tuple(phases or ())
    unknown = [p for p in phases if p not in known]
    if unknown:
        return f'unknown phases: {", ".join(unknown)}'
    if len(set(phases)) != len(phases):
        return 'a phase occurs twice'
    if list(phases) != [p for p in known if p in phases]:
        return 'the order must be ' + ', '.join(known)
    missing = [p for p in ALWAYS if p not in phases]
    if missing:
        return f'always needed: {", ".join(missing)}'
    if 'samenvatten' in phases and 'stemmen' not in phases:
        return 'samenvatten only with stemmen'
    if FINAL in phases and 'samenvatten' not in phases:
        return f'{FINAL} only with samenvatten'
    return None


def check(app):
    """At start: the phases of every brand keep the rules (BadBrand otherwise)."""
    brands = tenants.all_tenants() if app.config.get('MULTITENANT') else (tenants.get(tenants.DEFAULT),)
    for tenant in brands:
        own = tenant.settings.get('PHASES', tenants.BRAND_DEFAULTS['PHASES'])
        wrong = problem(own)
        if wrong:
            raise tenants.BadBrand(f'Brand {tenant.slug}: PHASES: {wrong} (now {tuple(own)!r})')


def final_vote_phase():
    """Whether new issues and events get the final vote as a phase of its own.
    Without an app there is no configuration: off."""
    return has_app_context() and bool(tenants.setting('FINAL_VOTE_PHASE'))


def of_brand():
    """The phases of the current brand, for what is made now."""
    own = tuple(tenants.setting('PHASES') or BLOCKS)
    if 'samenvatten' in own and final_vote_phase():
        return tuple(p for p in ALL if p in own or p == FINAL)
    return own


def encode(phases):
    return ','.join(phases)


def decode(text):
    """The stored phases, or None for empty or broken text (then: all five)."""
    if not text:
        return None
    found = tuple(p for p in text.split(',') if p)
    return None if problem(found, ALL) else found


def for_object(stored, final_vote):
    """The phases of an issue or an event: the stored ones (or all five),
    without samenvatten and eindstemming when final_vote is off."""
    found = decode(stored) or BLOCKS
    return tuple(p for p in found if p not in ('samenvatten', FINAL) or final_vote)


def brand_has(phase):
    return phase in of_brand()
