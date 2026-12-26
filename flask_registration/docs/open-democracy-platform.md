# Open Democracy Platform: opzet (21 december 2026)

Bron: het claude.ai-project van Gerhard (claude/open-democracy-platform-opzet.md). Deze kopie in de repo is leidend voor de multi-tenant bouw, samen met docs/multitenant-plan.md en docs/multitenant-inventaris.md. Bij verschil met het plan gelden de besluiten hieronder.

## Doel
Eén platform voor online raadpleging, in te zetten als meerdere merken (tenants) met dezelfde software:
- Global Union Forum (globalunionforum.org), in de GU-huisstijl.
- Wikipolitics (eerst wikipolitics.nl, later wikipolitics.org), neutraal en onafhankelijk.
- Later: andere organisaties en overheden, tegen kostprijs (SaaS).

Werknaam van het platform en de overkoepelende stichting: Open Democracy Platform (opendemocracyplatform.org).

## Besluiten (Gerhard, 21 december 2026)
B1. Meteen een echte multi-tenant opbouw: één installatie voor alle merken, met een super-admin om merken aan te maken en te beheren. Geen tussenstap met een losse installatie per merk.
B2. Voortbouwen op de huidige GU-app. Wat nu in GU staat is leidend. Van het werk van de studenten (Wikipolitics, GitLab van de HvA) nemen we geen code over, alleen ideeën die Gerhard zelf verwerkt.
B3. Eén set regels voor het hele platform: die van GU nu.
- Drie gedragsregels (verplicht bij aanmelden, gehandhaafd): over het idee, niet de persoon; bij het onderwerp; één account per persoon.
- Twee kwaliteitsrichtlijnen (vrijwillig, beloond met het keurmerk): onderbouwd; concreet.
- Kwaliteit is positief: K1 nieuw argument en K2 onderbouwing geven het keurmerk; geen melding of bezwaar bij geen keurmerk.
- Waarom niet de vijf regels van Wikipolitics v5: onderbouwd en concreet zijn kwaliteit, geen gedrag. Handhaven daarop zet eerlijke meningen en vage maar oprechte bijdragen weg. Eén account per persoon is accountbeheer, niet uit een tekst af te leiden (besluit november 2026).
- Te overwegen voor later: K3 eerlijkheid (bijvoorbeeld het sterkste tegenargument aanvullen) als extra route naar het keurmerk.
B4. Accounts apart per merk. Wie op GU en op Wikipolitics meedoet, heeft twee accounts; hetzelfde e-mailadres op twee merken mag. Een account gaat niet mee naar een ander merk.
B5. Verantwoordelijk voor de gegevens: per merk. Voor GU is dat Gerhard. Voor Wikipolitics de stichting zodra die bestaat; tot dan Gerhard. Voorstel (nog te bevestigen, zie O7): de overkoepelende stichting (Open Democracy Platform) wordt verwerker voor de merken, met een verwerkersovereenkomst per merk.
B6. Talen: dezelfde vijf als GU (nl, en, de, es, fr), later uit te breiden, per merk in te stellen.
B7. Domein: Wikipolitics draait tijdelijk op wikipolitics.nl. Na de overdracht van wikipolitics.org (na oprichting van de stichting) gaat het daarheen; wikipolitics.nl stuurt dan door.
B8. Rollen: de super-admin (Gerhard) maakt nieuwe merken aan en stelt per merk de admins aan. De admin van een merk beheert binnen zijn merk wat een admin in GU nu doet (moderators, gebruikers, instellingen van dat merk). Een admin ziet en beheert nooit een ander merk. De super-admin is geen vlag in de gebruikers van een merk (risico 10 uit het plan) maar een aparte rol op het platformdomein.
B9. Achtergrondcijfers en grafieken: zoals bij GU, per merk aan of uit, afhankelijk van de AI-kosten. Daarom de AI-kosten per merk bijhouden (aantal aanroepen en tokens per merk, zichtbaar voor de super-admin) en per merk een maandgrens kunnen instellen. Wie het AI-gebruik van een derde betaalt, staat in het contract met die klant.
B10. Huisstijl per merk (look and feel): een beperkte set instellingen bovenop de bestaande design tokens (de --gu-variabelen), met vaste grenzen. Geen vrije CSS, HTML of code door merk-admins (veiligheid: een admin zou scripts kunnen invoegen; en eigen CSS breekt bij updates).
- Identiteit: naam, logo (voor lichte en donkere achtergrond), favicon, logo in e-mails, afbeelding voor delen op sociale media.
- Kleuren: hoofdkleur (knoppen, links), accentkleur, eventueel een tweede accent. Tinten rekent de app zelf uit. Een kleur met te weinig contrast (onder WCAG AA) weigert de beheerpagina.
- Lettertype: keuze uit een lijst van 5 tot 8, op de eigen server (geen Google Fonts).
- Vorm: hoeken rond, licht rond of recht.
- Stijlelement (de pijltjes of vlaggetjes van GU): keuze uit een paar vormen (pijltjes, stippen, lijnen, geen), in vijf kleuren naar keuze. De vijf regiokleuren van GU zijn de GU-instelling; een ander merk kiest een eigen set of een neutrale.
- Teksten en functies per merk (zie B13 en Opbouw).
- Een voorbeeld vóór het opslaan, en altijd terug naar de standaard.
- Later, als hulp bij het aanmaken van een merk: huisstijl voorstellen vanaf een bestaande website (zie Ideeën).
Referentie: Decidim (Appearance: logo's, favicon, drie organisatiekleuren per organisatie in een multi-tenant installatie). Proef: de huisstijl van Wikipolitics moet er met alleen deze instellingen goed uitzien.
B11. Cijfers voor rapportage en sturing (Gerhard verwacht funding voor het platform en voor Wikipolitics, met periodieke rapportage).
- Maandcijfers per merk, alleen totalen, met terugwerkende kracht waar mogelijk. Gebouwd (f1cdbc4): app/metrics.py, tabel monthly_metrics, /admin/cijfers met grafieken, export en vaste kosten.
- Het rapport zelf niet in de app: elke financier wil een andere vorm. De precieze indicatoren vastleggen zodra bekend is bij welk fonds wordt aangevraagd.
- Per merk: het overzicht hoort bij de admin van het merk; het super-admin-overzicht met alle merken komt na de multi-tenant basis.
- Uren en besteding van het geld horen niet in de app (boekhouding).
B12. Spelregel voor alles wat in de tussentijd in GU wordt gebouwd: geen nieuwe vaste GU-teksten, -namen of losse schakelaars in de code. Nieuwe instellingen via één centrale plek, zodat ze later per merk instelbaar worden zonder verbouwing. Functies die per merk werken mogen nu al in GU; functies over merken heen wachten op de multi-tenant basis.
B13. Antwoorden op de open vragen uit docs/multitenant-plan.md (Gerhard, 21 december 2026):
- Domein voor het platform zelf en de super-admin: opendemocracyplatform.org.
- Inhoud per merk: de vaste teksten (knoppen, meldingen, regels) blijven in de code, met een eigen versie per merk waar nodig. De admin van een merk bewerkt zelf: startpagina, over ons, FAQ, en kan extra pagina's aanmaken en een eigen video uploaden (zoals de uitlegvideo). Pagina's met een eenvoudige editor (opmaak zoals kopjes, lijsten, links en afbeeldingen), geen vrije HTML. Uploads (video, afbeeldingen) in opslag buiten Render (bijvoorbeeld Cloudflare R2), met een grens per bestand en per merk; video's met ondertitels per taal, zoals bij de uitlegvideo.
- Geheime sleutel: een eigen geheim per merk (sessies en links uit mails werken nooit op een ander merk).
- Migraties: uit de start halen, naar een apart commando vóór het uitrollen.
- Uitlegvideo Wikipolitics: later, samen met de startpagina (O3); kan met dezelfde opbouw als die van GU, of door de admin geüpload.
- Voorbeeldpagina's van Wikipolitics (/wikipolitics op globalunionforum.org): weg van de site, bewaard als ontwerpdocument in de repo.
- Woorden: Wikipolitics gebruikt dezelfde woorden als GU (vraagstuk, voorstel, feit, event). Woorden per merk aanpassen kan later. (Voor Wikipolitics vervangen door B14.)
B14. Eigen woorden, thema's, gebied en fasen per merk (Gerhard, 25 en 26 december 2026):
- Wikipolitics zegt "Aanbevelingen" in plaats van "Voorstellen" en "Dialoog" in plaats van "Discussie" (in het Engels "Recommendations" en "Dialogue"). Dit vervangt het punt over woorden in B13 voor Wikipolitics. Het loopt via een kleine eigen catalogus per merk met alleen de teksten die anders zijn.
- Per merk instelbaar: het aantal fasen, welke fasen en hun namen, en de namen van de kolommen.
- Vóór Wikipolitics live gaat: thema's, regio's en stad of gemeente als gebied.
- Een regio kan van alles zijn (een provincie, een gebied, een natuurgebied, ook over een grens), dus een vrije naam.
B15. Wikipolitics bouwen en klaarzetten om live te gaan (Gerhard, 26 december 2026):
- Ontwerp 2 is leidend (`docs/design/wikipolitics/`: de homepage en de pagina van een vraagstuk in elke fase): wit voor de kop, lichtblauw vanaf de fasebalk, witte panelen met grote hoeken, geel alleen voor de huidige fase.
- De teksten (homepage, over ons, het FAQ-thema "Over Wikipolitics", drie stukken van de privacyverklaring) zijn goedgekeurd en letterlijk overgenomen. Geen manifest; de rest van de privacyverklaring is die van het platform.
- Eén mailadres voor alles: info@wikipolitics.nl. Mail gaat uit van noreply@wikipolitics.nl.
- Zes voorbeeldvraagstukken met "(demo)" achter de titel, eenmalig bij het migreren, met acht voorbeeldaccounts die niet kunnen inloggen, geen mail krijgen, niet meetellen, niet modereren en niet stemmen.
- Na de bouw gaat Wikipolitics direct naar wikipolitics.nl, met de status voorbereiding (niet in zoekmachines) en een eigen AI-limiet voor ongeveer 20 testers. Gerhard zet het aan met `docs/wikipolitics-livegang.md`.

## Opbouw
- Eén Render-dienst voor alle merken. De app herkent het merk aan het domein, via een vaste lijst domeinen in de centrale database (niet op het domein uit de browser vertrouwen).
- Een eigen database per merk (een eigen project bij Neon), plus een kleine centrale database met de merken, hun domeinen, huisstijl, instellingen, de super-admin en het AI-gebruik per merk.
- Waarom niet één database met een merk-kenmerk op elke rij: dan moet de hele bestaande code overal op het merk filteren, en één vergeten filter is een lek tussen merken. Met een database per merk verandert de bestaande code nauwelijks, kan er niets lekken, past het bij aparte accounts en aparte verantwoordelijken, en kan een overheid later een eigen database krijgen.
- Per merk instelbaar: huisstijl (B10), domein, teksten en pagina's (B13), welke functies aan staan, drempels en fasen, talen, afzender van de e-mail.
- Achtergrondtaken, de uurtik en de commando's lopen per merk (risico's 4, 8 en 9 uit het plan); gevaarlijke commando's alleen met een expliciete keuze van het merk.
- Wikipolitics moet neutraal en onafhankelijk zijn (voorwaarde van de eigenaar van het domein): geen GU-inhoud of -merk dat doorloopt (risico 5).

