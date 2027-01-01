# Open Democracy Platform: plan

Stand van 21 december 2026, bijgewerkt na stap 1 van de bouw (het fundament, zie 13). Dit plan bouwt voort op `docs/multitenant-inventaris.md` (de nummers in de vorm "inventaris 3.3" verwijzen daarnaar). Het beschrijft hoe de app van Global Union een platform wordt voor meer merken, in kleine stappen achter schakelaars, terwijl globalunionforum.org altijd in de lucht blijft. De eerste mijlpaal is Wikipolitics op wikipolitics.nl.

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

1. Een WSGI-laag direct na `ProxyFix` (`tenants.HostCheck`, vóór Flask de sessie opent en vóór alles wat de database raakt) leest het domein van het verzoek (zonder poort, in kleine letters) en zoekt het op in het register van merken. Tot de centrale database (stap 5) staat dat register in de code, in `app/tenants.py`, met alleen `gu`; de bron is te vervangen (`tenants.set_source`).
2. Een onbekend domein krijgt een kale 404, zonder sessie en zonder database. Dit sluit inventaris 2.3 (domein van de client) af. `www.` en het adres op onrender.com sturen met 308 door naar het hoofddomein van het merk, behalve `/health` en `/intern/tik`. `HOST_CHECK=0` is de noodrem.
3. Het merk komt in de WSGI-omgeving van het verzoek; buiten een verzoek (een thread, een commando, de start, een test) zet `tenants.activate(slug)` het. Het merk is een klein, onveranderlijk object (`Tenant`: slug, domeinen, instellingen, de namen van de omgevingsvariabelen voor database en geheim). `tenants.current()` geeft het terug, en weigert met `MULTITENANT` aan (een fout, geen stille terugval) als er geen merk is.

Zolang de schakelaar `MULTITENANT` uit staat, is het merk altijd `gu` en verandert er niets aan de site. Sinds 26 december 2026, 19.27 uur, staat hij in productie aan: gu en wp zijn allebei live.

### 1.2 Engine en sessie

Flask-SQLAlchemy blijft. `db.session` en `Model.query` blijven werken, zodat de ongeveer 52 modellen en alle queries niet hoeven te veranderen:

- `tenants.TenantSQLAlchemy` (een subklasse van Flask-SQLAlchemy) geeft de engines van het huidige merk: `gu` houdt de engine en pool van de configuratie, ongewijzigd; een ander merk krijgt bij het eerste gebruik een engine met een kleine pool (`TENANT_POOL`: 2 plus 2). Een eigen `get_bind` alleen was niet genoeg: `db.engine`, `db.create_all` en de migraties gebruiken de engines rechtstreeks.
- De sessie is per app context en per merk (`session_scope`), zodat een thread of test die in één context twee merken aanspreekt, geen objecten mengt. Na elk verzoek gaan de sessies van alle merken van die context dicht.
- `gunicorn.conf.py` `post_fork` sluit alle engines, ook die van de rate limit.
- De centrale tabellen (`__bind_key__ = 'central'`) komen in stap 5.

De URL van een database staat in een omgevingsvariabele van Render; het merk noemt alleen de naam van die variabele (`database_env`). Zo blijven de geheimen waar ze nu zijn.

### 1.3 Sessies, cookies en tokens

- **Eigen geheim per merk** (besluit B13): niet afgeleid. `gu` houdt `SECRET_KEY`, dus niemand wordt uitgelogd en er is geen overgangsperiode; een ander merk leest zijn geheim uit de omgevingsvariabele die het noemt (`secret_env`). De configuratie (`tenants.TenantConfig`) geeft `SECRET_KEY` als het geheim van het huidige merk, zodat de sessie, CSRF, het onthoud-cookie van Flask-Login en het inloggen met Google het vanzelf volgen. Dit sluit inventaris 2.2 af.
- **Tokens** (e-mailbevestiging, wachtwoordherstel, links in meldingen, het eventcookie) tekenen met `tenants.secret()`; de salts blijven gelijk.
- **Start.** Met `MULTITENANT` aan start de app niet als een merk geen geheim heeft of twee merken hetzelfde.
- **Cookies** blijven alleen voor het eigen domein (geen `SESSION_COOKIE_DOMAIN`). De namen hoeven niet te veranderen.

### 1.4 Achtergrondthreads

Eén helper, `tenants.spawn(func, *args)`, vervangt de drie plekken die nu zelf een thread starten (inventaris 3.3): `content_jobs._start`, `background_figures._start` en `quality._schedule`. Hij neemt de slug van het huidige merk mee, en zet in de thread eerst het merk en dan de app context. Een thread zonder merk weigert te starten. Een test bewaakt dat er buiten `app/tenants.py` geen `threading.Thread` meer wordt gemaakt.

De listeners op `db.session` blijven werken, omdat alle merken één scoped-sessieklasse delen (alleen de engine verschilt).

### 1.5 Geheugen van het proces

Alles wat per proces wordt bewaard en inhoud van een merk is, is per merk (`tenants.PerTenant`, of de slug als sleutel): `new_markers._SINCE`, de tellers en de achterstandsrun in `content_jobs`, de vlag `_QUALITY_STATUS_COLUMN_ADDED` (inventaris 3.6) en de paginateller van `app/metrics.py` (ook het wegschrijven bij afsluiten). De foutmail noemt het merk en ontdubbelt per merk.

### 1.6 Rate limits

De tellers staan in de database van het merk zelf (`SQLStorage` heeft een engine per merk), dus de sleutels hoeven niet te veranderen en het mailplafond (`mail-global`) is vanzelf een plafond per merk.

## 2. De periodieke taak en de gezondheid

- **Per domein.** De workflow `tik.yml` roept `/intern/tik` aan voor elk domein uit een lijst (een matrix in GitHub Actions, de repository-variabele `TICK_URLS`). Het merk volgt dan vanzelf uit het domein, net als bij een gewoon verzoek. Elk merk heeft zijn eigen 120 seconden, en een fout bij het ene merk raakt het andere niet. De links in de mails van de tik wijzen vanzelf naar het juiste domein.
- **Centrale taken** (de Eurostat-catalogus, het opruimen van `ai_usage`) draaien één keer, bij de aanroep van het hoofdmerk, tegen de centrale database.
- **Gezondheid.** `/health` controleert alleen de database van het merk van het domein (later ook de centrale database); op een onbekend domein zegt hij alleen dat de app draait, zonder database. Een merk dat bij de start faalde, antwoordt 503. `uptime.yml` krijgt dezelfde matrix van domeinen.
- `TICK_SECRET` en `ORIGIN_VERIFY_SECRET` blijven gedeeld: het zijn geheimen van het platform, niet van een merk.
- **Levend of gezond** (26 december 2026). Er zijn twee adressen met elk een eigen taak.
  - `/livez` is voor de health check van Render (niet `/live`: dat is het achtergrondverzoek van de bel en de eventpagina). Hij zegt alleen dat het proces draait. `HostCheck` beantwoordt hem als eerste (alleen GET en HEAD op precies `/livez`): op elk adres, met en zonder `MULTITENANT`, met `HOST_CHECK=0` en ook als een merk bij de start faalde, zonder merk, sessie, rate limit of database.
  - `/health` en `/health/all` controleren de database.
