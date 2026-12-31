"""
Beheer-commando's voor de flask CLI.

    flask --app run reset-content              # dry-run: toont alleen wat er zou gebeuren
    flask --app run reset-content --list-users # idem, plus de te verwijderen accounts
    flask --app run reset-content --execute    # verwijdert echt (vraagt om bevestiging)
    flask --app run reset-for-test --keep-username gt01 --keep-username gt021
                                               # dry-run: per table now, gone, kept
    flask --app run reset-for-test --keep-username gt01 --execute   # deletes (asks for the database name)
    flask --app run seed-test-issues           # the two demo issues for a test with real users
    flask --app run remove-issue TEST          # dry-run: toont vraagstukken waarvan de titel met TEST begint
    flask --app run remove-issue TEST --execute  # verwijdert ze echt (vraagt om bevestiging)
    flask --app run rechten beheerder <e-mail> # rights: admin (asks for confirmation; app/rights.py)
    flask --app run rechten moderator <e-mail> # rights: moderator
    flask --app run rechten intrekken <e-mail> # rights: back to member (never the last admin)
    flask --app run rechten logboek            # the last changes of rights
    flask --app run tenants list               # the brands (no passwords or addresses)
    flask --app run migreren --alle            # migrate every brand (before a deploy)

Every command works as one brand: add --tenant <slug> after the command
(default gu). reset-content and reset-for-test require it, and ask to type
the slug again before they delete.

reset-content verwijdert alle gebruikers en alle content, behalve:
  * adminaccounts: is_admin in de database;
  * de demo-accounts uit _seed_forum() (DEMO_USER_EMAILS in app/routes/forum.py)
    en de demo-draden en -berichten (is_demo).

Draden hebben geen auteur-kolom, dus "door gebruikers gemaakte content" is:
elke niet-demo-draad, elk niet-demo-bericht (ook echte reacties in een
demo-draad, en berichten van de admin), elk eens/oneens-signaal en elke
kwaliteitsbeoordeling op zo'n bericht, en wat van een verwijderde gebruiker
is. De rate-limit-tellers blijven staan.

Alles gebeurt in één transactie; bij een fout wordt niets verwijderd.
Geüploade afbeeldingen (static/uploads) staan op de schijf van de server,
niet in de database; het commando telt ze alleen.
"""
import click
from sqlalchemy import false, func, or_
from sqlalchemy import select as sa_select
from app import tenants


def register_cli(app):
    app.cli.add_command(reset_content)
    app.cli.add_command(reset_for_test)
    app.cli.add_command(seed_test_issues)
    app.cli.add_command(proposals_tick)
    app.cli.add_command(seed_demo_issues)
    app.cli.add_command(seed_demo_voorbeeld)
    app.cli.add_command(remove_issue)
    app.cli.add_command(background_figures_trial)
    app.cli.add_command(determine_areas)
    app.cli.add_command(background_figures_example)
    app.cli.add_command(eurostat_catalog_refresh)
    app.cli.add_command(check_translations)
    app.cli.add_command(redo_short_translations)
    app.cli.add_command(rights_group)
    app.cli.add_command(fill_monthly_metrics)
    app.cli.add_command(tenants_group)
    app.cli.add_command(migrate_command)
    # Every command works as one brand (--tenant, default gu; the deleting
    # commands require it): app/tenants.py.
    tenants.add_tenant_option(app.cli)


@click.command('migreren')
@click.option('--alle', 'all_brands', is_flag=True, help='Every brand that is on (else the one of --tenant).')
def migrate_command(all_brands):
    """Migrate the database of a brand (or of all): tables, columns,
    backfills, demo content where the brand has it, the rate limit table.
    Exits with a code other than 0 when a brand fails."""
    from app import migrations
    # --alle: the brands that are on (with MULTITENANT off only gu, so a brand
    # without its database in the environment never stops the deploy).
    from flask import current_app
    slugs = [t.slug for t in tenants.started(current_app)] if all_brands else [tenants.slug()]
    failed = migrations.run(slugs, echo=click.echo)
    if failed:
        raise click.ClickException(f'Migrating failed for: {", ".join(failed)}')


@click.group('tenants')
def tenants_group():
    """The brands of this installation."""


@tenants_group.command('list')
def tenants_list():
    """Every brand: slug, domains, its own settings, and whether a database
    and a secret are set (never their values)."""
    for row in tenants.describe():
        click.echo(f"{row['slug']}: {', '.join(row['domains'])}")
        click.echo(f"  settings: {', '.join(row['settings']) or '-'}")
        click.echo(f"  database: {'set' if row['database'] else 'missing'}; "
                   f"secret: {'set' if row['secret'] else 'missing'}"
                   + ('; did not start' if row['broken'] else ''))


@click.command('maandcijfers-vullen')
def fill_monthly_metrics():
    """Fill the monthly figures (app/metrics.py) of every finished month since
    the start, for each figure that can be derived from dates in the
    database. Page views cannot: they stay empty for those months. Only adds
    what is missing, so it can run again."""
    from app import metrics
    done = metrics.fill()
    if not done:
        click.echo('Geen afgeronde maanden om te vullen.')
        return
    for month, added in done.items():
        click.echo(f'{month}: {added} cijfers toegevoegd')
    click.echo(f'Klaar: {len(done)} maanden, {sum(done.values())} cijfers toegevoegd.')


