# Architectuur en beveiliging van Global Union Forum

Dit document legt in gewone taal uit hoe het platform Global Union Forum (globalunionforum.org) is gebouwd, waar het draait, hoe we het testen en hoe we het beveiligen. Het beschrijft wat er nu op de hoofdlijn (main) van de code staat. Cijfers die vaak veranderen staan erbij als "ongeveer", met de datum.

## 1. Het platform en de opbouw

- **Taal en framework.** Het platform is een webapplicatie in Python 3.11 met het framework Flask. De pagina's worden op de server gemaakt met Jinja-sjablonen, met eigen CSS en een klein beetje eigen JavaScript.
- **Opbouw in onderdelen.** De code is verdeeld in Flask-blueprints, elk voor één deel van de site: de algemene pagina's, inloggen en registreren, het forum, de vraagstukken en voorstellen, events, het profiel en de meldingen, moderatie en beheer, en een beschermd intern deel voor de periodieke taak.
- **Database.** De gegevens staan in een PostgreSQL-database. De code praat met de database via SQLAlchemy; de tests draaien op SQLite en op PostgreSQL.
- **Webserver.** In productie draait de app onder gunicorn met gthread-workers: een paar processen met elk meerdere threads, zodat bezoekers niet op elkaar wachten terwijl een verzoek op de database wacht.
- **Meer merken.** De code kan meer merken bedienen vanuit één installatie, elk met eigen domeinen, een eigen database en een eigen geheime sleutel. Eén module kent de merken; achtergrondtaken en beheercommando's werken altijd voor één merk. Elk merk heeft eigen pagina's (home, over ons, privacyverklaring), bestanden, kleuren, afzender en adressen; wat een merk niet zelf heeft, is neutraal en draagt zijn eigen naam. Een merk in voorbereiding wordt niet door zoekmachines opgenomen. Sinds 26 december 2026 staat deze mogelijkheid aan: de installatie bedient Global Union Forum en Wikipolitics, elk met een eigen database en geheim. Een merk dat wel in de code staat maar niet aan staat, krijgt geen pagina, geen bijwerking van een database en geen beheercommando; zijn domein antwoordt zoals een onbekend domein.
- **Schakelaars.** Nieuwe onderdelen staan achter een schakelaar in de configuratie (een omgevingsvariabele), bijvoorbeeld voor events, de achtergrondcijfers en de uitlegvideo. Zo kan een onderdeel eerst gebouwd en getest worden en pas later aan.
- **Lettertype.** De letter Inter staat op de eigen server, niet bij Google Fonts. Zo gaat het IP-adres van een bezoeker niet naar Google.
- **Periodieke taak.** Elk uur roept een geplande taak een beschermd adres van de app aan. Die zet voorstellen door naar de volgende fase en verstuurt de dagelijkse samenvatting. De taak is zo gemaakt dat een extra of gemiste run geen kwaad kan.

## 2. Hosting en diensten

Per dienst: waarvoor we hem gebruiken en welke gegevens hij krijgt.

- **Render** (Frankfurt, EU): draait de webapplicatie. Alle verzoeken naar de site komen hier binnen; Render bewaart technische logs.
- **Neon** (Frankfurt, EU): de PostgreSQL-database. Hier staan alle gegevens van het platform: accounts, bijdragen, stemmen en instellingen.
- **Cloudflare**: staat voor de site en verwerkt al het verkeer (onder meer IP-adressen) voor snelheid en bescherming. De app vertrouwt het IP-adres dat Cloudflare doorgeeft alleen als het verzoek een geheim kenmerk van Cloudflare draagt (een controle op de herkomst); anders gebruikt hij het adres van de verbinding zelf.
- **Resend**: verstuurt de e-mails van het platform (bevestiging van het e-mailadres, wachtwoord herstellen, meldingen en de samenvatting). Resend krijgt het e-mailadres van de ontvanger en de inhoud van de mail.
- **Google**: alleen als je kiest voor inloggen met Google. Wij krijgen van Google je e-mailadres, je naam en een vaste Google-code van je account; Google weet dat je bij ons inlogt.
- **Anthropic** (de AI Claude): vertaalt teksten, geeft een kwaliteitsoordeel over bijdragen en kiest grafieken voor de achtergrondcijfers. Anthropic krijgt alleen de tekst van bijdragen, vraagstukken, voorstellen en feiten, zonder gebruikersnaam of e-mailadres.
- **GitHub Actions**: draait de tests, de wekelijkse controle op kwetsbare pakketten, de periodieke taak van elk uur en de controle of de site in de lucht is. GitHub krijgt de broncode, geen gegevens van gebruikers.

