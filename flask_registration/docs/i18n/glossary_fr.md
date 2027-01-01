# Woordenlijst Frans (fr)

De vaste Franse vertaling van de kernbegrippen van het platform. Elke Franse tekst (catalogus, mails, AI-prompt, landnamen) volgt deze lijst, zodat een begrip overal hetzelfde heet. Wie een begrip wil wijzigen, wijzigt het hier en daarna overal in `app/translations/fr/LC_MESSAGES/messages.po`.

De Franse vertaling is een machinevertaling (fase 1). `docs/i18n/review_fr.csv` is het naleesbestand voor een Franstalige (lees eerst "Eerst voor de nalezer" hieronder); `python i18n_review.py apply fr` zet correcties daaruit terug in de catalogus.

## Eerst voor de nalezer

1. **"Dossier" voor vraagstuk.** Een vraagstuk is een open vraag waarover deelnemers samen nadenken. "Question" botst met de gewone vraag (een vraagstuk begint "met een vraag of probleem") en met de FAQ, "sujet" is te vaag, "problématique" te zwaar. "Dossier" is in de politiek gangbaar voor een onderwerp waaraan gewerkt wordt ("le dossier des retraites"). Is "Lancer un dossier" natuurlijk?
2. **Rolnamen.** Lecteur, Contributeur, Votant, Modérateur, Modérateur senior en Initiateur zijn generiek mannelijk. Graag een neutrale en korte vorm voorstellen die op de statusladder in het profiel past, zonder punt médian.
3. **Typografie.** Franse aanhalingstekens « » (met vaste spatie binnen) en een vaste spatie voor ; : ! ? en %, overal consequent. Graag melden als het ergens niet klopt.
4. **Neutraal geformuleerd waar een vorm anders mannelijk of vrouwelijk zou zijn:** "Connexion réussie" (in plaats van "Vous êtes connecté"), "Votre compte est suspendu", "Vous confirmez ?". Klinkt dat natuurlijk?
5. **Losse woordkeuzes om na te lopen:** "Moniteur des langues" (taalmonitor), "grille d'évaluation" (scorecard), "Socle" en "Approfondissement" (fasen in de wetgevingstabel), "droits humains" (niet "droits de l'homme"), "Participants" voor co-thinkers, "abonné retiré" (een volger die bij het verwijderen loskomt), "Au niveau" (voldoet aan de norm), "s.o." voor n/a, "cockpit".
6. **"Signaler" in twee betekenissen:** een melding door een gebruiker, en een markering door het systeem ("Signalé à un modérateur"). Is een ander woord voor de tweede beter?

## Stijlregels

- **Aanspreekvorm: vous.** Overal en consequent, ook in mails en in de AI-prompt. Geen tu.
- **Standaard Frans.** Geen Belgische, Zwitserse of Canadese varianten; woorden die overal gewoon zijn (mot de passe, adresse e-mail, se connecter, en ligne).
- **Geen inclusieve schrijfwijzen** (geen punt médian, geen ·e·s, geen haakjes-e). Waar het kan een neutrale formulering ("les personnes qui votent", "quiconque"). Rolnamen zijn vaste labels (zie hieronder).
- **Eenvoudige taal.** Korte zinnen, op het niveau van de Nederlandse tekst. Geen ambtelijke stijl.
- **Geen lange of korte streepjes** (ook niet als incise): gebruik een komma, dubbele punt of haakjes. Een koppelteken in een samenstelling (e-mail, peut-être) is gewoon toegestaan. `tests/test_i18n_safety.py` bewaakt dit.
- **Typografie:** aanhalingstekens in lopende tekst als « … » met een vaste spatie (U+00A0) binnen; een vaste spatie voor ; : ! ?. Aanhalingstekens in HTML-attributen (`href="..."`) blijven gewone rechte aanhalingstekens.
- **Niet vertalen:** "Global Union", "Global Union Forum", "Freedom for all", namen van organisaties, verdragen en standaarden in hun gangbare Franse vorm (OMC, OIT, OMS, ONU, OCDE, IFRS).
- **Placeholders en markup ongewijzigd:** `%(name)s`, `%(num)d`, `<strong>`, `<a href="...">` blijven precies zoals in de msgid.
- **Meervoud:** Frans heeft twee vormen met `nplurals=2; plural=(n > 1)`: 0 en 1 gebruiken het enkelvoud. Het enkelvoud bevat daarom altijd het getal (`%(num)d`) als het meervoud dat heeft, ook als de Engelse enkelvoudsvorm het weglaat.

## Kernbegrippen

