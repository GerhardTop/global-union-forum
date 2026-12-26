"""The local view of Wikipolitics (step 3b, part F): the app as Wikipolitics
on this computer, on its own local SQLite database with neutral example
issues (each with a theme and an area, also a region), to look at its words,
themes and areas before it goes live. Run from flask_registration/:

    .venv/bin/python scripts/wikipolitics_lokaal.py            # http://localhost:5050
    .venv/bin/python scripts/wikipolitics_lokaal.py --poort 5051 --opnieuw

Only outside production: it stops on Render (RENDER set) and always uses its
own SQLite files in instance/ (never DATABASE_URL or another database from
the environment or .env), so it never touches a real database. The app never
imports this script (tests/test_wikipolitics_lokaal.py guards both).

Wikipolitics is served on localhost here (in production its domain is
wikipolitics.nl and it is not in the register yet). /_lokaal_inloggen logs
the browser in as the example moderator (also as /_as_admin, for the browser
checks of the tests); /_lokaal_uitloggen logs out. --opnieuw starts on a new
database. No AI and no mail: without a key nothing is sent.
"""
import argparse
import os
import sys
from datetime import datetime, timedelta

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # flask_registration/
INSTANCE = os.path.join(ROOT, 'instance')
MODERATOR = 'lokaal_moderator'


def check_environment(environ=None):
    """Stop when this runs in production (on Render)."""
    environ = os.environ if environ is None else environ
    if environ.get('RENDER') or environ.get('RENDER_SERVICE_ID'):
        raise SystemExit('The local view of Wikipolitics runs only on your own computer, never on Render.')


def local_environment(gu_file, wp_file, environ=None):
    """The environment of the local view: its own SQLite files, test secrets,
    no AI, no mail. Overwrites what .env or the shell set for these names."""
    environ = os.environ if environ is None else environ
    environ.update({
        'DATABASE_URL': f'sqlite:///{gu_file}', 'DATABASE_URL_WP': f'sqlite:///{wp_file}',
        'SECRET_KEY': 'local-only-gu', 'SECRET_KEY_WP': 'local-only-wp',
        'MULTITENANT': '1', 'ANTHROPIC_API_KEY': '', 'RESEND_API_KEY': 'fake',
        'GOOGLE_CLIENT_ID': 'fake', 'GOOGLE_CLIENT_SECRET': 'fake',
        'GOOGLE_CLIENT_ID_WP': 'fake', 'GOOGLE_CLIENT_SECRET_WP': 'fake',
    })
    return environ


def local_register():
    """gu as always, and Wikipolitics on localhost (its domain here)."""
    from dataclasses import replace
    from app import tenants
    return (tenants._code_source()[0],
            replace(tenants.wikipolitics(), primary_domain='localhost', other_domains=('127.0.0.1',)))


EXAMPLES = (
    # (title, introduction, theme, area, proposals)
    ('Hoe maken we wonen betaalbaar in Zwolle?',
     'Jonge gezinnen en starters vinden in Zwolle moeilijk een betaalbare woning. Wat kan de gemeente doen?',
     'wonen', {'area_scope': 'local', 'area_country': 'NL', 'area_place': 'Zwolle'},
     ('Bouw op elk nieuw terrein minstens een derde betaalbare huurwoningen.',
      'Geef starters voorrang bij nieuwbouw van de gemeente.')),
    ('Schoon water in de Waddenzee',
     'De Waddenzee ligt in drie landen. Hoe houden we het water schoon en de natuur gezond?',
     'klimaat', {'area_scope': 'district', 'area_district': 'Waddenzee'},
     ('Meet de waterkwaliteit op vaste plekken en maak de cijfers openbaar.',)),
    ('Kortere wachttijden in de zorg in Twente',
     'Wie in Twente een afspraak bij de specialist nodig heeft, wacht vaak lang. Waar ligt dat aan?',
     'zorg', {'area_scope': 'district', 'area_district': 'Twente'},
     ('Laat ziekenhuizen in de regio hun wachtlijsten samen plannen.',)),
    ('Kleinere klassen in het basisonderwijs',
     'Veel klassen in het basisonderwijs zijn groot. Wat betekent dat voor leerlingen en leraren?',
     'onderwijs', {'area_scope': 'country', 'area_country': 'NL'},
     ('Zet extra geld voor het onderwijs eerst in voor kleinere klassen.',)),
    ('Samenwerken tegen plastic in de oceanen',
     'Plastic in zee houdt zich niet aan grenzen. Hoe kunnen landen beter samenwerken?',
     'internationaal', {'area_scope': 'world'},
     ()),
)