De antwoorden op de vrijwillige vragen over representativiteit (geboortejaar, geslacht, opleiding, land) gaan nooit naar Anthropic of Resend.

## 3. Ontwikkelen en uitrollen

- **Eén weg naar de hoofdlijn.** Wijzigingen gaan alleen naar GitHub via één script. Dat script draait eerst de volledige testsuite op precies de code die wordt gepusht, en pusht alleen als alle tests slagen en de code tijdens het testen niet veranderde.
- **Tests op GitHub.** Dezelfde volledige suite draait ook op GitHub, op SQLite en op PostgreSQL: bij elke push naar main, bij elk pull request, elke maandag en met de hand.
- **Uitrollen.** Render zet een nieuwe versie van main pas live als de checks op GitHub voor die versie groen zijn. Vóór het live zetten werkt een apart commando de databases bij (tabellen en kolommen, per merk, veilig als het twee keer tegelijk draait); lukt dat niet, dan gaat de nieuwe versie niet live. Render controleert bij elke uitrol of de nieuwe versie antwoordt voordat hij live gaat.
- **Vaste versies.** Elk Python-pakket, ook de pakketten die andere pakketten nodig hebben, ligt vast met versie en hash (gemaakt met pip-tools). Een pakket dat niet precies overeenkomt, wordt niet geïnstalleerd. De Python-versie ligt vast in het bestand `.python-version`; de Mac van de ontwikkelaar, GitHub en Render gebruiken dezelfde versie. Ook de browser-testtool Playwright ligt vast.
- **Instellingen van Render.** De service op Render is met de hand ingesteld. Het bestand `render.yaml` in de repository leest Render niet; het staat er alleen als naslag voor de build- en startopdracht.
- **Checks van Cloudflare Pages.** Bij een commit die de site van DemocracyXL raakt, zet Cloudflare Pages ook een check op die commit (zie hoofdstuk 10).

## 4. In de gaten houden

- **Gezondheidsadressen.** Er zijn er twee, met elk een eigen taak.
  - `/livez` is de health check van Render (niet `/live`: dat is het achtergrondverzoek van de bel), die hem steeds aanroept. Hij zegt alleen dat het proces draait. Hij antwoordt als eerste, op elk adres, zonder merk, sessie of rate limit, en zonder de database. Zo kan de database tussen bezoeken door slapen.
  - `/health` zegt of de app draait en de database van het merk antwoordt; op een adres dat bij geen merk hoort, alleen dat de app draait.
  - Op het hoofddomein zegt `/health/all` hetzelfde als `/health` voor elk merk dat aan staat.

  Geen van de drie geeft gegevens van gebruikers, versies of geheimen.
- **Controles.** Elk merk krijgt er twee.
  - Elk kwartier controleert de uptimecontrole (GitHub Actions) alleen `/livez` op het domein van elk merk dat aan staat. De lijst komt van `/intern/domeinen` op het hoofddomein, beschermd met een geheim. Beide antwoorden zonder database, zodat een database zonder bezoekers kan slapen.
  - Eén keer per uur, in dezelfde run als de periodieke taak, volgt de controle met database: `/health/all` en `/health` per merk, met een paar pogingen, zodat een database die wakker wordt geen vals alarm geeft.

  Blijft een controle fout, dan wordt de run rood en krijgt de eigenaar bericht.
