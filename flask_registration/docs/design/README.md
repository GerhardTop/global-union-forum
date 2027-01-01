# Design-referentie

Artboards in `docs/design/` zijn leidend voor de indeling en de teksten; maten en kleuren komen altijd uit de klassen en tokens in `app/static/css/kit.css` en `app/static/css/colors_and_type.css`. Voor kleuren, focus en toegankelijkheid is `docs/toegankelijkheid.md` leidend.

Als er een afgerond design-artboard is, is dat leidend voor de vormgeving van dat scherm. Bouw het scherm naar het artboard; hergebruik niet standaard de bestaande markup. De forum-design-tokens staan hieronder (ze komen uit de .gu-stijl van de artboards), niet uit een generieke design-systeem-referentie.

## Moderatorschermen en hun artboard
De artboards staan als statische referentie-HTML in deze map (`docs/design/`). Bouw elk scherm visueel conform het betreffende bestand.

| Scherm | Route | Artboardbestand |
|--------|-------|----------|
| Moderator overzicht | /moderator | docs/design/main.html |
| Melding beoordelen | /moderator/melding/... | docs/design/beoordelen.html |
| Beheer-menu op het vraagstuk (ingang van verwijderen en archiveren) | /vraagstuk/<id> (cockpit, menu "Beheer") | docs/design/toegang.html |
| Verwijderen | /vraagstuk/<id>/verwijderen (verwijderbevestiging) | docs/design/verwijderen.html |
| Gebruiker (gepland) | (gebruikersmoderatie) | docs/design/gebruiker.html |
| Meldingen instellen | /profiel/meldingen | docs/design/notificaties.html |
| Meldingen: het belletje in de kop (met en zonder aantal), de pagina Meldingen met ongelezen en gelezen regels, de lege pagina en de samenvattingen (meldingen, stap M1) | kop, /meldingen, /meldingen/samenvatting | docs/design/meldingen.html |
| Voorstel bekijken en aanpassen, met de dialoog per versie (PROPOSAL_DIALOGUE, 30 december 2026), en het samenvattende voorstel als deelnemer, als maker en in de eindstemming (FINAL_VOTE_PHASE, 1 januari 2027) | /vraagstuk/<id>/voorstel/<pid> | docs/design/voorstel.html |
| Voorstellen vergroot (in-pagina) | /vraagstuk/<id>/voorstel/<pid> (vergroot) en /vraagstuk/<id> (vergroot) | docs/design/voorstel-vergroot.html |
| Feit toevoegen (in-pagina) | /vraagstuk/<id> (feitenkolom vergroot, invoervak) | docs/design/feit-toevoegen.html |
| Feitacties op de kaart | /vraagstuk/<id> (feitenkolom vergroot) | docs/design/feit-acties.html |
| Vervolg (tijdlijn) | /vraagstuk/<id> (vervolgfase) | docs/design/vervolg.html |
| Vraagstuk beheren (moderatie) | /moderator/vraagstuk/<id>/beheer | docs/design/beheer.html |
| Achtergrondcijfer in de feitenkolom (stap 1e) | /vraagstuk/<id> (feitenkolom) | docs/design/achtergrondcijfers-kolom.html |
| Achtergrondcijfer uitgeklapt, de grafiekpagina (stap 1f) | nieuwe route, wordt in stap 1f bepaald | docs/design/achtergrondcijfers-uitgeklapt.html |
| Vragen bij de eerste stem (representativiteit, stap 1c) | /vraagstuk/<id>/voorstel/<pid> (stemblok, direct na de eerste stem) | docs/design/representativiteit-vragen.html |
| Wie stemde mee, bij de uitslag (representativiteit, stap 1d) | /vraagstuk/<id> (cockpit, bij de uitslag) | docs/design/representativiteit-uitslag.html |
| Mijn profiel, nieuwe indeling | /profile | docs/design/profiel.html |
| Eventpagina met het menu-item Event, en een vraagstuk binnen het event met de link terug (events, stap 1d, 1e, 1o3) | /<code> en /vraagstuk/<id> binnen een event | docs/design/event-pagina.html |
| Stemblok bij een event, Iedereen mag stemmen aan en uit (events, stap 1f) | /vraagstuk/<id>/voorstel/<pid> (stemblok) | docs/design/event-stemblok.html |
| Formulier Nieuw event en de eventinstellingen (events, stap 1c en 1h) | /events/nieuw en /events/<code>/instellingen | docs/design/event-formulier.html |
| Eventpagina zonder vraagstukken (events, stap 1h) | /<code> | docs/design/event-leeg.html |
| Eventpagina voor een bezoeker zonder account (events, stap 1i) | /<code> | docs/design/event-geen-account.html |
| Eén fase voor het hele event, en een gepland event (events, stap 1j) | /<code> | docs/design/event-fase.html |
| Nieuw vraagstuk: de planning per fase, zonder en met een samenvattend voorstel (FINAL_VOTE_PHASE, 1 januari 2027) | /gesprekken/nieuw | docs/design/nieuw-vraagstuk.html |
| Nieuw vraagstuk binnen een event (events, stap 1j) | /gesprekken/nieuw?event=<code> | docs/design/event-vraagstuk.html |
| Bevestiging bij een volgende fase van een event (events, stap 1k) | /events/<code>/volgende-fase | docs/design/event-fase-bevestig.html |
| Een event met de hand sluiten en weer openen (K28, EVENT_MANUAL_CLOSE, 30 december 2026): Beheer open en gesloten, de twee bevestigingen, de dagen in de instellingen, drie toestanden bij een vraagstuk | /events/<code>/beheer, /events/<code>/sluiten | docs/design/event-sluiten.html |
| Een event verwijderen (events, stap 1m) | /events/<code>/verwijderen | docs/design/event-verwijderen.html |
| Vervallen sinds stap 1o3 (K22): Denk mee voor een deelnemer van een niet publiek event (events, stap 1n) | /gesprekken | docs/design/denkmee-deelnemer.html |
| Events: eventcode, jouw events met tijdzone-icoon, potlood en prullenbakje, niet meer meedoen (events, stap 1g, 1o3) | /events | docs/design/event-events.html |
| Na afloop publiek maken (events, stap 1d en 1h) | /<code> (kaart voor de organisator) | docs/design/event-delen.html |
| De toestand bij de gegevens, ook buiten events, en het tijdzone-icoon achter de tijd (stap 1o6) | /vraagstuk/<id>, /<code>, /forum/<id> | docs/design/toestand.html |
| Nieuw: het blauwe puntje voor de titel in de lijsten en op de vraagstukpagina, het puntje achter het menu-item Event, en de soort en de datum klein achter de maker (stap 1q) | /<code>, /gesprekken, /vraagstuk/<id>, kop | docs/design/nieuw.html |
| Beheer van een event door de organisator: de knop Beheer op de eventpagina, de pagina met Meldingen en Vraagstukken, en de lege toestand (stap 1q2, K26) | /<code>, /events/<code>/beheer | docs/design/event-beheer.html |
| Familietest 2: het profiel met Opgeslagen, Optioneel en het landveld; de melding na melden; de meldknop bij een vraagstuk; de eventpagina van de organisator; de beheerpagina in drie toestanden; de keuze Na afloop (stap 1r, K27) | /profile, /vraagstuk/<id>, /<code>, /events/<code>/beheer, /events/<code>/instellingen | docs/design/familietest-2.html |
| Startpagina: de hero met acht blokjes naast de alinea's (computer) en als openklapbare blokjes (telefoon) (stap 1s, familietest punt b) | / | docs/design/home-hero.html |
| Denk mee: zoeken, gebied, land, sorteren en stand; het gebied in Nieuw vraagstuk (stap 1t, familietest punt f) | /gesprekken, /gesprekken/nieuw | docs/design/zoeken-filteren.html |
| Een andere grafiek vragen, en Grafiek vragen in de kolom Feiten (stap 1t) | /vraagstuk/<id>/cijfer/<post_id>, /vraagstuk/<id> | docs/design/andere-grafiek.html |
| Discussie: sorteren op Beste of Tijd, met het i-knopje (stap 1t, familietest punt a) | /vraagstuk/<id> (discussie), Het gesprek | docs/design/discussie-sorteren.html |
| Uitlegvideo: videokaart onder de titel van de startpagina (computer en telefoon) en het venster na een klik (stap 1u, familietest punt c) | / | docs/design/uitlegvideo.html |
| Aanmeldformulier (artboard 20): A de oude toestand ter vergelijking; B computer en C telefoon (sterretje bij de verplichte velden, korte velden smaller, hint onder de gebruikersnaam, onder je eigen naam meedoen (optioneel), alleen de gedragsregels, vinkje 16 jaar of ouder); D de gebruikersnaam na aanmelden met Google | /aanmelden, /kies-gebruikersnaam | docs/design/aanmelden.html |

