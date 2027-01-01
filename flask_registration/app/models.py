from datetime import datetime, timedelta
from flask_babel import lazy_gettext
from flask_login import AnonymousUserMixin, UserMixin
from app import db, login_manager

# Contentrollen (forum fase A), van laag naar hoog. "Reader" is geen rol maar
# simpelweg niet ingelogd, of ingelogd zonder akkoord op de spelregels
# (role is dan NULL). Admin (is_admin) staat los hiervan en boven alles.
# Voter is gedefinieerd maar dwingt in deze fase nog niets extra's af.
ROLES = ('contributor', 'voter', 'moderator', 'senior_moderator')
_MODERATING_ROLES = ('moderator', 'senior_moderator')

# Forum fase C2: verdiende status op basis van toegekende kwaliteitsbijdragen
# (zie app/status.py), van laag naar hoog. Staat los van de handmatige rol;
# getoond wordt de hoogste van de twee. Een verdiende 'moderator' of 'senior'
# geeft GEEN moderatiemacht (can_moderate kijkt hier niet naar).
STATUS_LADDER = ('reader', 'contributor', 'voter', 'moderator', 'senior')
# Handmatige rol (fase A) op dezelfde ladder, alleen voor de weergave. De rol
# 'contributor' is sinds fase A de standaard voor iedereen die de spelregels
# accepteerde, geen bewuste verhoging; die telt hier dus niet (anders zou
# iedereen 'Bijdrager' tonen, terwijl Bijdrager in C2 een toegekende
# kwaliteitsbijdrage vereist).
_MANUAL_STATUS = {'voter': 'voter', 'moderator': 'moderator', 'senior_moderator': 'senior'}


def status_rank(status):
    return STATUS_LADDER.index(status) if status in STATUS_LADDER else 0


# A deleted account is anonymised, not removed: it shows as deleted_label().
DELETED_HANDLE = 'verwijderd'
# Stored author codes of a deleted or removed author (posts.author_username):
# 'verwijderd' (anonymised account) and 'deleted_user' (a removed post, the
# old backfill). Storage stays as it is; on screen they all become one
# translated label (deleted_label).
DELETED_AUTHOR_CODES = (DELETED_HANDLE, 'deleted_user')


# The stored body of a post its author deleted. Storage stays as it is (no
# migration); on screen it becomes a translated text (Post.shown_body).
DELETED_BODY = '[bericht verwijderd]'


def deleted_label():
    """The translated label shown instead of a name when an account was
    deleted. Without @: it is no username."""
    from flask_babel import gettext
    # TRANSLATORS: shown instead of the author's name when the account no longer exists (deleted by the person or by moderation). Neutral: it does not say who deleted it.
    return gettext('Former account')


def is_deleted_author_code(username):
    """Whether a stored posts.author_username stands for a deleted author."""
    return (not username or username in DELETED_AUTHOR_CODES
            or username.startswith(DELETED_HANDLE + '_'))


class User(UserMixin, db.Model):
    __tablename__ = "users"
    # SQLite (the tests and the demo server) hands out the id of a deleted
    # user again, unlike Postgres; rows that still name that id (an event
    # participation, an event it created) then belonged to the next user.
    # AUTOINCREMENT gives SQLite the same rule as Postgres; other databases
    # ignore it.
    __table_args__ = {'sqlite_autoincrement': True}

    id = db.Column(db.Integer, primary_key=True)
    # Hoofdletter-ongevoelige uniciteit wordt afgedwongen via een functionele
    # index (LOWER(username)) in _migrate_columns(), niet via unique=True hier.
    # Let op: account_verwijderen() (auth.py) hard-delete't het eigen account
    # nu al — dat maakt de username direct vrij voor hergebruik door een
    # ander. Relevant voor toekomstig ontwerp (bv. cooldown-periode of
    # gereserveerde namen) als dit ooit een probleem blijkt.
    username = db.Column(db.String(30), nullable=False)
    first_name = db.Column(db.String(50), nullable=True)
    last_name = db.Column(db.String(50), nullable=True)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    is_admin = db.Column(db.Boolean, nullable=False, default=False)
    is_moderator = db.Column(db.Boolean, nullable=False, default=False)
    verified = db.Column(db.Boolean, nullable=False, default=False)
    linkedin_url   = db.Column(db.String(255), nullable=True)
    google_id      = db.Column(db.String(100), nullable=True, unique=True)
    auto_translate      = db.Column(db.Boolean, nullable=True, default=None)
    password_changed_at = db.Column(db.DateTime, nullable=True, default=None)
    created_at          = db.Column(db.DateTime, default=datetime.utcnow)
    # Forum fase A: contentrol (zie ROLES) en akkoord op de spelregels. Een
    # nieuwe registratie heeft allebei NULL tot het akkoord; bestaande
    # gebruikers zijn bij de migratie gegrandfatherd (_migrate_roles).
    # is_moderator blijft bestaan en wordt via set_role() synchroon gehouden.
    role                = db.Column(db.String(20), nullable=True, default=None)
    rules_accepted_at   = db.Column(db.DateTime, nullable=True, default=None)
    # Artboard 20 (21 December 2026): when the member confirmed being 16 or
    # older (the checkbox on the sign-up form or after signing up with
    # Google). NULL for accounts from before; kept on anonymising, like
    # rules_accepted_at (only a moment, no personal detail).
    age_confirmed_at    = db.Column(db.DateTime, nullable=True, default=None)
    # Naamweergave in het forum: standaard het pseudoniem (@username). Alleen
    # als de gebruiker dit zelf aanzet (met bevestiging, zie profiel) komen
    # de echte naam en LinkedIn publiek bij zijn bijdragen te staan.
    show_real_name      = db.Column(db.Boolean, nullable=True, default=False)
    # Forum fase C2: verdiende status (alleen omhoog, zie app/status.py).
    # NULL betekent reader. Promoties met tijdstip staan in QualityPromotion.
    quality_status      = db.Column(db.String(12), nullable=True, default=None)
    # Fase E, stap 5b: de dagelijkse samenvatting van gevolgde voorstellen.
    # digest_email NULL of True = ook per e-mail; False = alleen in het forum.
    # has_unread_digest staat op de gebruiker zelf, zodat de melding in beeld
    # geen extra query kost.
    digest_email        = db.Column(db.Boolean, nullable=True, default=None)
    last_digest_at      = db.Column(db.DateTime, nullable=True, default=None)
    has_unread_digest   = db.Column(db.Boolean, nullable=True, default=None)
    # Stored language preference ("nl" or "en"): set at registration and on
    # every language switch, applied to the session at login, and used for
    # the daily digest. NULL means no preference yet (the digest falls back to
    # Dutch). Independent of auto_translate.
    lang                = db.Column(db.String(5), nullable=True, default=None)
    # User moderation (Gebruiker.dc.html, step 1): a suspension ends at
    # suspended_until (the history is in Suspension). deleted_* are for
    # anonymising an account later; the row itself then stays.
    suspended_until     = db.Column(db.DateTime, nullable=True, default=None)
    deleted_at          = db.Column(db.DateTime, nullable=True, default=None)
    deleted_by_id       = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    deleted_reason      = db.Column(db.Text, nullable=True)
    # Notifications step 1 (docs/design/notificaties.html): per category
    # {"app": bool, "email": bool} as JSON, merged over the defaults by
    # app/notifications.effective_prefs; and the summary email frequency
    # (off/daily/weekly). Separate from the existing daily digest.
    notif_prefs         = db.Column(db.Text, nullable=True)
    summary_frequency   = db.Column(db.String(8), nullable=True, default='weekly')
    # Representativeness 1b (docs/representativiteit.md, K6): "Mijn land", an
    # ISO2 code of our country list (app/data/landenlijst_data.json). Only a
    # country: "prefer not to say" is stored as NULL.
    country             = db.Column(db.String(2), nullable=True, default=None)
    # The country next to your name (29 December 2026, app/user_country.py): whether you show it
    # (only where the brand's COUNTRY_VISIBILITY allows it); whether the account was made under
    # 'always' (then it has no choice); and when you last gave or confirmed your country under a
    # brand where it is required (empty: the one-time step after signing in is due).
    show_country         = db.Column(db.Boolean, nullable=False, default=False, server_default=db.false())
    country_always       = db.Column(db.Boolean, nullable=False, default=False, server_default=db.false())
    country_confirmed_at = db.Column(db.DateTime, nullable=True)
    # Events step 1g (docs/events.md, K14): the right "May organise events",
    # given by a moderator or admin (on request or on the user page).
    # Moderators and admins have it anyway (events.can_create).
    can_organise_events    = db.Column(db.Boolean, nullable=False, default=False, server_default=db.false())
    organise_granted_by_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    organise_granted_at    = db.Column(db.DateTime, nullable=True)

    def __repr__(self):
        return f"<User {self.email}>"

    @property
    def is_suspended(self):
        """Suspended right now: suspended_until is set and still in the future."""
        return self.suspended_until is not None and self.suspended_until > datetime.utcnow()

    @property
    def is_deleted(self):
        """The account was deleted by moderation (anonymised, row kept)."""
        return self.deleted_at is not None

    is_anonymised = is_deleted

    @property
    def is_senior_moderator(self):
        """Senior moderator or admin: decides objections (conduct.can_decide_objection)
        and gates suspending and deleting accounts. Not while suspended."""
        if self.is_suspended:
            return False
        return bool(self.is_admin) or self.role == 'senior_moderator'

    # ── Permissies (centrale helpers, gebruikt door routes en templates) ──
    def _rank(self):
        return ROLES.index(self.role) + 1 if self.role in ROLES else 0

    def can_contribute(self):
        """Posten, reageren, een draad starten. Not while suspended."""
        if self.is_suspended:
            return False
        return bool(self.is_admin) or (self.rules_accepted_at is not None and self._rank() >= 1)

    def can_vote(self):
        """Stemrecht: verdiend (status voter of hoger, fase C2) of handmatig
        toegekend (rol voter of hoger). Er is nog geen bindende stemfunctie;
        dit recht wordt bewaard voor later en nu alleen als status getoond.
        Not while suspended."""
        if self.is_suspended:
            return False
        return (bool(self.is_admin)
                or status_rank(self.quality_status) >= status_rank('voter')
                or (self.rules_accepted_at is not None and self._rank() >= 2))

    @property
    def manual_status(self):
        """De handmatige rol (fase A) vertaald naar de statusladder."""
        if self.is_admin:
            return 'senior'
        status = _MANUAL_STATUS.get(self.role, 'reader')
        if self.is_moderator and status_rank(status) < status_rank('moderator'):
            status = 'moderator'
        return status

    @property
    def earned_status(self):
        return self.quality_status if self.quality_status in STATUS_LADDER else 'reader'

    @property
    def effective_status(self):
        """Getoonde status: de hoogste van verdiend en handmatig."""
        return max(self.earned_status, self.manual_status, key=status_rank)

    def can_moderate(self):
        """Draden sluiten/heropenen, andermans berichten bewerken/verwijderen.
        is_moderator telt ook mee als vangnet, zodat wie vóór fase A
        moderator was dat altijd blijft (set_role houdt beide synchroon).
        Not while suspended (admins cannot be suspended)."""
        if self.is_suspended:
            return False
        return bool(self.is_admin) or bool(self.is_moderator) or self._rank() >= ROLES.index('moderator') + 1

    def can_manage_rules(self):
        return self.is_senior_moderator

    @property
    def real_name(self):
        """Voor- en achternaam, of None als er geen echte naam bekend is."""
        name = ' '.join(p for p in (self.first_name, self.last_name) if p).strip()
        return name or None

    @property
    def shows_real_name(self):
        """Echte naam publiek: alleen als zelf gekozen én er een naam is."""
        return bool(self.show_real_name) and self.real_name is not None

    @property
    def public_name(self):
        """Hoe deze gebruiker publiek verschijnt: echte naam of @pseudoniem.
        A deleted (anonymised) account shows deleted_label()."""
        if self.is_deleted:
            return deleted_label()
        return self.real_name if self.shows_real_name else '@' + self.username

    @property
    def handle(self):
        """The @handle for moderator screens; deleted_label() for a deleted account."""
        return deleted_label() if self.is_deleted else '@' + self.username

    def set_role(self, role):
        """Zet de contentrol en houd het oude is_moderator-vlag synchroon."""
        if role not in ROLES:
            raise ValueError(f'onbekende rol: {role}')
        from app import brand_demo
        if role in _MODERATING_ROLES and brand_demo.is_demo_account(self):
            raise ValueError('an account of the demo cannot moderate')   # step 4 (F)
        self.role = role
        self.is_moderator = role in _MODERATING_ROLES

    def confirm_age(self):
        """The member confirmed being 16 or older (sign-up)."""
        if self.age_confirmed_at is None:
            self.age_confirmed_at = datetime.utcnow()

    def accept_rules(self):
        """Akkoord op de spelregels; een nieuwe gebruiker wordt zo Contributor."""
        if self.rules_accepted_at is None:
            self.rules_accepted_at = datetime.utcnow()
        if self.role is None:
            self.set_role('contributor')


