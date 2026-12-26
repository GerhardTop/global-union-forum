"""The local view of Wikipolitics (step 3b, part F; step 4, part H): the app
as Wikipolitics on this computer, on its own local SQLite database, with the
same demo issues as wikipolitics.nl gets (app/brand_demo.py, made by the
migration) and the house style of design 2. Run from flask_registration/:

    .venv/bin/python scripts/wikipolitics_lokaal.py            # http://localhost:5050
    .venv/bin/python scripts/wikipolitics_lokaal.py --poort 5051 --opnieuw

Only outside production: it stops on Render (RENDER set) and always uses its
own SQLite files in instance/ (never DATABASE_URL or another database from
the environment or .env), so it never touches a real database. The app never
imports this script (tests/test_wikipolitics_lokaal.py guards both).

Wikipolitics is served on localhost here (in production its domain is
wikipolitics.nl). /_lokaal_inloggen logs the browser in as the local
moderator (also as /_as_admin, for the browser checks of the tests),
/_lokaal_lid as the local member; /_lokaal_uitloggen logs out;
/_vraagstuk/<n> opens the n-th demo issue. --opnieuw starts on a new
database. No AI, no mail and no Google, as on wikipolitics.nl.
"""
import argparse
import os
import sys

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
    })
    # Wikipolitics has no Google client (step 4): none here either.
    for name in ('GOOGLE_CLIENT_ID_WP', 'GOOGLE_CLIENT_SECRET_WP'):
        environ.pop(name, None)
    return environ


def local_register():
    """gu as always, and Wikipolitics on localhost (its domain here)."""
    from dataclasses import replace
    from app import tenants
    return (tenants._code_source()[0],
            replace(tenants.wikipolitics(), primary_domain='localhost', other_domains=('127.0.0.1',)))


MEMBER = 'lokaal_lid'


def seed(db):
    """The local moderator and member, once (the demo issues come from the
    migration, as on wikipolitics.nl). The number of accounts made."""
    from app import bcrypt
    from app.models import User
    made = 0
    for name, moderator in ((MODERATOR, True), (MEMBER, False)):
        if User.query.filter_by(username=name).first() is not None:
            continue
        user = User(username=name, email=f'{name}@example.org', verified=True, is_admin=moderator,
                    password_hash=bcrypt.generate_password_hash('Lokaal1!ww').decode())
        user.set_role('moderator' if moderator else 'contributor')
        user.accept_rules()
        db.session.add(user)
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

    def log_in(name=MODERATOR):
        from flask import redirect, request, session
        from app import sessions
        from app.models import User
        sessions.login(User.query.filter_by(username=name).first())
        session['lang'] = request.args.get('lang', 'nl')
        return redirect('/')

    def log_in_member():
        return log_in(MEMBER)

    def log_out():
        from flask import redirect
        from flask_login import logout_user
        logout_user()
        return redirect('/')

    def first_issue():
        from flask import redirect, url_for
        from app.models import Issue
        return redirect(url_for('issues.show', issue_id=Issue.query.order_by(Issue.id).first().id))

    def nth_issue(n):
        from flask import abort, redirect, url_for
        from app.models import Issue
        issue = Issue.query.order_by(Issue.id).offset(max(n - 1, 0)).first()
        if issue is None:
            abort(404)
        return redirect(url_for('issues.show', issue_id=issue.id))

    def ready():
        return wp_file

    app.add_url_rule('/_lokaal_inloggen', 'lokaal_inloggen', log_in)
    app.add_url_rule('/_as_admin', 'lokaal_as_admin', log_in)
    app.add_url_rule('/_lokaal_lid', 'lokaal_lid', log_in_member)
    app.add_url_rule('/_lokaal_uitloggen', 'lokaal_uitloggen', log_out)
    app.add_url_rule('/_vraagstuk/<int:n>', 'lokaal_vraagstuk', nth_issue)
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
