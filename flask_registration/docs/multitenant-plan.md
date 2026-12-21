# Open Democracy Platform: plan

Stand van 21 december 2026. Dit plan bouwt voort op `docs/multitenant-inventaris.md` (de nummers in de vorm "inventaris 3.3" verwijzen daarnaar). Het beschrijft hoe de app van Global Union een platform wordt voor meer merken, in kleine stappen achter schakelaars, terwijl globalunionforum.org altijd in de lucht blijft. De eerste mijlpaal is Wikipolitics op wikipolitics.nl.

## 0. Uitgangspunten (besluiten van Gerhard, 21 december 2026)

- Eén Render-service. De app herkent het merk aan het domein.
- Een database per merk (een eigen Neon-project) en een kleine centrale database: merken, domeinen, huisstijl, instellingen, superbeheerder en het AI-gebruik.
- Accounts zijn per merk gescheiden. Er is één set regels voor alle merken. Vijf talen, per merk in te stellen.
- Een superbeheerder maakt merken en hun beheerders. Een beheerder van een merk beheert alleen dat merk.
- De achtergrondcijfers staan per merk aan of uit.
- Wikipolitics is neutraal: niets van GU mag erdoorheen komen.

In de code heet een merk een **tenant**: één woord voor het concept, gelijk aan de kolom `ai_usage.tenant`. GU heeft de slug `gu`, Wikipolitics `wp`.

## 1. Van domein naar merk naar database

### 1.1 Het merk van een verzoek

Een nieuwe module `app/tenants.py` is de enige plek die merken kent.

1. Een `before_request` (vóór alles wat de database raakt, ook vóór `load_user`) leest het domein van het verzoek (`request.host`, na `ProxyFix`) en zoekt het op in de lijst van domeinen van de centrale database. Die lijst staat ook in het geheugen, één minuut geldig, zodat een verzoek de centrale database bijna nooit raakt.
2. Een onbekend domein krijgt 404, zonder sessie en zonder database. Dit sluit inventaris 2.3 (domein van de client) af. `www.` en het oude adres op onrender.com verwijzen door naar het hoofddomein van het merk.
3. Het merk komt in `g.tenant` (een klein, onveranderlijk object: slug, namen, instellingen, de naam van de engine). Een functie `tenants.current()` geeft het terug, en weigert (een fout, geen stille terugval) als er geen merk is.

Zolang de schakelaar `MULTITENANT` uit staat, is `g.tenant` altijd `gu` en verandert er niets aan de site. Dat is de toestand van elke stap tot en met stap 7 voor globalunionforum.org.

### 1.2 Engine en sessie

Flask-SQLAlchemy blijft. `db.session` en `Model.query` blijven werken, zodat de ongeveer 52 modellen en alle queries niet hoeven te veranderen:

- Een register `tenants.engine(slug)` maakt per merk één engine (met de pool-opties van `config.engine_options`, een kleine pool per merk).
- De sessie krijgt een eigen `get_bind`: elke tabel van een merk gaat naar de engine van `tenants.current()`, elke centrale tabel (`__bind_key__ = 'central'`) naar de centrale engine.
- Na elk verzoek gaat de sessie dicht (`db.session.remove()`, zoals nu), zodat geen object van merk A in het volgende verzoek van merk B terechtkomt.
- `gunicorn.conf.py` `post_fork` sluit alle engines van het register, niet één.

De URL van een database staat niet in de centrale database maar in een omgevingsvariabele van Render (`DATABASE_URL_WP` enzovoort). De centrale database bewaart alleen de naam van die variabele. Zo blijven de geheimen waar ze nu zijn.

### 1.3 Sessies, cookies en tokens

- **Sessie.** Elk merk tekent met een eigen sleutel, afgeleid van `SECRET_KEY` en de slug (HMAC), en het merk staat ook in de sessie. Een sessie met een ander merk wordt genegeerd: de bezoeker is dan gewoon bezoeker. Dit sluit inventaris 2.2 af. GU houdt bij de overgang een korte periode de oude sleutel als tweede mogelijkheid, zodat niemand bij de stap wordt uitgelogd.
- **Tokens** (e-mailbevestiging, wachtwoordherstel, links in meldingen, het eventcookie) krijgen het merk in de salt. Ook hier accepteert GU een overgangsperiode de oude salt (een link in een mail is 24 uur tot enkele dagen geldig).
- **Cookies** blijven alleen voor het eigen domein (geen `SESSION_COOKIE_DOMAIN`). De namen hoeven niet te veranderen.