class AnonymousUser(AnonymousUserMixin):
    """Reader: niet ingelogd, mag alleen lezen."""
    is_admin = False
    is_moderator = False
    role = None
    is_senior_moderator = False
    is_suspended = False

    def can_contribute(self):
        return False

    def can_vote(self):
        return False

    def can_moderate(self):
        return False

    def can_manage_rules(self):
        return False


login_manager.anonymous_user = AnonymousUser


@login_manager.user_loader
def load_user(user_id):
    user = db.session.get(User, int(user_id))
    # A deleted (anonymised) account has no session any more.
    return None if user is None or user.is_deleted else user


# The eyebrow above a conversation the site creates itself: a fixed label,
# stored in every enabled language (content_i18n.set_label).
THREAD_EYEBROWS = {
    'conversation': lazy_gettext('Forum · conversation'),
    'proposal': lazy_gettext('Forum · proposal'),
    'issue': lazy_gettext('Issue'),
}


class Thread(db.Model):
    __tablename__ = "threads"

    id           = db.Column(db.Integer, primary_key=True)
    # Multilingual step 6d: the eyebrow and the title (prefix, accent in
    # italics, suffix) once, as the original in source_lang; translations in
    # content_translations via app/content_i18n.py. The old per-language
    # columns are dropped at start-up (content_migration.drop_old_columns).
    eyebrow      = db.Column(db.String(200), nullable=True)
    title_prefix = db.Column(db.String(300), nullable=True, default='')
    title_accent = db.Column(db.String(200), nullable=True)
    title_suffix = db.Column(db.String(50),  nullable=True, default='')
    source_lang  = db.Column(db.String(5), nullable=True)   # NULL: the default language
    is_closed    = db.Column(db.Boolean, nullable=False, default=False)
    is_demo      = db.Column(db.Boolean, nullable=False, default=False)
    created_at   = db.Column(db.DateTime, default=datetime.utcnow)
    posts        = db.relationship('Post', backref='thread', lazy=True,
                                   order_by='Post.created_at')

    TITLE_FIELDS = ('title_prefix', 'title_accent', 'title_suffix')

    def title(self, lang):
        """(prefix, accent, suffix) for a reader of `lang`: a translation when
        there is one, else the original. Never calls the AI."""
        from app import content_i18n
        return tuple(content_i18n.display(self, field, lang) for field in self.TITLE_FIELDS)

    def original_title(self):
        """(prefix, accent, suffix) as written."""
        return (self.title_prefix, self.title_accent, self.title_suffix)

    def title_text(self, lang=None):
        """The title as one line, in `lang` (None: the original)."""
        parts = self.original_title() if lang is None else self.title(lang)
        return ' '.join(p for p in parts if p)

    def eyebrow_in(self, lang):
        from app import content_i18n
        return content_i18n.display(self, 'eyebrow', lang)

    def set_title(self, title):
        """A new title as written (no accent, no suffix); the translations of
        the old title go. The caller commits."""
        from app import content_i18n
        self.title_prefix, self.title_accent, self.title_suffix = title, None, ''
        for field in self.TITLE_FIELDS:
            content_i18n.invalidate(self, field)


class Post(db.Model):
    __tablename__ = "posts"

    id             = db.Column(db.Integer, primary_key=True)
    # Indexen (ook via _migrate_indexes voor bestaande databases): Postgres
    # maakt bij een foreign key niet vanzelf een index.
    thread_id      = db.Column(db.Integer, db.ForeignKey('threads.id'), nullable=False, index=True)
    user_id        = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True, index=True)
    parent_id      = db.Column(db.Integer, db.ForeignKey('posts.id'), nullable=True, index=True)
    author_name    = db.Column(db.String(100), nullable=False)
    author_username = db.Column(db.String(30), nullable=False)
    author_role    = db.Column(db.String(20),  nullable=False, default='member')
    # Multilingual step 6b: one original per text (body, fact_title) in
    # source_lang; translations in content_translations via
    # app/content_i18n.py. The old per-language columns are dropped at
    # start-up (content_migration.drop_old_columns).
    author_age     = db.Column(db.Integer, nullable=True)
    body           = db.Column(db.Text, nullable=True)
    source_lang    = db.Column(db.String(5), nullable=False, default='nl')
    is_op          = db.Column(db.Boolean, default=False)
    is_demo        = db.Column(db.Boolean, nullable=False, default=False)
    vote_count     = db.Column(db.Integer, default=0)
    image_url      = db.Column(db.String(500), nullable=True)
    created_at     = db.Column(db.DateTime, default=datetime.utcnow)
    # Laatste bewerking door de auteur (alleen zolang er geen reacties zijn);
    # toont het label "bewerkt" en start een nieuwe AI-beoordeling.
    edited_at      = db.Column(db.DateTime, nullable=True)
    # Fase E: een feit in het feitenblok van een voorstel is ook een Post, met
    # kind 'feit' (NULL = gewoon bericht), een richting en een bron. Zo geldt de
    # handhaving (fase D) er vanzelf voor; feiten staan buiten de discussie,
    # krijgen geen keurmerk en tellen niet voor de verdiende status.
    kind           = db.Column(db.String(10), nullable=True)
    fact_direction = db.Column(db.String(10), nullable=True)   # voor/tegen/neutraal
    fact_source    = db.Column(db.String(500), nullable=True)
    # Polijstronde P5: een reactie bij een voorstel onder een vraagstuk, met
    # de versie van dat voorstel waarop ze slaat (NULL: een gewone reactie).
    issue_proposal_id = db.Column(db.Integer, db.ForeignKey('issue_proposals.id'), nullable=True, index=True)
    proposal_version  = db.Column(db.Integer, nullable=True)
    # The kind of fact (FACT_TYPES); NULL counts as 'feit'. The old value
    # 'media' (news, podcast, video) stays readable as a legacy kind.
    fact_type      = db.Column(db.String(20), nullable=True)
    # Een korte, handgeschreven kern (max 80 tekens) als kopregel in de lijst;
    # vertalingen staan in content_translations, net als die van body.
    fact_title     = db.Column(db.String(100), nullable=True)
    author         = db.relationship('User', foreign_keys=[user_id], lazy='joined')
    # Geneste reacties: parent_id wijst naar het bericht waarop gereageerd
    # wordt (NULL = bericht op het hoogste niveau). De threadpagina bouwt de
    # boom zelf uit één query (replies_map); deze relatie is voor overig gebruik.
    replies        = db.relationship('Post', backref=db.backref('parent', remote_side=[id]),
                                     lazy='select', order_by='Post.created_at')

    # ── Publieke auteursweergave ─────────────────────────────────────────
    # Altijd op basis van de HUIDIGE instelling van de auteur (author-
    # relatie), zodat een wijziging meteen bij al zijn berichten doorwerkt.
    # Zonder author (account verwijderd) blijft het opgeslagen pseudoniem.
    def public_author_name(self):
        a = self.author
        if self.is_system:
            return self.author_name
        if a is not None:
            return a.public_name
        return deleted_label() if is_deleted_author_code(self.author_username) else '@' + self.author_username

    def public_author_initial(self):
        return self.public_author_name().lstrip('@')[:1].upper()

    DELETED_BODY = DELETED_BODY

    @property
    def is_deleted_body(self):
        """Whether the author deleted this post (the stored code DELETED_BODY)."""
        return self.body == DELETED_BODY

    @property
    def shown_body(self):
        """The body for display: a translated text for a deleted post, else
        the stored body (the original; translations go via content_i18n)."""
        if self.is_deleted_body:
            from flask_babel import gettext
            # TRANSLATORS: shown, between square brackets, instead of the text of a post its author deleted.
            return '[' + gettext('Message deleted') + ']'
        return self.body

    def public_linkedin_url(self):
        a = self.author
        if a is not None and a.shows_real_name and a.linkedin_url:
            return a.linkedin_url
        return None

    @property
    def time_ago(self):
        return time_ago(self.created_at)

    @property
    def edited_ago(self):
        return time_ago(self.edited_at)

    @property
    def is_fact(self):
        return self.kind == FACT_KIND

    @property
    def fact_source_is_url(self):
        return bool(self.fact_source) and self.fact_source.lower().startswith(('http://', 'https://'))

    @property
    def fact_kind(self):
        """The kind for display: one of FACT_TYPES, or 'media' for an old fact."""
        return self.fact_type if self.fact_type in FACT_TYPES + FACT_LEGACY_TYPES + FACT_SYSTEM_TYPES else 'feit'

    @property
    def is_system(self):
        """Made by the platform itself (a background figure): no person behind it."""
        return self.author_role == SYSTEM_ROLE


def time_ago(moment):
    """How long ago, for contributions and decisions, in the current language."""
    from flask_babel import gettext, ngettext
    if moment is None:
        return ''
    delta = datetime.utcnow() - moment
    d, s = delta.days, delta.seconds
    if d >= 1:
        return ngettext('%(num)d day ago', '%(num)d days ago', d)
    h = s // 3600
    if h >= 1:
        return ngettext('%(num)d hour ago', '%(num)d hours ago', h)
    m = s // 60
    if m >= 1:
        return gettext('%(num)d min ago', num=m)
    return gettext('just now')


# Background figures: the author of what the platform publishes itself. The
# username has a dot, which registration never allows (utils._USERNAME_RE),
# so no member can ever have it; user_id stays None.
# The name and username are those of the brand (SYSTEM_NAME, SYSTEM_USERNAME
# in app/tenants.py); rows written before keep what they had.
SYSTEM_ROLE = 'system'


def system_username():
    from app import tenants
    return tenants.setting('SYSTEM_USERNAME')


def system_name():
    from app import tenants
    return tenants.setting('SYSTEM_NAME')

# Fase E: feiten bij een voorstel.
FACT_KIND = 'feit'
FACT_DIRECTIONS = ('voor', 'tegen', 'neutraal')
# Page consolidation step 2: five kinds of fact (Feit is the default). The old
# value 'media' (before step 2) is accepted as a legacy kind: old facts keep it
# and show as "Media"; no data is rewritten.
FACT_TYPES = ('feit', 'onderzoek', 'nieuwsartikel', 'podcast', 'video')
FACT_LEGACY_TYPES = ('media',)
# Background figures (docs/achtergrondcijfers.md): kinds only the system makes
# (a chart chosen by the AI). Not in the fact form (FACT_TYPES), and nobody
# edits such a fact; only a moderator removes it.
FACT_SYSTEM_TYPES = ('cijfer',)

# Herontwerp stap 3: nuttig en betwisten op een feit (zie app/facts.py).
FACT_DISPUTE_REASONS = ('geen_bron', 'klopt_niet', 'niet_relevant', 'misleidend')
FACT_DISPUTE_STATUSES = ('open', 'resolved')


class FactUsefulVote(db.Model):
    """Eén positief "nuttig"-signaal per gebruiker per feit, aan en uit te
    zetten. Geen omlaag: een waar maar onwelgevallig feit mag niet wegzakken."""
    __tablename__ = "fact_useful_votes"

    id           = db.Column(db.Integer, primary_key=True)
    fact_post_id = db.Column(db.Integer, db.ForeignKey('posts.id'), nullable=False, index=True)
    user_id      = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False, index=True)
    created_at   = db.Column(db.DateTime, default=datetime.utcnow)

    __table_args__ = (db.UniqueConstraint('fact_post_id', 'user_id', name='uq_fact_useful_vote'),)


class FactDispute(db.Model):
    """Een feit betwisten met een reden uit een vaste lijst en een optionele
    toelichting. Gaat naar de moderatorweergave; het feit blijft staan."""
    __tablename__ = "fact_disputes"

    id             = db.Column(db.Integer, primary_key=True)
    fact_post_id   = db.Column(db.Integer, db.ForeignKey('posts.id'), nullable=False, index=True)
    user_id        = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True, index=True)
    reason         = db.Column(db.String(16), nullable=False)               # FACT_DISPUTE_REASONS
    note           = db.Column(db.String(500), nullable=True)
    lang           = db.Column(db.String(5), nullable=True)   # the note's language (translated on request)
    status         = db.Column(db.String(10), nullable=False, default='open')  # open/resolved
    created_at     = db.Column(db.DateTime, default=datetime.utcnow)
    resolved_by_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    resolved_at    = db.Column(db.DateTime, nullable=True)

    fact        = db.relationship('Post', foreign_keys=[fact_post_id])
    user        = db.relationship('User', foreign_keys=[user_id])
    resolved_by = db.relationship('User', foreign_keys=[resolved_by_id])


# Forum fase B: eens/oneens per bijdrage, los van elk kwaliteitssignaal.
STANCES = ('eens', 'oneens')


class PostLike(db.Model):
    """Eén eens/oneens-signaal per gebruiker per bijdrage (unieke combinatie
    post_id + user_id). Vroeger een like; oude likes zijn bij de migratie
    'eens' geworden (zie _migrate_stance). Wisselen werkt de rij bij."""
    __tablename__ = "post_likes"

    id         = db.Column(db.Integer, primary_key=True)
    post_id    = db.Column(db.Integer, db.ForeignKey('posts.id'), nullable=False)
    user_id    = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    stance     = db.Column(db.String(10), nullable=True, default='eens')
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    __table_args__ = (db.UniqueConstraint('post_id', 'user_id', name='uq_post_like'),)


