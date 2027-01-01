V={'Home': ('Samen tot beleid komen', [('Er is altijd wel iets dat beter kan. Bij jou in de straat, of ergens anders op de wereld.', 'De gele uitlegger loopt binnen en wijst. Daarachter verschijnen een huis, een landkaartje en een wereldbol, in de stijl van de iconen op de homepage.'), ('Maar praat je over politiek, dan wordt het al snel ruzie. En partijen zetten zich vaak tegen elkaar af, in de hoop op meer stemmen.', 'Blauw en rood praten tegelijk. Hun tekstballonnen botsen en stuiteren terug. Donkerblauw kijkt ernaar. Daarna duwen twee grijze spreekgestoeltes elkaar weg (geen partijnamen of partijkleuren).'), ('Toch kan het ook anders. Zet gewone mensen bij elkaar, laat ze rustig praten, en vaak komen ze er samen uit. Op Wikipolitics doen we dat online. Met feiten, goede vragen, en door naar elkaar te luisteren.', 'Het wordt rustig. Blauw toont een feit, rood stelt een vraag, donkerblauw luistert (streepjes als ogen). De ballonnen haken in elkaar.'), ('Dus waar wil jij het over hebben?', 'De themategels van de homepage springen een voor een in beeld (alleen iconen). De uitlegger tikt er een aan.'), ('Weet je nog niet wat je ervan vindt? Geen probleem. Stel gewoon een vraag. Dat helpt ons ook!', 'Een nieuw figuurtje aarzelt aan de rand. De anderen maken plaats. Het nieuwe figuurtje steekt een hand op en stelt de vraag. Bij de anderen gaat een lampje branden.'), ('Hoe meer mensen meepraten en het samen eens worden, hoe groter de kans dat de politiek er iets mee doet.', 'De groep wordt steeds groter. Boven de hoofden verschijnen vinkjes. Bij het parlement gaat de vlag omhoog. Slotbeeld: twee ballonnen worden het logo.')]), 'Over ons': ('Een online beraad voor iedereen', [('Politiek gaat over ons allemaal. Dus waarom zouden we het alleen aan politici overlaten?', 'De uitlegger staat alleen naast een spreekgestoelte en wenkt de anderen erbij.'), ('Op steeds meer plekken praten inwoners zelf mee, in een burgerberaad. Een groep heel verschillende mensen geeft dan samen advies. Maar meestal moet je daarvoor worden ingeloot.', 'Figuurtjes in allerlei vormen en kleuren zitten in een kring. Een lootje dwarrelt naar één van hen.'), ('Bij Wikipolitics hoeft dat niet. Ben je zestien of ouder? Dan doe je gewoon mee, waar je ook woont. En schrijft iemand in een andere taal, dan wordt dat automatisch vertaald.', 'De kring wordt steeds groter, tot het beeld vol is. Een ballon met streepjes vliegt van de een naar de ander en verandert onderweg van vorm en kleur (vertalen).'), ('Zelf kiezen we geen kant. We horen niet bij een partij, een overheid of een bedrijf.', 'Het spreekgestoelte zakt weg. Alle figuurtjes staan op dezelfde hoogte op één rij.'), ('En je hoeft het ook niet met elkaar eens te zijn. Als je maar eerst probeert te snappen wat de ander bedoelt. Help je mee?', 'Rood luistert eerst naar blauw en praat daarna pas. Slotbeeld: twee ballonnen worden het logo.')]), 'Vraagstukken': ('Van vraag naar aanbeveling', [('Stel, bij jou in de buurt ligt een leeg stuk grond. De een wil er huizen, de ander een park. Wat doe je dan?', 'Een leeg stuk grond met een stippellijn. Blauw denkt aan huizen, rood aan bomen. Op de grond verschijnt een vraagteken.'), ('Op Wikipolitics zoeken we eerst uit wat er precies nodig is. Daarna praten we erover, en komen de eerste ideeën. Bijvoorbeeld: de helft huizen, de helft groen.', 'Getekend scherm van een vraagstuk, zonder woorden. Geel kader om de feiten, dan de dialoog, dan het idee: links huizen, rechts bomen.'), ("Zo'n idee maken we samen nog beter. Want als je wat hoger bouwt, passen er meer woningen op, en blijft er ook meer groen over.", 'Zoom op het idee, fase potlood. De huisjes worden flats, daarna komen er bomen, een glijbaan en een bankje bij. De derde steunbalk vult zich.'), ('En dan gaan we stemmen. Meestemmen mag na een paar goede bijdragen. De gemeente beslist uiteindelijk, dus we volgen wat er met de uitslag gebeurt.', 'De fasebalk springt naar stemmen: vinkje, kruis, streepje en een klik. Keurmerken op de figuurtjes. Daarna gaat het idee naar het gemeentehuis en springt de balk naar de vlag.'), ('Dit ging over een stukje grond, maar het kan ook over de hele wereld gaan. Kijk maar eens rond, of begin zelf een vraagstuk!', 'Van het stuk grond naar een wereldbol met getekende kaartjes van vraagstukken. Slotbeeld: twee ballonnen worden het logo.')])}
R=285/112.5
o="""# Uitlegvideo's Wikipolitics: ontwerp, scripts en storyboard

Datum: 31 december 2026. Chat: video voor Wikipolitics.
Status: figuurtjes en teksten goedgekeurd door Gerhard (31 december 2026). Volgende stap: stemopnames.

## Afspraken

- Drie video's van ongeveer 45 tot 50 seconden: Home, Over ons en Vraagstukken.
- Zelfde techniek en stemmen als de video van Global Union (bron: `tools/uitlegvideo/` in de repo, uitleg: `docs/uitlegvideo.md`): ElevenLabs, Eleven v4, per scene een mp3, 1280 x 720, 30 beelden per seconde, ondertiteling onder de video, knop "Uitgeschreven tekst", start na een klik.
- Stemmen: nl Lotte, en Cristina, de Juna, es Lulú, fr Emilie, ja Yoshi M.
- Toon: spreektaal, als een goede docent of een presentator van het Jeugdjournaal. Doorlopend verhaal, geen losse slogans of webteksten.
- Geen woorden in beeld, in geen van de drie video's (alleen het logo). Dan hoeven bij een nieuwe taal alleen de stem en de ondertiteling vertaald te worden, ook bij 30 talen of meer.
- Vraagstukken gebruikt getekende schermen: zelfde opbouw, iconen en kleuren als de echte site, maar met streepjes in plaats van tekst. Een geel kader laat zien waar het over gaat.
- Eerst Nederlands, daarna de andere talen.
- Eigen stijl: wit en lichtblauw (#e4eafc), blauw #1b45d6, rood #e5322d, geel #ffd21f, donkerblauw #14203a, lettertype Inter, ronde vormen. Geen woorden in beeld.

## De figuurtjes (goedgekeurd)

Abstracte mensfiguren: hoofd, lijf, armen en benen. Geen haar, huidskleur of geslacht. Hoofd en lijf hebben dezelfde kleur.

| Figuur | Kleur | Vorm | Gebaar | Ogen |
|---|---|---|---|---|
| Uitlegger | geel | rond | wijst aan, nodigt uit | altijd ronde ogen |
| Vrager | rood | lang en smal | hand bij de kin, wenkbrauw omhoog | rond, soms streepjes |
| Feitenzoeker | blauw | hoekig | vergrootglas | rond, soms streepjes |
| Luisteraar | donkerblauw | breed en rond | hand bij het oor | streepjes |

- De kleuren staan voor een rol in het gesprek, niet voor een politieke kant.
- Vast slotbeeld: twee tekstballonnen (blauw en rood) haken in elkaar en worden het logo.
- Geen lipbewegingen, zodat de animatie bij elke taal past.
"""
for n,(t,s) in V.items():
    w=sum(len(a.split()) for a,_ in s);d=w/R+0.6+(len(s)-1)*0.7+2.5
    print(n,w,round(d,1))
    o+=f"\n## {n}: {t}\n\n{w} woorden, naar schatting {round(d)} seconden.\n\n| Scene | Stem | Beeld |\n|---|---|---|\n"
    o+=''.join(f"| {i} | {a} | {b} |\n" for i,(a,b) in enumerate(s,1))
open('video-plan.md','w').write(o)
assert '\u2014' not in o and '\u2013' not in o