### 1.4 Achtergrondthreads

Eén helper, `tenants.spawn(func, *args)`, vervangt de drie plekken die nu zelf een thread starten (inventaris 3.3): `content_jobs._start`, `background_figures._start` en `quality._schedule`. Hij neemt de slug van het huidige merk mee, en zet in de thread eerst het merk en dan de app context. Een thread zonder merk weigert te starten. Een test bewaakt dat er buiten `app/tenants.py` geen `threading.Thread` meer wordt gemaakt.

De listeners op `db.session` blijven werken, omdat alle merken één scoped-sessieklasse delen (alleen de engine verschilt).

### 1.5 Geheugen van het proces

Alles wat nu per proces wordt bewaard en inhoud van een merk is, krijgt de slug als sleutel: `new_markers._SINCE`, de tellers en het slot van de achterstandsrun in `content_jobs`, de vlag `_QUALITY_STATUS_COLUMN_ADDED` (inventaris 3.6). De ontdubbeling van de foutmail mag gedeeld blijven, met het merk in de mail.

### 1.6 Rate limits

De tellers gaan naar de centrale database en elke sleutel krijgt de slug ervoor (`wp:issue-vote-user-12`). Dat gebeurt op één plek: een `key_func`-wrapper in `app/utils.py`, die alle bestaande sleutels omhult. Het mailplafond (`mail-global`) wordt een plafond per merk.

## 2. De periodieke taak en de gezondheid

- **Per domein.** De workflow `tik.yml` roept `/intern/tik` aan voor elk domein uit een lijst (een matrix in GitHub Actions, de repository-variabele `TICK_URLS`). Het merk volgt dan vanzelf uit het domein, net als bij een gewoon verzoek. Elk merk heeft zijn eigen 120 seconden, en een fout bij het ene merk raakt het andere niet. De links in de mails van de tik wijzen vanzelf naar het juiste domein.
- **Centrale taken** (de Eurostat-catalogus, het opruimen van `ai_usage`) draaien één keer, bij de aanroep van het hoofdmerk, tegen de centrale database.
- **Gezondheid.** `/health` controleert de database van het merk van het domein en de centrale database. `uptime.yml` krijgt dezelfde matrix van domeinen.
- `TICK_SECRET` en `ORIGIN_VERIFY_SECRET` blijven gedeeld: het zijn geheimen van het platform, niet van een merk.

## 3. De CLI

- `flask --app run --tenant wp <commando>`: een optie op groepsniveau die vóór elk commando het merk zet. Zonder `--tenant` gebruikt de CLI `gu`, zodat de bestaande commando's en het README blijven kloppen.
- De gevaarlijke commando's (`reset-content`, `reset-for-test`) eisen een expliciete `--tenant` en vragen om het overtypen van de slug, naast de huidige vraag om de naam van de database.
- `flask --app run tenants list` toont de merken, hun domeinen en of hun database antwoordt.
- `flask --app run rechten beheerder <gebruiker> --tenant wp` maakt de eerste beheerder van Wikipolitics, zolang er nog geen superbeheerder is.

## 4. Migraties

- **Per database.** De migraties bij de start (inventaris 3.2) lopen in een lus over de merken: per merk `create_all` met alleen de tabellen van een merk, dan `_migrate_columns`, dan de backfills. De centrale database krijgt zijn eigen `create_all` met alleen de centrale tabellen. Alle bestaande stappen zijn al idempotent; ze moeten alleen het merk kennen (de meeste gebruiken `db.engine` impliciet en werken via `get_bind` vanzelf).
- **Een kapot merk blokkeert de rest niet.** Een fout bij één merk wordt gelogd, gemaild, en dat merk krijgt 503 tot de volgende start; de andere merken starten gewoon.
- **Demo-inhoud** (`_seed_forum`, `seed_demo_awards`) draait alleen voor een merk met de instelling `demo_content`; GU heeft die, Wikipolitics niet.
- **Later** (open vraag 6): de migraties uit de start halen en als apart commando vóór het uitrollen draaien (`flask migrate --all`), zodat de start niet trager wordt met elk merk.

