# Woordenlijst Duits (de)

De vaste Duitse vertaling van de kernbegrippen van het platform. Elke Duitse tekst (catalogus, mails, AI-prompt, landnamen) volgt deze lijst, zodat een begrip overal hetzelfde heet. Wie een begrip wil wijzigen, wijzigt het hier en daarna overal in `app/translations/de/LC_MESSAGES/messages.po`.

De Duitse vertaling is een machinevertaling (fase 1). `docs/i18n/review_de.csv` is het naleesbestand voor een Duitstalige (lees eerst "Eerst voor de nalezer" hieronder); `python i18n_review.py apply de` zet correcties daaruit terug in de catalogus.

## Eerst voor de nalezer

1. **Rolnamen.** De rolnamen zijn nu generiek mannelijk: Leser, Mitwirkender, Stimmberechtigter (ook Moderator, Senior-Moderator, Initiator). Graag per rol een neutrale en korte vorm voorstellen die op de statusladder in het profiel past (daar staan ze naast elkaar, op 320px breed nu al afgebroken als "Mitwir-kender" en "Stimm-berech-tigter"). Zonder genderster of Binnen-I; een korte zelfstandige vorm als "Mitglied" of een deelwoordvorm als "Mitwirkende" mag. Pas daarna deze tabel en de catalogus aan (zie de rijen "role:" hieronder).

## Stijlregels

- **Aanspreekvorm: du.** Overal en consequent, ook in mails en in de AI-prompt (past bij je/jij in het Nederlands). Kleine letter (du, dein, dich), zoals gebruikelijk op websites.
- **Geen genderster, geen Binnen-I, geen dubbele vormen.** Waar het kan een neutrale formulering ("alle, die abstimmen dürfen", "wer einen Vorschlag macht", "Teilnehmende"). Rolnamen zijn vaste labels (zie hieronder) en worden niet verbogen naar gender.
- **Eenvoudige taal.** Korte zinnen, op het niveau van de Nederlandse tekst. Geen ambtelijke stijl.
- **Geen lange of korte streepjes** (geen Gedankenstrich, – of —). Gebruik een komma, dubbele punt of haakjes. Een koppelteken in een samenstelling (E-Mail, Online-Fragestellung) is gewoon toegestaan. `tests/test_i18n_safety.py` bewaakt dit.
- **Niet vertalen:** "Global Union", "Global Union Forum", "Freedom for all", namen van organisaties, verdragen en standaarden (WTO, IFRS, UNCAC enzovoort).
- **Placeholders en markup ongewijzigd:** `%(name)s`, `%(num)d`, `<strong>`, `<a href="...">` blijven precies zoals in de msgid.
- **Meervoud:** Duits heeft twee vormen (`nplurals=2; plural=(n != 1)`), beide invullen.

## Kernbegrippen

