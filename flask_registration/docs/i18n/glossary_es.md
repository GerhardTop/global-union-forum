# Woordenlijst Spaans (es)

De vaste Spaanse vertaling van de kernbegrippen van het platform. Elke Spaanse tekst (catalogus, mails, AI-prompt, landnamen) volgt deze lijst, zodat een begrip overal hetzelfde heet. Wie een begrip wil wijzigen, wijzigt het hier en daarna overal in `app/translations/es/LC_MESSAGES/messages.po`.

De Spaanse vertaling is een machinevertaling (fase 1). `docs/i18n/review_es.csv` is het naleesbestand voor een Spaanstalige (lees eerst "Eerst voor de nalezer" hieronder); `python i18n_review.py apply es` zet correcties daaruit terug in de catalogus.

## Eerst voor de nalezer

1. **Rolnamen.** Waar het kon, is de rolnaam een vorm die voor iedereen gelijk is: Participante (Bijdrager) en Votante (Stemmer). Lector, Moderador, Moderador sénior en Promotor zijn generiek mannelijk. Graag een neutrale en korte vorm voorstellen die op de statusladder in het profiel past, zonder @, x of e.
2. **"Cuestión" voor vraagstuk.** Gekozen omdat het een open vraag is waarover men samen nadenkt; "tema" is te vaag, "problema" te negatief. Is "cuestión" (mv. "cuestiones") natuurlijk als naam van een onderdeel van het platform ("Iniciar una cuestión")?
3. **"Promotor" voor initiatiefnemer.** De gangbare term voor wie een burgerinitiatief start. Alternatief: "iniciador".
4. **"Contribución" voor bijdrage.** Gekozen omdat het in Spanje en Latijns-Amerika even gewoon is ("aportación" is Spaans, "aporte" Latijns-Amerikaans).
5. **Afkortingen van organisaties** staan in de Spaanse vorm (OMC, OMA, GAFI, OIT, OMS, UIT, OACI, OMI, NIIF, CNUCC, CMNUCC; ONU, OCDE), behalve IASB en Codex Alimentarius. Klopt dat overal in het manifest?
6. **Losse woordkeuzes om na te lopen:** "Juego limpio" (fairness, een kwaliteitscriterium), "cabildeo" (lobby), "Recuento provisional" (tussenstand van een stemming), "Prompt utilizado", "Afiliación" (lidmaatschap), "Quiénes somos" (menu Over ons), maandafkortingen zonder punt ("ene", "sept").
7. **Generiek mannelijk waar het lastig was:** onder meer "reportado", "movido", "oculto" in statuslabels, "el autor" in moderatieteksten. Waar mogelijk is de zin om het account of de persoon heen gebouwd ("Tu cuenta está suspendida").

## Stijlregels

- **Aanspreekvorm: tú.** Overal en consequent, ook in mails en in de AI-prompt (past bij je/jij in het Nederlands). Geen usted, geen vosotros: meervoud is "ustedes" waar het echt nodig is, maar meestal is een zin in het enkelvoud of onpersoonlijk beter.
- **Neutraal internationaal Spaans.** Geen streekwoorden; woorden die in Spanje en Latijns-Amerika even gewoon zijn (contraseña, correo electrónico, iniciar sesión, en línea).
- **Geen inclusieve schrijfwijzen** (geen @, x of e). Waar het kan een neutrale formulering ("quienes votan", "las personas que participan"). Rolnamen zijn vaste labels (zie hieronder).
- **Eenvoudige taal.** Korte zinnen, op het niveau van de Nederlandse tekst. Geen ambtelijke stijl.
- **Geen lange of korte streepjes** (geen raya, – of —). Gebruik een komma, dubbele punt of haakjes. Een koppelteken in een samenstelling is gewoon toegestaan. `tests/test_i18n_safety.py` bewaakt dit.
- **Leestekens:** ¿ en ¡ aan het begin van een vraag of uitroep. Aanhalingstekens zoals in de msgid ("...").
- **Niet vertalen:** "Global Union", "Global Union Forum", "Freedom for all", namen van organisaties, verdragen en standaarden (WTO, IFRS, UNCAC enzovoort).
- **Placeholders en markup ongewijzigd:** `%(name)s`, `%(num)d`, `<strong>`, `<a href="...">` blijven precies zoals in de msgid.
- **Meervoud:** Spaans heeft twee vormen (`nplurals=2; plural=(n != 1)`), beide invullen.

## Kernbegrippen

