import logging
import os
import time
from datetime import datetime
from flask import Flask, g, session, request, redirect, url_for, flash, jsonify, render_template
from flask.sessions import SecureCookieSessionInterface
from flask_bcrypt import Bcrypt
from flask_login import LoginManager
from flask_limiter import Limiter
from flask_talisman import Talisman
from flask_babel import Babel, gettext, lazy_gettext
from authlib.integrations.flask_client import OAuth
from sqlalchemy import text, inspect as sa_inspect

from config import Config, engine_options, ratelimit_storage_uri
# Importeren (niet gebruiken) registreert SQLStorage bij `limits` vóór
# limiter.init_app(app) hieronder draait — zie app/rate_limit_storage.py.
from . import rate_limit_storage  # noqa: F401  (side effect on import: registers the SQL storage backend)
from .utils import real_client_ip
from . import tenants

# The database follows the brand (app/tenants.py): gu's as before, another
# brand its own.
db = tenants.TenantSQLAlchemy()
bcrypt = Bcrypt()
login_manager = LoginManager()
login_manager.login_view = "auth.login"
login_manager.login_message_category = "error"
# Step 1o: the message on the login page in the reader's language (Flask-Login's own text is English only).
# The lazy text is made a plain string in the request (localize_callback), so the flash can go in the session.
# TRANSLATORS: on the login page after opening a page that needs an account.
login_manager.login_message = lazy_gettext("Please log in to access this page.")
login_manager.localize_callback = str
limiter = Limiter(key_func=real_client_ip, default_limits=[])
oauth = OAuth()
babel = Babel()
# At module level; init_app() happens in create_app(). One policy for the whole site.
talisman = Talisman()


# ── Requests without a session cookie ────────────────────────────────────────
# The health check (GET /health, for the uptime check) never sets or refreshes
# the session cookie, also not for a signed-in browser.
NO_SESSION_ENDPOINTS = frozenset({'intern.health', 'intern.health_all'})


class _SessionInterface(SecureCookieSessionInterface):
    def save_session(self, app, session, response):
        if request.endpoint in NO_SESSION_ENDPOINTS:
            return
        return super().save_session(app, session, response)


# ── Dedup voor 500-error-mails ───────────────────────────────────────────────
# Eén crashend endpoint mag niet honderden Resend-mails genereren: per
# exception-type sturen we hooguit 1 mail per _ERROR_MAIL_COOLDOWN_SECONDS.
# Simpele in-memory dict (geen extra dependency), per worker-process. Ook de
# achtergrondtaken mailen via app.mail.report_error, met dezelfde teller.
_ERROR_MAIL_COOLDOWN_SECONDS = 15 * 60
_error_mail_last_sent = {}


def _should_send_error_mail(exc_type_name, now=None):
    """
    True (en registreert 'nu' als laatst-verstuurd) als er voor dit
    exception-type nog geen mail is verstuurd, of het cooldown-venster al
    verstreken is. False als we nog binnen het venster zitten — de mail
    wordt dan onderdrukt.
    """
    now = time.time() if now is None else now
    last_sent = _error_mail_last_sent.get(exc_type_name)
    if last_sent is not None and now - last_sent < _ERROR_MAIL_COOLDOWN_SECONDS:
        return False
    _error_mail_last_sent[exc_type_name] = now
    return True


def _migrate_columns():
    """Add new columns to existing tables without Flask-Migrate."""
    insp = sa_inspect(db.engine)
    existing = insp.get_table_names()
    is_pg = db.engine.dialect.name == 'postgresql'
    alters = []

    if 'users' in existing:
        user_col_list = insp.get_columns('users')
        cols = {c['name'] for c in user_col_list}
        if 'is_admin' not in cols:
            alters.append('ALTER TABLE users ADD COLUMN is_admin BOOLEAN NOT NULL DEFAULT FALSE')
        if 'is_moderator' not in cols:
            alters.append('ALTER TABLE users ADD COLUMN is_moderator BOOLEAN NOT NULL DEFAULT FALSE')
        if 'verified' not in cols:
            alters.append('ALTER TABLE users ADD COLUMN verified BOOLEAN NOT NULL DEFAULT FALSE')
        if 'linkedin_url' not in cols:
            alters.append('ALTER TABLE users ADD COLUMN linkedin_url VARCHAR(255) NULL')
        if 'auto_translate' not in cols:
            alters.append('ALTER TABLE users ADD COLUMN auto_translate BOOLEAN NULL DEFAULT NULL')
        else:
            at_info = next(c for c in user_col_list if c['name'] == 'auto_translate')
            if not at_info.get('nullable', True):
                # Was NOT NULL DEFAULT FALSE — maak nullable en reset ongewijzigde defaults
                if is_pg:
                    alters.append('ALTER TABLE users ALTER COLUMN auto_translate DROP NOT NULL')
                    alters.append('ALTER TABLE users ALTER COLUMN auto_translate SET DEFAULT NULL')
                else:
                    alters.append('ALTER TABLE users MODIFY COLUMN auto_translate BOOLEAN NULL DEFAULT NULL')
                alters.append('UPDATE users SET auto_translate = NULL WHERE auto_translate = FALSE')
        if 'google_id' not in cols:
            alters.append('ALTER TABLE users ADD COLUMN google_id VARCHAR(100) NULL')
            if is_pg:
                alters.append('CREATE UNIQUE INDEX IF NOT EXISTS uq_users_google_id ON users (google_id)')
            else:
                alters.append('ALTER TABLE users ADD UNIQUE INDEX uq_users_google_id (google_id)')
        if 'password_changed_at' not in cols:
            alters.append('ALTER TABLE users ADD COLUMN password_changed_at TIMESTAMP NULL DEFAULT NULL')
        if 'age_confirmed_at' not in cols:   # artboard 20: the age checkbox at sign-up
            alters.append('ALTER TABLE users ADD COLUMN age_confirmed_at TIMESTAMP NULL DEFAULT NULL')
        # Pseudoniem-model (fase 1): first_name/last_name worden optioneel.
        for _col_name in ('first_name', 'last_name'):
            _col_info = next((c for c in user_col_list if c['name'] == _col_name), None)
            if _col_info and not _col_info.get('nullable', True):
                if is_pg:
                    alters.append(f'ALTER TABLE users ALTER COLUMN {_col_name} DROP NOT NULL')
                else:
                    alters.append(f'ALTER TABLE users MODIFY COLUMN {_col_name} VARCHAR(50) NULL')

    if 'threads' in existing:
        cols = {c['name'] for c in insp.get_columns('threads')}
        if 'is_closed' not in cols:
            alters.append('ALTER TABLE threads ADD COLUMN is_closed BOOLEAN NOT NULL DEFAULT FALSE')
        if 'is_demo' not in cols:
            alters.append('ALTER TABLE threads ADD COLUMN is_demo BOOLEAN NOT NULL DEFAULT FALSE')

    if 'posts' in existing:
        cols = {c['name'] for c in insp.get_columns('posts')}
        if 'parent_id' not in cols:
            alters.append('ALTER TABLE posts ADD COLUMN parent_id INTEGER NULL')
        if 'image_url' not in cols:
            alters.append('ALTER TABLE posts ADD COLUMN image_url VARCHAR(500) NULL')
        if 'is_demo' not in cols:
            alters.append('ALTER TABLE posts ADD COLUMN is_demo BOOLEAN NOT NULL DEFAULT FALSE')
        if 'edited_at' not in cols:
            alters.append('ALTER TABLE posts ADD COLUMN edited_at TIMESTAMP NULL')
        # Fase E: feiten bij een voorstel (kind 'feit', richting, bron).
        if 'kind' not in cols:
            alters.append('ALTER TABLE posts ADD COLUMN kind VARCHAR(10) NULL')
        if 'fact_direction' not in cols:
            alters.append('ALTER TABLE posts ADD COLUMN fact_direction VARCHAR(10) NULL')
        if 'fact_source' not in cols:
            alters.append('ALTER TABLE posts ADD COLUMN fact_source VARCHAR(500) NULL')

    if alters:
        with db.engine.connect() as conn:
            for sql in alters:
                conn.execute(text(sql))
            conn.commit()

    # Multilingual step 6 first: any ORM query on these models selects the
    # new original columns, so they must exist before the other migrations.
    _migrate_content_columns(existing)
    # _migrate_roles eerst: elke ORM-query op User (zoals in de username-
    # backfill hieronder) selecteert alle modelkolommen, dus ook role en
    # rules_accepted_at; die moeten dan al bestaan.
    _migrate_roles(existing)
    _migrate_show_real_name(existing)
    _migrate_quality_status(existing)
    _migrate_digest_user(existing)
    _migrate_user_lang(existing)
    _migrate_stance(existing)
    _migrate_quality(existing)
    _migrate_conduct(existing)
    _migrate_proposals(existing)
    _migrate_issues(existing)
    _migrate_polish(existing)
    _migrate_indexes()
    # Multilingual step 6: copy the old per-language columns into the
    # originals and content_translations (raw SQL, idempotent).
    from app import content_migration
    content_migration.migrate(db.engine)
    # Then drop the old per-language columns (and posts.author_badge): after
    # the migration above, in the same start, so nothing is lost (idempotent).
    content_migration.drop_old_columns(db.engine)
    # Translations whose object is gone (bulk deletes from before
    # content_i18n.delete_for): remove them (idempotent, logged per type).
    from app import content_i18n
    content_i18n.remove_orphans()
    # Monthly figures whose definition changed: stored months again (idempotent).
    from app import metrics as _metrics_start
    _metrics_start.recompute_redefined()
    # Eurostat display: "Selection" without the unit (idempotent).
    from app import background_figures
    background_figures.refresh_selection_labels()
    _migrate_username_and_backfill(insp, existing, is_pg)
    # Na alle kolommigraties: de backfill gebruikt de ORM op Proposal en Thread.
    from app import issues
    issues.backfill()
    # Events step 1b: every event issue of before gets its own event (K12; idempotent).
    from app import events
    made = events.attach_all_legacy()
    if made:
        events.log.info('Events made for existing event issues: %d', made)
    # Events step 1j (K19): the rules and the phase of every event from its
    # first issue, then all its issues alike (idempotent: only events without a phase).
    synced = events.migrate_rules()
    if synced:
        events.log.info('Rules and phase set for existing events: %d', synced)
    # Events step 1o3 (K24): every follow becomes a participation (idempotent).
    joined = events.migrate_participants()
    if joined:
        events.log.info('Follows of events made participations: %d', joined)
    # Events step 1o4 (K24): moderators and admins no longer take part by opening a page (once).
    left = events.remove_staff_participations()
    if left:
        events.log.info('Participations of moderators and admins by opening removed: %d', left)
    # K28 (EVENT_MANUAL_CLOSE): once per brand, with the switch on, every event
    # whose last day is over is closed at the end of that day (remembered in app_settings).
    closed = events.migrate_manual_close()
    if closed is not None:
        events.log.info('Closing by hand on; ended events closed: %d', closed)
    # Polijstronde P6: een lopende stemming over een samenvattend voorstel
    # uit de vervolgfase naar de eigen fase samenvatten (idempotent).
    from app import issue_lifecycle
    issue_lifecycle.migrate_summary_phase()
    issue_lifecycle.migrate_followup_log()
    # Step 1q (D): issues.last_activity_at from the latest existing moment (idempotent).
    from app import new_markers
    new_markers.backfill_activity()


