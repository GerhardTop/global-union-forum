# Uitlegvideo

Stap 1u (besluit Gerhard, 13 december 2026). Ontwerp: `docs/design/uitlegvideo.html` (artboard 19), leidend voor indeling en teksten.

## Wat er is

- Een videokaart direct onder de titel van de startpagina, op de computer en de telefoon, voor iedereen (ook ingelogde leden). Een klik opent een venster en de video speelt meteen, met geluid en ondertitels, vanaf het begin.
- Een kleine link "Hoe werkt het? (1 min)" aan de rechterkant van de fasebalk van een vraagstuk (de vraagstukpagina en de voorstelpagina, ook binnen een event, en een voorstelgesprek in Het gesprek). Die opent dezelfde video vanaf het hoofdstuk "zo doe je mee" (`join_at`).
- Eén venster per pagina, met de video (`preload="none"`, nooit autoplay), de ondertitels van de taal (standaard aan) en de uitgeschreven tekst. Sluiten met het kruisje, Escape of een klik naast het venster; de focus gaat terug naar de link.
- De uitgeschreven tekst (besluit Gerhard, 30 december 2026): een kleine knop "Uitgeschreven tekst" links op de rij van het kruisje (`gu-video__textbtn`, 13 px, onderstreept als een link, `aria-expanded` en `aria-controls`), de tekst zelf onder de ondertitel (`gu-video__transcript`, eerst verborgen). Een klik toont of verbergt hem en schuift hem in het venster in beeld (zonder vloeiende beweging bij `prefers-reduced-motion`); sluiten van het venster klapt hem weer dicht. Bij openen gaat de focus naar het kruisje; de knop staat ervoor in de volgorde van Tab.
- Op de telefoon (besluit Gerhard, 30 december 2026): staand (tot 767 px breed) beslaat het venster de hele breedte en loopt de video van rand tot rand, zonder afgeronde hoeken; de bovenste rij en de ondertitel houden 12 px aan de zijkant. Liggend (hoogte tot 500 px, breedte vanaf 500 px) is de bovenste rij 36 px, staat de ondertitel op 15 px in twee regels over de hele breedte, en is de video zo groot als de hoogte toelaat; de rij en de ondertitel houden de uitsparing van de iPhone vrij (`safe-area-inset`, voor zover de pagina die doorgeeft). De hoogte rekent met `100dvh`, met `100vh` als terugval. Gemeten (Chromium, Firefox, WebKit): 320x568 320 px, 375x553 375 px, 390x664 390 px (was 342), 667x320 415 px (was 211), 844x340 451 px (was 222), op de computer 912 px zoals voorheen; zonder scrollen zolang de uitgeschreven tekst dicht is.
- Geen beeld in beeld: de video heeft `disablepictureinpicture`. Zet iOS de video toch in een zwevend venster (`webkitpresentationmodechanged` met `picture-in-picture`), dan zet `explainer.js` hem één keer terug op `inline`, zonder lus als dat niet lukt; `enterpictureinpicture` gaat met `document.exitPictureInPicture()` terug. De klasse `is-fullscreen` volgt de echte stand (`webkitPresentationMode` is `fullscreen`). Sluiten van het venster stopt de video altijd, ook een zwevende.
- De ondertitel staat als gewone tekst direct onder de video (`gu-video__cue`), niet over het beeld (besluit Gerhard, 30 december 2026). Waarom: Chrome op macOS tekent achter de ondertitels van de browser een eigen donkere balk, ook met `background: transparent` bij `::cue` (en met `!important`); over het beeld loopt de tekst bovendien door tekst in de animatie heen. Het blok toont de actieve ondertitel van het eerste spoor (`textTracks[0]`, als tekst, nooit als HTML) en heeft een vaste hoogte, zodat het venster tussen twee zinnen niet verspringt: twee regels op de computer en liggend op de telefoon, drie staand op de telefoon en vier onder 360 px (de langste zin, Duits, 132 tekens). Aan en uit gaat via de ondertitelknop van de speler zelf: staat het spoor op `showing`, dan staat het blok er (tussen twee zinnen leeg), anders is het weg. Standaard aan de eerste keer dat het venster op een pagina opent; zet de lezer de ondertitels uit, dan blijven ze uit als het venster opnieuw opent. Er wordt niets bewaard (geen cookie, geen localStorage). Buiten volledig scherm verbergt `kit.css` de ondertitels van de browser zelf (twee losse regels, voor Chrome en Safari en voor Firefox); op volledig scherm gelden de gewone ondertitels van de browser. Een iPhone speelt op volledig scherm in zijn eigen speler; daar zet `explainer.js` de klasse `is-fullscreen` (`webkitbeginfullscreen`, `webkitendfullscreen`, `webkitpresentationmodechanged`).
- Zonder JavaScript opent de kaart of de link het mp4-bestand zelf.
- Schakelaar: `EXPLAINER_VIDEO=1` (config.py). Standaard uit; dan verandert er op geen enkele pagina iets.
- Eigen hosting, geen cookies, niets geladen vóór de klik (alleen het kleine beeld van de kaart, lazy). Geen CSP-wijziging: media valt onder `default-src 'self'`.

Code: `app/explainer.py` (`for_language`), `app/templates/_explainer.html` (de macro's `video_card`, `issue_link`, `dialog`), `app/static/js/explainer.js`, de klassen `gu-hero__video*`, `gu-modal--video`, `gu-videoplayer`, `gu-video__top`, `gu-video__textbtn`, `gu-video__cue`, `gu-video__transcript` en `gu-phasebar__video` in `kit.css`. Het venster en het script staan eenmaal onderaan de pagina (base.html), alleen als de pagina een kaart of link toont. Tests: `tests/test_explainer.py` en `tests/test_explainer_browser.py` (de ondertitel in de browser).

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
