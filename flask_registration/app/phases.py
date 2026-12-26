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
proposals and reactions stay."""
from app import tenants

BLOCKS = ('feiten', 'bijstellen', 'stemmen', 'samenvatten', 'vervolg')
ALWAYS = ('feiten', 'vervolg')


def problem(phases):
    """Why a list of phases breaks the rules, or None when it is good."""
    phases = tuple(phases or ())
    unknown = [p for p in phases if p not in BLOCKS]
    if unknown:
        return f'unknown phases: {", ".join(unknown)}'
    if len(set(phases)) != len(phases):
        return 'a phase occurs twice'
    if list(phases) != [p for p in BLOCKS if p in phases]:
        return 'the order must be ' + ', '.join(BLOCKS)
    missing = [p for p in ALWAYS if p not in phases]
    if missing:
        return f'always needed: {", ".join(missing)}'
    if 'samenvatten' in phases and 'stemmen' not in phases:
        return 'samenvatten only with stemmen'
    return None


def check(app):
    """At start: the phases of every brand keep the rules (BadBrand otherwise)."""
    brands = tenants.all_tenants() if app.config.get('MULTITENANT') else (tenants.get(tenants.DEFAULT),)
    for tenant in brands:
        own = tenant.settings.get('PHASES', tenants.BRAND_DEFAULTS['PHASES'])
        wrong = problem(own)
        if wrong:
            raise tenants.BadBrand(f'Brand {tenant.slug}: PHASES: {wrong} (now {tuple(own)!r})')


def of_brand():
    """The phases of the current brand."""
    return tuple(tenants.setting('PHASES') or BLOCKS)


def encode(phases):
    return ','.join(phases)


def decode(text):
    """The stored phases, or None for empty or broken text (then: all five)."""
    if not text:
        return None
    found = tuple(p for p in text.split(',') if p)
    return None if problem(found) else found


def for_object(stored, final_vote):
    """The phases of an issue or an event: the stored ones (or all five),
    without samenvatten when final_vote is off."""
    found = decode(stored) or BLOCKS
    return tuple(p for p in found if p != 'samenvatten' or final_vote)


def brand_has(phase):
    return phase in of_brand()
