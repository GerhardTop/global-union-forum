# Woordenlijst Italiaans (it)

De vaste Italiaanse vertaling van de kernbegrippen van het platform. Elke Italiaanse tekst (catalogus, mails, AI-prompt, landnamen, de voorbeeldvraagstukken van Wikipolitics) volgt deze lijst, zodat een begrip overal hetzelfde heet. Wie een begrip wil wijzigen, wijzigt het hier en daarna overal in `app/translations/it/LC_MESSAGES/messages.po` (en in `app/brands/wp/translations/it/`).

De taal is het Italiaans van Italië. Babel maakt datums en getallen op met `it` (dat is het Italiaans van Italië; geen regiocode nodig).

De Italiaanse vertaling is een machinevertaling (januari 2027). `docs/i18n/review_it.csv` is het naleesbestand voor een Italiaanstalige (lees eerst "Eerst voor de nalezer" hieronder); `python i18n_review.py apply it` zet correcties daaruit terug in de catalogus.

## Eerst voor de nalezer

1. **Aanspreekvorm: tu.** Overal de tweede persoon enkelvoud (tu puoi, il tuo account, scrivi, clicca, condividi), ook in mails en in de privacyverklaring (besluit Gerhard). Op Italiaanse sites van de overheid is «Lei» of de onpersoonlijke vorm gebruikelijk, op platforms en apps tu. Klinkt tu ergens te familiair, vooral in de mails en de privacyverklaring?
2. **questione voor vraagstuk** (vast, besluit Gerhard). Een vraagstuk is een open vraag of probleem waarover deelnemers samen nadenken, in vaste fasen. Klinkt «Avvia una questione» natuurlijk, of is «Apri una questione» of «Proponi una questione» beter?
3. **affermazione voor stelling.** De korte tekst van een voorstel waarover gestemd wordt, naast «spiegazione» (toelichting). Alternatieven: «tesi» (klinkt ook als afstudeerscriptie), «enunciato». Wat is het duidelijkst?
4. **Rolnamen en gender.** Lettore, Contributore, Votante, Moderatore, Moderatore senior, Promotore: generiek mannelijk als vaste labels, behalve Votante (voor iedereen gelijk). Graag per rol een neutrale en korte vorm voorstellen die op de statusladder in het profiel past (naast elkaar, op 320 pixels); geen schuine streep (Lettore/trice), geen schwa (ə) of asterisk. Is «Contributore» gangbaar genoeg, of is «Autore» of «Partecipante attivo» beter?
5. **Neutraal formuleren en de overeenstemming van het deelwoord.** In het Italiaans verbuigt een voltooid deelwoord met «essere» en een bijvoeglijk naamwoord over de lezer naar gender («sei registrato», «sei sicuro?», «benvenuto»). De vertaling herschrijft zulke zinnen: «Ti diamo il benvenuto», «Ciao di nuovo», «Vuoi davvero eliminare...?», «La registrazione è completata», «Hai effettuato l'accesso» (met «avere», dus zonder overeenstemming). Ook «chi partecipa» in plaats van «i partecipanti», «chiunque» in plaats van «tutti», «la moderazione» in plaats van «il moderatore», «l'organizzazione» voor de organisator. Graag melden waar dat stijf klinkt of waar toch een mannelijke vorm is blijven staan.
6. **Pensa con noi voor Denk mee.** Het menu-item en de oproep. Past het in het menu, en klinkt het als een uitnodiging en niet als reclame? Alternatief: «Partecipa» (maar dat is ook de knop Take part).
7. **Losse woordkeuzes om na te lopen:** «segnalazione» (melding aan de moderatie) naast «notifica» (melding als notificatie), «contestazione» (bezwaar, en het betwisten van een feit), «marchio di qualità» (keurmerk; of «bollino di qualità»?), «dati di contesto» (achtergrondcijfers), «proposta di sintesi» (samenvattend voorstel), «Seguito» (vervolg; of «Follow-up», dat in het Italiaans ook gangbaar is?), «Ex account» (voormalig account), «Promotore» (initiatiefnemer), «In presenza» (op een locatie), «Inquadra il codice» (onder de QR-code).
8. **Opleiding.** Istruzione di base (fino alla scuola secondaria di primo grado, la «licenza media»), istruzione secondaria (scuola secondaria di secondo grado: liceo, istituto tecnico o professionale; anche IeFP), istruzione terziaria (università, AFAM, ITS Academy: laurea, laurea magistrale, dottorato). «Istruzione superiore» is vermeden, omdat «le superiori» in de spreektaal de middelbare school is. Kloppen de voorbeelden voor Italië?
9. **raccomandazione bij Wikipolitics** (vast, besluit Gerhard). In het Italiaans heeft «raccomandazione» ook de bijklank van voorspraak of vriendjespolitiek («avere una raccomandazione»). Is dat in de context van een burgerberaad een probleem?

