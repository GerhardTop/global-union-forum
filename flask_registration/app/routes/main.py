import json
import logging
from datetime import date
from pathlib import Path

from flask import Blueprint, render_template, redirect, url_for, request, session, abort, flash
from flask_babel import format_date, get_locale, gettext, lazy_gettext
from flask_login import current_user, login_required

from app import tenants
from app import db, i18n
from app.forms import RulesAcceptForm
from app.utils import safe_next

main = Blueprint("main", __name__)

_log = logging.getLogger('babel_locale')

# Landenlijst: eenmalig ingeladen bij module-import (statische referentiedata,
# ~183 rijen) i.p.v. per request van schijf te lezen. Multilingual step 6e:
# per land de ISO 3166-code; de naam komt per taal uit Babel (met een paar
# vaste namen in "names" waar de site een eigen naam gebruikt), het niveau en
# uitnodigen zijn codes met een gettext-label, remarks per taal met terugval
# op Engels.
_LANDEN_DATA_PATH = Path(__file__).resolve().parent.parent / "data" / "landenlijst_data.json"
# The level is a fixed vocabulary: the code is also the CSS modifier.
LEVEL_LABELS = {
    "meets": lazy_gettext("Meets standard"),
    "above": lazy_gettext("Above minimum"),
    "below": lazy_gettext("Below minimum"),
    "insufficient": lazy_gettext("Insufficient data"),
}
INVITE_LABELS = {
    "yes": lazy_gettext("Yes"),
    "no": lazy_gettext("No"),
    "na": lazy_gettext("n/a"),
    "separate": lazy_gettext("separate status"),
}
# The scorecard (docs/scorecard.md): climate cooperation (the Paris Agreement)
# and the International Criminal Court, as codes in the data with their state
# on SCORECARD_DATE. Per code: the points (percent import duty), the dot and
# the rank for sorting.
SCORECARD_DATE = date(2026, 12, 31)
CLIMATE_LABELS = {
    # TRANSLATORS: country overview, column Climate: member of the Paris Agreement with a climate plan (NDC) of the current round. Keep it short.
    "current": lazy_gettext("Current plan"),
    # TRANSLATORS: country overview, column Climate: member of the Paris Agreement without a climate plan (NDC) of the current round. Keep it short.
    "outdated": lazy_gettext("No current plan"),
    # TRANSLATORS: country overview, columns Climate and Criminal Court: the country is not a member of the Paris Agreement or of the Court.
    "none": lazy_gettext("Not a member"),
    "na": INVITE_LABELS["na"],
}
ICC_LABELS = {
    # TRANSLATORS: country overview, column Criminal Court: the country is a member of the International Criminal Court.
    "member": lazy_gettext("Member"),
    # TRANSLATORS: country overview, column Criminal Court: the country signed the treaty of the Court but did not ratify it.
    "signed": lazy_gettext("Signed"),
    "none": CLIMATE_LABELS["none"],
    "na": INVITE_LABELS["na"],
}
_CODE_LEVELS = {"current": "meets", "outdated": "above", "member": "meets", "signed": "above",
                "none": "below", "na": "unknown"}
_LEVEL_POINTS = {"meets": 0, "above": 2, "below": 4, "unknown": 0}
_CODE_SORT_RANK = {"unknown": -1, "below": 1, "above": 2, "meets": 3}


# The downloads per language (Excel, PDF), with the English files as the
# fallback for a language without its own.
_LANDEN_DOWNLOADS = (
    ("nl", "downloads/bijlage_a_landenoverzicht_NL.xlsx", "downloads/landenlijst.pdf"),
    ("en", "downloads/appendix_a_country_overview_EN.xlsx", "downloads/country-list.pdf"),
)


def landen_downloads(lang):
    """(xlsx, pdf) static paths for `lang`, else the English ones."""
    table = {code: (xlsx, pdf) for code, xlsx, pdf in _LANDEN_DOWNLOADS}
    return table.get(lang) or table[i18n.source_language()]


def country_name(row, lang):
    """The country's name in `lang`: the site's own name for that language
    (every country has one in nl and en), else Babel's, else the site's
    English name. A politically sensitive territory ("sensitive" in the
    data: PS, HK, TW, XK) never falls back to Babel: it has an own name in
    every enabled language (a test guards that) and otherwise shows the
    site's English name."""
    from babel import Locale, UnknownLocaleError
    names = row.get("names") or {}
    own = names.get(lang)
    if own:
        return own
    if row.get("sensitive"):
        return names["en"]
    try:
        name = Locale.parse(i18n.babel_locale(lang)).territories.get(row["iso"])
    except (UnknownLocaleError, ValueError, TypeError):
        name = None
    return name or names.get("en") or Locale("en").territories.get(row["iso"], row["iso"])