def _migrate_roles(existing):
    """
    Forum fase A: users.role en users.rules_accepted_at, beide nullable.

    De backfill (grandfathering) draait ALLEEN op het moment dat de kolommen
    worden toegevoegd, in dezelfde transactie: bestaande moderators krijgen
    rol 'moderator', alle anderen 'contributor', en iedereen telt als
    akkoord met de spelregels. Daarna betekent role IS NULL "nieuwe
    registratie, nog geen akkoord", dus een herhaalde backfill bij elke
    start zou nieuwe gebruikers ten onrechte goedkeuren. Postgres voert DDL
    transactioneel uit: mislukt iets halverwege, dan blijft alles zoals het
    was en probeert de volgende start het opnieuw. Op een verse database
    maakt db.create_all() de kolommen al aan en is er niets te backfillen.
    """
    if 'users' not in existing:
        return
    cols = {c['name'] for c in sa_inspect(db.engine).get_columns('users')}
    if 'role' in cols:
        return
    with db.engine.connect() as conn:
        conn.execute(text('ALTER TABLE users ADD COLUMN role VARCHAR(20) NULL'))
        if 'rules_accepted_at' not in cols:
            conn.execute(text('ALTER TABLE users ADD COLUMN rules_accepted_at TIMESTAMP NULL'))
        conn.execute(
            text("UPDATE users SET role = CASE WHEN is_moderator THEN 'moderator' ELSE 'contributor' END, "
                 "rules_accepted_at = COALESCE(rules_accepted_at, :now) WHERE role IS NULL"),
            {'now': datetime.utcnow()},
        )
        conn.commit()


def _migrate_quality(existing):
    """
    Forum C1 herzien: quality_awards.prompt_text, .model en .moderator_note
    (nullable). Plus
    een kleine, herhaalbare omzetting: oude AI-rijen met status
    'voorgesteld' (uit de versie met bevestiging vooraf) krijgen de status
    die het automatische oordeel nu geeft: toegekend met een criterium,
    anders afgewezen. De tabel quality_objections maakt db.create_all() aan.
    """
    if 'quality_awards' not in existing:
        return
    cols = {c['name'] for c in sa_inspect(db.engine).get_columns('quality_awards')}
    with db.engine.connect() as conn:
        if 'prompt_text' not in cols:
            conn.execute(text('ALTER TABLE quality_awards ADD COLUMN prompt_text TEXT NULL'))
        if 'model' not in cols:
            conn.execute(text('ALTER TABLE quality_awards ADD COLUMN model VARCHAR(40) NULL'))
        if 'moderator_note' not in cols:
            conn.execute(text('ALTER TABLE quality_awards ADD COLUMN moderator_note VARCHAR(400) NULL'))
        conn.execute(text(
            "UPDATE quality_awards SET status = CASE WHEN criterion IS NOT NULL THEN 'toegekend' "
            "ELSE 'afgewezen' END WHERE status = 'voorgesteld' AND source = 'ai'"))
        conn.commit()


def _migrate_conduct(existing):
    """
    Fase D: het handhavingsoordeel van de AI bij quality_awards
    (conduct_verdict, conduct_rule, conduct_explanation; alle nullable). Geen
    backfill: oude oordelen hebben geen handhavingsoordeel. Vóór elke
    ORM-query op QualityAward, zoals seed_demo_awards(). De tabellen
    conduct_cases en conduct_objections maakt db.create_all() aan.
    """
    if 'quality_awards' not in existing:
        return
    cols = {c['name'] for c in sa_inspect(db.engine).get_columns('quality_awards')}
    added = [(name, ddl) for name, ddl in (('conduct_verdict', 'VARCHAR(12) NULL'),
                                           ('conduct_rule', 'VARCHAR(12) NULL'),
                                           ('conduct_explanation', 'TEXT NULL'))
             if name not in cols]
    if not added:
        return
    with db.engine.connect() as conn:
        for name, ddl in added:
            conn.execute(text(f'ALTER TABLE quality_awards ADD COLUMN {name} {ddl}'))
        conn.commit()


def _migrate_proposals(existing):
    """
    Fase E, stap 3: proposals.phase_changed_at, revised_at en
    original_statement (alle nullable). Vóór elke ORM-query op Thread: het
    voorstel komt via een join mee met elk gesprek, dus de kolommen moeten
    dan al bestaan. Op een verse database maakt db.create_all() ze aan.
    """
    if 'proposals' not in existing:
        return
    cols = {c['name'] for c in sa_inspect(db.engine).get_columns('proposals')}
    # Stap 4: de uitslag (de tabel proposal_votes maakt db.create_all() aan).
    added = [(name, ddl) for name, ddl in (('phase_changed_at', 'TIMESTAMP NULL'),
                                           ('revised_at', 'TIMESTAMP NULL'),
                                           ('original_statement', 'TEXT NULL'),
                                           ('result', 'VARCHAR(12) NULL'),
                                           ('result_pct', 'FLOAT NULL'),
                                           ('votes_for', 'INTEGER NULL'),
                                           ('votes_against', 'INTEGER NULL'),
                                           ('votes_abstain', 'INTEGER NULL'),
                                           ('eligible_count', 'INTEGER NULL'),
                                           ('result_at', 'TIMESTAMP NULL'),
                                           # Herontwerp stap 1: het vraagstuk (de tabel issues
                                           # maakt db.create_all() eerder in de start aan).
                                           ('issue_id', 'INTEGER NULL REFERENCES issues(id)'))
             if name not in cols]
    if not added:
        return
    with db.engine.connect() as conn:
        for name, ddl in added:
            conn.execute(text(f'ALTER TABLE proposals ADD COLUMN {name} {ddl}'))
        conn.commit()