## Stijlregels

- **Aanspreekvorm: tu.** De tweede persoon enkelvoud in elke zin, ook in mails en in de AI-prompt (past bij je/jij in het Nederlands): tu puoi, il tuo account, il tuo profilo. Een opdracht in de tu-vorm: scrivi, clicca, condividi, scegli. Het voornaamwoord «tu» zelf meestal weglaten (Italiaans laat het weg: «Puoi cambiarlo»). Een ontkende opdracht met de infinitief: «Non condividere la password».
- **Knoppen: de tu-imperatief; labels: een zelfstandig naamwoord**, zoals op Italiaanse sites en apps gebruikelijk. Knoppen: Salva, Invia, Vota, Condividi, Elimina, Annulla, Accedi, Esci. Labels, koppen en velden als zelfstandig naamwoord (Nome utente, Password, Fuso orario). Alleen het eerste woord met een hoofdletter (Regole di partecipazione, Crea account), zoals in het Italiaans gebruikelijk.
- **Geen genderwoorden waar het kan.** Neutraal formuleren: «la persona», «chi ...», «chiunque», «le persone», «tutte le persone», «chi partecipa», «la moderazione», «l'organizzazione». Woorden op -ante en -ente zijn voor iedereen gelijk (votante, partecipante, utente, proponente), maar hun lidwoord niet: zonder lidwoord waar het kan («Partecipanti: 12»). Geen schuine strepen, haakjes of dubbele vormen («Benvenuto/a», «il/la partecipante», «tutti/e»), geen schwa of asterisk: herschrijf de zin. Let op het voltooid deelwoord met «essere» (zie de nalezer, punt 5): liever «avere» of een zelfstandig naamwoord. Een rolnaam zonder neutrale vorm blijft een vaste label in de mannelijke vorm (zie de tabel) en wordt in een zin zo mogelijk vermeden.
- **Eenvoudige taal.** Korte zinnen, op het niveau van de Nederlandse tekst. Geen burocratese («qualora», «mediante», «ai sensi di», «previo»), geen lange bijzinnen.
- **Spelling.** Accenten goed: è (is), più, così, perché, poiché, né (met accent aigu); de hoofdletter È (niet E'). Een gewone rechte apostrof in vertalingen (l'evento, un'altra), zoals op Italiaanse sites; Babel-namen houden hun eigen apostrof (Costa d’Avorio). Leenwoorden zoals in het gewone Italiaans: account, password, link, email (ook «e-mail»), online, podcast, think tank (onveranderlijk, zonder -s in het meervoud: i think tank, gli account, i link).
- **Lidwoord en samentrekking.** Het Italiaans verandert het lidwoord en het voorzetsel met het volgende woord: l'evento, lo spazio, gli eventi, un'idea; della questione, nella discussione, dell'evento, sull'account. Een placeholder krijgt daarom geen vast lidwoord of samengetrokken voorzetsel uit de vertaling (zie Landnamen); schrijf de zin zo dat hij voor elke waarde klopt, zo nodig met de naam achter een dubbele punt («Evento: %(name)s»). Let ook op «a» en «ad» voor een klinker: liever een vorm die niet verandert («Ora di %(city)s»).
- **Geen lange of korte streepjes** (U+2013, U+2014 en U+2015). Gebruik een komma, dubbele punt of haakjes. Een koppelteken in een woord (e-mail, Congo-Brazzaville) is gewoon toegestaan. `tests/test_i18n_safety.py` bewaakt dit.
- **Aanhalingstekens:** rond namen van fasen en titels zet de code « » (msgctxt `quotes`, `«%(text)s»`, zonder spatie binnen de tekens, T11). Zet ze niet zelf in een vertaling rond `%(phase)s`, `%(title)s`, `%(name)s`, `%(statement)s`, `%(what)s`, `%(snap)s`, `%(section)s` of `%(label)s`. Aanhalingstekens in HTML-attributen (`href="..."`) blijven gewone rechte aanhalingstekens.
- **Getallen en datums zoals in Italië**, opgemaakt door Babel (`it`): 1.234,5 en 1.234.567,5 (een punt voor de duizendtallen, een komma voor de decimalen); 8 dicembre 2026, martedì 8 dicembre 2026 (maanden en dagen met een kleine letter); 19:00, «alle 19:00», «dalle 10:00 alle 16:00». Een vertaling zet geen eigen datumvolgorde. Rangtelwoorden als 1º, 2ª of voluit.
- **Niet vertalen:** "Global Union", "Global Union Forum", "Freedom for all", namen van organisaties, verdragen en standaarden; afkortingen in hun gangbare Italiaanse vorm (OMC voor WTO, OIL voor ILO, OMS voor WHO, ONU voor VN, OCSE voor OESO, UE voor EU, IA voor AI, GDPR voor AVG, zoals in Italië gebruikelijk; IFRS en UNFCCC blijven).
- **Placeholders en markup ongewijzigd:** `%(name)s`, `%(num)d`, `<strong>`, `<a href="...">` blijven precies zoals in de msgid. Een taalnaam is in het Italiaans mannelijk en met een kleine letter (l'inglese, il tedesco, lo spagnolo); omdat het lidwoord per taal verschilt (dall'inglese, dal tedesco, dallo spagnolo), zet de vertaling een vorm zonder lidwoord: «in %(language)s» («Originale in inglese»).
- **Lidwoord en geslacht bij een placeholder:** zelfstandige naamwoorden om een placeholder heen (la questione, la proposta, il contributo, l'evento) bepalen het geslacht van het bijvoeglijk naamwoord en het deelwoord in de zin. Let op: «contributo» is mannelijk, «proposta» en «questione» vrouwelijk.
- **Meervoud:** Italiaans heeft twee vormen (`nplurals=2; plural=(n != 1)`), beide invullen; 0 is meervoud (0 contributi).
- **Voorbeelden van Italië, niet van Nederland:** geen mbo of hbo, geen Nederlandse plaatsnamen of namen in een voorbeeld waar de msgid een algemeen voorbeeld geeft. Een voorbeeldnaam wordt een Italiaanse naam (Giulia Rossi, Marco Bianchi; gebruikersnaam @giulia.rossi), een voorbeeldplaats een Italiaanse plaats (Roma, Milano, Bologna, Napoli, Torino). Opleiding met Italiaanse namen (scuola primaria, scuola secondaria di primo grado, scuola secondaria di secondo grado, università, ITS).

## Kernbegrippen

| EN | NL | IT | Waarom |
|---|---|---|---|
| issue | vraagstuk | questione (mv. questioni) | Vast, besluit Gerhard. Een open vraag waarover samen nagedacht wordt; vrouwelijk (la questione). Starten: «Avvia una questione» (zie de nalezer, punt 2). |
| proposal | voorstel | proposta | Het gewone woord in partecipazione civica en bilancio partecipativo; vrouwelijk. |
| summary proposal | samenvattend voorstel | proposta di sintesi | «Sintesi» is het gewone woord voor een samenvatting van standpunten; kort genoeg voor de fasebalk. |
| statement | stelling | affermazione | De korte tekst van een voorstel waarover gestemd wordt; zie de nalezer, punt 3. |
| explanation | toelichting | spiegazione | Standaardwoord; «motivazione» klinkt als een verantwoording. |
| conversation | gesprek | conversazione | De forumpagina; onderscheiden van discussion. |
| discussion | discussie | discussione | De discussiekolom bij een vraagstuk (wp: dialogo); vrouwelijk. |
| contribution | bijdrage | contributo (mv. contributi) | Gangbaar voor een bericht in een gesprek; mannelijk (il contributo). «Post» is een bericht op sociale media. |
| fact | feit | fatto | Gangbaar. |
| research | onderzoek | studio | Als soort bron (naast podcast, notizia) de natuurlijke term; «ricerca» in lopende tekst mag. |
| news article | nieuwsartikel | notizia | Het gewone woord; «articolo di giornale» waar het om een krant gaat. |
| support (steunbetuiging) | steunbetuiging, steunen | sostegno, sostenere | Gangbaar bij petities en voorstellen. |
| quality mark | keurmerk | marchio di qualità | Het gangbare woord voor een keurmerk; «bollino di qualità» is informeler (zie de nalezer). |
| quality contribution | kwaliteitsbijdrage | contributo di qualità | Een bijdrage met het marchio di qualità; consequent. |
| ground rules (de pagina "Spelregels") | spelregels | regole di partecipazione | De regels van het platform; «regole del gioco» klinkt speels als paginatitel. |
| conduct rules | gedragsregels | regole di comportamento | De regels over gedrag (moderatie); onderscheiden van regole di partecipazione. «Codice di condotta» klinkt als een bedrijfsdocument. |
| background page | achtergrondpagina | pagina di contesto | «Contesto» is het woord voor achtergrond bij nieuws. |
| background figures | achtergrondcijfers | dati di contesto | Grafieken met cijfers uit open bronnen; volgt pagina di contesto. |
| objection | bezwaar | contestazione, contestare | Bezwaar tegen een beslissing van de moderatie; ook het betwisten van een feit («contestare un fatto», «fatti contestati»), één woord voor beide. |
| report (melding) | melding | segnalazione, segnalare | Een melding van een bijdrage aan de moderatie; «Segnala» is de knop op Italiaanse platforms. |
| notification | melding (notificatie) | notifica (mv. notifiche) | Het belletje en de pagina Meldingen; Italiaans houdt de twee meldingen uit elkaar. |
| summary (dagelijks/wekelijks) | samenvatting | riepilogo (riepilogo giornaliero, riepilogo settimanale) | De mail met een overzicht; «sintesi» is voor het voorstel. |
| decision (moderatie) | beslissing, besluit | decisione | Neutraal en gewoon. |
| phase bar: Making proposals | Voorstellen maken | Fare proposte | Fasebalk; infinitief, omdat het een fase is en geen knop. |
| phase bar: Adjust the proposals | Voorstellen aanpassen | Modificare le proposte | Fasebalk. |
| phase bar: Voting | Stemmen | Votazione | Fasebalk; het zelfstandig naamwoord, werkwoord votare. |
| phase bar: Voting on proposals | Stemmen voorstellen | Votazione sulle proposte | De naam van dezelfde fase zodra de eindstemming een eigen fase is (FINAL_VOTE_PHASE); wp: Votazione sulle raccomandazioni. |
| phase bar: Final vote | Eindstemming | Votazione finale | De fase waarin over het samenvattende voorstel wordt gestemd (FINAL_VOTE_PHASE). |
| phase bar: Summary proposal | Samenvattend voorstel | Proposta di sintesi | Fasebalk; volgt summary proposal. |
| phase bar: Follow-up | Vervolg | Seguito | Wat er na de stemming met de uitkomst gebeurt («dare seguito»); alternatief «Follow-up» (zie de nalezer). |
| phase: Facts and discussion | Feiten en discussie | Fatti e discussione | Oude fasebalk van een voorstel in het forum. |
| phase: Revise the proposal | Voorstel bijstellen | Rivedere la proposta | Idem. |
| role: Reader | Lezer | Lettore | Vaste label, generiek mannelijk (geen korte neutrale vorm); zie de nalezer, punt 4. |
| role: Contributor | Bijdrager | Contributore | Vaste label, generiek mannelijk; gangbaar voor wie bijdraagt aan een wiki of platform. |
| role: Voter | Stemmer | Votante | Vaste label; voor iedereen dezelfde vorm. «Elettore» hoort bij verkiezingen. |
| role: Moderator | Moderator | Moderatore | Vaste label, generiek mannelijk. In een zin «la moderazione». |
| role: Senior moderator | Senior moderator | Moderatore senior | Vaste label; «senior» zonder accent, achter het zelfstandig naamwoord. |
| initiator | initiatiefnemer | Promotore (in een zin: chi ha avviato la questione) | Wie een vraagstuk start; «promotore» is gangbaar bij een iniziativa of petizione. Als label generiek mannelijk, in een zin neutraal met «chi». |
| right to vote | stemrecht | diritto di voto | Het gewone woord. |
| follow / unfollow | volgen / ontvolgen | segui / non seguire più | Gangbaar op platforms (knoppen in de imperatief). |
| Have your say (menu) | Denk mee | Pensa con noi | Het menu-item en de oproep («Pensa con noi!»); zie de nalezer, punt 6. |
| Co-thinkers | Meedenkers | partecipanti | Wie meedenkt; voor iedereen dezelfde vorm, zonder lidwoord waar het kan. |
| think tank | denktank | think tank (il think tank, mv. i think tank) | Vast, besluit Gerhard. Mannelijk, onveranderlijk; gangbaar in het Italiaans. |
| manifesto | manifest | manifesto | Vast, besluit Gerhard; mannelijk. |
| moderation | moderatie | moderazione | Gangbaar; ook de neutrale vorm voor «de moderator» in een zin. |
| online / event | online / event | online / evento | Gangbaar; l'evento is mannelijk (Programmato, Pubblico). |
| username | gebruikersnaam | nome utente | Het ene woord voor de naam waaronder je meedoet (@naam); nergens pseudonimo. |
| password | wachtwoord | password | Het gewone woord in het Italiaans (la password, vrouwelijk). |
| sign in / sign out | inloggen / uitloggen | accedi / esci (accesso, «Hai effettuato l'accesso») | Gangbaar op Italiaanse sites; «effettuare l'accesso» voorkomt een deelwoord dat naar gender verbuigt. |
| Former account | Voormalig account | Ex account | Zonder @; zegt niet wie het verwijderde; «account» is mannelijk en zegt niets over de persoon. Alternatief «Account non più attivo». |
| organiser | organisator | organizzazione | Wie een event maakt en beheert; «l'organizzazione» is gewoon voor de organiserende partij en neutraal. In een zin ook «chi organizza». |
| New event | Nieuw event | Nuovo evento | De knop en de titel van het formulier. |
| Everyone may vote | Iedereen mag stemmen | Chiunque può votare | De instelling op een event; neutraal, zonder «tutti». |
| Participants may add issues | Deelnemers mogen vraagstukken toevoegen | Chi partecipa può aggiungere questioni | De instelling op een event; neutraal met «chi», zonder «i partecipanti». |
| At a location / Online / At a location and online | Op een locatie / Online / Op een locatie en online | In presenza / Online / In presenza e online | De drie vormen van een event; «in presenza» is het gewone woord (naast «a distanza»). |
| For everyone | Voor iedereen | Per tutte le persone | De soort vraagstuk buiten een event; neutraal in plaats van «Per tutti». Alternatief «Aperta a chiunque». |
| From events | Van events | Dagli eventi | Het filter in Denk mee. |
| Planned | Gepland | Programmato | Toestand van een event (l'evento). |
| Your events | Jouw events | I tuoi eventi | Het blok in Denk mee en op /events. |
| event code | eventcode | codice evento | De code van 8 tekens; als label «Codice evento». |
| Copy link | Link kopiëren | Copia link | Icoonknop; «link» is mannelijk en onveranderlijk (il link, i link). |
| Scan to take part | Scan om mee te doen | Inquadra il codice per partecipare | Onder de QR-code; «inquadrare il codice QR» is het gewone Italiaans. |
| Take part | Meedoen / Doe mee | Partecipa | Knop en oproep vallen samen in de tu-imperatief. |
| Stop taking part | Niet meer meedoen | Non partecipare più | Het prullenbakje in Jouw events. |
| Time in <city> | Tijd in <stad> | Ora di <città> | De tooltip van het tijdzone-icoon (Ora di Roma, Ora di Amsterdam); «di» verandert niet voor een klinker, «a»/«ad» wel. |
| Time zone | Tijdzone | Fuso orario | Het veld in het eventformulier. |
| Send request / Withdraw request | Verzoek indienen / Verzoek intrekken | Invia richiesta / Ritira richiesta | Het verzoek om events te organiseren. |
| Allow / Reject | Toestaan / Afwijzen | Approva / Rifiuta | De knoppen van de moderatie. |
| Make public / No longer public | Publiek maken / Niet meer publiek | Rendi pubblico / Non più pubblico | Na afloop van een event (l'evento). |
| Phase of the event | Fase van het event | Fase dell'evento | Eén fase voor alle vraagstukken. |
| Voting rules | Stemregels | Regole di voto | Sectie van een vraagstuk en een event. |
| Delete event | Event verwijderen | Elimina evento | Knop in de imperatief, zoals Salva en Annulla. |
| Only for participants | Alleen voor deelnemers | Solo per chi partecipa | De pil bij een vraagstuk van een event dat niet publiek is; neutraal met «chi». |
| Create account | Account aanmaken | Crea account | De aanmeldpagina. |
| Save / Cancel / Share | Opslaan / Annuleren / Delen | Salva / Annulla / Condividi | Gangbare knoppen op Italiaanse sites. |
| AI selection | AI-selectie | Selezione dell'IA | Het label op een achtergrondcijfer; Italiaans zegt IA. |
| About me (profile section) | Over mij | Su di me | De sectie met de vrijwillige vragen. |
| Who votes? | Wie stemt er mee? | Chi vota? | De kop boven de vrijwillige vragen. |
| Prefer not to say | Zeg ik liever niet | Preferisco non rispondere | Het gangbare antwoord in Italiaanse formulieren; ik-vorm zoals het Nederlands. |
| education: Basic / Secondary / Higher | Basis / Middelbaar / Hoger | Istruzione di base / Istruzione secondaria / Istruzione terziaria | ISCED 0 tot en met 2, 3 en 4, 5 tot en met 8; de namen van het Italiaanse onderwijs. Voorbeelden: fino alla scuola secondaria di primo grado; liceo, istituto tecnico o professionale, anche IeFP; università, AFAM, ITS Academy. Nooit mbo of hbo; geen «istruzione superiore» (zie de nalezer, punt 8). |
| Who voted (block) | Wie stemde mee | Chi ha votato | Het blok bij de uitslag. |
| Not filled in | Niet ingevuld | Nessuna risposta | Niets ingevuld of samengevoegd; geen bijvoeglijk naamwoord, dus geen geslacht. |
| Smaller groups combined / Other countries combined | Kleinere groepen samen / Andere landen samen | Gruppi più piccoli insieme / Altri paesi insieme | Groepen onder de 10 mensen. |
| Frozen | Bevroren | Definitivo | De totalen worden aan het eind van de stemfase vastgelegd en niet meer gewijzigd. |
| signing in with Google | inloggen met Google | accedere con Google («Accedi con Google») | De knop en de privacyverklaring. |
| service providers | dienstverleners | fornitori di servizi | De privacyverklaring. |
| in Frankfurt, inside the European Union | in Frankfurt, binnen de Europese Unie | a Francoforte, nell'Unione europea | Waar de database en de hosting staan; Italiaanse naam van de stad, «europea» met een kleine letter zoals in het Italiaans gebruikelijk. |
| Take part under your own name (optional) | Onder je eigen naam meedoen (optioneel) | Partecipa con il tuo nome (facoltativo) | De kop boven voornaam, achternaam en LinkedIn. |
| I am 16 or older | Ik ben 16 jaar of ouder | Ho almeno 16 anni | Het verplichte vinkje; ik-vorm, zonder bijvoeglijk naamwoord dat naar gender verbuigt. |
| Machine-translated from <language> | Machinaal vertaald uit het <taal> | Tradotto automaticamente, originale in <lingua> | Het label bij een machinevertaling; «in» zonder lidwoord klopt voor elke taal (in inglese, in spagnolo), «dal»/«dall'»/«dallo» niet. Taalnaam met een kleine letter. |
| Global Union, Global Union Forum, Freedom for all | (niet vertaald) | (niet vertaald) | Merknamen en slogan. |

## Wikipolitics (wp)

Wikipolitics heeft eigen woorden (`app/brands/wp/translations/it/`): aanbeveling (recommendation) in plaats van voorstel en dialoog (dialogue) in plaats van discussie.

| EN | NL (wp) | IT (wp) | Waarom |
|---|---|---|---|
| recommendation | aanbeveling | raccomandazione | Vast, besluit Gerhard. Het woord van een assemblea di cittadini of een consiglio consultivo; vrouwelijk, zoals proposta. Zie de nalezer, punt 9. |
| summary recommendation | samenvattende aanbeveling | raccomandazione di sintesi | Vast, besluit Gerhard; volgt proposta di sintesi, ook in de fasebalk. |
| dialogue | dialoog | dialogo (mv. dialoghi) | Vast, besluit Gerhard. Het gangbare woord voor een open gesprek tussen burgers; mannelijk. Werkwoord «dialogare». |
| proposer (wie een aanbeveling doet) | indiener | proponente | Voor iedereen dezelfde vorm (il proponente, la proponente); in een zin zo mogelijk «chi ha fatto la raccomandazione». |

Schrijf elke zin in zijn geheel opnieuw, nooit zoeken en vervangen. Raccomandazione is vrouwelijk, net als proposta: lidwoorden en bijvoeglijke naamwoorden blijven meestal gelijk, maar de zin wordt langer («la proposta approvata» wordt «la raccomandazione approvata»; «Fare proposte» wordt «Fare raccomandazioni»). Dialogo is mannelijk en discussione vrouwelijk: daar verandert alles mee («la discussione è aperta» wordt «il dialogo è aperto», «nella discussione» wordt «nel dialogo», «della discussione» wordt «del dialogo», «una nuova discussione» wordt «un nuovo dialogo», «l'ultima discussione» wordt «l'ultimo dialogo»). Let ook op een verwijzend voornaamwoord verderop in de zin («la» wordt «lo», «chiusa» wordt «chiuso») en op «discutere», dat bij Wikipolitics «dialogare» wordt waar het om de dialoog gaat.

## Landnamen

Italiaans zet een lidwoord voor de meeste landen: l'Italia, la Germania, i Paesi Bassi, gli Stati Uniti, il Regno Unito, il Giappone, la Francia; kleine eilanden en stadstaten hebben geen lidwoord: Cipro, Malta, Singapore, Cuba, Israele, Monaco. De namen volgen Babel `it` (Paesi Bassi, Stati Uniti, Regno Unito, Eswatini, Macedonia del Nord).

"in <land>" hangt af van het land: «in» zonder lidwoord voor de meeste landen in het enkelvoud (in Italia, in Germania, in Francia, in Giappone, in Portogallo, in Brasile); een samengetrokken voorzetsel voor landen in het meervoud en een paar mannelijke landen (nei Paesi Bassi, negli Stati Uniti, nelle Filippine, negli Emirati Arabi Uniti, nel Regno Unito); «a» voor kleine eilanden en stadstaten (a Cipro, a Malta, a Singapore, a Cuba). De zin `in %(name)s` uit de catalogus wordt «in %(name)s» en klopt dus voor de meeste landen; elk land dat afwijkt krijgt de hele woordgroep onder `in` in `app/data/landenlijst_data.json` (`countries.in_phrase`). Een zin die de naam als onderwerp of na een ander voorzetsel gebruikt («dati di %(name)s»: «dati di Italia» klopt niet, «dati dell'Italia» wel), wordt zo geschreven dat hij zonder lidwoord klopt, of met de naam achter een dubbele punt («Dati per paese: %(name)s»).

Eigen Italiaanse namen voor de vier gevoelige gebieden (verplicht; zij vallen nooit terug op Babel):

| Code | IT | in | Waarom |
|---|---|---|---|
| PS | Palestina | in Palestina | Babel geeft «Territori Palestinesi»; het platform gebruikt in elke taal de korte naam. |
| HK | Hong Kong | a Hong Kong | Babel geeft «RAS di Hong Kong»; zonder toevoeging, zoals in de andere talen. Een stad, dus «a». |
| TW | Taiwan | a Taiwan | Gelijk aan Babel, maar vastgelegd zodat een Babel-update niets stil verandert; een eiland, dus «a». |
| XK | Kosovo | in Kosovo | Idem; «nel Kosovo» komt ook voor. |

Loop bij de landnamen ook de Babel-namen na die een toevoeging tussen haakjes of na een streepje hebben en neem waar nodig een eigen korte naam op: «Myanmar (Birmania)» wordt Myanmar; «Congo-Brazzaville» en «Congo - Kinshasa» (ongelijk geschreven) worden Repubblica del Congo en Repubblica Democratica del Congo; «RAS di Macao» wordt Macao. Babel geeft «Cechia»; «Repubblica Ceca» is in Italië nog gangbaarder; kies bij het vertalen één van de twee.

## Wat ik niet zeker weet (machinevertaling, januari 2027)

- De punten onder "Eerst voor de nalezer" hierboven.
- Datums: "al", "dal", "il" en "del" vlak voor een datum gaan mis bij de 8e en de 11e ("all'8", "dell'11"). Daarom staat er "in data %(date)s", "chiusura: %(date)s", "Termine per contestare: %(date)s", "inizio %(start)s, fine %(end)s" en bij een event van meer dagen "%(first)s-%(last)s". Leest dat natuurlijk? Bij jaartallen (grafieken) blijft "dal 2016 al 2025".
- Percentages zonder lidwoord ("Approvata: %(pct)s%% a favore", "più di %(pct)s%%"), om dezelfde reden ("dell'80%").
- Geslacht: "la moderazione" in plaats van "il moderatore" in zinnen; "Ti diamo il benvenuto" in plaats van "Benvenuto/a"; "Vuoi davvero procedere?" in plaats van "Sei sicuro?"; "Account attivi" voor Active participants; "Con o senza competenze" voor Expert or layperson. In logregels ("· nascosto: %(snap)s") blijft het voltooid deelwoord mannelijk, ook als het om een proposta gaat.
- Woorden: scheda di valutazione (scorecard), supplemento (toeslag), Pannello (dashboard), Zona pericolosa, Provvedimenti (Enforcement), Portata (Reach), Novità voor de toestand New, sostegno(i) als eenheid, informativa sulla privacy. DUDU, PIDCP en PIDESC als Italiaanse afkortingen: gangbaar?
- Sorteren in een gesprek: Migliori en Cronologico.
- Verhaal op de pagina Over ons: passato remoto en passato prossimo door elkaar; "la Land Rover".
- "raccomandazione" (Wikipolitics) kan ook "voorspraak, kruiwagen" betekenen.
- Landen: eigen namen Repubblica Ceca (Babel: Cechia), Myanmar en Congo-Kinshasa; twijfel bij "alle Bahamas/Maldive/Seychelles/Figi/Comore" tegenover "nelle", en bij "a Haiti", "a Vanuatu" tegenover "in".
- Wikipolitics: "discutere" en "proporre" komen niet voor; "parlare", "confrontarsi" en "chi ha scritto la raccomandazione" in de plaats. "Pensa con noi" heet bij Wikipolitics "Questioni", zoals in de andere talen.
- Voorbeeldvraagstukken: "bambine e bambini" uitgeschreven voor kinderen; "i medici giovani", "i grandi produttori" blijven mannelijk; zomertijd en wintertijd als ora legale en ora solare.