## Ideeën (later)
I1. Huisstijl voorstellen vanaf een website. De admin vult het adres van de eigen website in; de app haalt een voorstel op (logo, favicon, kleuren, het dichtstbijzijnde lettertype uit onze lijst) dat de admin daarna nog aanpast. Grenzen: alleen voor de eigen organisatie; SVG-logo's opschonen of omzetten naar PNG; ophalen alleen naar publieke adressen; daarna altijd de contrastcontrole. Na de super-admin.
I2. Soort bij een vervolgbericht: media, politiek of overig, zodat de rapportage kan tellen hoe vaak media of politiek een uitkomst oppakten.

## Nog open
O5. Eerste klant buiten de twee merken: wanneer, en welke eisen (eigen database, eigen hosting)?
O6. Naam en stichting: opendemocracyplatform.org registreren, statuten, verhouding tot de stichting Wikipolitics.
O7. De rol van de overkoepelende stichting: verwerker voor de merken, zoals voorgesteld in B5? Nog te bevestigen.
O8. De indicatoren voor rapportage: vastleggen zodra bekend is bij welk fonds wordt aangevraagd.

## Volgorde
1. Gedaan (21 december): inventaris en technisch plan, AI-gebruik bijhouden, maandcijfers en /admin/cijfers.
2. Gedaan (21 december): stap 1 van de bouw, het fundament (vaste domeinen, het merk overal bekend, een eigen geheim en een eigen database per merk, threads en commando's per merk, de isolatietest). MULTITENANT staat uit; globalunionforum.org is niet veranderd.
3. Gedaan (22 december): stap 2, de migraties uit de start, naar een apart commando vóór het uitrollen (`flask --app run migreren --alle`; de schakelaar MIGRATE_AT_START).
4. Gedaan (22 december): stap 3, de merklaag. De pagina's en bestanden van GU staan onder eigen namen (`brands/gu/`), andere merken krijgen neutrale pagina's met hun eigen naam; kleuren, stijlelement, afzender, adressen, Google, talen, FAQ-thema's en functies per merk; gedeelde teksten en prompts noemen het merk. De voorbeeldpagina's van Wikipolitics staan als ontwerp in `docs/design/wikipolitics/` (B13). Een neutraliteitstest bewaakt dat een ander merk niets van GU toont. MULTITENANT staat uit; globalunionforum.org is niet veranderd. Wat Gerhard voor Wikipolitics moet aanleveren, staat in docs/multitenant-plan.md (14).
5. Gedaan (26 december): stap 3b, eigen woorden, thema's, gebied en fasen per merk (B14). Een catalogus per merk met de eigen woorden van Wikipolitics (aanbeveling, dialoog); thema's (`THEMES`); de soorten gebied per merk met regio's als vrije naam, beheer van regio's door moderators en plaatsen als suggestie (`AREA_SCOPES`, `PLACE_SUGGESTIONS`); de fasen per merk (`PHASES`), bewaard per vraagstuk en event. Wikipolitics staat nog niet in het register van productie; een lokale weergave toont het op deze computer (`scripts/wikipolitics_lokaal.py`). MULTITENANT staat uit; globalunionforum.org is niet veranderd.
6. Gebouwd (26 december): stap 4, Wikipolitics naar ontwerp 2 (B15): huisstijl, homepage, de pagina van een vraagstuk met het blok "Nu, Wat kun jij doen?, Daarna", de andere pagina's, de teksten, de voorbeeldvraagstukken en het draaiboek `docs/wikipolitics-livegang.md`. De overgang (uit, aan met een lege database, weer uit) is op PostgreSQL nagespeeld: globalunionforum.org bleef in elke toestand gelijk. Gerhard zette MULTITENANT op 26 december om 19.27 uur aan met het draaiboek. Daarmee is de eerste mijlpaal bereikt: Wikipolitics live op wikipolitics.nl als tweede merk op dezelfde installatie, met eigen database, geheim, naam, logo, kleuren en teksten.
7. Stap 5: de centrale database en de super-admin met merken en admins, huisstijl per merk met voorbeeld, pagina's en uploads per merk (B13), AI-kosten en overzicht per merk, en het aanbod voor derden. Daarna I1 en I2.