# ── Forum fase C1: kwaliteitssignaal (los van eens/oneens en van stemrecht) ──
QUALITY_CRITERIA = ('K1', 'K2', 'K3')
# 'voorgesteld' komt alleen nog voor in oude rijen van vóór het automatische
# oordeel; _migrate_quality zet die om naar toegekend of afgewezen.
# 'afgewezen' betekent alleen: geen keurmerk. Kwaliteit is uitsluitend een
# beloning; een bijdrage zonder keurmerk blijft gewoon zichtbaar.
QUALITY_STATUSES = ('toegekend', 'afgewezen')


class QualityAward(db.Model):
    """Eén kwaliteitsoordeel per bijdrage. De AI oordeelt automatisch
    (source 'ai'): toegekend met K1/K2 (medaille), anders geen keurmerk.
    Anderen kunnen een toegekend keurmerk melden (QualityReport); een
    moderator kan het keurmerk handmatig toevoegen of weghalen. Staat volledig
    los van eens/oneens (PostLike)."""
    __tablename__ = "quality_awards"

    id               = db.Column(db.Integer, primary_key=True)
    post_id          = db.Column(db.Integer, db.ForeignKey('posts.id'), nullable=False, unique=True)
    criterion        = db.Column(db.String(2), nullable=True)      # K1/K2/K3, None = geen
    status           = db.Column(db.String(12), nullable=False, default='voorgesteld')
    # Multilingual step 6c: one original explanation, in post_lang (the AI
    # writes in the language of the post); translations in
    # content_translations (the old per-language columns are dropped).
    explanation      = db.Column(db.String(400), nullable=True)
    source           = db.Column(db.String(10), nullable=False, default='ai')  # ai/moderator/demo
    post_lang        = db.Column(db.String(5), nullable=True)      # voor C2: percentage per taal
    # Wat de AI vond (alleen bij source 'ai'), voor de moderator en voor C2.
    ai_criterion     = db.Column(db.String(2), nullable=True)
    ai_k3_possible   = db.Column(db.Boolean, nullable=True)
    ai_has_source    = db.Column(db.Boolean, nullable=True)
    ai_source_is_new = db.Column(db.Boolean, nullable=True)
    ai_argument_is_new = db.Column(db.Boolean, nullable=True)
    decided_by_id    = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    decided_at       = db.Column(db.DateTime, nullable=True)
    review_requested_at = db.Column(db.DateTime, nullable=True)    # oud (meekijken), niet meer gebruikt
    # Transparantie: de volledige beoordelingsprompt en het model, zichtbaar
    # op de discussiepagina van dit oordeel.
    prompt_text      = db.Column(db.Text, nullable=True)
    model            = db.Column(db.String(40), nullable=True)
    # Toelichting van de moderator bij een aanpassing. Het oorspronkelijke
    # AI-oordeel (ai_criterion + explanation) blijft zo onveranderd in de
    # discussie staan; de huidige stand is criterion/status + deze notitie.
    moderator_note   = db.Column(db.String(400), nullable=True)
    # Fase D: het handhavingsoordeel uit dezelfde AI-aanroep, zoals de AI het
    # gaf (geen/overtreding/twijfel/spam, de regel en de uitleg in de taal van
    # de bijdrage). Wat ermee gebeurde staat in ConductCase.
    conduct_verdict     = db.Column(db.String(12), nullable=True)
    conduct_rule        = db.Column(db.String(12), nullable=True)
    conduct_explanation = db.Column(db.Text, nullable=True)
    # Polijstronde P2: het kwaliteitsmerk van een feit, uit dezelfde AI-
    # aanroep. De AI beoordeelt alleen wat na te gaan is (niet hoe
    # betrouwbaar de bron is): een bron, een vindbare link, waar in de bron,
    # op het onderwerp en een nieuw feit. Het merk staat als alle vijf
    # kloppen. Telt niet als keurmerk (status blijft 'afgewezen').
    fact_mark           = db.Column(db.Boolean, nullable=True)
    fact_has_source     = db.Column(db.Boolean, nullable=True)
    fact_link_findable  = db.Column(db.Boolean, nullable=True)
    fact_has_location   = db.Column(db.Boolean, nullable=True)
    fact_on_topic       = db.Column(db.Boolean, nullable=True)
    fact_is_new         = db.Column(db.Boolean, nullable=True)
    created_at       = db.Column(db.DateTime, default=datetime.utcnow)

    post       = db.relationship('Post', backref=db.backref('quality_award', uselist=False))
    decided_by = db.relationship('User', foreign_keys=[decided_by_id])

    def explanation_for(self, lang):
        """The explanation for a reader of `lang`: a translation when there is
        one, else the original (app/content_i18n.py)."""
        from app import content_i18n
        return content_i18n.display(self, 'explanation', lang) or ''

    @property
    def text_lang(self):
        """Taal waarin de AI de uitleg schreef (de taal van de bijdrage), of
        None bij handgeschreven tekst (demo, moderator): die wordt niet
        vertaald, net zoals vooraf vertaalde demo-posts."""
        if self.source != 'ai':
            return None
        from app import content_i18n
        return content_i18n.source_lang(self)

    def original_explanation(self):
        """De uitleg zoals de AI hem schreef; een vertaling is alleen een cache."""
        return self.explanation or ''

    def current_explanation(self, lang):
        """De uitleg bij de huidige stand: de notitie van de moderator als die
        het oordeel aanpaste, anders de oorspronkelijke uitleg."""
        return self.moderator_note or self.explanation_for(lang)

    @property
    def ai_status(self):
        """Wat de AI oorspronkelijk besloot (alleen bij source 'ai')."""
        return 'toegekend' if self.ai_criterion else 'afgewezen'

    @property
    def changed_after_ai(self):
        return self.source == 'ai' and (self.status != self.ai_status or self.criterion != self.ai_criterion)


class QualityReport(db.Model):
    """Melding "geen kwaliteit" op een toegekende bijdrage, met het besluit
    van een moderator (handhaven of intrekken) en wie dat nam."""
    __tablename__ = "quality_reports"

    id            = db.Column(db.Integer, primary_key=True)
    award_id      = db.Column(db.Integer, db.ForeignKey('quality_awards.id'), nullable=False, index=True)
    reporter_id   = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    created_at    = db.Column(db.DateTime, default=datetime.utcnow)
    decision      = db.Column(db.String(12), nullable=True)        # handhaven/intrekken, None = open
    decision_note = db.Column(db.String(400), nullable=True)
    decided_by_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    decided_at    = db.Column(db.DateTime, nullable=True)

    award      = db.relationship('QualityAward', backref=db.backref('reports', lazy=True))
    reporter   = db.relationship('User', foreign_keys=[reporter_id])
    decided_by = db.relationship('User', foreign_keys=[decided_by_id])


class PostReport(db.Model):
    """Meldknop (fundament): een melding van een bijdrage of feit door een
    deelnemer, met een verplichte reden, voor een moderator. Eén open melding
    per persoon per bijdrage; meerdere mensen kunnen dezelfde bijdrage melden."""
    __tablename__ = "post_reports"

    id            = db.Column(db.Integer, primary_key=True)
    post_id       = db.Column(db.Integer, db.ForeignKey('posts.id'), nullable=False, index=True)
    reporter_id   = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    reason        = db.Column(db.String(500), nullable=False)
    created_at    = db.Column(db.DateTime, default=datetime.utcnow)
    decision      = db.Column(db.String(12), nullable=True)        # handhaven/verplaatst/verborgen, None = open
    decision_note = db.Column(db.String(400), nullable=True)
    decided_by_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    decided_at    = db.Column(db.DateTime, nullable=True)

    post       = db.relationship('Post', foreign_keys=[post_id])
    reporter   = db.relationship('User', foreign_keys=[reporter_id])
    decided_by = db.relationship('User', foreign_keys=[decided_by_id])


class ProposalReport(db.Model):
    """Meldknop: een melding van een voorstel door een deelnemer, met een
    verplichte reden, voor een moderator. Eén open melding per persoon per
    voorstel; meerdere mensen kunnen hetzelfde voorstel melden."""
    __tablename__ = "proposal_reports"

    id            = db.Column(db.Integer, primary_key=True)
    proposal_id   = db.Column(db.Integer, db.ForeignKey('issue_proposals.id'), nullable=False, index=True)
    reporter_id   = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    reason        = db.Column(db.String(500), nullable=False)
    created_at    = db.Column(db.DateTime, default=datetime.utcnow)
    decision      = db.Column(db.String(12), nullable=True)
    decision_note = db.Column(db.String(400), nullable=True)
    decided_by_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    decided_at    = db.Column(db.DateTime, nullable=True)

    # Step 1q (E): a report by the AI (source 'ai', no reporter) on a doubt
    # about the conduct rules, with the rule ('respect' or 'onderwerp').
    source        = db.Column(db.String(10), nullable=True)
    rule          = db.Column(db.String(20), nullable=True)

    proposal   = db.relationship('IssueProposal', foreign_keys=[proposal_id])
    reporter   = db.relationship('User', foreign_keys=[reporter_id])
    decided_by = db.relationship('User', foreign_keys=[decided_by_id])


class IssueReport(db.Model):
    """Step 1q (E): a report of an issue for a moderator, the same as
    ProposalReport. For now only the AI reports an issue (source 'ai', a doubt
    about a conduct rule, with the rule and the explanation as the reason)."""
    __tablename__ = "issue_reports"

    id            = db.Column(db.Integer, primary_key=True)
    issue_id      = db.Column(db.Integer, db.ForeignKey('issues.id'), nullable=False, index=True)
    reporter_id   = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    reason        = db.Column(db.String(1000), nullable=False)
    source        = db.Column(db.String(10), nullable=True)
    rule          = db.Column(db.String(20), nullable=True)
    created_at    = db.Column(db.DateTime, default=datetime.utcnow)
    decision      = db.Column(db.String(12), nullable=True)
    decision_note = db.Column(db.String(400), nullable=True)
    decided_by_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    decided_at    = db.Column(db.DateTime, nullable=True)

    issue      = db.relationship('Issue', foreign_keys=[issue_id])
    reporter   = db.relationship('User', foreign_keys=[reporter_id])
    decided_by = db.relationship('User', foreign_keys=[decided_by_id])


class QualityObjection(db.Model):
    """Bezwaar van de auteur tegen een kwaliteitsoordeel, met de reactie van
    de AI (verdedigt het oordeel of geeft toe) en het besluit van een
    moderator (handhaven, criterium aanpassen of intrekken). Niet meer in
    gebruik sinds kwaliteit alleen een beloning is; de tabel blijft staan
    (geen destructieve migratie) en kan in fase D weer van pas komen."""
    __tablename__ = "quality_objections"

    id              = db.Column(db.Integer, primary_key=True)
    award_id        = db.Column(db.Integer, db.ForeignKey('quality_awards.id'), nullable=False)
    author_id       = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    text            = db.Column(db.Text, nullable=False)
    created_at      = db.Column(db.DateTime, default=datetime.utcnow)
    ai_stance       = db.Column(db.String(12), nullable=True)      # verdedigt/geeft_toe
    # Multilingual step 6c: one original AI response in ai_response_lang;
    # translations in content_translations (the old per-language columns are dropped).
    ai_response      = db.Column(db.Text, nullable=True)
    ai_response_lang = db.Column(db.String(5), nullable=True)
    ai_prompt_text  = db.Column(db.Text, nullable=True)
    ai_responded_at = db.Column(db.DateTime, nullable=True)
    decision        = db.Column(db.String(12), nullable=True)      # handhaven/aanpassen/intrekken, None = open
    new_criterion   = db.Column(db.String(2), nullable=True)
    decision_note   = db.Column(db.String(400), nullable=True)
    decided_by_id   = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    decided_at      = db.Column(db.DateTime, nullable=True)

    award      = db.relationship('QualityAward', backref=db.backref('objections', lazy=True,
                                                                     order_by='QualityObjection.created_at'))
    author     = db.relationship('User', foreign_keys=[author_id])
    decided_by = db.relationship('User', foreign_keys=[decided_by_id])


class AppSetting(db.Model):
    """Door de admin instelbare instellingen (sleutel, geheel getal), zoals de
    drempels voor de verdiende status (zie app/status.py)."""
    __tablename__ = "app_settings"

    key        = db.Column(db.String(50), primary_key=True)
    value      = db.Column(db.Integer, nullable=False)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    updated_by_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)


class QualityPromotion(db.Model):
    """Promotielog: wanneer een gebruiker een verdiend niveau bereikte. seen_at
    is voor de eenmalige melding (alleen bij voter en hoger)."""
    __tablename__ = "quality_promotions"

    id          = db.Column(db.Integer, primary_key=True)
    user_id     = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False, index=True)
    level       = db.Column(db.String(12), nullable=False)
    promoted_at = db.Column(db.DateTime, default=datetime.utcnow)
    seen_at     = db.Column(db.DateTime, nullable=True)

    # Hoort volledig bij de gebruiker: verwijder je de gebruiker, dan ook zijn log.
    user = db.relationship('User', backref=db.backref('promotions', lazy=True,
                                                      order_by='QualityPromotion.promoted_at',
                                                      cascade='all, delete-orphan'))