@click.command('seed-demo-issues')
@click.option('--force', is_flag=True, help='Eerst de bestaande demo-vraagstukken weg, dan opnieuw maken.')
def seed_demo_issues(force):
    """Maak demo-vraagstukken met voorstellen, feiten, discussie, steun en stemmen."""
    from app.demo_seed import seed_demo_issues as run
    click.echo(run(force=force))


@click.command('seed-demo-voorbeeld')
@click.option('--force', is_flag=True, help='Eerst het bestaande voorbeeld weg, dan opnieuw maken.')
def seed_demo_voorbeeld(force):
    """Maak een uitgebreid voorbeeld-vraagstuk voor een test met echte gebruikers."""
    from app.demo_voorbeeld import seed_demo_voorbeeld as run
    click.echo(run(force=force))


@click.command('remove-issue')
@click.argument('prefix')
@click.option('--execute', is_flag=True, help='Echt verwijderen. Zonder deze vlag: alleen tonen wat er zou verdwijnen.')
@click.option('--yes', is_flag=True, help='Sla de bevestigingsvraag over (alleen met --execute).')
def remove_issue(prefix, execute, yes):
    """Verwijder vraagstukken waarvan de titel met PREFIX begint, met alles eraan."""
    from app import db
    from app.models import Issue, IssueProposal, Post
    from app.demo_voorbeeld import _remove_issue

    prefix = prefix.strip()
    if len(prefix) < 3:
        raise click.ClickException('Geef minstens 3 tekens van de titel op.')
    found = (Issue.query.filter(Issue.title.startswith(prefix, autoescape=True))
             .order_by(Issue.id).all())
    if not found:
        click.echo(f'Geen vraagstuk gevonden waarvan de titel met "{prefix}" begint.')
        return
    click.echo(f'Database: {db.engine.url.render_as_string(hide_password=True)}')
    for issue in found:
        posts = Post.query.filter_by(thread_id=issue.thread_id).count() if issue.thread_id else 0
        proposals = IssueProposal.query.filter_by(issue_id=issue.id).count() + len(issue.proposals)
        click.echo(f'  #{issue.id:<5} {str(issue.kind):<7} "{issue.title}"  ({posts} berichten, {proposals} voorstellen)')
    if not execute:
        click.echo('\nDry-run: er is niets verwijderd. Voeg --execute toe om deze te verwijderen.')
        return
    if not yes and not click.confirm(f'\n{len(found)} vraagstuk(ken) met alles eraan definitief verwijderen?'):
        click.echo('Afgebroken, niets verwijderd.')
        return
    for issue in found:
        _remove_issue(db, issue)
    click.echo(f'{len(found)} vraagstuk(ken) verwijderd.')


@click.command('voorstellen-tick')
def proposals_tick():
    """Laat publieke voorstellen waarvan de huidige fase is afgelopen
    doorschuiven naar de volgende fase. Idempotent; veilig om vaak te draaien
    (de echte periodieke uitvoering volgt in stap 5)."""
    from app import proposals
    moved = proposals.advance_due()
    click.echo(f'{moved} voorstel(len) doorgeschoven.')


def _plan():
    from app.models import Post, PostLike, Thread, User
    from app.routes.forum import DEMO_USER_EMAILS

    demo_emails = {e.lower() for e in DEMO_USER_EMAILS.values()}
    keep_emails = demo_emails

    keep_users = (User.query
                  .filter(or_(User.is_admin.is_(True), func.lower(User.email).in_(keep_emails)))
                  .order_by(User.id).all())
    keep_ids = {u.id for u in keep_users}
    delete_users = User.query.filter(~User.id.in_(keep_ids)).order_by(User.id).all() \
        if keep_ids else User.query.order_by(User.id).all()
    delete_user_ids = {u.id for u in delete_users}

    delete_thread_ids = {t.id for t in Thread.query.filter(Thread.is_demo.is_(False))}
    delete_posts = Post.query.filter(or_(
        Post.is_demo.is_(False),
        Post.thread_id.in_(delete_thread_ids) if delete_thread_ids else false(),
    )).all()
    delete_post_ids = {p.id for p in delete_posts}

    kept_posts = Post.query.filter(~Post.id.in_(delete_post_ids)).all() \
        if delete_post_ids else Post.query.all()
    likes_q = PostLike.query.filter(or_(
        PostLike.post_id.in_(delete_post_ids) if delete_post_ids else false(),
        PostLike.user_id.in_(delete_user_ids) if delete_user_ids else false(),
    ))

    return {
        'demo_emails': demo_emails,
        'keep_users': keep_users,
        'delete_users': delete_users,
        'delete_user_ids': delete_user_ids,
        'delete_thread_ids': delete_thread_ids,
        'delete_posts': delete_posts,
        'delete_post_ids': delete_post_ids,
        # Behouden berichten die naar iets verwijderds wijzen (hoort niet voor
        # te komen, maar dan breken we de koppeling in plaats van te falen).
        'kept_orphans': [p for p in kept_posts if p.parent_id in delete_post_ids],
        'kept_by_deleted_user': [p for p in kept_posts if p.user_id in delete_user_ids],
        'likes_count': likes_q.count(),
        'likes_q': likes_q,
    }