| EN | NL | DE | Waarom |
|---|---|---|---|
| issue | vraagstuk | Fragestellung (Mz. Fragestellungen) | Een vraagstuk is een open vraag waarover deelnemers samen nadenken; "Fragestellung" is in Bürgerbeteiligung gangbaar en raakt die bedoeling beter dan "Thema" (te vaag) of "Problem" (te negatief). |
| proposal | voorstel | Vorschlag | Het gewone woord in Bürgerbeteiligung en Bürgerhaushalt ("Vorschläge einreichen"). |
| summary proposal | samenvattend voorstel | zusammenfassender Vorschlag | Letterlijk en direct begrijpelijk. |
| statement | stelling | These | De korte stelling van een voorstel waarover gestemd wordt; "These" is de gangbare term in debat en discussie. |
| explanation | toelichting | Erläuterung | Standaardwoord voor een toelichting bij een voorstel. |
| conversation | gesprek | Gespräch | Volgt het Nederlands; "Diskussion" is gereserveerd voor discussion (de discussiekolom). |
| discussion | discussie | Diskussion | Gangbaar, onderscheidt zich van Gespräch. |
| contribution | bijdrage | Beitrag | Gangbaar voor forumberichten. |
| fact | feit | Fakt (Mz. Fakten) | "Fakten" is gangbaar in faktenbasierte Diskussion; korter dan "Tatsache". |
| research | onderzoek | Studie | Als soort bron (naast Podcast, Nachrichtenartikel) is "Studie" in het Duits de natuurlijke term. |
| news article | nieuwsartikel | Nachrichtenartikel | Gewone term voor een krantenbericht. |
| support (steunbetuiging) | steunbetuiging, steunen | Unterstützung, unterstützen | Gangbaar bij petities en voorstellen ("Unterstützungen sammeln"). |
| quality mark | keurmerk | Gütesiegel | Het gangbare Duitse woord voor een keurmerk. |
| quality contribution | kwaliteitsbijdrage | Qualitätsbeitrag | Samenstelling, consequent met Gütesiegel. |
| ground rules (de pagina "Spelregels") | spelregels | Spielregeln | Zelfde beeld als in het Nederlands, in het Duits even gewoon voor de regels van een platform. |
| conduct rules | gedragsregels | Verhaltensregeln | De regels over gedrag in het forum (moderatie); onderscheiden van Spielregeln. |
| background page | achtergrondpagina | Hintergrundseite | Letterlijk en duidelijk. |
| objection | bezwaar | Einspruch | Gangbaar voor bezwaar tegen een beslissing; "Widerspruch" is een juridische term uit het bestuursrecht. |
| report (melding) | melding | Meldung | Een melding van een bijdrage aan de moderatie; "Meldung" is de gangbare term op platforms. |
| notification | melding (notificatie) | Benachrichtigung | In het Nederlands heet dit ook "melding"; het Duits houdt de twee uit elkaar. |
| summary (dagelijks/wekelijks) | samenvatting | Zusammenfassung | Gangbaar voor een digest-mail. |
| decision (moderatie) | beslissing, besluit | Entscheidung | Gangbaar en neutraal. |
| phase: facts and discussion | feiten en discussie | Fakten und Diskussion | Volgt de begrippen fact en discussion. |
| phase: adjusting | bijstellen | Überarbeiten | "Überarbeiten" is het gewone woord voor het bijwerken van een tekst of voorstel. |
| phase: voting | stemmen | Abstimmung | Het zelfstandig naamwoord voor de fase; werkwoord "abstimmen". |
| phase bar: Voting on proposals | Stemmen voorstellen | Abstimmung über Vorschläge | De naam van dezelfde fase zodra de eindstemming een eigen fase is (FINAL_VOTE_PHASE); wp: Abstimmung über Empfehlungen. |
| phase bar: Final vote | Eindstemming | Schlussabstimmung | De fase waarin over het samenvattende voorstel wordt gestemd (FINAL_VOTE_PHASE). |
| phase: summarising | samenvatten | Zusammenfassen | Volgt summary proposal. |
| phase: follow-up | vervolg | Weiteres Vorgehen | Wat er na de stemming met de uitkomst gebeurt; "Weiteres Vorgehen" is daarvoor de gangbare uitdrukking. |
| role: Reader | Lezer | Leser | Vaste label. |
| role: Contributor | Bijdrager | Mitwirkender | Vaste label; "Mitwirkende" is in Bürgerbeteiligung gangbaar voor wie actief bijdraagt. |
| role: Voter | Stemmer | Stimmberechtigter | Vaste label; de rol die het stemrecht heeft. "Wähler" hoort bij verkiezingen. |
| role: Moderator | Moderator | Moderator | Vaste label, ook in het Duits gangbaar. |
| role: Senior moderator | Senior moderator | Senior-Moderator | Vaste label; Duitse samenstelling met koppelteken. |
| right to vote | stemrecht | Stimmrecht | Het gewone woord. |
| follow / unfollow | volgen / ontvolgen | folgen / nicht mehr folgen | Gangbaar op platforms; "entfolgen" is spreektaal. |
| online / event | online / event | Online / Veranstaltung | "Online" is ook in het Duits gewoon; voor een event is "Veranstaltung" het neutrale woord. |
| username | gebruikersnaam | Benutzername | Het ene woord voor de naam waaronder je meedoet (@naam); nergens "Pseudonym". "Unter meinem Benutzernamen", "unter deinem Benutzernamen" (n-declinatie). |
| Former account | Voormalig account | Ehemaliges Konto | Het label dat bij een account dat er niet meer is in plaats van de naam staat; zonder @, het is geen gebruikersnaam. Zegt niet wie het account verwijderde, en is genderneutraal. |
| organiser | organisator | Veranstaltende (Person, die die Veranstaltung organisiert) | Wie een event maakt en beheert. Neutrale deelwoordvorm, zoals "Teilnehmende"; geen "Veranstalter/in" of genderster. Als los label (de pil bij je eigen events, stap 1d) "Veranstaltende". |
| New event | Nieuw event | Neue Veranstaltung | De knop in Denk mee en de titel van het formulier. |
| Everyone may vote | Iedereen mag stemmen | Alle dürfen abstimmen | De instelling op een event; neutraal, zonder "jeder". |
| Participants may add issues | Deelnemers mogen vraagstukken toevoegen | Teilnehmende dürfen Fragestellungen hinzufügen | De instelling op een event. |
| Where does the event take place? | Waar vindt het event plaats? | Wo findet die Veranstaltung statt? | De vraag boven de vorm van een event. |
| At a location / Online / At a location and online | Op een locatie / Online / Op een locatie en online | An einem Ort / Online / An einem Ort und online | De drie vormen van een event (codes location, online, hybrid). |
| Fixed since voting began. | Vastgelegd sinds het stemmen begon. | Festgelegt, seit die Abstimmung begonnen hat. | Onder het uitgeschakelde vinkje Iedereen mag stemmen. |
| For everyone | Voor iedereen | Für alle | De soort vraagstuk waar iedereen aan meedoet (niet van een event); vervangt het label "Online". |
| From events | Van events | Aus Veranstaltungen | Het filter in Denk mee. |
| Planned | Gepland | Geplant | Toestand van een event: de eerste dag is nog niet begonnen. |
| Your events | Jouw events | Deine Veranstaltungen | Het blok bovenaan Denk mee. |
| Back to the event / Go to the event | Terug naar het event / Naar het event | Zurück zur Veranstaltung / Zur Veranstaltung | De knoppen in Jouw events. Stap 1o2 (K9): "Terug naar het event" is niet meer zichtbaar, alleen de toegankelijke naam van de link in de balk ("Back to the event %(event)s"). |
| event code | eventcode | Veranstaltungscode | De code van 8 tekens in de link. |
| Do you have an event code? | Heb je een eventcode? | Hast du einen Veranstaltungscode? | Het veld in Denk mee. |
| Link to this event | Link naar dit event | Link zu dieser Veranstaltung | In de strook voor de organisator. |
| Copy link | Link kopiëren | Link kopieren | Icoonknop. |
| Copy QR code / Download QR code | QR-code kopiëren / QR-code downloaden | QR-Code kopieren / QR-Code herunterladen | Icoonknoppen. |
| Scan to take part | Scan om mee te doen | Scannen zum Mitmachen | Onder de QR-code. |
| Make a new link | Nieuwe link maken | Neuen Link erstellen | De oude link en QR-code werken daarna niet meer. |
| May organise events | Mag events organiseren | Darf Veranstaltungen organisieren | Het recht (K14) op de gebruikerspagina in het beheer; een moderator geeft het, op verzoek of zonder. |
| Send request | Verzoek indienen | Anfrage stellen | De knop onder het veld van het verzoek. Een verzoek is overal "Anfrage", "solicitud", "demande". |
| Change request | Verzoek wijzigen | Anfrage ändern | Zolang het verzoek open is. |
| Withdraw request | Verzoek intrekken | Anfrage zurückziehen | Vraagt eerst een bevestiging. |
| Allow | Toestaan | Annehmen | De knop van een moderator bij een verzoek om events te organiseren. |
| Reject | Afwijzen | Ablehnen | Idem, met een optionele reden. |
| Give the right | Recht geven | Recht erteilen | Op de gebruikerspagina, zonder verzoek. |
| Take away the right | Recht intrekken | Recht entziehen | Op de gebruikerspagina; bestaande events blijven staan. |
| Your local time: | Bij jou: | Bei dir: | De regel onder de tijden van een online of hybride event, in de tijdzone van de lezer (K16). |
| time in <city> | tijd in <stad> | Zeit in <Stadt> | Achter de tijden van een event, tussen haakjes; de stad via Babel ("Zeit in Brüssel"). |
| Copy invitation | Uitnodiging kopiëren | Einladung kopieren | De knop in de strook van de organisator (K17). |
| Invitation copied | Uitnodiging gekopieerd | Einladung kopiert | Twee seconden op de knop na het kopiëren. |
| View invitation | Uitnodiging bekijken | Einladung ansehen | Zonder JavaScript: de tekst om zelf te kopiëren. |
| Make public / No longer public | Publiek maken / Niet meer publiek | Öffentlich machen / Nicht mehr öffentlich | Na afloop, alleen de organisator (K10; vervangt "Mit allen Teilnehmenden teilen"). |
| Phase of the event | Fase van het event | Phase der Veranstaltung | De kaart op de eventpagina (K19): één fase voor alle vraagstukken. |
| All issues to <phase> | Alle vraagstukken naar <fase> | Alle Fragestellungen zu <Phase> | De knop van de organisator; de fase met haar gewone naam. |
| Voting rules | Stemregels | Abstimmungsregeln | Sinds stap 1j ook een sectie van het event (K19). |
| Settings saved. | Instellingen opgeslagen. | Einstellungen gespeichert. | De melding na Opslaan in de eventinstellingen. |
| Start voting | Het stemmen starten | Die Abstimmung starten | Titel van de bevestiging voor de stap naar Stemmen (stap 1k). |
| Yes, start voting | Ja, start het stemmen | Ja, Abstimmung starten | De knop op die bevestiging (stap 1k). |
| Delete event | Event verwijderen | Veranstaltung löschen | De sectie onderaan de eventinstellingen en de knop (stap 1m, K21). |
| Only for participants | Alleen voor deelnemers | Nur für Teilnehmende | De pil in Denk mee bij een vraagstuk van een event dat niet publiek is (stap 1n, K22). |
| publicly accessible | publiek toegankelijk | öffentlich zugänglich | "im Global Union Forum öffentlich zugänglich"; de merknaam blijft. |
| Take part in this event | Doe mee met dit event | Mach bei dieser Veranstaltung mit | Kop van het blok op de eventpagina voor een bezoeker zonder account (K18). |
| Take part | Meedoen / Doe mee | Mitmachen / Mach mit | Stap 1o3 (K24): wie de link of code met een account opent, doet mee; ook de kop van het blok voor een bezoeker zonder account. |
| Stop taking part | Niet meer meedoen | Nicht mehr mitmachen | Stap 1o3 (K24): het prullenbakje in Jouw events en de bevestiging. |
| Event code | Eventcode | Veranstaltungscode | Stap 1o3: het label van het veld op /events (T1: één of twee woorden). |
| Time in <city> | Tijd in <stad> | Zeit in <Stadt> | Stap 1o3 (T12): de tooltip van het tijdzone-icoon achter de tijd. |
| Time zone | Tijdzone | Zeitzone | Het veld bij Dagen in het eventformulier (K16); sinds 1o3 ook de toegankelijke naam van het tijdzone-icoon ("Tijdzone: <stad>"). |
| Create account | Account aanmaken | Konto anlegen | Bestaande vertaling van de aanmeldpagina; ook in het blok van K18. |
| initiator | initiatiefnemer | Initiator | Vaste label voor de rol van wie een vraagstuk start. |
| think tank | denktank | Denkfabrik | Gangbaar Duits woord. |
| moderation | moderatie | Moderation | Zelfde woord. |
| Global Union, Global Union Forum, Freedom for all | (niet vertaald) | (niet vertaald) | Merknamen en slogan. |
| AI selection | AI-selectie | KI-Auswahl | Het label op een achtergrondcijfer dat de AI uit een open bron koos. Duits gebruikt KI, niet AI. |
| About me (profile section) | Over mij | Über mich | De sectie in het profiel met de vrijwillige vragen (representativiteit). |
| Who votes? | Wie stemt er mee? | Wer stimmt mit ab? | De kop boven de vrijwillige vragen; "mit abstimmen" volgt het Nederlandse "meestemmen". |
| Prefer not to say | Zeg ik liever niet | Möchte ich nicht sagen | Het gangbare antwoord in Duitse formulieren; ich-vorm zoals het Nederlands. |
| education: Basic / Secondary / Higher | Basis / Middelbaar / Hoger | Grundbildung / Mittlere Bildung / Höhere Bildung | De drie ISCED-niveaus (0 tot en met 2, 3 en 4, 5 tot en met 8); de uitleg noemt Duitse voorbeelden (Hauptschul- of Realschulabschluss bij Grundbildung, Abitur of Lehre bij Mittlere Bildung, Fachhochschule), nooit mbo of hbo. De vraag: "Was ist die höchste Ausbildung, die du abgeschlossen hast oder gerade machst?" |
| Who voted (block) | Wie stemde mee | Wer abgestimmt hat | Het blok bij de uitslag met de samenstelling van de stemmers. |
| Not filled in | Niet ingevuld | Nicht angegeben | Niets ingevuld, "zeg ik liever niet" of samengevoegd. |
| Smaller groups combined / Other countries combined | Kleinere groepen samen / Andere landen samen | Kleinere Gruppen zusammengefasst / Andere Länder zusammen | Groepen onder de 10 mensen, samen getoond. |
| Frozen (the totals at the end of voting) | Bevroren | Festgehalten | De totalen worden één keer vastgelegd aan het eind van de stemfase en daarna niet meer gewijzigd. |


