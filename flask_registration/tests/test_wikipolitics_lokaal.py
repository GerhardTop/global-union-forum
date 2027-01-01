"""Step 3b, parts D and F: the local view of Wikipolitics
(scripts/wikipolitics_lokaal.py), and the pages of Wikipolitics on the rules
of accessibility, contrast and narrow screens.

The local view runs only outside production: it stops on Render, always uses
its own SQLite files (never a database from the environment), and the app
never imports it. Its example issues each have a theme and an area, also a
region. In the browser no page of Wikipolitics is wider than 320px."""
import json
import os
import subprocess
import sys
import time
import urllib.request

import pytest

from app import db as _db, tenants
from app.models import District, Issue, User
from tests.test_accessibility import _report, problems
from tests.test_mobile_overflow import HERE, PROJECT, _free_port, _playwright_node_path
from tests.test_themes import _client, _fresh_g

SCRIPT = os.path.join(PROJECT, 'scripts', 'wikipolitics_lokaal.py')
sys.path.insert(0, os.path.join(PROJECT, 'scripts'))
import wikipolitics_lokaal as lokaal  # noqa: E402

WP = 'http://wikipolitics.nl'


# ── only outside production ───────────────────────────────────────────────

@pytest.mark.parametrize('name', ['RENDER', 'RENDER_SERVICE_ID'])
def test_it_stops_on_render(name):
    with pytest.raises(SystemExit):
        lokaal.check_environment({name: 'true'})
    lokaal.check_environment({})   # on your own computer it runs


def test_it_never_uses_a_database_from_the_environment(tmp_path):
    environ = {'DATABASE_URL': 'postgresql://user:pw@db.example/prod', 'DATABASE_URL_WP': 'postgresql://x/wp',
               'SECRET_KEY': 'real', 'ANTHROPIC_API_KEY': 'real', 'MULTITENANT': ''}
    lokaal.local_environment(tmp_path / 'gu.sqlite3', tmp_path / 'wp.sqlite3', environ)
    assert environ['DATABASE_URL'] == f'sqlite:///{tmp_path / "gu.sqlite3"}'
    assert environ['DATABASE_URL_WP'] == f'sqlite:///{tmp_path / "wp.sqlite3"}'
    assert environ['SECRET_KEY'] != 'real' and environ['ANTHROPIC_API_KEY'] == '' and environ['MULTITENANT'] == '1'


def test_the_app_never_imports_it():
    for folder, _dirs, files in os.walk(os.path.join(PROJECT, 'app')):
        for name in files:
            if name.endswith(('.py', '.html')):
                with open(os.path.join(folder, name), encoding='utf-8') as f:
                    assert 'wikipolitics_lokaal' not in f.read(), name


def test_the_local_register():
    gu, wp = lokaal.local_register()
    assert gu == tenants._code_source()[0]
    assert wp.slug == 'wp' and wp.primary_domain == 'localhost' and wp.other_domains == ('127.0.0.1',)
    assert wp.database_env == 'DATABASE_URL_WP' and wp.secret_env == 'SECRET_KEY_WP'


def test_the_local_view_has_the_demo_of_wikipolitics(app, wikipolitics):
    """Step 4 (H): the same demo issues as wikipolitics.nl (made by the
    migration), and only the local moderator and member besides."""
    from tests.conftest import remove_users
    with app.app_context(), tenants.activate('wp'):
        try:
            assert lokaal.seed(_db) == 2
            assert lokaal.seed(_db) == 0   # once
            demo = Issue.query.filter(Issue.title.like('%(demo)')).all()
            assert len(demo) == 8
            assert all(issue.theme for issue in demo)
            assert {issue.area_scope for issue in demo} == {'local', 'district', 'country', 'world'}
            assert {issue.phase for issue in demo} == {'feiten', 'bijstellen', 'stemmen'}
            assert all(_db.session.get(District, i.area_district_id) for i in demo if i.area_scope == 'district')
        finally:
            _db.session.rollback()
            ids = [u.id for u in User.query.filter(User.username.in_([lokaal.MODERATOR, lokaal.MEMBER]))]
            remove_users(ids)


