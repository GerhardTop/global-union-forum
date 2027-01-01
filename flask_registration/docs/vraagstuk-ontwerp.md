# Vraagstuk-model (Issue), bouw-specificatie

Canoniek voor de bouw van het vraagstuk-model in Global Union Forum. Claude Code werkt hieruit. De strategie en de bredere beslissingen staan in het claude.ai-Project (forum-fasering.md). Bij verschil over bouwdetails geldt dit document.

Naamgeving: nl "Vraagstuk", en "Issue". Het menu heet "Denk mee" (en "Have your say"); het oude losse forum staat niet meer in het hoofdmenu (volledig uitfaseren is stap 8). Het afsluitende voorstel van de initiatiefnemer heet "samenvattend voorstel" (en "summary proposal"). De feitenverzameling heet op de volledige pagina "Feiten, onderzoek en media" en in de krappe cockpit-kop "Feiten en achtergrond". App-tekst tweetalig nl/en, geen lange of korte streepjes. Ontwikkelaarstekst en commit-teksten in het Engels.

## Het model in het kort
Een vraagstuk is een bak met één gedeelde discussie en één tijdlijn. Uit de discussie ontstaan voorstellen; die worden per stuk verfijnd en gestemd. Daarna kan de initiatiefnemer in een eigen fase op basis van alle voorstellen en de discussie het vraagstuk aanpassen en een samenvattend voorstel doen, waarover de deelnemers opnieuw stemmen. Dat is optioneel per vraagstuk (de aan/uit-keuze bij het starten). Het vervolg is de nazorg. Feiten en onderzoek staan gedeeld op vraagstuk-niveau en kunnen aan voorstellen gekoppeld worden.

Een voorstel doen en steunen kan alleen in de feitenfase. Daarna ligt de stemlijst vast. In de bijstelfase stelt alleen de inbrenger bestaande voorstellen bij. De inbrenger kan een eigen voorstel zonder reacties intrekken tot de fase Stemmen begint; daarna niet meer, ook niet in de fasen erna (besluit Gerhard, 1 januari 2027, `issues.withdrawing_is_over`). Zonder stemfase kan het zolang niemand reageerde. Moderatoren en beheerders houden hun rechten.

## Bestaand schema waarop we bouwen (aangetroffen in stap 1)
- Een voorstel (proposals) hangt aan precies één gesprek via thread_id. De stelling is de titel van dat gesprek.
- Proposal-velden: kind (online/publiek of event), phase, threshold_pct, show_live_tally, host_id, started_at; per fase (feiten, bijstellen, stemmen) een *_minutes, *_start, *_end; phase_changed_at, revised_at, original_statement, uitslagvelden, created_at. Daaromheen proposal_votes, proposal_rounds met round_votes, proposal_follows.
- Fase-waarden zijn strings: 'feiten', 'bijstellen', 'stemmen', 'vervolg' (PROPOSAL_PHASES). Het vraagstuk gebruikt dezelfde waarden.
- Geen aparte feiten-tabel. Een feit is een Post met kind='feit', met fact_direction en fact_source. Feiten vind je via voorstel, gesprek, vraagstuk.
- Issue (issues): title, intro, kind (online/event), event_location, event_date, voting_deadline, days_facts, days_adjust, days_vote, support_threshold, proposal_threshold_pct, show_interim, final_vote, phase, phase_started_at, phase_deadline, created_by_id (nullable, relatie created_by), created_at, lang, is_closed, thread_id (nullable FK naar het gesprek). proposals.issue_id is een nullable FK met index.

## Schermen

### Overzicht "Denk mee": /gesprekken
Alle vraagstukken, nieuwste eerst. Per vraagstuk de titel, het online- of event-label met datum, de huidige fase (of "gesloten") en de aantallen voorstellen en deelnemers (de initiatiefnemer en wie bijdroeg, zoals bij de meldingen). Filters: Alle, Online, Event, Lopend, Afgerond (afgerond is gesloten of in de vervolgfase). Een knop "Nieuw vraagstuk". Klikken opent de cockpit.

### Kruimelpad
Bovenaan de cockpit en alle onderliggende pagina's: "Denk mee" (naar het overzicht), dan de naam van het vraagstuk (naar de cockpit), dan eventueel de pagina zelf.