## Vervallen in stap 1o3 (5 december 2026)

Niet meer gebruiken: "Volg dit event" (nu meedoen), "Je bent bij" en "Bekijk de vraagstukken buiten dit event" (de balk is weg; één link terug), "Zelf een event organiseren?" (het verzoek is weg).

## Stap 1o4 (5 december 2026)

- Fasen in meldingen, e-mails en de samenvatting: altijd de naam van de fasebalk (Making proposals, Adjust the proposals, Voting of Voting on proposals, Summary proposal, Final vote, Follow-up), door de code tussen de aanhalingstekens van de taal gezet (T11, zie stap 1o5). Vertaal "The phase %(phase)s has started" dus zonder eigen aanhalingstekens, bijvoorbeeld de fase „Vorschläge machen“ zonder de tekens. Een oud publiek voorstel in het forum houdt de namen van zijn eigen fasebalk (Facts and discussion, Revise the proposal, Voting, Follow-up).
- "Headline" (pgettext "fact field"): het label boven de korte titel van een feit, één woord: Überschrift.
- "https://… p. 12": het voorbeeld in het lege bronveld; gebruik de gewone afkorting voor pagina (S.).

Niet meer gebruiken: "Almost there!", "Email address confirmed!" (geen uitroeptekens; nu één melding "Email address confirmed. You are now logged in."), "Title (the core)", "A short headline, at most 80 characters", "You can change your vote until voting closes.", "The phases move together for the whole event.", "Issue management".

