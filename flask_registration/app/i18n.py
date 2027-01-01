"""The language register helpers: the one place that answers which languages
the platform offers. Everything (locale selection, the language switcher,
registration, mails) asks these functions instead of keeping its own list.

The register itself lives in config.py (LANGUAGES, ENABLED_LANGUAGES,
DEFAULT_LANGUAGE, SOURCE_LANGUAGE). The values are read on every call, so a
test can switch a language on by patching config.ENABLED_LANGUAGES.
"""
import config
from app import tenants


def _register():
    return {entry["code"]: entry for entry in config.LANGUAGES}


def default_language():
    return config.DEFAULT_LANGUAGE


def source_language():
    return config.SOURCE_LANGUAGE


def visitor_fallback_language():
    """The language for a visitor whose browser asks for no enabled language."""
    return config.VISITOR_FALLBACK_LANGUAGE


# The language choice, remembered beyond the session (functional cookie,
# privacy page): set by /lang/<code> and at log in, read by get_locale.
LANG_COOKIE = 'lang'
LANG_COOKIE_MAX_AGE = 365 * 24 * 3600  # one year


def current():
    """The language of this request, as gettext picks it (app get_locale:
    session, cookie, browser, visitor fallback). Use it wherever a request
    needs the reader's language (the source language of new content, the
    language to keep across session.clear())."""
    from flask_babel import get_locale
    return normalize(str(get_locale() or ''))


def remember(code):
    """Set the language cookie to `code` on this response (app after_request)."""
    from flask import g
    if is_enabled(code):
        g._remember_lang = code


def enabled_codes():
    """The codes of the enabled languages, in register order of ENABLED_LANGUAGES."""
    return list(tenants.setting('ENABLED_LANGUAGES', default=config.ENABLED_LANGUAGES))


def enabled_languages():
    """The enabled languages as dicts with code, name and dir (for templates)."""
    return [{"code": code, "name": language_name(code), "dir": text_direction(code)}
            for code in enabled_codes()]


def is_enabled(code):
    return code in tenants.setting('ENABLED_LANGUAGES', default=config.ENABLED_LANGUAGES)


def language_name(code):
    """The language's name in its own language; the code when it is unknown."""
    entry = _register().get(code)
    return entry["name"] if entry else code


def english_name(code):
    """The language's English name, for AI prompts ("Translate ... to German")."""
    entry = _register().get(code)
    if entry is None:
        raise ValueError(f'unknown language code: {code!r}')
    return entry["english"]


def language_name_in(code, in_lang):
    """The name of language `code` in language `in_lang` ("Engels" for en in
    nl), from Babel's locale data; the code in capitals when unknown."""
    from babel import Locale, UnknownLocaleError
    try:
        return Locale.parse(babel_locale(in_lang)).languages.get(code) or str(code).upper()
    except (UnknownLocaleError, ValueError, TypeError):
        return str(code).upper()


def is_reviewed(code):
    """True when a native speaker reviewed the translation; False for a
    machine translation (and for an unknown code)."""
    entry = _register().get(code)
    return bool(entry and entry.get("reviewed"))


def text_direction(code):
    """'ltr' or 'rtl'; left to right for an unknown code."""
    entry = _register().get(code)
    return entry["dir"] if entry else "ltr"


def collation(code):
    """The order of the letters of a language where it differs from the plain alphabet
    with the accents left out ("collation" in the register, Polish); '' for the others."""
    entry = _register().get(code)
    return (entry or {}).get('collation', '')


def normalize(code):
    """An enabled language code: the given one, or else the default language.
    A format locale such as en_GB (format_locale) gives its language, en."""
    code = str(code) if code else None
    if code and not is_enabled(code):
        code = code.replace('-', '_').split('_')[0]
    return code if is_enabled(code) else default_language()


def babel_locale(code):
    """The locale for Babel's names of countries and languages and its list
    patterns in language `code`: its "format" in the register (pt: pt_PT, so
    "Polónia" and not the Brazilian "Polônia"), else the code itself. Unlike
    format_locale, a language that is not enabled keeps its own code."""
    entry = _register().get(str(code)) or {}
    return entry.get('format', str(code))