| EN | NL | ES | Waarom |
|---|---|---|---|
| issue | vraagstuk | cuestión (mv. cuestiones) | Een open vraag waarover deelnemers samen nadenken; "tema" is te vaag, "problema" te negatief. |
| proposal | voorstel | propuesta | Het gewone woord in burgerparticipatie ("presentar propuestas"). |
| summary proposal | samenvattend voorstel | propuesta de síntesis | Het voorstel dat de uitkomst samenvat; "síntesis" is daarvoor het gangbare woord. |
| statement | stelling | afirmación (v.) | De korte stelling van een voorstel waarover gestemd wordt; neutraal en duidelijk. Vrouwelijk: "la afirmación", "revisada", "fija". |
| explanation | toelichting | explicación | Standaardwoord voor een toelichting bij een voorstel. |
| conversation | gesprek | conversación | Volgt het Nederlands; "debate" is gereserveerd voor discussion (de discussiekolom). |
| discussion | discussie | debate | "Discusión" kan als ruzie klinken; "debate" is de gewone term voor een inhoudelijke discussie. |
| contribution | bijdrage | contribución | Even gewoon in Spanje en Latijns-Amerika. |
| fact | feit | hecho | Gangbaar ("basado en hechos"). |
| research | onderzoek | estudio | Als soort bron (naast pódcast, noticia) is "estudio" de natuurlijke term. |
| news article | nieuwsartikel | noticia | Gewone term voor een krantenbericht. |
| support (steunbetuiging) | steunbetuiging, steunen | apoyo, apoyar | Gangbaar bij petities en voorstellen ("reunir apoyos"). |
| quality mark | keurmerk | sello de calidad | Het gangbare Spaanse woord voor een keurmerk. |
| quality contribution | kwaliteitsbijdrage | contribución de calidad | Consequent met sello de calidad en contribución. |
| ground rules (de pagina "Spelregels") | spelregels | reglas del juego | Zelfde beeld als in het Nederlands, in het Spaans even gewoon. |
| conduct rules | gedragsregels | normas de conducta | De regels over gedrag in het forum (moderatie); onderscheiden van reglas del juego. |
| background page | achtergrondpagina | página de contexto | "Contexto" is het gewone woord voor achtergrond bij een onderwerp. |
| objection | bezwaar | objeción | Bezwaar tegen een beslissing van de moderatie; "recurso" is juridisch. |
| report (melding) | melding | reporte (m.), reportar | Een melding van een bijdrage aan de moderatie. Mannelijk: "el reporte", "reportes abiertos"; status "reportado". Niet "denuncia" (te juridisch). |
| notification | melding (notificatie) | notificación | In het Nederlands heet dit ook "melding"; het Spaans houdt de twee uit elkaar. |
| summary (dagelijks/wekelijks) | samenvatting | resumen | Gangbaar voor een digest-mail. |
| decision (moderatie) | beslissing, besluit | decisión | Gangbaar en neutraal. |
| phase: facts and discussion | feiten en discussie | Hechos y debate | Volgt de begrippen fact en discussion. |
| phase: adjusting | bijstellen | Revisión | Het gewone woord voor het bijwerken van een voorstel. |
| phase: voting | stemmen | Votación | Het zelfstandig naamwoord voor de fase; werkwoord "votar". |
| phase bar: Voting on proposals | Stemmen voorstellen | Votación de propuestas | De naam van dezelfde fase zodra de eindstemming een eigen fase is (FINAL_VOTE_PHASE); wp: Votación de recomendaciones. |
| phase bar: Final vote | Eindstemming | Votación final | De fase waarin over het samenvattende voorstel wordt gestemd (FINAL_VOTE_PHASE). |
| phase: summarising | samenvatten | Síntesis | Volgt summary proposal. |
| phase: follow-up | vervolg | Seguimiento | Wat er na de stemming met de uitkomst gebeurt. |
| role: Reader | Lezer | Lector | Vaste label. |
| role: Contributor | Bijdrager | Participante | Vaste label; voor iedereen dezelfde vorm, en kort. |
| role: Voter | Stemmer | Votante | Vaste label; voor iedereen dezelfde vorm. |
| role: Moderator | Moderator | Moderador | Vaste label. |
| role: Senior moderator | Senior moderator | Moderador sénior | Vaste label. |
| right to vote | stemrecht | derecho a voto | Het gewone woord. |
| follow / unfollow | volgen / ontvolgen | seguir / dejar de seguir | Gangbaar op platforms. |
| online / event | online / event | en línea / evento | "En línea" is neutraal internationaal; "evento" voor een bijeenkomst op een plek. |
| username | gebruikersnaam | nombre de usuario | Het ene woord voor de naam waaronder je meedoet (@naam); nergens "seudónimo". Met het voorzetsel "con": "con tu nombre de usuario". |
| Former account | Voormalig account | Cuenta antigua | Het label dat bij een account dat er niet meer is in plaats van de naam staat; zonder @, het is geen gebruikersnaam. Zegt niet wie het account verwijderde, en is genderneutraal. |
| organiser | organisator | persona organizadora | Wie een event maakt en beheert. Neutraal, zonder "organizador/a"; in een zin ook "quien organiza". |
| New event | Nieuw event | Nuevo evento | De knop in Denk mee en de titel van het formulier. |
| Everyone may vote | Iedereen mag stemmen | Todos pueden votar | De instelling op een event. |
| Participants may add issues | Deelnemers mogen vraagstukken toevoegen | Los participantes pueden añadir cuestiones | De instelling op een event; "participante" is in het enkelvoud genderneutraal. |
| Where does the event take place? | Waar vindt het event plaats? | ¿Dónde tiene lugar el evento? | De vraag boven de vorm van een event. |
| At a location / Online / At a location and online | Op een locatie / Online / Op een locatie en online | En un lugar / En línea / En un lugar y en línea | De drie vormen van een event (codes location, online, hybrid). |
| Fixed since voting began. | Vastgelegd sinds het stemmen begon. | Fijado desde que empezó la votación. | Onder het uitgeschakelde vinkje Iedereen mag stemmen. |
| For everyone | Voor iedereen | Para todos | De soort vraagstuk waar iedereen aan meedoet (niet van een event); vervangt het label "Online". |
| From events | Van events | De eventos | Het filter in Denk mee. |
| Planned | Gepland | Previsto | Toestand van een event: de eerste dag is nog niet begonnen. |
| Your events | Jouw events | Tus eventos | Het blok bovenaan Denk mee. |
| Back to the event / Go to the event | Terug naar het event / Naar het event | Volver al evento / Ir al evento | De knoppen in Jouw events. Stap 1o2 (K9): "Terug naar het event" is niet meer zichtbaar, alleen de toegankelijke naam van de link in de balk ("Back to the event %(event)s"). |
| event code | eventcode | código del evento | De code van 8 tekens in de link. |
| Do you have an event code? | Heb je een eventcode? | ¿Tienes un código de evento? | Het veld in Denk mee. |
| Link to this event | Link naar dit event | Enlace a este evento | In de strook voor de organisator. |
| Copy link | Link kopiëren | Copiar enlace | Icoonknop. |
| Copy QR code / Download QR code | QR-code kopiëren / QR-code downloaden | Copiar código QR / Descargar código QR | Icoonknoppen. |
| Scan to take part | Scan om mee te doen | Escanea para participar | Onder de QR-code. |
| Make a new link | Nieuwe link maken | Crear un enlace nuevo | De oude link en QR-code werken daarna niet meer. |
| May organise events | Mag events organiseren | Puede organizar eventos | Het recht (K14) op de gebruikerspagina in het beheer; een moderator geeft het, op verzoek of zonder. |
| Send request | Verzoek indienen | Enviar la solicitud | De knop onder het veld van het verzoek. Een verzoek is overal "Anfrage", "solicitud", "demande". |
| Change request | Verzoek wijzigen | Modificar la solicitud | Zolang het verzoek open is. |
| Withdraw request | Verzoek intrekken | Retirar la solicitud | Vraagt eerst een bevestiging. |
| Allow | Toestaan | Aceptar | De knop van een moderator bij een verzoek om events te organiseren. |
| Reject | Afwijzen | Rechazar | Idem, met een optionele reden. |
| Give the right | Recht geven | Dar el derecho | Op de gebruikerspagina, zonder verzoek. |
| Take away the right | Recht intrekken | Retirar el derecho | Op de gebruikerspagina; bestaande events blijven staan. |
| Your local time: | Bij jou: | En tu zona horaria: | De regel onder de tijden van een online of hybride event, in de tijdzone van de lezer (K16). |
| time in <city> | tijd in <stad> | hora de <ciudad> | Achter de tijden van een event, tussen haakjes; de stad via Babel. |
| Copy invitation | Uitnodiging kopiëren | Copiar invitación | De knop in de strook van de organisator (K17). |
| Invitation copied | Uitnodiging gekopieerd | Invitación copiada | Twee seconden op de knop na het kopiëren. |
| View invitation | Uitnodiging bekijken | Ver invitación | Zonder JavaScript: de tekst om zelf te kopiëren. |
| Make public / No longer public | Publiek maken / Niet meer publiek | Hacer público / Dejar de ser público | Na afloop, alleen de organisator (K10; vervangt "Compartir con todos los participantes"). |
| Phase of the event | Fase van het event | Fase del evento | De kaart op de eventpagina (K19): één fase voor alle vraagstukken. |
| All issues to <phase> | Alle vraagstukken naar <fase> | Todas las cuestiones a <fase> | De knop van de organisator; de fase met haar gewone naam. |
| Voting rules | Stemregels | Reglas de votación | Sinds stap 1j ook een sectie van het event (K19). |
| Settings saved. | Instellingen opgeslagen. | Configuración guardada. | De melding na Opslaan in de eventinstellingen. |
| Start voting | Het stemmen starten | Iniciar la votación | Titel van de bevestiging voor de stap naar Stemmen (stap 1k). |
| Yes, start voting | Ja, start het stemmen | Sí, iniciar la votación | De knop op die bevestiging (stap 1k). |
| Delete event | Event verwijderen | Eliminar el evento | De sectie onderaan de eventinstellingen en de knop (stap 1m, K21). |
| Only for participants | Alleen voor deelnemers | Solo para participantes | De pil in Denk mee bij een vraagstuk van een event dat niet publiek is (stap 1n, K22). |
| publicly accessible | publiek toegankelijk | de acceso público | "de acceso público en el Global Union Forum"; de merknaam blijft. |
| Take part in this event | Doe mee met dit event | Participa en este evento | Kop van het blok op de eventpagina voor een bezoeker zonder account (K18). |
| Take part | Meedoen / Doe mee | Participar / Participa | Stap 1o3 (K24): wie de link of code met een account opent, doet mee; ook de kop van het blok voor een bezoeker zonder account. |
| Stop taking part | Niet meer meedoen | Dejar de participar | Stap 1o3 (K24): het prullenbakje in Jouw events en de bevestiging. |
| Event code | Eventcode | Código del evento | Stap 1o3: het label van het veld op /events (T1: één of twee woorden). |
| Time in <city> | Tijd in <stad> | Hora de <ciudad> | Stap 1o3 (T12): de tooltip van het tijdzone-icoon achter de tijd. |
| Time zone | Tijdzone | Zona horaria | Het veld bij Dagen in het eventformulier (K16); sinds 1o3 ook de toegankelijke naam van het tijdzone-icoon ("Tijdzone: <stad>"). |
| Create account | Account aanmaken | Crear cuenta | Bestaande vertaling van de aanmeldpagina; ook in het blok van K18. |
| initiator | initiatiefnemer | Promotor | Vaste label voor wie een cuestión start; de gangbare term bij burgerinitiatieven. |
| think tank | denktank | laboratorio de ideas | De door de RAE aanbevolen term. |
| moderation | moderatie | moderación | Zelfde woord. |
| Global Union, Global Union Forum, Freedom for all | (niet vertaald) | (niet vertaald) | Merknamen en slogan. |
| AI selection | AI-selectie | Selección por IA | Het label op een achtergrondcijfer dat de AI uit een open bron koos; IA is de gewone Spaanse afkorting. |
| About me (profile section) | Over mij | Sobre mí | De sectie in het profiel met de vrijwillige vragen (representativiteit). |
| Who votes? | Wie stemt er mee? | ¿Quién vota? | De kop boven de vrijwillige vragen; kort en neutraal. |
| Prefer not to say | Zeg ik liever niet | Prefiero no decirlo | Het gangbare antwoord in Spaanstalige formulieren. |
| education: Basic / Secondary / Higher | Basis / Middelbaar / Hoger | Básica / Media / Superior | De drie ISCED-niveaus (0 tot en met 2, 3 en 4, 5 tot en met 8), zoals "educación básica, media, superior"; de uitleg noemt "secundaria completa" en formación profesional (niet "bachillerato": dat betekent per land iets anders), nooit mbo of hbo. |
| Who voted (block) | Wie stemde mee | Quién votó | Het blok bij de uitslag met de samenstelling van de stemmers. |
| Not filled in | Niet ingevuld | Sin respuesta | Niets ingevuld, "zeg ik liever niet" of samengevoegd. |
| Smaller groups combined / Other countries combined | Kleinere groepen samen / Andere landen samen | Grupos pequeños agrupados / Otros países juntos | Groepen onder de 10 mensen, samen getoond. |
| Frozen (the totals at the end of voting) | Bevroren | Fijado | De totalen worden één keer vastgelegd aan het eind van de stemfase en daarna niet meer gewijzigd. |


