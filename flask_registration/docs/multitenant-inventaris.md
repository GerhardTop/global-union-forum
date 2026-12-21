# Open Democracy Platform: inventaris

Stand van 21 december 2026. Dit document beschrijft wat in de code vastzit aan Global Union of aan één installatie. Het is de basis voor `docs/multitenant-plan.md`. Er is niets aan de app veranderd; de regelnummers gelden voor de commit waarin dit document staat.

Per punt staan het bestand en de regel, wat er vastligt, en een schatting van het werk:

- **klein**: een constante, een instelling of een variabele in een template;
- **middel**: een nieuwe instelling per merk, een mechanisme om iets per merk te kiezen, of veel plekken met hetzelfde patroon;
- **groot**: een nieuw systeem, of een volledige set inhoud per merk.

Paden zijn relatief aan `flask_registration/`; `../` is de root van de repository.

## 1. Merk en inhoud

### 1.1 De naam van het merk in teksten

| Waar | Wat ligt vast | Werk |
|---|---|---|
| 58 templates, `{% block title %}` (bijvoorbeeld `app/templates/base.html:6`, `index.html:3`, `about.html:2`, `admin/*.html`, `moderator/*.html`) | De paginatitel eindigt op " · Global Union" | middel (veel plekken, één patroon: `{{ brand.short_name }}`) |
| `profile.html:11`, `kies_gebruikersnaam.html:10`, `login.html:60`, `wachtwoord_vergeten.html:10`, `wachtwoord_reset.html:11`, `landing.html:9`, `spelregels.html:8`, `forum/achtergrond.html:16` | De naam van het merk als kleine regel boven de titel | klein |
| `_header.html:6`, `_footer.html:12` | Alt-tekst "Global Union" bij het logo | klein |
| `_header.html:30-31` | Het menu-item Manifest (GU-inhoud) | middel (menu per merk) |
| `_footer.html:3-8, 13, 16, 24, 33, 34, 39` | Gekleurde pijlen per werelddeel, "Freedom for all", "The Think Tank", info@globalunionforum.org, Amsterdam, © Global Union Forum | middel (footer per merk) |
| `app/models.py:487-488` | `SYSTEM_USERNAME = 'global.union'`, `SYSTEM_NAME = 'Global Union Forum'`; `background_figures.py` schrijft deze naam in `Post.author_name`, dus in de database | klein tot middel |
| `app/events.py:1181, 1184`, `events/form.html:180`, `events/manage.html:89`, `privacy.html:64` | "...openbaar in het Global Union-forum" | middel (placeholder `%(site)s`, nieuwe msgids in vijf talen) |
| `app/utils.py:242, 254`, `app/routes/auth.py:49, 61` | Onderwerp en afsluiting van de mails voor e-mailbevestiging en wachtwoordherstel | klein (placeholder) |
| `app/routes/social.py:123-132` | De uitnodiging: onderwerp, de missie van GU ("een denktank die onderzoekt of het succes van de EU wereldwijd kan...") en de afsluiting | middel (slogan per merk) |
| `app/routes/social.py:189, 195` | Feedback gaat naar feedback@globalunionforum.org, met een Nederlands onderwerp in de code | klein |
| `templates/email/notification.html:4`, `email/_home_link.html:2` ("Ga naar Global Union Forum") | Kop en voet van elke mail | klein |
| `app/sources/owid.py:36` (ook gebruikt in `sources/eurostat.py`) | `USER_AGENT = 'GlobalUnionForum/1.0 (+https://globalunionforum.org)'` | klein (of één neutrale platformnaam) |
| `messages.pot`, kop van de `.po`-bestanden | `Project-Id-Version: Global Union Forum 1.0` | klein (cosmetisch) |

Interne namen die een bezoeker niet ziet (de klassen `gu-`, de tokens `--gu-*`, de kop `X-GU-Background`, `X-GU-Origin-Verify`, het cookie `guf_events`, de localStorage-sleutels `guf.draft.`, `window.GU`) kunnen blijven. Cookies en localStorage zijn al per domein gescheiden.

