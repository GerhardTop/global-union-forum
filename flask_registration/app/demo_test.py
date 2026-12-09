"""Step O1 (6 December 2026): two demo issues for the test with real users.

    flask --app run seed-test-issues

A. "Hoe maken we de VN-Veiligheidsraad slagvaardiger?" in the phase Making
   proposals (feiten), with at least ten days to go: facts with a source, three
   proposals in different stages of support and a conversation with replies.
   Testers add facts, proposals and replies themselves and give support.
B. "Hoe pakken Europese landen samen de energietransitie aan?" in Voting
   (stemmen), with eight days to go: facts, four proposals on the voting list,
   votes of the demo characters and the interim result on.

Issues for everyone (no event), written by the six demo characters
(app/demo_seed.py), on is_demo, every date counted from now. The content is in
Dutch; after the commit the translations into the other enabled languages are
made at once (content_jobs) and counted. Idempotent: when issue A is there,
nothing happens.
"""
from datetime import datetime, timedelta

from app.demo_seed import _fact_mark, _issue, _link_fact, _people, _post, _proposal, _support, _votes

TITLE_A = 'Hoe maken we de VN-Veiligheidsraad slagvaardiger?'
TITLE_B = 'Hoe pakken Europese landen samen de energietransitie aan?'


def _end_of_day(moment):
    """The same day at 23:59 in Amsterdam (the phase bar then shows only the date), in UTC."""
    from app.issues import to_local, to_utc
    local = to_local(moment)
    return to_utc(local.replace(hour=23, minute=59, second=0, microsecond=0))


def _finish(issue, schedule):
    """The planned days and the closing date of voting, as issues.create sets them."""
    from app.issues import to_local
    issue.days_facts = max(1, (schedule[1] - schedule[0]).days)
    issue.days_adjust = max(1, (schedule[2] - schedule[1]).days)
    issue.days_vote = max(1, (schedule[3] - schedule[2]).days)
    issue.voting_deadline = to_local(issue.vote_ends_at - timedelta(seconds=1)).date()


