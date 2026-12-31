"""
The content of the FAQ page (/faq): editorial text in the translation
catalog (multilingual phase 0, step 3). One list of themes, each with
(question, answer); the msgids are the English text, the translations live
in app/translations. Every msgid has a translator comment (faq, thema N /
vraag N.M / antwoord N.M) so the catalog stays readable.

Brand names stay untranslated. The first two themes are those of gu (its
FAQ_THEMES setting): a brand without them gets the shared themes only. The answer with a link has an %(url)s placeholder and is
rendered as Markup; the rest is plain text that the template escapes.

Extract with: pybabel extract -F babel.cfg -k lazy_gettext -c TRANSLATORS: -o messages.pot app
"""
from flask_babel import lazy_gettext
from markupsafe import Markup, escape

# TRANSLATORS: faq, antwoord met een link naar de privacy-pagina
_PRIVACY = lazy_gettext('As little as possible. Your username, your email address for recovery and what you post '
                        'yourself. Extra profile details only if you fill them in yourself. The details are on the <a '
                        'href="%(url)s">privacy page</a>.')

# Representativeness 1e: only with PARTICIPANT_PROFILE on (themes(participants=True)).
# TRANSLATORS: faq, vraag 4.3b (the voluntary questions about age, gender, education and country after the first vote)
_PARTICIPANTS_Q = lazy_gettext('Why do you ask about my age and education after my first vote?')
# TRANSLATORS: faq, antwoord 4.3b, met een link naar de privacy-pagina
_PARTICIPANTS = lazy_gettext('So that we can show with the result how diverse the group of voters is. It is voluntary '
                             'and your vote counts either way. We only show totals of groups of at least 10 people, '
                             'never who voted what. There is more on the <a href="%(url)s">privacy page</a>.')

# The steps of the status ladder; the thresholds are placeholders, filled in
# from status.get_thresholds() (the admin sets them), never fixed in the text.
# TRANSLATORS: faq, antwoord 3.5. The statuses Reader, Contributor, Voter, Moderator and Senior in lower case; %(voter_min)s, %(moderator_min)s, %(moderator_min_topics)s and %(senior_min)s are numbers.
_VOTING_RIGHT = lazy_gettext('By contributing quality. Everyone starts as a reader. After your first quality '
                             'contribution you are a contributor. With %(voter_min)s quality contributions you become '
                             'a voter, and then you may vote. With more than %(moderator_min)s quality contributions in '
                             'at least %(moderator_min_topics)s topics you become a moderator. With more than '
                             '%(senior_min)s you become a senior. That way, what you bring in counts, not just having '
                             'an account.')

# Events step 1f (K8): one sentence each, added to two answers with EVENTS
# on, so the existing translations of those answers stay as they are.
# TRANSLATORS: faq, added to answer 3.5 (how to earn the right to vote) when events are on.
_EVENT_VOTE_RIGHT = lazy_gettext('At an event the organiser can give every participant the right to vote on the '
                                 'issues of that event.')
# TRANSLATORS: faq, added to answer 3.7 (double voting and fake accounts) when events are on; "Everyone may vote" is the setting of an event.
_EVENT_DOUBLE_VOTING = lazy_gettext('At an event with Everyone may vote a new account can vote too; such an event is '
                                    'only visible to those who have the link.')
# Events step 1g (K15): how to organise an event, only with EVENTS on. The
# answer links to the page Events (%(url)s).
# TRANSLATORS: faq, question added to theme 3 when events are on.
_EVENT_ORGANISE_Q = lazy_gettext('How do I organise an event?')
# TRANSLATORS: faq, answer to "How do I organise an event?"; "Events" is the name of the page the link opens. Keep the <a> tag.
# Step 1o3: no request any more; a moderator gives the right.
_EVENT_ORGANISE = lazy_gettext('You need permission from a moderator for this. With it, you make an event on the '
                               'page <a href="%(url)s">Events</a>.')