- **Periodieke taak per merk.** De taak van elk uur loopt per merk dat aan staat, elk apart, zodat een fout bij het ene merk het andere niet tegenhoudt.
- **Controle of de site in de lucht is.** Elke 15 minuten roept GitHub Actions dat adres aan, met een paar nieuwe pogingen, zodat een database die net wakker wordt geen vals alarm geeft. Antwoordt de site niet, dan krijgt de beheerder een mail van GitHub.
- **Gebruik van de AI.** Elke aanroep van de AI loopt via één plek in de code en laat één regel achter: het moment, waarvoor (vertalen, kwaliteitsoordeel, toets aan de gedragsregels, achtergrondcijfers, het gebied van een vraagstuk), het model en het aantal tokens; geen gebruiker en geen tekst. De beheerder ziet op een eigen pagina per maand en per doel het aantal aanroepen, de tokens en een geschatte prijs. Er kan een maandlimiet in tokens worden ingesteld: daarboven wachten alleen de taken die kunnen wachten (achtergrondcijfers en het gebied); vertalen, het kwaliteitsoordeel en de toets aan de gedragsregels gaan altijd door. Lukt het bijhouden niet, dan gaat de aanroep gewoon door. De regels blijven 24 maanden bewaard; de periodieke taak haalt oudere weg.
- **Als de AI het niet doet.** Een toets aan de gedragsregels die mislukt, blijft op een lijst staan en de periodieke taak haalt hem in, met een maximum per keer en nooit twee keer dezelfde tekst. De periodieke taak controleert elk uur of de AI antwoordt en waarschuwt de beheerder als dat door het account niet lukt; de rest van het werk gaat door.
- **Openbare opdrachten aan de AI.** De pagina "Hoe AI meehelpt" (`/ai`) toont per taak het model, de datum van de laatste wijziging en de letterlijke vaste opdracht (prompt), rechtstreeks uit de code, met eerdere versies. Teksten van gebruikers staan er niet op. Een test faalt als een opdracht verandert zonder nieuwe versie met datum, of als code de AI aanroept buiten het register om.
- **Maandcijfers.** De beheerder ziet per maand het bereik (paginaweergaven, nieuwe accounts, actieve deelnemers), de activiteit (vraagstukken, bijdragen, feiten, voorstellen, stemmen, events, vervolgupdates, het aantal stemmers dat de vragen over wie meedoet beantwoordde), de kwaliteit (het aandeel bijdragen met keurmerk, meldingen, handhaving) en de kosten (de geschatte prijs van de AI en de vaste kosten die de beheerder invult), als grafieken en als export. Het zijn alleen totalen per maand, zonder persoonsgegevens; voorbeeld- en systeemaccounts tellen niet mee. De periodieke taak legt een maand vast bij de eerste run in de maand erna, één keer; de lopende maand wordt steeds opnieuw berekend.
- **Paginaweergaven.** De server telt ze zelf, zonder cookie en zonder script in de browser: alleen een getal per maand, geen IP-adres, geen browser en geen gebruiker. Zoekmachines en andere bots, de beheer- en interne pagina's, bestanden en verzoeken die een open pagina vanzelf doet, tellen niet mee. De teller staat in het geheugen en wordt elk uur weggeschreven.
- **Foutmail.** Gaat er iets mis op de site of in een achtergrondtaak (vertalen, de periodieke taak, de dagelijkse samenvatting), dan krijgt de beheerder een mail, hoogstens één per soort fout per kwartier. In die mail staan het adres van de pagina, het soort fout en de technische foutmelding, en hoogstens een gebruikersnummer; nooit wat iemand in een formulier typte, cookies of e-mailadressen.

## 5. Tests