def _migrate_issues(existing):
    """
    Herontwerp stap 2: issues.thread_id (nullable), het gesprek met de
    gedeelde discussie. Vóór de backfill in app/issues.py, die het vult. Op
    een verse database maakt db.create_all() de kolom aan. Stap 6:
    issue_proposals.is_final. Stap 7: issues.followup_text en followup_at.
    """
    if 'issues' in existing:
        cols = {c['name'] for c in sa_inspect(db.engine).get_columns('issues')}
        added = [ddl for name, ddl in (
            ('thread_id', 'ADD COLUMN thread_id INTEGER NULL REFERENCES threads(id)'),
            # Stap 7: de vervolgtekst.
            ('followup_text', 'ADD COLUMN followup_text TEXT NULL'),
            ('followup_at', 'ADD COLUMN followup_at TIMESTAMP NULL'),
        ) if name not in cols]
        if added:
            with db.engine.connect() as conn:
                for ddl in added:
                    conn.execute(text(f'ALTER TABLE issues {ddl}'))
                conn.commit()
    # Stap 6: issue_proposals.is_final (nullable, NULL = gewoon voorstel). De
    # tabel issue_proposal_votes maakt db.create_all() aan.
    if 'issue_proposals' in existing:
        cols = {c['name'] for c in sa_inspect(db.engine).get_columns('issue_proposals')}
        if 'is_final' not in cols:
            with db.engine.connect() as conn:
                conn.execute(text('ALTER TABLE issue_proposals ADD COLUMN is_final BOOLEAN NULL'))
                conn.commit()


# Polijstronde van het vraagstuk-model: nullable kolommen per tabel. Op een
# verse database maakt db.create_all() ze aan; nieuwe tabellen ook.
_POLISH_COLUMNS = {
    # Events step 1d: the organiser chose "Not now" on the share card.
    'events': (('share_dismissed_at', 'TIMESTAMP NULL'),
               # Step 1h (K16): the time zone of the event; existing events get Amsterdam.
               ("timezone", "VARCHAR(64) NOT NULL DEFAULT 'Europe/Amsterdam'"),
               # Step 1j (K19): the voting rules and the phase of the event (the
               # table event_follows comes from db.create_all()). phase stays
               # NULL until events.migrate_rules copied the first issue's.
               ('support_threshold', 'INTEGER NOT NULL DEFAULT 5'),
               ('proposal_threshold_pct', 'INTEGER NOT NULL DEFAULT 50'),
               ('show_interim', 'BOOLEAN NOT NULL DEFAULT TRUE'),
               ('final_vote', 'BOOLEAN NOT NULL DEFAULT FALSE'),
               ('phase', 'VARCHAR(20) NULL'),
               # Step 1r (K27): the choice "After the event" (filled by _backfill_after_end).
               ('after_end', 'VARCHAR(10) NULL'),
               # Step 3b (E): the phases of its brand when it was made (app/phases.py); empty: all five.
               ('phase_set', 'VARCHAR(60) NULL'),
               # K28 (EVENT_MANUAL_CLOSE): when the organiser closed the event; empty: open.
               ('closed_at', 'TIMESTAMP NULL')),
    # User moderation step 1: suspension end and the anonymising fields (the
    # tables user_warnings and user_suspensions come from db.create_all()).
    'users': (('suspended_until', 'TIMESTAMP NULL'), ('deleted_at', 'TIMESTAMP NULL'),
              ('deleted_by_id', 'INTEGER NULL REFERENCES users(id)'), ('deleted_reason', 'TEXT NULL'),
              # Notifications step 1: preferences and the summary frequency.
              ('notif_prefs', 'TEXT NULL'), ('summary_frequency', 'VARCHAR(8) NULL'),
              # Representativeness 1b: "Mijn land" (ISO2); the tables
              # participant_profiles and issue_participation_stats come from db.create_all().
              ('country', 'VARCHAR(2) NULL'),
              # The country next to your name (29 December 2026, app/user_country.py).
              ('show_country', 'BOOLEAN NOT NULL DEFAULT FALSE'),
              ('country_always', 'BOOLEAN NOT NULL DEFAULT FALSE'),
              ('country_confirmed_at', 'TIMESTAMP NULL'),
              # Events step 1g (K14): the right to organise events (the table
              # event_organiser_requests comes from db.create_all()).
              ('can_organise_events', 'BOOLEAN NOT NULL DEFAULT FALSE'),
              ('organise_granted_by_id', 'INTEGER NULL REFERENCES users(id)'),
              ('organise_granted_at', 'TIMESTAMP NULL')),
    # Notifications step 3a-2: the de-dup key of a tick-driven notification
    # (the table itself comes from db.create_all() in step 3a-1).
    # Step 3b: in_app (NULL = true) and emailed_at for the per-event email.
    'notifications': (('event_key', 'VARCHAR(80) NULL'), ('in_app', 'BOOLEAN NULL'),
                      ('emailed_at', 'TIMESTAMP NULL'),
                      # Step 4: the warning or suspension a system notification is about.
                      ('warning_id', 'INTEGER NULL REFERENCES user_warnings(id)'),
                      ('suspension_id', 'INTEGER NULL REFERENCES user_suspensions(id)'),
                      # Events step 1g: the request to organise events it is about.
                      ('organiser_request_id', 'INTEGER NULL REFERENCES event_organiser_requests(id)')),
    # P2: het soort feit (media) en het kwaliteitsmerk van een feit.
    'posts': (('fact_type', 'VARCHAR(20) NULL'),
              # P5: een reactie bij een voorstel, met de versie (de tabel
              # issue_proposal_versions maakt db.create_all() aan).
              ('issue_proposal_id', 'INTEGER NULL REFERENCES issue_proposals(id)'),
              ('proposal_version', 'INTEGER NULL'),
              # Titel: een korte kern als kopregel (vertalingen: content_translations).
              ('fact_title', 'VARCHAR(100) NULL')),
    'quality_awards': (('fact_mark', 'BOOLEAN NULL'), ('fact_has_source', 'BOOLEAN NULL'),
                       ('fact_link_findable', 'BOOLEAN NULL'), ('fact_has_location', 'BOOLEAN NULL'),
                       ('fact_on_topic', 'BOOLEAN NULL'), ('fact_is_new', 'BOOLEAN NULL')),
    # P4: de planning als momenten en de eventgegevens (issue_event_days en,
    # P3, issue_follows maakt db.create_all() aan).
    'issues': (('starts_at', 'TIMESTAMP NULL'), ('adjust_starts_at', 'TIMESTAMP NULL'),
               ('vote_starts_at', 'TIMESTAMP NULL'), ('vote_ends_at', 'TIMESTAMP NULL'),
               ('event_name', 'VARCHAR(200) NULL'), ('event_note', 'TEXT NULL'),
               ('event_online_between', 'BOOLEAN NULL'),
               # K28 (EVENT_MANUAL_CLOSE): the vote of the current phase was stopped by closing the event.
               ('vote_stopped_at', 'TIMESTAMP NULL'),
               # FINAL_VOTE_PHASE: the phase of the final vote, planned and then as it was.
               ('final_vote_starts_at', 'TIMESTAMP NULL'), ('final_vote_ends_at', 'TIMESTAMP NULL'),
               # Archiving (delete flow step 1). Production already has it
               # (added by hand); this is a no-op there, but covers other DBs.
               ('archived_at', 'TIMESTAMP NULL'),
               # Events step 1b (the tables events and event_days come from db.create_all()).
               ('event_id', 'INTEGER NULL REFERENCES events(id)'), ('event_position', 'INTEGER NULL'),
               # Step 1q (D): the last activity (filled by new_markers.backfill_activity).
               ('last_activity_at', 'TIMESTAMP NULL'),
               # Step 1t (A1): the area of an issue (app/areas.py).
               ('area_scope', 'VARCHAR(10) NULL'), ('area_region', 'VARCHAR(10) NULL'),
               ('area_country', 'VARCHAR(2) NULL'), ('area_place', 'VARCHAR(120) NULL'),
               # Step 3b (B): the theme of an issue (app/themes.py).
               ('theme', 'VARCHAR(20) NULL'),
               # Step 3b (C): the district of an issue (the table districts comes from db.create_all()).
               ('area_district_id', 'INTEGER NULL REFERENCES districts(id)'),
               # Step 3b (E): the phases of its brand when it was made (app/phases.py); empty: all five.
               ('phase_set', 'VARCHAR(60) NULL')),
    # Delete rights step 1: a proposal can be soft-hidden (the table
    # moderation_actions comes from db.create_all()).
    'issue_proposals': (('hidden_at', 'TIMESTAMP NULL'),
                        ('hidden_by_id', 'INTEGER NULL REFERENCES users(id)')),
    # Delete rights step 2: the issue of a logged action (for the manage screen).
    'moderation_actions': (('issue_id', 'INTEGER NULL'),
                           # Events step 1m (K21): how many issues went with a deleted event.
                           ('amount', 'INTEGER NULL')),
    # Background figures step 1e: the name of the average as the source writes
    # it (English), translated with the fact (the table came in step 1b).
    # Step 3a: the chosen value per dimension of a Eurostat table (JSON).
    'fact_charts': (('average_name', 'VARCHAR(200) NULL'), ('filters', 'TEXT NULL'),
                    # Step 1t (B8): the round that chose the chart on request (Gekozen op verzoek van).
                    ('request_run_id', 'INTEGER NULL')),
    # Step 1t (B4, C1): a round on request (Andere grafiek, Grafiek vragen) with
    # the question, who asked, the chart it replaces; the relevance check (JSON).
    'chart_selection_runs': (('question', 'VARCHAR(300) NULL'), ('question_lang', 'VARCHAR(5) NULL'),
                             ('requested_by_id', 'INTEGER NULL'), ('replaces_post_id', 'INTEGER NULL'),
                             ('result_post_id', 'INTEGER NULL'), ('relevance', 'TEXT NULL')),
    # Background figures step 3c: the short labels of a Eurostat snapshot (JSON).
    'chart_snapshots': (('labels', 'TEXT NULL'),),
    # Background figures step 1g: a link laid by the AI (not "no person").
    'issue_proposal_facts': (('by_ai', 'BOOLEAN NOT NULL DEFAULT FALSE'),),
    # Step 1q (E): a report by the AI on a proposal, with the rule (the table
    # issue_reports comes from db.create_all()).
    'proposal_reports': (('source', 'VARCHAR(10) NULL'), ('rule', 'VARCHAR(20) NULL')),
}


