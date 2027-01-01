# Uitlegvideo

Een merk heeft één video of meer. Global Union heeft er één; "Wat er is" beschrijft die, en het venster dat alle merken delen. Wikipolitics heeft er drie: zie "Meer video's per merk".

Stap 1u (besluit Gerhard, 13 december 2026). Ontwerp: `docs/design/uitlegvideo.html` (artboard 19), leidend voor indeling en teksten.

## Wat er is

- Een videokaart direct onder de titel van de startpagina, op de computer en de telefoon, voor iedereen (ook ingelogde leden). Een klik opent een venster en de video speelt meteen, met geluid en ondertitels, vanaf het begin.
- Een kleine link "Hoe werkt het? (1 min)" aan de rechterkant van de fasebalk van een vraagstuk (de vraagstukpagina en de voorstelpagina, ook binnen een event, en een voorstelgesprek in Het gesprek). Die opent dezelfde video vanaf het hoofdstuk "zo doe je mee" (`join_at`).
- Eén venster per pagina, met de video (`preload="none"`, nooit autoplay), de ondertitels van de taal (standaard aan) en de uitgeschreven tekst. Sluiten met het kruisje, Escape of een klik naast het venster; de focus gaat terug naar de link.
- De uitgeschreven tekst (besluit Gerhard, 30 december 2026): een kleine knop "Uitgeschreven tekst" links op de rij van het kruisje (`gu-video__textbtn`, 13 px, onderstreept als een link, `aria-expanded` en `aria-controls`), de tekst zelf onder de ondertitel (`gu-video__transcript`, eerst verborgen). Een klik toont of verbergt hem en schuift hem in het venster in beeld (zonder vloeiende beweging bij `prefers-reduced-motion`); sluiten van het venster klapt hem weer dicht. Bij openen gaat de focus naar het kruisje; de knop staat ervoor in de volgorde van Tab. De bovenste rij met de knop en het kruisje blijft bovenaan in het venster staan als je naar de tekst scrolt (`position: sticky`, wit, boven de video; ook de 8 px erboven horen bij de rij, zodat er niets boven de rij doorheen komt), en het scrollen naar de tekst telt de hoogte van de rij mee, zodat de eerste regel er niet achter valt. De focuslijn van de knop en het kruisje ligt binnen de knop (`inset`): om de knop heen viel hij onder de video en, op de telefoon, buiten de rand van het venster.
- Op de telefoon (besluit Gerhard, 30 december 2026): staand (tot 767 px breed) beslaat het venster de hele breedte en loopt de video van rand tot rand, zonder afgeronde hoeken; de bovenste rij en de ondertitel houden 12 px aan de zijkant. Liggend (hoogte tot 500 px, breedte vanaf 500 px) is de bovenste rij 36 px, staat de ondertitel op 15 px in twee regels over de hele breedte, en is de video zo groot als de hoogte toelaat; de rij en de ondertitel houden de uitsparing van de iPhone vrij (`safe-area-inset`, voor zover de pagina die doorgeeft). De hoogte rekent met `100dvh`, met `100vh` als terugval. Gemeten (Chromium, Firefox, WebKit): 320x568 320 px, 375x553 375 px, 390x664 390 px (was 342), 667x320 415 px (was 211), 844x340 451 px (was 222), op de computer 912 px zoals voorheen; zonder scrollen zolang de uitgeschreven tekst dicht is.
- Geen beeld in beeld: de video heeft `disablepictureinpicture` (dat werkt in Chrome op de computer). iOS kan de video na volledig scherm toch in een zwevend venster zetten; dan zet `explainer.js` hem terug op `inline` (besluit Gerhard, 30 december 2026). Waarom meer dan een poging: WebKit negeert `webkitSetPresentationMode` zolang een wissel van stand loopt (`HTMLVideoElement::webkitSetPresentationMode` in `Source/WebCore/html/HTMLVideoElement.cpp` vraagt eerst `isChangingVideoFullscreenMode()`), en `webkitpresentationmodechanged` komt al aan het begin van die wissel (`HTMLMediaElement::setFullscreenMode`). De wissel is klaar in `didEnterFullscreenOrPictureInPicture`, en direct daarna komt `enterpictureinpicture`. Zo werkt het: bij `webkitpresentationmodechanged` met `picture-in-picture` of bij `enterpictureinpicture` een poging meteen en daarna op ongeveer 300, 800, 1500 en 3000 ms; `enterpictureinpicture` haalt de volgende poging naar voren. Voor elke poging kijkt het script of de video nog zweeft; zo niet, dan stopt het. Hooguit vijf pogingen per keer dat de video gaat zweven, met een teller en een timer die opgeruimd wordt; een nieuwe gebeurtenis tijdens een reeks start geen tweede reeks, en pas als de video terug is op `inline` of `fullscreen` begint de telling een volgende keer opnieuw. Nooit een lus. Speelde de video toen hij ging zweven en staat hij na het terugzetten stil, dan speelt hij verder (`play()`, een weigering stil opgevangen); stond hij stil, dan blijft hij stil. Sluiten van het venster stopt de video altijd en speelt daarna niets meer af; de pogingen om terug te zetten lopen door tot de video niet meer zweeft of het maximum bereikt is. De klasse `is-fullscreen` volgt de echte stand (`webkitPresentationMode` is `fullscreen`). De donkere balk achter de ondertitels op volledig scherm op een iPhone is van de eigen speler van iOS; die is vanuit de pagina niet te veranderen.
- De ondertitel staat als gewone tekst direct onder de video (`gu-video__cue`), niet over het beeld (besluit Gerhard, 30 december 2026). Waarom: Chrome op macOS tekent achter de ondertitels van de browser een eigen donkere balk, ook met `background: transparent` bij `::cue` (en met `!important`); over het beeld loopt de tekst bovendien door tekst in de animatie heen. Het blok toont de actieve ondertitel van het eerste spoor (`textTracks[0]`, als tekst, nooit als HTML) en heeft een vaste hoogte, zodat het venster tussen twee zinnen niet verspringt: twee regels op de computer en liggend op de telefoon, drie staand op de telefoon en vier onder 360 px (de langste zin, Duits, 132 tekens). Aan en uit gaat via de ondertitelknop van de speler zelf: staat het spoor op `showing`, dan staat het blok er (tussen twee zinnen leeg), anders is het weg. Standaard aan de eerste keer dat het venster op een pagina opent; zet de lezer de ondertitels uit, dan blijven ze uit als het venster opnieuw opent. Er wordt niets bewaard (geen cookie, geen localStorage). Buiten volledig scherm verbergt `kit.css` de ondertitels van de browser zelf (twee losse regels, voor Chrome en Safari en voor Firefox); op volledig scherm gelden de gewone ondertitels van de browser. Een iPhone speelt op volledig scherm in zijn eigen speler; daar zet `explainer.js` de klasse `is-fullscreen` (`webkitbeginfullscreen`, `webkitendfullscreen`, `webkitpresentationmodechanged`).
- Zonder JavaScript opent de kaart of de link het mp4-bestand zelf.
- Schakelaar: `EXPLAINER_VIDEO` (per merk, `tenants.setting`; voor gu `EXPLAINER_VIDEO=1` in de omgeving, config.py; voor wp aan in `app/tenants.py`). Standaard uit; dan verandert er op geen enkele pagina iets.
- Eigen hosting, geen cookies, niets geladen vóór de klik (alleen het kleine beeld van de kaart, lazy). Geen CSP-wijziging: media valt onder `default-src 'self'`.