## Stap 1o5 (5 december 2026): aanhalingstekens

- Eén soort aanhalingstekens rond namen van fasen en geciteerde titels (T11): ‚ ‘ (einfache deutsche Anführungszeichen), zum Beispiel ‚Vorschläge machen‘. Ze staan één keer in de catalogus, in het item met context "quotes" (`‘%(text)s’`); de code zet ze overal om de naam heen. Zet in andere vertalingen dus geen eigen aanhalingstekens rond %(phase)s, %(title)s, %(name)s, %(statement)s, %(what)s, %(snap)s, %(section)s of %(label)s.
- De toestand van het event klein onder de titel van een vraagstuk (T13): "Open until 16:00", "Open again on Saturday at 10:00", "Open from Saturday 12 December at 19:00", "The event has ended". Kort, zonder punt.

## Privacyverklaring (20 december 2026): inloggen met Google, Frankfurt

| EN | NL | DE | Waarom |
|---|---|---|---|
| signing in with Google | inloggen met Google | Anmelden mit Google / Wenn du dich mit Google anmeldest | Volgt de bestaande knop op de inlogpagina; in de privacyverklaring zowel als dienst in de lijst van dienstverleners als in de alinea over wat Google ons geeft. |
| service providers | dienstverleners | Dienstleister | Bestaande vertaling uit de alinea over wie gegevens verwerkt. |
| a fixed code of your Google account | een vaste code van je Google-account | fester Code deines Google-Kontos | De vaste id van het account bij Google, in gewone woorden; geen technische term als "ID" of "identifier". |
| in Frankfurt, inside the European Union | in Frankfurt, binnen de Europese Unie | in Frankfurt, innerhalb der Europäischen Union | Waar de database (Neon) en de hosting (Render) staan. Stad: Frankfurt (Duitse naam, zonder "am Main"). |

## Aanmeldformulier, artboard 20 (21 december 2026)

| EN | NL | DE | Waarom |
|---|---|---|---|
| Take part under your own name (optional) | Onder je eigen naam meedoen (optioneel) | Unter deinem eigenen Namen mitmachen (optional) | Kop boven voornaam, achternaam en LinkedIn bij het aanmelden; een ingevulde naam betekent meedoen onder die naam. |
| I am 16 or older | Ik ben 16 jaar of ouder | Ich bin 16 Jahre oder älter | Het verplichte vinkje onder de gedragsregels; ik-vorm zoals het vinkje voor de gedragsregels. |
| Hide password | Wachtwoord verbergen | Passwort verbergen | Het label van het oogje als het wachtwoord zichtbaar is; tegenhanger van "Show password". |
| Choose a username. | Kies een gebruikersnaam. | Wähle einen Benutzernamen. | De melding onder een leeg veld gebruikersnaam; een fout formaat houdt de bestaande melding. Een leeg veld Wachtwoord bevestigen krijgt de placeholder "Repeat your password" als zin. |