# Multilingual step 6: the originals of content that used to have a column
# per language. Additive and nullable; a fresh database gets them from
# db.create_all(). The old columns are dropped after the content migration
# (content_migration.drop_old_columns).
_CONTENT_COLUMNS = {
    'quality_awards': (('explanation', 'VARCHAR(400) NULL'),),
    'quality_objections': (('ai_response', 'TEXT NULL'), ('ai_response_lang', 'VARCHAR(5) NULL')),
    'threads': (('eyebrow', 'VARCHAR(200) NULL'), ('title_prefix', "VARCHAR(300) NULL DEFAULT ''"),
                ('title_accent', 'VARCHAR(200) NULL'), ('title_suffix', "VARCHAR(50) NULL DEFAULT ''"),
                ('source_lang', 'VARCHAR(5) NULL')),
    # Multilingual phase 2: the language of a follow-up update (its issue's).
    'issue_followups': (('lang', 'VARCHAR(5) NULL'),),
    # The language of the note with a fact dispute (translated on request).
    'fact_disputes': (('lang', 'VARCHAR(5) NULL'),),
}



def _migrate_content_columns(existing):
    for table, columns in _CONTENT_COLUMNS.items():
        if table not in existing:
            continue
        cols = {c['name'] for c in sa_inspect(db.engine).get_columns(table)}
        added = [f'ALTER TABLE {table} ADD COLUMN {name} {ddl}' for name, ddl in columns if name not in cols]
        if added:
            with db.engine.connect() as conn:
                for ddl in added:
                    conn.execute(text(ddl))
                conn.commit()
    if 'issue_followups' in existing:
        # An update without a language takes its issue's (idempotent).
        with db.engine.connect() as conn:
            conn.execute(text('UPDATE issue_followups SET lang = (SELECT issues.lang FROM issues '
                              'WHERE issues.id = issue_followups.issue_id) WHERE lang IS NULL'))
            conn.commit()


def _migrate_polish(existing):
    """Polijstronde P1 tot en met P6: additieve, nullable kolommen, idempotent."""
    for table, columns in _POLISH_COLUMNS.items():
        if table not in existing:
            continue
        cols = {c['name'] for c in sa_inspect(db.engine).get_columns(table)}
        added = [f'ALTER TABLE {table} ADD COLUMN {name} {ddl}' for name, ddl in columns if name not in cols]
        if added:
            with db.engine.connect() as conn:
                for ddl in added:
                    conn.execute(text(ddl))
                conn.commit()
    _widen_fact_type(existing)
    _backfill_after_end(existing)


def _backfill_after_end(existing):
    """Step 1r (K27): events without a choice "After the event": 'public' when
    already made public, else 'later'. Only touches empty rows (idempotent)."""
    if 'events' not in existing:
        return
    with db.engine.connect() as conn:
        conn.execute(text("UPDATE events SET after_end = CASE WHEN shared_at IS NOT NULL "
                          "THEN 'public' ELSE 'later' END WHERE after_end IS NULL"))
        conn.commit()


def _widen_fact_type(existing):
    """Page consolidation step 2: posts.fact_type was VARCHAR(10); the new kind
    'nieuwsartikel' needs 13. Widen to VARCHAR(20), idempotent. SQLite (tests
    only) does not enforce the length."""
    dialect = db.engine.dialect.name
    if 'posts' not in existing or dialect not in ('postgresql', 'mysql'):
        return
    col = next((c for c in sa_inspect(db.engine).get_columns('posts') if c['name'] == 'fact_type'), None)
    length = getattr(col['type'], 'length', None) if col else None
    if length is None or length >= 20:
        return
    ddl = ('ALTER TABLE posts ALTER COLUMN fact_type TYPE VARCHAR(20)' if dialect == 'postgresql'
           else 'ALTER TABLE posts MODIFY COLUMN fact_type VARCHAR(20) NULL')
    with db.engine.connect() as conn:
        conn.execute(text(ddl))
        conn.commit()


# Indexen op veelgebruikte kolommen. Postgres maakt bij een foreign key niet
# vanzelf een index. De namen volgen SQLAlchemy (ix_<tabel>_<kolom>), zodat
# een verse database via db.create_all() (index=True in app/models.py) en een
# bestaande database via deze migratie hetzelfde schema krijgen.
_INDEXES = (
    ('posts', 'thread_id'),
    ('posts', 'parent_id'),
    ('posts', 'user_id'),
    ('quality_reports', 'award_id'),
    ('conduct_objections', 'case_id'),
    ('quality_promotions', 'user_id'),
    ('proposals', 'issue_id'),
    ('issues', 'created_by_id'),
    ('issues', 'thread_id'),
    ('issues', 'event_id'),  # events step 1b
    ('posts', 'issue_proposal_id'),  # polijstronde P5
    ('notifications', ('user_id', 'event_key')),  # notifications step 3a-2: the tick's de-dup lookup
    # Step 1t (A2.11): the filters and the order of Have your say.
    ('issues', 'area_region'),
    ('issues', 'area_country'),
    ('issues', 'phase'),
    ('issues', 'last_activity_at'),
)


