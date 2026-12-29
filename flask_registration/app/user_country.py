"""The country where you live, as a setting of the brand (29 December 2026).

Two settings (app/setting_rules.py, kind 'privacy'):
- COUNTRY_REQUIRED: whether a new account must give its country (sign-up by
  email and by Google), without "Prefer not to say";
- COUNTRY_VISIBILITY: 'never', 'choice_on' (you choose, ticked at sign-up),
  'choice_off' (you choose, not ticked) or 'always' (a new account has no
  choice).

The field is users.country, the country where you live (not a nationality).
Where a brand asks it as part of the account (required, or shown), it is no
longer one of the voluntary questions after the first vote
(app/participants.py): those then leave it alone.

No retroactive effect: a brand that becomes more visible later does not show
the country of existing accounts. show_country stays as the account had it
(False for every account from before this step); only a new account gets the
default of the brand. An account made under 'always' has country_always and
no choice; an older account keeps its checkbox in the profile.

Under COUNTRY_REQUIRED every real account confirms its country once:
country_confirmed_at empty sends a signed-in member to the short step
/kies-land (auth.kies_land, the before_request hook in app/__init__.py),
with the country already filled in when it has one; then on to where they
were going. Demo accounts (app/brand_demo.py) skip it.

Where a name of a participant is shown (contributions, replies, facts,
recommendations, the maker of an issue) the country follows as "name · NL"
when it may be shown (tag; the macro country_tag in templates/_country.html):
the ISO code, with the full name in the language of the reader as title and
for screen readers. Totals per country (the representativeness block) are
never per person.
"""
from datetime import datetime

from app import tenants

PREFER_NOT = 'na'


def required():
    return bool(tenants.setting('COUNTRY_REQUIRED'))


def visibility():
    return tenants.setting('COUNTRY_VISIBILITY')


def in_account():
    """Whether the brand asks the country as part of the account (at sign-up and
    in the profile), instead of among the voluntary questions."""
    return required() or visibility() != 'never'


def offers_choice(user=None):
    """Whether the checkbox "Show my country next to my name" is there: under a
    choice; under 'always' only for an account from before (not country_always)."""
    seen = visibility()
    if seen in ('choice_on', 'choice_off'):
        return True
    if seen == 'always':
        return user is not None and getattr(user, 'id', None) is not None and not user.country_always
    return False


def default_show():
    """Whether a new account shows its country (the box ticked at sign-up)."""
    return visibility() in ('choice_on', 'always')


def is_real(user):
    from app.brand_demo import is_demo_account
    return (user is not None and getattr(user, 'is_authenticated', False)
            and not getattr(user, 'is_deleted', False) and not is_demo_account(user))


def needs_step(user):
    """Whether the one-time step "Which country do you live in?" is due for `user`."""
    return required() and is_real(user) and user.country_confirmed_at is None


def shown(user):
    return (user is not None and visibility() != 'never' and bool(getattr(user, 'show_country', False))
            and bool(getattr(user, 'country', None)) and not getattr(user, 'is_deleted', False))


def tag(user, lang=None):
    """(code, name in the reader's language) when the country of `user` may be
    shown next to the name, else None."""
    if not shown(user):
        return None
    from app import i18n
    from app.sources import countries
    return user.country, countries.display_name(user.country, lang or i18n.current())


# ── The field: at sign-up, choosing a username after Google, the one-time step, the profile ──

def parse(form, user=None):
    """(country, show, error) from a submitted form. country is an ISO code or
    None; show is True/False, or None when the form has no choice (then the
    caller keeps or sets the value of the brand); error is 'country' when a
    required country is missing. A value outside the list: ValueError."""
    from app.sources import countries
    raw = (form.get('country') or '').strip().upper()
    if raw == PREFER_NOT.upper():
        raw = ''
    if raw and raw not in countries.all_codes():
        raise ValueError(raw)
    country = raw or None
    error = 'country' if required() and not country else None
    show = (form.get('show_country') == '1') if offers_choice(user) else None
    return country, show, error


def apply_new(user, country, show, now=None):
    """The country of a new account (sign-up by email, or by Google on the page
    where you choose your username)."""
    user.country = country
    if visibility() == 'always':
        user.show_country, user.country_always = True, True
    elif visibility() == 'never':
        user.show_country = False
    else:
        user.show_country = default_show() if show is None else bool(show)
    if required():
        user.country_confirmed_at = now or datetime.utcnow()


def apply_existing(user, country, show, now=None):
    """The country of an existing account (the one-time step and the profile).
    show None: the account keeps what it had."""
    user.country = country
    if show is not None:
        user.show_country = bool(show)
    if required():
        user.country_confirmed_at = now or datetime.utcnow()


def field_context(user=None, country=None, show=None, error=None, lang=None):
    """What templates/_country_field.html needs, or None when the brand does not
    ask the country in the account."""
    if not in_account():
        return None
    from app import i18n, participants
    if show is None:
        show = user.show_country if user is not None and getattr(user, 'id', None) else default_show()
    return {
        'required': required(),
        'choice': offers_choice(user),
        'country': country if country is not None else getattr(user, 'country', None),
        'show': bool(show),
        'error': error,
        'countries': participants.country_choices(lang or i18n.current()),
        'prefer_not': PREFER_NOT,
    }


# ── The privacy statement ───────────────────────────────────────────────────

def privacy_text(participants_on=False):
    """The paragraph of the privacy statement about the country, fixed per
    combination of the two settings (in every language); None where the
    country is one of the voluntary questions (COUNTRY_REQUIRED off and
    'never': their own paragraph says it)."""
    from flask_babel import gettext
    if not in_account():
        return None
    seen = visibility()
    if required():
        # TRANSLATORS: privacy, the paragraph about the country (29 December 2026): the start when the country is required. "you live in": the country where you live, not your nationality.
        parts = [gettext('We ask which country you live in. That is required.')]
    else:
        # TRANSLATORS: privacy, the paragraph about the country: the start when the country is voluntary.
        parts = [gettext('We ask which country you live in. That is voluntary.')]
    if seen == 'never':
        # TRANSLATORS: privacy, the paragraph about the country: nobody else sees it.
        parts.append(gettext('Nobody else sees it.'))
    elif seen == 'choice_on':
        # TRANSLATORS: privacy, the paragraph about the country: shown next to your name unless you switch it off.
        parts.append(gettext('Others see it next to your name, unless you switch that off in your profile.'))
    elif seen == 'choice_off':
        # TRANSLATORS: privacy, the paragraph about the country: only shown if you switch it on.
        parts.append(gettext('Others only see it next to your name if you switch that on in your profile.'))
    elif required():
        # TRANSLATORS: privacy, the paragraph about the country: always shown next to your name.
        parts.append(gettext('Others see it next to your name.'))
    else:
        # TRANSLATORS: privacy, the paragraph about the country: always shown, if you give it.
        parts.append(gettext('If you fill it in, others see it next to your name.'))
    if participants_on:
        # TRANSLATORS: privacy, the paragraph about the country: the totals per country with the result of a vote (only totals, never per person).
        parts.append(gettext('We also use it for the totals per country with the result of a vote.'))
    # TRANSLATORS: privacy, the paragraph about the country: the last sentence.
    parts.append(gettext('You can always change your country in your profile.'))
    return ' '.join(parts)