# 30 December 2026: added to the answers about the quality mark and about the ground rules.
# TRANSLATORS: faq, added to two answers; the link opens the page How AI helps. Keep the <a> tag.
_AI_MORE = lazy_gettext('Read also <a href="%(url)s">how AI helps</a>.')
# TRANSLATORS: faq, antwoord 3.4
_QUALITY_MARK = lazy_gettext('A medal that is given automatically to a contribution that moves the discussion forward. '
                             'That can be a new argument or support with a source. No quality mark is not a '
                             'punishment. Style and language skills do not count.')
# TRANSLATORS: faq, antwoord 3.6
_RULES = lazy_gettext('There are conduct rules: stay respectful, stay on topic and one account per person. These are '
                      'enforced. There are also quality guidelines, such as well-founded and concrete. These are '
                      'rewarded and not enforced. When a rule is clearly broken, a contribution moves to a public '
                      'background page with an explanation. You can object to that there. Nothing is removed for good. '
                      'Only pure spam and gross abuse are hidden completely.')
_DOUBLE_VOTING = lazy_gettext('It cannot be prevented completely. A new account starts at zero and has to earn the '
                              'right to vote first, with quality contributions. One account per person is a rule, and '
                              'moderation steps in when there is abuse. This makes mass fake voting a lot of work for '
                              'little gain.')

# The age answer names the platform (%(site)s).
# TRANSLATORS: faq, vraag 4.5b en antwoord 4.5b (artboard 20: the checkbox "I am 16 or older" at sign-up); %(site)s is the name of the platform.
_AGE = lazy_gettext('In the Netherlands and much of Europe you can give consent for the use of your personal data '
                    'yourself from the age of 16. If you are younger, you need permission from a parent. That is '
                    'why %(site)s is open from 16.')

# The themes of one brand: (key in FAQ_THEMES, theme). The rest is shared.
# A brand's own themes come first on its page; their texts may name the
# platform (%(site)s) and its address (%(mail)s).
BRAND_THEMES = {}

# The photos on the page About of Wikipolitics, with their makers and licences (30 December 2026).
# TRANSLATORS: faq of Wikipolitics; a list of the photos comes after this.
_PHOTOS = lazy_gettext('The photos on the page About come from Wikimedia Commons and are free to use. We cropped them and '
                       'made the background white.')
_COMMONS = 'https://commons.wikimedia.org/wiki/File:'
_CC_BY = ('CC BY 2.0', 'https://creativecommons.org/licenses/by/2.0/')
_CC0 = ('CC0', None)
_PHOTO_LIST = (
    # TRANSLATORS: faq of Wikipolitics: a photo in the list, before its maker.
    (lazy_gettext('Woman in the kitchen'), 'Shixart1985', _CC_BY,
     'Woman_working_on_a_laptop_in_a_modern_kitchen,_focusing_on_tasks.jpg'),
    # TRANSLATORS: faq of Wikipolitics: a photo in the list (a student), before its maker.
    (lazy_gettext('Student'), 'waketechcc', _CC0, 'WTC02396_(53115976635).jpg'),
    # TRANSLATORS: faq of Wikipolitics: a photo in the list, before its maker.
    (lazy_gettext('Woman on the sofa'), 'Christina Morillo', _CC0, 'Pexels-christina-morillo-1181498.jpg'),
    # TRANSLATORS: faq of Wikipolitics: a photo in the list, before its maker.
    (lazy_gettext('Woman with a pencil'), 'Jan Vašek', _CC0, 'Laptop_and_girl_biting_pencil-pixabay.jpg'),
)


class _WithList(str):
    """An answer with a list under it (faq.html)."""
    items_list = ()


def _photos():
    answer, rows = _WithList(_PHOTOS), []
    for name, maker, (licence, url), file in _PHOTO_LIST:
        shown = Markup('<a href="{}" rel="noopener">{}</a>').format(url, licence) if url else licence
        rows.append(Markup('<a href="{}" rel="noopener">{}</a>, {}, {}').format(_COMMONS + file, str(name), maker,
                                                                                shown))
    answer.items_list = tuple(rows)
    return answer


