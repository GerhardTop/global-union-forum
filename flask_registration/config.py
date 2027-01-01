import os
from datetime import timedelta
from dotenv import load_dotenv

load_dotenv(override=False)


def _require_env(key: str) -> str:
    val = os.environ.get(key)
    if not val:
        raise RuntimeError(f"Required environment variable '{key}' is not set")
    return val


def _build_db_url():
    url = os.environ.get("DATABASE_URL", "")
    if url:
        if url.startswith("postgres://"):
            url = url.replace("postgres://", "postgresql://", 1)
        return url
    return (
        f"mysql+pymysql://{os.environ.get('DB_USER', 'root')}:"
        f"{os.environ.get('DB_PASSWORD', '')}@"
        f"{os.environ.get('DB_HOST', 'localhost')}:"
        f"{os.environ.get('DB_PORT', '3306')}/"
        f"{os.environ.get('DB_NAME', 'flask_registration')}"
    )


# Neon (Postgres on Render) can drop an idle connection: test a connection
# before use and replace connections older than five minutes. Only for
# Postgres: on SQLite these options do nothing useful, and for an in-memory
# database a replaced connection is an empty database.
NEON_ENGINE_OPTIONS = {
    "pool_pre_ping": True,   # test connectie vóór gebruik; maakt nieuwe aan als Neon sliep
    "pool_recycle": 300,     # vervang connecties ouder dan 5 minuten
}


def engine_options(db_uri: str) -> dict:
    """The SQLAlchemy engine options for this database URI: the Neon pool
    options for Postgres, none for anything else (SQLite in the tests)."""
    if (db_uri or "").startswith(("postgresql", "postgres")):
        return dict(NEON_ENGINE_OPTIONS)
    return {}


def ratelimit_storage_uri(db_uri: str) -> str:
    """
    Flask-Limiter/`limits` heeft geen ingebouwde SQL-backend; app/
    rate_limit_storage.py registreert een eigen 'postgresql'/'sqlite'-
    backend die dezelfde database hergebruikt, zodat rate-limit-tellers een
    container-herstart op Render overleven (zie die module voor het volledige
    verhaal). We hergebruiken hier gewoon de al-berekende SQLALCHEMY_DATABASE_URI
    — geen aparte connectiestring nodig.

    Voor elk ander schema (bv. de lokale MySQL-fallback in _build_db_url()
    hierboven, wanneer DATABASE_URL niet gezet is) valt dit terug op
    'memory://', exact het gedrag van vóór deze module — dat pad wordt nooit
    in productie gebruikt en geen enkele bestaande test hoeft hiervoor aangepast.

    Bewust GEEN class-attribuut op Config (en dus niet vanuit de class-body
    hierboven aangeroepen): meerdere testfiles overschrijven
    Config.SQLALCHEMY_DATABASE_URI ná het importeren van deze module, vlak
    vóór create_app(). Een hier-al-berekend class-attribuut zou dat nooit
    zien (bevroren op de waarde van de allereerste import van config.py) en
    zo een testbestand tegen een verkeerde database aan laten praten. Daarom
    wordt dit pas in create_app() aangeroepen, met de dan-geldende waarde uit
    app.config — zie app/__init__.py.
    """
    scheme = db_uri.split("://", 1)[0]
    if scheme in ("postgresql", "sqlite"):
        return db_uri
    return "memory://"