def _issue_a(db, people, now):
    schedule = (now - timedelta(days=4), _end_of_day(now + timedelta(days=10)), _end_of_day(now + timedelta(days=14)),
                _end_of_day(now + timedelta(days=21)))
    issue, thread = _issue(
        db, people, title=TITLE_A, author='sarah', created_at=now - timedelta(days=4), phase='feiten',
        schedule=schedule, deadline=schedule[1],
        intro=('De VN-Veiligheidsraad moet de vrede bewaken, maar loopt vast zodra een van de vijf permanente '
               'leden een veto uitspreekt. Hoe maken we de Raad slagvaardiger zonder dat de grote landen afhaken? '
               'Breng feiten in, doe een voorstel en denk mee.'))
    # The facts phase closes after a number of days without a quality contribution (issue_lifecycle.silence_end):
    # it counts from now, not from the planned start four days ago.
    issue.phase_started_at = now
    _finish(issue, schedule)

    f1 = _post(db, thread, people['sarah'], now - timedelta(days=4), kind='feit', fact_direction='voor',
               fact_type='onderzoek', fact_source='https://research.un.org/en/docs/sc/quick/veto',
               fact_title='Sinds 1946 meer dan 300 keer een veto',
               body=('Volgens de onderzoeksgids van de VN-bibliotheek is sinds 1946 meer dan 300 keer een veto '
                     'uitgesproken. De meeste veto\'s kwamen van de Sovjet-Unie en Rusland, gevolgd door de '
                     'Verenigde Staten. Bij oorlogen in Syrië en Oekraïne bleef de Raad daardoor stil.'))
    f2 = _post(db, thread, people['henk'], now - timedelta(days=3), kind='feit', fact_direction='neutraal',
               fact_type='feit', fact_source='https://www.un.org/en/about-us/un-charter/chapter-5',
               fact_title='Het Handvest wijzigen vraagt instemming van alle vijf permanente leden',
               body=('Een wijziging van het VN-Handvest vraagt twee derde van de Algemene Vergadering en de '
                     'bekrachtiging door twee derde van de lidstaten, waaronder alle vijf permanente leden '
                     '(artikel 108). Een hervorming van het veto kan dus zelf met een veto worden tegengehouden.'))
    f3 = _post(db, thread, people['fatima'], now - timedelta(days=3), kind='feit', fact_direction='voor',
               fact_type='feit', fact_source='https://www.un.org/en/ga/76/resolutions.shtml',
               fact_title='Sinds 2022 moet wie een veto gebruikt het uitleggen',
               body=('Sinds resolutie 76/262 van april 2022 komt de Algemene Vergadering binnen tien werkdagen '
                     'bijeen na elk veto. Het land dat het veto gebruikte, wordt uitgenodigd het toe te lichten.'))
    f4 = _post(db, thread, people['marcus'], now - timedelta(days=2), kind='feit', fact_direction='tegen',
               fact_type='nieuwsartikel', fact_source='https://news.un.org/en/',
               fact_title='Afrika heeft geen permanente zetel',
               body='Afrika telt 54 VN-lidstaten maar heeft geen enkele permanente zetel in de Veiligheidsraad.')
    for fact in (f1, f2, f3):
        _fact_mark(db, fact)

    d1 = _post(db, thread, people['henk'], now - timedelta(days=3),
               body=('Ik volg dit al sinds de jaren tachtig en elke hervormingsronde strandt op hetzelfde punt: de '
                     'vijf permanente leden geven hun positie niet op. Wie iets wil bereiken, moet zoeken naar '
                     'stappen die zonder wijziging van het Handvest kunnen.'))
    _post(db, thread, people['noa'], now - timedelta(days=3), parent=d1,
          body='Maar dan blijft alles toch bij het oude?')
    _post(db, thread, people['sarah'], now - timedelta(days=2), parent=d1,
          body=('Niet per se. De uitlegplicht van 2022 kwam er ook zonder wijziging van het Handvest, en ze '
                'maakt een veto politiek duurder.'))
    d2 = _post(db, thread, people['jan'], now - timedelta(days=2),
               body='Moet Europa niet gewoon één zetel krijgen in plaats van Frankrijk alleen?')
    _post(db, thread, people['marcus'], now - timedelta(days=1), parent=d2,
          body='Frankrijk zal zijn zetel nooit inleveren. Daar zou ik geen energie in steken.')
    _post(db, thread, people['fatima'], now - timedelta(days=1),
          body=('Een raad zonder vaste stem voor Afrika en Latijns-Amerika verliest gezag. Dat zie je aan hoe '
                'weinig landen zich nog iets van zijn resoluties aantrekken.'))

    p1 = _proposal(db, issue, people, 'sarah', versions=[
        ('Geen veto bij massale wreedheden.',
         ('De vijf permanente leden zeggen toe hun veto niet te gebruiken bij genocide, misdaden tegen de '
          'menselijkheid en grootschalige oorlogsmisdaden. Dit kan als politieke afspraak, zonder wijziging '
          'van het Handvest.'),
         now - timedelta(days=2)),
    ])
    _support(db, p1, people, ['fatima', 'henk', 'noa'])
    _link_fact(db, p1, f1, people['sarah'])
    _link_fact(db, p1, f3, people['sarah'])
    _post(db, thread, people['marcus'], now - timedelta(days=1), issue_proposal_id=p1.id, proposal_version=1,
          body='Wie bepaalt of iets een massale wreedheid is? Daar ontstaat meteen de volgende ruzie.')
    _post(db, thread, people['henk'], now - timedelta(hours=20), issue_proposal_id=p1.id, proposal_version=1,
          body='Frankrijk en het Verenigd Koninkrijk steunen dit idee al. Dat is een begin.')

    p2 = _proposal(db, issue, people, 'fatima', versions=[
        ('Twee permanente zetels voor Afrika.',
         ('Breid de Veiligheidsraad uit met twee permanente zetels voor Afrikaanse landen, gekozen door de '
          'Afrikaanse Unie, zonder vetorecht.'),
         now - timedelta(days=1)),
    ])
    _support(db, p2, people, ['marcus'])
    _link_fact(db, p2, f4, people['fatima'])
    _post(db, thread, people['jan'], now - timedelta(hours=10), issue_proposal_id=p2.id, proposal_version=1,
          body='Zonder veto is dat een tweederangs zetel. Willen de Afrikaanse landen dat wel?')

    _proposal(db, issue, people, 'noa', versions=[
        ('Laat de Algemene Vergadering een veto kunnen overrulen.',
         'Met een meerderheid van twee derde in de Algemene Vergadering vervalt een veto.',
         now - timedelta(hours=8)),
    ])
    return issue