def country_remark(row, lang):
    remarks = row.get("remarks") or {}
    return remarks.get(lang) or remarks.get("en")
# Numerieke rangorde voor het sorteren van de Niveau-kolom (wijziging 3 op de
# landenlijst) — laag naar hoog, analoog aan level_class hierboven.
_LEVEL_SORT_RANK = {"insufficient": 0, "below": 1, "above": 2, "meets": 3}
# Drempelwaarden per index — geverifieerd tegen alle 183 landen, reproduceert
# het niveau exact via AND-logica over beide niveaus. Hier gebruikt voor de
# 3-standen per-index-indicatie: elke index afzonderlijk als 'below' (onder
# Boven-minimum), 'above' (Boven minimum, maar niet Op niveau) of 'meets'
# (Op niveau) geclassificeerd, los van het gecombineerde niveau-oordeel.
_INDEX_THRESHOLDS_ABOVE = {"di": 6.0, "cpi": 40, "hri": 0.70}
_INDEX_THRESHOLDS_MEETS = {"di": 8.0, "cpi": 70, "hri": 0.75}


def _index_level_class(value, key):
    if value is None:
        return "unknown"
    if value >= _INDEX_THRESHOLDS_MEETS[key]:
        return "meets"
    if value >= _INDEX_THRESHOLDS_ABOVE[key]:
        return "above"
    return "below"


def tariff(row):
    """The import duty in percent according to the scorecard: 0, 2 or 4 for
    each of the five criteria, without the surcharge. None when one of the
    three indices is missing; "na" (a country that cannot be a member of the
    Paris Agreement or the Court) counts as 0."""
    if any(row[key] is None for key in _INDEX_THRESHOLDS_ABOVE):
        return None
    levels = [_index_level_class(row[key], key) for key in _INDEX_THRESHOLDS_ABOVE]
    levels += [_CODE_LEVELS[row["climate"]], _CODE_LEVELS[row["icc"]]]
    return sum(_LEVEL_POINTS[level] for level in levels)


def _load_landen_data():
    with open(_LANDEN_DATA_PATH, encoding="utf-8") as f:
        rows = json.load(f)
    for row in rows:
        row["level_class"] = row["niveau"] if row["niveau"] in LEVEL_LABELS else "below"
        row["level_sort"] = _LEVEL_SORT_RANK[row["level_class"]]
        row["di_level"] = _index_level_class(row["di"], "di")
        row["cpi_level"] = _index_level_class(row["cpi"], "cpi")
        row["hri_level"] = _index_level_class(row["hri"], "hri")
        for key in ("climate", "icc"):
            row[key + "_level"] = _CODE_LEVELS[row[key]]
            row[key + "_sort"] = _CODE_SORT_RANK[row[key + "_level"]]
        row["tariff"] = tariff(row)
    return rows


_LANDEN_DATA = _load_landen_data()


@main.route("/lang/<code>")
def set_lang(code):
    if i18n.is_enabled(code):
        session['lang'] = code
        session.permanent = True
        i18n.remember(code)   # the cookie keeps the choice after the session
        if current_user.is_authenticated:
            current_user.auto_translate = True if i18n.auto_translate_default(code) else None
            current_user.lang = code  # keep the stored language preference in sync
            db.session.commit()
    return redirect(request.referrer or url_for('main.index'))


@main.route("/")
def index():
    return render_template(tenants.page("index.html"))


@main.route("/manifest")
@tenants.feature_required('manifest')
def manifest():
    return render_template(tenants.page("manifest.html"), minimum=_INDEX_THRESHOLDS_ABOVE,
                           sufficient=_INDEX_THRESHOLDS_MEETS)


@main.route("/manifest/landen")
@tenants.feature_required('manifest')
def landenlijst():
    lang = i18n.normalize(str(get_locale()))
    countries = [dict(row, name=country_name(row, lang), remark=country_remark(row, lang),
                      level_label=LEVEL_LABELS[row["level_class"]],
                      climate_label=CLIMATE_LABELS[row["climate"]],
                      icc_label=ICC_LABELS[row["icc"]]) for row in _LANDEN_DATA]
    xlsx, pdf = landen_downloads(lang)
    return render_template(tenants.page("landenlijst.html"), countries=countries,
                           scorecard_date=SCORECARD_DATE, not_applicable=INVITE_LABELS["na"],
                           download_xlsx=tenants.asset_path(xlsx), download_pdf=tenants.asset_path(pdf))


@main.route("/about")
def about():
    return render_template(tenants.page("about.html"))


@main.route("/gerhardtop")
@tenants.feature_required('founder')
def initiatiefnemer():
    """The page about the initiator (about-1, 5 December 2026): nothing links
    to it, not in a sitemap or menu; noindex via base.html. /initiatiefnemer
    is gone (404, no redirect)."""
    request.environ['guf.noindex'] = True
    return render_template(tenants.page("initiatiefnemer.html"))