| EN | NL | FR | Waarom |
|---|---|---|---|
| issue | vraagstuk | dossier (mv. dossiers) | Een onderwerp waaraan samen gewerkt wordt; "question" botst met de gewone vraag en de FAQ. |
| proposal | voorstel | proposition | Het gewone woord in burgerparticipatie ("déposer une proposition"). |
| summary proposal | samenvattend voorstel | proposition de synthèse | Het voorstel dat de uitkomst samenvat. |
| statement | stelling | affirmation (v.) | De korte stelling van een voorstel waarover gestemd wordt; neutraal en duidelijk. Vrouwelijk: "l'affirmation initiale", "révisée". |
| explanation | toelichting | explication | Standaardwoord voor een toelichting bij een voorstel. |
| conversation | gesprek | conversation | Volgt het Nederlands; "débat" is gereserveerd voor discussion (de discussiekolom). |
| discussion | discussie | débat | De gewone term voor een inhoudelijke discussie. |
| contribution | bijdrage | contribution | Gangbaar voor forumberichten. |
| fact | feit | fait | Gangbaar ("fondé sur les faits"). |
| research | onderzoek | étude | Als soort bron (naast podcast, article de presse) de natuurlijke term. |
| news article | nieuwsartikel | article de presse | Gewone term voor een krantenbericht. |
| support (steunbetuiging) | steunbetuiging, steunen | soutien, soutenir | Gangbaar bij petities en voorstellen ("recueillir des soutiens"). |
| quality mark | keurmerk | label de qualité | Het gangbare Franse woord voor een keurmerk. |
| quality contribution | kwaliteitsbijdrage | contribution de qualité | Consequent met label de qualité en contribution. |
| ground rules (de pagina "Spelregels") | spelregels | règles du jeu | Zelfde beeld als in het Nederlands, in het Frans even gewoon. |
| conduct rules | gedragsregels | règles de conduite | De regels over gedrag in het forum (moderatie); onderscheiden van règles du jeu. |
| background page | achtergrondpagina | page de contexte | "Contexte" is het gewone woord voor achtergrond bij een onderwerp. |
| objection | bezwaar | recours (m.), faire un recours / déposer un recours | Bezwaar tegen een beslissing van de moderatie. Mannelijk, onveranderlijk in het meervoud: "un recours", "recours ouverts", "Recours rejeté". Werkwoord naar wat in de zin past: "faire un recours" (kunnen), "déposer un recours" (indienen). Betwisten van een feit blijft "contester" ("Faits contestés"). |
| report (melding) | melding | signalement, signaler | Zo heet het bij de grote platforms. |
| notification | melding (notificatie) | notification | In het Nederlands heet dit ook "melding"; het Frans houdt de twee uit elkaar. |
| summary (dagelijks/wekelijks) | samenvatting | résumé | Gangbaar voor een digest-mail. |
| decision (moderatie) | beslissing, besluit | décision | Gangbaar en neutraal. |
| phase: facts and discussion | feiten en discussie | Faits et débat | Volgt de begrippen fact en discussion. |
| phase: adjusting | bijstellen | Révision | Het gewone woord voor het bijwerken van een voorstel. |
| phase: voting | stemmen | Vote | Het zelfstandig naamwoord voor de fase; werkwoord "voter". |
| phase bar: Voting on proposals | Stemmen voorstellen | Vote sur les propositions | De naam van dezelfde fase zodra de eindstemming een eigen fase is (FINAL_VOTE_PHASE); wp: Vote sur les recommandations. |
| phase bar: Final vote | Eindstemming | Vote final | De fase waarin over het samenvattende voorstel wordt gestemd (FINAL_VOTE_PHASE). |
| phase: summarising | samenvatten | Synthèse | Volgt summary proposal. |
| phase: follow-up | vervolg | Suivi | Wat er na de stemming met de uitkomst gebeurt. |
| role: Reader | Lezer | Lecteur | Vaste label. |
| role: Contributor | Bijdrager | Contributeur | Vaste label. |
| role: Voter | Stemmer | Votant | Vaste label; de rol die het stemrecht heeft. "Électeur" hoort bij verkiezingen. |
| role: Moderator | Moderator | Modérateur | Vaste label. |
| role: Senior moderator | Senior moderator | Modérateur senior | Vaste label. |
| right to vote | stemrecht | droit de vote | Het gewone woord. |
| follow / unfollow | volgen / ontvolgen | suivre / ne plus suivre | Gangbaar op platforms. |
| online / event | online / event | en ligne / événement | "En ligne" is het gewone woord; "événement" voor een bijeenkomst op een plek. |
| username | gebruikersnaam | nom d'utilisateur | Het ene woord voor de naam waaronder je meedoet (@naam); nergens "pseudonyme". Met het voorzetsel "sous": "sous votre nom d'utilisateur". |
| Former account | Voormalig account | Ancien compte | Het label dat bij een account dat er niet meer is in plaats van de naam staat; zonder @, het is geen gebruikersnaam. Zegt niet wie het account verwijderde, en is genderneutraal. |
| organiser | organisator | personne qui organise (l'organisation de l'événement) | Wie een event maakt en beheert. Neutraal, zonder "organisateur/trice"; als los label "Organisation". |
| New event | Nieuw event | Nouvel événement | De knop in Denk mee en de titel van het formulier. |
| Everyone may vote | Iedereen mag stemmen | Tout le monde peut voter | De instelling op een event. |
| Participants may add issues | Deelnemers mogen vraagstukken toevoegen | Les participants peuvent ajouter des dossiers | De instelling op een event. |
| Where does the event take place? | Waar vindt het event plaats? | Où a lieu l'événement ? | De vraag boven de vorm van een event (vaste spatie voor het vraagteken). |
| At a location / Online / At a location and online | Op een locatie / Online / Op een locatie en online | Dans un lieu / En ligne / Dans un lieu et en ligne | De drie vormen van een event (codes location, online, hybrid). |
| Fixed since voting began. | Vastgelegd sinds het stemmen begon. | Fixé depuis le début du vote. | Onder het uitgeschakelde vinkje Iedereen mag stemmen. |
| For everyone | Voor iedereen | Pour tous | De soort vraagstuk waar iedereen aan meedoet (niet van een event); vervangt het label "Online". |
| From events | Van events | Des événements | Het filter in Denk mee. |
| Planned | Gepland | Prévu | Toestand van een event: de eerste dag is nog niet begonnen. |
| Your events | Jouw events | Vos événements | Het blok bovenaan Denk mee. |
| Back to the event / Go to the event | Terug naar het event / Naar het event | Retour à l'événement / Aller à l'événement | De knoppen in Jouw events. Stap 1o2 (K9): "Terug naar het event" is niet meer zichtbaar, alleen de toegankelijke naam van de link in de balk ("Back to the event %(event)s"). |
| event code | eventcode | code de l'événement | De code van 8 tekens in de link. |
| Do you have an event code? | Heb je een eventcode? | Vous avez un code d'événement ? | Het veld in Denk mee (vaste spatie voor het vraagteken). |
| Link to this event | Link naar dit event | Lien vers cet événement | In de strook voor de organisator. |
| Copy link | Link kopiëren | Copier le lien | Icoonknop. |
| Copy QR code / Download QR code | QR-code kopiëren / QR-code downloaden | Copier le code QR / Télécharger le code QR | Icoonknoppen. |
| Scan to take part | Scan om mee te doen | Scannez pour participer | Onder de QR-code. |
| Make a new link | Nieuwe link maken | Créer un nouveau lien | De oude link en QR-code werken daarna niet meer. |
| May organise events | Mag events organiseren | Peut organiser des événements | Het recht (K14) op de gebruikerspagina in het beheer; een moderator geeft het, op verzoek of zonder. |
| Send request | Verzoek indienen | Envoyer la demande | De knop onder het veld van het verzoek. Een verzoek is overal "Anfrage", "solicitud", "demande". |
| Change request | Verzoek wijzigen | Modifier la demande | Zolang het verzoek open is. |
| Withdraw request | Verzoek intrekken | Retirer la demande | Vraagt eerst een bevestiging. |
| Allow | Toestaan | Accepter | De knop van een moderator bij een verzoek om events te organiseren. |
| Reject | Afwijzen | Refuser | Idem, met een optionele reden. |
| Give the right | Recht geven | Accorder le droit | Op de gebruikerspagina, zonder verzoek. |
| Take away the right | Recht intrekken | Retirer le droit | Op de gebruikerspagina; bestaande events blijven staan. |
| Your local time: | Bij jou: | Chez vous : | De regel onder de tijden van een online of hybride event, in de tijdzone van de lezer (K16); vaste spatie voor de dubbele punt. |
| time in <city> | tijd in <stad> | heure de <ville> | Achter de tijden van een event, tussen haakjes; de stad via Babel. |
| Copy invitation | Uitnodiging kopiëren | Copier l'invitation | De knop in de strook van de organisator (K17). |
| Invitation copied | Uitnodiging gekopieerd | Invitation copiée | Twee seconden op de knop na het kopiëren. |
| View invitation | Uitnodiging bekijken | Voir l'invitation | Zonder JavaScript: de tekst om zelf te kopiëren. |
| Make public / No longer public | Publiek maken / Niet meer publiek | Rendre public / Ne plus rendre public | Na afloop, alleen de organisator (K10; vervangt "Partager avec tous les participants"). |
| Phase of the event | Fase van het event | Phase de l'événement | De kaart op de eventpagina (K19): één fase voor alle vraagstukken. |
| All issues to <phase> | Alle vraagstukken naar <fase> | Tous les dossiers vers <phase> | De knop van de organisator; de fase met haar gewone naam. |
| Voting rules | Stemregels | Règles de vote | Sinds stap 1j ook een sectie van het event (K19). |
| Settings saved. | Instellingen opgeslagen. | Paramètres enregistrés. | De melding na Opslaan in de eventinstellingen. |
| Start voting | Het stemmen starten | Lancer le vote | Titel van de bevestiging voor de stap naar Stemmen (stap 1k). |
| Yes, start voting | Ja, start het stemmen | Oui, lancer le vote | De knop op die bevestiging (stap 1k). |
| Delete event | Event verwijderen | Supprimer l'événement | De sectie onderaan de eventinstellingen en de knop (stap 1m, K21). |
| Only for participants | Alleen voor deelnemers | Réservé aux participants | De pil in Denk mee bij een vraagstuk van een event dat niet publiek is (stap 1n, K22). |
| publicly accessible | publiek toegankelijk | accessible au public | "accessibles au public sur le Global Union Forum"; de merknaam blijft. |
| Take part in this event | Doe mee met dit event | Participez à cet événement | Kop van het blok op de eventpagina voor een bezoeker zonder account (K18). |
| Take part | Meedoen / Doe mee | Participer / Participez | Stap 1o3 (K24): wie de link of code met een account opent, doet mee; ook de kop van het blok voor een bezoeker zonder account. |
| Stop taking part | Niet meer meedoen | Ne plus participer | Stap 1o3 (K24): het prullenbakje in Jouw events en de bevestiging. |
| Event code | Eventcode | Code de l'événement | Stap 1o3: het label van het veld op /events (T1: één of twee woorden). |
| Time in <city> | Tijd in <stad> | Heure de <ville> | Stap 1o3 (T12): de tooltip van het tijdzone-icoon achter de tijd. |
| Time zone | Tijdzone | Fuseau horaire | Het veld bij Dagen in het eventformulier (K16); sinds 1o3 ook de toegankelijke naam van het tijdzone-icoon ("Tijdzone: <stad>"). |
| Create account | Account aanmaken | Créer un compte | Bestaande vertaling van de aanmeldpagina; ook in het blok van K18. |
| initiator | initiatiefnemer | Initiateur | Vaste label voor wie een dossier start. |
| think tank | denktank | laboratoire d'idées | De aanbevolen Franse term (FranceTerme). |
| moderation | moderatie | modération | Zelfde woord. |
| Global Union, Global Union Forum, Freedom for all | (niet vertaald) | (niet vertaald) | Merknamen en slogan. |
| AI selection | AI-selectie | Sélection par IA | Het label op een achtergrondcijfer dat de AI uit een open bron koos; IA is de gewone Franse afkorting. |
| About me (profile section) | Over mij | À propos de moi | De sectie in het profiel met de vrijwillige vragen (representativiteit). |
| Who votes? | Wie stemt er mee? | Qui vote ? | De kop boven de vrijwillige vragen; kort en neutraal. |
| Prefer not to say | Zeg ik liever niet | Je préfère ne pas répondre | Het gangbare antwoord in Franse formulieren. |
| education: Basic / Secondary / Higher | Basis / Middelbaar / Hoger | De base / Secondaire / Supérieur | De drie ISCED-niveaus (0 tot en met 2, 3 en 4, 5 tot en met 8); "De base" en niet "Primaire", want het collège hoort in Frankrijk bij het secundair. De uitleg noemt collège, baccalauréat, CAP, BTS en grande école, nooit mbo of hbo. |
| Who voted (block) | Wie stemde mee | Qui a voté | Het blok bij de uitslag met de samenstelling van de stemmers. |
| Not filled in | Niet ingevuld | Non renseigné | Niets ingevuld, "zeg ik liever niet" of samengevoegd. |
| Smaller groups combined / Other countries combined | Kleinere groepen samen / Andere landen samen | Petits groupes regroupés / Autres pays regroupés | Groepen onder de 10 mensen, samen getoond. |
| Frozen (the totals at the end of voting) | Bevroren | Arrêté | De totalen worden één keer vastgelegd aan het eind van de stemfase en daarna niet meer gewijzigd. |