# Step 4 (E, teksten.md): the theme of Wikipolitics, About Wikipolitics.
# TRANSLATORS: the title of a FAQ theme and of the page About; %(site)s is the name of the platform.
_ABOUT_SITE = lazy_gettext('About %(site)s')
_WP_THEME = (_ABOUT_SITE, [
    # TRANSLATORS: faq of Wikipolitics; %(site)s is the name of the platform.
    (lazy_gettext('What is %(site)s?'),
     # TRANSLATORS: faq of Wikipolitics; "recommendations" is its word for proposals.
     lazy_gettext('A place where, together with others, you make recommendations on issues in your neighbourhood, '
                  'your region and the world. With respect and based on facts.')),
    # TRANSLATORS: faq of Wikipolitics.
    (lazy_gettext('I have no opinion yet. Can I take part?'),
     # TRANSLATORS: faq of Wikipolitics.
     lazy_gettext('All the more so. You can read, ask a question or bring in a fact. An opinion is not needed.')),
    # TRANSLATORS: faq of Wikipolitics; %(site)s is the name of the platform.
    (lazy_gettext('Does %(site)s belong to a party or a government?'),
     # TRANSLATORS: faq of Wikipolitics; %(site)s is the name of the platform.
     lazy_gettext('No. %(site)s is independent and takes no side. We want all points of view to get a fair chance.')),
    # TRANSLATORS: faq of Wikipolitics; %(site)s is the name of the platform.
    (lazy_gettext('Does %(site)s belong to Wikipedia?'),
     # TRANSLATORS: faq of Wikipolitics.
     lazy_gettext('No. Wikipedia is an example to us, but we are not affiliated with it.')),
    # TRANSLATORS: faq of Wikipolitics; "recommendation" is its word for a proposal.
    (lazy_gettext('What happens with a recommendation?'),
     # TRANSLATORS: faq of Wikipolitics.
     lazy_gettext('In the last phase, the follow-up, we keep track of what happens with it. We cannot promise that a '
                  'government adopts a recommendation. That is our ambition, though.')),
    # TRANSLATORS: faq of Wikipolitics.
    (lazy_gettext('Do the participants represent the whole of the Netherlands?'),
     # TRANSLATORS: faq of Wikipolitics.
     lazy_gettext('No. Anyone can sign up, so the group is not a reflection of the country. A result shows what the '
                  'participants think, not what the Netherlands thinks.')),
    # TRANSLATORS: faq of Wikipolitics; "(demo)" stands after the title of an example issue.
    (lazy_gettext('What does (demo) after an issue mean?'),
     # TRANSLATORS: faq of Wikipolitics.
     lazy_gettext('That it is an example. The contributions are made up, the facts have a real source. That way you '
                  'see how it works.')),
    # TRANSLATORS: faq of Wikipolitics.
    (lazy_gettext('Who is behind it?'),
     # TRANSLATORS: faq of Wikipolitics; %(site)s is the name of the platform, DemocracyXL that of the foundation.
     lazy_gettext('Gerhard Top took the initiative. %(site)s belongs to DemocracyXL, a foundation being set up. We are '
                  'looking for people who want to help build it.')),
    # TRANSLATORS: faq of Wikipolitics.
    (lazy_gettext('How can I help?'),
     # TRANSLATORS: faq of Wikipolitics; %(mail)s is an email address.
     lazy_gettext('Take part in an issue, invite someone who thinks differently about it, or email %(mail)s.')),
    # TRANSLATORS: faq of Wikipolitics.
    (lazy_gettext('Where do the photos come from?'), _PHOTOS),
    # TRANSLATORS: faq of Wikipolitics.
    (lazy_gettext('I am in a photo and do not want that. What can I do?'),
     # TRANSLATORS: faq of Wikipolitics; %(mail)s is an email address.
     lazy_gettext('Email %(mail)s. Then we will replace the photo.')),
])