def seed(db):
    """The example people and issues, once (idempotent: nothing when they exist)."""
    from app import areas, bcrypt, issue_proposals, issues
    from app.models import Issue, User

    def person(name, moderator=False):
        user = User.query.filter_by(username=name).first()
        if user is None:
            user = User(username=name, email=f'{name}@example.org', verified=True, is_admin=moderator,
                        password_hash=bcrypt.generate_password_hash('Lokaal1!ww').decode())
            user.set_role('moderator' if moderator else 'contributor')
            user.accept_rules()
            db.session.add(user)
            db.session.flush()
        return user
    moderator = person(MODERATOR, moderator=True)
    member = person('lokaal_lid')
    if Issue.query.filter_by(title=EXAMPLES[0][0]).first() is not None:
        return 0
    now = datetime.utcnow()
    made = 0
    for n, (title, intro, theme, area, proposals) in enumerate(EXAMPLES):
        form = dict(area)
        values, errors = areas.parse(form, member)
        assert not errors, (title, errors)
        start = now - timedelta(days=2 + n)
        issue = issues.create({'title': title, 'intro': intro, 'kind': 'online', 'theme': theme, **values,
                               'starts_at': start, 'adjust_starts_at': start + timedelta(days=21),
                               'vote_starts_at': start + timedelta(days=26),
                               'vote_ends_at': start + timedelta(days=33)},
                              moderator if n % 2 else member, lang='nl', now=start)
        db.session.flush()
        for statement in proposals:
            issue_proposals.create(issue, member if n % 2 else moderator, statement, lang='nl')
        made += 1
    db.session.commit()
    return made


def build_app(gu_file, wp_file):
    check_environment()
    local_environment(gu_file, wp_file)
    sys.path.insert(0, ROOT)
    os.chdir(ROOT)
    import app.quality as quality
    quality.schedule_judgement = lambda *a, **k: None   # no AI judgement of new posts
    from app import tenants
    tenants.set_source(local_register)
    from app import create_app, db
    app = create_app()
    app.config.update(WTF_CSRF_ENABLED=False, RATELIMIT_ENABLED=False)
    with app.app_context(), tenants.activate('wp'):
        from app import migrations
        migrations.migrate_current()
        seed(db)

    def log_in():
        from flask import redirect, request, session
        from app import sessions
        from app.models import User
        sessions.login(User.query.filter_by(username=MODERATOR).first())
        session['lang'] = request.args.get('lang', 'nl')
        return redirect('/')

    def log_out():
        from flask import redirect
        from flask_login import logout_user
        logout_user()
        return redirect('/')

    def first_issue():
        from flask import redirect, url_for
        from app.models import Issue
        return redirect(url_for('issues.show', issue_id=Issue.query.order_by(Issue.id).first().id))

    def ready():
        return wp_file

    app.add_url_rule('/_lokaal_inloggen', 'lokaal_inloggen', log_in)
    app.add_url_rule('/_as_admin', 'lokaal_as_admin', log_in)
    app.add_url_rule('/_lokaal_uitloggen', 'lokaal_uitloggen', log_out)
    app.add_url_rule('/_eerste_vraagstuk', 'lokaal_eerste_vraagstuk', first_issue)
    app.add_url_rule('/_ready', 'lokaal_ready', ready)
    return app


def main(argv=None):
    parser = argparse.ArgumentParser(description='The local view of Wikipolitics.')
    parser.add_argument('--poort', type=int, default=5050)
    parser.add_argument('--opnieuw', action='store_true', help='start on a new database')
    parser.add_argument('--map', default=INSTANCE, help='where the local databases are')
    args = parser.parse_args(argv)
    check_environment()
    os.makedirs(args.map, exist_ok=True)
    gu_file = os.path.join(args.map, 'lokaal_gu.sqlite3')
    wp_file = os.path.join(args.map, 'lokaal_wp.sqlite3')
    if args.opnieuw:
        for path in (gu_file, wp_file):
            if os.path.exists(path):
                os.remove(path)
    app = build_app(gu_file, wp_file)
    print(f'Wikipolitics: http://localhost:{args.poort}  (inloggen: /_lokaal_inloggen)')
    app.run(port=args.poort, use_reloader=False, threaded=True)


if __name__ == '__main__':
    main()