def _migrate_indexes():
    """
    Additief en idempotent: alleen een index aanmaken als er nog geen index
    bestaat met precies die kolom (ook onder een andere naam). Draait na de
    kolommigraties; de tabellen zijn klein, het aanmaken duurt milliseconden.
    """
    insp = sa_inspect(db.engine)
    tables = set(insp.get_table_names())
    missing = []
    for table, column in _INDEXES:
        if table not in tables:
            continue
        columns = column if isinstance(column, tuple) else (column,)  # a composite index is a tuple
        indexed = {tuple(ix['column_names']) for ix in insp.get_indexes(table)}
        if columns not in indexed:
            missing.append((table, columns))
    if not missing:
        return
    with db.engine.connect() as conn:
        for table, columns in missing:
            conn.execute(text(f'CREATE INDEX ix_{table}_{"_".join(columns)} ON {table} ({", ".join(columns)})'))
        conn.commit()


def _migrate_stance(existing):
    """
    Forum fase B: post_likes.stance ('eens'/'oneens', nullable). Een like was
    altijd instemming, dus elke rij zonder richting wordt 'eens'. De backfill
    raakt alleen lege rijen en draait bij elke start (nieuwe rijen krijgen
    altijd een richting), dus herhalen is veilig. Vóór elke ORM-query op
    PostLike, zoals de oude-draad-opruiming in _seed_forum().
    """
    if 'post_likes' not in existing:
        return
    cols = {c['name'] for c in sa_inspect(db.engine).get_columns('post_likes')}
    with db.engine.connect() as conn:
        if 'stance' not in cols:
            conn.execute(text('ALTER TABLE post_likes ADD COLUMN stance VARCHAR(10) NULL'))
        conn.execute(text("UPDATE post_likes SET stance = 'eens' WHERE stance IS NULL"))
        conn.commit()


def _migrate_digest_user(existing):
    """
    Fase E, stap 5b: users.digest_email, last_digest_at en has_unread_digest
    (alle nullable, geen backfill: NULL betekent e-mail aan, nog nooit een
    samenvatting, niets ongelezen). Vóór elke ORM-query op User. De tabellen
    proposal_follows en digests maakt db.create_all() aan.
    """
    if 'users' not in existing:
        return
    cols = {c['name'] for c in sa_inspect(db.engine).get_columns('users')}
    added = [(name, ddl) for name, ddl in (('digest_email', 'BOOLEAN NULL'),
                                           ('last_digest_at', 'TIMESTAMP NULL'),
                                           ('has_unread_digest', 'BOOLEAN NULL'))
             if name not in cols]
    if not added:
        return
    with db.engine.connect() as conn:
        for name, ddl in added:
            conn.execute(text(f'ALTER TABLE users ADD COLUMN {name} {ddl}'))
        conn.commit()


def _migrate_user_lang(existing):
    """
    users.lang (nullable, "nl" or "en"): the stored language preference. No
    backfill: existing users get it at their next language switch; until then
    the digest falls back to Dutch. Runs before any ORM query on User.
    """
    if 'users' not in existing:
        return
    cols = {c['name'] for c in sa_inspect(db.engine).get_columns('users')}
    if 'lang' in cols:
        return
    with db.engine.connect() as conn:
        conn.execute(text('ALTER TABLE users ADD COLUMN lang VARCHAR(5) NULL'))
        conn.commit()


def _migrate_quality_status(existing):
    """
    Forum fase C2: users.quality_status (nullable, NULL = reader). Geen
    backfill: de status wordt herberekend zodra een oordeel wordt geschreven.
    Vóór elke ORM-query op User, net als de andere users-kolommen. De tabellen
    app_settings en quality_promotions maakt db.create_all() aan.
    """
    if 'users' not in existing:
        return
    cols = {c['name'] for c in sa_inspect(db.engine).get_columns('users')}
    if 'quality_status' in cols:
        return
    with db.engine.connect() as conn:
        conn.execute(text('ALTER TABLE users ADD COLUMN quality_status VARCHAR(12) NULL'))
        conn.commit()
    # Eenmalig, alleen nu de kolom nieuw is: bestaande toekenningen meetellen
    # (zie _initial_status_backfill, na het seeden in create_app).
    _QUALITY_STATUS_COLUMN_ADDED.add(tenants.slug())


# The brands (slugs) whose users table got the column at this start.
_QUALITY_STATUS_COLUMN_ADDED = set()


def _initial_status_backfill():
    """Eenmalige, alleen-omhoog herberekening voor gebruikers die al
    toegekende kwaliteitsbijdragen hadden toen fase C2 werd ingevoerd."""
    from app.models import Post, QualityAward
    from app.status import recalc_user
    user_ids = {uid for (uid,) in db.session.query(Post.user_id)
                .join(QualityAward, QualityAward.post_id == Post.id)
                .filter(QualityAward.status == 'toegekend', Post.user_id.isnot(None)).distinct()}
    for uid in user_ids:
        recalc_user(uid)


def _migrate_show_real_name(existing):
    """
    users.show_real_name (nullable, standaard FALSE): iedereen verschijnt in
    het forum als pseudoniem tot hij zelf iets anders kiest. Alleen de vier
    demo-accounts (geen echte personen; hun berichten tonen bewust namen als
    "Jan Hofman (demo)") gaan bij het toevoegen van de kolom op TRUE. Net als
    _migrate_roles eenmalig en in één transactie, vóór elke ORM-query op User.
    """
    if 'users' not in existing:
        return
    cols = {c['name'] for c in sa_inspect(db.engine).get_columns('users')}
    if 'show_real_name' in cols:
        return
    from app.routes.forum import DEMO_USER_EMAILS
    with db.engine.connect() as conn:
        conn.execute(text('ALTER TABLE users ADD COLUMN show_real_name BOOLEAN NULL DEFAULT FALSE'))
        conn.execute(text('UPDATE users SET show_real_name = FALSE WHERE show_real_name IS NULL'))
        for email in DEMO_USER_EMAILS.values():
            conn.execute(text('UPDATE users SET show_real_name = TRUE WHERE LOWER(email) = :e'),
                         {'e': email.lower()})
        conn.commit()