# ── Fase D: handhaving van de gedragsregels ──────────────────────────────
# Handhaafbaar uit de tekst: respect ("Over het idee, niet de persoon") en
# "Bij het onderwerp". "Eén account per persoon" is accountbeheer en de
# kwaliteitsrichtlijnen worden niet gehandhaafd.
CONDUCT_RULES = ('respect', 'onderwerp')
# verplaatst: naar de openbare achtergrondpagina, niet meer in het gesprek.
# verborgen: spam of grof misbruik, volledig verborgen, niet op de achtergrond.
# twijfel: blijft staan, gemarkeerd voor een moderator.
# teruggeplaatst / vrijgegeven: weer (of nog steeds) gewoon in het gesprek.
CONDUCT_ACTIONS = ('verplaatst', 'verborgen', 'twijfel', 'teruggeplaatst', 'vrijgegeven')
REMOVING_ACTIONS = ('verplaatst', 'verborgen')
OBJECTION_DAYS = 7


class ConductCase(db.Model):
    """De handhavingsstand van één bijdrage (hooguit één rij per bijdrage).
    Niets wordt verwijderd: een verplaatste bijdrage staat met de regel en de
    uitleg op de achtergrondpagina, met een momentopname van de tekst."""
    __tablename__ = "conduct_cases"

    id               = db.Column(db.Integer, primary_key=True)
    post_id          = db.Column(db.Integer, db.ForeignKey('posts.id'), nullable=False, unique=True)
    action           = db.Column(db.String(16), nullable=False)
    rule             = db.Column(db.String(12), nullable=True)      # None bij spam/misbruik
    source           = db.Column(db.String(10), nullable=False, default='ai')  # ai/moderator
    explanation      = db.Column(db.Text, nullable=True)
    explanation_lang = db.Column(db.String(5), nullable=True)
    body_snapshot    = db.Column(db.Text, nullable=True)
    on_background    = db.Column(db.Boolean, nullable=False, default=False)
    acted_at         = db.Column(db.DateTime, nullable=True)        # begin van de bezwaartermijn
    acted_by_id      = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)  # None = AI
    confirmed_by_id  = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    confirmed_at     = db.Column(db.DateTime, nullable=True)
    restored_by_id   = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    restored_at      = db.Column(db.DateTime, nullable=True)
    created_at       = db.Column(db.DateTime, default=datetime.utcnow)

    post         = db.relationship('Post', backref=db.backref('conduct_case', uselist=False,
                                                              cascade='all, delete-orphan'))
    acted_by     = db.relationship('User', foreign_keys=[acted_by_id])
    confirmed_by = db.relationship('User', foreign_keys=[confirmed_by_id])
    restored_by  = db.relationship('User', foreign_keys=[restored_by_id])

    @property
    def removes_from_thread(self):
        return self.action in REMOVING_ACTIONS

    @property
    def objection_deadline(self):
        return self.acted_at + timedelta(days=OBJECTION_DAYS) if self.acted_at else None

    @property
    def current_objections(self):
        """Bezwaren tegen het huidige besluit (na de laatste verplaatsing of verberging)."""
        return [o for o in self.objections if self.acted_at is None or o.created_at >= self.acted_at]

    @property
    def open_objection(self):
        return next((o for o in self.objections if o.decision is None), None)

    def can_object(self, now=None):
        """De auteur kan binnen zeven dagen één keer bezwaar maken."""
        now = now or datetime.utcnow()
        return (self.removes_from_thread and self.objection_deadline is not None
                and now <= self.objection_deadline and not self.current_objections)

    @property
    def background_status(self):
        """De status op de achtergrondpagina."""
        if self.action == 'teruggeplaatst':
            return 'teruggeplaatst_bezwaar' if any(o.decision == 'terugplaatsen' for o in self.objections) \
                else 'teruggeplaatst'
        if self.confirmed_at is not None:
            return 'bevestigd'
        if self.open_objection is not None:
            return 'bezwaar_open'
        if self.objection_deadline and datetime.utcnow() <= self.objection_deadline:
            return 'bezwaar_mogelijk'
        return 'termijn_verlopen'

    @property
    def acted_ago(self):
        return time_ago(self.acted_at or self.created_at)


class SpamCopy(db.Model):
    """The text of a contribution the AI hid as spam, kept for
    conduct.COPY_DAYS days from that moment, also when its author deletes the
    contribution (decision Gerhard, 31 December 2026). Only moderators see it
    (/moderator). Gone at once when the contribution is restored. post_id is
    empty once the row of the post is gone (a deleted fact); user_id once the
    account is deleted."""
    __tablename__ = "spam_copies"

    id          = db.Column(db.Integer, primary_key=True)
    post_id     = db.Column(db.Integer, nullable=True, unique=True)       # no foreign key: the copy outlives the post
    issue_id    = db.Column(db.Integer, nullable=True)                    # likewise
    user_id     = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True, index=True)
    title       = db.Column(db.String(100), nullable=True)                # of a fact
    body        = db.Column(db.Text, nullable=False)
    source      = db.Column(db.Text, nullable=True)                       # of a fact
    source_lang = db.Column(db.String(5), nullable=True)
    explanation = db.Column(db.Text, nullable=True)                       # of the AI
    created_at  = db.Column(db.DateTime, nullable=False, default=datetime.utcnow, index=True)

    author = db.relationship('User', foreign_keys=[user_id])


class ConductObjection(db.Model):
    """Bezwaar van de auteur tegen een verplaatsing of verberging. Een mens
    beslist (handhaven of terugplaatsen); er is geen AI-reactie."""
    __tablename__ = "conduct_objections"

    id            = db.Column(db.Integer, primary_key=True)
    case_id       = db.Column(db.Integer, db.ForeignKey('conduct_cases.id'), nullable=False, index=True)
    author_id     = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    text          = db.Column(db.Text, nullable=False)
    created_at    = db.Column(db.DateTime, default=datetime.utcnow)
    decision      = db.Column(db.String(14), nullable=True)        # handhaven/terugplaatsen, None = open
    decision_note = db.Column(db.String(400), nullable=True)
    decided_by_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    decided_at    = db.Column(db.DateTime, nullable=True)

    case       = db.relationship('ConductCase', backref=db.backref(
        'objections', lazy=True, order_by='ConductObjection.created_at', cascade='all, delete-orphan'))
    author     = db.relationship('User', foreign_keys=[author_id])
    decided_by = db.relationship('User', foreign_keys=[decided_by_id])


class Warning(db.Model):
    """A moderator's warning to a user (user moderation, Gebruiker.dc.html).
    by_id is None once the moderator's account is deleted."""
    __tablename__ = "user_warnings"

    id         = db.Column(db.Integer, primary_key=True)
    user_id    = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False, index=True)
    by_id      = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    message    = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    user = db.relationship('User', foreign_keys=[user_id],
                           backref=db.backref('warnings', lazy=True, order_by='Warning.created_at'))
    by   = db.relationship('User', foreign_keys=[by_id])


class Suspension(db.Model):
    """A suspension of a user until a moment (user moderation). The current
    state is on User.suspended_until; these rows are the history."""
    __tablename__ = "user_suspensions"

    id         = db.Column(db.Integer, primary_key=True)
    user_id    = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False, index=True)
    by_id      = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    reason     = db.Column(db.Text, nullable=False)
    until      = db.Column(db.DateTime, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    user = db.relationship('User', foreign_keys=[user_id],
                           backref=db.backref('suspensions', lazy=True, order_by='Suspension.created_at'))
    by   = db.relationship('User', foreign_keys=[by_id])


# ── Herontwerp: het vraagstuk (Issue) ────────────────────────────────────
# Een vraagstuk is de container waar voorstellen onder hangen: een vraag met
# een eerste bericht, online of als event, met een planning per fase en de
# stemregels. Bouwstap 1: het model, de backfill (elk bestaand voorstel in een
# eigen vraagstuk) en de basispagina's. De fase-automatiek draait tot stap 6/7
# nog op het voorstel; de fasevelden hier worden gezet en getoond.
ISSUE_KINDS = ('online', 'event')


class Issue(db.Model):
    __tablename__ = "issues"

    id                     = db.Column(db.Integer, primary_key=True)
    title                  = db.Column(db.String(300), nullable=False)   # de vraag
    intro                  = db.Column(db.Text, nullable=True)           # het eerste bericht
    kind                   = db.Column(db.String(10), nullable=False, default='online')  # online/event
    event_location         = db.Column(db.String(200), nullable=True)
    event_date             = db.Column(db.DateTime, nullable=True)
    voting_deadline        = db.Column(db.Date, nullable=True)
    # Planning per fase in dagen.
    days_facts             = db.Column(db.Integer, nullable=False, default=21)
    days_adjust            = db.Column(db.Integer, nullable=False, default=5)
    days_vote              = db.Column(db.Integer, nullable=False, default=7)
    # Stemregels.
    support_threshold      = db.Column(db.Integer, nullable=False, default=5)
    proposal_threshold_pct = db.Column(db.Integer, nullable=False, default=50)
    show_interim           = db.Column(db.Boolean, nullable=False, default=True)
    final_vote             = db.Column(db.Boolean, nullable=False, default=True)
    # Fase: de waarden van ISSUE_PHASES (polijstronde P6: met 'samenvatten'
    # tussen stemmen en vervolg als final_vote aanstaat; zie phases).
    phase                  = db.Column(db.String(12), nullable=False, default='feiten', index=True)
    phase_started_at       = db.Column(db.DateTime, nullable=True)
    phase_deadline         = db.Column(db.DateTime, nullable=True)
    created_by_id          = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True, index=True)
    created_at             = db.Column(db.DateTime, default=datetime.utcnow)
    lang                   = db.Column(db.String(5), nullable=True)
    is_closed              = db.Column(db.Boolean, nullable=False, default=False)
    # Stap 2: het gesprek met de gedeelde discussie (de middenkolom van de
    # cockpit). Bij een ingepakt voorstel het gesprek van dat voorstel.
    thread_id              = db.Column(db.Integer, db.ForeignKey('threads.id'), nullable=True, index=True)
    # Superseded by IssueFollowup (the follow-up timeline); kept only as the
    # source of issue_lifecycle.migrate_followup_log, not used otherwise.
    # Stap 7: wat er met het vraagstuk gebeurt (de vervolgtekst), door de
    # initiatiefnemer of een moderator, met het moment van de laatste wijziging.
    followup_text          = db.Column(db.Text, nullable=True)
    followup_at            = db.Column(db.DateTime, nullable=True)
    # Polijstronde P4: de planning als momenten (UTC). Online: het begin van
    # elke fase en het einde van het stemmen; NULL bij vraagstukken van
    # vóór P4 (dan geldt de planning in dagen vanaf de aanmaak). Event: een
    # naam, een toelichting, de dagen (IssueEventDay) en of online bijdragen
    # tussen de eerste en de laatste dag openstaan.
    starts_at              = db.Column(db.DateTime, nullable=True)
    adjust_starts_at       = db.Column(db.DateTime, nullable=True)
    vote_starts_at         = db.Column(db.DateTime, nullable=True)
    vote_ends_at           = db.Column(db.DateTime, nullable=True)
    # FINAL_VOTE_PHASE: the phase eindstemming. Planned for an online issue; once the phase
    # begins and ends the real moments, also at an event. Both equal: the phase was passed
    # over (no visible summary proposal), so there is no result.
    final_vote_starts_at   = db.Column(db.DateTime, nullable=True)
    final_vote_ends_at     = db.Column(db.DateTime, nullable=True)
    event_name             = db.Column(db.String(200), nullable=True)
    event_note             = db.Column(db.Text, nullable=True)
    event_online_between   = db.Column(db.Boolean, nullable=True)
    # K28 (EVENT_MANUAL_CLOSE): closing the event stopped the vote of the phase it was in then.
    vote_stopped_at        = db.Column(db.DateTime, nullable=True)
    # Events step 1b (docs/events.md, K1): the event this issue belongs to
    # (none for an issue for everyone) and its place in the event's list.
    event_id               = db.Column(db.Integer, db.ForeignKey('events.id'), nullable=True, index=True)
    event_position         = db.Column(db.Integer, nullable=True)
    # Step 1q (D): the last new proposal, fact or contribution, or the last phase change
    # (app/new_markers.py), so a list knows "new contributions" in a fixed number of queries.
    last_activity_at       = db.Column(db.DateTime, nullable=True, index=True)
    # Archived (Toegang.dc.html, delete flow step 1): hidden from the public
    # listings, still reachable by its URL; archiving also closes the issue.
    archived_at            = db.Column(db.DateTime, nullable=True)
    # Step 1t (A1, app/areas.py): the area: world, region, country or local (empty for old rows
    # until `flask gebied-vaststellen`); the region of the logo, the country (ISO2) and the place.
    area_scope             = db.Column(db.String(10), nullable=True)
    area_region            = db.Column(db.String(10), nullable=True, index=True)
    area_country           = db.Column(db.String(2), nullable=True, index=True)
    area_place             = db.Column(db.String(120), nullable=True)
    # Step 3b (B, app/themes.py): the code of the theme of the brand; empty without themes.
    theme                  = db.Column(db.String(20), nullable=True)
    # Step 3b (C, app/districts.py): the district (a free region of the brand) of an issue
    # with the area kind 'district'.
    area_district_id       = db.Column(db.Integer, db.ForeignKey('districts.id'), nullable=True, index=True)
    # Step 3b (E, app/phases.py): the phases of the brand when the issue was made; empty: all five.
    phase_set              = db.Column(db.String(60), nullable=True)

    @property
    def is_archived(self):
        return self.archived_at is not None

    created_by = db.relationship('User', foreign_keys=[created_by_id])
    area_district = db.relationship('District', foreign_keys=[area_district_id])
    # Met de backref zet ook een ORM-delete van het gesprek thread_id op NULL
    # (de bulkpaden lopen via proposals.delete_for_threads en issues.detach_threads).
    thread     = db.relationship('Thread', foreign_keys=[thread_id], backref=db.backref('issues', lazy=True))

    def days(self, phase):
        from app.phases import FINAL_DAYS
        return {'feiten': self.days_facts, 'bijstellen': self.days_adjust,
                'stemmen': self.days_vote, **(FINAL_DAYS if self.has_final_phase else {})}.get(phase)

    def plan(self):
        """De geplande (begin, eind) per fase met een doorlooptijd. Met een
        planning in momenten (polijstronde P4) die momenten; anders gerekend
        vanaf de aanmaak: elke fase begint waar de vorige eindigt."""
        if self.starts_at and self.adjust_starts_at and self.vote_starts_at and self.vote_ends_at:
            return self._final_plan({'feiten': (self.starts_at, self.adjust_starts_at),
                                     'bijstellen': (self.adjust_starts_at, self.vote_starts_at),
                                     'stemmen': (self.vote_starts_at, self.vote_ends_at)})
        windows, moment = {}, self.created_at or datetime.utcnow()
        for phase in PROPOSAL_TIMED_PHASES:
            end = moment + timedelta(days=self.days(phase) or 0)
            windows[phase] = (moment, end)
            moment = end
        return self._final_plan(windows)

    def _final_plan(self, windows):
        """plan() with the phases of the summary proposal and the final vote, for an issue that has both."""
        if not self.has_final_phase:
            return windows
        begin = windows['stemmen'][1]
        start = self.final_vote_starts_at or begin + timedelta(days=self.days('samenvatten'))
        end = self.final_vote_ends_at or start + timedelta(days=self.days('eindstemming'))
        windows['samenvatten'] = (begin, start)
        if end > start:   # equal: passed over, without a summary proposal
            windows['eindstemming'] = (start, end)
        return windows

    @property
    def has_final_phase(self):
        """Whether the vote on the summary proposal is a phase of its own here (app/phases.py)."""
        return 'eindstemming' in self.phases

    @property
    def phases(self):
        """De fasen van dit vraagstuk: vier, of vijf met het samenvattende
        voorstel als eigen fase (polijstronde P6). Step 3b (E): the phases of
        its brand when it was made (phase_set; empty: all five)."""
        from app import phases
        return phases.for_object(self.phase_set, self.final_vote)

    @property
    def has_voting(self):
        """Step 3b (E): whether this issue has the voting phase (support, voting list, result)."""
        return 'stemmen' in self.phases

    @property
    def has_adjusting(self):
        """Step 3b (E): whether this issue has the phase in which proposals are adjusted."""
        return 'bijstellen' in self.phases

    @property
    def voting_over(self):
        """The voting phase is behind this issue (summarising or follow-up)."""
        phases = self.phases
        return ('stemmen' in phases and self.phase in phases
                and phases.index(self.phase) > phases.index('stemmen'))

    @property
    def voting_close(self):
        """The last day of voting for the line under the title, and whether it is
        over: (date, bool). From the phase of the final vote on that of the
        final vote, also after it; a final vote that was passed over does not count."""
        begin, end = self.final_vote_starts_at, self.final_vote_ends_at
        if self.has_final_phase and self.phase in ('eindstemming', 'vervolg') and begin and end and begin < end:
            from .issues import to_local
            return to_local(end - timedelta(seconds=1)).date(), self.phase == 'vervolg'
        return self.voting_deadline, self.voting_over

    @property
    def phase_index(self):
        return self.phases.index(self.phase) if self.phase in self.phases else 0