- **Wat controleert wat, en hoe vaak** (27 december 2026). Doel: zonder bezoekers wordt elke database hoogstens één keer per uur gewekt.
  - `uptime.yml`, elk kwartier (`scripts/ci/uptime_check.sh`): GET `/livez` op globalunionforum.org en op het domein van elk ander merk dat aan staat. De domeinen komen van GET `/intern/domeinen` (hoofddomein, geheim van de tik). Dat pad wordt net als `/livez` in `HostCheck` beantwoord, uit het geheugen van het proces, dus 0 queries. Lukt de lijst niet, dan wordt de run rood; globalunionforum.org/livez is dan al gecontroleerd.
  - `tik.yml`, elk uur om :07: eerst de tik per merk, dan als laatste stap (ook als de tik mislukte) de controle met database (`scripts/ci/health_check.sh`): `/health/all` op het hoofddomein en `/health` op elk ander domein. Elk adres krijgt vier pogingen met 30 seconden pauze. De controles lopen tegelijk, dus de stap (hoogstens 8 minuten) duurt met meer merken niet langer. Er is geen aparte planning, omdat GitHub geplande runs vaak te laat start en de database dan twee keer gewekt zou worden.
  - Render: `/livez`, steeds (zie hierboven).
  - Een 404 op `/intern/domeinen` betekent een app van vóór deze controle: geen alarm. De uptimecontrole controleert dan alleen het hoofddomein; de controle met database haalt de domeinen dan uit `/health/all`. Dat gebeurt alleen kort na een wijziging van de workflows: GitHub hangt een geplande run aan de nieuwste commit, en Render rolt die pas uit als al zijn checks groen zijn. Een rode run tegen de oude app zou de uitrol dus tegenhouden. Elk ander antwoord (403, geen antwoord) maakt de run rood.
  - Waarom: Render roept zijn health check steeds aan. Op `/health` hield dat de database van gu bij Neon dag en nacht wakker, en het gratis plan van Neon geeft per project maar 100 CU-uur per maand.

## 3. De CLI

- `flask --app run <commando> --tenant wp`: de optie staat ná het commando. Een optie vóór het commando (`flask --tenant wp ...`) kan niet: de groep `flask` is van Flask zelf en leest zijn opties voordat de app is geladen. Elk commando krijgt de optie op één plek (`tenants.add_tenant_option`). Zonder `--tenant` gebruikt de CLI `gu`, zodat de bestaande commando's en het README blijven kloppen.
- De gevaarlijke commando's (`reset-content`, `reset-for-test`) eisen een expliciete `--tenant` en vragen om het overtypen van de slug, naast de huidige vraag om de naam van de database.
- `flask --app run tenants list` toont de merken, hun domeinen, hun eigen instellingen en of een database en een geheim zijn ingesteld, nooit hun waarden.
- `flask --app run rechten beheerder <gebruiker> --tenant wp` maakt de eerste beheerder van Wikipolitics, zolang er nog geen superbeheerder is.

## 4. Migraties

- **Per database** (gebouwd in stap 1). De migraties bij de start (inventaris 3.2) lopen in een lus over de merken (`_prepare_brands`): per merk `create_all`, dan `_migrate_columns`, dan de backfills, elk binnen `tenants.activate`. Alle stappen waren al idempotent; via de engines van het merk volgen ze het merk vanzelf. De centrale database krijgt later zijn eigen `create_all` met alleen de centrale tabellen.
- **Een kapot merk blokkeert de rest niet.** Een fout bij één merk wordt gelogd, gemaild, en dat merk krijgt 503 tot de volgende start; de andere merken starten gewoon.
- **Demo-inhoud** (`_seed_forum`, `seed_demo_awards`) draait alleen voor een merk met de instelling `DEMO_CONTENT`; GU heeft die, Wikipolitics niet.
- **Stap 2** (besluit B13, gebouwd 22 december 2026): de migraties draaien als apart commando vóór het uitrollen, `flask --app run migreren --alle` (of `--tenant <slug>`), met een PostgreSQL advisory lock per merk; de schakelaar `MIGRATE_AT_START` (standaard aan) houdt ze tot de overstap ook bij de start. Staat hij op 0, dan controleert de start alleen het schema: klopt het niet, dan stopt de start (gu) of geeft het merk 503 (een ander merk), met een duidelijke regel in het log.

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