- **Omvang.** Ongeveer 2.500 tests (21 december 2026).
- **Willekeurige volgorde.** De tests draaien elke keer in een andere volgorde, zodat geen test stilletjes afhangt van wat een andere test achterliet. Bij een fout staat in de uitvoer hoe je precies die volgorde herhaalt.
- **Parallel.** De tests draaien tegelijk op alle processorkernen, elk proces met een eigen database en een eigen testserver.
- **Twee databases.** Op GitHub draait de volledige suite twee keer: op SQLite en op PostgreSQL 18, de database van productie. Beide moeten slagen voordat een nieuwe versie live gaat.
- **Browsertests.** Een deel van de tests draait in een echte browser (Chromium, via Playwright): onder meer pagina's op een smal scherm van 320 pixels, het live gesprek, het wisselen tussen vertaling en origineel en het bewaren van concepttekst. Op GitHub mogen die tests niet worden overgeslagen.
- **Geen netwerk.** Geen test mag het internet gebruiken. Een test die dat toch probeert, faalt. E-mail, de AI en andere diensten worden in de test zelf nagebootst.
- **Vaste aantallen databasevragen.** Voor drukke pagina's ligt vast hoeveel databasevragen ze mogen doen, zodat een pagina niet ongemerkt trager wordt naarmate er meer inhoud is.
- **Toegankelijkheid en contrast.** Tests controleren de regels die automatisch te controleren zijn: kleurcontrast, labels, paginatitels, de sprong naar de inhoud.
- **Vertalingen.** Tests controleren dat elke tekst in elke taal vertaald is, dat er geen tekst buiten het vertaalsysteem om in de pagina's staat en dat de bestanden voor nalezers actueel zijn.
- **Scheiding van merken.** Tests draaien met een tweede testmerk, met een eigen database, en controleren dat niets van het ene merk in het andere terechtkomt: geen gebruikers, inhoud, meldingen, vertalingen of cijfers, niet in de database en niet op de pagina's; een sessie van het ene merk werkt niet bij het andere; een achtergrondtaak schrijft in het merk dat hem startte. Een neutraliteitstest controleert op elke openbare pagina, in elke mail en elke prompt van het testmerk dat er niets van Global Union in staat, en de kleuren van elk merk worden op contrast (WCAG AA) getoetst; een merk met te weinig contrast start niet.
- **Inloggen met Google.** Tests controleren dat de app alleen een bewijs van Google (id_token) accepteert dat met een sleutel van Google is ondertekend, met de juiste nonce. Een vervalst of ongetekend bewijs wordt geweigerd.

## 6. Beveiliging

- **Beveiligingskoppen.** Elke pagina gaat met beveiligingskoppen naar de browser (via Flask-Talisman): alleen https (met HSTS), de site mag niet in een frame op een andere site worden getoond, en een Content Security Policy die alleen bronnen van de eigen site toestaat. Die is voor elke pagina en elk merk dezelfde; geen pagina krijgt een ruimere.
- **CSRF.** Elk formulier dat iets verandert, draagt een CSRF-token. Een verzoek zonder geldig token wordt geweigerd, zodat een andere site niet namens jou iets kan doen.
- **Beperking van pogingen.** Inloggen, registreren, wachtwoord herstellen, e-mails versturen en bijdragen plaatsen hebben een maximum per tijdseenheid. De tellers staan in de database, zodat ze een herstart overleven.
- **Wachtwoorden.** Wachtwoorden worden alleen als bcrypt-hash bewaard, nooit leesbaar.
- **Inloggen met Google.** De app controleert de handtekening van Google op het bewijs van inloggen en de nonce, zodat een bewijs niet vervalst of hergebruikt kan worden. Elk merk heeft een eigen client bij Google; een merk zonder eigen client toont de knop niet.
- **Sessies.** Het sessiecookie gaat alleen over https, is niet leesbaar voor JavaScript en gaat niet mee met formulieren of verzoeken van andere sites. Een lid wordt na 24 uur zonder activiteit uitgelogd, wie kan modereren (moderatoren en beheerders) na 2 uur, en iedereen 7 dagen na het inloggen. Verzoeken die een open pagina vanzelf doet, tellen niet als activiteit. Na het verlopen zie je een gewone pagina gewoon als bezoeker; gaat een formulier of een pagina voor leden naar inloggen, dan zegt één regel waarom. Een formulier gaat niet alsnog door; je logt opnieuw in en komt terug op de pagina waar je was.
- **Beheerrechten.** Niemand krijgt vanzelf rechten, ook niet bij een herstart of via een instelling. Beheerder of moderator word je alleen doordat een beheerder dat bewust geeft: op de beheerpagina of met een commando op de server, dat eerst om bevestiging vraagt. Elke wijziging van rechten komt in een logboek in de database: wie, welk account, de oude en de nieuwe rol, wanneer en via welke weg. De laatste beheerder houdt de beheerrechten altijd.
- **Vaste domeinen.** De app beantwoordt alleen verzoeken voor zijn eigen domeinen; een ander domein krijgt een kale 404, zonder sessie en zonder database. Andere adressen van de site (met www, het adres bij de hosting) sturen door naar het hoofddomein. Links in mails gebruiken altijd het hoofddomein, nooit het domein uit het verzoek.
- **Veilig terugsturen.** Na het inloggen stuurt de app alleen terug naar een pagina op de eigen site, nooit naar een ander adres.
- **Kwetsbare pakketten.** Elke maandag, en bij elke wijziging van de pakketlijst, controleert pip-audit alle pakketten op bekende kwetsbaarheden. Daarnaast staan de Dependabot-meldingen van GitHub aan.
- **Geheimen.** Wachtwoorden en sleutels staan nooit in de code, alleen in de instellingen van Render en GitHub. GitHub Secret Protection staat aan, met push protection: een push met een herkend geheim erin wordt tegengehouden.
- **Eén geheim per merk.** Als het platform meer merken bedient, heeft elk merk een eigen geheime sleutel, niet afgeleid van een andere. De sessie, de bescherming tegen vervalste formulieren en elke ondertekende link (e-mailbevestiging, nieuw wachtwoord, meldingen, het eventcookie) gebruiken de sleutel van het merk, zodat niets wat voor het ene merk is ondertekend bij een ander werkt. De app start niet als Global Union Forum geen sleutel heeft of twee merken dezelfde; heeft een ander merk geen sleutel of geen database, dan antwoordt alleen dat merk met een foutmelding.
- **Eén database per merk.** Elk merk heeft een eigen database; de tellers tegen misbruik staan in de database van het merk. Lukt het starten van een ander merk niet, dan antwoordt alleen dat merk tijdelijk met een foutmelding en werken de andere door.