def _report(plan):
    keep = plan['keep_users']
    posts = plan['delete_posts']
    admin_ids = {u.id for u in keep if u.is_admin}

    click.echo('\nBEHOUDEN accounts (keep-set):')
    for u in keep:
        why = []
        if u.is_admin:
            why.append('admin (is_admin)')
        if u.email.lower() in plan['demo_emails']:
            why.append('demo (_seed_forum)')
        click.echo(f'  #{u.id:<5} {u.email:<45} @{u.username:<20} {", ".join(why)}')
    missing_demo = plan['demo_emails'] - {u.email.lower() for u in keep}
    if missing_demo:
        click.echo(f'  Let op: demo-accounts niet gevonden: {", ".join(sorted(missing_demo))}')

    mods = [u for u in plan['delete_users'] if u.is_moderator]
    click.echo('\nTE VERWIJDEREN:')
    click.echo(f'  gebruikers:              {len(plan["delete_users"])}'
               + (f'  (waarvan moderator: {", ".join(u.email for u in mods)})' if mods else ''))
    click.echo(f'  draden (niet-demo):      {len(plan["delete_thread_ids"])}')
    click.echo(f'  berichten totaal:        {len(posts)}')
    click.echo(f'    openingsberichten:     {sum(1 for p in posts if p.is_op)}')
    click.echo(f'    reacties:              {sum(1 for p in posts if p.parent_id is not None)}')
    click.echo(f'    overige (hoofdniveau): {sum(1 for p in posts if p.parent_id is None and not p.is_op)}')
    click.echo(f'    in demo-draden:        {sum(1 for p in posts if p.thread_id not in plan["delete_thread_ids"])}')
    click.echo(f'    van de admin:          {sum(1 for p in posts if p.user_id in admin_ids)}')
    click.echo(f'  eens/oneens:             {plan["likes_count"]}')
    click.echo(f'  berichten met upload:    {sum(1 for p in posts if p.image_url)}'
               '  (bestanden op de server blijven staan)')
    if plan['kept_orphans'] or plan['kept_by_deleted_user']:
        click.echo(f'  koppelingen losgemaakt:  {len(plan["kept_orphans"])} ouder, '
                   f'{len(plan["kept_by_deleted_user"])} auteur (bij behouden berichten)')


def _execute(plan):
    from app import db
    from app.models import Post, Thread, User

    post_ids = plan['delete_post_ids']
    user_ids = plan['delete_user_ids']
    thread_ids = plan['delete_thread_ids']
    try:
        # Volgorde volgens de foreign keys: likes, dan berichten (eerst de
        # self-referentie parent_id los), dan draden, dan gebruikers.
        plan['likes_q'].delete(synchronize_session=False)
        # Kwaliteit (fase C1): beoordelingen en meldingen van verwijderde
        # bijdragen weg, verwijderde gebruikers los als melder/beslisser.
        from app import quality
        quality.delete_for_posts(post_ids)
        for uid in user_ids:
            quality.detach_user(uid)
        if post_ids:
            Post.query.filter(or_(Post.id.in_(post_ids), Post.parent_id.in_(post_ids))) \
                .update({Post.parent_id: None}, synchronize_session=False)
        if user_ids:
            Post.query.filter(Post.user_id.in_(user_ids)) \
                .update({Post.user_id: None}, synchronize_session=False)
        if post_ids:
            Post.query.filter(Post.id.in_(post_ids)).delete(synchronize_session=False)
        if thread_ids:
            from app import proposals
            proposals.delete_for_threads(thread_ids)  # fase E: voorstellen bij die gesprekken
            from app import content_i18n
            content_i18n.delete_for('threads', thread_ids)   # a bulk delete passes the ORM cleanup
            from app import notifications
            notifications.delete_for_threads(thread_ids)
            Thread.query.filter(Thread.id.in_(thread_ids)).delete(synchronize_session=False)
        if user_ids:
            from app import participants
            for uid in user_ids:
                participants.delete_for_user(uid)
            User.query.filter(User.id.in_(user_ids)).delete(synchronize_session=False)

        # Controle vóór de commit: klopt het resultaat niet, dan rollback.
        problems = []
        if User.query.count() != len(plan['keep_users']):
            problems.append('aantal gebruikers klopt niet')
        if Thread.query.filter(Thread.is_demo.is_(False)).count():
            problems.append('niet-demo-draden over')
        if Post.query.filter(Post.is_demo.is_(False)).count():
            problems.append('niet-demo-berichten over')
        if problems:
            raise RuntimeError('Controle mislukt, teruggedraaid: ' + ', '.join(problems))
        db.session.commit()
    except Exception:
        db.session.rollback()
        raise