### Cockpit: /vraagstuk/<id>
Bovenaan alleen de titel (de vraag) met rechts de knop "Volgen" (met een belletje), daaronder de toelichting met een klein pijltje vóór de tekst om in en uit te klappen (bij het eerste bezoek open, daarna ingeklapt tot één regel; per browser onthouden), en de fase-indicator: per fase een icoon, de huidige gemarkeerd, de voorbije afgevinkt, met de data per fase als die er zijn en de resterende tijd. Geen kruimelpad en geen online/event-detailregel in de cockpit (polijststap P7): terug gaat via het menu "Denk mee"; de eventgegevens staan in de toelichting. Geen tekst over de vroege sluiting van de feitenfase in beeld (de regel zelf blijft gelden).
Desktop, drie kolommen met dezelfde opzet: de kop boven het blok, het blok in een kader (de discussie zonder kader).
- Links: "Feiten en achtergrond" met de top-feiten (kwaliteit eerst) met richting, bron, media-label en kwaliteitsmerk.
- Midden (gedeelde discussie): de thread van het gesprek met de bestaande forumweergave (geneste reacties tot 4 diep, keurmerk, eens, handhaving). Feiten-posts staan hier niet. Onderaan de reactie-invoer; de knop heet "Posten". Je kunt niet reageren op je eigen bericht of je eigen reactie (verborgen en door de server geweigerd).
- Rechts: de voorstellen onder het vraagstuk, compact met status en een link naar het detail; daaronder "Jouw stemrecht", alleen voor wie nog geen stemrecht heeft.
Mobiel: tabs onder de kop en de fase-indicator. Tabs: Discussie (standaard), Voorstellen, Feiten en achtergrond.

Lijsten in de panelen: standaard een handvol (feiten 3, voorstellen 5), de rest met een pijltje naar beneden ("toon meer", in stappen), alleen als er meer is. Paneelkoppen: in de krappe koppen een icoon-"+" met tooltip (nieuw voorstel, feit toevoegen); op volledige pagina's een "+" met woord. Elk paneel (discussie, feiten, voorstellen) heeft een vergroot-icoon: dat paneel komt groot onder de fase-indicator (die niet herhaald wordt), eerst ongeveer 15 items en de rest in stappen, met een link naar de volledige pagina (filters, sorteren, betwisten), en een klein verklein-icoon naast de plus om terug te gaan (ook met Escape).

In- en uitklappen ziet er overal hetzelfde uit: een licht grijs pijltje in een klein kadertje (toelichting, takken in de discussie, toon meer, uitklapblokken).

"Fasen beheren" staat in de cockpit alleen voor de initiatiefnemer. Moderators zetten de fasen door en stellen opnieuw open via hun eigen weergave (/moderator, sectie "Vraagstukken: fasen beheren").

Volgen (polijstronde P3, tabel issue_follows met issue_id en user_id): volgers krijgen de meldingen van het vraagstuk in de dagelijkse samenvatting, naast de initiatiefnemer en wie heeft bijgedragen. Ontvolgen kan met dezelfde knop; wie heeft bijgedragen blijft ontvanger.

### De discussie: sorteren en vanzelf verversen (stap 1t en 1t2)

Sorteren (stap 1t, docs/design/discussie-sorteren.html): Beste of Tijd, alleen de eerste reacties schuiven; Tijd onder 10 bijdragen, Beste vanaf 10; ?sorteer= in het adres. Bij Beste eerst bijdragen met een keurmerk, dan eens min oneens, bij gelijke stand de nieuwste eerst.

Vanzelf verversen (stap 1t2 B, besluit Gerhard 10 december 2026, vervangt punt D8 van stap 1t): nieuwe bijdragen van anderen verschijnen zonder knop of herladen, in de discussie van een vraagstuk (klein en vergroot) en in de gesprekken van Het gesprek, voor een ingelogde lezer (niet in de weergave van een tak). Zelfde opbouw als de live eventpagina:

- Frequentie: elke 5 seconden zolang het tabblad zichtbaar is en de lezer in de laatste 2 minuten scrolde, typte of klikte, anders elke 30 seconden; niets bij een verborgen tabblad; meteen een vraag bij terugkeer. De waarden staan in config.py (LIVE_DISCUSSION_ACTIVE_SECONDS, LIVE_DISCUSSION_IDLE_SECONDS, LIVE_DISCUSSION_ACTIVE_WINDOW).
- Lichte vraag: GET /forum/<id>/live met een ETag (forum.discussion_etag: één query over bijdragen, eens/oneens en gedragszaken van het gesprek). Niets nieuw: 304 met een lege body. De pagina krijgt de ETag al mee, dus de eerste vraag is meestal al 304.
- Wel iets nieuw: de boom zoals de pagina hem nu zou tonen (forum/_tree.html), in een vast aantal query's. Het script (forum/_live_discussion.html) zet nieuwe bijdragen op hun plek (Tijd onderaan, een antwoord onder zijn reactie; Beste waar de regel ze zet), werkt eens en oneens bij, haalt weg wat een moderator verbergt of de auteur verwijdert, en verplaatst niets wat er al staat: de volgorde van Beste geldt bij het laden. De scrollpositie blijft staan als er iets boven het zichtbare deel bijkomt. Eén aria-live-melding ("1 nieuwe reactie", "<n> nieuwe reacties"); de blauwe stip (NEW_MARKERS) zoals bij andere nieuwe bijdragen.
- Je eigen bijdrage staat er meteen, zoals altijd (na het plaatsen laadt de pagina).

### Moderator-weergave (polijststap P7)
Een moderator heeft in het menu één schakelaar "Bekijk als deelnemer" (per sessie). Aan: alle moderator-aantekeningen zijn weg (AI-markeringen, betwist-labels, de moderatorpanelen, verplaatste of verborgen bijdragen van anderen), zoals een deelnemer de pagina ziet. Uit: de AI-notitie per bijdrage staat standaard ingeklapt achter een klein icoon. Een markering toont in de kop een korte regelnaam ("Respect", "Bij het onderwerp", "Spam", de volledige naam als tooltip) en de uitleg eronder. De auteur ziet de eigen markering open, met de bezwaarmogelijkheid.

### Profiel
De status van de gebruiker (lezer, bijdrager, stemmer, moderator of senior) als ladder met de eigen plek gemarkeerd, en zonder stemrecht de voortgang ernaartoe (aantal kwaliteitsbijdragen van de drempel, met een balk).

### Feiten, onderzoek en media
Gedeelde lijst op vraagstuk-niveau (eerst 15, dan met een pijltje steeds 15 erbij; een klein verklein-icoon naast de plus gaat terug naar de cockpit). Per feit: richting (pleit voor / pleit tegen / neutraal), tekst, bron, het soort (feit of onderzoek, of media: nieuws, podcast, video, getoond als label "media"), het AI-kwaliteitsmerk (groen vinkje met de criteria bij mouse-over), en "betwisten" met reden (geen bron, klopt niet, niet relevant, misleidend) dat naar een moderator gaat. Filter op richting, sorteren (kwaliteit eerst, nieuwste), een "toevoegen"-knop, en "toon meer" bij lange lijsten.

Het kwaliteitsmerk (polijstronde P2) komt uit dezelfde AI-aanroep als de handhaving. De AI beoordeelt alleen controleerbare punten: is er een bron, is de bron een vindbare link, staat erbij waar in de bron het te vinden is, is het op het onderwerp, en is het een nieuw feit. Niet de betrouwbaarheid van de bron. Het merk staat als alle vijf kloppen (een vindbare link moet ook echt met http of https beginnen). Het merk is geen keurmerk en telt niet voor stemrecht of de stilte-regel. Kwaliteit eerst betekent: merk, dan een link als bron, dan de nieuwste. Het oude "nuttig"-signaal is weg; de tabel fact_useful_votes blijft staan maar wordt niet meer gebruikt. Kolommen: posts.fact_type, quality_awards.fact_mark en de vijf punten (fact_has_source, fact_link_findable, fact_has_location, fact_on_topic, fact_is_new).

### Voorstellen (lijst)
Alle voorstellen bij het vraagstuk. Per voorstel: status (op de stemlijst / verzamelt steun x van n), inbrenger, de stelling. Filter (alle / op de stemlijst / verzamelt steun) en sorteren (meeste steun / nieuwste / stemlijst eerst). Een "steunen"-knop bij voorstellen die nog steun verzamelen, en "nieuw voorstel doen".

