"""What goes to the AI, per task and brand: every kind of call with fixed
content, through a fake client. tests/data/ai_prompts_sent.json holds what the
code sent on 30 December 2026, before the fixed instructions moved to constants
and to the register (app/ai_prompts.py); tests/test_ai_prompts.py compares it
with what the code sends now. A prompt that changes on purpose: record again
with `GUF_RECORD_PROMPTS=1 pytest tests/test_ai_prompts.py` and review the diff."""
import json
import os
from types import SimpleNamespace

from app import areas, background_figures as bf, content_i18n, db, quality, tenants
from app.models import FACT_KIND, Issue, IssueProposal, Post, Thread
from app.sources import owid

SENT = os.path.join(os.path.dirname(__file__), 'data', 'ai_prompts_sent.json')
# Text with braces and percent signs: content is never filled in or formatted.
ODD = 'Tekst met {site}, {contribution}, {language} en 100%.'


class Client:
    def __init__(self):
        self.calls = []
        self.messages = self

    def create(self, **kw):
        self.calls.append(kw)
        if 'output_config' in kw:
            fields = kw['output_config']['format']['schema']['properties']
            values = {'suggested_criterion': 'none', 'conduct_verdict': 'none', 'conduct_rule': 'none'}
            text = json.dumps({n: values.get(n, False if f['type'] == 'boolean' else 'x') for n, f in fields.items()})
        else:
            text = 'EN: ' + kw['messages'][0]['content'].removeprefix('<source>\n').removesuffix('\n</source>')
        return SimpleNamespace(stop_reason='end_turn', content=[SimpleNamespace(type='text', text=text)])


def _sent(kw):
    return {'model': kw['model'], 'system': kw['system'], 'user': kw['messages'][0]['content']}


def _contributions(monkeypatch):
    """quality.judge_post: contributions and facts, in several languages."""
    out = {}
    thread = Thread(title_prefix='Moet de haven groener?', source_lang='en')
    db.session.add(thread)
    db.session.flush()
    first = Post(thread_id=thread.id, author_name='A', author_username='a', body='The harbour needs shore power.', source_lang='en', is_op=True)
    db.session.add(first)
    posts = {
        'english': dict(body='A new argument about jobs.', source_lang='en'),
        'dutch': dict(body='Een nieuw argument. ' + ODD, source_lang='nl'),
        'french': dict(body='Un argument.', source_lang='fr'),
        'fact': dict(body='Shore power cuts emissions.', source_lang='en', kind=FACT_KIND, fact_title='Shore power',
                     fact_direction='voor', fact_source='https://example.org/a', fact_type='onderzoek'),
        'fact-against': dict(body='Het kost geld.', source_lang='nl', kind=FACT_KIND, fact_title='Kosten',
                             fact_direction='tegen', fact_source='Jaarverslag, p. 3', fact_type='media'),
        'fact-neutral': dict(body='It exists.', source_lang='en', kind=FACT_KIND, fact_title='Exists',
                             fact_direction=None, fact_source=None),
    }
    made = {}
    for name, values in posts.items():
        made[name] = Post(thread_id=thread.id, author_name='A', author_username='a', **values)
        db.session.add(made[name])
        db.session.flush()
    db.session.commit()
    ids = [first.id] + [p.id for p in made.values()]
    try:
        for name, post in made.items():
            client = Client()
            monkeypatch.setattr(quality, '_client', lambda: client)
            assert quality.judge_post(post.id) is not None, name
            [call] = [kw for kw in client.calls if 'output_config' in kw]
            out[f'contribution {name}'] = _sent(call)
    finally:
        db.session.rollback()
        thread_id = thread.id
        quality.delete_for_posts(ids)
        Post.query.filter(Post.id.in_(ids)).delete(synchronize_session=False)
        Thread.query.filter_by(id=thread_id).delete(synchronize_session=False)
        content_i18n.delete_for('threads', [thread_id])
        db.session.commit()
    return out