@click.command('reset-content')
@click.option('--execute', is_flag=True, help='Echt verwijderen. Zonder deze vlag: alleen een dry-run.')
@click.option('--yes', is_flag=True, help='Sla de bevestigingsvraag over (alleen met --execute).')
@click.option('--list-users', is_flag=True, help='Toon ook elk te verwijderen account.')
def reset_content(execute, yes, list_users):
    """Verwijder alle gebruikers en content behalve admin en demo."""
    from app import db

    url = db.engine.url
    click.echo(f'Database: {url.render_as_string(hide_password=True)}')
    plan = _plan()
    _report(plan)
    if list_users:
        click.echo('\nTe verwijderen accounts:')
        for u in plan['delete_users']:
            click.echo(f'  #{u.id:<5} {u.email:<45} @{u.username}')

    if not any(u.is_admin for u in plan['keep_users']):
        raise click.ClickException('Geen adminaccount in de keep-set; er wordt niets verwijderd.')

    if not execute:
        click.echo('\nDRY-RUN: er is niets verwijderd. Gebruik --execute om echt te verwijderen.')
        return

    if not yes:
        tenants.confirm_tenant()
        expected = url.database or 'database'
        typed = click.prompt(f'\nDit is onomkeerbaar. Typ de databasenaam ({expected}) om door te gaan')
        if typed != expected:
            raise click.ClickException('Bevestiging klopt niet; er is niets verwijderd.')

    _execute(plan)
    click.echo('\nKlaar: verwijderd en gecommit.')


# ── Step O1 (6 December 2026): everything away for a test with real users ──
#
# Kept: the accounts named with --keep-username, the six demo characters
# (DEMO_USER_EMAILS) and the settings of the platform. Everything else goes,
# demo content included. Every table of models.py is in exactly one group
# below; tests/test_reset_for_test.py fails when a new table is in none.

# The settings of the platform: kept whole (thresholds and other settings, the
# Eurostat catalogue and the remembered rejected charts as sources), and the
# log of rights (role_changes), which outlives every account it names, and the
# AI usage (ai_usage: no personal data, the costs of the platform), and the
# monthly figures and fixed costs (monthly_metrics, fixed_costs: no personal data).
RESET_KEEP_TABLES = ('ai_usage', 'app_settings', 'eurostat_catalog', 'fixed_costs', 'monthly_metrics',
                     'owid_rejected_slugs', 'role_changes')
# Rows of an account: kept for a kept account, gone with every other account.
RESET_USER_TABLES = {'participant_profiles': 'user_id', 'event_organiser_requests': 'user_id',
                     'quality_promotions': 'user_id'}
# Content, events and everything that hangs on them: deleted whole (step 1o8:
# a new table that is in no group stops the command, so it is never skipped
# or deleted by accident).
RESET_DELETE_TABLES = (
    'chart_blocks', 'chart_selection_runs', 'chart_snapshots', 'conduct_cases', 'conduct_objections',
    'content_translations', 'digests', 'districts', 'event_days', 'event_follows', 'event_participants', 'events',
    'fact_charts', 'fact_disputes', 'fact_useful_votes', 'issue_event_days', 'issue_follows',
    'issue_followups', 'issue_participation_stats', 'issue_proposal_facts', 'issue_proposal_reads',
    'issue_proposal_supports', 'issue_proposal_versions', 'issue_proposal_votes', 'issue_proposals',
    'issue_reads', 'issue_reports', 'issues', 'judge_queue', 'moderation_actions', 'notifications', 'post_likes',
    'post_reports', 'posts', 'proposal_follows', 'proposal_reports', 'proposal_rounds', 'proposal_votes',
    'proposals', 'quality_awards', 'quality_objections', 'quality_reports', 'round_votes', 'spam_copies', 'threads',
    'user_suspensions', 'user_warnings')
# Columns of kept rows that may point at a deleted account: set to NULL.
RESET_DETACH = (('users', 'deleted_by_id'), ('users', 'organise_granted_by_id'),
                ('app_settings', 'updated_by_id'), ('event_organiser_requests', 'decided_by_id'),
                ('role_changes', 'user_id'), ('role_changes', 'actor_id'))


def _reset_tables():
    """All tables of the models, children first (the order to delete in)."""
    from app import db
    return list(reversed(db.metadata.sorted_tables))


def _reset_groups():
    """Every table name the command knows, with its group."""
    groups = {name: 'keep' for name in RESET_KEEP_TABLES}
    groups.update({name: 'user' for name in RESET_USER_TABLES})
    groups.update({name: 'delete' for name in RESET_DELETE_TABLES})
    groups['users'] = 'users'
    return groups