### Voorstel doen
Kopje "Vraagstuk" met de vraag erboven, de stelling en de toelichting (geen helptekst eronder), het koppelblok voor feiten, de knop "Voorstel posten", en onder de knop de regel over de steundrempel, alleen als er minstens 1 steunbetuiging nodig is.

### Voorstel-detail
Een fase-chip bovenaan, de stelling, de status en de huidige versie, de stemming (voor, tegen, onthouding) met de drempel per voorstel en de tussenstand als die aanstaat (mobiel prominent bovenaan), de toelichting, de sectie "waarop dit voorstel zich baseert" met de gekoppelde feiten, hun richting-labels en het kwaliteitsmerk, plus een "feit koppelen"-knop (iedereen mag koppelen, ook tegenfeiten).

Versies (polijstronde P5): de inbrenger kan in de bijstelfase vaker bijstellen; elke bijstelling is een nieuwe versie (tabel issue_proposal_versions, versie 1 is het origineel). De versie-tijdlijn toont per versie wat veranderde (stelling, toelichting), met de vorige stelling doorgestreept. Voorstellen van vóór P5 zonder versierijen krijgen hun versies afgeleid uit original_statement en de huidige tekst; bij de eerstvolgende bijstelling worden die vastgelegd.

Reacties bij een voorstel (discussie stap 2; de dialoog, besluit Gerhard 30 december 2026, schakelaar PROPOSAL_DIALOGUE, ontwerp docs/design/voorstel.html): een voorstel heeft een eigen discussie, gescheiden van die van het vraagstuk. Een reactie is een bericht in het gesprek van het vraagstuk met posts.issue_proposal_id en posts.proposal_version, maar staat alleen bij het voorstel, gegroepeerd per versie, en niet in de discussie van het vraagstuk (forum.without_proposal_branches).
- Schakelaar uit: per versie een platte lijst, met bovenaan bij de huidige versie het invoerveld; antwoorden op een reactie kan niet.
- Schakelaar aan: dezelfde discussie als bij het vraagstuk, met dezelfde code (forum._thread_context met een voorstel): antwoorden onder een reactie, inklappen, eens en oneens, keurmerk, melden, bewerken en verwijderen, en dieper dan niveau 4 de weergave van de tak (forum_branch) met één link terug naar het voorstel. Een reactie zonder ouder hoort bij de huidige versie; een antwoord krijgt het voorstel en de versie van de bovenste reactie van zijn tak (de server bepaalt dat uit de ouder, nooit uit het formulier), zodat het bij de versie blijft waar het gesprek begon. Een ouder bij een voorstel mag alleen vanaf de pagina van dat voorstel. Bij de huidige versie "Reacties op versie N (aantal)", Beste of Tijd (zelfde standaard als het vraagstuk), de discussie en onderaan het invoerveld "Je bijdrage" met "Posten". Eerdere versies ingeklapt; open: de tekst en de discussie, altijd op Tijd, met antwoorden maar zonder invoerveld voor een nieuw gesprek. De tellers (de rail, de cockpit, per versie) tellen de antwoorden mee. Intrekken kan alleen zolang er geen reacties zijn.

### Vraagstuk starten: /gesprekken/nieuw
De vraag, de toelichting, de keuze online of event, en de stemregels in de gewone, vlakke lay-out (drempel per voorstel 50 procent, steundrempel 5 (0 mag: dan staat een voorstel meteen op de stemlijst), tussenstand aan/uit, "Afsluiten met een samenvattend voorstel" aan/uit). Optioneel al feiten (een of meer, met "nog een feit toevoegen").
- Online: de planning per fase als startdatum met een tijd: feiten en discussie beginnen (standaard 00:00), bijstellen begint, stemmen begint, stemmen sluit (de volgende standaard 24:00, het einde van die dag). Standaard 21, 5 en 7 dagen vanaf vandaag. De tijden zijn Nederlandse tijd en worden in UTC opgeslagen (issues.starts_at, adjust_starts_at, vote_starts_at, vote_ends_at); days_* volgen eruit. Vóór het begin is het platform dicht voor bijdragen.
- Event: naam van het event, optionele toelichting, standaard één dag met een van-tot-tijd, een knop "Dag toevoegen" voor meer dagen (tabel issue_event_days), een uitgevinkt vakje "Online bijdragen open tussen de eerste en laatste dag", en "Locatie". De tijden zijn wanneer het platform open is (berichten, feiten, voorstellen, steun en stemmen); de initiatiefnemer verzet de fasen zelf in de cockpit.
- Het ingevulde formulier blijft bewaard in de browser (localStorage), met een waarschuwing bij wegklikken met niet-opgeslagen invoer; na het versturen gaat het weg.
- Vraagstukken van vóór deze planning (zonder momenten of eventdagen) houden de oude planning in dagen en zijn altijd open.