def format_locale(code):
    """Step 1o8 (B): the locale Babel formats dates, times and numbers with for
    a language: its "format" in the register (en: en_GB, the British form
    "Friday 15 January"), else the code itself. The one place: get_locale in
    app/__init__.py gives it to Babel, and force() for a mail or a
    notification in the language of its reader."""
    code = normalize(code)
    entry = _register().get(code) or {}
    return entry.get('format', code)


# ── Dates in the order of the language (30 December 2026) ─────────────────
# The code formats dates with fixed patterns in the order day, month, year
# ('d MMM y', 'd MMMM y HH:mm', 'EEEE d MMMM y, HH:mm'). A language with
# "own_date_order" in the register (ja, ko) gets the same fields in its own
# order and words instead, from the CLDR skeletons of Babel (ja: 2026年12月8日,
# ko: 2026년 12월 8일). Every other language keeps the pattern as it is.
_DATE_FIELD = __import__('re').compile(r'E+|y+|M+|L+|d+')
_SKELETON_ORDER = 'yMEd'


def date_pattern(pattern, locale=None):
    """The pattern to format a date with in `locale` (default: that of the
    request or of force()). The names short, medium, long and full, a pattern
    without day, month or year ('HH:mm', 'EEEE') and every language without
    "own_date_order" keep `pattern`."""
    if pattern in ('short', 'medium', 'long', 'full'):
        return pattern
    from babel import Locale
    from babel.dates import match_skeleton
    if locale is None:
        from flask_babel import get_locale
        locale = get_locale()
    if not locale:
        return pattern
    locale = Locale.parse(locale)
    if not (_register().get(locale.language) or {}).get('own_date_order'):
        return pattern
    hour = min((i for i in (pattern.find('H'), pattern.find('h')) if i >= 0), default=len(pattern))
    fields = _DATE_FIELD.findall(pattern[:hour])
    if not any(field[0] in 'yMLd' for field in fields):
        return pattern
    skeleton = ''.join(sorted((('M' * len(f)) if f[0] == 'L' else f for f in fields),
                              key=lambda f: _SKELETON_ORDER.index(f[0])))
    key = match_skeleton(skeleton, locale.datetime_skeletons)
    if key is None:
        return pattern
    date = locale.datetime_skeletons[key].pattern
    time = pattern[hour:].strip()
    return f'{date} {time}' if time else date


def format_date(value, pattern='medium', **kwargs):
    """flask_babel.format_date with the pattern in the order of the language (date_pattern)."""
    import flask_babel
    return flask_babel.format_date(value, date_pattern(pattern), **kwargs)


def format_datetime(value, pattern='medium', **kwargs):
    """flask_babel.format_datetime with the pattern in the order of the language (date_pattern)."""
    import flask_babel
    return flask_babel.format_datetime(value, date_pattern(pattern), **kwargs)


# Step 1o8 (C): the vowels before which French writes "d'" instead of "de" (an h does not count).
_FR_VOWELS = 'aeiouéèêàâîôû'


def fr_of(name, lang=None):
    """Step 1o8 (C): a name (a city, an event, an issue, a person) after
    "of": in French with "de" before it, or "d'" before a vowel ("d'Amsterdam",
    "de Paris"); in every other language the name itself. Use it for every
    sentence whose French translation has "de" right before the name: the
    French catalog leaves that "de" out there (the placeholder brings it)."""
    from markupsafe import Markup
    if name is None:
        name = ''
    if (lang or current()) != 'fr':
        return name
    plain = name.striptags() if isinstance(name, Markup) else str(name)
    prefix = "d'" if plain[:1].lower() in _FR_VOWELS and plain[:1] else 'de '
    return Markup(prefix) + name if isinstance(name, Markup) else prefix + plain


def force(code):
    """force_locale for a reader's language, with its format locale."""
    from flask_babel import force_locale
    return force_locale(format_locale(code))


def auto_translate_default(code):
    """Automatic translation is on by default for readers whose language is not
    the default language (they read the mostly Dutch conversation translated)."""
    return normalize(code) != default_language()


def quoted(text):
    """Step 1o5 (T11): a name or title in the quotes of the current language:
    ‘ ’ in nl and en, ‚ ‘ in de, « » in es, « » with no-break spaces in fr.
    Keeps markup safe: quoting a Markup link gives Markup."""
    from flask_babel import pgettext
    from markupsafe import Markup, escape
    # TRANSLATORS: the quotes around a name or a title in running text (a phase, an issue, an event). Use the usual quotes of your language; keep %(text)s.
    before, _sep, after = pgettext('quotes', '‘%(text)s’', text='\x00').partition('\x00')
    if isinstance(text, Markup):
        return Markup(escape(before)) + text + Markup(escape(after))
    return f'{before}{text}{after}'


