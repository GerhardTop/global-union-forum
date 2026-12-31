"""The register of AI prompts: every fixed instruction the app sends, for the
public page /ai (How AI helps).

The texts come from the code that sends them (app/quality.py, app/areas.py,
app/background_figures.py), never from a copy. A task has a model (the
constant the call uses) and parts: the system prompt and the fixed
instructions in the message. {...} is what the app fills in per call; {site},
{proposal} and the like are filled in here for the current brand
(tenants.named). A task that is off for the brand is not listed.

app/data/ai_prompts_history.json keeps every version of every part with its
date, oldest first, before the names of the brand. After a change of a prompt
run `python scripts/ai_prompt_history.py`: it adds the new version with today's
date. tests/test_ai_prompts.py fails when that is forgotten, when a prompt is
sent that is not here, and when another function calls the AI (CALLERS).
"""
import functools
import json
import re
from collections import namedtuple
from datetime import date
from pathlib import Path

from flask_babel import lazy_gettext, lazy_pgettext

HISTORY = Path(__file__).resolve().parent / 'data' / 'ai_prompts_history.json'

# The functions that call the AI (module, function). A new one: add its task below, then its name here.
CALLERS = frozenset({
    ('quality', 'judge_post'), ('quality', 'judge_item'), ('quality', 'translate_text'), ('areas', 'determine'),
    ('background_figures', '_ask'), ('background_figures', 'select'), ('background_figures', 'prepare_eurostat'),
    ('background_figures', 'check_relevance'),
})

# key: its name in the history; text: as in the code, before the names of the brand; lang: the language it is in.
Part = namedtuple('Part', 'key label text lang', defaults=('en',))
Task = namedtuple('Task', 'key label model parts')
Version = namedtuple('Version', 'date text')

_PLACEHOLDER = re.compile(r'\{(\w+)\}')


def fill(template, **values):
    """`template` with {name} replaced by its value, in one pass: braces in a
    value (a text of a participant) are left alone. An unknown name stays."""
    return _PLACEHOLDER.sub(lambda m: str(values.get(m[1], m[0])), template)


# TRANSLATORS: page How AI helps: the label above the fixed instruction (system prompt) of a task.
_FIXED = lazy_pgettext('ai prompt', 'Fixed instruction')
# TRANSLATORS: page How AI helps: the label above the instruction that goes along with each text.
_EACH = lazy_pgettext('ai prompt', 'With each text')


def _contributions():
    from app import quality
    words = ['{direction}: ' + ' / '.join(quality._FACT_DIRECTIONS.values()),
             '{fact_kind}: ' + ' / '.join(text.strip() for text in quality._FACT_KIND_PROMPT.values())]
    # TRANSLATORS: page How AI helps: a task of the AI.
    return Task('contributions', lazy_pgettext('ai prompt', 'Contributions and facts'), quality.JUDGE_MODEL, (
        Part('judge', _FIXED, quality._JUDGE_SYSTEM),
        Part('judge_task', _EACH, quality._JUDGE_TASK),
        # TRANSLATORS: page How AI helps: the label above an instruction that only goes along with a text in another language than English.
        Part('judge_original', lazy_pgettext('ai prompt', 'If the text is not in English'), quality._JUDGE_ORIGINAL),
        # TRANSLATORS: page How AI helps: the label above an instruction that only goes along with a fact.
        Part('fact_task', lazy_pgettext('ai prompt', 'With a fact'), quality._FACT_TASK + '\n'.join(words))))


def _items():
    from app import quality
    # TRANSLATORS: page How AI helps: a task of the AI.
    return Task('items', lazy_pgettext('ai prompt', 'Issues and proposals'), quality.JUDGE_MODEL, (
        # TRANSLATORS: page How AI helps: the label above the instruction for an issue.
        Part('item_issue', lazy_pgettext('ai prompt', 'With an issue'),
             quality.item_system('issue')),
        # TRANSLATORS: page How AI helps: the label above the instruction for a proposal.
        Part('item_proposal', lazy_pgettext('ai prompt', 'With a proposal'),
             quality.item_system('proposal')),
        Part('item_task', _EACH, quality._ITEM_JUDGE_TASK + '\n\n{text}:\n' + '\n\n'.join(quality._ITEM_TEXT.values()))))


def _languages():
    from app import i18n, quality
    # TRANSLATORS: page How AI helps: a task of the AI: the rule about the language it answers in.
    return Task('language', lazy_pgettext('ai prompt', 'Language of the answer'), quality.JUDGE_MODEL, tuple(
        Part(f'language:{code}', i18n.language_name(code), quality.language_rule(code), code)
        for code in i18n.enabled_codes()))