### 1.2 Logo's, favicons, afbeeldingen, meta

| Waar | Wat ligt vast | Werk |
|---|---|---|
| `app/static/assets/*.svg` (zeven bestanden, gebruikt in `_header.html:5`, `_footer.html:12`, `login.html:59`, `kies_gebruikersnaam.html:9`, `wachtwoord_vergeten.html:9`, `wachtwoord_reset.html:10`) | Het GU-logo en het woordmerk "GLOBAL UNION" | middel (map per merk, `static/brands/<merk>/`, plus een helper) |
| `base.html:8-13`, `app/static/favicon*`, `apple-touch-icon.png`, `web-app-manifest-*.png` | Favicons van GU | middel |
| `app/static/site.webmanifest` | `"name": "Global Union Forum"`, `theme_color #3ab0f0`; een statisch bestand | middel (een route die per merk rendert) |
| `assets/founder-gerhard-top.jpg` (`initiatiefnemer.html:14`) | Foto van de initiatiefnemer | klein (alleen GU) |
| `email/notification.html`, `email/digest.html:8`, `email/_home_link.html:2` | Accentkleur `#1b74b8` vast in de mails | klein |

Er zijn geen `og:`- of `twitter:`-tags en geen meta-beschrijving. Daar valt niets weg te halen.

### 1.3 Kleuren en lettertype