## Vervallen in stap 1o3 (5 december 2026)

Niet meer gebruiken: "Volg dit event" (nu meedoen), "Je bent bij" en "Bekijk de vraagstukken buiten dit event" (de balk is weg; één link terug), "Zelf een event organiseren?" (het verzoek is weg).

## Stap 1o4 (5 december 2026)

- Fasen in meldingen, e-mails en de samenvatting: altijd de naam van de fasebalk (Making proposals, Adjust the proposals, Voting of Voting on proposals, Summary proposal, Final vote, Follow-up), door de code tussen de aanhalingstekens van de taal gezet (T11, zie stap 1o5). Vertaal "The phase %(phase)s has started" dus zonder eigen aanhalingstekens, bijvoorbeeld de fase «Hacer propuestas» zonder de tekens. Een oud publiek voorstel in het forum houdt de namen van zijn eigen fasebalk (Facts and discussion, Revise the proposal, Voting, Follow-up).
- "Headline" (pgettext "fact field"): het label boven de korte titel van een feit, één woord: Titular.
- "https://… p. 12": het voorbeeld in het lege bronveld; gebruik de gewone afkorting voor pagina (p.).

Niet meer gebruiken: "Almost there!", "Email address confirmed!" (geen uitroeptekens; nu één melding "Email address confirmed. You are now logged in."), "Title (the core)", "A short headline, at most 80 characters", "You can change your vote until voting closes.", "The phases move together for the whole event.", "Issue management".

