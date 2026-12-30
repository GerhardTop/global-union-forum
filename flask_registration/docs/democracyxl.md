# DemocracyXL

Naam, huisstijl en site van het platform en de stichting. Besluiten van Gerhard Top, december 2026.

## Naam

- Het platform en de stichting heten DemocracyXL. Bij de KvK: Stichting DemocracyXL; internationaal: DemocracyXL Foundation. Schrijfwijze overal DemocracyXL, met hoofdletters XL.
- Betekenis van XL: meer democratie. Iedereen denkt mee, niet alleen politici, en meer landen die democratisch worden.
- Eerdere werknamen: Open Politics Platform en Open Democracy Platform. Bestandsnamen in deze repo met open-democracy-platform mogen blijven staan.
- Aandachtspunt: XL kan klinken als "meer, groter" in plaats van "beter". Leg de betekenis daarom uit waar dat past.

## Logo

- Beeldmerk: drie figuren (rondje als hoofd, afgeronde staaf als lijf) die van links naar rechts groter worden. Meer mensen denken mee.
- Kleuren: donker #2d3440, blauw #2f6db3, koraal #f0795b. Op een donkere achtergrond: wit, lichtblauw #8fbaf0, koraal.
- Naam naast het beeldmerk: "Democracy" in de tekstkleur, "XL" vet (800) in blauw #2f6db3 (op donker #8fbaf0). Lettertype Manrope.
- Uitlijning (besluit 30 december 2026): beeldmerk en naam zijn samen één SVG (viewBox 0 0 565 110). De bovenkant van de hoofdletters ligt gelijk met de bovenkant van het hoofdje van het linkerfiguurtje (y 40), de grondlijn met de onderkant van het beeldmerk (y 90); alleen de staart van de y valt eronder. Het beeldmerk is 42 px in de kop en 32 px in de footer.
- Bestanden: democracyxl-site/logo/ in de repo (svg, viewBox 0 0 100 100).

## Huisstijl (ontwerp D2)

- Alleen de drie logokleuren, vol of als pastel: blauw #2f6db3 en #dbe8f7, koraal #f0795b en #fde3db, donker #2d3440 en #e4e7ec. Lichtblauwe vlakken: #e6f0fa. Lijnen en randen: #d8e2ee. Grijze tekst: #566070 en #4b5565.
- Geen groen, geen kleurverloop.
- Blokken op de pagina om en om wit en lichtblauw, te beginnen met wit. De footer is donker.
- Lettertype Manrope, op de eigen server (geen Google Fonts, vanwege privacy).
- Knoppen: hoofdknop koraal met donkere tekst; tweede knop met blauwe rand.

## Site (democracyxl.org)

- Eén pagina voor financiers, partners en mensen die mee willen bouwen. In het Nederlands.
- Statisch: geen database, geen cookies, geen formulieren, geen trackers. Contact via info@democracyxl.org.
- Bron: de map democracyxl-site/ in deze repo. Los van de Flask-app, zodat een fout in de ene de andere niet raakt.
- Hosting: Cloudflare Pages, gekoppeld aan deze repo (map democracyxl-site/). DNS van democracyxl.org staat bij Cloudflare; mail via Resend.
- Wikipolitics en Global Union Forum staan er als initiatieven op, elk met hun eigen logo.

## Aandachtspunten

- "Open source" pas noemen als de code echt openbaar is.
- Global Union Forum heeft een standpunt (het manifest), Wikipolitics is neutraal. De site beschrijft ze daarom apart.
- De pagina "Jouw raadpleging, jouw woorden" laat instellingen zien die voor Wikipolitics al bestaan (fases, kolommen, thema's, gebied). Beloof niets wat het platform nog niet kan.