## 7. Privacy

- **Weinig gegevens.** We vragen alleen wat nodig is: een gebruikersnaam, een e-mailadres en een wachtwoord (of inloggen met Google), en de bevestiging dat je 16 jaar of ouder bent (we bewaren alleen het moment). Een naam en LinkedIn zijn vrijwillig; wie ze invult, doet mee onder de eigen naam en kan in het profiel altijd terug naar de gebruikersnaam.
- **Gebruikersnamen.** Bijdragen staan op het forum onder je gebruikersnaam. Je echte naam is alleen zichtbaar als je daar zelf voor kiest; je e-mailadres ziet niemand.
- **Een account verwijderen.** Als je je account verwijdert, halen we je persoonsgegevens weg. Je openbare bijdragen blijven staan maar worden geanonimiseerd, zodat een gesprek leesbaar blijft.
- **Verborgen spam.** Verbergt de AI een bijdrage als spam of misbruik, dan krijgen moderatoren een melding en blijft de tekst 90 dagen bewaard, ook als de schrijver de bijdrage verwijdert. Alleen moderatoren kunnen die tekst zien. Plaatst een moderator de bijdrage terug, dan gaat de kopie meteen weg.
- **Een bijdrage verwijderen.** Verwijdert een schrijver een bijdrage, dan gaat de tekst ook weg bij de vertalingen, het oordeel van de AI, de bewaarde opdracht aan de AI en het besluit over de gedragsregels. De enige uitzondering is de kopie van verborgen spam hierboven. Een bewaarde opdracht bevat nooit de bijdragen van anderen.
- **Representativiteit.** De vragen over wie er stemt (geboortejaar, geslacht, opleiding, en het land waar een merk dat niet in het account vraagt) zijn vrijwillig. Niemand ziet jouw antwoorden, ook een moderator niet. Bij een uitslag tonen we alleen totalen van groepen van minstens 10 mensen, nooit wie wat stemde.
- **Het land waar je woont.** Per merk ingesteld: of het verplicht is en of anderen het naast je naam zien. Bij Global Union Forum is het vrijwillig en ziet niemand het. Bij Wikipolitics is het verplicht en staat het naast je naam, tenzij je dat in je profiel uitzet; voor accounts van vóór die keuze staat het uit tot je het zelf aanzet. De privacyverklaring past zich per merk aan, en een test bewaakt dat de datum meegaat als die instellingen veranderen.
- **Concepten alleen in je browser.** Wat je typt maar nog niet plaatst, bewaart je eigen browser even, zodat het niet verloren gaat. Het komt niet op onze server en verdwijnt als je het plaatst, annuleert of uitlogt.
- **Cookies.** Alleen functionele cookies: om je ingelogd te houden en je taal te onthouden. Geen cookies om je te volgen of voor reclame. Paginaweergaven telt de server zonder cookie en zonder iets over de bezoeker te bewaren.
- **Gegevens in de EU.** De database (Neon) en de hosting (Render) staan in Frankfurt, binnen de Europese Unie. Verwerkt een andere dienst gegevens buiten de EU, dan gelden passende waarborgen, zoals de standaardcontractbepalingen van de Europese Commissie.
- **Privacyverklaring en documentatie.** De privacyverklaring op de site (pagina Privacy) beschrijft welke gegevens we verwerken, waarom en hoe lang. Ze noemt ook wat Google ons geeft als je met Google inlogt, en alle dienstverleners. Er is een gegevensbeschermingseffectbeoordeling (DPIA) en een procedure voor datalekken.

