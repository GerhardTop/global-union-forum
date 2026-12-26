"""The checks of the platform (27 December 2026): each database at Neon wakes
at most once an hour without visitors.

- uptime.yml (every 15 minutes, scripts/ci/uptime_check.sh): GET /livez on
  every domain, the domains from GET /intern/domeinen. Both are answered in
  HostCheck, before the database: not one query.
- tik.yml (every hour): the tick, then, also when the tick failed, the check
  with the databases (scripts/ci/health_check.sh: /health/all and /health of
  every other brand) in the same run.
"""
import os
import re
import subprocess

import pytest

from app import tenants
from tests.conftest import WP
from tests.test_livez import no_database  # noqa: F401  (fixture)

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SCRIPTS = os.path.join(ROOT, 'flask_registration', 'scripts', 'ci')
SECRET = 'tik-geheim-domeinen'
GU = 'https://globalunionforum.org'
AUTH = {'Authorization': f'Bearer {SECRET}'}


def _workflow(name):
    with open(os.path.join(ROOT, '.github', 'workflows', name), encoding='utf-8') as f:
        return f.read()


def test_the_domains_without_the_database(app, monkeypatch, no_database):
    monkeypatch.setenv('TICK_SECRET', SECRET)
    client = app.test_client()
    resp = client.get('/intern/domeinen', base_url=GU, headers=AUTH)
    assert resp.status_code == 200 and 'Set-Cookie' not in resp.headers
    assert resp.headers['Cache-Control'] == 'no-store'
    assert resp.get_json() == {'brands': [{'slug': 'gu', 'domain': 'globalunionforum.org', 'broken': False}]}
    assert no_database == []


def test_the_domains_of_two_brands_and_a_broken_one(app, wikipolitics, monkeypatch, no_database):
    monkeypatch.setenv('TICK_SECRET', SECRET)
    client = app.test_client()
    expected = [{'slug': 'gu', 'domain': 'globalunionforum.org', 'broken': False},
                {'slug': 'wp', 'domain': 'wikipolitics.nl', 'broken': False}]
    assert client.get('/intern/domeinen', base_url=GU, headers=AUTH).get_json() == {'brands': expected}
    monkeypatch.setitem(tenants._broken, 'wp', 'ConnectionError')
    expected[1]['broken'] = True
    assert client.get('/intern/domeinen', base_url=GU, headers=AUTH).get_json() == {'brands': expected}
    assert no_database == []


@pytest.mark.parametrize('base, headers, status', [
    (GU, {}, 403), (GU, {'Authorization': 'Bearer wrong'}, 403), (WP, AUTH, 404),
    ('https://www.globalunionforum.org', AUTH, 404), ('https://unknown.example', AUTH, 404)])
def test_only_the_main_domain_with_the_secret(app, wikipolitics, monkeypatch, base, headers, status):
    monkeypatch.setenv('TICK_SECRET', SECRET)
    resp = app.test_client().get('/intern/domeinen', base_url=base, headers=headers)
    assert resp.status_code == status and 'brands' not in resp.get_data(as_text=True)


def test_without_a_secret_in_the_app_nobody_gets_the_list(app, monkeypatch):
    monkeypatch.delenv('TICK_SECRET', raising=False)
    assert app.test_client().get('/intern/domeinen', base_url=GU, headers={'Authorization': 'Bearer '}).status_code == 403


def test_the_uptime_workflow_uses_no_database():
    wf = _workflow('uptime.yml')
    assert "- cron: '*/15 * * * *'" in wf
    assert 'run: flask_registration/scripts/ci/uptime_check.sh' in wf
    assert 'TICK_SECRET: ${{ secrets.TICK_SECRET }}' in wf
    with open(os.path.join(SCRIPTS, 'uptime_check.sh'), encoding='utf-8') as f:
        script = f.read()
    assert '/livez' in script and '/health' not in script.split('set -u', 1)[1]


def test_the_database_check_is_the_last_step_of_the_tick():
    wf = _workflow('tik.yml')
    assert re.findall(r"- cron: '([^']+)'", wf) == ['7 * * * *']   # one schedule
    steps = wf.split('    steps:\n', 1)[1]
    last = steps.rsplit('      - ', 1)[1]
    assert last.startswith('name: Controle met database')
    assert 'if: always()' in last and 'run: flask_registration/scripts/ci/health_check.sh' in last
    # Well within the job: the step has its own limit, the checks run side by side.
    job = int(re.search(r'^    timeout-minutes: (\d+)$', wf, re.M).group(1))
    step_limits = [int(m) for m in re.findall(r'^        timeout-minutes: (\d+)$', wf, re.M)]
    assert sum(step_limits) + 5 <= job
    with open(os.path.join(SCRIPTS, 'health_check.sh'), encoding='utf-8') as f:
        script = f.read()
    assert '/health/all' in script and '&' in script and 'wait' in script


def test_the_scripts_are_valid_bash():
    for name in ('checks.sh', 'uptime_check.sh', 'health_check.sh'):
        path = os.path.join(SCRIPTS, name)
        assert subprocess.run(['bash', '-n', path]).returncode == 0, name
        if name != 'checks.sh':
            assert os.access(path, os.X_OK), name