## Vervallen in stap 1o3 (5 december 2026)

Niet meer gebruiken: "Volg dit event" (nu meedoen), "Je bent bij" en "Bekijk de vraagstukken buiten dit event" (de balk is weg; één link terug), "Zelf een event organiseren?" (het verzoek is weg).

## Stap 1o4 (5 december 2026)

- Fasen in meldingen, e-mails en de samenvatting: altijd de naam van de fasebalk (Making proposals, Adjust the proposals, Voting of Voting on proposals, Summary proposal, Final vote, Follow-up), door de code tussen de aanhalingstekens van de taal gezet (T11, zie stap 1o5). Vertaal "The phase %(phase)s has started" dus zonder eigen aanhalingstekens, bijvoorbeeld de fase « Faire des propositions » zonder de tekens. Een oud publiek voorstel in het forum houdt de namen van zijn eigen fasebalk (Facts and discussion, Revise the proposal, Voting, Follow-up).
- "Headline" (pgettext "fact field"): het label boven de korte titel van een feit, één woord: Titre.
- "https://… p. 12": het voorbeeld in het lege bronveld; gebruik de gewone afkorting voor pagina (p.).

Niet meer gebruiken: "Almost there!", "Email address confirmed!" (geen uitroeptekens; nu één melding "Email address confirmed. You are now logged in."), "Title (the core)", "A short headline, at most 80 characters", "You can change your vote until voting closes.", "The phases move together for the whole event.", "Issue management".