Main.html toont nu ook de ingang naar het vraagstukbeheer: in de rechterkolom "Vraagstukken beheren" staat per vraagstuk een Beheer-link naar docs/design/beheer.html. Toegang.html is niet het rollenbeheer, maar de ingang van de verwijder-flow: het Beheer-menu op het vraagstuk (fasen beheren, archiveren, verwijderen). Gebruiker.html (gebruikersmoderatie: waarschuwingen, schorsingen, account verwijderen) is een geplande functie en nog niet gebouwd.

De bestanden zijn statisch, alleen om naar te kijken en naartoe te bouwen; ze zijn geen onderdeel van de app. De duur-knoppen in gebruiker.html staan op 7 en 30 dagen (de gekozen schorsingsduur).

## Design-tokens (uit de artboards)
globe #3ab0f0 · globe-deep #1b74b8 · europe #0077cc · ink #141b22 · paper #ffffff · night #0f1923
americas #d8232a · africa #e09400 · oceania/groen #108a4e
grijs: n50 #f5f7f9 · n100 #eef1f5 · n200/border #e4e9ef · n300 #d3dae2 · n400 #a7b1bd · n500 #6c7683 · n600 #525c69 · n700 #3a434e
font: Inter. schaduw: 0 1px 2px rgba(15,25,35,.04), 0 6px 20px rgba(15,25,35,.05)
In de repo heten deze tokens --gu-* (colors_and_type.css); ze komen grotendeels overeen. Gebruik de --gu-* tokens, en val terug op de exacte waarde hierboven waar een accent moet kloppen (globe-deep, de groene "behandeld"-tegels, de leeftijd-pills).