# ── Languages ─────────────────────────────────────────────────────────────
# The language register: every language the platform knows, with its name in
# its own language, its English name (for AI prompts), its writing direction
# and whether a native speaker reviewed the translation (reviewed False: a
# machine translation, the footer says so). app/i18n.py reads it; nothing
# else keeps its own list of languages. "world": the words for "the world" in the
# language, that make the region of a background figure the world
# (background_figures.region_for). "own_date_order": a date in the order of the
# language (CLDR skeletons: 2026年12月8日) instead of the fixed patterns of the code
# (d MMM y: 8 Dec 2026), for languages that do not write day, month, year
# (i18n.date_pattern).
LANGUAGES = [
    {"code": "nl", "name": "Nederlands", "english": "Dutch", "dir": "ltr", "reviewed": True,
     "world": ("wereld", "wereldwijd", "mondiaal")},
    # Step 1o8 (B): English dates, times and numbers in the British form ("Friday 15 January"):
    # "format" is the locale Babel formats with; the language of the site stays "en".
    {"code": "en", "name": "English", "english": "English", "dir": "ltr", "reviewed": True, "format": "en_GB",
     "world": ("world", "global", "globally")},
    {"code": "de", "name": "Deutsch", "english": "German", "dir": "ltr", "reviewed": False,
     "world": ("welt", "weltweit", "global")},
    {"code": "es", "name": "Español", "english": "Spanish", "dir": "ltr", "reviewed": False,
     "world": ("mundo", "mundial", "global")},
    {"code": "fr", "name": "Français", "english": "French", "dir": "ltr", "reviewed": False,
     "world": ("monde", "mondial", "mondiale")},
    {"code": "ja", "name": "日本語", "english": "Japanese", "dir": "ltr", "reviewed": False,
     "world": ("世界", "グローバル"), "own_date_order": True},
    # Portuguese of Portugal (tu): Babel's "pt" is Brazilian, so pt_PT formats dates and numbers.
    {"code": "pt", "name": "Português", "english": "Portuguese", "dir": "ltr", "reviewed": False, "format": "pt_PT",
     "world": ("mundo", "mundial", "global")},
    {"code": "it", "name": "Italiano", "english": "Italian", "dir": "ltr", "reviewed": False,
     "world": ("mondo", "mondiale", "globale")},
    # "collation": the order of the letters where it differs from the plain alphabet with the
    # accents left out (Polish: ą after a, ł after l), for sorting names (countries.sort_key).
    {"code": "pl", "name": "Polski", "english": "Polish", "dir": "ltr", "reviewed": False,
     "collation": "aąbcćdeęfghijklłmnńoópqrsśtuvwxyzźż",
     "world": ("świat", "świata", "światowy", "światowa", "globalny", "globalna")},
    {"code": "ko", "name": "한국어", "english": "Korean", "dir": "ltr", "reviewed": False,
     "world": ("세계", "글로벌"), "own_date_order": True},
]

# The languages that are switched on. Switching a language on is adding its
# code here (after its catalog is translated and compiled, see CLAUDE.md).
ENABLED_LANGUAGES = ["nl", "en", "de", "es", "fr", "ja", "pt", "it"]

# The fallback everywhere a language is needed and none is known: emails to
# a member without a stored language, migrations, the source language of old
# content.
DEFAULT_LANGUAGE = "nl"

# The language for a visitor without a choice (no session, no cookie) whose
# browser (Accept-Language) asks for no enabled language.
VISITOR_FALLBACK_LANGUAGE = "en"

# The language of the msgids in the templates and the code.
SOURCE_LANGUAGE = "en"