def _reset_plan(keep_usernames):
    from app import db
    from app.models import User
    from app.routes.forum import DEMO_USER_EMAILS

    wanted = [u.strip().lower() for u in keep_usernames if u.strip()]
    by_name = User.query.filter(func.lower(User.username).in_(wanted)).all() if wanted else []
    missing = sorted(set(wanted) - {u.username.lower() for u in by_name})
    demo_emails = {e.lower() for e in DEMO_USER_EMAILS.values()}
    demo = User.query.filter(func.lower(User.email).in_(demo_emails)).all()
    keep = sorted({u.id: u for u in by_name + demo}.values(), key=lambda u: u.id)
    keep_ids = {u.id for u in keep}
    unknown = sorted(t.name for t in _reset_tables() if t.name not in _reset_groups())
    if unknown:
        raise click.ClickException(f'Tables in no group of reset-for-test: {", ".join(unknown)}; '
                                   'nothing is deleted.')
    rows = []
    for table in _reset_tables():
        total = db.session.execute(sa_select(func.count()).select_from(table)).scalar()
        if table.name in RESET_KEEP_TABLES:
            kept = total
        elif table.name == 'users':
            kept = len(keep)
        elif table.name in RESET_USER_TABLES:
            column = table.c[RESET_USER_TABLES[table.name]]
            kept = db.session.execute(sa_select(func.count()).select_from(table)
                                      .where(column.in_(keep_ids))).scalar() if keep_ids else 0
        else:
            kept = 0
        rows.append((table, total, total - kept, kept))
    return {'keep': keep, 'keep_ids': keep_ids, 'missing': missing, 'rows': rows,
            'demo_emails': demo_emails, 'wanted': wanted}


def _reset_report(plan):
    click.echo('\nACCOUNTS THAT STAY:')
    for u in plan['keep']:
        why = 'demo' if u.email.lower() in plan['demo_emails'] else 'kept by username'
        rights = ', '.join(r for r, on in (('admin', u.is_admin), (f'role {u.role}', bool(u.role)),
                                           ('may organise events', getattr(u, 'can_organise_events', False))) if on)
        click.echo(f'  #{u.id:<5} @{u.username:<20} {u.email:<40} {why}' + (f' ({rights})' if rights else ''))
    if plan['missing']:
        click.echo(f'  NOT FOUND: {", ".join(plan["missing"])}')
    missing_demo = plan['demo_emails'] - {u.email.lower() for u in plan['keep']}
    if missing_demo:
        click.echo(f'  Demo accounts not found: {", ".join(sorted(missing_demo))}')
    from app.models import AppSetting
    settings = AppSetting.query.order_by(AppSetting.key).all()
    click.echo('\nSETTINGS THAT STAY: ' + (', '.join(f'{r.key}={r.value}' for r in settings) or 'none (the defaults)'))
    click.echo(f'\n{"table":<28}{"now":>8}{"gone":>8}{"stays":>8}')
    for table, total, gone, kept in sorted(plan['rows'], key=lambda r: r[0].name):
        click.echo(f'{table.name:<28}{total:>8}{gone:>8}{kept:>8}')
    click.echo(f'{"total":<28}{sum(r[1] for r in plan["rows"]):>8}{sum(r[2] for r in plan["rows"]):>8}'
               f'{sum(r[3] for r in plan["rows"]):>8}')


def _reset_execute(plan):
    from app import db
    keep_ids = plan['keep_ids']
    tables = {t.name: t for t, *_ in plan['rows']}
    try:
        # Kept rows that point at an account that goes: loose first.
        for name, column in RESET_DETACH:
            col = tables[name].c[column]
            db.session.execute(tables[name].update().where(col.isnot(None)).where(col.notin_(keep_ids))
                               .values({column: None}))
        # Posts point at each other (parent_id): loose, then everything in order.
        posts = tables['posts']
        db.session.execute(posts.update().values(parent_id=None))
        for table, _total, _gone, _kept in plan['rows']:
            if table.name in RESET_KEEP_TABLES:
                continue
            if table.name == 'users':
                db.session.execute(table.delete().where(table.c.id.notin_(keep_ids)))
            elif table.name in RESET_USER_TABLES:
                db.session.execute(table.delete().where(table.c[RESET_USER_TABLES[table.name]].notin_(keep_ids)))
            else:
                db.session.execute(table.delete())
        # Check before the commit: anything else than planned, and nothing is deleted.
        problems = []
        for table, _total, _gone, kept in plan['rows']:
            now = db.session.execute(sa_select(func.count()).select_from(table)).scalar()
            if now != kept:
                problems.append(f'{table.name}: {now} instead of {kept}')
        if problems:
            raise RuntimeError('Check failed, rolled back: ' + '; '.join(problems))
        db.session.commit()
    except Exception:
        db.session.rollback()
        raise


@click.command('reset-for-test')
@click.option('--keep-username', 'keep_usernames', multiple=True,
              help='Keep the account with this username (repeat for more).')