class IssueEventDay(db.Model):
    """Polijstronde P4: een dag van een event, met de tijden (UTC) waarop het
    platform voor bijdragen open is. Standaard één dag."""
    __tablename__ = "issue_event_days"

    id         = db.Column(db.Integer, primary_key=True)
    issue_id   = db.Column(db.Integer, db.ForeignKey('issues.id'), nullable=False, index=True)
    starts_at  = db.Column(db.DateTime, nullable=False)
    ends_at    = db.Column(db.DateTime, nullable=False)

    issue = db.relationship('Issue', backref=db.backref('event_days', lazy=True, order_by='IssueEventDay.starts_at',
                                                        cascade='all, delete-orphan'))


# Events (docs/events.md): the stored codes of the format; the label is
# translated when shown.
EVENT_FORMATS = ('location', 'online', 'hybrid')


class Event(db.Model):
    """Events step 1b (docs/events.md, K1): a gathering with its own space.
    The issues of the event point to it (Issue.event_id). Name and note are
    user content in `lang`, translated via content_i18n and content_jobs."""
    __tablename__ = "events"

    id                       = db.Column(db.Integer, primary_key=True)
    code                     = db.Column(db.String(8), nullable=False, unique=True)
    name                     = db.Column(db.String(200), nullable=False)
    note                     = db.Column(db.Text, nullable=True)
    format                   = db.Column(db.String(10), nullable=False, default='location')
    location                 = db.Column(db.String(200), nullable=True)
    online_url               = db.Column(db.String(500), nullable=True)
    online_between           = db.Column(db.Boolean, nullable=False, default=False)
    everyone_votes           = db.Column(db.Boolean, nullable=False, default=True)
    everyone_votes_locked_at = db.Column(db.DateTime, nullable=True)
    open_for_issues          = db.Column(db.Boolean, nullable=False, default=False)
    shared_at                = db.Column(db.DateTime, nullable=True)
    shared_by_id             = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    # Step 1d: the organiser chose "Not now" on the card after the last day.
    share_dismissed_at       = db.Column(db.DateTime, nullable=True)
    # Step 1r (K27): what happens after the event, chosen beforehand: 'public'
    # (Make public), 'private' (Only for participants) or 'later' (I decide
    # after the event). Existing events: 'public' when shared, else 'later'.
    after_end                = db.Column(db.String(10), nullable=True, default='later')
    # K28 (EVENT_MANUAL_CLOSE): closed by hand by the organiser; None while open.
    closed_at                = db.Column(db.DateTime, nullable=True)
    created_by_id            = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True, index=True)
    created_at               = db.Column(db.DateTime, default=datetime.utcnow)
    lang                     = db.Column(db.String(5), nullable=True)
    archived_at              = db.Column(db.DateTime, nullable=True)
    # Step 1h (K16): the time zone of the event (an IANA name). The days are
    # entered in it and stored in UTC.
    timezone                 = db.Column(db.String(64), nullable=False, default='Europe/Amsterdam',
                                         server_default='Europe/Amsterdam')
    # Step 1j (K19): one set of voting rules and one phase for all issues of
    # the event; the rules are copied to every issue of the event
    # (events.sync_rules). phase NULL: not migrated yet (events.migrate_rules).
    support_threshold        = db.Column(db.Integer, nullable=False, default=5, server_default='5')
    proposal_threshold_pct   = db.Column(db.Integer, nullable=False, default=50, server_default='50')
    show_interim             = db.Column(db.Boolean, nullable=False, default=True, server_default=db.true())
    final_vote               = db.Column(db.Boolean, nullable=False, default=False, server_default=db.false())
    phase                    = db.Column(db.String(20), nullable=True, default='feiten')
    # Step 3b (E, app/phases.py): the phases of the brand when the event was made; empty: all five.
    phase_set                = db.Column(db.String(60), nullable=True)

    created_by = db.relationship('User', foreign_keys=[created_by_id])
    days       = db.relationship('EventDay', lazy=True, order_by='EventDay.starts_at',
                                 cascade='all, delete-orphan', backref='event')
    issues     = db.relationship('Issue', lazy=True, order_by='(Issue.event_position, Issue.id)',
                                 backref=db.backref('event', lazy=True))

    @property
    def phases(self):
        """Step 1j (K19): the phases of the event, those of an issue with its final_vote.
        Step 3b (E): of its brand when it was made (phase_set; empty: all five)."""
        from app import phases
        return phases.for_object(self.phase_set, self.final_vote)

    @property
    def has_voting(self):
        return 'stemmen' in self.phases

    @property
    def phase_index(self):
        return self.phases.index(self.phase) if self.phase in self.phases else 0


class EventFollow(db.Model):
    """Events step 1j (K20): a participant follows an event (chosen by
    themselves, like following an issue): the event is in Your events and
    they get a notification when an issue is added or the event moves to the
    next phase. Gone when they unfollow or delete their account."""
    __tablename__ = "event_follows"

    id         = db.Column(db.Integer, primary_key=True)
    user_id    = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    event_id   = db.Column(db.Integer, db.ForeignKey('events.id'), nullable=False, index=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    __table_args__ = (db.UniqueConstraint('user_id', 'event_id', name='uq_event_follow'),)


class EventParticipant(db.Model):
    """Events step 1o3: a logged in user takes part in an event once they
    open the event page via the link, the QR code or the event code (also
    after logging in or signing up there; the events in the cookie of K20
    become participations at login). Participants get the notifications of
    the event and see it in the menu and on /events. "Stop taking part"
    removes the row; opening the link again adds it. The organiser always
    takes part without a row. Replaces following (event_follows, kept until
    the clean up of step 1p)."""
    __tablename__ = "event_participants"

    id        = db.Column(db.Integer, primary_key=True)
    event_id  = db.Column(db.Integer, db.ForeignKey('events.id'), nullable=False, index=True)
    user_id   = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False, index=True)
    joined_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    __table_args__ = (db.UniqueConstraint('event_id', 'user_id', name='uq_event_participant'),)


# Events step 1g (K14): the states of a request to organise events.
ORGANISER_REQUEST_STATES = ('open', 'granted', 'rejected', 'withdrawn')
ORGANISER_REQUEST_MAX = 500


class EventOrganiserRequest(db.Model):
    """Events step 1g (docs/events.md, K14): a request for the right to
    organise events, with the user's explanation (personal data with one
    purpose: judging the request; gone when the account is deleted). One
    open request per user at a time."""
    __tablename__ = "event_organiser_requests"

    id            = db.Column(db.Integer, primary_key=True)
    user_id       = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False, index=True)
    text          = db.Column(db.Text, nullable=False)
    created_at    = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    status        = db.Column(db.String(10), nullable=False, default='open')   # ORGANISER_REQUEST_STATES
    decided_by_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    decided_at    = db.Column(db.DateTime, nullable=True)
    reason        = db.Column(db.Text, nullable=True)
    # The language the request was written in (shown via mt_inline to moderators).
    lang          = db.Column(db.String(5), nullable=True)

    user = db.relationship('User', foreign_keys=[user_id])


class EventDay(db.Model):
    """A day of an event, with the times (UTC) the platform is open for
    contributions, as IssueEventDay."""
    __tablename__ = "event_days"

    id         = db.Column(db.Integer, primary_key=True)
    event_id   = db.Column(db.Integer, db.ForeignKey('events.id'), nullable=False, index=True)
    starts_at  = db.Column(db.DateTime, nullable=False)
    ends_at    = db.Column(db.DateTime, nullable=False)


class IssueFollow(db.Model):
    """Polijstronde P3: een gebruiker volgt een vraagstuk en krijgt de
    meldingen ervan in de dagelijkse samenvatting, naast de initiatiefnemer
    en wie heeft bijgedragen. Eén keer per gebruiker per vraagstuk."""
    __tablename__ = "issue_follows"

    id         = db.Column(db.Integer, primary_key=True)
    issue_id   = db.Column(db.Integer, db.ForeignKey('issues.id'), nullable=False, index=True)
    user_id    = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False, index=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    __table_args__ = (db.UniqueConstraint('issue_id', 'user_id', name='uq_issue_follow'),)


class IssueFollowup(db.Model):
    """Herontwerp stap 7: de vervolgfase als tijdlijn. Elke update is een
    eigen gedateerde regel (nieuwste eerst); oude blijven staan. Toevoegen
    doet de initiatiefnemer of een moderator; alleen de nieuwste is te
    bewerken of te verwijderen."""
    __tablename__ = "issue_followups"

    id         = db.Column(db.Integer, primary_key=True)
    issue_id   = db.Column(db.Integer, db.ForeignKey('issues.id'), nullable=False, index=True)
    author_id  = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    body       = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    edited_at  = db.Column(db.DateTime, nullable=True)
    # Multilingual phase 2: the language the update is written in (the
    # source of its translations); filled with the issue's language.
    lang       = db.Column(db.String(5), nullable=True)

    issue  = db.relationship('Issue', backref=db.backref(
        'followups', lazy=True, cascade='all, delete-orphan',
        order_by="IssueFollowup.created_at.desc(), IssueFollowup.id.desc()"))
    author = db.relationship('User')