class Config:
    SECRET_KEY = _require_env("SECRET_KEY")
    SQLALCHEMY_DATABASE_URI = _build_db_url()
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    # Neon pool options only for Postgres (engine_options); create_app sets
    # them again from the URI the app really uses (tests replace the URI).
    SQLALCHEMY_ENGINE_OPTIONS = engine_options(SQLALCHEMY_DATABASE_URI)
    # RATELIMIT_STORAGE_URI wordt NIET hier gezet — zie ratelimit_storage_uri()
    # hierboven voor waarom, en app/__init__.py:create_app() voor waar het
    # wél gebeurt.


    ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY", "")
    # AI usage (app/ai_usage.py): a monthly limit of input plus output tokens.
    # Empty: no limit. Above it only the tasks that can wait (background
    # figures, determining the area) are skipped; translation, the quality
    # assessment and the conduct check keep working.
    AI_MONTHLY_TOKEN_LIMIT = int(os.environ["AI_MONTHLY_TOKEN_LIMIT"]) if os.environ.get("AI_MONTHLY_TOKEN_LIMIT", "").strip() else None
    # Background figures (docs/achtergrondcijfers.md): "1" switches on the AI
    # selection of charts (step 1d). Off by default; switch on after step 1h.
    BACKGROUND_FIGURES = os.environ.get("BACKGROUND_FIGURES", "") == "1"
    # Step 1u (docs/uitlegvideo.md): "1" shows the explainer video (the card under
    # the title of the home page, the link at the phase bar of an issue) in every
    # language that has its files in app/static/video/uitleg/. Off by default.
    EXPLAINER_VIDEO = os.environ.get("EXPLAINER_VIDEO", "") == "1"
    # Background figures step 3b: Eurostat as a second source in the selection
    # (docs/achtergrondcijfers.md). Off by default until the display (step 3c)
    # is right for Eurostat; "1" switches it on. Only with BACKGROUND_FIGURES.
    EUROSTAT_FIGURES = os.environ.get("EUROSTAT_FIGURES", "") == "1"
    # Representativeness (docs/representativiteit.md): "1" switches on the
    # voluntary questions (About me in the profile, from step 1c the card after
    # the first vote) and the frozen totals. Off by default; on only after the
    # DPIA and the new privacy statement.
    PARTICIPANT_PROFILE = os.environ.get("PARTICIPANT_PROFILE", "") == "1"
    # Events (docs/events.md): "1" switches on the event pages, the settings
    # and "Everyone may vote" (steps 1c to 1f). Off by default; the data model
    # and the migration of existing event issues (step 1b) run either way.
    EVENTS = os.environ.get("EVENTS", "") == "1"
    # Step 1q (D): "1" switches on the blue dot before what is new (lists, the
    # issue page, the menu item Event) and the semi-live event page. Off by default.
    NEW_MARKERS = os.environ.get("NEW_MARKERS", "") == "1"
    # The dialogue at a proposal (step 1 and 2 of the build order of 30 December
    # 2026): "1" makes the reactions at a proposal the same discussion as at the
    # issue (replies, branches, Best or Time) and notifies who reacted or supports
    # when a proposal gets a new version. Off by default.
    PROPOSAL_DIALOGUE = os.environ.get("PROPOSAL_DIALOGUE", "") == "1"
    # Events, decision K28 (docs/events.md): "1" opens an event at the start of
    # its first day until the organiser closes it by hand (and may open it
    # again until it is public). Off: open during the days, as before.
    EVENT_MANUAL_CLOSE = os.environ.get("EVENT_MANUAL_CLOSE", "") == "1"
    # The final vote as a phase of its own (docs/vraagstuk-ontwerp.md): "1" gives
    # every new issue and event with a summary proposal the phase 'eindstemming'
    # after 'samenvatten'. What has the phase keeps it when this goes off. Off by default.
    FINAL_VOTE_PHASE = os.environ.get("FINAL_VOTE_PHASE", "") == "1"
    # Step 1t2 (B1): the discussion refreshes by itself, for a signed in reader,
    # only while the tab is visible: every LIVE_DISCUSSION_ACTIVE_SECONDS when the
    # reader scrolled, typed or clicked in the last LIVE_DISCUSSION_ACTIVE_WINDOW
    # seconds, otherwise every LIVE_DISCUSSION_IDLE_SECONDS.
    LIVE_DISCUSSION_ACTIVE_SECONDS = int(os.environ.get("LIVE_DISCUSSION_ACTIVE_SECONDS", "5"))
    LIVE_DISCUSSION_IDLE_SECONDS = int(os.environ.get("LIVE_DISCUSSION_IDLE_SECONDS", "30"))
    LIVE_DISCUSSION_ACTIVE_WINDOW = int(os.environ.get("LIVE_DISCUSSION_ACTIVE_WINDOW", "120"))

    # Brands (app/tenants.py, docs/multitenant-plan.md). MULTITENANT "1" serves
    # more brands from one installation; off: the brand is always gu. The
    # check of domains works either way; HOST_CHECK "0" switches it off
    # (emergency brake: no 404 for an unknown domain and no redirect).
    MULTITENANT = os.environ.get("MULTITENANT", "") == "1"
    HOST_CHECK = os.environ.get("HOST_CHECK", "1").strip() != "0"
    # Multi-tenant step 2: the start migrates the database of every brand
    # (default). "0": the start only checks the schema; `flask --app run
    # migreren --alle` migrates, before the deploy (app/migrations.py).
    MIGRATE_AT_START = os.environ.get("MIGRATE_AT_START", "1").strip() != "0"

    GOOGLE_CLIENT_ID = os.environ.get("GOOGLE_CLIENT_ID", "")
    GOOGLE_CLIENT_SECRET = os.environ.get("GOOGLE_CLIENT_SECRET", "")

    # Sessions (decision Gerhard, 17 December 2026; app/sessions.py): signed out
    # after this many hours without activity (a member; whoever can moderate or
    # more) and in any case this many days after signing in. The session cookie
    # lasts as long as the absolute limit.
    SESSION_IDLE_HOURS_MEMBER = float(os.environ.get("SESSION_IDLE_HOURS_MEMBER", "24"))
    SESSION_IDLE_HOURS_MODERATOR = float(os.environ.get("SESSION_IDLE_HOURS_MODERATOR", "2"))
    SESSION_MAX_DAYS = float(os.environ.get("SESSION_MAX_DAYS", "7"))
    PERMANENT_SESSION_LIFETIME = timedelta(days=SESSION_MAX_DAYS)
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = 'Lax'

    # Flask-Babel configuration
    BABEL_DEFAULT_LOCALE = DEFAULT_LANGUAGE
    BABEL_DEFAULT_TIMEZONE = 'UTC'
    RESEND_API_KEY = _require_env('RESEND_API_KEY')
    # Where the error mail goes (app/mail.py, report_error): a crash in a request
    # and a failure in a background task. Empty: no mail, only a log line.
    ERROR_MAIL_TO = os.environ.get("ERROR_MAIL_TO", "").strip()