@click.option('--execute', is_flag=True, help='Really delete. Without it: only a dry-run.')
@click.option('--yes', is_flag=True, help='Skip the confirmation (only with --execute; for tests).')
def reset_for_test(keep_usernames, execute, yes):
    """Delete all content (demo too), all events and every account except
    --keep-username and the demo characters; the settings of the platform stay.
    One transaction: when one step fails, nothing is deleted."""
    from app import db

    url = db.engine.url
    click.echo(f'Database: {url.render_as_string(hide_password=True)}')
    plan = _reset_plan(keep_usernames)
    _reset_report(plan)
    if not plan['wanted']:
        raise click.ClickException('Give at least one --keep-username; nothing is deleted.')
    if plan['missing']:
        raise click.ClickException(f'Accounts not found: {", ".join(plan["missing"])}; nothing is deleted.')
    if not execute:
        click.echo('\nDRY-RUN: nothing was deleted. Add --execute to delete.')
        return
    if not yes:
        tenants.confirm_tenant()
        expected = url.database or 'database'
        typed = click.prompt(f'\nThis cannot be undone. Type the name of the database ({expected}) to go on')
        if typed != expected:
            raise click.ClickException('The confirmation does not match; nothing is deleted.')
    _reset_execute(plan)
    click.echo('\nDone: deleted and committed.')


@click.command('seed-test-issues')
def seed_test_issues():
    """Step O1: the two demo issues for the test of 6 December (one in the
    phase to make proposals, one in voting), dated from now."""
    from app.demo_test import seed_test_issues as run
    click.echo(run())


@click.command('gebied-vaststellen')
@click.option('--dry-run', is_flag=True, help='Only show what the AI chooses; save nothing.')
def determine_areas(dry_run):
    """Step 1t (A1.5): the AI (JUDGE_MODEL) determines the area of every
    issue without one, from its title and introduction. When the answer is
    not valid, the area stays empty."""
    from app import areas, quality
    client = quality._client()
    if client is None:
        raise click.ClickException('No ANTHROPIC_API_KEY; nothing done.')
    _report_areas(areas.determine_all(client, dry_run=dry_run), dry_run)


def _report_areas(found, dry_run):
    for issue, values in found:
        what = ', '.join(f'{k}={v}' for k, v in (values or {}).items() if v) if values else 'not determined, stays empty'
        click.echo(f'#{issue.id} {issue.title[:60]}: {what}')
    done = sum(1 for _i, v in found if v)
    click.echo(f'{done} of {len(found)} determined' + (' (dry-run: nothing saved)' if dry_run else ', saved'))


@click.command('achtergrondcijfers-proef')
@click.argument('issue_id', type=int)
def background_figures_trial(issue_id):
    """Background figures (step 1d): the selection round for one issue, for
    developers, WITHOUT saving anything. Needs a real ANTHROPIC_API_KEY; calls
    the AI twice and the Search API and grapher of Our World in Data. Prints
    the search terms, the candidates, the AI's answer and what the checks
    accept or drop (with the reason)."""
    import json as _json
    from app import background_figures, db
    from app.models import Issue
    issue = db.session.get(Issue, issue_id)
    if issue is None:
        raise click.ClickException(f'No issue {issue_id}.')
    click.echo(f'Issue {issue.id}: {issue.title} (phase {issue.phase})')
    ctx = background_figures.gather(issue)
    click.echo(f'Region: {ctx.region}; named: {ctx.named or "none"}; fixed set: {ctx.fixed}; '
               f'allowed: {ctx.allowed}')
    outcome = background_figures.dry_run(issue)
    click.echo(f'Eurostat as a second source (EUROSTAT_FIGURES): '
               f'{"on" if background_figures.eurostat_enabled() else "off"}')
    click.echo(f'\nSearch terms: {outcome.terms}')
    by_source = {}
    for hit in outcome.candidates:
        by_source[getattr(hit, 'source', 'owid')] = by_source.get(getattr(hit, 'source', 'owid'), 0) + 1
    click.echo(f'Candidates ({len(outcome.candidates)}: '
               + ', '.join(f'{n} {source}' for source, n in sorted(by_source.items())) + '):')
    for hit in outcome.candidates:
        extra = f' [{hit.kind}, {hit.period}]' if getattr(hit, 'source', 'owid') == 'eurostat' else ''
        click.echo(f'  {getattr(hit, "id", hit.slug)}: {hit.title}{extra}')
    click.echo('\nAnswer of the AI:')
    click.echo(_json.dumps(outcome.answer, indent=2, ensure_ascii=False) if outcome.answer else '(none)')
    if outcome.retried:
        click.echo('\nRetry (every chart showed several measures), answer:')
        click.echo(_json.dumps(outcome.retry_answer, indent=2, ensure_ascii=False))
    if outcome.prepared:
        click.echo('\nEurostat tables chosen:')
        for answer in outcome.dimension_answers:
            click.echo('  choice per dimension, answer of the AI: ' + _json.dumps(answer, ensure_ascii=False))
        for cid, ready in outcome.prepared.items():
            if isinstance(ready, tuple):
                click.echo(f'  {cid}: falls away before the checks: {ready[0]} ({ready[1]})')
            else:
                click.echo(f'  {cid}: filters {ready.filters or "none needed"}; on to the checks')
    click.echo('\nAccepted:')
    for item in outcome.accepted:
        names = [item.parsed.names[k] for k in item.keys]
        average = item.parsed.names.get(item.average_key) if item.average_key else None
        filters = f', filters {item.filters}' if item.source == 'eurostat' else ''
        click.echo(f'  {background_figures.memory_key(item.source, item.slug)} (source {item.source}, '
                   f'compare {item.compare}): {names}, average {average}, '
                   f'{item.year_from} to {item.year_to}, unit {item.parsed.unit or item.parsed.short_unit!r}'
                   f'{filters}, proposals {item.proposal_ids}\n    {item.reason}')
    for post_id, pid in outcome.links:
        click.echo(f'  link: fact {post_id} to proposal {pid}')
    click.echo('\nDropped or noted:')
    for note in outcome.notes or ['(nothing)']:
        click.echo(f'  {note}')
    if outcome.none_reason:
        click.echo(f'\nNone reason: {outcome.none_reason}')
    click.echo(f'\nStatus it would get: {outcome.status}. Nothing was saved.')


