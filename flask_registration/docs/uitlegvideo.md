# Uitlegvideo

Stap 1u (besluit Gerhard, 13 december 2026). Ontwerp: `docs/design/uitlegvideo.html` (artboard 19), leidend voor indeling en teksten.

## Wat er is

- Een videokaart direct onder de titel van de startpagina, op de computer en de telefoon, voor iedereen (ook ingelogde leden). Een klik opent een venster en de video speelt meteen, met geluid en ondertitels, vanaf het begin.
- Een kleine link "Hoe werkt het? (1 min)" aan de rechterkant van de fasebalk van een vraagstuk (de vraagstukpagina en de voorstelpagina, ook binnen een event, en een voorstelgesprek in Het gesprek). Die opent dezelfde video vanaf het hoofdstuk "zo doe je mee" (`join_at`).
- Eén venster per pagina, met de video (`preload="none"`, nooit autoplay), de ondertitels van de taal (standaard aan) en de uitgeschreven tekst in een ingeklapt blok. Sluiten met het kruisje, Escape of een klik naast het venster; de focus gaat terug naar de link.
- De ondertitel staat als gewone tekst direct onder de video (`gu-video__cue`), niet over het beeld (besluit Gerhard, 30 december 2026). Waarom: Chrome op macOS tekent achter de ondertitels van de browser een eigen donkere balk, ook met `background: transparent` bij `::cue` (en met `!important`); over het beeld loopt de tekst bovendien door tekst in de animatie heen. Het blok toont de actieve ondertitel van het eerste spoor (`textTracks[0]`, als tekst, nooit als HTML) en heeft een vaste hoogte, zodat het venster tussen twee zinnen niet verspringt: twee regels op de computer, vier op de telefoon en vijf onder 360 px (de langste zin, Duits, 132 tekens). Aan en uit gaat via de ondertitelknop van de speler zelf: staat het spoor op `showing`, dan staat het blok er (tussen twee zinnen leeg), anders is het weg. Standaard aan de eerste keer dat het venster op een pagina opent; zet de lezer de ondertitels uit, dan blijven ze uit als het venster opnieuw opent. Er wordt niets bewaard (geen cookie, geen localStorage). Buiten volledig scherm verbergt `kit.css` de ondertitels van de browser zelf (twee losse regels, voor Chrome en Safari en voor Firefox); op volledig scherm gelden de gewone ondertitels van de browser. Een iPhone speelt op volledig scherm in zijn eigen speler; daar zet `explainer.js` de klasse `is-fullscreen` (`webkitbeginfullscreen`, `webkitendfullscreen`).
- Zonder JavaScript opent de kaart of de link het mp4-bestand zelf.
- Schakelaar: `EXPLAINER_VIDEO=1` (config.py). Standaard uit; dan verandert er op geen enkele pagina iets.
- Eigen hosting, geen cookies, niets geladen vóór de klik (alleen het kleine beeld van de kaart, lazy). Geen CSP-wijziging: media valt onder `default-src 'self'`.

Code: `app/explainer.py` (`for_language`), `app/templates/_explainer.html` (de macro's `video_card`, `issue_link`, `dialog`), `app/static/js/explainer.js`, de klassen `gu-hero__video*`, `gu-modal--video`, `gu-videoplayer`, `gu-video__cue`, `gu-video__transcript` en `gu-phasebar__video` in `kit.css`. Het venster en het script staan eenmaal onderaan de pagina (base.html), alleen als de pagina een kaart of link toont. Tests: `tests/test_explainer.py` en `tests/test_explainer_browser.py` (de ondertitel in de browser).

De bron om de video opnieuw te maken (animatie, stemmen, scripts) staat buiten de app in `tools/uitlegvideo/` in de root van de repository; zie `tools/uitlegvideo/README.md`.

## De bestanden per taal

In `app/static/brands/gu/video/uitleg/`:

| Bestand | Wat |
|---|---|
| `<lang>.mp4` | de video (H.264 + AAC, faststart) |
| `<lang>.vtt` | de ondertitels |
| `<lang>.json` | `duration` (seconden), `minutes` (op de kaart), `join_at` (seconden, begin van "zo doe je mee"), `join_minutes` (in de link), `transcript` (lijst alinea's, handgeschreven) |
| `poster_vraagstuk_<lang>.jpg` | stilstaand beeld in het venster vanaf een vraagstuk (ontbreekt hij, dan `poster_start.jpg`) |

Voor alle talen samen: `poster_start.jpg` (het venster vanaf de startpagina, zonder tekst) en `poster_thumb.jpg` (het kleine beeld in de kaart).

De taal is altijd die van de lezer (`i18n.current()`). Heeft een taal geen `<lang>.mp4` of `<lang>.json`, dan toont de site in die taal geen kaart, geen link en geen venster.

## Een taal toevoegen

Zet `<lang>.mp4`, `<lang>.vtt`, `<lang>.json` en (bij voorkeur) `poster_vraagstuk_<lang>.jpg` in `app/static/brands/gu/video/uitleg/`. Geen code: de kaart, de link en het venster verschijnen vanzelf in die taal. De teksten van de kaart en de link staan al in elke ingeschakelde taal in de catalogus.
