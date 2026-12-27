"""Step 3b, part B: the themes of a brand (THEMES, app/themes.py).

A brand without themes (gu) shows nothing of themes. Wikipolitics has six;
a choice is required in New issue (also inside an event), and can be changed
where the area is changed, with the same rights. The theme shows on the
issue and in the list; Have your say filters on it with ?thema=<code>,
together with the other filters; an unknown code is no filter. An issue with
a code the brand no longer has keeps working and shows no theme."""
import html
import re
import uuid

import pytest
from flask import g

from app import db as _db, issues, tenants, themes
from app.models import Issue
from tests.test_issue_polish import _schedule, make_user  # noqa: F401  (fixture)

WP = 'http://wikipolitics.nl'
GU = 'http://localhost'


def _tag():
    return 't' + uuid.uuid4().hex[:10]


def _fresh_g():
    for key in list(vars(g)):
        g.pop(key, None)


def _client(app, user=None, base=WP, lang='nl'):
    brand = 'wp' if base == WP else 'gu'
    client = app.test_client()
    with client.session_transaction(base_url=base, environ_overrides={tenants.ENVIRON_KEY: brand}) as s:
        s['lang'] = lang
        if user is not None:
            s['_user_id'] = str(user)
            s['_fresh'] = True
    return client


def _get(client, path, base=WP):
    _fresh_g()
    response = client.get(path, base_url=base)
    assert response.status_code == 200, (path, response.status_code)
    return html.unescape(response.get_data(as_text=True))


def _post(client, path, data, base=WP):
    _fresh_g()
    return client.post(path, base_url=base, data=data)


@pytest.fixture()
def people(app, wikipolitics):
    """In Wikipolitics: a contributor, an admin and an organiser of events."""
    from tests.conftest import remove_users
    from tests.test_tenant_isolation import _user
    made = {}
    with tenants.activate('wp'):
        made['member'] = _user(_db).id
        moderator = _user(_db, admin=True)   # may open the manage page of every issue
        organiser = _user(_db)
        organiser.can_organise_events = True
        _db.session.commit()
        made['moderator'], made['organiser'] = moderator.id, organiser.id
    yield made
    with tenants.activate('wp'):
        _db.session.rollback()
        remove_users(list(made.values()))


def _issue(user_id, title, theme=None, **values):
    from app.models import User
    issue = issues.create({'title': title, 'intro': 'Uitleg.', 'kind': 'online', 'area_scope': 'world',
                           'theme': theme, **values}, _db.session.get(User, user_id))
    _db.session.commit()
    from types import SimpleNamespace
    return SimpleNamespace(id=issue.id, title=issue.title)


def _form(title, **over):
    return {'title': title, 'intro': 'Uitleg.', 'kind': 'online', 'area_scope': 'world', **_schedule(), **over}


WP_THEMES_NL = [('wonen', 'Wonen'), ('onderwijs', 'Onderwijs'), ('zorg', 'Zorg en welzijn'),
                ('klimaat', 'Klimaat en energie'), ('werk', 'Werk en inkomen'), ('verkeer', 'Verkeer en vervoer'),
                ('veiligheid', 'Veiligheid'), ('natuur', 'Natuur, landbouw en voedsel'),
                ('economie', 'Economie en geld'), ('migratie', 'Migratie en samenleven'),
                ('digitaal', 'Digitaal en privacy'), ('democratie', 'Democratie en bestuur'),
                ('internationaal', 'Internationale samenwerking'), ('openbare-ruimte', 'Openbare ruimte'),
                ('jeugd', 'Jeugd en gezin'), ('cultuur', 'Cultuur en sport'), ('recht', 'Recht en justitie'),
                ('defensie', 'Defensie'), ('ruimte-water', 'Ruimte en water'), ('anders', 'Iets heel anders ...')]


def test_the_themes_of_wikipolitics(app, wikipolitics):
    with app.app_context(), tenants.activate('wp'):
        _fresh_g()
        from app import i18n
        with i18n.force('nl'):
            # Twenty themes since 27 December 2026; the codes of the first six stayed, 'anders' is last.
            assert themes.choices() == WP_THEMES_NL
    with app.app_context(), tenants.activate('gu'):
        assert not themes.enabled() and themes.choices() == [] and themes.label('wonen') == ''


def test_gu_shows_nothing_of_themes(app, make_user):
    with tenants.activate('gu'):
        user_id = make_user().id
    client = _client(app, user_id, GU)
    for path in ('/gesprekken', '/gesprekken/nieuw'):
        page = _get(client, path, GU)
        assert 'name="theme"' not in page and 'name="thema"' not in page and 'Thema' not in page, path
    title = f'Gu {_tag()}'
    assert _post(client, '/gesprekken/nieuw', _form(title, theme='wonen'), GU).status_code in (302, 303)
    with tenants.activate('gu'):
        issue = Issue.query.filter_by(title=title).one()
        assert issue.theme is None   # the form value of a brand without themes is never stored
        issue_id = issue.id
    assert _post(client, f'/vraagstuk/{issue_id}/thema', {'theme': 'wonen'}, GU).status_code == 404
    with tenants.activate('gu'):
        assert issues.overview_args({'thema': 'wonen'})['thema'] == ''   # no filter on gu