@click.command('eurostat-catalogus-verversen')
def eurostat_catalog_refresh():
    """Background figures (step 3a): fetch Eurostat's table of contents now and
    replace the catalogue of main tables and (step 3b) yearly datasets
    (otherwise the tick does this once a week, with BACKGROUND_FIGURES on).
    On failure the old catalogue stays."""
    from app.sources import eurostat
    count = eurostat.refresh_catalog()
    if count is None:
        raise click.ClickException('The table of contents could not be fetched or read; the old catalogue stays.')
    counts = eurostat.catalog_counts()
    click.echo(f'Eurostat catalogue: {counts["table"]} main tables and {counts["dataset"]} yearly datasets.')


@click.command('achtergrondcijfers-voorbeeld')
@click.argument('issue_id', type=int)
def background_figures_example(issue_id):
    """Background figures (step 1e): put one chart fact on an issue from the
    fixture in tests/data/owid/ (military spending as a share of GDP), without
    the AI and without the network, to see the card locally. Only with
    BACKGROUND_FIGURES=1. Remove it again as a moderator, or with remove-issue."""
    import os
    from flask import current_app
    from app import background_figures, db
    from app.models import Issue, IssueProposal
    from app.sources import owid
    if not tenants.setting('BACKGROUND_FIGURES'):
        raise click.ClickException('Set BACKGROUND_FIGURES=1 first.')
    issue = db.session.get(Issue, issue_id)
    if issue is None or issue.thread_id is None:
        raise click.ClickException(f'No issue {issue_id} with a conversation.')
    folder = os.path.join(os.path.dirname(current_app.root_path), 'tests', 'data', 'owid')
    slug = 'military-spending-as-a-share-of-gdp-sipri'
    with open(os.path.join(folder, f'{slug}.csv'), encoding='utf-8') as f:
        csv_text = f.read()
    with open(os.path.join(folder, f'{slug}.metadata.json'), encoding='utf-8') as f:
        metadata = __import__('json').load(f)
    parsed = owid.parse(csv_text, metadata, slug=slug)
    # An average, as some OWID charts supply one: the fixture has none, so the
    # example borrows the series of Spain under the key of the EU (example only).
    parsed.series['OWID_EU27'] = dict(parsed.series['ESP'])
    parsed.names['OWID_EU27'] = 'European Union (27)'
    proposals = IssueProposal.query.filter_by(issue_id=issue.id, is_final=False).order_by(IssueProposal.id).all()
    item = background_figures.Accepted(
        slug=slug, parsed=parsed, metadata=metadata, keys=['POL', 'FRA', 'DEU', 'NLD'], average_key='OWID_EU27',
        year_from=2016, year_to=2025, proposal_ids=[p.id for p in proposals[:2]],
        reason='The chart shows how much each country spends on its armed forces compared with the size of '
               'its economy, which helps to see how far apart European countries are.')
    ctx = background_figures.Context(issue=issue)
    outcome = background_figures.Outcome(status='done', accepted=[item])
    background_figures.publish(ctx, outcome)
    db.session.commit()
    click.echo(f'Chart fact added to issue {issue.id} (example data; the average is made up for the example).')


@click.command('vertalingen-controleren')
@click.option('--verwijderen', is_flag=True, help='Remove the bad machine translations (the route makes them again).')
def check_translations(verwijderen):
    """Check every stored translation with the checks of the translation route
    (quality.translation_problem: an empty answer, a reply instead of a
    translation, a heading or quote in a short field, far too long). Prints
    table, id, field, language and the start of the text per case. With
    --verwijderen the bad MACHINE translations are removed, so the background
    job and the hourly tick make them again; handwritten ones are only shown."""
    from app import content_i18n, db
    bad = content_i18n.bad_translations()
    removed = 0
    for row, problem in bad:
        text = (row.text or '').replace('\n', ' ')[:70]
        hand = '' if row.is_machine else '  (handwritten, kept)'
        click.echo(f'{row.object_type:<24} {row.object_id:>6} {row.field:<14} {row.lang:<3} {problem}: {text!r}{hand}')
        if verwijderen and row.is_machine:
            db.session.delete(row)
            removed += 1
    if verwijderen:
        db.session.commit()
    click.echo(f'{len(bad)} bad translation(s) found' + (f', {removed} removed.' if verwijderen else '.'))


