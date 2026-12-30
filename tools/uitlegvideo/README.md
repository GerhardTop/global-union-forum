# Uitlegvideo: bron

Hiermee maak je de uitlegvideo opnieuw, in vijf talen (nl, en, de, es, fr). De afgewerkte video's staan in `flask_registration/app/static/video/uitleg/`. Besluiten en script: `claude/uitlegvideo.md` in het claude.ai-project.

## Wat erin zit
- `anim/index.html`, `anim/anim.js`: de animatie (SVG en HTML met de echte CSS van de site). `render(t)` tekent het beeld op tijdstip t.
- `anim/lang_<taal>.js`: teksten in beeld per taal, landnamen en de koppeling van de animatie aan de stem. Gemaakt door `gen_lang.py` uit `langdata.py`.
- `anim/timeline.py`: rekent uit wanneer elk deel van de stem begint (`timeline_<taal>.js`).
- `anim/render.py`: filmt de animatie per scène (Playwright met Chrome, 1280 x 720, 30 beelden per seconde).
- `anim/assemble.py <taal>`: plakt de scènes aan elkaar, voegt de stem toe en maakt ondertitels, JSON en de poster bij een vraagstuk (en, de, es, fr). `anim/mux_nl.py` doet dat voor het Nederlands met `voice_nl.m4a`.
- `anim/site/manif_<taal>.png`: schermafbeelding van de manifestpagina per taal.
- `audio/<taal>/beeld01.mp3` tot `beeld11.mp3`: de stem per deel (ElevenLabs, Eleven v4). In `beeld07.mp3` zit 2 seconden rust na de zin over feiten; `beeld07_orig.mp3` is zonder.
- `script_talen.json`: de gesproken tekst per taal.

Stemmen: nl Lotte, en Cristina - Kind & Knowledgable, de Juna - Natural, Authentic, es Lulú - Warm & Natural, fr Emilie - Pro, ja Yoshi M - Calm & Clear Customer Care, pt Claudia - Friendly, pt_BR Fernanda - Formal, Polite and Direct, it Cecilia - Fresh Female Narrator, pl Olenka - Warm & Youthful Female, ko Yoonkyung - Calm Korean Female.

Van ja, pt, pt_BR, it, pl en ko staan de opnames in `audio/<taal>/`, maar de video's voor deze talen zijn nog niet gemaakt (er is nog geen tekst in `script_talen.json` en `langdata.py`).

## Opnieuw maken
1. `tools/uitlegvideo/setup.sh` zet alles klaar in `/home/claude/video`.
2. Tekst in beeld aanpassen: `langdata.py` (of de Nederlandse tekst in `index.html` en `anim.js`), daarna `python3 gen_lang.py`.
3. Nieuwe stem: zet de delen in `audio/<taal>/`, draai `python3 timeline.py <taal>` en `python3 gen_lang.py`.
4. Renderen: `VLANG=<taal> python3 render.py` (alleen één scène: voeg de naam toe, bijvoorbeeld `sc34`).
5. Afmaken: `python3 assemble.py <taal>` (Nederlands: `python3 mux_nl.py`).
6. Controleren: `VLANG=<taal> python3 mont.py <taal>` maakt een overzicht van twaalf beelden.

Let op: elke nieuwe versie van een mp4 blijft in de geschiedenis van git staan (ongeveer 10 MB per taal). Vervang de video's dus niet vaker dan nodig.