def _migrate_username_and_backfill(insp, existing, is_pg):
    """
    username/author_username vereisen een Python-backfill-stap tússen
    'kolom toevoegen' en 'NOT NULL zetten' — dat past niet in de generieke
    alters-batch hierboven (die voert alles blind uit, geen ruimte voor
    logica ertussenin). Daarom een eigen, strikt-sequentiële functie.

    Idempotent: elke fase checkt zijn eigen voorwaarde (kolom bestaat al?
    nog NULL-rijen? index bestaat al?), dus herhaald draaien — ook na een
    eerdere gedeeltelijke mislukking — is veilig en hervat waar het bleef.
    De NOT NULL-constraint wordt pas gezet als de allerlaatste sub-stap,
    nooit vóór de backfill: bij een fout halverwege blijft de database een
    werkende (nullable, deels gevulde) tussentoestand, nooit een kapotte.
    """
    if 'users' not in existing:
        return

    # ── 1. users.username: kolom toevoegen (nog nullable) ────────────────
    user_cols = {c['name']: c for c in insp.get_columns('users')}
    if 'username' not in user_cols:
        with db.engine.connect() as conn:
            conn.execute(text('ALTER TABLE users ADD COLUMN username VARCHAR(30) NULL'))
            conn.commit()

    # ── 2. Python-backfill van elke NULL-username ─────────────────────────
    from app.models import User
    if User.query.filter(User.username.is_(None)).count():
        _backfill_usernames()

    # ── 3. NOT NULL zetten, alleen als dat nog niet zo is ─────────────────
    user_cols = {c['name']: c for c in sa_inspect(db.engine).get_columns('users')}
    if user_cols['username'].get('nullable', True):
        with db.engine.connect() as conn:
            if is_pg:
                conn.execute(text('ALTER TABLE users ALTER COLUMN username SET NOT NULL'))
            else:
                conn.execute(text('ALTER TABLE users MODIFY COLUMN username VARCHAR(30) NOT NULL'))
            conn.commit()

    # ── 4. Hoofdletter-ongevoelige unieke index, los van kolom-status ─────
    # (MySQL's standaard-collation is al _ci, dus een gewone UNIQUE INDEX
    # volstaat daar; Postgres heeft een functionele LOWER()-index nodig.
    # SQLite — alleen relevant voor lokaal testen, nooit een echt
    # deploy-doel — is standaard hoofdlettergevoelig, dus COLLATE NOCASE.)
    dialect = db.engine.dialect.name
    index_names = {ix['name'] for ix in sa_inspect(db.engine).get_indexes('users')}
    if 'uq_users_username_ci' not in index_names and 'uq_users_username' not in index_names:
        with db.engine.connect() as conn:
            if is_pg:
                conn.execute(text(
                    'CREATE UNIQUE INDEX IF NOT EXISTS uq_users_username_ci ON users (LOWER(username))'
                ))
            elif dialect == 'sqlite':
                conn.execute(text(
                    'CREATE UNIQUE INDEX IF NOT EXISTS uq_users_username_ci ON users (username COLLATE NOCASE)'
                ))
            else:
                conn.execute(text('ALTER TABLE users ADD UNIQUE INDEX uq_users_username (username)'))
            conn.commit()

    # ── posts.author_username: zelfde sequentiële aanpak ──────────────────
    if 'posts' not in existing:
        return

    post_cols = {c['name']: c for c in sa_inspect(db.engine).get_columns('posts')}
    if 'author_username' not in post_cols:
        with db.engine.connect() as conn:
            conn.execute(text('ALTER TABLE posts ADD COLUMN author_username VARCHAR(30) NULL'))
            conn.commit()

    from app.models import Post
    if Post.query.filter(Post.author_username.is_(None)).count():
        # Posts met een nog-bestaande auteur: username via join backfillen.
        with db.engine.connect() as conn:
            conn.execute(text(
                'UPDATE posts SET author_username = '
                '(SELECT username FROM users WHERE users.id = posts.user_id) '
                'WHERE posts.author_username IS NULL AND posts.user_id IS NOT NULL'
            ))
            conn.commit()
        # Tombstone-posts (user_id IS NULL, account al losgekoppeld/verwijderd):
        # gedeelde placeholder, geen per-post gok — zie forum_post_verwijderen()
        # voor hetzelfde gedrag bij toekomstige verwijderingen.
        Post.query.filter(Post.author_username.is_(None)).update(
            {Post.author_username: 'deleted_user'}, synchronize_session=False
        )
        db.session.commit()

    post_cols = {c['name']: c for c in sa_inspect(db.engine).get_columns('posts')}
    if post_cols['author_username'].get('nullable', True):
        with db.engine.connect() as conn:
            if is_pg:
                conn.execute(text('ALTER TABLE posts ALTER COLUMN author_username SET NOT NULL'))
            else:
                conn.execute(text('ALTER TABLE posts MODIFY COLUMN author_username VARCHAR(30) NOT NULL'))
            conn.commit()


def _backfill_usernames():
    """
    Wijst een unieke username toe aan elke User zonder username. De 4 demo-
    gebruikers krijgen hun vaste, herkenbare namen; elke andere bestaande
    gebruiker (bv. een admin/moderator-account van vóór dit veld bestond)
    krijgt de placeholder 'user_<id>' — hetzelfde 'user_'-prefixschema als
    nieuwe Google-OAuth-accounts (zie auth.py), zodat één simpele check
    (username.startswith('user_')) overal betrouwbaar detecteert dat de
    gebruiker nog een eigen gebruikersnaam moet kiezen bij eerstvolgende
    login.
    """
    from app.models import User
    from app.utils import is_username_blacklisted

    from app.routes.forum import DEMO_USER_EMAILS
    DEMO_USERNAMES = {DEMO_USER_EMAILS[key]: name for key, name in
                      (('jan', 'jan_h'), ('fatima', 'fatima_e'), ('sarah', 'sarah_c'), ('marcus', 'marcus_o'))}

    taken = {u.username.lower() for u in User.query.filter(User.username.isnot(None)).all()}
    rows = User.query.filter(User.username.is_(None)).order_by(User.id).all()

    for user in rows:
        candidate = DEMO_USERNAMES.get(user.email, f'user_{user.id}')
        base, n = candidate, 1
        while candidate.lower() in taken or is_username_blacklisted(candidate):
            n += 1
            candidate = f'{base}{n}'[:20]
        user.username = candidate
        taken.add(candidate.lower())

    db.session.commit()


def _prepare_database():
    """The tables and migrations of the current brand's database, and the
    demo content where the brand has it (idempotent)."""
    db.create_all()
    _migrate_columns()
    if tenants.setting('DEMO_CONTENT', default=False):
        from app.routes.forum import _seed_forum
        _seed_forum()
        from app.quality import seed_demo_awards
        seed_demo_awards()
    if tenants.slug() in _QUALITY_STATUS_COLUMN_ADDED:
        _initial_status_backfill()


def _prepare_brands(app):
    """The start: migrate the database of every brand, or with
    MIGRATE_AT_START off only check its schema (app/migrations.py). A failure
    of gu stops the start; another brand gets a 503 (tenants.mark_broken)."""
    from app import migrations
    migrations.start(app)