def _issue_b(db, people, now):
    schedule = (now - timedelta(days=20), now - timedelta(days=9), now - timedelta(days=1), _end_of_day(now + timedelta(days=8)))
    issue, thread = _issue(
        db, people, title=TITLE_B, author='jan', created_at=now - timedelta(days=20), phase='stemmen',
        schedule=schedule, deadline=schedule[3],
        intro=('Europese landen werken elk aan hun eigen energietransitie, met eigen netten, subsidies en '
               'doelen. Waar levert samenwerking het meeste op? Stem op de voorstellen die je steunt.'))
    _finish(issue, schedule)

    f1 = _post(db, thread, people['sarah'], now - timedelta(days=19), kind='feit', fact_direction='voor',
               fact_type='onderzoek', fact_source='https://ec.europa.eu/eurostat/web/energy',
               fact_title='Bijna een kwart van de energie in de EU is hernieuwbaar',
               body=('Volgens Eurostat kwam in 2023 bijna een kwart van het bruto eindverbruik van energie in de '
                     'EU uit hernieuwbare bronnen, met grote verschillen tussen landen: van meer dan de helft in '
                     'Zweden tot ruim een tiende in Ierland en Malta.'))
    f2 = _post(db, thread, people['marcus'], now - timedelta(days=18), kind='feit', fact_direction='neutraal',
               fact_type='feit', fact_source='https://www.entsoe.eu/',
               fact_title='Stroomnetten tussen landen raken vol',
               body=('De netbeheerders van Europa (ENTSO-E) melden dat de verbindingen tussen landen op drukke '
                     'momenten vol zitten, waardoor goedkope wind- en zonnestroom niet altijd de grens over kan.'))
    f3 = _post(db, thread, people['henk'], now - timedelta(days=17), kind='feit', fact_direction='tegen',
               fact_type='nieuwsartikel', fact_source='https://www.nos.nl/',
               fact_title='Gezamenlijke projecten lopen vaak jaren vertraging op',
               body='Grote grensoverschrijdende energieprojecten liepen de afgelopen tien jaar vaak jaren vertraging op.')
    for fact in (f1, f2):
        _fact_mark(db, fact)

    _post(db, thread, people['noa'], now - timedelta(days=15),
          body='Waarom betalen we in Nederland zoveel meer voor stroom dan in Frankrijk?')
    _post(db, thread, people['fatima'], now - timedelta(days=14),
          body=('Zolang elk land zijn eigen subsidies heeft, concurreren we elkaar kapot in plaats van samen '
                'goedkoper te worden.'))

    proposals = [
        ('marcus', 'Leg meer stroomkabels tussen de lidstaten.',
         ('Verdubbel voor 2035 de capaciteit van de verbindingen tussen de stroomnetten van de lidstaten, '
          'gefinancierd uit een Europees fonds.'),
         ['sarah', 'jan', 'henk'], (f2,), (['marcus', 'sarah', 'jan'], ['henk'], [])),
        ('sarah', 'Koop waterstof en gas voortaan samen in.',
         'De lidstaten kopen waterstof en gas gezamenlijk in, zoals in 2022 al met gas gebeurde.',
         ['fatima', 'marcus', 'noa'], (), (['sarah', 'fatima'], ['marcus'], ['noa'])),
        ('fatima', 'Eén Europese subsidieregeling voor zonne-energie.',
         'Vervang de nationale subsidies voor zonnepanelen door één Europese regeling met dezelfde voorwaarden.',
         ['noa', 'jan', 'sarah'], (f1,), (['fatima', 'noa'], ['jan', 'henk'], [])),
        ('henk', 'Laat elk land eerst zijn eigen net op orde brengen.',
         'Eerst investeren in de nationale netten; pas daarna nieuwe Europese projecten.',
         ['marcus', 'henk', 'jan'], (f3,), (['henk'], ['noa', 'sarah'], ['fatima'])),
    ]
    for i, (author, statement, explanation, backers, facts, votes) in enumerate(proposals):
        proposal = _proposal(db, issue, people, author,
                             versions=[(statement, explanation, now - timedelta(days=16 - i))])
        _support(db, proposal, people, backers)
        for fact in facts:
            _link_fact(db, proposal, fact, people[author])
        _votes(db, proposal, people, voor=votes[0], tegen=votes[1], onthouding=votes[2])
    return issue


def seed_test_issues(now=None, client=None):
    """Make the two issues and translate them at once. Returns a summary."""
    from app import content_jobs, db
    from app.models import FACT_KIND, Issue, IssueProposal, IssueProposalVersion, Post

    if Issue.query.filter_by(title=TITLE_A).first() is not None:
        return 'The test issues are there already; nothing done.'
    now = now or datetime.utcnow()
    people = _people()
    db.session.flush()
    made = [_issue_a(db, people, now), _issue_b(db, people, now)]
    # Step 1o8 (D2): the search round for background figures, as for an issue a
    # member starts; not for an issue that is voting already. Starts after the commit.
    from app import background_figures
    runs = [background_figures.schedule(issue, trigger='issue') for issue in made if issue.phase != 'stemmen']
    db.session.commit()
    # The translations into the other enabled languages, now (not only on the hourly tick).
    content_jobs.backfill(limit=100000, client=client, name='seed-test-issues')
    lines = []
    missing = 0
    for issue in made:
        proposals = IssueProposal.query.filter_by(issue_id=issue.id).all()
        objects = [issue] + proposals + Post.query.filter_by(thread_id=issue.thread_id, kind=FACT_KIND).all() \
            + IssueProposalVersion.query.filter(IssueProposalVersion.proposal_id.in_([p.id for p in proposals])).all()
        missing += sum(len(content_jobs.missing(obj)) for obj in objects)
        lines.append(f'  #{issue.id} {issue.title} (phase {issue.phase}, until {issue.phase_deadline:%Y-%m-%d %H:%M} UTC)')
    started = sum(1 for r in runs if r is not None)
    lines.append(f'Search rounds for background figures started: {started}'
                 + ('' if background_figures.enabled() else ' (BACKGROUND_FIGURES is off)'))
    return ('Made:\n' + '\n'.join(lines) + f'\nTranslations still missing: {missing}'
            + ('' if content_jobs.ai_available() or client else ' (no AI key: the hourly tick makes them)'))
