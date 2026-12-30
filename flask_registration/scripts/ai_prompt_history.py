"""Add the prompts that changed to the history (app/data/ai_prompts_history.json),
with today's date. Run from flask_registration/ after changing a prompt:

    .venv/bin/python scripts/ai_prompt_history.py

Every brand counts, with the optional tasks on (tests/test_ai_prompts.py checks
the same). It never changes or removes an earlier version."""
import json
import os
import sys
from datetime import date

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)


def current(app):
    """{key: text} of every part of every brand, with and without Eurostat."""
    from app import ai_prompts, tenants
    found, before = {}, {name: app.config.get(name) for name in ('BACKGROUND_FIGURES', 'EUROSTAT_FIGURES', 'MULTITENANT')}
    try:
        app.config.update(BACKGROUND_FIGURES=True, MULTITENANT=True)
        for tenant in tenants.all_tenants():
            for eurostat in (False, True):
                app.config['EUROSTAT_FIGURES'] = eurostat
                with app.app_context(), tenants.activate(tenant.slug):
                    found.update({part.key: part.text for task in ai_prompts.tasks() for part in task.parts})
    finally:
        app.config.update(before)
    return found


def add(app, today=None):
    """The keys that got a new version."""
    from app import ai_prompts
    with open(ai_prompts.HISTORY, encoding='utf-8') as f:
        rows = json.load(f)
    changed = []
    for key, text in sorted(current(app).items()):
        versions = rows.setdefault(key, [])
        if not versions or versions[-1]['text'] != text.split('\n'):
            versions.append({'date': (today or date.today()).isoformat(), 'text': text.split('\n')})
            changed.append(key)
    if changed:
        with open(ai_prompts.HISTORY, 'w', encoding='utf-8') as f:
            json.dump(rows, f, ensure_ascii=False, indent=1, sort_keys=True)
            f.write('\n')
        ai_prompts.history.cache_clear()
    return changed


if __name__ == '__main__':
    import tempfile
    # Only the texts in the code are read: an empty database of its own, never the real one.
    os.environ.update(DATABASE_URL=f'sqlite:///{tempfile.mkdtemp()}/prompts.sqlite3', GUF_ENV='test', MULTITENANT='')
    os.environ.setdefault('SECRET_KEY', 'local-only')
    from app import create_app
    print('\n'.join(add(create_app())) or 'No prompt changed.')
