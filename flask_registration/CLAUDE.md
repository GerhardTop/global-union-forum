# CLAUDE.md

## Vraagstuk-model

`docs/vraagstuk-ontwerp.md` is de canonieke bouw-specificatie voor het vraagstuk-model (Issue) en is bij elke bouwstap leidend.

## Achtergrondcijfers

`docs/achtergrondcijfers.md` is de bouw-specificatie voor de achtergrondcijfers (grafieken met cijfers uit open bronnen, door de AI geselecteerd, als soort feit) en is bij elke bouwstap van dat spoor leidend. Het ontwerp staat in `docs/design/achtergrondcijfers-kolom.html` (de kaart in de feitenkolom) en `docs/design/achtergrondcijfers-uitgeklapt.html` (de grafiekpagina).

## Representativiteit

`docs/representativiteit.md` is de bouw-specificatie voor de representativiteit van deelnemers (vrijwillige vragen bij de eerste stem, alleen totalen bij de uitslag; later mogelijk wegen en loten) en is bij elke bouwstap van dat spoor leidend. Het ontwerp staat in `docs/design/representativiteit-vragen.html` (de vragen bij de eerste stem) en `docs/design/representativiteit-uitslag.html` (het blok "Wie stemde mee" bij de uitslag).

## Events

`docs/events.md` is de bouw-specificatie voor events (een eigen ruimte per bijeenkomst, op een locatie of online, met een link (alleen de code: /<code>), eventcode en QR-code die niet te raden zijn; de pagina Events en de andere eventpagina's onder /events; alleen zichtbaar voor de deelnemers tot de organisator het na afloop deelt; met de instellingen "Iedereen mag stemmen" en "Deelnemers mogen vraagstukken toevoegen") en is bij elke bouwstap van dat spoor leidend. Het ontwerp staat in `docs/design/event-pagina.html` (de eventpagina met het menu-item Event, en een vraagstuk binnen het event), `docs/design/event-stemblok.html`, `docs/design/event-formulier.html`, `docs/design/event-leeg.html` (de eventpagina zonder vraagstukken), `docs/design/event-geen-account.html` (de eventpagina voor een bezoeker zonder account), `docs/design/event-fase.html` (één fase voor het hele event, en een gepland event), `docs/design/event-vraagstuk.html` (een nieuw vraagstuk binnen een event), `docs/design/event-fase-bevestig.html` (de bevestiging bij een volgende fase), `docs/design/event-verwijderen.html` (een event verwijderen), `docs/design/denkmee-deelnemer.html` (vervallen sinds 1o3), `docs/design/event-events.html` (de pagina Events: eventcode, Jouw events, niet meer meedoen) en `docs/design/event-delen.html`.

## Meldingen

`docs/meldingen.md` beschrijft de meldingen (het belletje in de kop met het aantal ongelezen meldingen, de pagina Meldingen, gelezen per melding, en de korte ondertekende link in de e-mail) en is bij elke bouwstap van dat spoor leidend. Het ontwerp staat in `docs/design/meldingen.html`.

## Uitlegvideo

`docs/uitlegvideo.md` beschrijft de uitlegvideo (de videokaarten, de link bij de fasebalk van een vraagstuk, het venster; schakelaar EXPLAINER_VIDEO). Een merk heeft één video (gu: de bestanden in `app/static/brands/gu/video/uitleg/`) of meer, elk met een naam en een eigen map (wp: `app/static/brands/wp/video/uitleg/<home|over|vraag>/`, in een template `explainer_video(name='home')`; `EXPLAINER_ISSUE_VIDEO` kiest die bij de fasebalk). Een taal toevoegen: alleen de bestanden van die taal erbij zetten, per video. Zonder bestanden toont een taal of merk niets. Het document is bij elke bouwstap van dat spoor leidend. Het ontwerp staat in `docs/design/uitlegvideo.html`.

## Scorecard

`docs/scorecard.md` beschrijft de scorecard met tarieven per land (alleen gu: de tabel in het manifest, de kolommen Klimaat, Strafhof en Tarief op /manifest/landen, de downloads): de criteria, de rekenregel, de toeslag, de bronnen en het jaarlijks bijwerken. Het is bij elke bouwstap van dat spoor leidend. Na een wijziging van de landdata, de labels of de tekst onder Landen in het manifest: draai `.venv/bin/python scripts/country_downloads.py`.

## Open Democracy Platform (multi-tenant)

`docs/open-democracy-platform.md` is leidend voor de besluiten over het Open Democracy Platform (één installatie voor meerdere merken, zoals Global Union Forum en Wikipolitics); `docs/multitenant-plan.md` en `docs/multitenant-inventaris.md` zijn leidend voor de techniek. Bij verschil gelden de besluiten. Spelregel B12 geldt voor alles wat in de tussentijd in GU wordt gebouwd: geen nieuwe vaste GU-teksten, -namen of losse schakelaars in de code; nieuwe instellingen via één centrale plek, zodat ze later per merk instelbaar worden.

Stap 1 (het fundament) is gebouwd: `app/tenants.py` is de enige plek die merken kent (sinds 26 december 2026 staat `MULTITENANT` in productie aan, met de merken `gu` en `wp`). Regels voor elke bouwstap:

- Een instelling die per merk kan verschillen (EVENTS, BACKGROUND_FIGURES, EUROSTAT_FIGURES, EXPLAINER_VIDEO, PARTICIPANT_PROFILE, NEW_MARKERS, AI_MONTHLY_TOKEN_LIMIT, ENABLED_LANGUAGES, DEMO_CONTENT, en elke nieuwe) lees je met `tenants.setting(...)`, nooit met `config.get` of `os.environ`; een nieuwe komt in `tenants.SETTINGS`.
- Een thread start je met `tenants.spawn(...)`, nooit met `threading.Thread`; tekenen doe je met `tenants.secret()`; links in mails maak je met `tenants.external_url(...)`.
- Geheugen van het proces met inhoud van een merk is per merk (`tenants.PerTenant`).
- Code buiten een verzoek (een script, een test met twee merken) werkt binnen `tenants.activate(slug)`. Een commando krijgt `--tenant` vanzelf.
- Tests met twee merken gebruiken de fixture `two_brands` (tests/conftest.py: het merk `test2` met een eigen database en geheim). tests/test_tenant_isolation.py bewaakt de scheiding en de regels hierboven.

Stap 2 en 3 zijn gebouwd: de migraties draaien als eigen commando (`flask --app run migreren --alle`, of `--tenant <slug>`; `MIGRATE_AT_START=0` laat de start alleen het schema controleren), en de merklaag staat. Waar alles van een merk staat:

- **Instellingen**: in het register in `app/tenants.py` (`_gu_settings` voor gu), met de sleutels in `tenants.SETTINGS`: naam en korte naam, `FEATURES` (functies van één merk, zoals het manifest), `STATUS` (`voorbereiding`: noindex en een robots.txt die alles weigert), `COLORS` (hoofdkleur, accent, tweede accent), `STYLE_ELEMENT`, de mailadressen, de systeemauteur, `GOOGLE_ENV`, `FAQ_THEMES`, en sinds stap 3b `THEMES` (thema's, `app/themes.py`), `AREA_SCOPES`, `PLACE_SUGGESTIONS` en `HOME_COUNTRY` (de soorten gebied en regio's, `app/areas.py` en `app/districts.py`; `HOME_COUNTRY` is het land waarmee het filter Land in Denk mee begint, bij Wikipolitics NL) en `PHASES` (de fasen, `app/phases.py`: feiten en vervolg altijd, samenvatten alleen met stemmen, vaste volgorde; een vraagstuk en een event bewaren ze bij het aanmaken in `phase_set`, leeg is alle vijf; met `FINAL_VOTE_PHASE` komt na samenvatten de eindstemming als eigen fase, `docs/vraagstuk-ontwerp.md`). Code die een fase noemt, vraagt of het vraagstuk die fase heeft (`issue.phases`, `issue.has_voting`), nooit een vaste lijst. Wat een merk niet zet, is neutraal (`BRAND_DEFAULTS`, met de naam en het domein van het merk). Lees ze met `tenants.setting(...)`.
- **Pagina's**: `app/templates/brands/<slug>/<naam>` (home `index.html`, `about.html`, `_footer.html`, `privacy.html`, en pagina's van één merk). Render en include altijd via `tenants.page(naam)` (in templates `brand_page(naam)`); de gedeelde pagina is de neutrale terugval. Geen `if merk ==` in templates en geen Jinja-`ChoiceLoader`.
- **Bestanden**: `app/static/brands/<slug>/` (logo's in `assets/`, favicons, de iconen van het webmanifest, downloads, de uitlegvideo), altijd via `brand_asset(naam)` (in Python `tenants.asset` of `tenants.asset_path`); zonder eigen bestand de neutrale in `app/static/brands/default/`. De oude adressen van gu onder `/static/` sturen door via `OLD_FILE_PATHS`; een nieuw merk heeft er geen.
- **Teksten**: geen merknaam in gedeelde code, templates of msgids: gebruik `site_name` en `site_short` in templates, `%(site)s` of `%(short)s` in msgids en `{site}` in prompts (`tenants.named`). tests/test_brand_guard.py weigert elke nieuwe "Global Union" buiten `brands/gu/`; tests/test_brand_neutrality.py controleert pagina's, mails en prompts van test2.
- **Kleuren**: alleen tokens (`colors_and_type.css`), nooit een vaste merkkleur in `kit.css`, `charts.css` of een mail (in een mail `brand_ink`); een merk met eigen kleuren krijgt de tokens van `tenants.palette_tokens`.

Stap 4 is gebouwd en live: Wikipolitics (`wp`, wikipolitics.nl) staat in het register met de status `voorbereiding` (niet in zoekmachines) en is aan sinds Gerhard `MULTITENANT` op 26 december 2026 aanzette met het draaiboek `docs/wikipolitics-livegang.md`. Het ontwerp is `docs/design/wikipolitics/` (ontwerp 2, besluit B15). Van wp:

- de huisstijl in `app/static/brands/wp/brand.css` (alleen tokens);
- het blok "Nu, Wat kun jij doen?, Daarna" op de pagina van een vraagstuk (instelling `PHASE_GUIDE`, `app/phase_guide.py`);
- de acht voorbeeldvraagstukken in `app/brands/wp/demo.json` (versie 2, `docs/demo-wikipolitics-v2.md`): elke tekst in elke ingeschakelde taal, het origineel in de taal van de schrijver, elk voorbeeldaccount met een land dat het toont. `app/brand_demo.py` maakt ze eenmalig bij het migreren (markering `brand_demo_seeded_v2`); een verwijderd vraagstuk komt niet terug. Een taal die later aangaat, krijgt bij elke migratie zijn teksten uit het bestand (`brand_demo.add_languages`: alleen bij een vraagstuk dat nog zijn oorspronkelijke tekst heeft, een machinevertaling maakt plaats, er komt niets bij of gaat niets weg). Daarvoor gaan de voorbeelden van een eerdere versie weg, behalve een vraagstuk waaraan een echt account meedeed (dat blijft staan en staat in het log). De voorbeeldaccounts (`@demo.invalid`) kunnen niet inloggen, krijgen geen mail, tellen niet mee, modereren niet en stemmen niet.

Een test die het overzicht van wp leest, ziet die vraagstukken ook: filter op je eigen unieke titel.

De lokale weergave van Wikipolitics (stap 3b, deel F; stap 4, deel H): `.venv/bin/python scripts/wikipolitics_lokaal.py` (http://localhost:5050).

- **Opties**: `--opnieuw` begint met een nieuwe database, `--poort` kiest een andere poort.
- **Inloggen**: als moderator via `/_lokaal_inloggen`, als lid via `/_lokaal_lid`; `/_vraagstuk/<n>` opent het n-de vraagstuk.
- **Inhoud**: Wikipolitics op localhost met eigen SQLite-bestanden in `instance/`, met dezelfde voorbeeldvraagstukken als wikipolitics.nl en zonder Google.
- **Veiligheid**: het script stopt op Render, gebruikt nooit een database uit de omgeving, en de app importeert het niet. tests/test_wikipolitics_lokaal.py bewaakt dat, en draait dezelfde weergave in de browser voor de smalle schermen.

Elke instelling van een merk heeft één regel in `app/setting_rules.py` (type, toegestane waarden, standaardwaarde, soort `gewoon`, `privacy` of `geheim`, en of er een alinea in de privacyverklaring van afhangt, plus verboden combinaties). `tenants.SETTINGS` en `BRAND_DEFAULTS` komen daaruit; bij het opstarten wordt elk merk ertegen gecontroleerd (`tenants.check_settings`: een merk tegen de regels start niet). Een nieuwe instelling krijgt eerst een regel. Geheimen staan er alleen als naam (soort `geheim`). Naast `PRIVACY_UPDATED` staat per merk `PRIVACY_FINGERPRINT`, de vingerafdruk van de instellingen van soort `privacy`; verandert er een, dan faalt tests/test_setting_rules.py tot de datum en de vingerafdruk zijn bijgewerkt.

Het land waar je woont (`app/user_country.py`, 29 december 2026): `COUNTRY_REQUIRED` en `COUNTRY_VISIBILITY` (`never`, `choice_on`, `choice_off`, `always`). Global Union: vrijwillig, bij de vragen na de eerste stem, nooit getoond. Wikipolitics: verplicht bij aanmelden (ook via Google), "naam · NL" bij bijdragen, aanbevelingen en de maker van een vraagstuk, tenzij je het uitzet; elk bestaand account bevestigt zijn land één keer (`/kies-land`, `country_confirmed_at`), voorbeeldaccounts niet. Geen terugwerkende kracht: `show_country` van een bestaand account verandert nooit vanzelf. In de tests staat die eenmalige stap uit, behalve met `@pytest.mark.country_step`.

Een merk toevoegen: (1) een `Tenant` in het register met slug, hoofddomein, andere domeinen, eigen `database_env` en `secret_env` (nooit `DATABASE_URL` of `SECRET_KEY`) en zijn instellingen, met `STATUS` `voorbereiding`; (2) zijn pagina's in `app/templates/brands/<slug>/` en bestanden in `app/static/brands/<slug>/` (of de neutrale houden); (3) zijn database, geheim en eventueel Google-client in de omgeving onder de namen die het merk noemt; (4) `flask --app run migreren --tenant <slug>`; (5) de neutraliteitstest draaien met het merk in plaats van test2 als controle; (6) pas live: `STATUS` `live` en `MULTITENANT` aan.

## Hoe AI meehelpt (/ai) en de prompts

`/ai` (`app/templates/ai.html`, voor elk merk) legt uit wat de AI doet en toont de prompts rechtstreeks uit de code: een bewuste uitzondering op T3 en T4 (besluit Gerhard, 30 december 2026). `app/ai_prompts.py` is het register: per taak de naam, het model (de bestaande constante) en de vaste teksten. Een prompt wijzigen:

1. pas de constante aan (`app/quality.py`, `app/areas.py`, `app/background_figures.py`), met `{naam}` voor wat per keer wordt ingevuld (`ai_prompts.fill`);
2. draai `.venv/bin/python scripts/ai_prompt_history.py`: dat zet de nieuwe versie met de datum van vandaag in `app/data/ai_prompts_history.json` (een eerdere versie blijft staan en is op de pagina te lezen);
3. neem de verzonden berichten opnieuw op (`GUF_RECORD_PROMPTS=1 .venv/bin/python -m pytest tests/test_ai_prompts.py`) en bekijk het verschil.

Een nieuwe functie die de AI aanroept, krijgt een taak in het register en haar naam in `CALLERS`. Klopt een zin op `/ai` niet meer met de code, pas dan ook de zin aan. tests/test_ai_prompts.py bewaakt dit.

## Toegankelijkheid

`docs/toegankelijkheid.md` is leidend voor kleuren, focus en toegankelijkheid op de hele site (WCAG 2.2 AA: de tokens voor knoppen, links, secundaire tekst en veldranden, de focuslijn, onderstreepte links, paginatitels, de sprong naar de inhoud, meldingen) en geldt voor elk nieuw artboard en elke bouwstap met schermen. Artboards in `docs/design/` zijn leidend voor de indeling en de teksten; maten en kleuren komen altijd uit de klassen en tokens in `app/static/css/kit.css` en `app/static/css/colors_and_type.css`. tests/test_contrast.py en tests/test_accessibility.py bewaken de regels die automatisch te controleren zijn.

## Interface rules (5 December 2026)

Besluit Gerhard, 5 december 2026. Deze regels gelden voor elke pagina en elke bouwstap.

- R1. Na maken of opslaan sluit het formulier en kom je op wat je maakte (nieuw vraagstuk: het vraagstuk; nieuw event: het event; opslaan van instellingen: de pagina waar je vandaan kwam). Geen bevestiging als je het resultaat ziet. Een melding alleen bij een fout of als het resultaat niet te zien is (na verwijderen, kopiëren); dan klein bovenaan de inhoud (gu-alert), nooit een venster over de pagina.
- R2. Navigatie via het menu en één link terug. Geen extra balken bovenaan.
- R3. Niets dubbel op één pagina: geen regel die herhaalt wat titel, link terug, menu, kop of knop al zegt.
- R4. Elke hulpzin en uitlegregel: mist de gebruiker iets als hij weg is? Nee, dan weg.
- R5. Toon alleen knoppen, links en keuzes die de gebruiker mag gebruiken.
- T1. Een label is één of twee woorden, geen vraag.
- T2. Geen hulpregel als label, voorbeeld in het veld of knop het al zegt.
- T3. Geen uitleg van wat iets is.
- T4. Geen uitleg over hoe het systeem werkt (hoofdletters, bevestigingen, knop pas actief, duur).
- T5. Geen verwijzing naar later of elders.
- T6. Niets herhalen wat al op de pagina staat.
- T7. Uitleg bij een vinkje: één zin, alleen wat niet vanzelf spreekt.
- T8. Een lege lijst is "Nog geen <dingen>."
- T9. Samenvatten, niet opsommen.
- T10. Een kleine regel boven de titel (gu-eyebrow) alleen als hij iets zegt wat niet al in menu, link terug of titel staat.
- T11. Namen van fasen en geciteerde titels (een vraagstuk, een event, een voorstel) in lopende tekst en op knoppen tussen enkele aanhalingstekens, één soort per taal: nl en en ‘ ’, de ‚ ‘, es « », fr « » met een vaste spatie binnen de tekens, ja 「 」, ko ‘ ’, pt « », it « », pl „ ” (de tekens van een taal staan in zijn catalogus, msgctxt `quotes`). Altijd via `i18n.quoted()` (in templates `quoted()`), nooit met de hand in een msgid (stap 1o5).
- T12. Een tijdzone als klein icoon achter de tijd (met de muis erop of na een tik: "Tijd in Amsterdam"), niet voluit. Alleen in tekst om te plakken (de uitnodiging) voluit. Achter elke kloktijd op de site staat dit icoon (besluit Gerhard, 5 december 2026, stap 1o6), ook in een toestand ("Open tot 16:00", "Open vanaf vrijdag 15 januari om 19:00"), met de stad van de tijdzone waarin de tijd staat: bij een event die van het event, anders die van het platform (Europe/Amsterdam, issues.LOCAL_TZ). Alleen een datum, of een tijd als "3 dagen geleden", krijgt geen icoon. Altijd via de macro's `tz_icon` en `tz_after` in `events/_tz.html`; binnen een link een plaatje met de titel in plaats van een knop.
- T13. A state (open, closed, ended, open again on ...) is shown small next to the data it belongs to (for example under the title, after the author), never as a separate bar or box. When something is not possible now, its buttons are not shown; no sentence explaining why.
- Uitzondering: altijd een korte waarschuwing als iets niet terug kan of anderen raakt.
- B1. Geen kruimelpad. Elke pagina onder een hoofdpagina heeft bovenaan één link terug naar het niveau erboven: "‹ <naam>" (pijltje aria-hidden, de link leest als de naam). Eén macro (`templates/_back.html`), één opmaak, op één regel, lange namen afgekapt met ... (volledige naam in title).
- B2. Geen link terug op de hoofdpagina's: Denk mee, Event of Events (/events en de eventpagina), Het gesprek (/forum), Manifest, FAQ, Over ons, Profiel, Meldingen, Moderator, Admin.
- B3. Altijd één niveau omhoog, nooit de vorige pagina van de browser.

## Communicatie

Wanneer een taak vereist dat de gebruiker zelf iets buiten de chat doet (een wachtwoord of credential aanleveren, een commando met de hand draaien, of iets uitvoeren in een externe omgeving zoals de Neon- of Render-console), zet dat als allereerste zin van je antwoord, duidelijk zichtbaar. De gebruiker leest niet altijd het volledige antwoord.

Een opdracht van Gerhard kan beginnen met [Chat: <titel>]. Dat is de chat in Claude waar de opdracht vandaan komt. Begin en eindig elk antwoord in deze sessie met die regel, precies zo. Komt er een opdracht met een andere titel binnen, meld dat dan eerst en vraag of die in deze sessie hoort. Is er geen titel, vraag er dan één keer om.

## Meer sessies tegelijk

Besluit Gerhard, 31 december 2026: er werken vaak meer chats tegelijk aan deze repo.

- Elke chat werkt in een eigen map (`git worktree`) en op een eigen branch, met een naam die op de chattitel lijkt. In de hoofdmap (`gt_zandbak_mei_2026`) verandert niemand iets. Maak de map vanaf het nieuwste main (`git fetch`, dan `git worktree add ../guf-<chattitel> -b <branch> origin/main`), geef hem een eigen `.venv` (`requirements-dev.txt`) en `npm ci` in `tests/browser`, en ga er met de sessie naartoe (EnterWorktree met `path`).
- Kijk bij de start welke andere branches en mappen open staan (`git worktree list`, `git branch -a`, en per map `git status`). Raken die dezelfde bestanden, meld dat dan eerst aan Gerhard.
- Controleer voor elke commit de map, de branch en of alle wijzigingen van jezelf zijn. Voeg bestanden op naam toe.
- Haal voor elke push het nieuwste main binnen, los conflicten op in je eigen map en draai alle tests (`scripts/check_and_push.sh`). Controleer ook dat er maar één laatste databasemigratie is. Deze app heeft geen genummerde migraties: alles loopt via `app/migrations.py` en `_prepare_database`. Kijk dus na het samenvoegen of de nieuwe tabellen, kolommen en eenmalige stappen van beide kanten er precies één keer in staan.
- Er pusht maar één sessie tegelijk. `scripts/check_and_push.sh` bewaakt dat met een slot dat voor alle mappen op deze computer geldt en vanzelf vrijkomt als het script stopt; het weigert ook als het nieuwste main niet in je branch zit.
- Ruim je map pas op als je werk op main staat en de tests op GitHub groen zijn. Gooi nooit werk van een andere sessie weg: geen `git reset --hard`, `git checkout -- .`, `git restore .`, `git clean` of kale `git stash` waar werk van een ander kan staan (de stash is van alle mappen samen).
- Noem een sessie naar Gerhard toe altijd bij haar titel.

## Iets vinden buiten de opdracht

Besluit Gerhard, 31 december 2026, voor alle sessies:

Vind je tijdens je werk iets buiten de opdracht, bepaal dan eerst hoe erg het is. Gaat het om privacy, veiligheid, verlies van gegevens of iets wat voor bezoekers echt kapot is, meld het dan meteen aan Gerhard. Zet al het andere in één regel in docs/later.md en ga door, zonder het uit te zoeken of te bouwen. Noem in je eindverslag alleen hoeveel punten je daar hebt bijgezet. Houd het verslag kort: wat is klaar, wat staat live, welke beslissing is nodig (hoogstens drie vragen, elk met je advies).

## Werkregels

Tijdens het werk draai je alleen de tests die bij je wijziging horen: de nieuwe en aangepaste testbestanden en de bestaande tests van de modules die je raakt. De volledige suite draai je alleen via `scripts/check_and_push.sh`, dat hem vóór het pushen draait op precies de gecommitte code. Wordt het script rood, dan los je het op (ook als de oorzaak buiten de wijziging lijkt te liggen) en draai je het script opnieuw. Wijzig geen code terwijl het script draait.

De suite draait parallel (pytest-xdist, `-n auto`: een werker per kern, elk met een eigen database, eigen tijdelijke mappen en een eigen demoserver op een eigen poort). Zo draai je hem zelf:

- parallel: `.venv/bin/python -m pytest -n auto`;
- serieel (één proces): `.venv/bin/python -m pytest`; het script serieel, als noodrem: `GUF_SERIAL=1 scripts/check_and_push.sh`;
- één bestand of één test los: `.venv/bin/python -m pytest tests/test_charts.py` of `.venv/bin/python -m pytest "tests/test_charts.py::test_round_steps_from_zero"` (zonder `-n`: serieel en meteen klaar).

Tegen PostgreSQL in plaats van SQLite: zet `GUF_TEST_DATABASE_URL` op een PostgreSQL-server (bijvoorbeeld `postgresql://postgres:postgres@127.0.0.1:5432/postgres`); elke werker maakt daar een eigen database en gooit die na afloop weg. Zonder de variabele blijft alles SQLite. Een test ruimt op met de functies van de app (`issues.purge`, `_delete_thread`, `quality.detach_user`, of `remove_users` in tests/conftest.py), niet met losse deletes: PostgreSQL bewaakt de foreign keys.

Faalt de parallelle run op iets dat serieel slaagt, dan is dat een fout in de opstelling die je oplost, geen reden om een test over te slaan.

De tests draaien in willekeurige volgorde (pytest-randomly; installeer alles met `.venv/bin/pip-sync requirements-dev.txt`). Een test mag dus niet afhangen van wat een andere test achterlaat: maak eigen data met unieke teksten, ruim op wat je commit, en tel op gedeelde overzichten (zoals `/moderator`) alleen je eigen items (`?alle=1`, of de toename). tests/conftest.py begint elke test met een lege `flask.g`, een lege databasesessie, lege rate-limit-tellers en een leeg geheugen van afgewezen OWID-grafieken. Faalt een run, dan staat de seed in de uitvoer ("Using --randomly-seed=..."; het script toont hem vóór de run en bij rood, en zet hem bovenaan `.check_and_push.log`); herhaal precies die volgorde met `pytest --randomly-seed=<seed>` (met `-n auto` als de run parallel was: elke werker krijgt dezelfde seed).

Bij elke wijziging die geen zichtbaar verschil hoort te geven (een refactor, een query- of N+1-fix, een migratie, opruimen): vergelijk de pagina's met `scripts/page_snapshot.py`. Neem op met de code van vóór de wijziging (`python scripts/page_snapshot.py opnemen`, bijvoorbeeld met de wijziging in een stash), breng de wijziging aan en vergelijk (`python scripts/page_snapshot.py vergelijken`). Het script rendert alle demo-pagina's, ook de vergrote weergaven, als bezoeker en als lid, in elke ingeschakelde taal (200 pagina's), op dezelfde demodatabase, en geeft per pagina "gelijk" of het verschil; de opname staat buiten git (standaard `$TMPDIR/guf-page-snapshot`). Vergelijk kort na het opnemen: de pagina's noemen tijden ten opzichte van nu. Een verschil dat je niet verwachtte: eerst de oorzaak vinden.

Dezelfde volledige suite draait ook op GitHub (`.github/workflows/tests.yml`): bij elke push naar main, bij een pull request, elke maandag en met de hand, parallel, in willekeurige volgorde (de seed staat in de uitvoer), in twee jobs die allebei groen moeten zijn: op SQLite en op PostgreSQL 18 (de database van productie), met de browsertests (Playwright met Chromium; daar is overslaan een fout: `GUF_REQUIRE_BROWSER=1`). Render deployt main pas als de checks van die commit groen zijn. Een rode run op GitHub los je op bij de bron, net als een rode run van het script. Geen test mag het netwerk gebruiken: tests/conftest.py weigert elke verbinding buiten 127.0.0.1 en laat de test dan falen; Resend, de AI en andere diensten worden in de test zelf nagebootst.

Pakketten en Python liggen overal vast (de Mac, GitHub en Render): Python in `.python-version` (in de root, dat Render leest, en hier) en beide workflows, allemaal dezelfde 3.11-patch (de Python-versie wijzigen gaat via `.python-version` in de root en in `flask_registration/` plus de twee workflows, nooit via een variabele `PYTHON_VERSION` in Render; Render leest `render.yaml` niet, de service is geen Blueprint); elk pakket, ook de indirecte, met versie en hash in `requirements.txt` (de app, Render en pip-audit) en `requirements-dev.txt` (plus de testtools), gemaakt met pip-tools uit `requirements.in` en `requirements-dev.in`; Playwright in `tests/browser/package.json` (`npm ci` in die map). Een pakket toevoegen of bijwerken: pas `requirements.in` (of `requirements-dev.in`) aan, draai `.venv/bin/pip-compile --generate-hashes --allow-unsafe --strip-extras requirements.in` en daarna hetzelfde voor `requirements-dev.in` (een indirect pakket alleen omhoog met `-P <pakket>==<versie>`), dan `.venv/bin/pip-sync requirements-dev.txt`, en commit de .in- en .txt-bestanden samen. Nooit `requirements.txt` of `requirements-dev.txt` met de hand aanpassen. pip-audit en pip-tools staan in geen van beide bestanden: pip-sync haalt pip-audit weg, installeer het zo nodig opnieuw (`.venv/bin/python -m pip install pip-audit`). tests/test_pinned_versions.py bewaakt dit.

`docs/architectuur-en-beveiliging.md` is het openbare overzicht van architectuur en beveiliging: werk het bij in dezelfde stap als een wijziging in de hosting, het uitrollen, de tests, de beveiliging, de sessies of de privacy, zonder open punten of zwakke plekken, geheimen, persoonlijke e-mailadressen of interne namen en adressen bij Render of Neon.

Pushen gaat altijd via `scripts/check_and_push.sh`, nooit met een losse `git push`. Het script draait de volledige suite op de gecommitte code (het stopt bij niet-gecommitte wijzigingen in `flask_registration/`), schrijft de uitvoer naar `.check_and_push.log`, toont de laatste regels en pusht precies die commit naar main, nooit geforceerd, alleen als pytest met 0 eindigt, de code tijdens de run niet veranderde en het nieuwste main erin zit. Draai pytest nooit via een pipe zonder `set -o pipefail` (zoals `pytest | tail`): dan is de afsluitcode die van het laatste commando en lijkt een rode run groen. Lees bij een losse run de afsluitcode van pytest zelf, of schrijf naar een bestand en lees dat.

## Sessies

Besluit Gerhard, 17 december 2026; de code staat in `app/sessions.py`, de grenzen in `config.py` (met een omgevingsvariabele per grens).

- Een lid is na `SESSION_IDLE_HOURS_MEMBER` (24) uur zonder activiteit uitgelogd, wie kan modereren (`User.can_moderate()`: admin, moderator, senior moderator) na `SESSION_IDLE_HOURS_MODERATOR` (2) uur, en iedereen `SESSION_MAX_DAYS` (7) dagen na het inloggen, ook bij steeds activiteit. De sessie is permanent; het cookie leeft zo lang als die laatste grens (`PERMANENT_SESSION_LIFETIME`). De sessie houdt twee tijden bij: inloggen en laatste activiteit.
- Elke plek die inlogt gebruikt `sessions.login(user)`, nooit `login_user` zelf (tests/test_session_timeout.py bewaakt dat).
- Achtergrondverzoeken tellen niet als activiteit: de endpoints in `sessions.BACKGROUND_ENDPOINTS` (de bel en de eventpagina, het live gesprek) en elk verzoek met de kop `X-GU-Background: 1` (de automatische vertalingen). Een nieuw verzoek dat de pagina zelf doet, krijgt die kop of komt in de lijst.
- Na verlopen (besluit 27 december 2026, beide merken): een openbare pagina toont stil als bezoeker, zonder melding, ook na een achtergrondverzoek dat het merkte. Een beschermde pagina en een POST gaan naar inloggen met `next` en `remember_return` (ook voor Google), en alleen daar staat één korte regel dat je bent uitgelogd omdat je een tijd niet actief was; na inloggen terug op die pagina. Een POST wordt niet later alsnog uitgevoerd.
- Concepten blijven in de browser (localStorage, nooit op de server) via één script, `app/static/js/drafts.js`: een veld krijgt `data-draft="<naam>"`, een knop Annuleren `data-draft-cancel`. Ze horen bij één lid, verdwijnen na plaatsen, na Annuleren en na uitloggen (ook automatisch), en blijven alleen staan op de inlogpagina en de pagina waar de sessie verliep. Geen uitleg op het scherm; de privacyverklaring noemt het.

## Ontwerp

Afgeronde design-artboards zijn leidend voor de vormgeving. De artboards staan als statische referentie-HTML in `docs/design/` (bijvoorbeeld `docs/design/gebruiker.html`), met `docs/design/README.md` als overzicht (artboard per scherm, tokens, componenten). Bouw elk UI-scherm visueel conform het betreffende artboardbestand in `docs/design/`; hergebruik niet standaard de bestaande code-markup. De schermopdracht noemt het artboardbestand waar naartoe gebouwd wordt.

Elke pagina staat in het midden (besluit Gerhard, 5 december 2026, stap 1o7). De inhoud staat in één kolom met een vaste maximale breedte en margin-inline auto, nooit links in de brede container (gu-container, 1280px). Smalle pagina's (tekst, formulieren, lijsten) gebruiken dezelfde kolom van 720px als de forumpagina's (gu-forum__inner); brede pagina's (moderator, beheer, tabellen) hun eigen brede kolom, ook in het midden. Geen inline max-width in een template; de breedte komt uit één klasse in kit.css. tests/test_page_column.py bewaakt dat. Uitzondering: het overzicht Denk mee (/gesprekken) is 960px breed vanwege de filters (gu-forum__inner--wide, besluit Gerhard, 27 december 2026). Wikipolitics maakt die klasse in zijn brand.css zo breed als de kop.

## Vertalingen (i18n)

Alle tekst voor de gebruiker gaat via gettext; geen `{% if lang == 'nl' %}`-knips meer (tests/test_i18n_safety.py bewaakt dat). De msgid is Engels, de Nederlandse tekst staat in de catalogus.

Werkwijze na een tekstwijziging, vanuit `flask_registration/`:

1. `pybabel extract -F babel.cfg -k lazy_gettext -k lazy_pgettext:1c,2 -c TRANSLATORS: -o messages.pot app` (zonder `-k lazy_gettext` en `-c TRANSLATORS:` mist extract de labels in Python en de vertalerscommentaren).
2. `pybabel update -i messages.pot -d app/translations -N --no-wrap` is weer veilig: de catalogi bevatten geen ongebruikte msgids meer, dus er ontstaat niets obsolete. Altijd met `-N` (geen fuzzy matching).
3. Vul de nieuwe NL-teksten in (en de EN-msgstr gelijk aan de msgid); geen lege of fuzzy NL-items.
4. `pybabel compile -d app/translations` en commit de .mo mee (Render compileert niet bij de build).

Bij een inhoudelijke wijziging van de privacyverklaring (`app/templates/privacy.html`) altijd `PRIVACY_UPDATED` in `app/routes/main.py` bijwerken: de regel "Laatst bijgewerkt" toont die datum, met Babel opgemaakt in de taal van de lezer (één msgid `Last updated: %(date)s`, geen datum in de vertalingen).

Een vertaling die gelijk is aan de msgid mag alleen als hij op de toegestane lijst van die taal staat (`SAME_AS_MSGID` in tests/test_i18n_safety.py; voor nl is dat `SAME_IN_DUTCH`), met reden. Geen lange of korte streepjes in msgids of vertalingen.

### Het taalregister

`config.py` is de enige plek met talen: `LANGUAGES` (alle talen die het platform kent: code, naam in de eigen taal, Engelse naam, schrijfrichting, `reviewed`: of een moedertaalspreker de vertaling heeft nagelezen, `world`: de woorden voor "de wereld" die een achtergrondcijfer wereldwijd maken, en waar nodig `format`: de locale waarmee Babel opmaakt, zoals en_GB en pt_PT, en `collation`: de volgorde van de eigen letters bij het sorteren, zoals in het Pools, en `own_date_order`: een datum in de volgorde van de taal, zoals 2026年12月8日 in het Japans en Koreaans, in plaats van de vaste patronen als `d MMM y`), `ENABLED_LANGUAGES` (de talen die aanstaan), `DEFAULT_LANGUAGE` (nl: de terugval voor mails zonder opgeslagen taal, migraties en dergelijke), `VISITOR_FALLBACK_LANGUAGE` (en: voor een bezoeker zonder keuze wiens browser om geen ingeschakelde taal vraagt) en `SOURCE_LANGUAGE` (en, de taal van de msgids). Code en templates vragen het register via `app/i18n.py` (`enabled_languages()`, `is_enabled()`, `normalize()`, `language_name()`, `text_direction()`, `is_reviewed()`, `auto_translate_default()`, `collation()`); geen eigen lijsten als `('nl', 'en')`, ook niet in een test: een test die over elke taal gaat, loopt over `config.ENABLED_LANGUAGES`. Een datum met een vast patroon gaat altijd via de filters `dateformat` en `datetimeformat` of `i18n.format_date` en `i18n.format_datetime`, nooit via `flask_babel.format_date` zelf. Namen (landen, steden) sorteren met `countries.sort_key(naam, taal, iso2)`: zonder hoofdletters en accenten, de eigen letters van een taal op hun plek (`collation`), kana in de volgorde van de kana, en een Japanse naam in kanji met zijn leesvorm uit de landenlijst (`sort`). Japans en Koreaans krijgen hun lettertypen en hun regels voor het afbreken met `:lang()` in `colors_and_type.css`, zonder letterspatiëring en hoofdletters (`kit.css`). De taalkiezer in header (voor bezoekers en leden, naast de avatar en in het mobiele menu), footer en profiel is een lus over de ingeschakelde talen. `get_locale` kiest in deze volgorde: sessie, het cookie `lang` (gezet door `/lang/<code>` en bij inloggen via `i18n.remember`, een jaar, functioneel en vermeld op de privacypagina), de browser (Accept-Language), `VISITOR_FALLBACK_LANGUAGE`. Bij inloggen wint de opgeslagen taal van het lid. Code die de taal van het verzoek nodig heeft (de brontaal van nieuwe inhoud, de taal die een `session.clear()` overleeft) gebruikt `i18n.current()`, nooit `session.get('lang', 'nl')`. Automatisch vertalen staat standaard aan voor iedereen wiens taal niet de standaardtaal is.

Een taal aanzetten (voorbeeld de), vanuit `flask_registration/`:

1. Staat de taal niet in `LANGUAGES`, voeg hem toe (code, naam in de eigen taal, Engelse naam voor de AI-prompts, `ltr` of `rtl`, `reviewed`, `world`, en zo nodig `format` en `collation`). Maak eerst een woordenlijst `docs/i18n/glossary_<code>.md` met de kernbegrippen en stijlregels (voorbeeld: `glossary_de.md`).
2. Extract zoals hierboven, dan `pybabel init -i messages.pot -d app/translations -l de --no-wrap`.
3. Vertaal alles in `app/translations/de/LC_MESSAGES/messages.po`: geen lege of fuzzy items. Teksten die gelijk mogen blijven aan de msgid krijgen een eigen lijst in `SAME_AS_MSGID['de']`, met reden.
   Landnamen in `app/data/landenlijst_data.json`: verplicht een eigen naam onder `names` in de nieuwe taal voor de vier politiek gevoelige gebieden (`"sensitive": true`: PS, HK, TW, XK); zij vallen nooit terug op Babel (tests/test_landenlijst_i18n.py faalt anders). Loop daarna eenmalig de Babel-namen van de overige landen in de nieuwe taal na; waar die informeel of fout zijn, neem een eigen naam op. Een naam die niet sorteert zoals hij geschreven wordt (Japans in kanji), krijgt een leesvorm onder `sort` (tests/test_language_lists.py).
4. `pybabel compile -d app/translations` en commit de .po en .mo.
5. Geef de taal een regel voor de aanspreekvorm in `_TRANSLATE_ADDRESS` (app/quality.py), in het Engels en volgens de woordenlijst; een lege regel alleen als de taal geen keuze heeft, zoals Engels (tests/test_translation_rule.py faalt anders).
6. Zet `"de"` in `ENABLED_LANGUAGES`. De catalogustests gelden dan vanzelf ook voor de; draai `scripts/ai_prompt_history.py` (de vertaalregel van de taal komt per merk in de geschiedenis) en de volledige suite.

De vertaalprompt noemt de woorden voor vraagstuk, voorstel, samenvattend voorstel, stelling en bijdrage uit de catalogus van het merk (`i18n.core_terms`: de msgids `Issue`, `Proposal`, `Summary proposal`, `Statement` en `Contribution`). Verandert een van die vijf in een catalogus, gedeeld of van een merk, draai dan na het compileren `scripts/ai_prompt_history.py` opnieuw en neem de verzonden berichten opnieuw op.

Een machinevertaling staat in het register met `"reviewed": False`; de footer zegt dan in die taal dat de pagina automatisch vertaald is. Geef de AI-taalregel voor de kwaliteitsprompt zo nodig een eigen regel in `_OWN_LANGUAGE_RULES` (app/quality.py), zoals voor nl, de, es en fr (je/jij, du, tú, vous). Naleesbestand: `python i18n_review.py export de` schrijft `docs/i18n/review_de.csv` (bron, translator-comment, EN, NL, vertaling; manifest en spelregels bovenaan); na correcties door een moedertaalspreker zet `python i18n_review.py apply de` ze terug in de .po en .mo (met controle op placeholders en streepjes). Exporteer opnieuw na elke wijziging in de catalogus (tests/test_i18n_review.py bewaakt dat het bestand actueel is); zet `reviewed` op `True` als de taal helemaal is nagelezen.

### Een catalogus per merk

Een merk kan per taal een kleine eigen catalogus hebben met alleen de teksten die anders zijn: `app/brands/<slug>/translations/<taal>/LC_MESSAGES/messages.po` (en de .mo). De app leest eerst die van het merk, dan de gedeelde (`i18n.install_brand_catalogues`: het geheugen van Flask-Babel heeft het merk in de sleutel), ook voor meervoud, context, lazy teksten, mails, meldingen en threads. Wikipolitics (`wp`) zegt zo "aanbeveling" en "dialoog" (en "recommendation" en "dialogue") in plaats van "voorstel" en "discussie".

- De msgid is die van de gedeelde catalogus; de catalogus van een merk heeft geen eigen msgids (geen extract of update). Schrijf altijd de hele zin opnieuw, met lidwoord en verwijzing ("het voorstel ... het" wordt "de aanbeveling ... die"), nooit zoeken en vervangen. Placeholders gelijk aan de msgid, geen lege of fuzzy items, geen streepjes.
- Na een wijziging: `pybabel compile -d app/brands/<slug>/translations` en commit de .po en .mo.
- Een nieuwe gedeelde tekst met "voorstel" of "discussie" (nl) of "proposal" of "discussion" (en) krijgt in dezelfde stap een versie in `app/brands/wp/translations/nl` en `en`; tests/test_brand_words.py faalt anders (een tekst die alleen bij gu hoort, staat daar op `NOT_FOR_WP` met reden). Dezelfde test rendert de pagina's, mails en meldingen van Wikipolitics in nl en en.
- Een prompt waarvan een deelnemer de uitkomst leest, noemt de woorden als `{proposal}`, `{proposals}`, `{Proposal}`, `{Proposals}` of `{discussion}` (`tenants.named`, uit de catalogus van het merk); een prompt die alleen intern oordeelt, blijft gelijk. Adressen, namen in de code en de database veranderen niet.

### Inhoud in meerdere talen

De opzet van de machinevertaling (besluiten, label, stemblok, lijsten, achtergrondtaak en vangnet) staat in `docs/i18n/machinevertaling.md`; lees die bij elke bouwstap die inhoud toont of vertaalt.

Van elke tekst van gebruikers en de AI (bijdrage, feitkern, gesprekstitel en eyebrow, AI-uitleg) is er één origineel, in de brontaal van dat object (`Post.source_lang`, `Thread.source_lang`, `QualityAward.post_lang`). Vertalingen staan als cache per taal in de tabel `content_translations` en lopen alleen via `app/content_i18n.py` (`text_for`, `display`, `reader_view`, `translate`, `set_translation`, `invalidate`, `set_label`). Na een bewerking van het origineel: `invalidate`. Verwijder je objecten in bulk (een query-delete, die de ORM-listener overslaat), ruim dan ook hun vertalingen op met `content_i18n.delete_for(<tabel>, ids)`. Vertalingen waarvan het object niet meer bestaat (weesvertalingen) haalt `content_i18n.remove_orphans` bij elke start weg (idempotent, een INFO-regel per objecttype); `/admin/vertalingen` toont hoeveel er nu zijn, en dat hoort 0 te zijn. Een vaste label (zoals de eyebrow "Issue") gaat met `set_label` in elke ingeschakelde taal mee. De oude kolommen per taal (`body_nl`, `title_prefix_en` enzovoort) en `posts.author_badge` bestaan niet meer: bij het opstarten zet `content_migration.migrate` wat er nog in staat over en haalt `content_migration.drop_old_columns` ze daarna weg (idempotent; tests/test_i18n_safety.py bewaakt dat ze niet in de modellen, de database of de code terugkomen). Wat meteen vertaald wordt en wat op verzoek (fase 2): vraagstukken (titel, inleiding, en de titel van hun gesprek), voorstellen (stelling, toelichting), elke versie van een voorstel, de vervolg-updates en feiten (titel en tekst, niet de bron) worden meteen naar alle ingeschakelde talen vertaald (`app/content_jobs.py`): de domeinfunctie roept na aanmaken of bewerken `content_jobs.schedule(obj)` aan (na een bewerking eerst `invalidate`); na de commit start een achtergrondthread met een eigen app context en sessie. De uurtik (`/intern/tik`) is het vangnet (`content_jobs.backfill`, maximaal 200 velden per tik); de achterstand per soort en taal staat op `/admin/vertalingen`, met een knop die hem in één run op de achtergrond wegwerkt. Een vertaling van precies dezelfde tekst wordt hergebruikt. Een pagina roept de AI nooit aan: ontbreekt de vertaling nog, dan het origineel met "Vertaling volgt". Gewone bijdragen, reacties en de toelichting bij het betwisten van een feit worden op verzoek vertaald (de vertaalknop, "altijd vertalen"). In de tests staan de achtergrondstart en het vangnet uit (tests/conftest.py); tests/test_content_jobs.py draait ze zelf met een nep-client.

Het label: elke tekst die in een machinevertaling getoond kan worden, gaat door de macro `mt` in `app/templates/_mt.html` ("Machinaal vertaald uit het <taal> · Origineel tonen", wisselt naar het origineel, beide teksten staan in de pagina; script `_mt_script.html` in base.html). Een feit gebruikt `mt_fact` (titel en tekst samen achter één label). Lijsten gebruiken `mt_inline` (de vertaling, anders het origineel met een taalcode) en laden de vertalingen vooraf met `content_i18n.preload`. Handgeschreven vertalingen en de eigen taal van de lezer krijgen geen label. Bij het stemmen is het origineel de officiële tekst (het stemblok zegt dat).

De landenlijst gebruikt ISO-codes. Elk land heeft in `names` een eigen naam per taal (in nl en en elk land, zodat een Babel-update niets stil verandert); Babel is alleen de terugval voor een taal zonder eigen naam. De politiek gevoelige gebieden (PS, HK, TW, XK, met `"sensitive": true`) hebben in elke ingeschakelde taal een eigen naam en vallen nooit terug op Babel. Waar een taal in een zin niet gewoon het voorzetsel en de naam zegt ("in the Netherlands", "in den Niederlanden", "en los Países Bajos", "aux Pays-Bas"), staat de hele woordgroep onder `in` bij het land (`countries.in_phrase`); zonder die regel gebruikt de zin `in %(name)s` uit de catalogus.