### Thema en gebied per merk (stap 3b)
- **Thema**: een merk kan een lijst thema's hebben (instelling `THEMES`, `app/themes.py`: een vaste code en een naam). Dan kiest de initiatiefnemer er verplicht een in Nieuw vraagstuk (ook in een event); het thema staat onder de titel en in de lijst, Denk mee filtert erop (`?thema=<code>`), en het wordt aangepast op de beheerpagina, met dezelfde rechten als het gebied. gu heeft geen thema's.
- **Gebied**: de soorten gebied van een merk staan in `AREA_SCOPES`, in zijn volgorde (gu: wereld, werelddeel, land, lokaal; Wikipolitics: lokaal, regio, land, wereld). Een regio (`district`) is een vrije naam in de tabel `districts`, niet aan een land gebonden: typen met de bestaande regio's als suggestie, dezelfde genormaliseerde naam geeft dezelfde regio. Moderators wijzigen de naam en voegen regio's samen op `/moderator/regios`. Met `PLACE_SUGGESTIONS` krijgt lokaal de eerder gebruikte plaatsen als suggestie. Denk mee filtert op de soorten van het merk (`?gebied=local|district|country|world`), op één regio (`?regio=<id>`) en bij Land op één land (`?land=`, eerst `HOME_COUNTRY`; leeg is alle landen); het zoeken vindt ook de naam van een regio en een plaats (er is geen apart filter op plaats). Een lege uitkomst geeft een knop die een vraagstuk start met het thema en het gebied al ingevuld (`/gesprekken/nieuw?thema=&gebied=&land=&regio=`, `issues.form_prefill`), en links om breder te kijken; onder een lijst staat dezelfde link.

### Event of online
Elke pagina toont bovenaan duidelijk of het online is (met datum) of een event (met datum en locatie), met een eigen label en kleur.