## Stap 1o5 (5 december 2026): aanhalingstekens

- Eén soort aanhalingstekens rond namen van fasen en geciteerde titels (T11): « » avec une espace insécable à l’intérieur, par exemple « Faire des propositions ». Ze staan één keer in de catalogus, in het item met context "quotes" (`‘%(text)s’`); de code zet ze overal om de naam heen. Zet in andere vertalingen dus geen eigen aanhalingstekens rond %(phase)s, %(title)s, %(name)s, %(statement)s, %(what)s, %(snap)s, %(section)s of %(label)s.
- De toestand van het event klein onder de titel van een vraagstuk (T13): "Open until 16:00", "Open again on Saturday at 10:00", "Open from Saturday 12 December at 19:00", "The event has ended". Kort, zonder punt.

## Privacyverklaring (20 december 2026): inloggen met Google, Frankfurt

| EN | NL | FR | Waarom |
|---|---|---|---|
| signing in with Google | inloggen met Google | connexion avec Google / Si vous choisissez de vous connecter avec Google | Volgt de bestaande knop op de inlogpagina; in de privacyverklaring zowel als dienst in de lijst van dienstverleners als in de alinea over wat Google ons geeft. |
| service providers | dienstverleners | prestataires | Bestaande vertaling uit de alinea over wie gegevens verwerkt. |
| a fixed code of your Google account | een vaste code van je Google-account | code fixe de votre compte Google | De vaste id van het account bij Google, in gewone woorden; geen technische term als "ID" of "identifier". |
| in Frankfurt, inside the European Union | in Frankfurt, binnen de Europese Unie | à Francfort, dans l'Union européenne | Waar de database (Neon) en de hosting (Render) staan. Stad: Francfort (de Franse naam). |

## Aanmeldformulier, artboard 20 (21 december 2026)

| EN | NL | FR | Waarom |
|---|---|---|---|
| Take part under your own name (optional) | Onder je eigen naam meedoen (optioneel) | Participer sous votre propre nom (facultatif) | Kop boven voornaam, achternaam en LinkedIn bij het aanmelden; een ingevulde naam betekent meedoen onder die naam. |
| I am 16 or older | Ik ben 16 jaar of ouder | J'ai 16 ans ou plus | Het verplichte vinkje onder de gedragsregels; ik-vorm zoals het vinkje voor de gedragsregels. |
| Hide password | Wachtwoord verbergen | Masquer le mot de passe | Het label van het oogje als het wachtwoord zichtbaar is; tegenhanger van "Show password". |
| Choose a username. | Kies een gebruikersnaam. | Choisissez un nom d'utilisateur. | De melding onder een leeg veld gebruikersnaam; een fout formaat houdt de bestaande melding. Een leeg veld Wachtwoord bevestigen krijgt de placeholder "Repeat your password" als zin. |