@click.command('vertalingen-kort-opnieuw')
@click.option('--uitvoeren', is_flag=True, help='Translate them again with the short model (otherwise only count).')
def redo_short_translations(uitvoeren):
    """The machine translations of short fields (titles, labels, names,
    units) made again with quality.SHORT_TRANSLATION_MODEL. Without
    --uitvoeren it only counts them per language. With --uitvoeren the old
    text is replaced only when the new one passes the checks of the
    translation route; otherwise it stays. Handwritten translations are never
    touched. Commits per fifty."""
    from app import content_i18n, quality
    result = content_i18n.redo_short(execute=uitvoeren, echo=click.echo)
    total = sum(result['counts'].values())
    click.echo(f'Machine translations of short fields: {total}')
    for lang, n in sorted(result['counts'].items()):
        click.echo(f'  {lang}: {n}')
    if not uitvoeren:
        click.echo(f'Nothing changed. With --uitvoeren they are translated again with {quality.SHORT_TRANSLATION_MODEL}.')
        return
    click.echo(f"Replaced: {result['replaced']}, the same: {result['same']}, failed (old text kept): {result['failed']}")
    for lang, old, new in result['examples']:
        click.echo(f'  {lang}: {old!r} -> {new!r}')


# ── Rights (decision Gerhard, 20 December 2026) ──────────────────────────────
# Admin and moderator rights only on purpose: with these commands or on the
# admin page, never at start-up. Every change goes into the log role_changes
# (app/rights.py).

_RIGHTS_NAMES = {'admin': 'beheerder', 'senior_moderator': 'senior moderator', 'moderator': 'moderator',
                 'voter': 'stemmer', 'contributor': 'lid'}


def _rights_name(value):
    return _RIGHTS_NAMES.get(value, value)


def _system_user():
    import getpass
    try:
        return f'command ({getpass.getuser()})'
    except Exception:  # noqa: BLE001  no user name on this system
        return 'command'


def _change_rights(email, new, yes):
    from app import rights
    from app.models import User
    user = User.query.filter(func.lower(User.email) == email.strip().lower()).first()
    if user is None:
        raise click.ClickException(f'Geen account met het e-mailadres {email}.')
    old = rights.current(user)
    click.echo(f'Account:  @{user.username} ({user.email})')
    click.echo(f'Nu:       {_rights_name(old)}')
    if old == new:
        click.echo('Er verandert niets.')
        return
    if user.is_admin and new != rights.ADMIN and rights.admin_count() <= 1:
        raise click.ClickException('Dit is de laatste beheerder; die rechten kun je niet intrekken.')
    click.echo(f'Wordt:    {_rights_name(new)}')
    if not yes and not click.confirm('Doorgaan?', default=False):
        click.echo('Afgebroken; er is niets veranderd.')
        return
    try:
        rights.change(user, new, via=rights.VIA_COMMAND, actor_label=_system_user())
    except rights.LastAdminError:
        raise click.ClickException('Dit is de laatste beheerder; die rechten kun je niet intrekken.')
    click.echo(f'Na:       {_rights_name(rights.current(user))} (vastgelegd in het logboek)')


@click.group('rechten')
def rights_group():
    """Beheer- en moderatorrechten geven of intrekken (met logboek)."""


@rights_group.command('beheerder')
@click.argument('email')
@click.option('--yes', is_flag=True, help='Niet om bevestiging vragen.')
def rights_admin(email, yes):
    """Maak het account met dit e-mailadres beheerder."""
    _change_rights(email, 'admin', yes)


@rights_group.command('moderator')
@click.argument('email')
@click.option('--yes', is_flag=True, help='Niet om bevestiging vragen.')
def rights_moderator(email, yes):
    """Maak het account met dit e-mailadres moderator."""
    _change_rights(email, 'moderator', yes)


@rights_group.command('intrekken')
@click.argument('email')
@click.option('--yes', is_flag=True, help='Niet om bevestiging vragen.')
def rights_revoke(email, yes):
    """Trek de beheer- en moderatorrechten van dit account in (weer lid)."""
    _change_rights(email, 'contributor', yes)


@rights_group.command('logboek')
@click.option('--limit', default=30, show_default=True, help='Hoeveel regels.')
def rights_log(limit):
    """De laatste wijzigingen van rechten."""
    from app.models import RoleChange
    rows = RoleChange.query.order_by(RoleChange.created_at.desc(), RoleChange.id.desc()).limit(limit).all()
    if not rows:
        click.echo('Nog geen wijzigingen.')
    for r in rows:
        how = 'commando' if r.via == 'command' else 'beheerpagina'
        click.echo(f'{r.created_at:%Y-%m-%d %H:%M} UTC  @{r.username or "?"}: {_rights_name(r.old_rights)} '
                   f'naar {_rights_name(r.new_rights)}, via {how}, door {r.actor_label or "?"}')