# ── Herontwerp stap 4: voorstellen als onderdeel van een vraagstuk ───────
# Een licht voorstel onder een vraagstuk: een stelling, een toelichting en
# een inbrenger, zonder eigen gesprek (de discussie is die van het
# vraagstuk). Bewust een eigen tabel naast Proposal: dat oude model (een
# voorstel is een gesprek, met de tik, stemrondes en samenvattingen) blijft
# ongemoeid tot het in stap 7 wordt uitgefaseerd. Zie app/issue_proposals.py.

class IssueProposal(db.Model):
    __tablename__ = "issue_proposals"

    id                   = db.Column(db.Integer, primary_key=True)
    issue_id             = db.Column(db.Integer, db.ForeignKey('issues.id'), nullable=False, index=True)
    statement            = db.Column(db.String(300), nullable=False)   # één zin
    explanation          = db.Column(db.Text, nullable=True)
    created_by_id        = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True, index=True)
    created_at           = db.Column(db.DateTime, default=datetime.utcnow)
    lang                 = db.Column(db.String(5), nullable=True)
    # Bijstellen in de bijstelfase van het vraagstuk (polijstronde P5: vaker
    # dan eens, met de versies in IssueProposalVersion); de oorspronkelijke
    # versie blijft ook hier bewaard (zoals bij Proposal).
    original_statement   = db.Column(db.String(300), nullable=True)
    original_explanation = db.Column(db.Text, nullable=True)
    revised_at           = db.Column(db.DateTime, nullable=True)
    # Stap 6: het samenvattende voorstel van de initiatiefnemer (aan het einde, als
    # final_vote van het vraagstuk aanstaat). NULL telt als False.
    is_final             = db.Column(db.Boolean, nullable=True, default=False)
    # Delete rights step 1: soft-hidden by a moderator (app/issues.hide/unhide).
    # Not yet filtered from the public listings; that is a later step.
    hidden_at            = db.Column(db.DateTime, nullable=True)
    hidden_by_id         = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)

    issue      = db.relationship('Issue', backref=db.backref('issue_proposals', lazy=True))
    created_by = db.relationship('User', foreign_keys=[created_by_id])

    @property
    def is_hidden(self):
        return self.hidden_at is not None


class IssueProposalVersion(db.Model):
    """Polijstronde P5: een versie van een voorstel. Versie 1 is het
    oorspronkelijke voorstel; elke bijstelling (meerdere keren mogelijk in de
    bijstelfase) voegt een versie toe. Voorstellen van vóór P5 hebben nog
    geen rijen; app/issue_proposals.versions leidt ze dan af uit
    original_statement en de huidige tekst."""
    __tablename__ = "issue_proposal_versions"

    id          = db.Column(db.Integer, primary_key=True)
    proposal_id = db.Column(db.Integer, db.ForeignKey('issue_proposals.id'), nullable=False, index=True)
    number      = db.Column(db.Integer, nullable=False)
    statement   = db.Column(db.String(300), nullable=False)
    explanation = db.Column(db.Text, nullable=True)
    created_at  = db.Column(db.DateTime, default=datetime.utcnow)

    __table_args__ = (db.UniqueConstraint('proposal_id', 'number', name='uq_issue_proposal_version'),)

    proposal = db.relationship('IssueProposal', backref=db.backref('version_rows', lazy=True,
                                                                   order_by='IssueProposalVersion.number',
                                                                   cascade='all, delete-orphan'))


MODERATION_ACTIONS = ('hide', 'unhide', 'delete_proposal', 'delete_issue', 'delete_chart',
                      # Events step 1d: sharing an event, undoing it, a new link (one row per issue).
                      'share_event', 'unshare_event', 'event_new_link',
                      # Events step 1j (K19): all issues of the event to the next phase.
                      'event_next_phase',
                      # K28 (EVENT_MANUAL_CLOSE): the event closed by hand, and opened again.
                      'event_close', 'event_reopen',
                      # Events step 1m (K21): an event deleted with its issues (target_type 'event').
                      'delete_event',
                      # Events step 1g (K14): the right to organise events (target_type 'user').
                      'grant_organise', 'revoke_organise', 'allow_request', 'reject_request',
                      # Step 1q (F, K26): content actions on an issue (also by the organiser of its event).
                      'archive_issue', 'unarchive_issue', 'reopen_issue', 'close_issue',
                      'move_post', 'hide_post', 'restore_post', 'resolve_dispute',
                      # Step 3b (C): a district renamed or merged into another (target_type 'district').
                      'rename_district', 'merge_district')


class RoleChange(db.Model):
    """Every change of rights (admin, moderator, senior moderator, back to
    member), via the command line (flask rechten, app/cli.py) or the admin
    page: who, which account, the old and the new rights, when and how
    (app/rights.py). Its own small table: moderation_actions has no room for
    an old and a new value. The row stays when an account goes; the
    usernames at the time stay with it."""
    __tablename__ = "role_changes"

    id          = db.Column(db.Integer, primary_key=True)
    user_id     = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True, index=True)
    username    = db.Column(db.String(80), nullable=True)          # the account at the time
    old_rights  = db.Column(db.String(20), nullable=False)         # admin | senior_moderator | moderator | voter | contributor
    new_rights  = db.Column(db.String(20), nullable=False)
    via         = db.Column(db.String(20), nullable=False)         # command | admin_page
    actor_id    = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    actor_label = db.Column(db.String(80), nullable=True)          # the admin's username, or the system user of the command
    created_at  = db.Column(db.DateTime, nullable=False, default=datetime.utcnow, index=True)


class JudgeQueue(db.Model):
    """A judgement of the AI that still has to be made (app/judge_queue.py):
    kind 'post', 'issue' or 'proposal' with its id (no foreign key: a row of
    an item that is gone goes at the next run). No text and no user."""
    __tablename__ = 'judge_queue'
    id = db.Column(db.Integer, primary_key=True)
    kind = db.Column(db.String(10), nullable=False)
    item_id = db.Column(db.Integer, nullable=False)
    queued_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow, index=True)
    claimed_at = db.Column(db.DateTime, nullable=True)
    attempts = db.Column(db.Integer, nullable=False, default=0)
    __table_args__ = (db.UniqueConstraint('kind', 'item_id', name='uq_judge_queue_item'),)


class AiUsage(db.Model):
    """One row per AI call (app/ai_usage.py): when, what for, which model and
    how many tokens. No user and no text: no personal data. Rows older than
    24 months go at the hourly tick. `tenant` is for later (one platform,
    several brands); for now always "gu"."""
    __tablename__ = 'ai_usage'
    id = db.Column(db.Integer, primary_key=True)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow, index=True)
    purpose = db.Column(db.String(30), nullable=False)
    model = db.Column(db.String(80), nullable=False, default='')
    input_tokens = db.Column(db.Integer, nullable=False, default=0)
    output_tokens = db.Column(db.Integer, nullable=False, default=0)
    tenant = db.Column(db.String(40), nullable=False, default='gu', server_default='gu')


class MonthlyMetric(db.Model):
    """One figure of one finished month (app/metrics.py): key and value, so
    a new figure needs no migration. Page views of the current month are
    added up here too. No personal data."""
    __tablename__ = 'monthly_metrics'
    id = db.Column(db.Integer, primary_key=True)
    tenant = db.Column(db.String(40), nullable=False, default='gu', server_default='gu')
    month = db.Column(db.String(7), nullable=False)          # YYYY-MM
    key = db.Column(db.String(40), nullable=False)
    value = db.Column(db.Float, nullable=False)
    computed_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)

    __table_args__ = (db.UniqueConstraint('tenant', 'month', 'key', name='uq_monthly_metric'),)


class FixedCost(db.Model):
    """A fixed cost of one month in euro, entered by the admin on
    /admin/cijfers (app/metrics.py, FIXED_COST_KINDS)."""
    __tablename__ = 'fixed_costs'
    id = db.Column(db.Integer, primary_key=True)
    tenant = db.Column(db.String(40), nullable=False, default='gu', server_default='gu')
    month = db.Column(db.String(7), nullable=False, index=True)   # YYYY-MM
    kind = db.Column(db.String(20), nullable=False)
    amount = db.Column(db.Numeric(10, 2), nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)


class District(db.Model):
    """Step 3b (C, app/districts.py): a region of the brand that participants
    name themselves (a province, an area, a nature reserve); not tied to a
    country. key is the name normalised (lower case, spaces and hyphens the
    same, no accents): one district per key. merged_into: after a merge the
    old district points at the one that stays, so its name still leads there."""
    __tablename__ = "districts"

    id             = db.Column(db.Integer, primary_key=True)
    name           = db.Column(db.String(120), nullable=False)
    key            = db.Column(db.String(120), nullable=False, unique=True)
    created_by_id  = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    created_at     = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    merged_into_id = db.Column(db.Integer, db.ForeignKey('districts.id'), nullable=True)


class ModerationAction(db.Model):
    """Delete rights step 1: audit log of hiding, unhiding and deleting issues
    and proposals. target_id is no foreign key: the target may be gone, so a
    short snapshot of its title or statement is kept."""
    __tablename__ = "moderation_actions"

    id          = db.Column(db.Integer, primary_key=True)
    actor_id    = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True, index=True)
    action      = db.Column(db.String(20), nullable=False)        # see MODERATION_ACTIONS
    target_type = db.Column(db.String(20), nullable=False)        # 'issue' | 'proposal'
    target_id   = db.Column(db.Integer, nullable=False, index=True)
    # Step 2: the issue the action belongs to, so the manage screen still finds
    # actions on proposals that are gone. No foreign key: the issue may be gone too.
    issue_id    = db.Column(db.Integer, nullable=True, index=True)
    snapshot    = db.Column(db.String(300), nullable=True)        # title or statement at the time
    # Events step 1m (K21): with delete_event, the number of issues that went along.
    amount      = db.Column(db.Integer, nullable=True)
    created_at  = db.Column(db.DateTime, nullable=False, default=datetime.utcnow, index=True)


class IssueProposalRead(db.Model):
    """Discussie stap 3: wanneer een gebruiker een voorstel voor het laatst
    opende (UTC). Nieuwere reacties maken de reactieteller actief."""
    __tablename__ = "issue_proposal_reads"

    id                = db.Column(db.Integer, primary_key=True)
    user_id           = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False, index=True)
    issue_proposal_id = db.Column(db.Integer, db.ForeignKey('issue_proposals.id'), nullable=False, index=True)
    last_seen_at      = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)

    __table_args__ = (db.UniqueConstraint('user_id', 'issue_proposal_id', name='uq_issue_proposal_read'),)


class IssueRead(db.Model):
    """Step 1q (D): when a user last opened an issue (UTC), as issue_proposal_reads
    for proposals. For the blue dot before what is new (app/new_markers.py)."""
    __tablename__ = "issue_reads"

    id           = db.Column(db.Integer, primary_key=True)
    user_id      = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False, index=True)
    issue_id     = db.Column(db.Integer, db.ForeignKey('issues.id'), nullable=False, index=True)
    last_seen_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)

    __table_args__ = (db.UniqueConstraint('user_id', 'issue_id', name='uq_issue_read'),)


class IssueProposalSupport(db.Model):
    """Eén steunbetuiging per gebruiker per voorstel (niet het eigen voorstel)."""
    __tablename__ = "issue_proposal_supports"

    id          = db.Column(db.Integer, primary_key=True)
    proposal_id = db.Column(db.Integer, db.ForeignKey('issue_proposals.id'), nullable=False, index=True)
    user_id     = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False, index=True)
    created_at  = db.Column(db.DateTime, default=datetime.utcnow)

    __table_args__ = (db.UniqueConstraint('proposal_id', 'user_id', name='uq_issue_proposal_support'),)

    proposal = db.relationship('IssueProposal', backref=db.backref('supports', lazy=True,
                                                                   cascade='all, delete-orphan'))


class IssueProposalVote(db.Model):
    """Stap 6: één stem per stemgerechtigde per voorstel (voor, tegen,
    onthouding), te wijzigen zolang het stemmen loopt. De uitslag wordt uit
    deze rijen berekend; bij het verwijderen van een account blijft de stem
    staan zonder naam (user_id NULL), zodat de uitslag niet verandert."""
    __tablename__ = "issue_proposal_votes"

    id          = db.Column(db.Integer, primary_key=True)
    proposal_id = db.Column(db.Integer, db.ForeignKey('issue_proposals.id'), nullable=False, index=True)
    user_id     = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True, index=True)
    choice      = db.Column(db.String(12), nullable=False)              # VOTE_CHOICES
    created_at  = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at  = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    __table_args__ = (db.UniqueConstraint('proposal_id', 'user_id', name='uq_issue_proposal_vote'),)

    proposal = db.relationship('IssueProposal', backref=db.backref('votes', lazy=True, cascade='all, delete-orphan'))


