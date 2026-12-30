# democracyxl.org

De site van DemocracyXL: één statische pagina in het Nederlands voor financiers, partners en mensen die mee willen bouwen. Geen Python, geen database, geen buildstap, geen cookies, geen trackers, geen externe scripts en geen formulieren. Los van de Flask-app in `flask_registration/`, zodat een fout in de ene de andere niet raakt. Besluiten over naam en huisstijl: `flask_registration/docs/democracyxl.md`.

Ontwerp D2 (`democracyxl-d2.dc.html`, goedgekeurd door Gerhard op 29 december 2026) is leidend voor indeling, kleuren, iconen en teksten. De teksten staan er letterlijk in.

## Wat er staat

- `index.html`: de pagina. `css/site.css` en `js/probeer.js` (het blok "Probeer het").
- `404.html`: de pagina voor een adres dat niet bestaat, in dezelfde stijl.
- `fonts/`: Manrope (variabel, latin) met de licentie (SIL OFL, `OFL.txt`).
- `img/`: de foto (Wikimedia Commons, "Buergerrat Demokratie Abstimmung", licentie "Copyrighted free use", maker Bürgerrat Demokratie) op 1600 en 800 pixels breed, in WebP en JPEG.
- `logo/`: het beeldmerk voor licht en donker. `favicon.svg` en `apple-touch-icon.png` (180 px, beeldmerk op wit) komen daaruit.
- `robots.txt`, `sitemap.xml`, `_headers` (headers en cache voor Cloudflare Pages).

## Lokaal kijken

```
cd democracyxl-site
python3 -m http.server 8000
```

Open http://localhost:8000. De headers uit `_headers` (zoals de Content-Security-Policy) gelden dan niet; die stuurt alleen Cloudflare Pages mee.

## Cloudflare Pages

Gekoppeld aan deze repo, met als map (build output directory) `democracyxl-site` en geen buildcommando. Pages serveert de map zoals hij is, met `404.html` voor een adres dat niet bestaat en de headers uit `_headers`. Bestanden in `fonts/` en `img/` krijgen een cache van een jaar: geef een gewijzigd bestand een nieuwe naam.

## Later een Engelse versie

Alle tekst staat in `index.html` (en de namen in de voorbeelden van "Probeer het" in `js/probeer.js`). Een Engelse versie komt als `en/index.html` ernaast, met `lang="en"`, een eigen canonical en `hreflang` op beide pagina's.

## Keuzes en bewuste verschillen met het ontwerp

- Hoofdknop bij hover: het ontwerp maakt hem `#e8674a`, maar donkere tekst haalt daarop maar 3,86 op 1. Bij hover wordt hij koraal-pastel `#fde3db` (contrast ruim boven 4,5).
- De naam van een fase die uit staat: het ontwerp zet het veld op 60 procent dekking, waardoor de tekst onder 4,5 op 1 zakt. Hier wordt de tekst grijs `#566070` op `#f3f7fc`.
- De laatste fase die aan staat kan niet uit (zoals in het ontwerp); de schakelaar zegt dat ook met `aria-disabled`.
- Een link "Naar de inhoud", zichtbaar bij focus, en het blok bovenaan (de titel en de foto) in `<main>`, volgens `docs/toegankelijkheid.md`. Er is niets van te zien.
- De titel van het voorbeeld-event is een `h3` in plaats van `h4`, zodat de koppen in volgorde staan. Hij ziet er hetzelfde uit.
- Het logo van Global Union Forum heeft geen eigen naam voor schermlezers (`aria-hidden`), omdat de kop ernaast de naam al noemt.
- De woordmerken van Wikipolitics en Global Union Forum gebruiken in het ontwerp Inter. Die wordt niet geladen (alleen Manrope staat op de eigen server); zonder Inter op de computer van de bezoeker valt het terug op Arial.
- Witte iconen op de koraal rondjes halen 2,77 op 1. Dat blijft zo: ze zijn decoratie, de tekst ernaast zegt het.
- De meta description is de eerste zin van de intro. De tekst van de 404-pagina staat niet in het ontwerp: één kop, één zin en een knop naar de homepage.
- Het favicon is het beeldmerk voor een lichte achtergrond, zonder aparte donkere versie.
- Beeldmerk en naam zijn samen één inline SVG (besluit Gerhard, 30 december 2026). De bovenkant van de hoofdletters valt gelijk met de bovenkant van het hoofdje van het linkerfiguurtje (y = 40), de grondlijn met de onderkant van het beeldmerk (y = 90); alleen de staart van de y valt eronder. De naam staat in Manrope op 69,44 (de hoofdletters van Manrope zijn 0,72 em hoog). Het beeldmerk blijft 42 px in de kop en 32 px in de footer, de naam is in de kop dus ongeveer 29 px. De opmaak staat in de klasse `woordbeeld`, niet in een style-attribuut, omdat de CSP dat niet toestaat. In de footer heeft de SVG de naam voor schermlezers; in de kop draagt de link die naam.
- `_headers`: de CSP staat alleen eigen bestanden toe, ook `connect-src 'self'` (zonder kan een browser of Lighthouse `robots.txt` niet ophalen). Geen HSTS: dat regelt Cloudflare per domein.

## Controle (29 december 2026)

Lokaal, met een server die de headers uit `_headers` meestuurt.

- Lighthouse 12 (Chromium): mobiel 100 / 100 / 100 / 100 en desktop 100 / 100 / 100 / 100 (prestaties, toegankelijkheid, beste praktijken, SEO). Zonder compressie: Cloudflare comprimeert zelf.
- axe-core 4 (WCAG 2.2 AA en best practices): 0 overtredingen op 375 en 1280 px, op de 404-pagina en na het kiezen van "Korte raadpleging".
- html-validate 9 (aanbevolen regels): `index.html` en `404.html` zonder fouten.
- linkinator: alle eigen links en bestanden geven 200, een onbekend adres geeft 404 met `404.html`.
- In de browser: geen meldingen in de console en geen geblokkeerde bestanden met de CSP aan. Geen horizontaal scrollen op 375, 768 en 1280 px. "Probeer het" werkt met de drie voorbeelden, de schakelaars, de velden, de thema's en de gebieden. Zonder JavaScript toont het blok de stand Standaard.
- Alles wat je kunt aanklikken is minstens 44 px hoog, behalve het mailadres in de lopende tekst (een link in een zin telt niet mee voor de doelgrootte).
