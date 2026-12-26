"""Step 3b, part A: a catalogue of its own per brand.

A brand can have, per language, a small catalogue with only the texts that
differ (app/brands/<slug>/translations/). The app reads the brand's first,
then the shared one: for gettext, ngettext, pgettext, lazy_gettext and the
templates, inside and outside a request. Flask-Babel keeps the translations
of a language in memory; without the brand in that key one brand would get
the words of the other."""
from flask import current_app, g
from flask_babel import gettext, lazy_gettext, ngettext, npgettext, pgettext

from app import i18n, tenants


def _fresh():
    for key in list(vars(g)):
        g.pop(key, None)


def _words(lang):
    with i18n.force(lang):
        return (gettext('Proposals'), ngettext('%(num)d proposal', '%(num)d proposals', 2),
                npgettext('delete count', 'proposal', 'proposals', 1), str(lazy_gettext('Proposals')),
                pgettext('notification subject', 'an issue'),
                current_app.jinja_env.from_string("{{ _('Proposals') }} {{ ngettext('%(num)d proposal', "
                                                  "'%(num)d proposals', 3) }}").render())


GU_NL = ('Voorstellen', '2 voorstellen', 'voorstel', 'Voorstellen')
WP_NL = ('Aanbevelingen', '2 aanbevelingen', 'aanbeveling', 'Aanbevelingen')
GU_EN = ('Proposals', '2 proposals', 'proposal', 'Proposals')
WP_EN = ('Recommendations', '2 recommendations', 'recommendation', 'Recommendations')


def test_brands_alternate_outside_a_request(app, wikipolitics):
    """Outside a request (a thread, a command): gu and wp in turn, in the same language."""
    for _ in range(3):
        for slug, nl, en in (('gu', GU_NL, GU_EN), ('wp', WP_NL, WP_EN)):
            with app.app_context(), tenants.activate(slug):
                _fresh()
                words = _words('nl')
                assert words[:4] == nl, slug
                assert words[5] == f'{nl[0]} 3 {nl[1].split()[1]}', slug
                assert _words('en')[:4] == en, slug


def test_brands_alternate_inside_a_request(app, wikipolitics):
    for _ in range(3):
        for host, slug, nl in (('localhost', 'gu', GU_NL), ('wikipolitics.nl', 'wp', WP_NL)):
            with app.test_request_context('/', base_url=f'http://{host}', environ_overrides={tenants.ENVIRON_KEY: slug}):
                _fresh()
                assert _words('nl')[:4] == nl, host


def test_a_text_the_brand_does_not_change_is_the_shared_one(app, wikipolitics):
    """The context (pgettext) and every other text fall back to the shared catalogue."""
    with app.app_context(), tenants.activate('wp'):
        _fresh()
        assert _words('nl')[4] == 'een vraagstuk'
        with i18n.force('nl'):
            assert gettext('Voting') == 'Stemmen'