class IssueProposalFact(db.Model):
    """Stap 5: een feit gekoppeld aan een voorstel. Koppelen, niet kopiëren:
    het feit blijft in de gedeelde lijst van het vraagstuk (een Post met kind
    'feit' in het gesprek van het vraagstuk). Eén keer per voorstel en feit."""
    __tablename__ = "issue_proposal_facts"

    id           = db.Column(db.Integer, primary_key=True)
    proposal_id  = db.Column(db.Integer, db.ForeignKey('issue_proposals.id'), nullable=False, index=True)
    fact_post_id = db.Column(db.Integer, db.ForeignKey('posts.id'), nullable=False, index=True)
    linked_by_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    # Background figures (step 1g): laid by the AI. Not "linked_by_id is
    # empty": that is also a member who deleted their account.
    by_ai        = db.Column(db.Boolean, nullable=False, default=False)
    created_at   = db.Column(db.DateTime, default=datetime.utcnow)

    __table_args__ = (db.UniqueConstraint('proposal_id', 'fact_post_id', name='uq_issue_proposal_fact'),)

    proposal  = db.relationship('IssueProposal', backref=db.backref('fact_links', lazy=True,
                                                                    cascade='all, delete-orphan'))
    fact      = db.relationship('Post', foreign_keys=[fact_post_id])
    linked_by = db.relationship('User', foreign_keys=[linked_by_id])


# ── Fase E: het voorstel als bijzonder soort gesprek ─────────────────────
# Een voorstel hangt één-op-één aan een gesprek (Thread); een gewoon gesprek
# heeft geen Proposal. Vier fasen; in stap 1 staat elk voorstel in de eerste.
PROPOSAL_KINDS = ('publiek', 'event')
PROPOSAL_PHASES = ('feiten', 'bijstellen', 'stemmen', 'vervolg')
# Polijstronde P6: een vraagstuk met final_vote heeft een eigen fase voor het
# samenvattende voorstel (opstellen en de nieuwe stemming) vóór het vervolg.
ISSUE_PHASES = ('feiten', 'bijstellen', 'stemmen', 'samenvatten', 'vervolg')
# Fasen met een doorlooptijd (bij een publiek voorstel).
PROPOSAL_TIMED_PHASES = ('feiten', 'bijstellen', 'stemmen')


class Proposal(db.Model):
    """Een voorstel: de titel van het gesprek is de stelling. Publiek: vaste
    planning uit de starttijd en de doorlooptijden per fase. Event: de host
    (indiener of moderator) stuurt de fasen later handmatig, zonder datums."""
    __tablename__ = "proposals"

    id                 = db.Column(db.Integer, primary_key=True)
    thread_id          = db.Column(db.Integer, db.ForeignKey('threads.id'), nullable=False, unique=True)
    kind               = db.Column(db.String(10), nullable=False)          # publiek/event
    phase              = db.Column(db.String(12), nullable=False, default='feiten')
    # Aangenomen bij meer dan dit percentage voor (later instelbaar).
    threshold_pct      = db.Column(db.Integer, nullable=False, default=50)
    show_live_tally    = db.Column(db.Boolean, nullable=False, default=False)
    host_id            = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    started_at         = db.Column(db.DateTime, nullable=True)
    # Doorlooptijden in minuten en de daaruit berekende vaste datums (alleen publiek).
    feiten_minutes     = db.Column(db.Integer, nullable=True)
    bijstellen_minutes = db.Column(db.Integer, nullable=True)
    stemmen_minutes    = db.Column(db.Integer, nullable=True)
    feiten_start       = db.Column(db.DateTime, nullable=True)
    feiten_end         = db.Column(db.DateTime, nullable=True)
    bijstellen_start   = db.Column(db.DateTime, nullable=True)
    bijstellen_end     = db.Column(db.DateTime, nullable=True)
    stemmen_start      = db.Column(db.DateTime, nullable=True)
    stemmen_end        = db.Column(db.DateTime, nullable=True)
    # Stap 3: wanneer de fase voor het laatst wisselde, en het eenmalige
    # bijstellen van de stelling (de oorspronkelijke tekst blijft bewaard).
    phase_changed_at   = db.Column(db.DateTime, nullable=True)
    revised_at         = db.Column(db.DateTime, nullable=True)
    original_statement = db.Column(db.Text, nullable=True)
    # Stap 4: de uitslag, berekend en vastgelegd bij het sluiten van de
    # stemfase. Percentage voor van de geldige stemmen (voor plus tegen);
    # onthoudingen tellen voor de opkomst, niet voor de uitslag.
    result             = db.Column(db.String(12), nullable=True)   # aangenomen/verworpen
    result_pct         = db.Column(db.Float, nullable=True)        # None bij nul geldige stemmen
    votes_for          = db.Column(db.Integer, nullable=True)
    votes_against      = db.Column(db.Integer, nullable=True)
    votes_abstain      = db.Column(db.Integer, nullable=True)
    eligible_count     = db.Column(db.Integer, nullable=True)      # stemgerechtigden bij het sluiten
    result_at          = db.Column(db.DateTime, nullable=True)
    created_at         = db.Column(db.DateTime, default=datetime.utcnow)
    # Herontwerp stap 1: het vraagstuk waar dit voorstel onder hangt.
    issue_id           = db.Column(db.Integer, db.ForeignKey('issues.id'), nullable=True, index=True)

    # lazy='joined': het voorstel komt mee met elke Thread-query (een LEFT
    # JOIN), dus geen extra databaseronde in het overzicht of op de pagina.
    thread = db.relationship('Thread', backref=db.backref('proposal', uselist=False, lazy='joined',
                                                          cascade='all, delete-orphan'))
    host   = db.relationship('User', foreign_keys=[host_id])
    issue  = db.relationship('Issue', backref=db.backref('proposals', lazy=True))

    def window(self, phase):
        """(begin, eind) van een fase; bij een event (None, None). Vervolg
        begint als het stemmen eindigt en heeft geen eind."""
        if phase == 'vervolg':
            return self.stemmen_end, None
        return getattr(self, f'{phase}_start', None), getattr(self, f'{phase}_end', None)

    @property
    def phase_index(self):
        return PROPOSAL_PHASES.index(self.phase) if self.phase in PROPOSAL_PHASES else 0

    @property
    def votes_total(self):
        return (self.votes_for or 0) + (self.votes_against or 0) + (self.votes_abstain or 0)

    @property
    def against_pct(self):
        return None if self.result_pct is None else round(100 - self.result_pct, 1)

    @property
    def turnout_pct(self):
        if not self.eligible_count:
            return None
        return round(100.0 * self.votes_total / self.eligible_count, 1)

    # Fase E, stap 5c: extra publieke stemrondes.
    @property
    def open_round(self):
        return next((r for r in self.rounds if r.closed_at is None), None)

    @property
    def last_closed_round(self):
        closed = [r for r in self.rounds if r.closed_at is not None]
        return closed[-1] if closed else None

    @property
    def is_public(self):
        """Publiek: een publiek voorstel, of een event met een publieke ronde."""
        return self.kind == 'publiek' or bool(self.rounds)


VOTE_CHOICES = ('voor', 'tegen', 'onthouding')


class ProposalVote(db.Model):
    """Eén stem per persoon per voorstel (unieke koppeling). Wijzigen kan
    zolang de stemfase loopt; daarna staat hij vast."""
    __tablename__ = "proposal_votes"

    id          = db.Column(db.Integer, primary_key=True)
    proposal_id = db.Column(db.Integer, db.ForeignKey('proposals.id'), nullable=False, index=True)
    user_id     = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False, index=True)
    choice      = db.Column(db.String(12), nullable=False)              # voor/tegen/onthouding
    created_at  = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at  = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    __table_args__ = (db.UniqueConstraint('proposal_id', 'user_id', name='uq_proposal_vote'),)

    proposal = db.relationship('Proposal', backref=db.backref('votes', lazy=True, cascade='all, delete-orphan'))


class _ResultMixin:
    """Gedeelde weergave van een uitslag (voorstel of extra ronde)."""

    @property
    def votes_total(self):
        return (self.votes_for or 0) + (self.votes_against or 0) + (self.votes_abstain or 0)

    @property
    def against_pct(self):
        return None if self.result_pct is None else round(100 - self.result_pct, 1)

    @property
    def turnout_pct(self):
        if not self.eligible_count:
            return None
        return round(100.0 * self.votes_total / self.eligible_count, 1)


class ProposalRound(_ResultMixin, db.Model):
    """Fase E, stap 5c: een extra, altijd publieke stemronde na het vervolg,
    op dezelfde (eventueel bijgestelde) stelling. Ronde 1 is de oorspronkelijke
    cyclus (de uitslag staat op Proposal); extra rondes zijn 2, 3, enzovoort,
    elk met een vaste einddatum en een eigen vastgelegde uitslag."""
    __tablename__ = "proposal_rounds"

    id             = db.Column(db.Integer, primary_key=True)
    proposal_id    = db.Column(db.Integer, db.ForeignKey('proposals.id'), nullable=False, index=True)
    number         = db.Column(db.Integer, nullable=False)
    opened_by_id   = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    opened_at      = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    voting_minutes = db.Column(db.Integer, nullable=False)
    voting_end     = db.Column(db.DateTime, nullable=False)
    closed_at      = db.Column(db.DateTime, nullable=True)
    result         = db.Column(db.String(12), nullable=True)
    result_pct     = db.Column(db.Float, nullable=True)
    votes_for      = db.Column(db.Integer, nullable=True)
    votes_against  = db.Column(db.Integer, nullable=True)
    votes_abstain  = db.Column(db.Integer, nullable=True)
    eligible_count = db.Column(db.Integer, nullable=True)
    result_at      = db.Column(db.DateTime, nullable=True)

    __table_args__ = (db.UniqueConstraint('proposal_id', 'number', name='uq_proposal_round'),)

    # selectin: de rondes komen in één extra query mee met de geladen
    # voorstellen (statuslabel in het overzicht), zonder query per voorstel.
    proposal = db.relationship('Proposal', backref=db.backref(
        'rounds', lazy='selectin', order_by='ProposalRound.number', cascade='all, delete-orphan'))


class RoundVote(db.Model):
    """Eén stem per persoon per extra ronde (unieke koppeling ronde, gebruiker)."""
    __tablename__ = "round_votes"

    id         = db.Column(db.Integer, primary_key=True)
    round_id   = db.Column(db.Integer, db.ForeignKey('proposal_rounds.id'), nullable=False, index=True)
    user_id    = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False, index=True)
    choice     = db.Column(db.String(12), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    __table_args__ = (db.UniqueConstraint('round_id', 'user_id', name='uq_round_vote'),)

    round = db.relationship('ProposalRound', backref=db.backref('votes', lazy=True, cascade='all, delete-orphan'))


# ── Fase E, stap 5b: volgen en de dagelijkse samenvatting ─────────────────

class ProposalFollow(db.Model):
    """Wie een publiek voorstel volgt. Eén rij per persoon per voorstel.
    active False betekent: bewust ontvolgd, dan volgt meedoen niet opnieuw
    automatisch (alleen de knop zet het weer aan)."""
    __tablename__ = "proposal_follows"

    id          = db.Column(db.Integer, primary_key=True)
    proposal_id = db.Column(db.Integer, db.ForeignKey('proposals.id'), nullable=False, index=True)
    user_id     = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False, index=True)
    active      = db.Column(db.Boolean, nullable=False, default=True)
    created_at  = db.Column(db.DateTime, default=datetime.utcnow)

    __table_args__ = (db.UniqueConstraint('proposal_id', 'user_id', name='uq_proposal_follow'),)

    proposal = db.relationship('Proposal', backref=db.backref('follows', lazy=True, cascade='all, delete-orphan'))


class Digest(db.Model):
    """Eén dagelijkse samenvatting voor één gebruiker: de belangrijke
    veranderingen in zijn gevolgde voorstellen, als JSON (per voorstel de
    titel, de veranderingen en de nieuwe activiteit). In het forum getoond in
    de taal van de lezer; per e-mail in beide talen."""
    __tablename__ = "digests"

    id         = db.Column(db.Integer, primary_key=True)
    user_id    = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False, index=True)
    items_json = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    emailed_at = db.Column(db.DateTime, nullable=True)

    @property
    def items(self):
        import json
        try:
            return json.loads(self.items_json)
        except ValueError:
            return []


class Notification(db.Model):
    """One in-app notification for one user (notifications step 3a). Reference
    only: the line and the link are built per category and language when
    rendering (app/notifications.notification_line), never stored as text.
    A 'feit' row with dispute_id set is the resolved case; without it, the
    fact was challenged."""
    __tablename__ = "notifications"

    id         = db.Column(db.Integer, primary_key=True)
    user_id    = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False, index=True)
    category   = db.Column(db.String(16), nullable=False)
    thread_id  = db.Column(db.Integer, db.ForeignKey('threads.id'), nullable=True)
    issue_id   = db.Column(db.Integer, db.ForeignKey('issues.id'), nullable=True)
    post_id    = db.Column(db.Integer, db.ForeignKey('posts.id'), nullable=True)
    actor_id   = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    dispute_id = db.Column(db.Integer, db.ForeignKey('fact_disputes.id'), nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, index=True)
    read_at    = db.Column(db.DateTime, nullable=True)
    # Step 3a-2: a tick-driven notification carries a stable key (e.g.
    # "issue:7:phase:stemmen:<start>"), so the hourly tick creates it once.
    # The instant events leave it NULL.
    event_key  = db.Column(db.String(80), nullable=True)
    # Step 3b: shown in the app (NULL counts as true: the 3a rows were), and
    # when the per-event email went out.
    in_app     = db.Column(db.Boolean, nullable=True)
    emailed_at = db.Column(db.DateTime, nullable=True)
    # Step 4: the system notifications point at the warning or suspension
    # (the line shows its message, or its end date and reason).
    warning_id    = db.Column(db.Integer, db.ForeignKey('user_warnings.id'), nullable=True)
    suspension_id = db.Column(db.Integer, db.ForeignKey('user_suspensions.id'), nullable=True)
    # Events step 1g: the request to organise events a notification is about
    # (to the moderators: a new request; to the user: the outcome).
    organiser_request_id = db.Column(db.Integer, db.ForeignKey('event_organiser_requests.id'), nullable=True)

    __table_args__ = (db.Index('ix_notifications_user_id_event_key', 'user_id', 'event_key'),)