FAQ = [
    # TRANSLATORS: faq, thema 1
    ('Global Union Forum', [
        # TRANSLATORS: faq, vraag 1.1 en antwoord 1.1
        (lazy_gettext('What is Global Union?'),
         lazy_gettext('Global Union is the idea of a partnership of functioning democracies worldwide. It is built on '
                       'attraction instead of force, following the example of the European Union. It is open to '
                       'countries that respect the rule of law, human rights, the fight against corruption, '
                       'sustainability and the international legal order.')),
        # TRANSLATORS: faq, vraag 1.2 en antwoord 1.2
        (lazy_gettext('What is the difference between Global Union and the Global Union Forum?'),
         lazy_gettext('Global Union is the idea and the movement. The Global Union Forum is the place where that idea '
                       'is developed and discussed. Here you think along, bring in facts and vote. Experts and beginners'
                       ' do this side by side.')),
        # TRANSLATORS: faq, vraag 1.3 en antwoord 1.3
        (lazy_gettext('Who is behind the platform?'),
         lazy_gettext('It is an independent initiative, set up by founder Gerhard Top. With enough momentum, this '
                       'initiative will be placed in a foundation. The idea is to involve co-initiators first, and then '
                       'a growing group of participants and experts, to develop it further together.')),
        # TRANSLATORS: faq, vraag 1.4 en antwoord 1.4
        (lazy_gettext('Is this linked to a political party or a government?'),
         lazy_gettext('No. The forum is independent and not linked to a party, a government or a company. It is '
                       'reformist and it is not tied to a political colour.')),
        # TRANSLATORS: faq, vraag 1.5 en antwoord 1.5
        (lazy_gettext('How can I take part or contribute?'),
         lazy_gettext('Create an account and read the ground rules. Then you can start: add facts, give your opinion or'
                       ' start an issue yourself. What this becomes is decided by the people who take part.')),
    ]),
    # TRANSLATORS: faq, thema 2
    (lazy_gettext('Manifesto'), [
        # TRANSLATORS: faq, vraag 2.1 en antwoord 2.1
        (lazy_gettext('What is in the manifesto?'),
         lazy_gettext('The manifesto from March 2026 is a personal essay by the founder. In it he sets out the idea of '
                       'a global union of functioning democracies: why it is needed, how it could work and why it is '
                       'worth trying. See it as the start of the discussion.')),
        # TRANSLATORS: faq, vraag 2.2 en antwoord 2.2
        (lazy_gettext('What does "a union of functioning democracies" mean?'),
         lazy_gettext('A partnership of countries that truly uphold democracy and the rule of law. Countries from all '
                       'over the world can join. What counts is whether a country meets those values.')),
        # TRANSLATORS: faq, vraag 2.3 en antwoord 2.3
        (lazy_gettext('Why the example of the European Union?'),
         lazy_gettext('The EU shows that countries can work together voluntarily, based on shared rules. They attract '
                       'each other instead of forcing each other. We want to apply that principle on a world scale.')),
        # TRANSLATORS: faq, vraag 2.4 en antwoord 2.4
        (lazy_gettext('Which countries could join, and on what basis?'),
         lazy_gettext('Countries that meet standards such as the rule of law, human rights, the fight against '
                       'corruption and the international legal order. Membership is based on democratic performance. Not'
                       ' only wealthy Western countries, but also, and especially, model countries from Africa and South'
                       ' America.')),
        # TRANSLATORS: faq, vraag 2.5 en antwoord 2.5
        (lazy_gettext('Is this not too grand or too idealistic?'),
         lazy_gettext('It is a grand idea. Perhaps hard to achieve, but worth it. You start small and build it up '
                       'together, step by step.')),
    ]),
    # TRANSLATORS: faq, thema 3
    (lazy_gettext('How it works'), [
        # TRANSLATORS: faq, vraag 3.1 en antwoord 3.1
        (lazy_gettext('How does an issue go, from discussion to vote?'),
         lazy_gettext('Someone starts an issue with a question or problem. In the first phase, facts and discussion, '
                       'you bring in facts, research and media and discuss it together. Proposals come out of that. '
                       'After that, the proposer can revise a proposal. Then there is a vote. If the initiator chose so,'
                       ' a summary proposal follows, with a new vote. Finally there is the follow-up phase: what happens'
                       ' with it, such as lobbying, media or implementation.')),
        # TRANSLATORS: faq, vraag 3.2 en antwoord 3.2
        (lazy_gettext('What are facts, research and media, and how do they count?'),
         lazy_gettext('Facts, research and media are well-founded contributions with a source. Media are news items, '
                       'podcasts or videos. Each fact has a direction: argues for, argues against or neutral. A fact '
                       'gets a green quality mark when the AI finds a source, a findable link, where in the source it '
                       'is, that it is on the topic and that it is new. The mark does not judge how reliable the source '
                       'is.')),
        # TRANSLATORS: faq, vraag 3.3 en antwoord 3.3
        (lazy_gettext('How do proposals come about, and how is the vote held?'),
         lazy_gettext('Proposals come out of the discussion. A proposal goes on the voting list as soon as enough '
                       'people support it. Each proposal is voted on with for, against or abstain. Based on all '
                       'proposals and the discussion, the initiator can adjust the issue and make a summary proposal. '
                       'The participants can then vote on that again.')),
        # TRANSLATORS: faq, vraag 3.4 en antwoord 3.4
        (lazy_gettext('What is the quality mark?'),
         _QUALITY_MARK),
        # TRANSLATORS: faq, vraag 3.5 en antwoord 3.5
        (lazy_gettext('How do I earn the right to vote?'),
         _VOTING_RIGHT),
        # TRANSLATORS: faq, vraag 3.6 en antwoord 3.6
        (lazy_gettext('Which ground rules apply, and what happens when they are broken?'),
         _RULES),
        # TRANSLATORS: faq, vraag 3.7 en antwoord 3.7
        (lazy_gettext('How do you prevent double voting or fake accounts?'),
         _DOUBLE_VOTING),
        # TRANSLATORS: faq, step 1t (D6): the question and answer about the order Best in a discussion.
        (lazy_gettext('How does the order Best work in a discussion?'),
         lazy_gettext('With Best you first see the contributions with a quality mark, then the rest. In both groups '
                       'the contribution with the most agree minus disagree is on top. At an equal score the newest '
                       'first. Replies stay under their reaction. With Time you see the order of posting. The AI '
                       'judges every contribution for the quality mark. A moderator can change that, and you can '
                       'report it.')),
        (_EVENT_ORGANISE_Q, _EVENT_ORGANISE),
    ]),
    # TRANSLATORS: faq, thema 4
    (lazy_gettext('Account and privacy'), [
        # TRANSLATORS: faq, vraag 4.1 en antwoord 4.1
        (lazy_gettext('How do I create an account?'),
         lazy_gettext('Choose a name and enter an email address. That email address is only for recovery and is never '
                       'shown. Accept the ground rules and you can start. You do not have to pay and you do not need to '
                       'show any ID.')),
        # TRANSLATORS: faq, vraag 4.2 en antwoord 4.2
        (lazy_gettext('Why can I take part under a username?'),
         lazy_gettext('We want you to be able to join the discussion freely, without having to answer to anyone here. A'
                       ' username makes that possible. In many countries, political participation can bring risks. An '
                       'identity barrier would shut out exactly the people we want to reach.')),
        # TRANSLATORS: faq, vraag 4.3 en antwoord 4.3
        (lazy_gettext('Which data do you keep, and what for?'),
         _PRIVACY),
        (_PARTICIPANTS_Q, _PARTICIPANTS),
        # TRANSLATORS: faq, vraag 4.4 en antwoord 4.4
        (lazy_gettext('Who can see what I write?'),
         lazy_gettext('Your contributions are public and visible under your username. Anyone can read them. Your email'
                       ' address and any private details stay private.')),
        # TRANSLATORS: faq, vraag 4.5 en antwoord 4.5
        (lazy_gettext('What is the minimum age?'),
         lazy_gettext('Sixteen.')),
        # TRANSLATORS: faq, vraag 4.5b (artboard 20: the checkbox "I am 16 or older" at sign-up)
        (lazy_gettext('Why do I have to be 16 or older?'), _AGE),
        # TRANSLATORS: faq, vraag 4.6 en antwoord 4.6
        (lazy_gettext('How do I delete my account or my data?'),
         lazy_gettext('You can do that in your account settings or on request. Your personal data, such as your email '
                       'address and profile, is then erased.')),
        # TRANSLATORS: faq, vraag 4.7 en antwoord 4.7
        (lazy_gettext('What happens to my contributions after I delete my account?'),
         lazy_gettext('Your contributions stay, but are no longer linked to your name. That way, the discussions and '
                       'votes others took part in keep their coherence. Only the link to you disappears.')),
    ]),
]