def test_the_local_view_has_no_google_for_wikipolitics():
    environ = lokaal.local_environment('gu.sqlite3', 'wp.sqlite3',
                                       {'GOOGLE_CLIENT_ID_WP': 'x', 'GOOGLE_CLIENT_SECRET_WP': 'y'})
    assert 'GOOGLE_CLIENT_ID_WP' not in environ and 'GOOGLE_CLIENT_SECRET_WP' not in environ


# ── accessibility and contrast with Wikipolitics ──────────────────────────

@pytest.mark.parametrize('lang', ['nl', 'en'])
def test_the_pages_of_wikipolitics_by_the_rules(app, wikipolitics, lang):
    from app import districts, issue_proposals, issues
    from tests.conftest import remove_users
    from tests.test_tenant_isolation import _user
    with tenants.activate('wp'):
        member = _user(_db)
        moderator = _user(_db)
        moderator.role = 'moderator'
        _db.session.commit()
        district = districts.get_or_create('Toegankelijk Twente')
        issue = issues.create({'title': 'Toegankelijke regio', 'intro': 'Uitleg.', 'kind': 'online',
                               'area_scope': 'district', 'area_district_id': district.id, 'theme': 'zorg'}, member)
        _db.session.flush()
        proposal = issue_proposals.create(issue, member, 'Een aanbeveling.')
        _db.session.commit()
        ids = {'member': member.id, 'moderator': moderator.id, 'issue': issue.id, 'proposal': proposal.id,
               'district': district.id}
        # Step 4 (H): the demo issues too, in their phases.
        demo = [i.id for i in Issue.query.filter(Issue.title.like('%(demo)')).order_by(Issue.id)]
        assert len(demo) == 8
    try:
        common = ['/', '/gesprekken', f'/gesprekken?gebied=district&regio={ids["district"]}',
                  f'/vraagstuk/{ids["issue"]}', f'/vraagstuk/{ids["issue"]}/voorstel/{ids["proposal"]}',
                  '/faq', '/about', '/privacy', *[f'/vraagstuk/{i}' for i in demo]]
        found = {}
        for who, paths in ((None, common), (ids['member'], common + ['/gesprekken/nieuw']),
                           (ids['moderator'], ['/moderator', '/moderator/regios'])):
            client = _client(app, who, lang=lang)
            for path in paths:
                _fresh_g()
                response = client.get(path, base_url=WP)
                assert response.status_code == 200, (path, response.status_code)
                for problem in problems(response.get_data(as_text=True)):
                    found.setdefault(f'{who} {path}', []).append(problem)
        assert found == {}, _report(found)
    finally:
        with tenants.activate('wp'):
            _db.session.rollback()
            remove_users([ids['member'], ids['moderator']])


def test_the_palette_of_wikipolitics_has_enough_contrast(app, wikipolitics):
    from tests.test_contrast import contrast
    tenants.check_palettes(app)   # stops the start under WCAG AA
    tokens = tenants.palette_tokens(tenants.wikipolitics().settings['COLORS'])
    for name in ('--gu-action', '--gu-link', '--gu-link-hover', '--gu-accent-ink'):
        assert contrast(tokens[name], '#ffffff') >= 4.5, name
    assert tokens['--gu-action'] == '#1b45d6' and tokens['--gu-highlight'] == '#ffd21f'
    # The yellow is never text: on white it has too little contrast, dark text on it enough.
    assert contrast(tokens['--gu-highlight'], '#ffffff') < 3 <= 4.5 <= contrast('#14203a', tokens['--gu-highlight'])
    for name in ('--gu-ink', '--gu-link'):
        assert contrast(tokens[name], tokens['--gu-surface']) >= 4.5, name


# ── narrow screens: the local view in the browser ─────────────────────────

# Step 4 (H): every demo issue (three phases), the about and privacy pages.
WP_PAGES = ['/', '/gesprekken', '/gesprekken?gebied=district', '/gesprekken/nieuw', '/_eerste_vraagstuk',
            *[f'/_vraagstuk/{n}' for n in range(1, 7)],
            '/moderator', '/moderator/regios', '/faq', '/about', '/privacy']


def _ready(base, token, proc):
    for _ in range(120):
        if proc.poll() is not None:
            return False
        try:
            request = urllib.request.Request(base.replace('localhost', '127.0.0.1') + '/_ready',
                                             headers={'Host': base.split('//', 1)[1]})
            with urllib.request.urlopen(request, timeout=2) as resp:
                if resp.read().decode() == token:
                    return True
        except OSError:
            pass
        time.sleep(0.5)
    return False