## Fasen en levenscyclus
- Fasen per merk (stap 3b, `PHASES`, `app/phases.py`): een merk kiest uit de bouwstenen feiten, bijstellen, stemmen, samenvatten en vervolg, in die vaste volgorde; feiten en vervolg altijd, samenvatten alleen met stemmen. Een vraagstuk en een event bewaren de fasen van hun merk bij het aanmaken (`phase_set`; leeg: alle vijf, zoals hieronder). Zonder bijstellen gaat een vraagstuk na feiten meteen door; zonder stemmen zijn er geen steun, stemlijst, stemregels, stemrecht of uitslag, en het formulier toont alleen de instellingen van fasen die er zijn. gu en Wikipolitics hebben alle vijf.
- Volgorde: feiten, bijstellen, stemmen, vervolg. Als "Afsluiten met een samenvattend voorstel" (final_vote) aanstaat, komt er een eigen fase "Samenvattend voorstel" (waarde 'samenvatten') tussen stemmen en vervolg: vier fasen standaard, vijf als het aanstaat (polijstronde P6, Issue.phases). De fase-indicator toont vier of vijf stappen.
- Bij elke overgang krijgen phase, phase_started_at en phase_deadline een nieuwe waarde: uit de planning in momenten (polijstronde P4), anders uit days_facts, days_adjust en days_vote. Uit de vervolgfase gaat niets automatisch verder.
- Online: de uurtaak (/intern/tik) zet een vraagstuk door zodra de deadline van de huidige fase verstreken is. Een overgang op de deadline begint op die deadline, zodat de planning blijft kloppen; een gemiste tik wordt ingehaald, zo nodig over meerdere fasen.
- De feitenfase sluit na days_facts dagen (of op het geplande begin van het bijstellen), of eerder na 5 dagen zonder nieuw keurmerk in het vraagstuk (de stilte telt vanaf het begin van de feitenfase of het laatste keurmerk). De stilte-drempel is instelbaar in beheer.
- Events worden met de hand verzet: de initiatiefnemer of een moderator zet het vraagstuk naar de volgende fase, zonder datums. Bij online kan dezelfde actie een fase vroegtijdig afsluiten.
- De fase samenvattend voorstel: de initiatiefnemer stelt het samenvattende voorstel op (online binnen days_adjust dagen) op basis van alle voorstellen en de discussie, en kan daarbij de vraag en de toelichting aanpassen. Zodra het er is, loopt de fase tot het einde van de stemming erover: days_vote dagen vanaf het aanmaken, met dezelfde drempel. Zonder samenvattend voorstel gaat het vraagstuk na de opsteltijd naar het vervolg. De uitslag van de gewone voorstellen wordt gemeld bij het begin van deze fase (zonder deze fase: bij het begin van het vervolg).
- Het vervolg is puur de nazorg: wat er na het beraad gebeurt (lobby, media, uitvoering), bijgehouden door de initiatiefnemer en moderators in de vervolgtekst. Een afgerond of gesloten vraagstuk kan na een bevestiging opnieuw worden opengesteld: terug naar de feitenfase met een nieuwe planning. Voorstellen, steun en stemmen blijven bewaard.
- De eindstemming als eigen fase (opdracht Gerhard, 1 januari 2027; schakelaar `FINAL_VOTE_PHASE`, per merk, standaard uit). Aan geldt dit voor elk nieuw vraagstuk en elk nieuw event; uit blijft alles zoals hierboven. Wie de fase al heeft, houdt haar als de schakelaar later uitgaat.
  - Volgorde met een samenvattend voorstel: Voorstellen maken, Voorstellen aanpassen, Stemmen voorstellen, Samenvattend voorstel, Eindstemming (waarde 'eindstemming'), Vervolg. Zonder: de vier van nu. Bij het aanmaken komt de fase in `phase_set`; een lege of eerder opgeslagen `phase_set` houdt de oude werking (`Issue.has_final_phase`). Een vraagstuk in een event volgt de fasen van het event.
  - De naam van de fase 'stemmen' is met de schakelaar aan overal "Stemmen voorstellen", ook bij vraagstukken van eerder. Een oud publiek voorstel in het forum houdt "Stemmen".
  - Samenvattend voorstel: wie het mag maken, mag het ook aanpassen, zo vaak als nodig, steeds als nieuwe versie. Iedereen kan reageren. Er is geen stemblok en geen stemstatus. De fase eindigt op het geplande begin van de eindstemming; een nieuwe versie verschuift dat niet.
  - Eindstemming: de tekst ligt vast, reageren kan nog. De maker kan het voorstel dan ook niet meer intrekken. Stemmen kan vanaf het begin van de fase tot `final_vote_ends_at`, met het stemrecht en de drempel van het vraagstuk. Is er aan het begin geen zichtbaar samenvattend voorstel, dan gaat het vraagstuk meteen naar het vervolg, zonder uitslag.
  - Planning: `vote_ends_at` is het einde van het stemmen over de voorstellen (en het begin van de fase samenvattend voorstel); `final_vote_starts_at` en `final_vote_ends_at` zijn de twee nieuwe momenten, standaard elk 7 dagen verder. Begint of eindigt de eindstemming echt, dan komen de werkelijke momenten erin, ook bij een event. Zijn ze gelijk, dan is de eindstemming overgeslagen. Opnieuw openstellen maakt ze leeg.
  - Het formulier (artboard docs/design/nieuw-vraagstuk.html): het vinkje "Afsluiten met een samenvattend voorstel" staat bovenaan "Planning per fase" en bepaalt welke regels eronder staan, met CSS en dus ook zonder JavaScript.