def quoted_list(texts, limit=3):
    """Names or titles in quotes (quoted), as one list in the current language:
    "‘A’, ‘B’ en ‘C’" (Babel joins them with the word of the language); more
    than `limit`: the first `limit` and how many more ("‘A’, ‘B’, ‘C’ en nog 2")."""
    from babel import Locale
    from babel.lists import format_list
    from flask_babel import ngettext
    names = [quoted(t) for t in texts]
    lang = current() or 'en'
    if len(names) <= limit:
        return format_list(names, locale=babel_locale(lang)) if names else ''
    rest = len(names) - limit
    # The first ones with the separator of the language (", " and in Japanese "、").
    middle = Locale.parse(babel_locale(lang)).list_patterns['standard']['middle']
    first = names[0]
    for name in names[1:limit]:
        first = middle.format(first, name)
    # TRANSLATORS: a list of quoted titles that goes on: %(names)s are the first three, separated by commas, %(num)d how many more.
    return ngettext('%(names)s and %(num)d more', '%(names)s and %(num)d more', rest, names=first)


# ── A catalogue of its own per brand (step 3b) ─────────────────────────────
# A brand can have, per language, a small catalogue with only the texts that
# differ: app/brands/<slug>/translations/<lang>/LC_MESSAGES/messages.mo. The
# app reads the brand's first, then the shared one. Flask-Babel keeps the
# translations of a language in memory (Domain.cache, by locale): the key
# here also holds the brand, so one brand never gets the words of the other.
BRAND_CATALOGUES = 'brands'   # app/brands/<slug>/translations/


def brand_catalogue_dir(slug, app=None):
    import os
    from flask import current_app
    return os.path.join((app or current_app).root_path, BRAND_CATALOGUES, slug, 'translations')


def _brand_domain_class():
    from babel import support
    from flask_babel import Domain, _get_current_context, get_locale

    class BrandDomain(Domain):
        """The messages domain, with the catalogue of the brand on top of the shared one."""

        def get_translations(self):
            if _get_current_context() is None:
                return support.NullTranslations()
            locale = get_locale()
            slug = tenants.current().slug
            key = (slug, str(locale), self.domain[0])
            try:
                return self.cache[key]
            except KeyError:
                pass
            shared = super().get_translations()
            import os
            folder = brand_catalogue_dir(slug)
            if not os.path.isdir(folder):
                self.cache[key] = shared
                return shared
            own = support.Translations.load(folder, [locale], self.domain[0])
            merged = support.Translations()
            merged.merge(shared)
            merged.merge(own)
            merged.plural = shared.plural if hasattr(shared, 'plural') else merged.plural
            self.cache[key] = merged
            return merged

    return BrandDomain


def install_brand_catalogues(babel, app):
    """Make Flask-Babel use the brand-aware domain (create_app, after init_app)."""
    babel.domain_instance = _brand_domain_class()(domain=app.extensions['babel'].default_domain)


def prompt_words():
    """The words of the brand in the source language (English), for the prompts
    whose outcome a participant reads (tenants.named): from its catalogue."""
    from flask_babel import gettext, npgettext
    with force(source_language()):
        one = str(npgettext('delete count', 'proposal', 'proposals', 1))
        many = str(npgettext('delete count', 'proposal', 'proposals', 2))
        discussion = str(gettext('Discussion')).lower()
    return {'{proposals}': many, '{proposal}': one, '{Proposals}': many[:1].upper() + many[1:],
            '{Proposal}': one[:1].upper() + one[1:], '{discussion}': discussion}


def core_terms(code):
    """The words of the brand in language `code` for the core terms of the
    platform, for the translation prompts (quality.translation_rule): the
    labels in its catalogue, with the capital of a label."""
    from flask_babel import gettext
    with force(code):
        return {'issue': str(gettext('Issue')), 'proposal': str(gettext('Proposal')),
                'summary': str(gettext('Summary proposal')), 'statement': str(gettext('Statement')),
                'contribution': str(gettext('Contribution'))}