## Componenten (uit de artboards)
- card: #fff, 1px var(--border), radius 14px, schaduw.
- pill: inline-flex, 12px/500, padding 2px 9px, radius 999px, bg n100, kleur n600, border. count-pill: bg #eaf2fb, border #c5dcf4, kleur #1b5e9a, bold.
- leeftijd-pill: hot = bg #fcecec/border #f0c9cb/kleur #a3282c; warm = bg #fff3e0/border #f0d9b0/kleur #8a5a12; neutraal = n100.
- btn: 13px/500, padding 8px 14px, radius 8px. btn--primary = bg globe-deep, wit. btn--sm = kleiner.
- kpi: padding 14px 16px; num 25px/600; label 12px n600. "Behandeld"-tegels: bg #f3f8f4, border #d6e8dc, num in oceania-groen.
- seg (tabbalk): inline-flex, bg n100, border, radius 9px, padding 3px; knop 13px/500 radius 7px, kleur n600; actief = bg #fff, kleur ink, schaduw; telling .c 11px n500, actief in globe-deep.
- mrow (lijstregel): flex, align-start, gap 12px, padding 14px 16px; scheidingslijn n100 tussen regels.

## Overzicht (Main.dc.html), lay-out
- Kop: eyebrow "Beheer" + H1 "Moderator".
- Eén rij van 6 kengetallen (grid 6x1fr): Meldingen, Bezwaren, Door de AI, Zonder AI-oordeel, Behandeld totaal (groene tegel), Behandeld door jou (groene tegel).
- Twee kolommen (1fr 400px). Links: één card-bak met in de kop de seg-tabbalk (Alle, Meldingen, Bezwaren, Door de AI, Zonder AI-oordeel) + een regel "N meldingen, door deelnemers" + zoekveld + sorteren; daaronder compacte mrow-regels (citaat, vraagstuk-pill met gekleurde pijl, auteur, reden met "toon"-link, rechts een count-pill, een leeftijd-pill en een knop "Beoordelen"); footer "Toon alle N meldingen". Rechts (aside): twee kaartjes (Oudste wachttijd in rood, Lopende vraagstukken), "Recente vraagstukken" (+pill "waar jij aan werkte"), en "Fasebeheer" (+pill "N klaar") met per vraagstuk "fase X naar Y" en knop "Volgende fase".

## Beoordelen (Beoordelen.dc.html), lay-out
- Kruimelpad (Moderator / vraagstuk / Gemelde bijdrage), eyebrow "Melding beoordelen", H1 "Bijdrage in <vraagstuk>", context-pills.
- Twee kolommen (1fr 420px). Links: card "De bijdrage in het gesprek" met vraagstuk-contextbalk, het bovenliggende bericht gedimd, de gemelde bijdrage uitgelicht (linkerrand in africa-kleur, lichte achtergrond), de reactie eronder gedimd; daaronder card "Meldingen bij deze bijdrage" met per melding de melder, diens cijfers en de reden. Rechts (aside): card "Beslissing" met drie knoppen (Niets doen / Verplaatsen naar achtergrond / Verbergen), een toelichtingsveld voor het logboek en uitleg; daaronder een tip-card.

## Wikipolitics (ontwerp 2, stap 4)

`docs/design/wikipolitics/` is het ontwerp van Wikipolitics (besluit B15), leidend voor het merk `wp`:

- `homepage.html`: de home (`app/templates/brands/wp/index.html`);
- `vraagstuk-fase1.html` tot en met `vraagstuk-fase5.html`: de pagina van een vraagstuk in elke fase, met de fasebalk en het blok "Nu, Wat kun jij doen?, Daarna" (`issues/_phase_guide.html`, instelling `PHASE_GUIDE`);
- `over-ons.html`: Over ons (`app/templates/brands/wp/about.html`, 30 december 2026), met de foto's uit `app/static/brands/wp/assets/`. De `cqi`-maten komen van het ontwerpprogramma; de site gebruikt `vw` met `clamp`;
- `schermen/`: schermafdrukken van de home en de vijf fasen op 1280 en 390 pixels.

Open de pagina's los in een browser; ze laden Inter van Google, de site doet dat niet. Maten en kleuren komen uit `kit.css`, de tokens van het merk (`COLORS` in `app/tenants.py`) en `app/static/brands/wp/brand.css`. Waar de site afwijkt en waarom, staat in `docs/multitenant-plan.md` (16). De drie voorbeeldpagina's van stap 3 (B13) zijn vervangen.