Code: `app/explainer.py` (`for_language`, `for_issue`), `app/templates/_explainer.html` (de macro's `video_card`, `issue_link`, `dialog`), `app/static/js/explainer.js`, de klassen `gu-hero__video*`, `gu-modal--video`, `gu-videoplayer`, `gu-video__top`, `gu-video__textbtn`, `gu-video__cue`, `gu-video__transcript` en `gu-phasebar__video` in `kit.css`. Onderaan de pagina (base.html) staan één venster per video en eenmaal het script, alleen als de pagina een kaart of link toont. Tests: `tests/test_explainer.py`, `tests/test_explainer_browser.py` (de ondertitel in de browser) en `tests/test_wp_videos.py` (Wikipolitics).

De bron om de video opnieuw te maken (animatie, stemmen, scripts) staat buiten de app in `tools/uitlegvideo/` in de root van de repository; zie `tools/uitlegvideo/README.md`. Die van Wikipolitics staat in `tools/uitlegvideo-wikipolitics/` (`LEESMIJ.md`).

## Meer video's per merk

Besluit Gerhard, 1 januari 2027. Elke video heeft een naam (kleine letters) en een eigen map: `app/static/brands/<slug>/video/uitleg/<naam>/`. Van Wikipolitics:

| Naam | Plek |
|---|---|
| `home` | de startpagina: een kaart onder de thema's, met de foto bovenaan erbij |
| `over` | Over ons, in het blauwe blok: alleen het beeld; zonder video de tekening en het motto |
| `vraag` | Over ons, een witte rij onder de vijf stappen; en achter "Hoe werkt het? (1 min)" bij de fasebalk van een vraagstuk |

- Een template vraagt een video met `explainer_video(name='home')`; zonder video in de taal van de lezer is dat leeg en staat er niets. Op de lijst met vraagstukken staat geen video.
- De link bij de fasebalk (gedeeld) gebruikt `explainer_issue()`: de video die het merk kiest met de instelling `EXPLAINER_ISSUE_VIDEO` (wp: `vraag`), anders zijn ene video (gu). Bij wp staat de link vanaf 761 px boven de balk: de pijl van het blok eronder rekent met de volle breedte van de balk.
- Heeft het merk geen stemfase (`PHASES` zonder `stemmen`), dan staat de link naar een met `EXPLAINER_ISSUE_VIDEO` gekozen video er niet: in de video `vraag` wordt over stemmen gepraat. Op Over ons blijft de video wel staan. Voor de link van Global Union geldt dit niet.
- Elke video heeft een eigen venster (`guExplainer-<naam>`) met zijn eigen bestand, ondertitels, uitgeschreven tekst en beeld; `data-explainer="<naam>"` op de link opent het. Twee video's op een pagina lopen dus nooit door elkaar. Zet de lezer de ondertitels uit, dan geldt dat voor beide.
- De kaarten van wp staan in `app/templates/brands/wp/_video.html` en `brand.css` (`wp-video*`, `wp-about__video`). Eén link per kaart, die de hele kaart beslaat: het beeld is aan te klikken zonder tweede stop voor Tab. De naam voor schermlezers zegt welke video het is. Tot 900 px (het blauwe blok tot 1010 px) staat het beeld boven de tekst, over de volle breedte.

## De bestanden per taal

Eén video, in `app/static/brands/gu/video/uitleg/`:

| Bestand | Wat |
|---|---|
| `<lang>.mp4` | de video (H.264 + AAC, faststart) |
| `<lang>.vtt` | de ondertitels |
| `<lang>.json` | `duration` (seconden), `minutes` (op de kaart), `join_at` (seconden, begin van "zo doe je mee"), `join_minutes` (in de link), `transcript` (lijst alinea's, handgeschreven) |
| `poster_vraagstuk_<lang>.jpg` | stilstaand beeld in het venster vanaf een vraagstuk (ontbreekt hij, dan `poster_start.jpg`) |

Voor alle talen samen: `poster_start.jpg` (het venster vanaf de startpagina, zonder tekst) en `poster_thumb.jpg` (het kleine beeld in de kaart).

Een video met een naam, in `app/static/brands/<slug>/video/uitleg/<naam>/`: dezelfde `<lang>.mp4`, `<lang>.vtt` en `<lang>.json`, en voor alle talen samen `poster.jpg` (1280 x 720, zonder afspeelknop) en `poster_thumb.jpg` (dezelfde, 640 breed: `sips -s format jpeg -s formatOptions 80 --resampleWidth 640 poster.jpg --out poster_thumb.jpg`). Zonder `join_at` begint ook de link bij een vraagstuk bij 0, zonder `join_minutes` noemt hij `minutes`.

De taal is altijd die van de lezer (`i18n.current()`). Heeft een taal geen `<lang>.mp4` of `<lang>.json`, dan toont de site in die taal geen kaart, geen link en geen venster.

## Een taal toevoegen

Zet `<lang>.mp4`, `<lang>.vtt`, `<lang>.json` en (bij voorkeur) `poster_vraagstuk_<lang>.jpg` in `app/static/brands/gu/video/uitleg/`. Geen code: de kaart, de link en het venster verschijnen vanzelf in die taal. De teksten van de kaart en de link staan al in elke ingeschakelde taal in de catalogus.

Bij meer video's: zet `<lang>.mp4`, `<lang>.vtt` en `<lang>.json` in de map van elke video (wp: `home`, `over` en `vraag`). Het beeld geldt voor elke taal. Een video die in een taal nog ontbreekt, blijft daar weg; de andere verschijnen. Wikipolitics heeft nl, en, de, es en ja; Frans, Portugees en Italiaans ontbreken nog.