- Overgang naar P6: een vraagstuk dat vóór P6 in de vervolgfase een samenvattend voorstel kreeg waarvan de stemming nog loopt, gaat bij de start naar de fase samenvatten (idempotent).
- De uitslag wordt live uit de stemmen berekend, niet vastgelegd. Bij het verwijderen van een account blijft een stem meetellen zonder naam, zodat een uitslag niet verandert.
- Een vraagstuk dat een oud voorstel inpakt (uit de backfill van stap 1) volgt de fase van dat oude voorstel en heeft geen eigen automatiek, tot het oude model is uitgefaseerd.
- Meldingen lopen via de bestaande dagelijkse samenvatting: de initiatiefnemer, wie heeft bijgedragen (berichten, feiten, voorstellen, steun, stemmen) en de volgers krijgen een melding bij een faseovergang, het openen van de stemming, de uitslag, het begin van de fase samenvattend voorstel, het samenvattende voorstel en zijn uitslag, het begin van het vervolg, de vervolgtekst en het opnieuw openstellen.

## Beslissingen (en waarom)
- Eén cockpit per vraagstuk met één discussie over het vraagstuk, en bij elk voorstel een eigen discussie over dat voorstel (discussie stap 2, en de dialoog bij een voorstel van 30 december 2026). Dit vervangt het eerdere besluit van één gedeelde discussie zonder discussie per voorstel: een reactie op een voorstel hoort bij dat voorstel en zijn versie, en de discussie van het vraagstuk blijft over het vraagstuk zelf.
- Op feiten geen stemknoppen: een omlaag-knop zou een waar maar onwelgevallig feit wegdrukken. Kwaliteit loopt via het AI-kwaliteitsmerk op controleerbare punten (polijstronde P2; vervangt de eerdere "nuttig"-knop).
- Iedereen mag feiten aan een voorstel koppelen, ook tegenfeiten, met labels zichtbaar, zodat het beeld eerlijk blijft. Koppelen, niet kopiëren.
- Stemmen per voorstel (voor, tegen, onthouding). Optioneel per vraagstuk: aan het einde past de initiatiefnemer op basis van alle voorstellen en de discussie het vraagstuk aan en doet een samenvattend voorstel, waarover de deelnemers opnieuw stemmen.

## Polijstronde (P1 tot en met P6)
Bovenop stap 1 tot en met 7: P1 naamgeving, navigatie, overzicht, kruimelpad, termen en profiel; P2 het AI-kwaliteitsmerk op feiten en media; P3 de cockpit (fase-iconen, toelichting, volgen, vergroten, "+"); P4 het startformulier (planning in momenten, eventdagen, steundrempel 0, feiten bij het aanmaken, bewaarde invoer); P5 voorstel doen en voorstel-detail (versies, reacties per versie); P6 het fasemodel met de fase samenvattend voorstel. Elk onderdeel staat hierboven bij het scherm of de regel waar het hoort.

## Bouwstappen
1. Datamodel en het vraagstuk als bak, plus navigatie. Af, lokaal gecommit (01fd408), getest op Postgres, nog niet gepusht.
2. De cockpit, responsive. Af, lokaal gecommit (0ad3f37), getest, nog niet gepusht.
3. Feiten en onderzoek (model, nuttig, sorteren, betwisten, pagina en panel).
4. Voorstellen: ontstaan, steun, bijstellen, formulier, pagina, detail.
5. Feiten koppelen aan voorstellen.
6. Stemmen, het samenvattende voorstel met de stemming daarover, uitslag.
7. Vervolg, fase-overgangen via de uurtaak, notificaties, opnieuw openstellen.
8. Opruimen: het oude losse-voorstel-model uitfaseren.

## Regels bij elke stap
- Additieve, nullable migratie via de bestaande idempotente aanpak (_migrate_* en _migrate_indexes), getest op een Postgres-kopie over meerdere starts. Vooraf een Neon-snapshot (doet Gerhard).
- App-tekst tweetalig nl/en, geen lange of korte streepjes. Ontwikkelaarstekst en commit-teksten Engels.
- Responsive volgens de mobiele ontwerpen.
- De fase-engine en de tik blijven ongewijzigd tot stap 6/7.

## Standaardwaarden (instelbaar in beheer)
Feiten en discussie 21 dagen of 5 dagen stilte; bijstellen 5 dagen; stemmen 7 dagen; vervolg open. Steundrempel 5 (0 mag); drempel per voorstel 50 procent voor. Stemrecht na 3 keurmerken; moderator meer dan 10 over minstens 3 onderwerpen; senior meer dan 100 handelingen.