def _translations():
    from app import i18n, quality, tenants
    # The form of address and the core terms per language. The words are those of the brand: its slug is in the key.
    rules = tuple(Part(f'translate_rule:{tenants.slug()}:{code}', i18n.language_name(code),
                       quality.translation_rule(code)) for code in i18n.enabled_codes())
    # TRANSLATORS: page How AI helps: a task of the AI.
    for kind, label, model in (('text', lazy_pgettext('ai prompt', 'Translating texts'), quality.TRANSLATION_MODEL),
                               # TRANSLATORS: page How AI helps: a task of the AI.
                               ('short', lazy_pgettext('ai prompt', 'Translating titles'),
                                quality.SHORT_TRANSLATION_MODEL)):
        yield Task(f'translate_{kind}', label, model, (
            Part(f'translate_{kind}', _FIXED, quality._TRANSLATE_SYSTEM[kind]),
            *rules,
            Part('translate_task', _EACH, quality._TRANSLATE_TASK)))


def _area():
    from app import areas, quality
    # TRANSLATORS: page How AI helps: a task of the AI: the area an issue is about.
    return Task('area', lazy_pgettext('ai prompt', 'Area of an issue'), quality.JUDGE_MODEL, (
        Part('area:' + ','.join(areas.scopes()), _FIXED, areas.determine_system()),
        Part('area_task', _EACH, areas._DETERMINE_TASK)))


def _figures():
    from app import background_figures as bf, quality
    both = bf.eurostat_enabled()
    suffix = '_both' if both else ''
    request = list(bf._REQUEST_LINES.values())
    # TRANSLATORS: page How AI helps: the label above instructions of which some go along, depending on the issue.
    some = lazy_pgettext('ai prompt', 'Depending on the issue')
    # TRANSLATORS: page How AI helps: a task of the AI.
    yield Task('figures_terms', lazy_pgettext('ai prompt', 'Background figures: searching'), quality.JUDGE_MODEL, (
        Part(f'figures_terms{suffix}', _FIXED, bf._TERMS_SYSTEM_BOTH if both else bf._TERMS_SYSTEM),
        Part('figures_terms_lines', some, '\n'.join(request))))
    # TRANSLATORS: page How AI helps: a task of the AI.
    yield Task('figures_selection', lazy_pgettext('ai prompt', 'Background figures: choosing'), bf.SELECTION_MODEL, (
        Part(f'figures_selection{suffix}', _FIXED, bf._SELECTION_SYSTEM_BOTH if both else bf._SELECTION_SYSTEM),
        Part('figures_selection_lines', some,
             '\n'.join([*request, *bf._SELECTION_LINES.values(), bf._RETRY_LINE]))))
    if both:
        # TRANSLATORS: page How AI helps: a task of the AI: which part of a table to show (Eurostat is the statistics office of the EU).
        yield Task('figures_dimension', lazy_pgettext('ai prompt', 'Background figures: tables of Eurostat'),
                   bf.SELECTION_MODEL, (Part('figures_dimension', _FIXED, bf._DIMENSION_SYSTEM),))
    # TRANSLATORS: page How AI helps: a task of the AI: does a chart fit the issue.
    yield Task('figures_relevance', lazy_pgettext('ai prompt', 'Background figures: checking'), quality.JUDGE_MODEL, (
        Part('figures_relevance', _FIXED, bf._RELEVANCE_SYSTEM),
        Part('figures_relevance_lines', some, bf._RELEVANCE_REQUEST)))


def shows_area():
    from app import areas
    return bool(areas.scopes())


def shows_figures():
    from app import background_figures
    return background_figures.enabled()


def tasks():
    """The tasks that are on for the current brand."""
    found = [_contributions(), _items(), _languages(), *_translations()]
    if shows_area():
        found.append(_area())
    if shows_figures():
        found.extend(_figures())
    return found


@functools.lru_cache(maxsize=1)
def history():
    """{key: [Version, oldest first]}, the texts as in the code."""
    with open(HISTORY, encoding='utf-8') as f:
        rows = json.load(f)
    return {key: [Version(date.fromisoformat(v['date']), '\n'.join(v['text'])) for v in versions]
            for key, versions in rows.items()}


def page():
    """The tasks for /ai: the current text of every part with the names of the
    brand, the date of the last change and the earlier versions, newest first."""
    from app import tenants
    out = []
    for task in tasks():
        parts, changed = [], []
        for part in task.parts:
            versions = history().get(part.key) or []
            changed += [v.date for v in versions[-1:]]
            parts.append({'label': part.label, 'lang': part.lang, 'text': tenants.named(part.text).strip(),
                          'earlier': [Version(v.date, tenants.named(v.text).strip()) for v in versions[-2::-1]]})
        out.append({'key': task.key, 'label': task.label, 'model': task.model, 'parts': parts,
                    'changed': max(changed, default=None)})
    return out