VOTE_RIGHT_ANCHOR = 'stemrecht'


def anchors(events=False):
    """Events step 1h: fixed anchors of questions, {question: id}. With
    events the question about the right to vote is /faq#stemrecht (the link
    in the event form); otherwise every question keeps its numbered id."""
    if not events:
        return {}
    for _theme, questions in FAQ:
        for question, answer in questions:
            if answer is _VOTING_RIGHT:
                return {str(question): VOTE_RIGHT_ANCHOR}
    return {}


def themes(participants=False, events=False):
    """The FAQ in the current language: [(theme, [(question, answer)])]. The
    answers with a link are Markup; everything else is plain text. The
    question about the voluntary questions only with participants (the switch
    PARTICIPANT_PROFILE). With events (the switch EVENTS) one sentence more
    in the answers about the right to vote and about double voting."""
    from app import tenants
    own = tenants.setting('FAQ_THEMES') or ()
    names = {'site': tenants.setting('SITE_NAME'), 'mail': tenants.setting('CONTACT_ADDRESS')}
    out, first = [], []
    for index, (theme, questions) in enumerate(FAQ):
        if BRAND_THEMES.get(index, None) not in (None, *own):
            continue
        rows = []
        if index in BRAND_THEMES:
            # A brand's own theme: first, its texts with the name and address of the platform.
            first.append((_named(theme, names), [(_named(q, names), _photos() if a is _PHOTOS else _named(a, names))
                                                for q, a in questions]))
            continue
        for question, answer in questions:
            if answer is _PARTICIPANTS and not participants:
                continue
            if answer is _EVENT_ORGANISE and not events:
                continue
            if answer is _PRIVACY:
                answer = Markup(str(answer) % {'url': '/privacy'})
            elif answer is _QUALITY_MARK or answer is _RULES:
                from flask import url_for
                answer = escape(str(answer)) + ' ' + Markup(str(_AI_MORE) % {'url': url_for('main.ai')})
            elif answer is _VOTING_RIGHT:
                from app import status
                answer = str(answer) % status.get_thresholds()
                if events:
                    answer += ' ' + str(_EVENT_VOTE_RIGHT)
            elif answer is _PARTICIPANTS:
                from flask import url_for
                answer = Markup(str(answer) % {'url': url_for('main.privacy', _anchor='wie-stemde-mee')})
            elif answer is _EVENT_ORGANISE:
                from flask import url_for
                answer = Markup(str(answer) % {'url': url_for('events.lookup')})
            elif answer is _AGE:
                answer = str(answer) % {'site': tenants.setting('SITE_NAME')}
            elif answer is _DOUBLE_VOTING and events:
                answer = str(answer) + ' ' + str(_EVENT_DOUBLE_VOTING)
            else:
                answer = str(answer)
            rows.append((str(question), answer))
        out.append((str(theme), rows))
    return first + out


def _named(text, names):
    # A text of a brand's own theme, with the name and address of the platform where it names them.
    text = str(text)
    return text % names if '%(' in text else text


# The first two themes (the platform and its manifesto) are those of gu; the last that of Wikipolitics.
FAQ.append(_WP_THEME)
BRAND_THEMES.update({0: 'gu', 1: 'gu', len(FAQ) - 1: 'wp'})