- **Templates per merk.** Een Jinja-`ChoiceLoader` per merk kan niet: Jinja onthoudt een geladen pagina op haar naam in één omgeving voor de hele app, dus de eerste versie van `home.html` die een merk laadt, krijgt daarna ook het andere merk te zien. Daarom eigen paginanamen per merk: de pagina's van een merk staan onder hun eigen naam (`brands/<slug>/home.html`), en een kleine helper kiest de naam voor het huidige merk, met de gedeelde pagina als terugval. Zo krijgt een merk een eigen home, footer, menu, over ons en privacyverklaring, zonder `if merk ==` in de templates. De GU-pagina's (home, manifest, landenlijst, over ons, initiatiefnemer, motie) verhuizen naar `brands/gu/`.
- **Routes alleen voor één merk** (manifest, landenlijst, `/gerhardtop`, `/motie_d66`, de voorbeeldpagina's van Wikipolitics) staan achter een instelling `features` van het merk; bij andere merken geven ze 404.
- **De naam in gedeelde teksten.** De ongeveer 20 korte teksten met "Global Union" (mails, events, kleine regels boven titels) krijgen een placeholder `%(site)s` met de naam van het merk, in vijf talen (inventaris 1.5). De prompts voor de AI zeggen "een overlegplatform" en vullen de naam van het merk in bij de aanroep (inventaris 1.6); de regel over wat een vraagstuk is, blijft voor alle merken gelijk (één set regels).
- **Vertalingen per merk.** Een merk kan een eigen catalogus hebben in `app/brands/<slug>/translations/`, die vóór de gedeelde catalogus wordt gelezen. Zo kan Wikipolitics een eigen woord voor iets kiezen zonder de gedeelde tekst te veranderen. De werkwijze van CLAUDE.md (extract, update, compile, de naleesbestanden) geldt voor elke catalogus; een test bewaakt dat elke catalogus van een merk alleen bestaande msgids overschrijft.
- **FAQ.** `app/faq.py` krijgt thema's per merk: de thema's over het platform (hoe het werkt, account en privacy) zijn gedeeld, de thema's over GU en het manifest alleen voor GU.
- **Talen per merk** (gebouwd in stap 1). `ENABLED_LANGUAGES` is de standaard; een merk kan een deel daarvan kiezen (`tenants.setting('ENABLED_LANGUAGES')`, later uit `tenant_settings`). De helpers in `app/i18n.py` vragen het merk.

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
- **Een tweede merk per werker** (gebouwd in stap 1). `tests/conftest.py` maakt per werker naast de huidige database een kleine database voor het merk `test2` (SQLite: een tweede bestand; PostgreSQL: een tweede database op dezelfde server), met een eigen geheim. Alleen de tests met de fixture `two_brands` zetten `MULTITENANT` aan en gebruiken hem. De centrale database komt in stap 5.
- **De isolatietest** (gebouwd in stap 1, `tests/test_tenant_isolation.py`). Maakt op merk A een gebruiker, een vraagstuk, een voorstel, een event, een melding, een vertaling en een AI-regel, en controleert op merk B: niet in lijsten, zoekresultaten en meldingen; niet te openen op id (404); een sessie, een token uit een mail en een eventcookie van A werken niet op B; de tellers van de rate limit zijn apart; een achtergrondthread die op A start, schrijft in A.
- **De neutraliteitstest.** Rendert elke openbare pagina, elke mail en elke prompt voor Wikipolitics, in elke ingeschakelde taal, en controleert dat er geen "Global Union", "globalunionforum", "Freedom for all", "manifest", geen GU-bestand en geen GU-kleur in staat. Een lijst van toegestane uitzonderingen staat in de test, met reden.
- **Bewakers.** Geen `threading.Thread` buiten `app/tenants.py`; geen `os.environ` voor instellingen van een merk buiten `app/tenants.py`; geen vaste domeinen of afzenders in de code; elke nieuwe tabel staat in de groep van een merk of in de centrale groep.
- **Paginavergelijking.** `scripts/page_snapshot.py` moet voor GU na elke stap "gelijk" geven, tot de stap waarin iets voor GU zichtbaar verandert.
- **GitHub.** De twee jobs (SQLite en PostgreSQL 18) blijven; de tests van de merken draaien in beide.

## 9. Uitrol in kleine stappen

Elke stap is een of meer commits via `scripts/check_and_push.sh`, achter een schakelaar waar dat kan, en globalunionforum.org blijft na elke stap hetzelfde (paginavergelijking gelijk). De volgorde is na stap 1 herzien (besluit Gerhard, 21 december 2026): eerst Wikipolitics live, daarna de centrale database en de superbeheerder.

| Stap | Wat | Schakelaar | Zichtbaar voor GU |
|---|---|---|---|
| 0 | AI-gebruik bijhouden (`ai_usage`, `/admin/ai-gebruik`, maandlimiet) | `AI_MONTHLY_TOKEN_LIMIT` | alleen de nieuwe beheerpagina (gedaan, 21 december 2026) |
| 1 | Het fundament: vaste domeinen (1.1), het merk overal (instellingen, geheugen, foutmail), een eigen geheim per merk (1.3), een database per merk met migraties in een lus (1.2, 4), threads en commando's per merk (1.4, 3), de isolatietest (8) | `MULTITENANT` uit; `HOST_CHECK` | nee (gedaan, 21 december 2026; zie 13) |
| 2 | Migraties uit de start, naar een apart commando vóór het uitrollen (4) | `MIGRATE_AT_START` | nee (gedaan, 22 december 2026; zie 14) |
| 3 | De merklaag: templates onder eigen namen per merk, bestanden, kleuren, teksten per merk, FAQ-thema's, `features`; de GU-inhoud naar `brands/gu/`; neutrale gedeelde teksten (`%(site)s`), prompts, afzender en Google per merk (6) | geen | nee (gedaan, 22 december 2026, paginavergelijking gelijk; zie 14) |
| 4 | Wikipolitics live: eigen database, geheim en inhoud, eerst op een testdomein met `noindex`, dan isolatie- en neutraliteitstest groen, `MULTITENANT` aan, wikipolitics.nl live | `MULTITENANT` aan | nee |
| 5 | De centrale database (5) met merken, domeinen, instellingen en huisstijl, `ai_usage` per merk; de superbeheerder (7); daarna merken van derden | `CENTRAL_DATABASE_URL`, `SUPER_ADMIN` | nee |

**Mijlpaal 1** is stap 4: Wikipolitics op wikipolitics.nl, met een eigen beheerder (gemaakt met `flask --app run rechten beheerder <e-mail> --tenant wp`), neutraal, zonder iets van GU. Tot stap 5 staan de merken in het register in de code (`app/tenants.py`).

**De site van DemocracyXL** (democracyxl.org, 29 december 2026; `docs/democracyxl.md`) is geen merk en geen stap van dit plan. Het is één statische pagina in de map `democracyxl-site/` in de hoofdmap van de repo, zonder Python of database, los van de Flask-app, op Cloudflare Pages. Een wijziging daar raakt GU en Wikipolitics niet, en omgekeerd.

Terug kan na elke stap: de schakelaar uit, of de vorige commit uitrollen. Stap 5 verhuist data (`ai_usage`); die stap kopieert eerst en schakelt pas om als de kopie klopt.

## 10. Kosten per stap

De bedragen zijn een indicatie op 21 december 2026, gezocht op de prijspagina's van de diensten. Kijk ze na voordat je iets afsluit; ze veranderen geregeld.

| Stap | Render | Neon | Resend | Anthropic |
|---|---|---|---|---|
| 0 tot en met 3 | geen extra | geen extra | geen extra | geen extra |
| 4 | misschien een grotere instantie: een tweede merk kostte in de meting van stap 1 ongeveer 2 MB en 0,03 seconde start per proces (13), maar elke pool van een merk houdt verbindingen open; 512 MB (Starter $7 per maand), 2 GB (Standard) is $25 per maand; eigen domeinen zitten in het abonnement, extra domeinen $0,25 per maand | een extra project (Wikipolitics); Neon rekent per gebruik, zonder minimum per maand, ongeveer $0,106 per CU-uur | een tweede afzenderdomein; het gratis abonnement (3.000 mails per maand, 100 per dag) is voor twee merken samen snel te krap; Pro is $20 per maand (50.000 mails, 10 domeinen) | per gebruik van Wikipolitics; zichtbaar op `/admin/ai-gebruik` van het merk |
| 5 | geen extra (een extra domein van het platform) | een extra project (centraal); een kleine database die vaak slaapt kost een paar dollar per maand; daarna een project per nieuw merk | domeinen per merk (Pro: 10, daarna een uitbreiding) | per merk |

Bronnen: [Render](https://render.com/pricing), [Neon](https://neon.com/pricing), [Resend](https://resend.com/pricing). De Anthropic-prijzen staan met hun datum in `app/ai_usage.py` (`PRICES`).

## 11. Wat Gerhard zelf doet

- **Render, nu al.** Het pad van de health check van de service is `/health` of leeg. Op een adres dat bij geen merk hoort, zegt `/health` sinds stap 1 alleen dat de app draait.
- **Render, na stap 2.** Het Pre-Deploy Command `cd flask_registration && flask --app run migreren --alle`; na één geslaagde uitrol daarmee `MIGRATE_AT_START=0` (zie 14).
- **Domeinen en DNS.** wikipolitics.nl in Cloudflare zetten (proxy aan), met dezelfde regel voor de kop `X-GU-Origin-Verify` als bij globalunionforum.org (vóór stap 4). Later opendemocracyplatform.org voor het platform en de superbeheerder (vóór stap 5).
- **Render.** wikipolitics.nl als eigen domein bij de bestaande service toevoegen (stap 4). Zo nodig de instantie vergroten (stap 4). De nieuwe omgevingsvariabelen zetten: de database en het eigen geheim van Wikipolitics (de namen die het merk noemt, bijvoorbeeld `DATABASE_URL_WP` en `SECRET_KEY_WP`), `GOOGLE_CLIENT_ID_WP`, `GOOGLE_CLIENT_SECRET_WP` en daarna `MULTITENANT=1` (stap 4); `CENTRAL_DATABASE_URL` (stap 5).
- **Neon.** Twee projecten maken in Frankfurt: dat van Wikipolitics (stap 4) en het centrale (stap 5), en hun verbindingsadres in Render zetten.
- **Resend.** wikipolitics.nl als afzenderdomein toevoegen en de DNS-records (SPF, DKIM) in Cloudflare zetten (stap 4); zo nodig naar Pro.
- **Google.** In Google Cloud een tweede OAuth-client met een toestemmingsscherm voor Wikipolitics, met `https://wikipolitics.nl/auth/google/callback` als terugkeeradres (stap 4).
- **GitHub.** De repository-variabelen `TICK_URLS` en `HEALTH_URLS` met beide domeinen (stap 4).
- **Inhoud.** Voor Wikipolitics: logo, favicon, kleuren, de tekst van de home, over ons, FAQ en privacyverklaring, en wie de verwerkingsverantwoordelijke is (vóór stap 4).

## 12. Open vragen

De antwoorden van Gerhard op deze vragen staan in `docs/open-democracy-platform.md` (B4 en B13); daar gelden ze. Vraag 3 (hetzelfde e-mailadres op twee merken: ja), 5 (een eigen geheim per merk) en 6 (migraties naar een apart commando, stap 2) zijn in stap 1 verwerkt.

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
11. Welk woord gebruikt Wikipolitics voor de kernbegrippen (vraagstuk, voorstel, feit, event)? Gelijk aan GU, of een eigen woordenlijst (een catalogus per merk, 6.2)? Beantwoord in B14: een eigen woordenlijst via de catalogus per merk (aanbeveling en dialoog; vraagstuk, feit en event blijven), gebouwd in stap 3b (15).
12. Moet een gebruiker van GU zijn account kunnen meenemen naar een ander merk, of nooit?

## 13. Stand na stap 1 (21 december 2026)

Stap 1 (het fundament) staat live, met `MULTITENANT` uit: globalunionforum.org is niet zichtbaar veranderd (paginavergelijking na elk deel: 200 van 200 pagina's gelijk). Alleen de vaste domeinen (1.1) werken meteen.

**Afwijkingen van dit plan, en waarom.**

- **Het merk in een WSGI-laag, niet in een `before_request`.** Zo is het merk bekend voordat Flask de sessie opent, en krijgt een onbekend domein een 404 zonder sessie en database.
- **Het register in de code.** Tot de centrale database (stap 5) staan de merken in `app/tenants.py`; `tenants.set_source` vervangt de bron later.
- **Engines in plaats van alleen `get_bind`.** `db.engine`, `create_all` en de migraties gebruiken de engines rechtstreeks; daarom geeft `TenantSQLAlchemy.engines` die van het merk, en is de sessie per app context en merk.
- **Een eigen geheim per merk, niet afgeleid** (besluit B13), zonder overgangsperiode: `gu` houdt `SECRET_KEY`. De configuratie geeft het geheim van het merk, zodat ook bibliotheken die `SECRET_KEY` zelf lezen (Flask-Login) het volgen.
- **De tellers van de rate limit in de database van het merk**, niet centraal met een voorvoegsel: zo hoeft geen sleutel te veranderen, en de centrale database bestaat nog niet.
- **De foutmail ontdubbelt per merk** (opdracht van stap 1, deel B), niet gedeeld.
- **`--tenant` na het commando**: `flask --app run <commando> --tenant <slug>`. Een optie op het niveau van `flask` zelf kan niet (3).
- **`/health` op een onbekend domein** antwoordt zonder database (alleen "de app draait"); een merk dat bij de start faalde, geeft 503 en de andere merken werken door.
- **Templates**: geen `ChoiceLoader` per merk maar eigen paginanamen per merk (6.2).

**Metingen** (lokaal, SQLite, de start na de eerste, drie keer, en een paar pagina's per merk): één merk start in 0,50 seconde met ten hoogste 105 MB geheugen; twee merken in 0,53 seconde met 107 MB. De eerste start op een lege database duurt 1,6 seconde (één merk) en 1,7 seconde (twee merken). Een merk kost dus vooral de migraties bij de start en de verbindingen van zijn pool, niet geheugen; stap 2 haalt de migraties uit de start.

**Bewijs.** `tests/test_tenant_isolation.py` (en `test_tenant_context.py`, `test_tenant_secrets.py`, `test_tenant_database.py`, `test_tenant_commands.py`) draaien met `gu` en `test2`, elk met een eigen database, op SQLite en PostgreSQL. Een sabotagecontrole zette de sessie per merk, de engine per merk, het merk van een thread en de rate limit per merk één voor één uit: telkens werden tests rood, en na herstel weer groen.

## 14. Stand na stap 2 en 3 (22 december 2026)

Stap 2 en 3 staan live, met `MULTITENANT` uit: globalunionforum.org is niet zichtbaar veranderd (paginavergelijking na elk deel: 200 van 200 pagina's gelijk; de GU-bestanden staan op een nieuw pad, dat de vergelijking eerst in de opname naar het nieuwe pad zet).

**Stap 2, de migraties.** `flask --app run migreren --alle` (of `--tenant <slug>`) doet per merk `create_all`, `_migrate_columns`, de backfills, de demo-inhoud bij een merk met `DEMO_CONTENT`, en maakt de tabel van de rate limit; de afsluitcode is 0 of niet 0. Een PostgreSQL advisory lock per merk (en een lock in het proces) maakt twee gelijktijdige runs veilig. De overstap bij Render, in deze volgorde:

1. Het Pre-Deploy Command van de service: `cd flask_registration && flask --app run migreren --alle`.
2. Eén uitrol die daarmee slaagt.
3. Pas dan `MIGRATE_AT_START=0`: de start controleert dan alleen het schema.

**Stap 3, de merklaag.** Waar alles van een merk staat:

- **Instellingen**: `app/tenants.py`, het register (`_gu_settings` voor gu) en `SETTINGS`. Namen (`SITE_NAME`, `SITE_SHORT_NAME`), functies (`FEATURES`: manifest, founder, motion, think_tank), `STATUS` (`live` of `voorbereiding`: noindex en een robots.txt die alles weigert), kleuren (`COLORS`: hoofdkleur, accent, tweede accent), het stijlelement (`STYLE_ELEMENT`: pijlen, stippen, lijnen of niets, tot vijf kleuren), mail (`MAIL_FROM`, `MAIL_REPLY_TO`, `FEEDBACK_ADDRESS`, `CONTACT_ADDRESS`, `PRIVACY_ADDRESS`), de systeemauteur (`SYSTEM_NAME`, `SYSTEM_USERNAME`), Google (`GOOGLE_ENV`: de namen van de omgevingsvariabelen), `FAQ_THEMES` en de schakelaars van stap 1. Wat een merk niet zet, komt uit `BRAND_DEFAULTS` en `_brand_default`: een neutraal merk met zijn eigen naam en domein.
- **Pagina's**: `app/templates/brands/<slug>/` (home, over ons, footer, privacy, en voor gu het manifest, de landenlijst, de initiatiefnemer en de motie). `tenants.page()` (in de templates `brand_page`) kiest de pagina van het merk, met de gedeelde pagina als terugval; de gedeelde home, over ons, footer en privacy zijn neutraal.
- **Bestanden**: `app/static/brands/<slug>/` (logo's, favicons, de iconen van het webmanifest, de downloads, de uitlegvideo); `brand_asset()` geeft het bestand van het merk, anders dat in `app/static/brands/default/`. Het webmanifest is een route per merk. De oude adressen van de bestanden van gu onder `/static/` (van vóór stap 3) sturen met 301 door naar `/static/brands/gu/` (`OLD_FILE_PATHS`, alleen bij gu; een ander merk krijgt daar 404), en `/favicon.ico` stuurt elk merk naar zijn eigen favicon.
- **Kleuren**: de tokens van `colors_and_type.css` zijn die van gu; een merk met eigen kleuren krijgt een `<style>` met de tokens die de app uit drie kleuren berekent (`tenants.palette_tokens`). Een palet onder WCAG AA stopt de start; `tests/test_contrast.py` draait voor het palet van elk merk.

**Afwijkingen van dit plan, en waarom.**

- **De start slaat de controle over tijdens `migreren`.** Het commando laadt de app; met `MIGRATE_AT_START=0` zou de controle van het schema het commando zelf tegenhouden. De start herkent het commando aan de opdrachtregel.
- **Naast de advisory lock een lock in het proces.** Twee runs in één proces (de tests) delen anders een SQLite-database zonder lock.
- **Geen catalogus per merk** (6.2): niet nodig voor stap 3; de gedeelde teksten noemen het merk met `%(site)s` of `%(short)s`. Komt er een eigen woordenlijst voor Wikipolitics, dan alsnog.
- **De `<style>` van een merk zonder nonce.** De CSP staat inline stijlen al toe (`style-src 'unsafe-inline'`), de nonce geldt alleen voor scripts; de CSP blijft voor alle merken gelijk.
- **De foutmail** gaat centraal (de afzender van het eerste merk, `ERROR_MAIL_TO`) en noemt het merk in onderwerp en inhoud.
- **De uitlegvideo** is een bestand van gu (`app/static/brands/gu/video/uitleg/`): een merk zonder eigen video heeft er geen, ook met `EXPLAINER_VIDEO` aan. Sinds 1 januari 2027 heeft Wikipolitics er drie (`docs/uitlegvideo.md`); daarmee is vraag 8 beantwoord.
- **De uitnodigingsmail** noemt het platform alleen een denktank bij een merk met de functie `think_tank` (gu); andere merken krijgen een neutrale zin.
- **Demo-inhoud en FAQ van gu blijven in de code** (`app/routes/forum.py`, `app/faq.py`), alleen voor gu (`DEMO_CONTENT`, `FAQ_THEMES`); `tests/test_brand_guard.py` staat ze toe met een maximum en een reden, en weigert elke nieuwe "Global Union" buiten `brands/gu/`.

**Bewijs.** `tests/test_brand_neutrality.py` rendert voor test2 elke openbare pagina (als bezoeker en als lid) en elke soort mail in elke taal van test2, en roept elke prompt aan met een nepclient: geen "Global Union", "globalunionforum", "Freedom for all", "manifest", "Gerhard", bestanden van gu, continentkleuren of het blauw van GU, op een korte lijst met redenen na (het webmanifest van de browser, het Franse "infraction manifeste"). Een sabotagecontrole zette de paginakeuze, de kleuren en de afzender één voor één terug naar gu: telkens werden tests rood (7, 5 en 3), en na herstel weer groen.

**Wat Gerhard voor Wikipolitics aanlevert** (vóór stap 4):

| Wat | Vorm |
|---|---|
| Logo voor de kop op een lichte achtergrond | SVG, hoogte 60 px in de kop (`logo-navbar-transparent.svg`) |
| Logo voor de footer en de donkere kop | SVG, wit of licht, hoogte 28 tot 60 px (`logo-navbar-dark.svg`) |
| Symbool (inlogpagina's) | SVG, vierkant (`logo-symbol.svg`) |
| Favicon | SVG en een PNG van 96 bij 96; daaruit maken we ook `favicon.ico`, de iOS-icoon (180 bij 180) en de app-iconen (192 en 512) |
| Drie kleuren | hex: hoofdkleur (knoppen en links, wit erop minstens 4,5:1), accent en tweede accent (op wit minstens 3:1); de app berekent de tinten en weigert een palet onder WCAG AA |
| Stijlelement | pijlen, stippen, lijnen of geen, met tot vijf kleuren |
| Naam | de volledige naam en een korte naam |
| Home | titel, een korte inleiding en eventueel een paar blokken tekst, in elke taal van het merk (of Nederlands en Engels, de rest vertalen we) |
| Over ons | wie erachter zit, het doel, contact |
| Privacyverklaring | wie de verwerkingsverantwoordelijke is (open vraag 2), het privacyadres, en waar de tekst afwijkt van die van GU |
| Adressen | afzender (bijvoorbeeld `Wikipolitics <noreply@wikipolitics.nl>`), eventueel een antwoordadres, en de adressen voor feedback, contact en privacy |
| Talen | welke van de vijf talen aan staan |


## 15. Stand na stap 3b (december 2026)

Stap 3b (besluit B14) maakt eigen woorden, thema's, gebieden en fases per merk mogelijk. Wikipolitics is het eerste merk dat ze gebruikt; het staat nog niet in het register van productie (`tenants.wikipolitics()`, voor de tests en de lokale weergave; in het register zetten is stap 4). `MULTITENANT` staat uit; gu is niet veranderd (paginavergelijking na elk deel).

**Deel A, eigen woorden.** De catalogus per merk uit 6.2: `app/brands/<slug>/translations/`, gelezen vóór de gedeelde (`i18n.install_brand_catalogues`). Wikipolitics heeft er een in elk van de vijf talen (nl, en, de, es, fr). Keuzes:

- **De slug van Wikipolitics is `wp`**, zoals de namen in 11 al aannamen (`DATABASE_URL_WP`, `SECRET_KEY_WP`, `GOOGLE_CLIENT_ID_WP`).
- **Wikipolitics staat op dezelfde vijf talen als gu** (sinds 27 december 2026; `ENABLED_LANGUAGES` niet gezet, dus die van config.py). De eigen woorden: de Empfehlung en der Dialog, la recomendación en el diálogo, la recommandation en le dialogue. tests/test_brand_words.py eist dat elke tekst van de Nederlandse catalogus van het merk ook in de, es en fr staat. Een nieuwe taal vraagt eerst de catalogus van het merk in die taal.
- **Geen extract of update voor de catalogus van een merk**: hij heeft alleen msgids van de gedeelde catalogus; een test bewaakt dat, en dat elke gedeelde tekst met de woorden een eigen versie heeft.
- **Prompts**: de keuze van de achtergrondcijfers (de reden bij een grafiek) en het oordeel over een voorstel (de uitleg die de auteur leest) noemen de woorden van het merk (`{proposal}` in `tenants.named`); de andere prompts oordelen intern en blijven gelijk. De sleutels van het antwoord (`proposal_ids`) blijven, want de code leest ze.
- **"the proposer"** in de Engelse uitleg van de FAQ wordt bij Wikipolitics "the author".
- Open vraag 11 is daarmee beantwoord: een eigen woordenlijst per merk, via de catalogus (B14).

**Deel B, thema's.** De instelling `THEMES` (`app/themes.py`): een lijst met een vaste code en een naam (gettext, met de context `theme`, want "Education" is elders al "Opleiding"). Standaard leeg; gu toont nergens iets van thema's. Wikipolitics heeft wonen, onderwijs, zorg, klimaat, internationaal en anders. Een vraagstuk heeft een kolom `theme` (de code, mag leeg). Keuzes:

- **Het thema staat bij het vraagstuk in de regel onder de titel** (na de soort, zoals een toestand, T13), in de lijst van Denk mee in de regel met de fase en het gebied. Het gebied zelf staat zoals voorheen alleen in de lijst.
- **Aanpassen in een eigen kaart "Thema"** op de beheerpagina van het vraagstuk, naast de kaart "Gebied", met dezelfde rechten (`can_edit_area`), en een eigen route (`/vraagstuk/<id>/thema`, 404 bij een merk zonder thema's).
- **Het filter Thema** staat vóór Gebied; `?thema=<code>` werkt samen met de andere filters; een onbekende code telt als geen filter.

**Deel C, gebied.** De instelling `AREA_SCOPES` (`app/areas.py`): de soorten gebied van een merk, in zijn volgorde, gekozen uit `world`, `region` (de vijf werelddelen), `country`, `local` en `district`. Standaard de vier van gu; Wikipolitics heeft `local` (Lokaal), `district` (Regio), `country` en `world`. Bij de start controleert `areas.check_scopes` elk merk. Een regio is een vrije naam in de tabel `districts` van het merk (naam, genormaliseerde unieke sleutel, wie en wanneer, `merged_into`), niet aan een land gebonden; een vraagstuk verwijst ernaar (`area_district_id`). Keuzes:

- **De sleutel** is de naam in kleine letters, zonder accenten, met streepjes en liggende streepjes als spatie. Dezelfde sleutel geeft de bestaande regio, ook als twee verzoeken tegelijk komen (de unieke sleutel, en bij een botsing de regio die er al staat). Een nieuwe regio ontstaat pas als het formulier verder klopt.
- **Typen met suggesties** via een `datalist` met de bestaande regio's, zonder JavaScript; hoogstens 120 tekens, geen regeleinde of link. Voor Lokaal geeft `PLACE_SUGGESTIONS` de plaatsen die eerder gebruikt zijn; gu heeft die instelling uit en houdt zijn formulier.
- **De msgids zeggen "Region"** met de context `district` (ook in het Engels "Region", niet "District"), zodat Wikipolitics in het Engels geen eigen versie nodig heeft; ook "Lokaal" is bij Wikipolitics gelijk aan gu (sinds 27 december 2026; eerder "Stad of gemeente").
- **Beheer** op `/moderator/regios` (404 bij een merk zonder `district`), voor wie kan modereren: de lijst met het aantal vraagstukken, een nieuwe naam per regio (niet de naam van een andere regio: dan samenvoegen), samenvoegen met een korte waarschuwing. Na samenvoegen wijst de oude regio naar de regio die blijft, dus de oude naam en een oude link (`?regio=<id>`) leiden daarheen. Beide staan als moderatoractie in het logboek (`rename_district`, `merge_district`).
- **Denk mee**: bij een merk zonder de werelddelen biedt het filter Gebied de soorten van het merk (`?gebied=local|district|country|world`), zonder filter Land; de keuze van één regio verschijnt zodra Regio gekozen is. Het zoeken vindt ook de naam van een regio.
- **De AI** krijgt alleen de soorten van het merk; voor gu blijft de prompt letterlijk gelijk. Een proefrun maakt geen regio. Bij de achtergrondcijfers telt een regio als geen gebied, want hij hoort niet bij een land.

**Deel D, opmaak en toegankelijkheid.** Nieuw vraagstuk, Denk mee, een vraagstuk en de pagina Regio's van Wikipolitics zijn op 1280 en 390 px nagekeken in de lokale weergave (deel F). Keuzes:

- **Het filter van Denk mee** liep bij Wikipolitics vol (Thema, Gebied, Sorteren en zo nodig Regio: de keuzes werden afgekapt). Bij een merk met thema's of eigen soorten gebied loopt het nu over meer regels (`gu-issuefilter--wrap`); gu houdt zijn raster en zijn HTML.
- **De pagina Regio's**: het veld van de regio die opgaat heet "Regio" (niet nog eens "Samenvoegen", R3), en het formulier staat in een smalle kolom met de knop links.
- **De testpalet is die van Wikipolitics zelf** (pruim, oker, groen: `#7a3b69`, `#b8641f`, `#3d7f5a`), herkenbaar anders dan gu en boven WCAG AA. tests/test_wikipolitics_lokaal.py controleert de pagina's van Wikipolitics (bezoeker, lid, moderator; nl en en) op de regels van tests/test_accessibility.py, het contrast van de palet, en in de browser dat geen pagina breder is dan 320 px.

**Deel E, fases.** De instelling `PHASES` (`app/phases.py`): een keuze uit de bouwstenen feiten, bijstellen, stemmen, samenvatten en vervolg, in die vaste volgorde. Bij de start controleert `phases.check` elk merk: feiten en vervolg altijd, samenvatten alleen met stemmen, elke bouwsteen hoogstens één keer, anders een duidelijke fout (`BadBrand`). Standaard (gu en Wikipolitics) alle vijf, met het samenvattende voorstel per vraagstuk (`final_vote`) zoals nu. Keuzes:

- **Opslaan bij het maken**: een vraagstuk en een event krijgen de fases van hun merk in de kolom `phase_set` (een lijst met komma's); leeg (alles van vóór stap 3b) betekent alle vijf. `Issue.phases` en `Event.phases` geven de opgeslagen fases, zonder samenvatten als `final_vote` uit staat. Zo verandert een latere wijziging van het merk geen lopend vraagstuk. Een vraagstuk in een event krijgt de fases van het event (`copy_rules`).
- **Zonder bijstellen** gaat een vraagstuk na feiten meteen door. In de planning krijgt een fase die er niet is geen tijd: hij begint waar de volgende begint (`adjust_starts_at` gelijk aan `vote_starts_at`, zonder stemmen beide gelijk aan het laatste moment). Het formulier toont alleen de momenten van de fases die er zijn; zonder stemmen heet het laatste moment "Vervolg" (het begin van het vervolg).
- **Zonder stemmen** zijn er geen steun, geen stemlijst, geen stemregels, geen kaart stemrecht, geen stemdatum in de regel onder de titel, geen filter "Stemmen open" en geen uitslag; voorstellen en reacties blijven. Steun weigert de server ook bij een nagemaakte POST. Het formulier van een vraagstuk en van een event toont dan geen stemregels en geen "Iedereen mag stemmen"; zonder samenvatten geen "Afsluiten met een samenvattend voorstel".
- **Niet per merk aangepast**: de FAQ en de uitlegvideo spreken over alle vijf de fases. Een merk met minder fases heeft eigen teksten nodig in zijn catalogus of eigen FAQ-pagina; gu en Wikipolitics hebben alle vijf, dus dat is nu niet nodig.
- **De tests** (tests/test_phases.py) lopen voor alle zes geldige keuzes een vraagstuk door, online en in een event, en controleren dat zonder stemmen geen pagina het stemmen noemt; een oud vraagstuk (leeg) blijft gelijk.

**Deel F, lokale weergave en documenten.** `.venv/bin/python scripts/wikipolitics_lokaal.py` toont Wikipolitics op http://localhost:5050, met een eigen lokale database en neutrale voorbeeldvraagstukken (elk met een thema en een gebied, ook regio's). Keuzes:

- **Een script, geen commando van de app**: de app importeert het niet, dus in productie bestaat het niet. Het stopt op Render, gebruikt altijd eigen SQLite-bestanden in `instance/` (nooit een database uit de omgeving of `.env`) en zet de AI en de mail uit. Wikipolitics krijgt hier localhost als domein, alleen in het register van dit script. tests/test_wikipolitics_lokaal.py bewaakt dat, en gebruikt dezelfde weergave voor de controle op smalle schermen.
- **Privacy**: een deelnemer kan nu een regio toevoegen. Dat is een deel van een openbaar vraagstuk, zoals de plaats al was; bij het verwijderen van een account vervalt de koppeling met de maker (`quality.detach_user`). Geen inhoudelijke wijziging van de privacyverklaring, dus `PRIVACY_UPDATED` blijft.

**Afwijkingen van de opdracht.** Geen. Waar het kleiner kon, staat het hierboven per deel.

**Open voor stap 4.**

- Wikipolitics in het register van productie (`_code_source`), met zijn domein, database, geheim en Google-client in Render; daarna `MULTITENANT` aan (stap 6 in "Een merk toevoegen").
- De startpagina, over ons, de FAQ en het ontwerp van Wikipolitics (O3); de FAQ en een eigen uitlegvideo spreken nu nog over alle vijf de fasen en de woorden van gu waar de catalogus van Wikipolitics ze niet vervangt.
- De thema's van Wikipolitics zijn een eerste lijst (wonen, onderwijs, zorg, klimaat, internationale samenwerking, iets heel anders); Gerhard kan ze vóór de start aanpassen in `_wp_settings`.
- Wikipolitics staat op de vijf talen van gu; een nieuwe taal vraagt eerst zijn eigen woorden in de catalogus van het merk.

## 16. Stap 4: Wikipolitics bouwen en klaarzetten (26 december 2026)

Stap 4 (besluit B15) bouwt Wikipolitics naar ontwerp 2 en zet het klaar om live te gaan. `MULTITENANT` blijft uit tot Gerhard `docs/wikipolitics-livegang.md` volgt; gu is na elk deel gelijk (paginavergelijking).

**Deel A, het merk veilig in het register.** Wikipolitics staat nu in het register van de code (`_code_source`). Aan staat een merk alleen als het in `tenants.started` staat: met `MULTITENANT` uit is dat alleen gu (`tenants.is_on`). Keuzes:

- **`migreren --alle`** doet de merken die aan staan, met `MULTITENANT` uit dus alleen gu; een ontbrekende `DATABASE_URL_WP` houdt het Pre-Deploy Command dan niet tegen. Een commando met `--tenant wp` weigert met `MULTITENANT` uit, want het zou anders in de database van gu werken.
- **wikipolitics.nl met `MULTITENANT` uit** is een onbekend domein: een kale 404, ook met de noodrem `HOST_CHECK=0`; `/health` zegt alleen dat de app draait.
- **De tik per merk, niet per domein.** In plaats van de matrix van domeinen uit 2 (met een variabele `TICK_URLS` die Gerhard zou moeten bijhouden) vraagt `tik.yml` op globalunionforum.org welke merken aan staan (`GET /intern/merken`, met het geheim) en roept de tik per merk aan (`POST /intern/tik?merk=<slug>`). Elk merk heeft zo zijn eigen 120 seconden, een fout bij het ene merk houdt het andere niet tegen, en de lijst volgt vanzelf `MULTITENANT`. De tik van een ander merk draait in een eigen app-context met de sessie en de database van dat merk (`tenants.as_brand_in_request`). Een merk dat bij de start faalde, slaat de tik over (een waarschuwing in de run).
- **De uptimecontrole**: `uptime.yml` roept `/health/all` aan op globalunionforum.org (elke database van elk merk dat aan staat; 503 als er een niet antwoordt) en daarna `/health` op het domein van elk ander merk, zodat ook domein, DNS en certificaat gecontroleerd zijn. `/health/all` en `/intern/merken` bestaan alleen op het hoofddomein; een ander merk noemt de merken niet.
- **Een kapot merk houdt gu niet tegen.** Faalt de database van wp bij de start, dan antwoordt alleen wp 503 (stap 2). Nieuw: ook een ontbrekend geheim of database-adres van een ander merk dan gu stopt de start niet meer, maar maakt alleen dat merk onbereikbaar (503, gelogd en gemaild). Twee merken met één geheim of één database blijven de start stoppen, en gu zonder geheim ook.

**Deel B, huisstijl.** De logo's en iconen van Wikipolitics staan in `app/static/brands/wp/`; de logo's zijn paden, zonder lettertype. Keuzes:

- **Het palet** heeft drie optionele kleuren gekregen (`tenants.OPTIONAL_COLORS`): `ink` (de tekst, token `--gu-ink`), `surface` (de lichte achtergrond achter witte vlakken, `--gu-surface`) en `highlight` (alleen vlak of versiering, `--gu-highlight`). gu zet ze niet en houdt dus zijn waarden; `colors_and_type.css` geeft `--gu-surface` en `--gu-highlight` de waarden die gu al had. De start controleert ze mee: tekst op wit en op de achtergrond 4,5 tot 1, links ook, knoppen op de achtergrond 3 tot 1, en tekst op het geel 4,5 tot 1. Wikipolitics: blauw `#1b45d6` (knoppen, links, ook de accentkleur), rood `#e5322d` (tweede accent), tekst `#14203a`, achtergrond `#e4eafc`, geel `#ffd21f`. Het geel haalt op wit 1,45 tot 1 en is dus nooit tekst of de enige drager van betekenis.
- **Een stylesheet per merk**: `app/static/brands/<slug>/brand.css`, na `kit.css` geladen, alleen als het merk er een heeft (`tenants.stylesheet`); gu heeft er geen, dus zijn HTML blijft gelijk. Het bestand gebruikt alleen tokens (tests/test_brand_style.py). Voor Wikipolitics: de kop zonder lijn met het logo links en het menu rechts, "Inloggen" als menu-item, ronde knoppen, ronde hoeken (12 en 24 px) en een rustige footer van één regel.
- **Smal scherm zonder hamburger**: zoals in het ontwerp lopen de menu-items onder het logo door; de taalkeuze, de bel en het profiel blijven rechts naast het logo.
- **Het menu** heet bij Wikipolitics "Vraagstukken" (de catalogus van het merk vertaalt "Have your say"); FAQ, de taalkeuze, de bel en het profielmenu blijven, zoals de opdracht vraagt. De kleine regel boven de titel van het overzicht vervalt als hij gelijk is aan de titel (T10); bij gu verschillen ze, dus daar blijft hij.
- **De footer** heeft de regel uit het ontwerp en daaronder klein de spelregels, de privacyverklaring en het mailadres: de privacyverklaring moet op elke pagina te vinden zijn.
- **Inter** is het lettertype dat het platform zelf host, met gewichten 300 tot 600. Het ontwerp gebruikt 800 voor de grote koppen; die tonen als 600, met dezelfde krappe spatiëring. Er komt niets van Google.

**Deel C, homepage.** `app/templates/brands/wp/index.html` naar `ontwerp/homepage.html`, met de teksten uit `teksten.md` (Nederlands letterlijk, Engels eigen werk; ook de, es en fr, omdat de gedeelde catalogus geen lege vertalingen toestaat). Keuzes:

- **De themablokken en de soorten gebied** komen uit de instellingen van het merk (`themes.choices()`, `areas.scope_choices()`), dus een gewijzigde lijst thema's verschijnt vanzelf; alleen de iconen staan per code in de pagina. Elk blok linkt naar zijn filter op het overzicht (`?thema=<code>`, `?gebied=<soort>`), ook "Iets heel anders ...".
- **"Doe mee"** gaat voor een bezoeker naar aanmelden en voor een lid naar een nieuw vraagstuk.
- **Geen video**: de foto `gesprek.jpg` zonder afspeelknop en zonder "Hier komt de video"; `EXPLAINER_VIDEO` staat uit voor wp. (Sinds 1 januari 2027 aan, met drie video's: `docs/uitlegvideo.md`.)
- **De tekeningen** (spraakwolken, stippen, schakels) zijn inline SVG met kleuren via klassen van `brand.css`, dus via tokens.

**Deel D, de pagina van een vraagstuk.** Naar `ontwerp/vraagstuk-fase1` tot en met `fase5`: de kop wit, vanaf de fasebalk lichtblauw, witte panelen met grote hoeken, kopjes van de panelen gewoon geschreven in plaats van in hoofdletters, de fasebalk genummerd met witte bollen, alleen de huidige geel met een ring en het driehoekje eronder geel. Alles in `brand.css`, met tokens.

- **Het blok "Nu", "Wat kun jij doen?" en "Daarna"** (`app/phase_guide.py`, `issues/_phase_guide.html`, de opmaak in `kit.css` als `.gu-guide`) is de instelling `PHASE_GUIDE` (aan voor wp, uit voor gu en voor een neutraal merk). De tekst volgt de fase en de fasen van het vraagstuk (stap x van het eigen aantal; geen "Daarna" in de laatste fase; zonder stemmen geen stemlijst), de echte drempel voor steun en het percentage voor aannemen. "Wat kun jij doen?" noemt alleen wat de lezer nu mag, met dezelfde regels als de knoppen (een feit toevoegen, meepraten, een voorstel doen, bijstellen als inbrenger, stemmen met stemrecht, het samenvattende voorstel als initiatiefnemer); een bezoeker krijgt lezen en aanmelden. Gesloten vraagstuk: geen blok.
- **De steunbalk**: een segment per benodigde steun, onder een voorstel dat steun verzamelt, alleen in de eerste fase en bij een drempel tot 12 (daarboven alleen het label met de aantallen).
- **Afwijkingen van het ontwerp, omdat de app het anders doet**: de iconen van de fasen blijven die van de app (vergrootglas, potlood, vinkje, lijst, vlag), een voorbije fase toont zijn icoon op blauw en geen vinkje; Volgen staat rechts naast de titel en niet onder de inleiding; de link "Hoe werkt het? (1 min)" ontbreekt omdat wp geen uitlegvideo heeft (sinds 1 januari 2027 wel); op een smal scherm klapt de fasebalk in tot de huidige fase met "Alle fasen", zoals bij gu; de punten van "Wat kun jij doen?" zijn tekst en geen links, behalve aanmelden en een nieuw vraagstuk; het aantal bij een paneel staat tussen haakjes; de steunbalk staat onder de regel met status en reacties.
- **De andere pagina's** (Vraagstukken, Nieuw vraagstuk, Events, inloggen en aanmelden): lichtblauw tot aan de footer, witte kaarten met grote hoeken zonder rand, kopjes en kleine regels boven een titel gewoon geschreven in plaats van in hoofdletters. Het profiel blijft wit: het is één kolom instellingen met lijnen ertussen, waar losse kaarten niet passen; het krijgt wel de letters en knoppen van wp. Er is geen ontwerp van deze pagina's; ze volgen de stijl van de vraagstukpagina.
- **Sorteren in het overzicht**: bij een merk met thema's of eigen soorten gebied (`gu-issuefilter--wrap`) staat het zoekveld op een eigen regel en delen de keuzes (Thema, Gebied, zo nodig Regio, Sorteren) de regel eronder. Sorteren staat zo nooit alleen op de hele breedte, en een lange naam wordt niet afgekapt. gu gebruikt die variant niet.

**Deel E, teksten.** De teksten van `teksten.md` letterlijk in het Nederlands; het Engels (en de, es en fr, omdat de gedeelde catalogus geen lege vertalingen toestaat) is eigen werk.

- **Over ons**: `brands/wp/about.html`, één kolom tekst, de titel zo groot als op de homepage. Geen kleine regel boven de titel (die zou het menu herhalen, T10).
- **FAQ**: het thema "Over Wikipolitics" staat in `app/faq.py` als thema van wp (`BRAND_THEMES`, `FAQ_THEMES` van wp). De eigen thema's van een merk staan voortaan eerst; bij gu stonden ze al eerst, dus daar verandert niets. Een eigen thema mag `%(site)s` en `%(mail)s` gebruiken.
- **Privacy**: geen kopie. De gedeelde verklaring heeft drie plekken die een merk zelf invult via `brand_page`: `_privacy_who.html` (wie zijn wij; de gedeelde zin is de terugval), `_privacy_after_data.html` (na Welke gegevens) en `_privacy_before_rights.html` (vóór Jouw rechten); de gedeelde versies van de laatste twee zijn leeg. De alinea over inloggen met Google staat er alleen als het merk Google heeft (`google_enabled()`); wp heeft geen Google-client, dus geen alinea. De lijst van dienstverleners noemt Google nog wel; dat is een vaste alinea, die ik niet heb aangepast. De datum: de nieuwe instelling `PRIVACY_UPDATED` (26 december 2026 voor wp); de pagina toont de laatste datum, voor gu blijft het de oude.
- **Adressen**: `MAIL_FROM` "Wikipolitics <noreply@wikipolitics.nl>"; antwoorden, contact, feedback en privacy allemaal info@wikipolitics.nl.

**Deel F, voorbeeldinhoud.** `app/brand_demo.py` maakt voor een merk met `app/brands/<slug>/demo.json` (alleen wp) eenmalig de voorbeeldvraagstukken, als laatste stap van `migreren`. Er is geen apart commando. Een rij `brand_demo_seeded` in de instellingen onthoudt dat het gebeurd is; een verwijderd vraagstuk komt dus niet terug. Sinds versie 2 (29 december 2026, markering `brand_demo_seeded_v2`) staat elke tekst in de vijf talen in `demo.json` en gaat zonder AI de vertaalcache in; het origineel is de taal van de schrijver. De titels hebben "(demo)" erachter. Bij de eerste migratie met versie 2 gaan de oude voorbeelden weg, behalve een vraagstuk waaraan een echt account meedeed.

- **De fasen**: gerekend vanaf het aanmaken. De lopende fase duurt nog 21 dagen; de fasen erna elk 7 dagen.
- **De acht voorbeeldaccounts**: e-mail `<naam>@demo.invalid` (een domein dat niet bestaat) met een willekeurig wachtwoord, dus inloggen kan niet. Verder:
  - de mailfunctie stuurt naar dat domein niets;
  - de maandcijfers tellen ze niet;
  - `set_role` weigert ze een rol als moderator;
  - `can_vote` geeft ze geen stemrecht; hun steun aan aanbevelingen staat er al.
- **Verwijderen**: een moderator verwijdert een voorbeeldvraagstuk als elk ander; testers reageren gewoon.

**Deel G, klaarzetten.** `STATUS` blijft `voorbereiding`. Gerhard volgt `docs/wikipolitics-livegang.md` (tests/test_wikipolitics_livegang.py bewaakt dat het draaiboek elke stap noemt, met wat je ziet en hoe je teruggaat, en geen geheimen bevat). Keuzes:

- **De AI-limiet**: 3 miljoen tokens per maand, in de instellingen van wp; gu houdt zijn limiet uit de omgeving. Boven de limiet stopt alleen wat kan wachten (achtergrondcijfers, het gebied bepalen); vertalen, kwaliteit en spelregels gaan door, zoals bij gu.
- **Cloudflare ook voor wikipolitics.nl.** De app vertrouwt het IP-adres van de bezoeker alleen met het kenmerk dat Cloudflare meestuurt (`X-GU-Origin-Verify`, één geheim voor de hele service). Zonder Cloudflare voor wp zou de app voor elke bezoeker van wp hetzelfde adres zien, en zouden de limieten per adres voor alle testers samen gelden. De kleinste oplossing is geen code: wp krijgt dezelfde Cloudflare-instellingen als gu (de DNS gaat van TransIP naar Cloudflare, het domein blijft bij TransIP). Dat stond al in 11.
- **Google**: geen eigen client voor wp in deze stap; het draaiboek noemt Google dus niet.
- **De overgang nagespeeld op PostgreSQL 18** (een lokale server, met het adres van productie: de app draait dan als productie): uit, dan aan met een lege database voor wp, dan weer uit en weer aan, telkens met `migreren --alle` zoals het Pre-Deploy Command. De 200 pagina's van gu waren in elke toestand gelijk aan die van vóór de overgang. Met `MULTITENANT` uit gaf wikipolitics.nl 404 en noemde `/health/all` alleen gu. Aan gaf wp de homepage, zes voorbeeldvraagstukken, acht voorbeeldaccounts en een robots.txt die alles weigert. Weer aan maakte niets dubbel.

**Deel H, nakijken en vastleggen.** Elk scherm van wp is op 1280 en 390 pixels naast ontwerp 2 gelegd, in het Nederlands en Engels, als bezoeker, lid en moderator. Hersteld: op een smal scherm werd het tabblad "Recommendations" (en op 320 pixels "Aanbevelingen") afgekapt. Een tabblad is nu nooit smaller dan zijn langste woord; onder 360 pixels gaat het derde naar een tweede rij. Verder:

- **De lokale weergave** (`scripts/wikipolitics_lokaal.py`) toont dezelfde voorbeeldvraagstukken als wikipolitics.nl (uit de migratie) en geen Google, zoals in productie. Hij heeft een lokaal lid (`/_lokaal_lid`) naast de moderator, en `/_vraagstuk/<n>` opent het n-de vraagstuk.
- **De tests met de echte huisstijl**: de toegankelijkheidstest van wp loopt nu ook over elk voorbeeldvraagstuk (drie fasen, met antwoorden in de dialoog) en de privacyverklaring. De smalle-schermtest in de browser loopt over elk voorbeeldvraagstuk, over ons en privacy. De contrast-, woorden- en neutraliteitstests liepen al met het palet, de catalogus en de pagina's van wp.
- **De toegankelijkheidscontrole** vond zo een knop zonder naam: de lijn naast de antwoorden in een dialoog. Die lijn is met opzet verborgen voor schermlezers en buiten de tabvolgorde (`aria-hidden`, `tabindex="-1"`); de knop ernaast met een naam doet hetzelfde. De controle slaat zo'n element nu over, met een eigen test. gu verandert niet.
- **Het ontwerp** staat in `docs/design/wikipolitics/` (de zes pagina's en hun schermafdrukken). De drie voorbeeldpagina's van stap 3 zijn weg; niets gebruikte ze nog.
- **Afwijkingen die blijven**, bovenop die van deel D:
  - het menu heeft FAQ, de taalkeuze, de bel en het profiel in plaats van Events en Profiel;
  - geen video op de home, en geen link "Hoe werkt het?" bij de fasebalk: er is nog geen uitlegvideo (sinds 1 januari 2027 wel, `docs/uitlegvideo.md`);
  - een feit toont zijn titel met "meer", niet de hele tekst met de bron;
  - de dialoog heeft geen aantal in de kop;
  - een aanbeveling in de lijst toont geen versienummer;
  - stemrecht na drie keurmerken, zoals bij gu. Een beheerder kan een tester de rol Stemmer geven (draaiboek, stap 12).

## 17. Stand na stap 4 (26 december 2026)

Wikipolitics is gebouwd en staat klaar; bij het afronden van stap 4 stond `MULTITENANT` nog uit. Gerhard zette hem op 26 december 2026 om 19.27 uur aan met het draaiboek: gu en wp zijn allebei live. De paginavergelijking gaf na elk deel 200 van 200 pagina's gelijk. De volledige suite was groen op SQLite en PostgreSQL, lokaal en op GitHub. De overgang is op PostgreSQL nagespeeld (deel G).

Waar alles van Wikipolitics staat:

- **Register en instellingen**: `app/tenants.py` (`wikipolitics()`, `_wp_settings`), met `STATUS` `voorbereiding`, `AI_MONTHLY_TOKEN_LIMIT` 3 miljoen en `PHASE_GUIDE` aan.
- **Huisstijl**: `app/static/brands/wp/brand.css`, met de logo's, iconen en de foto in `app/static/brands/wp/`.
- **Pagina's**: `app/templates/brands/wp/` (home, over ons, footer, de drie stukken van de privacyverklaring).
- **Woorden**: `app/brands/wp/translations/`.
- **Voorbeeldinhoud**: `app/brands/wp/demo.json`, met `app/brand_demo.py`.

Nieuw voor elk merk:

- `PHASE_GUIDE`;
- `PRIVACY_UPDATED`;
- de drie stukken van de privacyverklaring;
- eigen FAQ-thema's eerst;
- de voorbeeldinhoud per merk uit een bestand.

Wat Gerhard doet: `docs/wikipolitics-livegang.md`, van boven naar beneden. Volgende stap: 5 (de centrale database en de superbeheerder).