## 8. Talen en toegankelijkheid

- **Zes talen.** De site is er in het Nederlands, Engels, Duits, Spaans, Frans en Japans. Teksten van de site zelf lopen via één vertaalsysteem (gettext).
- **Machinevertaling met origineel.** Bijdragen van gebruikers worden met de AI vertaald. Een machinevertaling heeft altijd een label "Machinaal vertaald" met een link naar het origineel. Bij stemmen geldt de originele tekst.
- **Toegankelijkheid.** We bouwen volgens WCAG 2.2 niveau AA: voldoende contrast, een zichtbare focuslijn, onderstreepte links, duidelijke paginatitels en een sprong naar de inhoud. De regels staan in [toegankelijkheid.md](toegankelijkheid.md); de opzet van de vertalingen in [docs/i18n/](i18n/).

## 9. Eigendom van de code

De code is openbaar, zodat iedereen kan zien hoe het platform werkt. Alle rechten zijn voorbehouden: gebruiken, kopiëren, aanpassen of verspreiden mag alleen met schriftelijke toestemming vooraf (zie het bestand LICENSE).

## 10. De site van DemocracyXL

Sinds 29 december 2026 staat de site van DemocracyXL (democracyxl.org) live. Ze staat los van de Flask-app.

- **Bron.** De map `democracyxl-site/` in deze repository. De site is statisch: geen database, geen cookies, geen formulieren en geen scripts van buiten.
- **Hosting.** Cloudflare Pages, project `democracyxl`, vanaf de hoofdlijn (main). Er is geen buildcommando; Cloudflare zet de map `democracyxl-site` zoals hij is online. Alleen een wijziging in `democracyxl-site/` start een nieuwe uitrol (een build watch path); andere commits laten de site met rust.
- **Domeinen.** democracyxl.org en www.democracyxl.org wijzen met een CNAME naar `democracyxl.pages.dev`, via Cloudflare (proxied). De DNS van democracyxl.org staat bij Cloudflare.
- **Mail.** Mail van democracyxl.org loopt via Resend (regio Ierland).
- **Koppeling met GitHub.** De GitHub-app "Cloudflare Workers and Pages" heeft alleen toegang tot deze repository, met lees- en schrijfrechten voor code, checks, deployments en pull requests; die zijn nodig voor de koppeling. Bij een commit in `democracyxl-site/` zet Cloudflare een status op die commit.
- **Beveiligingskoppen.** Het bestand `democracyxl-site/_headers` geeft elke pagina koppen mee: een Content Security Policy die alleen eigen bestanden toestaat, nosniff, een Referrer-Policy, een Permissions-Policy en X-Frame-Options DENY (de site mag niet in een frame op een andere site).
- **Gevolg voor het uitrollen van de Flask-app.** Render rolt een commit pas uit als alle checks van die commit groen zijn. Door het build watch path draait Cloudflare Pages niet bij commits buiten `democracyxl-site/`, dus daar speelt het niet. Mislukt de build van Pages bij een commit in `democracyxl-site/`, dan houdt dat ook de uitrol van de Flask-app tegen; die rol je dan in Render met de hand uit.

## 11. Bijhouden

Dit document wordt bijgewerkt in dezelfde stap als een wijziging in de hosting, het uitrollen, het in de gaten houden, de tests, de beveiliging, de sessies, de privacy of de licentie, ook van de site van DemocracyXL.