class ContentTranslation(db.Model):
    """Multilingual phase 0 step 6: a translation of one field of one piece of
    content (a post body, a thread title, an AI explanation) into one language.

    The original lives on the object itself, in the language it was written in
    (its source language). These rows are a cache per language: is_machine
    marks an AI translation, False a handwritten one (editors, demo content).
    source_hash is the hash of the original when this translation was made; a
    translation whose hash no longer matches belongs to an older version and
    is not shown. Read and write only through app/content_i18n.py."""
    __tablename__ = "content_translations"

    id          = db.Column(db.Integer, primary_key=True)
    object_type = db.Column(db.String(40), nullable=False)   # the table name, e.g. 'posts'
    object_id   = db.Column(db.Integer, nullable=False)
    field       = db.Column(db.String(40), nullable=False)   # the attribute of the original
    lang        = db.Column(db.String(10), nullable=False)
    text        = db.Column(db.Text, nullable=False)
    is_machine  = db.Column(db.Boolean, nullable=False, default=False)
    source_hash = db.Column(db.String(64), nullable=False)
    created_at  = db.Column(db.DateTime, default=datetime.utcnow)

    # The unique constraint is also the lookup index (object first, then field
    # and language).
    __table_args__ = (db.UniqueConstraint('object_type', 'object_id', 'field', 'lang',
                                          name='uq_content_translations_object_field_lang'),)


class FactChart(db.Model):
    """Background figures (docs/achtergrondcijfers.md), step 1b: one chart
    with one fact (a Post with fact_type 'cijfer', made in step 1d). Which
    indicator of which source, which entities (their order is the colour
    order), which average the source supplies (or none), and which period.
    The figures themselves live in the snapshots (ChartSnapshot)."""
    __tablename__ = "fact_charts"

    id          = db.Column(db.Integer, primary_key=True)
    post_id     = db.Column(db.Integer, db.ForeignKey('posts.id'), nullable=False, unique=True, index=True)
    issue_id    = db.Column(db.Integer, db.ForeignKey('issues.id'), nullable=False, index=True)
    source      = db.Column(db.String(20), nullable=False, default='owid')
    slug        = db.Column(db.String(200), nullable=False)
    column_name = db.Column(db.String(300), nullable=False)    # the data column in the CSV
    entities    = db.Column(db.Text, nullable=True)            # JSON list of entity keys
    average_key = db.Column(db.String(120), nullable=True)     # as the source supplies it, or none
    # Step 1e: the name of that average as the source writes it (English, e.g.
    # "European Union (27)"); translated through content_i18n like a fact.
    # Step 1l: in a chart of world blocks (no average) the name of the EU line.
    average_name = db.Column(db.String(200), nullable=True)
    # Step 3a (Eurostat): JSON {dimension: chosen value}, the filters of the table; None for OWID.
    filters     = db.Column(db.Text, nullable=True)
    # Step 1t (B8): the round (ChartSelectionRun) that chose this chart on
    # request; None for a chart the AI chose by itself. No foreign key: the
    # rounds of an issue go before its charts when it is purged.
    request_run_id = db.Column(db.Integer, nullable=True)
    year_from   = db.Column(db.Integer, nullable=False)
    year_to     = db.Column(db.Integer, nullable=False)
    created_at  = db.Column(db.DateTime, default=datetime.utcnow)

    # Deleting the Post (ORM) takes its chart and the snapshots along; bulk
    # deletes go through facts.delete_for_posts.
    post = db.relationship('Post', backref=db.backref('chart', uselist=False, cascade='all, delete-orphan'))
    issue = db.relationship('Issue')
    snapshots = db.relationship('ChartSnapshot', back_populates='chart', order_by='ChartSnapshot.version',
                                cascade='all, delete-orphan')

    @property
    def entity_keys(self):
        import json
        return json.loads(self.entities) if self.entities else []

    @entity_keys.setter
    def entity_keys(self, keys):
        import json
        self.entities = json.dumps(list(keys))

    @property
    def current_snapshot(self):
        """The snapshot with the highest version, or None."""
        return self.snapshots[-1] if self.snapshots else None


class ChartSnapshot(db.Model):
    """The snapshot of a chart: all entities of the indicator over the chosen
    period, with definition, unit, citation and licence, as fetched. Frozen
    when the voting phase starts (frozen_at, step 1g); a newer version comes
    next to it at most (version), never in its place."""
    __tablename__ = "chart_snapshots"

    id             = db.Column(db.Integer, primary_key=True)
    chart_id       = db.Column(db.Integer, db.ForeignKey('fact_charts.id'), nullable=False, index=True)
    version        = db.Column(db.Integer, nullable=False, default=1)
    fetched_at     = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    frozen_at      = db.Column(db.DateTime, nullable=True)
    title          = db.Column(db.String(300), nullable=True)
    subtitle       = db.Column(db.Text, nullable=True)
    unit           = db.Column(db.String(120), nullable=True)
    short_unit     = db.Column(db.String(40), nullable=True)
    definition     = db.Column(db.Text, nullable=True)        # descriptionShort of the column
    citation       = db.Column(db.Text, nullable=True)        # chart.citation
    citation_short = db.Column(db.Text, nullable=True)        # citationShort of the column
    source_url     = db.Column(db.String(500), nullable=True)
    license        = db.Column(db.String(120), nullable=True, default='CC BY 4.0')
    # JSON {"years": [...], "series": {key: [value or null per year]}, "names": {key: name}}
    data           = db.Column(db.Text, nullable=True)
    metadata_raw   = db.Column(db.Text, nullable=True)        # the metadata.json as received
    # Step 3c (Eurostat): JSON {name: English text} of the short labels that go
    # through the translation route as the fields "label:<name>": "selection"
    # (the chosen value per dimension) and "flag:<letter>" (a flag's label).
    labels         = db.Column(db.Text, nullable=True)

    chart = db.relationship('FactChart', back_populates='snapshots')

    __table_args__ = (db.UniqueConstraint('chart_id', 'version', name='uq_chart_snapshots_chart_version'),)

    @property
    def values(self):
        import json
        return json.loads(self.data) if self.data else {'years': [], 'series': {}, 'names': {}}

    @property
    def label_texts(self):
        """{name: English text} of the labels column (step 3c); {} without."""
        import json
        try:
            value = json.loads(self.labels) if self.labels else {}
        except ValueError:
            return {}
        return value if isinstance(value, dict) else {}


class ChartSelectionRun(db.Model):
    """Background figures, step 1d: one selection round of the AI for an issue
    (after creating it, or after a new proposal), also when nothing comes of
    it (status 'nothing', the AI's reason in response_text). The prompt and
    the model are kept, like QualityAward.prompt_text."""
    __tablename__ = "chart_selection_runs"

    id            = db.Column(db.Integer, primary_key=True)
    issue_id      = db.Column(db.Integer, db.ForeignKey('issues.id'), nullable=False, index=True)
    proposal_id   = db.Column(db.Integer, db.ForeignKey('issue_proposals.id'), nullable=True)
    trigger       = db.Column(db.String(10), nullable=False, default='issue')     # 'issue', 'proposal' or 'request'
    status        = db.Column(db.String(10), nullable=False, default='pending')   # CHART_RUN_STATUSES
    attempts      = db.Column(db.Integer, nullable=False, default=0)
    model         = db.Column(db.String(60), nullable=True)
    prompt_text   = db.Column(db.Text, nullable=True)
    response_text = db.Column(db.Text, nullable=True)
    error         = db.Column(db.Text, nullable=True)
    created_at    = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    finished_at   = db.Column(db.DateTime, nullable=True)
    # Step 1t (B4): a round on request (trigger 'request'): the question in the
    # requester's own words (translated like a fact, content_i18n), its
    # language, who asked, and with Andere grafiek the chart fact it replaces.
    # result_post_id: the chart fact the round made (for the notification).
    question         = db.Column(db.String(300), nullable=True)
    question_lang    = db.Column(db.String(5), nullable=True)
    requested_by_id  = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    replaces_post_id = db.Column(db.Integer, nullable=True)
    result_post_id   = db.Column(db.Integer, nullable=True)
    # Step 1t (C1): the relevance check per chosen chart, JSON [{key, score, why}].
    relevance        = db.Column(db.Text, nullable=True)

    requested_by = db.relationship('User', foreign_keys=[requested_by_id])


CHART_RUN_STATUSES = ('pending', 'running', 'done', 'nothing', 'failed')


class ChartBlock(db.Model):
    """The memory of the background figures: a removed chart ('slug') and an
    AI link a person undid ('link') do not come back for this issue."""
    __tablename__ = "chart_blocks"

    id           = db.Column(db.Integer, primary_key=True)
    issue_id     = db.Column(db.Integer, db.ForeignKey('issues.id'), nullable=False, index=True)
    kind         = db.Column(db.String(10), nullable=False)    # 'slug' or 'link'
    slug         = db.Column(db.String(200), nullable=True)
    proposal_id  = db.Column(db.Integer, nullable=True)
    fact_post_id = db.Column(db.Integer, nullable=True)
    created_at   = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)


class EurostatCatalog(db.Model):
    """Background figures, step 3a: the main tables of Eurostat (type "table"
    in the table of contents) and, since step 3b, the datasets with yearly
    figures only (type "dataset"), searched locally (app/sources/eurostat.py).
    The tick replaces the whole catalogue once a week (refreshed_at)."""
    __tablename__ = "eurostat_catalog"

    id           = db.Column(db.Integer, primary_key=True)
    code         = db.Column(db.String(40), nullable=False, unique=True)
    title        = db.Column(db.String(500), nullable=False)
    type         = db.Column(db.String(20), nullable=False, default='table')
    last_update  = db.Column(db.Date, nullable=True)
    data_start   = db.Column(db.String(10), nullable=True)      # 2014, 2025-11, 2026-Q2
    data_end     = db.Column(db.String(10), nullable=True)
    refreshed_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)


class OwidRejectedSlug(db.Model):
    """Background figures, step 1i: an OWID chart that fell away for a
    lasting reason (unsupported, forbidden, no_data, stale), for every issue.
    The search leaves it out for REJECT_MEMORY_DAYS (app/background_figures.py);
    after that it is checked again."""
    __tablename__ = "owid_rejected_slugs"

    id         = db.Column(db.Integer, primary_key=True)
    slug       = db.Column(db.String(200), nullable=False, unique=True)
    reason     = db.Column(db.String(20), nullable=False)
    checked_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)


class ParticipantProfile(db.Model):
    """Representativeness 1b (docs/representativiteit.md): the voluntary
    answers of one user (birth year, gender, education). Apart from users, so
    they never come along with a query on the user; no relationship. Only the
    user sees them (profile, About me); the app uses them in one place, the
    frozen totals of step 1d. Codes in app/participants.py."""
    __tablename__ = "participant_profiles"

    id          = db.Column(db.Integer, primary_key=True)
    user_id     = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False, unique=True, index=True)
    birth_year  = db.Column(db.Integer, nullable=True)        # 0 = prefer not to say
    gender      = db.Column(db.String(2), nullable=True)      # f, m, x, na
    education   = db.Column(db.String(8), nullable=True)      # basic, middle, higher, na
    answered_at = db.Column(db.DateTime, nullable=True)
    asked_at    = db.Column(db.DateTime, nullable=True)       # the card after the first vote (1c)
    created_at  = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)


class IssueParticipationStats(db.Model):
    """Representativeness: who voted in an issue, frozen once when the voting
    phase ends (step 1d). Only totals after the thresholds, as codes (never
    labels, never a user id); the display translates them."""
    __tablename__ = "issue_participation_stats"

    id        = db.Column(db.Integer, primary_key=True)
    issue_id  = db.Column(db.Integer, db.ForeignKey('issues.id'), nullable=False, unique=True)
    frozen_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    voters    = db.Column(db.Integer, nullable=False, default=0)
    answered  = db.Column(db.Integer, nullable=False, default=0)
    age_level = db.Column(db.String(8), nullable=True)        # fine, middle, coarse, none
    counts    = db.Column(db.Text, nullable=True)             # JSON, codes only


def never_reuse_ids():
    """SQLite (the tests, the demo database) hands out the id of a deleted
    row again; Postgres never does. A reused id then meets an object the
    session still knows under that id (a crash in the flush), or inherits
    what pointed at the old row. AUTOINCREMENT gives every table with one
    integer primary key the rule of Postgres; other databases ignore it.
    Called in create_app before db.create_all, when every model is known."""
    for table in db.Model.metadata.tables.values():
        pk = list(table.primary_key.columns)
        if len(pk) == 1 and isinstance(pk[0].type, db.Integer) and pk[0].autoincrement in (True, 'auto'):
            table.dialect_kwargs['sqlite_autoincrement'] = True
