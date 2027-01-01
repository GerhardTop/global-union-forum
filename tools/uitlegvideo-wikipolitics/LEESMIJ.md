# Uitlegvideo's Wikipolitics: bron
- `talen.json`: gesproken tekst per taal (16 delen: home 6, over 5, vraag 5).
- `stem/<taal>.mp3`: een opname per taal uit ElevenLabs (Eleven v4, stabiliteit 50%, gelijkenis 75%), met `[long pause]` tussen de delen.
- `stem.py <taal>`: knipt de opname, zet het volume op -20 LUFS en maakt tijdlijn, ondertiteling en json.
- `lib.js`, `grondlib.js`, `films.js`: de animatie. `teken(film, t)` tekent het beeld op tijd t.
- `final.py <taal> <film>`: rendert de video (Playwright met Chrome, 1280 x 720, 30 beelden per seconde).
- `grond.js`: de startbeelden.
Een taal toevoegen: tekst in talen.json (evenveel zinnen per deel als in het Nederlands), stem opnemen, stem.py en final.py draaien.
In talen.json staat bij Japans Wikipolitics in gewone letters; in de opname is het uitgesproken als ウィキポリティクス.