@main.route("/motie_d66")
@tenants.feature_required('motion')
def motie_d66():
    return render_template(tenants.page("motie_d66.html"))


@main.route("/site.webmanifest")
def webmanifest():
    """The web app manifest of the brand: its name and its icons."""
    import json
    from flask import Response
    data = {
        "name": tenants.setting('SITE_NAME'),
        "short_name": tenants.setting('SITE_SHORT_NAME'),
        "icons": [{"src": tenants.asset(f'web-app-manifest-{size}x{size}.png'), "sizes": f"{size}x{size}",
                   "type": "image/png", "purpose": "maskable"} for size in (192, 512)],
        "theme_color": tenants.palette()['accent'],
        "background_color": "#ffffff",
        "display": "standalone",
    }
    return Response(json.dumps(data, indent=2), mimetype='application/manifest+json')


@main.route("/favicon.ico")
def favicon():
    """The favicon of the brand, for browsers that ask the root (302: a brand may get its own later)."""
    return redirect(tenants.asset('favicon.ico'), 302)


@main.route("/robots.txt")
def robots():
    """A brand in preparation refuses every robot; a live brand allows all."""
    from flask import Response
    body = "User-agent: *\nDisallow: /\n" if tenants.in_preparation() else "User-agent: *\nDisallow:\n"
    return Response(body, mimetype='text/plain')


@main.route("/success")
def success():
    name = request.args.get("name", "")
    if not name:
        return redirect(url_for("social.aanmelden"))
    return render_template("success.html", name=name)


# The date of the last change in substance to the privacy statement. Update it
# with every such change (CLAUDE.md, Vertalingen); the page shows it in the
# reader's language.
PRIVACY_UPDATED = date(2026, 12, 31)   # the copy of a contribution the AI hid as spam (90 days)
# Representativeness 1e: the date of the text about the voluntary questions,
# which only shows with PARTICIPANT_PROFILE on. Then the page shows the later
# of the two dates; with the switch off nothing changes.
PARTICIPANT_PRIVACY_UPDATED = date(2026, 11, 27)
# Events step 1g (K14): the date of the sentence about the explanation with a
# request to organise events, which only shows with EVENTS on; likewise the
# page then shows the latest date.
EVENTS_PRIVACY_UPDATED = date(2026, 12, 9)   # step 1r: after the event public or not (1q2: the organiser sees who reported)


@main.route("/privacy")
def privacy():
    from app import events, participants
    shown = participants.enabled()
    own = tenants.setting('PRIVACY_UPDATED')   # step 4 (E): the brand's own pieces
    dates = [PRIVACY_UPDATED] + ([PARTICIPANT_PRIVACY_UPDATED] if shown else []) + \
        ([EVENTS_PRIVACY_UPDATED] if events.enabled() else []) + ([own] if own else [])
    from app import user_country
    return render_template(tenants.page("privacy.html"), privacy_updated=format_date(max(dates), format='long'),
                           participant_profile=shown, country_text=user_country.privacy_text(shown))


@main.route("/faq")
def faq():
    from app import events, faq as faq_content, participants
    return render_template("faq.html", themes=faq_content.themes(participants=participants.enabled(),
                                                                 events=events.enabled()),
                           anchors=faq_content.anchors(events=events.enabled()))


@main.route("/spelregels")
def spelregels():
    """Publieke, tweetalige pagina met de spelregels: de gedragsregels (waarmee
    je akkoord gaat) en de kwaliteitsrichtlijnen (informatie). Ingelogd
    zonder akkoord: hier staat ook de akkoordknop (zie spelregels_accepteren)."""
    return render_template("spelregels.html", form=RulesAcceptForm(),
                           next=safe_next(request.args.get("next"), ""))


@main.route("/ai")
def ai():
    """How AI helps: what the AI does, what people decide, and the prompts
    themselves, straight from the code (app/ai_prompts.py). For every brand."""
    from app import ai_prompts
    return render_template("ai.html", tasks=ai_prompts.page(), show_area=ai_prompts.shows_area(),
                           show_figures=ai_prompts.shows_figures())


@main.route("/spelregels/accepteren", methods=["POST"])
@login_required
def spelregels_accepteren():
    """Vangnet voor wie zich registreerde zonder akkoord (of via een pad
    zonder vinkje): akkoord geven maakt de gebruiker Contributor."""
    if not RulesAcceptForm().validate_on_submit():
        abort(400)
    current_user.accept_rules()
    db.session.commit()
    flash(
        gettext('Thank you. You can now join the conversation.'),
        "success"
    )
    return redirect(safe_next(request.form.get("next"), url_for("forum.forum")))