## 5. De centrale database

Een eigen Neon-project (Frankfurt), via de bind `central`. Tabellen:

| Tabel | Inhoud |
|---|---|
| `tenants` | slug, naam, korte naam, status (`actief`, `voorbereiding`, `uit`), naam van de omgevingsvariabele met de database-URL, aangemaakt op |
| `tenant_domains` | domein, slug, hoofddomein ja of nee |
| `tenant_settings` | slug, sleutel, waarde (JSON): ingeschakelde talen en standaardtaal, de schakelaars (achtergrondcijfers, events, uitlegvideo, profielvragen, nieuw-markeringen), demo-inhoud, afzender en contactadressen, de namen van de omgevingsvariabelen voor Google, de AI-limiet |
| `tenant_theme` | slug, token, waarde: de kleuren van het merk (zie 6.1) |
| `super_admins` | e-mail, wachtwoordhash, tweede factor, laatst ingelogd |
| `platform_log` | wie (superbeheerder), wanneer, wat (merk gemaakt, beheerder benoemd, instelling gewijzigd) |
| `ai_usage` | de huidige tabel, met de kolom `tenant`; verhuist van de database van GU naar de centrale |
| `rate_limit_counters` | de tellers van alle merken, met de slug in de sleutel |
| `eurostat_catalog` | gedeelde referentiedata |

Geen gebruikers en geen inhoud van een merk in de centrale database.

## 6. Per merk

### 6.1 Huisstijl

- **Kleuren.** De tokens van `colors_and_type.css` blijven de standaard. Per merk komt een klein `<style>` met de overschrijvingen uit `tenant_theme` in `base.html` (met de nonce van de CSP). De vaste merkkleuren in `kit.css` (het blauw van GU, inventaris 1.3) worden eerst tokens. `tests/test_contrast.py` draait voor het palet van elk merk.
- **Bestanden.** Logo's, favicons, het webmanifest (een route in plaats van een statisch bestand), de foto's en de downloads komen in `app/static/brands/<slug>/`, met een helper `brand_asset('logo-navbar.svg')`.
- **Lettertype.** Inter blijft voor alle merken (open vraag 9).

### 6.2 Teksten en vertalingen