def _items(monkeypatch):
    """quality.judge_item: an issue and a proposal (not saved: get returns them)."""
    issue = Issue(title='Cheaper homes?', intro=ODD, lang='en')
    dutch = Issue(title='Goedkopere huizen?', intro='Uitleg.', lang='nl')
    proposal = IssueProposal(statement='Build more', explanation=ODD, lang='de')
    monkeypatch.setattr(IssueProposal, 'issue', issue, raising=False)
    out = {}
    for name, kind, item in (('issue', 'issue', issue), ('issue dutch', 'issue', dutch),
                             ('proposal', 'proposal', proposal)):
        client = Client()
        with monkeypatch.context() as m:
            m.setattr(db.session, 'get', lambda model, key: item, raising=False)
            assert quality.judge_item(kind, 0, client=client) == 'none', name
        out[f'item {name}'] = _sent(client.calls[0])
    return out


def _translations():
    out = {}
    for kind in ('text', 'short'):
        client = Client()
        quality.translate_text('Hallo ' + ODD, 'fr', client=client, kind=kind)
        out[f'translation {kind}'] = _sent(client.calls[0])
    return out


def _area():
    client = Client()
    areas.determine(SimpleNamespace(title='Haven', intro=ODD), client)
    return {'area': _sent(client.calls[0])}


def _figures(monkeypatch):
    """The messages of the background figures, for every kind of round."""
    issue = SimpleNamespace(title='Haven', intro=ODD)
    monkeypatch.setattr(bf, '_text', lambda obj, name: (getattr(obj, name), 'EN ' + getattr(obj, name)))
    proposals = [SimpleNamespace(id=7, statement='Walstroom ' + ODD), SimpleNamespace(id=8, statement='Niets doen')]
    chart = SimpleNamespace(post=SimpleNamespace(fact_title='Emissions'), current_snapshot=None, source='owid',
                            slug='co2', post_id=0, entity_keys=['DEU'])
    hits = [owid.SearchHit(slug='co2-share', title='Share', subtitle='Sub', entities=['Germany', 'World'])]
    contexts = {
        'plain': dict(fixed=['DE', 'FR'], proposals=[]),
        'proposals': dict(fixed=['DE', 'FR'], proposals=proposals, named=['NL'], charts=[chart]),
        'new proposal': dict(fixed=['US', 'CN'], region='World', proposals=proposals, trigger='proposal',
                             proposal=proposals[0]),
        'request': dict(fixed=['DE'], trigger='request', question='Hoeveel? ' + ODD,
                        replaces=SimpleNamespace(fact_title='Old chart')),
        'area': dict(named=['NL'], area_countries=['NL', 'BE'], area_name='Europe', average_hint='the EU'),
    }
    out = {}
    for name, values in contexts.items():
        ctx = bf.Context(issue=issue, **values)
        out[f'figures terms {name}'] = bf.terms_prompt(ctx)
        for both in (False, True):
            rows = [bf._owid_candidate(hit) for hit in hits]
            out[f'figures selection {name}{" both" if both else ""}'] = bf.selection_prompt(ctx, rows, both)
        item = SimpleNamespace(parsed=SimpleNamespace(title='Share', subtitle='Sub'), slug='s', reason='Because')
        out[f'figures relevance {name}'] = bf.relevance_prompt(ctx, item)
    dim = SimpleNamespace(id='unit', label='Unit', values=[('PC', 'Percent'), ('N', 'Number')])
    out['figures dimension'] = bf.dimension_prompt({'eurostat:t': ([dim], 2010)},
                                                   {'eurostat:t': SimpleNamespace(title='Table')})
    for name in ('_TERMS_SYSTEM', '_TERMS_SYSTEM_BOTH', '_SELECTION_SYSTEM', '_SELECTION_SYSTEM_BOTH',
                 '_DIMENSION_SYSTEM', '_RELEVANCE_SYSTEM'):
        client = Client()
        bf._ask(client, bf.SELECTION_MODEL, getattr(bf, name), 'x', 10)
        out[f'figures {name}'] = _sent(client.calls[0])
    return out


def collect(monkeypatch):
    """{name: what was sent} for the active brand."""
    out = {}
    for part in (_contributions, _items, _figures):
        with monkeypatch.context() as m:
            out.update(part(m))
    return {**out, **_translations(), **_area()}


def everything(monkeypatch):
    out = {}
    for slug in ('gu', 'wp'):
        with tenants.activate(slug):
            out[slug] = collect(monkeypatch)
    return out