@pytest.fixture(scope='module')
def local_view(tmp_path_factory):
    yield from _local_view(tmp_path_factory)


@pytest.fixture(scope='module')
def local_view_six(tmp_path_factory):
    """The same with the final vote as a phase of its own (FINAL_VOTE_PHASE)."""
    yield from _local_view(tmp_path_factory, FINAL_VOTE_PHASE='1')


def _local_view(tmp_path_factory, **extra):
    node_path = _playwright_node_path()
    if node_path is None:
        if os.environ.get('GUF_REQUIRE_BROWSER') == '1':
            pytest.fail('node with the playwright package is not available (GUF_REQUIRE_BROWSER=1)')
        pytest.skip('node with the playwright package is not available')
    env = {k: v for k, v in os.environ.items() if k not in ('RENDER', 'RENDER_SERVICE_ID', 'GUF_ENV')}
    env.update(extra)
    proc = None
    for _attempt in range(3):
        port, folder = _free_port(), tmp_path_factory.mktemp('wplocal')
        proc = subprocess.Popen([sys.executable, SCRIPT, '--poort', str(port), '--map', str(folder)], cwd=PROJECT,
                                env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        base = f'http://localhost:{port}'
        if _ready(base, str(folder / 'lokaal_wp.sqlite3'), proc):
            break
        proc.terminate()
        proc.wait(timeout=10)
    else:
        pytest.fail('the local view of Wikipolitics did not start')
    try:
        yield base, node_path
    finally:
        proc.terminate()
        proc.wait(timeout=10)


@pytest.mark.parametrize('lang', ['nl', 'en'])
def test_no_page_of_wikipolitics_is_wider_than_320px(local_view, lang):
    base, node_path = local_view
    run = subprocess.run(['node', os.path.join(HERE, 'browser', 'overflow.js'), base, lang, *WP_PAGES],
                         env={**os.environ, 'NODE_PATH': node_path}, capture_output=True, text=True, timeout=300)
    assert run.returncode == 0, run.stderr
    result = json.loads(run.stdout)
    assert {path: r['status'] for path, r in result.items()} == {path: 200 for path in WP_PAGES}
    too_wide = {path: r for path, r in result.items() if r['html'] > 320 or r['body'] > 320}
    assert too_wide == {}


@pytest.mark.parametrize('lang', ['nl', 'de', 'ja'])
def test_the_photos_on_about_are_as_high_as_the_text(local_view, lang):
    """Next to each other (from 840px) the photos are as high as the title and
    the introduction, however the text wraps; on a narrow screen they are
    under the text at their own size."""
    base, node_path = local_view
    run = subprocess.run(['node', os.path.join(HERE, 'browser', 'about_hero.js'), base, lang,
                          '390', '768', '840', '1024', '1100', '1280', '1440'],
                         env={**os.environ, 'NODE_PATH': node_path}, capture_output=True, text=True, timeout=120)
    assert run.returncode == 0, run.stderr
    for width, r in json.loads(run.stdout).items():
        assert r['beside'] == (int(width) >= 840), (width, r)
        if r['beside']:
            assert abs(r['photos'] - r['text']) <= 1, (width, r)
        else:
            assert r['photos'] > 240, (width, r)


@pytest.mark.parametrize('width', [320, 375, 768, 1280])
def test_the_phase_bar_with_six_phases(local_view_six, width):
    """Every name of the six phases stays on the screen and clear of the next one, in every language."""
    import config
    base, node_path = local_view_six
    run = subprocess.run(['node', os.path.join(HERE, 'browser', 'final_vote.js'), base, str(width),
                          ','.join(config.ENABLED_LANGUAGES), '/_vraagstuk/1'],
                         env={**os.environ, 'NODE_PATH': node_path}, capture_output=True, text=True, timeout=300)
    assert run.returncode == 0, run.stderr
    out = json.loads(run.stdout)
    assert len(out['bars']) == len(config.ENABLED_LANGUAGES)
    assert {k: b for k, b in out['bars'].items() if b['steps'] != 6 or b['cut'] or b['clash']} == {}
    assert {k: w for k, w in out['overflow'].items() if w > width} == {}