def create_app():
    # sqlite is uitsluitend een test-artefact in dit project (productie=Neon/
    # Postgres, lokale fallback=MySQL) — een sqlite-DATABASE_URL mag dus nooit
    # 'production'-gedrag triggeren (Talisman force_https/secure cookies,
    # logging-niveau), anders redirect Talisman testrequests naar https en
    # kan de Flask-testclient (die gewoon http gebruikt) de app niet bereiken.
    _db_url = os.environ.get("DATABASE_URL", "")
    # GUF_ENV=test (tests/conftest.py): the tests against PostgreSQL are not
    # production either.
    _production = (os.environ.get("GUF_ENV") != "test"
                   and bool(_db_url) and not _db_url.startswith("sqlite"))
    logging.basicConfig(level=logging.WARNING if _production else logging.DEBUG)
    app = tenants.TenantFlask(__name__)
    app.session_interface = _SessionInterface()
    app.config.from_object(Config)
    # Every brand its own secret and its own database, none shared, and no
    # other brand on gu's names (app/tenants.py).
    tenants.check_databases(app)
    tenants.check_secrets(app)
    tenants.check_settings(app)
    tenants.check_palettes(app)
    from app import areas as _area_kinds
    _area_kinds.check_scopes(app)
    from app import phases as _phases
    _phases.check(app)
    # Links in mails on the primary domain of the brand (app/tenants.py,
    # external_url): in production; elsewhere they follow the request.
    app.config["TENANT_URLS"] = _production
    # The Neon pool options only for Postgres, from the URI the app really
    # uses (a test may have replaced it after config.py was imported).
    app.config["SQLALCHEMY_ENGINE_OPTIONS"] = engine_options(app.config["SQLALCHEMY_DATABASE_URI"])
    # Pas hier bepalen (niet als Config-class-attribuut) zodat dit de
    # SQLALCHEMY_DATABASE_URI van DEZE app-instantie volgt, inclusief
    # test-fixtures die dat attribuut na het importeren van config.py nog
    # overschrijven — zie ratelimit_storage_uri() in config.py.
    app.config["RATELIMIT_STORAGE_URI"] = ratelimit_storage_uri(
        app.config["SQLALCHEMY_DATABASE_URI"]
    )

    db.init_app(app)
    bcrypt.init_app(app)
    login_manager.init_app(app)
    limiter.init_app(app)

    from flask_login import user_logged_in
    from app import i18n
    from app import content_i18n  # noqa: F401  (a deleted object takes its translations along)
    from app import background_figures  # noqa: F401  (a removed chart is remembered; rounds after commit)

    @user_logged_in.connect_via(app)
    def _apply_stored_lang(sender, user, **extra):
        # Open the site in the user's stored language, also on a new device,
        # and remember it in the language cookie.
        if i18n.is_enabled(getattr(user, 'lang', None)):
            session['lang'] = user.lang
            i18n.remember(user.lang)

    @user_logged_in.connect_via(app)
    def _join_remembered_events(sender, user, **extra):
        # Events step 1o3 (K24): the events opened in this browser without an
        # account (the cookie of K20) become participations at login.
        from app import events as _events
        if _events.join_remembered(user):
            db.session.commit()

    oauth.init_app(app)
    def get_locale():
        # In this order: the session's language, the language cookie (the
        # choice, kept for a year), the browser's best enabled match, else the
        # visitor fallback (English; DEFAULT_LANGUAGE stays for the rest).
        # Step 1o8 (B): Babel gets the format locale of the language (en: en_GB);
        # i18n.current() gives the language itself.
        for code in (session.get('lang'), request.cookies.get(i18n.LANG_COOKIE)):
            if i18n.is_enabled(code):
                return i18n.format_locale(code)
        return i18n.format_locale(request.accept_languages.best_match(
            i18n.enabled_codes(), default=i18n.visitor_fallback_language()))

    app.config['LANG_COOKIE_SECURE'] = _production

    @app.after_request
    def _set_lang_cookie(response):
        code = g.pop('_remember_lang', None)
        if code and request.cookies.get(i18n.LANG_COOKIE) != code:
            response.set_cookie(i18n.LANG_COOKIE, code, max_age=i18n.LANG_COOKIE_MAX_AGE, path='/',
                                samesite='Lax', secure=app.config['LANG_COOKIE_SECURE'], httponly=True)
        return response

    babel.init_app(app, locale_selector=get_locale)
    i18n.install_brand_catalogues(babel, app)
    # Dates in the order of the language (ja, ko: 2026年12月8日), the fixed patterns of
    # the templates unchanged for the other languages (i18n.date_pattern).
    app.jinja_env.filters.update(dateformat=i18n.format_date, datetimeformat=i18n.format_datetime)
    oauth.register(
        name='google',
        client_id=app.config['GOOGLE_CLIENT_ID'],
        client_secret=app.config['GOOGLE_CLIENT_SECRET'],
        server_metadata_url='https://accounts.google.com/.well-known/openid-configuration',   # gu's client
        client_kwargs={'scope': 'openid email profile'},
    )

    _csp = {
        'default-src': "'self'",
        'script-src': ["'self'", "'unsafe-inline'"],
        'style-src': ["'self'", "'unsafe-inline'"],
        'font-src': "'self'",   # Inter is hosted here (static/fonts), not at Google Fonts
        'img-src': ["'self'", 'data:'],
        'connect-src': ["'self'", 'https://api.anthropic.com'],
        'frame-ancestors': "'none'",
        'object-src': "'none'",
        'base-uri': "'self'",
    }
    talisman.init_app(
        app,
        force_https=_production,
        strict_transport_security=_production,
        session_cookie_secure=_production,
        session_cookie_http_only=True,
        frame_options='DENY',
        content_security_policy=_csp,
    )

    @app.errorhandler(403)
    def forbidden(e):
        """The page "No access"; a request of a script or an address for machines gets no HTML page."""
        if e.response is not None or request.blueprint == 'intern':
            return e
        if (request.headers.get('X-Requested-With') or request.headers.get('X-GU-Background') or request.is_json
                or request.accept_mimetypes.best == 'application/json'):
            # TRANSLATORS: the one sentence on the page for someone who may not see it (403).
            return jsonify({'error': 'forbidden', 'message': gettext('You may not view this page.')}), 403
        return render_template('403.html'), 403

    from app.utils import landing_refused
    app.after_request(landing_refused)

    @app.errorhandler(404)
    def not_found(e):
        return render_template('404.html'), 404

    @app.errorhandler(500)
    def server_error(e):
        from app import mail as _mail
        # Flask wraps an uncaught exception in an InternalServerError (the real
        # one is .original_exception): without unwrapping it every crash would
        # be the same kind of error and suppress the others' mail.
        _mail.report_error(getattr(e, "original_exception", e))
        return render_template('500.html'), 500

    @app.errorhandler(429)
    def too_many_requests(e):
        app.logger.warning(
            f"Rate-limit overschreden: {request.method} {request.path} "
            f"van {real_client_ip()}"
        )
        msg = (gettext('Too many attempts. Please try again in a minute.'))
        if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
            return jsonify({'error': 'rate_limited', 'message': msg}), 429
        flash(msg, 'error')
        if request.endpoint == 'forum.forum_thread':
            return redirect(request.path + '#composer')
        _path_map = {
            '/aanmelden': 'social.aanmelden',
            '/wachtwoord-vergeten': 'auth.wachtwoord_vergeten',
            '/feedback': 'main.index',
            '/uitnodiging': 'main.index',
            '/events': 'events.lookup',   # events step 1g: the page Events, with the field for an event code
        }
        if request.endpoint == 'events.page':   # events step 1i: too many unknown codes on /<code>
            return redirect(url_for('events.lookup'))
        return redirect(url_for(_path_map.get(request.path, 'auth.login')))

    @login_manager.unauthorized_handler
    def _unauthorized():
        from app import sessions
        return sessions.unauthorized()

    @app.before_request
    def enforce_session_timeout():
        """Sessions (app/sessions.py): signed out after the idle time of the
        role or 7 days after signing in; background requests are no activity."""
        from app import sessions
        return sessions.enforce()

    _USERNAME_CHOICE_EXEMPT = {'auth.kies_gebruikersnaam', 'auth.logout', 'static'}

    @app.before_request
    def enforce_username_choice():
        """
        Pseudoniem-model (fase 1): een account met een placeholder-username
        (het 'user_'-prefixschema, zie _backfill_usernames() en
        auth_google_callback()) moet eerst een eigen naam kiezen vóór het
        de rest van de site kan gebruiken. Als before_request-hook i.p.v.
        alleen een check in login() zodat dit ELKE binnenkomstroute dekt
        (wachtwoord-login, Google-OAuth, een sessie die al bestond toen dit
        veld werd toegevoegd) — niet slechts één van de twee login-paden.
        """
        from flask_login import current_user as _cu
        if not _cu.is_authenticated:
            return
        if not (_cu.username or '').startswith('user_'):
            return
        if request.endpoint in _USERNAME_CHOICE_EXEMPT:
            return
        return redirect(url_for('auth.kies_gebruikersnaam'))

    _COUNTRY_STEP_EXEMPT = {'auth.kies_land', 'auth.kies_gebruikersnaam', 'auth.logout', 'static',
                            'main.set_lang', 'main.privacy'}

    @app.before_request
    def enforce_country_step():
        """A brand with COUNTRY_REQUIRED (app/user_country.py): a signed-in member
        whose country is not confirmed yet first gets the one-time step
        /kies-land, then goes on to the page they asked for. Not for background
        requests, files, or a request that does not ask for a page."""
        from flask_login import current_user as _cu
        if not _cu.is_authenticated or request.endpoint in _COUNTRY_STEP_EXEMPT or request.endpoint is None:
            return
        from app import sessions, user_country
        if sessions.is_background() or not user_country.needs_step(_cu):
            return
        if request.method == 'GET':
            if not request.accept_mimetypes.accept_html:
                return
            target = request.full_path.rstrip('?')
        else:
            target = None   # a POST is not done later (as after a session ran out)
        return redirect(url_for('auth.kies_land', next=target))

    from app.routes import main, auth, forum_bp, profile_bp, admin_bp, social, intern, issues_bp
    app.register_blueprint(main)
    app.register_blueprint(auth)
    app.register_blueprint(forum_bp)
    app.register_blueprint(profile_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(social)
    app.register_blueprint(intern)
    app.register_blueprint(issues_bp)
    from app.routes.events import events_bp
    from app import events as _ev
    _ev.register_converter(app)   # step 1i: /<code> (before the blueprint uses it)
    app.register_blueprint(events_bp)

    from app.cli import register_cli
    register_cli(app)

    # Monthly figures (app/metrics.py): page views counted on the server, in
    # memory, without cookies, IP addresses or users; written once an hour.
    from app import metrics as _metrics
    _metrics.init_app(app)

    from app.utils import linkify
    app.jinja_env.filters['linkify'] = linkify

    # pass_context: Jinja works out a filter on a constant (80|percent) when it compiles the
    # template, so the language of the first reader would stay for everyone.
    from jinja2 import pass_context

    @pass_context
    def decimal_filter(_context, value, digits=0):
        """Step 1q: a number in the reader's language with a fixed number of
        decimals (Babel), as on the country overview (2.50 is 2,50 in nl)."""
        if value is None:
            return '-'
        from babel.numbers import format_decimal
        pattern = '#,##0' + ('.' + '0' * digits if digits else '')
        return format_decimal(value, format=pattern, locale=i18n.format_locale(i18n.current()))
    app.jinja_env.filters['decimal'] = decimal_filter

    @pass_context
    def percent_filter(_context, value):
        """A whole percentage in the reader's language (2 is 2% in nl, 2 % in de)."""
        from app.charts import format_value
        return format_value(value, i18n.format_locale(i18n.current()), '%', decimals=0)
    app.jinja_env.filters['percent'] = percent_filter

    def unread_notifications():
        """Step M1: the number on the bell in the header (notifications.unread_total:
        one COUNT per request, an unread summary counts as one)."""
        from flask_login import current_user
        from app import notifications
        return notifications.unread_total(current_user)
    app.jinja_env.globals['unread_notifications'] = unread_notifications
    # Step 1o4: the name of a phase as on the phase bar, in quotes (T11), also in the summary email.
    from app.issue_lifecycle import quoted_phase
    app.jinja_env.globals['quoted_phase'] = quoted_phase
    # Step 1o5 (T11): a name or title in the quotes of the reader's language.
    from app.i18n import quoted as _quoted
    app.jinja_env.globals['quoted'] = _quoted
    from app.i18n import quoted_list as _quoted_list
    app.jinja_env.globals['quoted_list'] = _quoted_list
    from app.models import deleted_label
    app.jinja_env.globals['deleted_label'] = deleted_label
    # Step 1q (D): the blue dot before what is new (behind NEW_MARKERS).
    from app import new_markers as _nm
    from flask_login import current_user as _cu
    app.jinja_env.globals['new_item'] = lambda created_at, author_id, previous: (
        'new' if _nm.is_new_item(created_at, author_id, previous, _cu) else '')
    app.jinja_env.globals['new_menu_dot'] = lambda: _nm.menu_dot(_cu)
    app.jinja_env.globals['new_markers_on'] = lambda: _nm.enabled()
    # Multi-tenant step 3: the pages, files, functions and colours of the brand.
    app.jinja_env.globals['brand_page'] = tenants.page
    app.jinja_env.globals['brand_asset'] = tenants.asset
    app.jinja_env.globals['has_feature'] = tenants.has_feature
    app.jinja_env.globals['theme_css'] = tenants.theme_css
    app.jinja_env.globals['brand_stylesheet'] = tenants.stylesheet
    app.jinja_env.globals['brand_style_element'] = lambda: tenants.setting('STYLE_ELEMENT')
    from app.routes.auth import google_enabled
    app.jinja_env.globals['google_enabled'] = google_enabled
    from app import user_country as _uc
    app.jinja_env.globals['user_country_tag'] = _uc.tag

    @app.context_processor
    def inject_brand():
        from datetime import date as _date
        return {'site_name': tenants.setting('SITE_NAME'), 'site_short': tenants.setting('SITE_SHORT_NAME'),
                'brand_in_preparation': tenants.in_preparation(), 'brand_contact': tenants.setting('CONTACT_ADDRESS'),
                'brand_privacy': tenants.setting('PRIVACY_ADDRESS'),
                'brand_ink': tenants.tokens()['--gu-accent-ink'],
                'brand_year': _date.today().year}

    @app.before_request
    def _new_markers_since():
        """Step 1q (D): keep the first moment the switch was on, once."""
        if _nm.enabled() and not _nm.since_known():
            _nm.ensure_since()

    from app import events as _events

    from app import areas as _areas
    from app import themes as _themes
    from app import phases as _phase_rules
    from app import explainer as _explainer

    @app.context_processor
    def inject_babel():
        """Inject babel utilities and the language register into templates."""
        # The selector above, fresh for this request; its language ("en"), not the format locale (en_GB).
        lang = i18n.normalize(get_locale())
        return dict(
            fr_of=i18n.fr_of,   # step 1o8 (C): "de" or "d'" before a name in French
            areas=_areas,       # step 1t (A): the area of an issue (labels, regions)
            themes=_themes,
            phase_rules=_phase_rules,   # step 3b (E): the phases of the brand     # step 3b (B): the themes of the brand
            _=gettext,
            # The same language gettext picks (session, else Accept-Language).
            lang=lang,
            text_dir=i18n.text_direction(lang),
            # A machine translation says so in the footer (register: reviewed).
            machine_translated=not i18n.is_reviewed(str(lang)),
            # The language switcher: the enabled languages (code, name).
            languages=i18n.enabled_languages(),
            auto_translate_default=i18n.auto_translate_default,
            language_name_in=i18n.language_name_in,
            language_name=i18n.language_name,
            # Step 1u: the explainer video of the reader's language, or None (app/explainer.py).
            explainer_video=_explainer.for_language,
            explainer_issue=_explainer.for_issue,
            explainer_use=_explainer.use,
            explainer_used=_explainer.used,
            # Content in several languages (multilingual step 6).
            content_i18n=content_i18n,
            # Events (docs/events.md): the switch EVENTS, for the templates.
            events_on=_events.enabled(app),
            event_where=_events.where,
            # Step 1h (K16): the first day of an event in its own time zone, with the city.
            event_when_short=_events.when_short,
            # Step 1o3 (K24): the place on its own line, the menu item for events and the
            # event of this page; whether an issue is inside an event that is not shared.
            event_place=_events.place, event_menu=_events.menu_entry, page_event=_events.page_event,
            event_dates=_events.dates_short, event_city=_events.city,
            # Step 1o6 (T12): the city of a time zone by its name, in the reader's language.
            tz_city=lambda name: _events.timezone_city(name, i18n.current()),
            platform_tz=_events.PLATFORM_TIMEZONE, tz_next_id=_events.tz_next_id,
            event_inside=_events.inside,
            event_return_path=_events.return_path,
        )

    @app.context_processor
    def inject_saved():
        """Step 1r (C1): which form was just saved (templates/_saved.html)."""
        from app.utils import saved_form
        return {'saved_form': saved_form}

    _serve_static = app.view_functions['static']

    def static_or_old_address(filename):
        """An old address of a brand's own file (before static/brands/<slug>/)
        sends on to the new one (tenants.old_file); everything else as before."""
        new = tenants.old_file(filename)
        if new:
            return redirect(new, 301)
        return _serve_static(filename=filename)

    app.view_functions['static'] = static_or_old_address

    @app.context_processor
    def inject_asset_version():
        """Versie-parameter op statische bestanden, zodat een CSS-wijziging na
        een deploy meteen bij terugkerende bezoekers aankomt (cache-bust)."""
        def static_v(filename):
            try:
                mtime = int(os.path.getmtime(os.path.join(app.static_folder, filename)))
            except OSError:
                mtime = 0
            return url_for('static', filename=filename, v=mtime)
        return {'static_v': static_v}

    from app.models import never_reuse_ids
    never_reuse_ids()
    with app.app_context():
        _prepare_brands(app)

    from werkzeug.middleware.proxy_fix import ProxyFix
    # Alleen proto en host (voor https-redirect_uri's). x_for=0: REMOTE_ADDR
    # mag nooit uit het vervalsbare X-Forwarded-For komen; het client-IP komt
    # uit real_client_ip() in app/utils.py.
    # Brands (app/tenants.py): the brand follows from the domain, in a layer
    # right after ProxyFix (so with the forwarded host), before Flask opens
    # the session. An unknown domain gets a bare 404.
    app.wsgi_app = ProxyFix(tenants.HostCheck(app.wsgi_app, production=_production,
                                              enabled=app.config.get('HOST_CHECK', True),
                                              multitenant=lambda: bool(app.config.get('MULTITENANT')),
                                              brands=lambda: [(t.slug, t.primary_domain, tenants.is_broken(t.slug))
                                                              for t in tenants.started(app)]),
                            x_for=0, x_proto=1, x_host=1)

    return app