- **Templates per merk.** Een Jinja-`ChoiceLoader` kijkt eerst in `app/brands/<slug>/templates/` en dan in de gewone templates. Zo krijgt een merk een eigen home, footer, menu, over ons en privacyverklaring, zonder `if merk ==` in de templates. De GU-pagina's (home, manifest, landenlijst, over ons, initiatiefnemer, motie) verhuizen naar `app/brands/gu/templates/`.
- **Routes alleen voor één merk** (manifest, landenlijst, `/gerhardtop`, `/motie_d66`, de voorbeeldpagina's van Wikipolitics) staan achter een instelling `features` van het merk; bij andere merken geven ze 404.
- **De naam in gedeelde teksten.** De ongeveer 20 korte teksten met "Global Union" (mails, events, kleine regels boven titels) krijgen een placeholder `%(site)s` met de naam van het merk, in vijf talen (inventaris 1.5). De prompts voor de AI zeggen "een overlegplatform" en vullen de naam van het merk in bij de aanroep (inventaris 1.6); de regel over wat een vraagstuk is, blijft voor alle merken gelijk (één set regels).
- **Vertalingen per merk.** Een merk kan een eigen catalogus hebben in `app/brands/<slug>/translations/`, die vóór de gedeelde catalogus wordt gelezen. Zo kan Wikipolitics een eigen woord voor iets kiezen zonder de gedeelde tekst te veranderen. De werkwijze van CLAUDE.md (extract, update, compile, de naleesbestanden) geldt voor elke catalogus; een test bewaakt dat elke catalogus van een merk alleen bestaande msgids overschrijft.
- **FAQ.** `app/faq.py` krijgt thema's per merk: de thema's over het platform (hoe het werkt, account en privacy) zijn gedeeld, de thema's over GU en het manifest alleen voor GU.
- **Talen per merk.** `ENABLED_LANGUAGES` wordt de standaard; een merk kan in `tenant_settings` een deel daarvan kiezen. De helpers in `app/i18n.py` vragen het merk.

### 6.3 Mail

- Afzender, antwoordadres en de adressen voor feedback en privacy staan in de instellingen van het merk. `app/mail.py` gebruikt ze in plaats van `FROM_ADDRESS`.
- Eén account bij Resend, met elk afzenderdomein daarin geverifieerd (SPF en DKIM in de DNS van het domein). Eén sleutel blijft dus genoeg.
- De foutmail gaat naar het centrale adres en noemt het merk in onderwerp en inhoud.

### 6.4 Inloggen met Google

Een eigen OAuth-client per merk, met de naam en het logo van het merk op het toestemmingsscherm (anders ziet een bezoeker van Wikipolitics "Global Union Forum"). `oauth.register` registreert per merk een client (`google_gu`, `google_wp`); de route kiest de client van het merk. De client-id en het geheim staan als omgevingsvariabelen in Render; de centrale database bewaart alleen hun namen.

### 6.5 CSP

De CSP blijft voor alle merken gelijk (`'self'` volgt het domein). Laadt een merk ooit een externe bron, dan komt die als extra bron in de instellingen van dat merk, en voegt een `after_request` hem alleen voor dat merk toe.

## 7. Superbeheerder en beheerder van een merk

- **Beheerder van een merk.** Zoals nu: `is_admin` in de gebruikerstabel van dat merk. Logt in op het domein van het merk, met een account van dat merk, en ziet alleen dat merk. De rechtencontroles (inventaris 4) blijven hetzelfde; ze werken per merk zodra de sessie per merk is. Een gedeelde decorator `admin_required` vervangt de ongeveer 30 losse `abort(403)`.
- **Superbeheerder.** Staat alleen in de centrale database (`super_admins`), nooit in de gebruikerstabel van een merk. Logt in op een eigen domein van het platform (bijvoorbeeld `beheer.<platformdomein>`, open vraag 1), dat geen merk is: daar is geen forum, en de pagina's van een merk bestaan er niet. Een eigen cookie (ander domein), een verplichte tweede factor en een korte sessie (twee uur, zoals een moderator).
- **Gescheiden houden.** Het domein van de superbeheerder staat niet in `tenant_domains`, dus `tenants.current()` geeft daar een fout, en geen enkele pagina van een merk is daar bereikbaar. Andersom kent het domein van een merk geen route voor de superbeheerder (404). Een superbeheerder handelt nooit "als" een gebruiker van een merk. Benoemt hij een beheerder, dan schrijft de app via `rights.change` in de database van dat merk, met `via='superbeheerder'` in `role_changes`, en in `platform_log`.
- **Wat de superbeheerder doet.** Een merk maken (slug, naam, domein, de naam van de omgevingsvariabele met de database-URL), de huisstijl en instellingen zetten, de eerste beheerder benoemen, het AI-gebruik van alle merken zien, een merk uitzetten.

## 8. Tests

- **Eén merk voor bijna alles.** De bestaande suite draait op `gu`, zoals nu, en wordt dus niet trager.
- **Een tweede merk per werker.** `tests/conftest.py` maakt per werker naast de huidige database een kleine database voor het merk `test2` (SQLite: een tweede bestand; PostgreSQL: een tweede database op dezelfde server) en een centrale database. Alleen de tests met de markering `tenants` gebruiken ze.
- **De isolatietest.** Maakt op merk A een gebruiker, een vraagstuk, een voorstel, een event, een melding, een vertaling en een AI-regel, en controleert op merk B: niet in lijsten, zoekresultaten en meldingen; niet te openen op id (404); een sessie, een token uit een mail en een eventcookie van A werken niet op B; de tellers van de rate limit zijn apart; een achtergrondthread die op A start, schrijft in A.
- **De neutraliteitstest.** Rendert elke openbare pagina, elke mail en elke prompt voor Wikipolitics, in elke ingeschakelde taal, en controleert dat er geen "Global Union", "globalunionforum", "Freedom for all", "manifest", geen GU-bestand en geen GU-kleur in staat. Een lijst van toegestane uitzonderingen staat in de test, met reden.
- **Bewakers.** Geen `threading.Thread` buiten `app/tenants.py`; geen `os.environ` voor instellingen van een merk buiten `app/tenants.py`; geen vaste domeinen of afzenders in de code; elke nieuwe tabel staat in de groep van een merk of in de centrale groep.
- **Paginavergelijking.** `scripts/page_snapshot.py` moet voor GU na elke stap "gelijk" geven, tot de stap waarin iets voor GU zichtbaar verandert.
- **GitHub.** De twee jobs (SQLite en PostgreSQL 18) blijven; de tests met de markering `tenants` draaien in beide.

## 9. Uitrol in kleine stappen

Elke stap is een eigen commit via `scripts/check_and_push.sh`, achter een schakelaar waar dat kan, en globalunionforum.org blijft na elke stap hetzelfde (paginavergelijking gelijk).

| Stap | Wat | Schakelaar | Zichtbaar voor GU |
|---|---|---|---|
| 0 | AI-gebruik bijhouden (`ai_usage`, `/admin/ai-gebruik`, maandlimiet) | `AI_MONTHLY_TOKEN_LIMIT` | alleen de nieuwe beheerpagina (gedaan, 21 december 2026) |
| 1 | `app/tenants.py` met alleen `gu`, `g.tenant`, `tenants.current()`; de geheugenproblemen (1.5) en de sleutels van de rate limit (1.6) met de slug | `MULTITENANT` uit | nee |
| 2 | Sessie en tokens met het merk, met overgangsperiode (1.3) | geen | nee (niemand wordt uitgelogd) |
| 3 | Het register van engines, `get_bind`, `tenants.spawn`, de CLI met `--tenant`, migraties in een lus (nog steeds één merk) | `MULTITENANT` uit | nee |
| 4 | De centrale database met haar tabellen; de merken en domeinen daaruit, met `gu` als terugval; `ai_usage` en de tellers verhuizen | `CENTRAL_DATABASE_URL` | nee |
| 5 | De laag per merk: templates, bestanden, tokens, catalogi, FAQ-thema's, `features`; de GU-inhoud naar `app/brands/gu/` | geen | nee (paginavergelijking gelijk) |
| 6 | Neutraal maken: `%(site)s` in de gedeelde teksten, de prompts, de afzender en adressen uit de instellingen, Google per merk | geen | nee (de teksten voor GU blijven gelijk) |
| 7 | Wikipolitics in voorbereiding: eigen database, eigen inhoud, op een testdomein met `noindex`, alleen voor Gerhard | status `voorbereiding` | nee |
| 8 | Isolatie- en neutraliteitstest groen, `MULTITENANT` aan, wikipolitics.nl live | `MULTITENANT` aan | nee |
| 9 | De superbeheerder (7) | `SUPER_ADMIN` | nee |
| 10 | Derde partijen: een merk maken vanuit de pagina's van de superbeheerder | geen | nee |

**Mijlpaal 1** is stap 8: Wikipolitics op wikipolitics.nl, met een eigen beheerder (gemaakt met `flask rechten beheerder --tenant wp`), neutraal, zonder iets van GU. De superbeheerder (stap 9) is daarvoor niet nodig.

Terug kan na elke stap: de schakelaar uit, of de vorige commit uitrollen. Stap 4 verhuist data (`ai_usage`, de tellers); die stap kopieert eerst en schakelt pas om als de kopie klopt.

## 10. Kosten per stap

De bedragen zijn een indicatie op 21 december 2026, gezocht op de prijspagina's van de diensten. Kijk ze na voordat je iets afsluit; ze veranderen geregeld.

| Stap | Render | Neon | Resend | Anthropic |
|---|---|---|---|---|
| 0 tot en met 3 | geen extra | geen extra | geen extra | geen extra |
| 4 | geen extra | een extra project (centraal); Neon rekent per gebruik, zonder minimum per maand, ongeveer $0,106 per CU-uur; een kleine database die vaak slaapt kost een paar dollar per maand | geen extra | geen extra |
| 7 | waarschijnlijk een grotere instantie: meer pools en twee keer de start passen krap in 512 MB (Starter $7 per maand); 2 GB (Standard) is $25 per maand; eigen domeinen zitten in het abonnement, extra domeinen $0,25 per maand | een extra project (Wikipolitics), per gebruik | een tweede afzenderdomein; het gratis abonnement (3.000 mails per maand, 100 per dag) is voor twee merken samen snel te krap; Pro is $20 per maand (50.000 mails, 10 domeinen) | per gebruik van Wikipolitics; zichtbaar op `/admin/ai-gebruik` per merk |
| 8 | als 7 | als 7 | als 7 | als 7 |
| 9 en 10 | geen extra (een extra domein van het platform) | een project per nieuw merk | domeinen per merk (Pro: 10, daarna een uitbreiding) | per merk |

Bronnen: [Render](https://render.com/pricing), [Neon](https://neon.com/pricing), [Resend](https://resend.com/pricing). De Anthropic-prijzen staan met hun datum in `app/ai_usage.py` (`PRICES`).

## 11. Wat Gerhard zelf doet

- **Domeinen en DNS.** wikipolitics.nl in Cloudflare zetten (proxy aan), met dezelfde regel voor de kop `X-GU-Origin-Verify` als bij globalunionforum.org (vóór stap 7). Later een domein voor het platform en de superbeheerder (vóór stap 9).
- **Render.** wikipolitics.nl als eigen domein bij de bestaande service toevoegen (stap 7). Zo nodig de instantie vergroten (stap 7). De nieuwe omgevingsvariabelen zetten: `CENTRAL_DATABASE_URL` (stap 4), `DATABASE_URL_WP`, `GOOGLE_CLIENT_ID_WP`, `GOOGLE_CLIENT_SECRET_WP` (stap 7), `MULTITENANT=1` (stap 8).
- **Neon.** Twee projecten maken in Frankfurt: het centrale (stap 4) en dat van Wikipolitics (stap 7), en hun verbindingsadres in Render zetten.
- **Resend.** wikipolitics.nl als afzenderdomein toevoegen en de DNS-records (SPF, DKIM) in Cloudflare zetten (stap 7); zo nodig naar Pro.
- **Google.** In Google Cloud een tweede OAuth-client met een toestemmingsscherm voor Wikipolitics, met `https://wikipolitics.nl/auth/google/callback` als terugkeeradres (stap 7).
- **GitHub.** De repository-variabelen `TICK_URLS` en `HEALTH_URLS` met beide domeinen (stap 8).
- **Inhoud.** Voor Wikipolitics: logo, favicon, kleuren, de tekst van de home, over ons, FAQ en privacyverklaring, en wie de verwerkingsverantwoordelijke is (vóór stap 7).

## 12. Open vragen

1. Welk domein krijgt het platform zelf, voor de superbeheerder (en later een eigen site van Open Democracy Platform)?
2. Wie is de verwerkingsverantwoordelijke voor Wikipolitics, en is er een verwerkersovereenkomst tussen het platform en elk merk nodig? Dat bepaalt de privacyverklaring en de DPIA per merk.
3. Mag één persoon op twee merken een account hebben met hetzelfde e-mailadres? (Het plan gaat uit van ja: accounts zijn gescheiden en weten niet van elkaar.)
4. Wordt de inhoud per merk (home, over ons, FAQ) door ontwikkelaars in de repository bijgehouden, zoals in dit plan, of moet een beheerder van een merk die zelf kunnen bewerken? Het tweede is een groot extra stuk.
5. Blijft `SECRET_KEY` één hoofdsleutel waaruit de sleutels per merk worden afgeleid (dit plan), of krijgt elk merk een eigen geheim in Render?
6. Gaan de migraties uit de start naar een apart commando vóór het uitrollen? Dat maakt de start sneller en veiliger met meer merken, maar verandert het uitrollen bij Render.
7. Moet de AI-limiet per merk gelden, en wie betaalt het AI-gebruik van een merk van een derde partij?
8. Mag Wikipolitics de uitlegvideo hebben (een eigen video), of staat die daar uit?
9. Krijgt een merk een eigen lettertype, of blijft Inter voor alle merken?
10. Moeten de bestaande voorbeeldpagina's van Wikipolitics (`/wikipolitics/design` enzovoort) blijven, en zo ja, alleen op wikipolitics.nl?
11. Welk woord gebruikt Wikipolitics voor de kernbegrippen (vraagstuk, voorstel, feit, event)? Gelijk aan GU, of een eigen woordenlijst (een catalogus per merk, 6.2)?
12. Moet een gebruiker van GU zijn account kunnen meenemen naar een ander merk, of nooit?