| Waar | Wat ligt vast | Werk |
|---|---|---|
| `app/static/css/colors_and_type.css:28-114` | De merktokens (`--gu-globe`, `--gu-ink`, `--gu-night`, `--gu-payoff`), de vijf kleuren van de werelddelen, de actie- en linkkleuren (`--gu-action`, `--gu-link`, bewaakt door `tests/test_contrast.py`), het lettertype Inter | middel (tokens per merk overschrijven; elk palet moet door de contrasttest) |
| `app/static/css/kit.css` | 918 keer `var(--gu-*)` (die volgen vanzelf) en ongeveer 240 vaste hexkleuren, waarvan een paar het blauw van GU zijn (bijvoorbeeld `:355`); de rest is betekenis (rood, groen) | middel |
| `index.html`, `about.html`, `manifest.html`, `motie_d66.html`, `_footer.html:4-8` | 39 keer een werelddeelkleur in de pagina | klein (verdwijnt met de GU-pagina's) |

### 1.4 Inhoudspagina's

| Pagina | Wat ligt vast | Werk |
|---|---|---|
| Home, `index.html` (379 regels, 104 msgids; route `routes/main.py:126`) | Van boven tot onder GU: de acht stappen, "Freedom for all", "Een unie van functionerende democratieën", de quote van Mark Carney, het manifest | groot (een eigen home per merk) |
| Manifest, `manifest.html` (420 regels, 109 msgids; `/manifest`) | Het manifest van GU, met auteur | middel (route en menu alleen bij GU) |
| Landenlijst, `landenlijst.html`, `app/data/landenlijst_data.json`, `routes/main.py:24-44`, `static/downloads/` | Het "Global Union-niveau" per land en de downloads | klein tot middel (alleen GU) |
| Over ons, `about.html` (20 msgids) | GU als denktank, de link naar de initiatiefnemer, info@globalunionforum.org | middel tot groot (inhoud per merk) |
| `/gerhardtop`, `initiatiefnemer.html` | Persoonlijke pagina | klein (alleen GU) |
| `/motie_d66`, `motie_d66.html` | Campagne van GU, met een persoonlijk e-mailadres in de pagina | klein (alleen GU) |
| FAQ, `app/faq.py` | Thema 1 "Global Union Forum" (`:63-87`) en thema 2 "Manifest" (`:90-114`) zijn GU; thema 3 en 4 zijn platform, op een zin na (`:191`) | middel (thema's per merk, placeholder) |
| Spelregels, `spelregels.html`, `_rules_list.html` | De regels zelf zijn neutraal (één set regels); alleen de kleine regel boven de titel | klein |
| Privacy, `privacy.html` (40 msgids; datum in `routes/main.py`) | Verwerkingsverantwoordelijke "Stichting Global Union Forum (in oprichting)", privacy@globalunionforum.org | middel (per verantwoordelijke; ook een juridische vraag) |
| Uitlegvideo, `app/static/video/uitleg/`, `app/explainer.py:17` | De video's vertellen over GU ("Global Union Forum is een open denktank"); de map ligt vast | klein tot middel (map en schakelaar per merk) |
| `/wikipolitics/design`, `/overwegingen`, `/example`, `app/routes/wikipolitics.py:31-63` | Statische voorbeeldpagina's met een ruimere CSP, nu op elk domein bereikbaar | klein (weg, of alleen bij een merk) |

### 1.5 Vertalingen

- Elke taal heeft 1806 items. Ongeveer 330 daarvan (18%) zijn inhoud van GU: manifest 109, home 104, FAQ ongeveer 25, privacy 40, motie 21, over ons 20, landenlijst 13, footer 12, initiatiefnemer 8.
- 35 msgids per taal bevatten "Global Union". Ongeveer 20 daarvan zijn korte UI-teksten (mails, events, kleine regels boven titels); die krijgen een placeholder (middel).
- De lange GU-teksten kunnen in de gedeelde catalogus blijven, als ze alleen bij GU worden getoond. Wil een merk eigen teksten (een eigen home, een eigen FAQ), dan is er een laag voor overschrijvingen per merk nodig (groot).
- 20 testbestanden (78 regels) en `tests/data/faq_snapshot.json` noemen het merk (middel).

### 1.6 AI-prompts

| Waar | Wat ligt vast | Werk |
|---|---|---|
| `app/quality.py:67` (`_JUDGE_SYSTEM`), `:502` (`_ITEM_JUDGE_SYSTEM`), `:517` (een vraagstuk "past bij Global Union als...") | De naam van het merk in de instructie voor het kwaliteitsoordeel en de toets aan de gedragsregels | klein (neutraal "een overlegplatform", of de naam bij de aanroep invullen) |
| `app/background_figures.py:247, 259, 328, 340` (en de afgeleide prompts `_BOTH`) | Idem voor de achtergrondcijfers | klein |

Vertalen (`quality.py`, `_TRANSLATE_SYSTEM`) en het gebied (`areas.py`) zijn al neutraal.

### 1.7 Demo-inhoud

| Waar | Wat ligt vast | Werk |
|---|---|---|
| `app/routes/forum.py:166` (`DEMO_USER_EMAILS`, `*.demo@globalunionforum.org`), `:222` (`_seed_forum`), `app/__init__.py:820-823` | Bij elke start komen er GU-demogesprekken in de database ("Het idee · principe 1", het manifest) | middel (per merk, of alleen GU) |
| `app/quality.py` `seed_demo_awards()`, aangeroepen in `app/__init__.py:1147` | Demo-keurmerken | klein |
| `app/cli.py` `seed-demo-issues`, `seed-demo-voorbeeld`, `seed-test-issues` | Demo-vraagstukken van GU | klein |

## 2. Configuratie

### 2.1 Omgevingsvariabelen

`config.py` maakt `Config` één keer bij het importeren; `create_app()` leest hem met `from_object` (`app/__init__.py:855`). Een paar waarden slaan `app.config` over en lezen `os.environ` zelf: `RESEND_API_KEY` (`app/mail.py:42, 115`), `ORIGIN_VERIFY_SECRET` (`app/utils.py:50`), `TICK_SECRET` (`app/routes/intern.py:29`), `DATABASE_URL` en `GUF_ENV` (`app/__init__.py:847-850`). Om iets per merk te maken is eerst een opzoeking per verzoek nodig ("de instellingen van dit merk"): middel, als basiswerk.

| Variabele | Waar | Wat ligt vast | Werk |
|---|---|---|---|
| `SECRET_KEY` | `config.py:111` | Eén sleutel tekent sessies, e-mailbevestiging, wachtwoordherstel, de links in meldingen en het eventcookie (zie 2.2) | middel |
| `DATABASE_URL` (en `DB_*`) | `config.py:15-27, 112`; `app/__init__.py:847, 858` | Eén database | groot (zie 3) |
| `GUF_ENV` | `app/__init__.py:850` | Productie of test, voor alles samen | klein |
| `RESEND_API_KEY` | `config.py:176`; `app/mail.py:42, 115` | Eén account bij Resend | klein (kan gedeeld blijven als elk afzenderdomein in hetzelfde account is geverifieerd) |
| `ERROR_MAIL_TO` | `config.py:179`; `app/mail.py:109` | Eén ontvanger voor de foutmail | klein (centraal, met het merk in de mail) |
| `ANTHROPIC_API_KEY` | `config.py:122`; `app/quality.py:180-186` (`_client()`) | Eén sleutel, één rekening | klein (gedeeld; `ai_usage.tenant` houdt het gebruik per merk bij) |
| `AI_MONTHLY_TOKEN_LIMIT` | `config.py:127` | Eén limiet | klein (later per merk, in de centrale database) |
| `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` | `config.py:159-160`; `app/__init__.py:917-923` | Eén OAuth-client | middel (zie 2.5) |
| `ORIGIN_VERIFY_SECRET` | `app/utils.py:50` | Eén geheim voor Cloudflare | klein (zie 2.4) |
| `TICK_SECRET` | `app/routes/intern.py:29` | Eén geheim voor de periodieke taak | klein (zie 3.4) |
| `SESSION_IDLE_HOURS_*`, `SESSION_MAX_DAYS` | `config.py:166-168` | Voor alle merken gelijk | klein (één set regels, mag gedeeld blijven) |
| Schakelaars: `BACKGROUND_FIGURES` `:130`, `EXPLAINER_VIDEO` `:134`, `EUROSTAT_FIGURES`, `PARTICIPANT_PROFILE`, `EVENTS` `:147`, `NEW_MARKERS` `:150` | `config.py` | Globaal aan of uit | middel samen (één opzoeking, dan elke `config.get` vervangen door een instelling van het merk) |
| `LANGUAGES`, `ENABLED_LANGUAGES`, `DEFAULT_LANGUAGE`, `VISITOR_FALLBACK_LANGUAGE` | `config.py:83-107` | Voor alle merken gelijk | middel (de helpers in `app/i18n.py` hebben het merk nodig) |
| Tijdzone | `app/issues.py:173` (`LOCAL_TZ`), `app/events.py:1043` | Europe/Amsterdam | klein (goed voor beide merken) |
| `WEB_CONCURRENCY`, `GUNICORN_THREADS`, `preload_app` | `gunicorn.conf.py:23-38` | `post_fork` sluit precies één database-engine en één engine van de limiter | middel (elke engine per merk sluiten) |

Achterhaald: `README.md` noemt `MAIL_SERVER` tot en met `MAIL_PASSWORD`; de app leest die niet (mail gaat via Resend). `.env.example` hoort bij een hulpscript, niet bij de app (klein, documentatie).

### 2.2 SECRET_KEY en cookies

- **Sessiecookie.** Naam `session`, zonder `SESSION_COOKIE_DOMAIN` en zonder `SERVER_NAME`, dus alleen voor het eigen domein: de browser stuurt hem niet naar een ander merk. `HttpOnly`, `SameSite=Lax` (`config.py:170-171`), Secure via Talisman (`app/__init__.py:940`).
- **Het risico.** Met één `SECRET_KEY` is een sessiecookie van merk A ook geldig getekend voor merk B. De browser stuurt hem niet mee, maar wie hem kopieert, heeft op B een sessie met een gebruikersnummer dat daar een ander account is (`app/models.py:284`, `load_user`). Nodig: een sleutel per merk, of het merk in de sessie plus een controle. Middel, en belangrijk voor de veiligheid.
- **Tokens met dezelfde sleutel.** E-mailbevestiging (`app/utils.py:226`), wachtwoordherstel (`app/routes/auth.py:29-37, 412`), links in meldingen (`app/notifications.py:298, 305`), het eventcookie (`app/events.py:511`). Geen van alle bevat het merk: een token van A werkt op het domein van B, tegen de database van B. Het merk in de salt of de inhoud: klein tot middel.
- **Taalcookie** `lang` (`app/i18n.py:31`, gezet in `app/__init__.py:908-914`) en **eventcookie** `guf_events` (`app/events.py:503`): alleen voor het eigen domein. Klein.
- Het remember-cookie van Flask-Login wordt niet gebruikt (`app/sessions.py`). Niets te doen.

### 2.3 CSP, hosts en domeinen

- **Talisman** (`app/__init__.py:925-944`): één CSP voor elk domein. `'self'` volgt het domein al; `connect-src` noemt `https://api.anthropic.com` (`:931`). Per merk alleen nodig als een merk externe bestanden laadt: klein.
- **Geen lijst van toegestane domeinen.** Er is geen `SERVER_NAME` en geen `TRUSTED_HOSTS`. `ProxyFix(x_for=0, x_proto=1, x_host=1)` (`app/__init__.py:1155`) neemt het domein uit `X-Forwarded-Host`, en elke `url_for(..., _external=True)` volgt dat domein: de link onder elke mail (`app/mail.py:30`), de dagelijkse samenvatting (`app/digest.py:225`), de meldingen (`app/notifications.py:316`), e-mailbevestiging (`app/utils.py:236`), Google (`app/routes/auth.py:217`), uitnodigingen (`app/routes/social.py:116`), events (`app/routes/events.py:313, 466`; `app/events.py:1166`). Goed, want links volgen het merk; maar het domein komt van de client. Nodig: een lijst van domeinen per merk (een onbekend domein krijgt 404), en een vaste basis-URL per merk voor links buiten een verzoek (de periodieke taak). Middel.
- **Vaste domeinen in de code.** `app/mail.py:7` (`FROM_ADDRESS`), `:70-71` (onderwerp van de foutmail), `app/routes/social.py:195`, `app/sources/owid.py:36`, `_footer.html:33`, `about.html:108`, `privacy.html:10`. Klein per plek.

### 2.4 Cloudflare en de echte IP

- `app/utils.py:15-57`: met `ORIGIN_VERIFY_SECRET` vertrouwt de app `CF-Connecting-IP` alleen als de kop `X-GU-Origin-Verify` klopt (`hmac.compare_digest`). `X-Forwarded-For` wordt nooit vertrouwd.
- Vast: één geheim en één regel in Cloudflare. Een tweede zone (wikipolitics.nl) heeft dezelfde regel nodig. Eén gedeeld geheim voor alle zones is het eenvoudigst: klein.

### 2.5 Google

- Eén OAuth-client (`app/__init__.py:917-923`). De terugkeer-URI volgt het domein (`app/routes/auth.py:217`); state en nonce staan in de sessie, die per domein is.
- Google wil elke terugkeer-URI vooraf in de console. Twee wegen: dezelfde client met een extra URI (klein, maar het toestemmingsscherm toont naam en logo van GU: niet neutraal), of een client per merk (`oauth.register` per merk, middel).

### 2.6 Resend en mail

- Eén afzender, `Global Union Forum <noreply@globalunionforum.org>` (`app/mail.py:7`), voor elke mail (`send_email`, `:41-58`). Per merk: een afzender in de instellingen van het merk en het domein geverifieerd bij Resend (SPF en DKIM in de DNS). Klein in code, plus DNS.
- De foutmail (`app/mail.py:70-140`): één ontvanger, het merk staat niet in onderwerp of inhoud. Het merk toevoegen aan de regels van `_error_details`: klein.

### 2.7 Anthropic

- Eén sleutel, één fabriek voor de client (`app/quality.py:180-186`). Modellen als constanten: `TRANSLATION_MODEL`, `SHORT_TRANSLATION_MODEL`, `JUDGE_MODEL` (`app/quality.py:34-50`), `SELECTION_MODEL` (`app/background_figures.py:41`). Neutraal ten opzichte van het merk.
- Sinds deze stap loopt elke aanroep via `app/ai_usage.py` (`create`), met een kolom `tenant` (nu altijd `gu`). Gedeeld kan blijven; een limiet per merk is klein.

### 2.8 Render en GitHub

- `../render.yaml:1-10`: alleen ter referentie; de service is geen Blueprint en heet `global-union-forum`. Eén service met één set omgevingsvariabelen en één `DATABASE_URL`. Eigen domeinen worden per service in het dashboard van Render toegevoegd: wikipolitics.nl komt daar bij. Middel.
- `../.github/workflows/tik.yml:15, 28`: de periodieke taak elk uur op `https://globalunionforum.org/intern/tik`, met `--max-time 120`. Klein tot middel (zie 3.4).
- `../.github/workflows/uptime.yml:29`: `HEALTH_URL` is `https://globalunionforum.org/health`, user agent "Global Union Forum uptime check". Klein (een matrix van adressen).
- `../.github/workflows/tests.yml`: twee jobs (SQLite en PostgreSQL 18), geen domein. Testen met meer merken: middel (zie het plan).

## 3. Data

### 3.1 Het db-object

- `app/__init__.py:22` `db = SQLAlchemy()`, één keer gekoppeld in `:867`. Elk model en elke query gebruikt `db.session` of `Model.query`: ongeveer 52 tabellen in `app/models.py`. Per merk een eigen database betekent een sessie of engine per verzoek. Groot, de kern van het werk.
- `app/models.py:284` `load_user` haalt de gebruiker uit `db.session`: dat moet de database van het merk van dit verzoek zijn. Middel, en belangrijk voor de veiligheid (zie 2.2).
- `config.py:34-45` (opties voor de pool van Neon): herbruikbaar per engine. Klein.
- `gunicorn.conf.py`: `preload_app = True` draait de migraties bij de start één keer in het hoofdproces; `post_fork` sluit `db.engine` en de engine van de limiter. Met meer engines moeten ze allemaal dicht. Klein.

### 3.2 Migraties bij de start

Alles staat in `app/__init__.py:1139-1149`, binnen één app context, tegen `db.engine`:

1. `never_reuse_ids()`, `db.create_all()` (`:1142`): maakt alle tabellen. De centrale database heeft andere tabellen nodig (een eigen metadata of een bind-key). Middel.
2. `_migrate_columns()` (`:1143`, vanaf `:78`): ongeveer 25 idempotente stappen (kolommen, indexen, de overzetting van de oude inhoudskolommen in `content_migration`, opruimen van weesvertalingen, backfills van issues, events, fasen en markeringen). Elke stap gebruikt `db.engine` of `db.session` impliciet; ze zijn per stuk klein om in een lus per merk te zetten. Eén stap houdt een vlag in het geheugen van het proces bij (`_QUALITY_STATUS_COLUMN_ADDED`, `:666-669`); die moet per merk. Klein.
3. `_seed_forum()` (`:1145`) en `seed_demo_awards()` (`:1147`): GU-demo-inhoud, zie 1.7.

Samen groot: de start duurt langer met elk merk, en één kapotte database mag de andere merken niet tegenhouden (per merk vangen en melden). Middel.

### 3.3 Achtergrondthreads

Ze geven alleen `app` mee (`current_app._get_current_object()`) en openen in de thread een nieuwe app context met de globale `db.session`. Geen van alle draagt het merk: in een nieuwe context zouden ze stil in de standaarddatabase schrijven. Middel samen.

- `app/content_jobs.py:212-260` (vertalingen direct na opslaan; `_start` `:238`) en de achterstandsrun (`:331-378`).
- `app/background_figures.py:165-190` (achtergrondcijfers; `_start` `:175`).
- `app/quality.py:471-485, 616` (`_schedule`: kwaliteitsoordeel en toets aan de gedragsregels).
- Listeners op `db.session` (`app/content_i18n.py:535-545`, `app/new_markers.py:272`, `app/content_jobs.py:381-386`, `app/background_figures.py:1790-1792`): werken door als alle merken één scoped-sessieklasse delen; breken bij een eigen sessiemaker per merk.

### 3.4 Periodieke taak en gezondheid

- `app/routes/intern.py:56` `tik()`: `digest.tick()` (fasen, meldingen, de dagelijkse samenvatting; `app/digest.py:300`), het vangnet voor vertalingen, de achtergrondcijfers, de Eurostat-catalogus en nu het opruimen van `ai_usage`. Alles op één database; de links in de mails komen van het domein van `TICK_URL`. Per merk: een lus over de merken met elk een eigen sessie en basis-URL, of één aanroep per domein. Middel.
- `eurostat_catalog` (`app/models.py`) is gedeelde referentiedata: hoort in de centrale database, anders ververst elk merk hem apart. Klein.
- `app/routes/intern.py:39` `/health`: `SELECT 1` op de ene database. Per merk de eigen database, plus de centrale. Klein.

### 3.5 CLI

`app/cli.py:38` `register_cli`; ongeveer 20 commando's, allemaal op de ene `db`, geen `--tenant`. Gevaarlijk zonder keuze van het merk: `reset-content` (`:252`) en `reset-for-test` (`:426`, vraagt nu de naam van de database). De groep `rechten` (`:697-726`) moet per merk werken. Een optie `--tenant` op groepsniveau die de sessie koppelt voor elk commando: middel.

### 3.6 Geheugen van het proces

| Waar | Wat | Werk |
|---|---|---|
| `app/new_markers.py:49` `_SINCE` | Het moment waarop "nieuw" aanging, na de eerste keer uit de database in het geheugen; merk B krijgt het moment van merk A. Een echt lek tussen merken | klein (sleutel per merk) |
| `app/content_jobs.py:171-175` `_LOCK`, `_STATS`, `_RUN` | Eén achterstandsrun per proces, één set tellers; de beheerpagina van A zou de run van B tonen | klein tot middel |
| `app/__init__.py:60` `_error_mail_last_sent` | Ontdubbelen van de foutmail per soort fout, voor alle merken samen | klein (acceptabel, of het merk in de sleutel) |
| `app/__init__.py:666-669` `_QUALITY_STATUS_COLUMN_ADDED` | Zie 3.2 | klein |
| `lru_cache` in `app/events.py` en `app/sources/countries.py`, `app/explainer.py:18` | Vaste data (tijdzones, landen, video) | klein (geen probleem, zolang die data niet per merk wordt) |
| `app/content_i18n.py:112-126` | Cache van vertalingen in `flask.g`, per verzoek | geen probleem bij één merk per verzoek |

### 3.7 Bestanden en instellingen

- De app schrijft geen bestanden tijdens het draaien (geen uploads; QR-codes in het geheugen). Merkbestanden (logo's, favicons, downloads, video) zijn statisch en gedeeld; ze moeten in een map per merk. Middel, inhoud en geen data.
- `AppSetting` (`app_settings`) staat in de database van het merk en wordt dus vanzelf per merk zodra de sessie per merk is: drempels, fasemaxima, verwijderrechten, `FORUM_DEMO_SEEDED` enzovoort. Instellingen van het platform (welke merken, schakelaars per merk) horen in de centrale database. Klein.

### 3.8 Rate limits

- De tellers staan in de database van de app (`app/rate_limit_storage.py`, tabel `rate_limit_counters`, eigen engine; URI via `config.py:48`).
- Sleutels die tussen merken botsen: ongeveer 25 sleutels met het gebruikersnummer (`app/routes/issues.py`, `app/routes/forum.py`), terwijl nummers per database overlappen; `mail-global` (`app/utils.py:219`), één mailplafond voor alle merken samen; `uitnodiging-global` (`app/routes/social.py:88`).
- Het merk voor elke sleutel zetten, of de tellers per merk opslaan: middel.

## 4. Rollen en rechten

- **Het model** (`app/models.py`): `ROLES` `:10`, `is_admin` `:79`, `is_moderator` `:80`, en de methoden `is_senior_moderator`, `can_contribute`, `can_vote`, `can_moderate`, `can_manage_rules`, `set_role` (`:157-245`). Het logboek `role_changes` (`RoleChange`). Alles in de database van het merk: een beheerder is beheerder van dat ene merk.
- **Centrale logica**: `app/rights.py` (`change`, de regel "nooit de laatste beheerder"), `app/issues.py:606-811` (rechten op vraagstukken en voorstellen), `app/events.py:206-258`, `app/event_manage.py:22-41`, `app/conduct.py:31-35`, `app/notifications.py:213-223`, `app/sessions.py:47-49` (kortere sessie voor wie kan modereren). Werkt per merk zodra de sessie per merk is: klein per plek.
- **Routes**: er is geen decorator; ongeveer 30 routes controleren zelf met `abort(403)` (`app/routes/admin.py`, `forum.py`, `issues.py`, `events.py`, `auth.py:512`). Een gedeelde `admin_required` en `moderator_required` maakt een extra controle later makkelijk: middel.
- **Templates**: `_header.html:80, 83` (menu), `admin/dashboard.html`, `moderator/*.html`, `profile.html`. Per merk vanzelf. Klein.
- **Superbeheerder**: bestaat nog niet. `is_admin` staat in de gebruikerstabel van één merk. Een superbeheerder hoort in de centrale database, met een eigen login en een eigen sessie, en werkt via eigen pagina's, niet via de rechtencontroles van een merk. Groot.

## 5. Top 10 van de risico's

1. **Eén database achter alles.** `db`, `load_user`, de migraties bij de start, de threads en de CLI gaan allemaal uit van één database. Elke plek die het merk niet kent, schrijft of leest in de verkeerde database. Dit is het grootste werk en de grootste kans op een lek.
2. **Sessies en tokens tussen merken.** Eén `SECRET_KEY` en geen merk in sessie of token: een gekopieerd cookie of een link uit een mail van merk A werkt op merk B, met een gebruikersnummer dat daar iemand anders is.
3. **Geen lijst van domeinen.** Het domein komt uit `X-Forwarded-Host` en niets koppelt een domein aan een merk. Zonder een vaste lijst kan een verzoek met een ander domein het verkeerde merk krijgen, of links in mails naar een vreemd domein laten wijzen.
4. **Achtergrondthreads zonder merk.** Vertalingen, achtergrondcijfers en het kwaliteitsoordeel draaien na de commit in een nieuwe context die alleen de app kent. Ze moeten het merk meenemen, anders schrijven ze stil in de standaarddatabase.
5. **GU lekt naar Wikipolitics.** Ongeveer 330 msgids GU-inhoud, demo-inhoud bij elke start, de naam in mails, prompts, titels, logo's, favicons, het webmanifest, de video, de afzender en de toestemming bij Google. Eén vergeten plek breekt de neutraliteit.
6. **Geheugen van het proces.** `new_markers._SINCE` lekt nu al zodra er twee merken in één proces zijn; de tellers van de achterstandsrun ook.
7. **Rate limits.** Botsende sleutels (gebruikersnummers per database) en één mailplafond voor alle merken samen: een druk merk kan een ander merk blokkeren.
8. **Periodieke taak en start.** Eén `/intern/tik` en één start voor één database. Met meer merken duurt de tik langer (nu maximaal 120 seconden) en blokkeert één kapotte database de rest, als dat niet per merk wordt opgevangen. Met meer pools wordt ook het geheugen (512 MB) krap.
9. **Gevaarlijke CLI zonder keuze van het merk.** `reset-content` en `reset-for-test` werken op "de" database; met meer merken is de kans op het wissen van het verkeerde merk reëel.
10. **Superbeheerder en beheerder door elkaar.** Er is nu alleen `is_admin` per database. Wordt de superbeheerder een vlag in de gebruikerstabel van een merk, dan kan een fout in een rechtencontrole een beheerder van een merk macht geven over het platform.
