"""What follows the fixed instruction of every translation
(quality.translation_rule): the form of address of the target language and the
core terms in the words of the brand; and the room for the answer. A fake
client; no network."""
from types import SimpleNamespace

import pytest

import config
from app import ai_prompts, i18n, quality, tenants

KINDS = quality.TRANSLATE_KINDS


class Fake:
    def __init__(self, text='Hallo', stop='end_turn'):
        self.text, self.stop, self.calls, self.messages = text, stop, [], self

    def create(self, **kw):
        self.calls.append(kw)
        return SimpleNamespace(stop_reason=self.stop, content=[SimpleNamespace(type='text', text=self.text)])


def _call(lang, kind):
    client = Fake()
    quality.translate_text('Hoi', lang, client=client, kind=kind)
    return client.calls[0]


def test_every_enabled_language_has_a_choice_for_the_form_of_address():
    codes = [code for code, _sentence in quality._TRANSLATE_ADDRESS]
    assert len(codes) == len(set(codes))
    missing = set(config.ENABLED_LANGUAGES) - set(codes)
    assert not missing, f'Add the form of address to quality._TRANSLATE_ADDRESS (see its glossary): {missing}'
    # Only English has none.
    assert [code for code, sentence in quality._TRANSLATE_ADDRESS if not sentence] == ['en']


@pytest.mark.parametrize('kind', KINDS)
@pytest.mark.parametrize('slug, own, other', [('gu', 'Vorschlag', 'Empfehlung'), ('wp', 'Empfehlung', 'Vorschlag')])
def test_each_brand_sends_its_own_german_word_for_a_proposal(app, wikipolitics, slug, own, other, kind):
    with tenants.activate(slug):
        system = _call('de', kind)['system']
        fixed = ai_prompts.fill(quality._TRANSLATE_SYSTEM[kind], language='German')
        assert system == f'{fixed}\n\n{quality.translation_rule("de")}'
    assert f'"{own}"' in system and other.lower() not in system.lower()
    assert '"du"' in system


def test_the_words_come_from_the_catalogue_in_every_language(app, wikipolitics):
    for slug in ('gu', 'wp'):
        with tenants.activate(slug):
            for code in i18n.enabled_codes():
                rule, terms = quality.translation_rule(code), i18n.core_terms(code)
                assert len(terms) == 5 and '{' not in rule and '}' not in rule, (slug, code)
                assert all(f'- "{word}": ' in rule for word in terms.values()), (slug, code)
                assert (dict(quality._TRANSLATE_ADDRESS)[code] or 'This platform') in rule
    with tenants.activate('gu'):
        assert i18n.core_terms('de') == {
            'issue': 'Fragestellung', 'proposal': 'Vorschlag', 'summary': 'Zusammenfassender Vorschlag',
            'statement': 'These', 'contribution': 'Beitrag'}


def test_the_room_for_the_answer(app):
    assert _call('de', 'text')['max_tokens'] == 8192
    assert _call('de', 'short')['max_tokens'] == 200


@pytest.mark.parametrize('kind', KINDS)
def test_a_cut_off_answer_is_still_refused(app, kind):
    with pytest.raises(quality.TranslationRejected, match='cut off'):
        quality.translate_text('Hoi', 'de', client=Fake('Hal', stop='max_tokens'), kind=kind)