## Stap 1o5 (5 december 2026): aanhalingstekens

- Eén soort aanhalingstekens rond namen van fasen en geciteerde titels (T11): « » (comillas angulares, sin espacios), por ejemplo «Hacer propuestas». Ze staan één keer in de catalogus, in het item met context "quotes" (`‘%(text)s’`); de code zet ze overal om de naam heen. Zet in andere vertalingen dus geen eigen aanhalingstekens rond %(phase)s, %(title)s, %(name)s, %(statement)s, %(what)s, %(snap)s, %(section)s of %(label)s.
- De toestand van het event klein onder de titel van een vraagstuk (T13): "Open until 16:00", "Open again on Saturday at 10:00", "Open from Saturday 12 December at 19:00", "The event has ended". Kort, zonder punt.

## Privacyverklaring (20 december 2026): inloggen met Google, Frankfurt

| EN | NL | ES | Waarom |
|---|---|---|---|
| signing in with Google | inloggen met Google | inicio de sesión con Google / Si eliges iniciar sesión con Google | Volgt de bestaande knop op de inlogpagina; in de privacyverklaring zowel als dienst in de lijst van dienstverleners als in de alinea over wat Google ons geeft. |
| service providers | dienstverleners | proveedores de servicios | Bestaande vertaling uit de alinea over wie gegevens verwerkt. |
| a fixed code of your Google account | een vaste code van je Google-account | código fijo de tu cuenta de Google | De vaste id van het account bij Google, in gewone woorden; geen technische term als "ID" of "identifier". |
| in Frankfurt, inside the European Union | in Frankfurt, binnen de Europese Unie | en Fráncfort, dentro de la Unión Europea | Waar de database (Neon) en de hosting (Render) staan. Stad: Fráncfort (de gangbare Spaanse naam, met accent). |

## Aanmeldformulier, artboard 20 (21 december 2026)

| EN | NL | ES | Waarom |
|---|---|---|---|
| Take part under your own name (optional) | Onder je eigen naam meedoen (optioneel) | Participa con tu propio nombre (opcional) | Kop boven voornaam, achternaam en LinkedIn bij het aanmelden; een ingevulde naam betekent meedoen onder die naam. |
| I am 16 or older | Ik ben 16 jaar of ouder | Tengo 16 años o más | Het verplichte vinkje onder de gedragsregels; ik-vorm zoals het vinkje voor de gedragsregels. |
| Hide password | Wachtwoord verbergen | Ocultar contraseña | Het label van het oogje als het wachtwoord zichtbaar is; tegenhanger van "Show password". |
| Choose a username. | Kies een gebruikersnaam. | Elige un nombre de usuario. | De melding onder een leeg veld gebruikersnaam; een fout formaat houdt de bestaande melding. Een leeg veld Wachtwoord bevestigen krijgt de placeholder "Repeat your password" als zin. |