def test_a_theme_is_required_in_new_issue(app, people):
    client = _client(app, people['member'])
    page = _get(client, '/gesprekken/nieuw')
    field = page.split('<label for="theme">')[1].split('</select>')[0]
    assert field.startswith('Thema</label>')
    assert re.findall(r'<option value="([\w-]*)"', field) == [''] + [code for code, _name in WP_THEMES_NL]
    title = f'Woningen {_tag()}'
    assert _post(client, '/gesprekken/nieuw', _form(title)).status_code == 303
    with tenants.activate('wp'):
        assert Issue.query.filter_by(title=title).count() == 0
    assert 'Kies een thema.' in _get(client, '/gesprekken/nieuw')
    assert _post(client, '/gesprekken/nieuw', _form(title, theme='geen-thema')).status_code == 303
    with tenants.activate('wp'):
        assert Issue.query.filter_by(title=title).count() == 0
    assert _post(client, '/gesprekken/nieuw', _form(title, theme='wonen')).status_code in (302, 303)
    with tenants.activate('wp'):
        assert Issue.query.filter_by(title=title).one().theme == 'wonen'


def test_a_theme_is_required_inside_an_event_too(app, people):
    from app import events
    from app.models import User
    from tests.test_events_manage import _FakeForm, _form as _event_form
    with tenants.activate('wp'):
        values, errors = events.parse_form(_FakeForm(_event_form(name=f'Avond {_tag()}')))
        assert not errors, errors
        event = events.create(values, _db.session.get(User, people['organiser']), lang='nl')
        _db.session.commit()
        code = event.code
    client = _client(app, people['organiser'])
    page = _get(client, f'/gesprekken/nieuw?event={code}')
    assert '<label for="theme">Thema</label>' in page
    title = f'Event {_tag()}'
    data = {'title': title, 'intro': 'Uitleg.', 'area_scope': 'world'}
    assert _post(client, f'/gesprekken/nieuw?event={code}', data).status_code == 303
    with tenants.activate('wp'):
        assert Issue.query.filter_by(title=title).count() == 0
    _post(client, f'/gesprekken/nieuw?event={code}', dict(data, theme='zorg'))
    with tenants.activate('wp'):
        issue = Issue.query.filter_by(title=title).one()
        assert issue.theme == 'zorg' and issue.event_id == event.id


def test_the_theme_shows_on_the_issue_and_in_the_list_and_filters(app, people):
    tag = _tag()
    with tenants.activate('wp'):
        housing = _issue(people['member'], f'Huizen {tag}', 'wonen')
        climate = _issue(people['member'], f'Klimaat {tag}', 'klimaat', area_scope='country', area_country='NL')
        _issue(people['member'], f'Geen {tag}')
    client = _client(app)
    assert 'Wonen' in _get(client, f'/vraagstuk/{housing.id}').split('gu-cockpit__by')[1].split('</p>')[0]
    listed = _get(client, f'/gesprekken?q={tag}')
    assert '<label for="issueTheme">Thema</label>' in listed and re.search(r'id="issueTheme"[^>]*>\s*<option value="">Alle</option>', listed)
    row = listed.split(f'Huizen {tag}')[1].split('</li>')[0]
    assert '<span>Wonen</span>' in row
    for query, expected in ((f'q={tag}&thema=wonen', {f'Huizen {tag}'}),
                            (f'q={tag}&thema=klimaat&gebied=country&land=NL', {f'Klimaat {tag}'}),
                            (f'q={tag}&thema=wonen&gebied=country&land=NL', set()),
                            (f'q={tag}&thema=onbekend', {f'Huizen {tag}', f'Klimaat {tag}', f'Geen {tag}'})):
        page = _get(client, f'/gesprekken?{query}')
        found = {t for t in (f'Huizen {tag}', f'Klimaat {tag}', f'Geen {tag}') if t in page}
        assert found == expected, query
    assert 'value="wonen" selected' in _get(client, f'/gesprekken?q={tag}&thema=wonen')


def test_a_theme_the_brand_no_longer_has_keeps_working(app, people):
    with tenants.activate('wp'):
        issue = _issue(people['member'], f'Oud {_tag()}', 'wonen')
        _db.session.get(Issue, issue.id).theme = 'oud-thema'   # a code the brand no longer has
        _db.session.commit()
    client = _client(app)
    page = _get(client, f'/vraagstuk/{issue.id}')
    assert 'oud-thema' not in page.split('gu-cockpit__by')[1].split('</p>')[0]
    assert 'oud-thema' not in _get(client, f'/gesprekken?q={issue.title.split()[1]}')


def test_the_theme_is_changed_where_the_area_is_changed(app, people):
    with tenants.activate('wp'):
        issue = _issue(people['member'], f'Wijzig {_tag()}', 'wonen')
    moderator = _client(app, people['moderator'])
    page = _get(moderator, f'/moderator/vraagstuk/{issue.id}/beheer')
    assert 'id="thema"' in page and 'value="wonen" selected' in page
    assert _post(moderator, f'/vraagstuk/{issue.id}/thema', {'theme': 'onbekend'}).status_code == 303
    assert 'Kies een thema.' in _get(moderator, f'/moderator/vraagstuk/{issue.id}/beheer')
    assert _post(moderator, f'/vraagstuk/{issue.id}/thema', {'theme': 'zorg'}).status_code == 303
    with tenants.activate('wp'):
        assert _db.session.get(Issue, issue.id).theme == 'zorg'
    # Someone who may not change the area may not change the theme either.
    member = _client(app, people['member'])
    assert _post(member, f'/vraagstuk/{issue.id}/thema', {'theme': 'wonen'}).status_code == 403
    with tenants.activate('wp'):
        _db.session.expire_all()
        assert _db.session.get(Issue, issue.id).theme == 'zorg'
