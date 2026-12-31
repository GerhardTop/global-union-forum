# Global Union Forum

Flask webapplicatie voor Global Union Forum — een politieke denktank die onderzoekt of het succes van de Europese Unie wereldwijd herhaald kan worden.

**Live:** https://global-union-forum-1.onrender.com
**Domein (in progress):** https://globalunionforum.org

Architectuur en beveiliging in gewone taal: [docs/architectuur-en-beveiliging.md](docs/architectuur-en-beveiliging.md)

## Tech stack

| Laag | Technologie |
|------|-------------|
| Backend | Python 3.11, Flask, Flask-SQLAlchemy, Flask-Login, Flask-Mail, Flask-Bcrypt, Flask-Limiter, Flask-Talisman |
| Database | PostgreSQL (productie via Render.com), MySQL (lokaal) |
| Auth | Formulier-login + Google OAuth via Authlib |
| Frontend | Jinja2 templates, GU Design System (eigen CSS) |
| AI | Claude API (Anthropic) voor forumvertalingen |
| Deployment | Render.com, deploy van `main` na groene checks op GitHub (GitHub Actions) |

## Features

- Registratie met e-mailverificatie
- Login met wachtwoord of Google OAuth
- LinkedIn-profiel verplicht voor forumdeelname
- Forum met threaded replies, likes, moderatie en sluiten/heropenen
- Automatische vertaling van forumberichten via Claude API (NL ↔ EN)
- Admin dashboard (gebruikersbeheer, rolbeheer)
- Moderatordashboard
- Meertalig: Nederlands en Engels
- Sessies: uitloggen na 24 uur zonder activiteit (moderatoren en beheerders na 2 uur), en altijd na 7 dagen

## Lokaal opstarten

### 1. Repository klonen

```bash
git clone https://github.com/GerhardTop/global-union-forum.git
cd global-union-forum/flask_registration
```

### 2. Virtuele omgeving

Gebruik de Python-versie uit `.python-version` (3.11.18, dezelfde als op Render en GitHub). De Python-versie wijzigen gaat via `.python-version` (in de root en in `flask_registration/`) plus de twee workflows, nooit via een variabele in Render.

```bash
python3.11 -m venv .venv
source .venv/bin/activate        # macOS / Linux
.venv\Scripts\activate           # Windows
pip install pip-tools
pip-sync requirements-dev.txt    # de app plus de testtools, precies de vaste versies
```

Voor de browsertests: `npm ci` in `tests/browser/` (Playwright staat vast in `package.json`) en `node_modules/.bin/playwright install chromium`.

### Pakketten toevoegen of bijwerken

Elk pakket, ook de indirecte, staat met versie en hash in `requirements.txt` (Render installeert dit bestand) en `requirements-dev.txt`. Pas nooit die bestanden met de hand aan, maar:

1. pas `requirements.in` (of voor testtools `requirements-dev.in`) aan;
2. `pip-compile --generate-hashes --allow-unsafe --strip-extras requirements.in` en hetzelfde voor `requirements-dev.in`;
3. `pip-sync requirements-dev.txt`;
4. commit de .in- en .txt-bestanden samen en push via `scripts/check_and_push.sh`.

### 3. MySQL database aanmaken

```sql
CREATE DATABASE flask_registration CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
```

### 4. .env instellen

Maak een `.env` bestand in de `flask_registration/` map:

```
SECRET_KEY=verander-dit-naar-een-veilige-sleutel

# Lokale MySQL database
DB_HOST=localhost
DB_PORT=3306
DB_NAME=flask_registration
DB_USER=root
DB_PASSWORD=jouw_wachtwoord

# E-mail (Gmail voorbeeld)
MAIL_SERVER=smtp.gmail.com
MAIL_PORT=587
MAIL_USE_TLS=true
MAIL_USERNAME=jouw@gmail.com
MAIL_PASSWORD=jouw_app_wachtwoord

# Google OAuth
GOOGLE_CLIENT_ID=...
GOOGLE_CLIENT_SECRET=...

# Claude API (optioneel — voor forumvertaling)
ANTHROPIC_API_KEY=...
```

### 5. Starten

```bash
python run.py
```

De app is bereikbaar op http://localhost:5000. Tabellen en demo-content worden automatisch aangemaakt bij de eerste start.

## Deployment (Render.com)

De app draait op Render.com en wordt automatisch gedeployed bij een push naar de `main` branch op GitHub (`GerhardTop/global-union-forum`).

De service is met de hand aangemaakt, niet als Blueprint: Render leest `render.yaml` niet (het bestand is alleen naslag voor de bouw- en startopdracht). Bouwopdracht, startopdracht en omgevingsvariabelen staan in het Render-dashboard; de Python-versie komt uit `.python-version` in de root.

Bij elke push naar `main` (en bij een pull request, elke maandag en met de hand) draait de workflow `.github/workflows/tests.yml` de volledige testsuite op GitHub, met de browsertests (Playwright met Chromium). Render deployt een versie pas als de checks van die commit groen zijn (in Render: Auto-Deploy "After CI Checks Pass"). Verandert `requirements.txt`, dan draait ook `.github/workflows/pip-audit.yml`. Pushen gaat altijd via `scripts/check_and_push.sh`, dat dezelfde suite eerst op de Mac draait.

Vereiste environment variabelen in Render dashboard:

| Variabele | Omschrijving |
|-----------|--------------|
| `SECRET_KEY` | Flask sessie/CSRF-sleutel |
| `DATABASE_URL` | Automatisch ingevuld door Render PostgreSQL add-on |
| `MAIL_SERVER` | SMTP server (bijv. `smtp.gmail.com`) |
| `MAIL_PORT` | SMTP poort (bijv. `587`) |
| `MAIL_USE_TLS` | `true` |
| `MAIL_USERNAME` | Afzenderadres |
| `MAIL_PASSWORD` | App-wachtwoord of SMTP token |
| `GOOGLE_CLIENT_ID` | Google OAuth client ID |
| `GOOGLE_CLIENT_SECRET` | Google OAuth client secret |
| `ANTHROPIC_API_KEY` | Claude API key voor forumvertaling |
| `ORIGIN_VERIFY_SECRET` | Geheime waarde die Cloudflare meestuurt in de header `X-GU-Origin-Verify` (zie hieronder) |
| `TICK_SECRET` | Geheim voor de periodieke taak `POST /intern/tik` (zie hieronder) |
| `ERROR_MAIL_TO` | Adres voor de foutmail (een fout op de site of in een achtergrondtaak, hoogstens één mail per soort fout per kwartier). Leeg: geen mail, alleen een logregel |
| `AI_MONTHLY_TOKEN_LIMIT` | Optioneel: maandlimiet in tokens voor de AI (pagina `/admin/ai-gebruik`). Daarboven wachten de achtergrondcijfers en het gebied; vertalen, kwaliteitsoordeel en de toets aan de gedragsregels gaan door. Leeg: geen limiet |
| `HOST_CHECK` | Optioneel, standaard aan. `0` zet de controle van domeinen uit (noodrem, zie Domeinen hieronder) |
| `MIGRATE_AT_START` | Optioneel, standaard aan: de start werkt de database bij. `0`: de start controleert alleen of het schema klopt (een merk waarbij het niet klopt geeft 503; bij Global Union Forum stopt de start); het bijwerken doet dan `flask --app run migreren --alle` vóór de uitrol (zie Migraties hieronder) |
| `MULTITENANT` | Optioneel, standaard uit. `1` laat één installatie meer merken bedienen (docs/multitenant-plan.md); uit is het merk altijd Global Union Forum |

### Periodieke taak: voorstellen en dagelijkse samenvatting

Elk uur roept de GitHub Actions-workflow `.github/workflows/tik.yml` het beschermde endpoint `POST /intern/tik` aan. Dat schuift publieke voorstellen door naar hun volgende fase en verstuurt de dagelijkse samenvatting (hoogstens één per kalenderdag per gebruiker, in het forum en per e-mail). Het endpoint werkt alleen met het juiste geheim in de header `Authorization: Bearer <geheim>`; zonder `TICK_SECRET` staat het uit (403). Sinds stap 4 vraagt de workflow eerst welke merken aan staan (`GET /intern/merken`, met hetzelfde geheim) en roept hij de tik per merk aan (`POST /intern/tik?merk=<slug>`); een fout bij het ene merk houdt het andere niet tegen. Met `MULTITENANT` uit is dat alleen gu.

De tik controleert ook of de AI antwoordt (één aanroep van één token per merk, `ai_usage.check`). Is het tegoed bij Anthropic op of werkt de sleutel niet, dan doet de tik al het werk dat zonder AI kan en antwoordt hij daarna 503: de run op GitHub wordt rood en GitHub mailt de eigenaar. Een tijdelijke storing geeft geen rode run. Oordelen die de AI miste, haalt de tik in (`app/judge_queue.py`): hoogstens 20 per merk per keer, ook in besloten events; `judgements_waiting` in het antwoord is wat nog wacht.

Instellen:

1. Kies een lange willekeurige waarde.
2. Render: zet die als omgevingsvariabele `TICK_SECRET`.
3. GitHub: zet dezelfde waarde als repository-secret `TICK_SECRET` (Settings > Secrets and variables > Actions).
4. Staat het endpoint niet op `https://globalunionforum.org/intern/tik`, zet dan in GitHub de repository-variabele `TICK_URL`.

Met de hand kan het ook: `flask --app run voorstellen-tick` (alleen de faseovergangen), of de workflow starten via "Run workflow".

### Beheerrechten

Niemand krijgt vanzelf rechten, ook niet bij een herstart. Een beheerder geeft ze op de beheerpagina, of op de server (Render: Shell) met:

```
flask --app run rechten beheerder iemand@example.org
flask --app run rechten moderator iemand@example.org
flask --app run rechten intrekken iemand@example.org
flask --app run rechten logboek
```

Elk commando toont de rechten nu en straks, vraagt om bevestiging (`--yes` slaat dat over) en toont de rechten erna. De laatste beheerder kan de rechten niet verliezen. Elke wijziging, ook via de beheerpagina, staat in de tabel `role_changes` (wie, welk account, oude en nieuwe rol, wanneer, via welke weg); `rechten logboek` toont de laatste 30.

### Maandcijfers

De pagina Cijfers (`/admin/cijfers`, alleen voor beheerders) toont per maand bereik, activiteit, kwaliteit en kosten; alle definities staan in `app/metrics.py`. De periodieke taak legt een maand vast bij de eerste run in de maand erna; de lopende maand wordt steeds opnieuw berekend. Eenmalig na de eerste uitrol, op de server (Render: Shell), de maanden sinds de start met terugwerkende kracht vullen:

```
flask --app run maandcijfers-vullen
```

Het commando voegt alleen toe wat ontbreekt en mag opnieuw draaien. Paginaweergaven zijn niet af te leiden en blijven voor die maanden leeg.

### Domeinen

De app kent zijn eigen domeinen (`app/tenants.py`): het hoofddomein `globalunionforum.org`, en `www.globalunionforum.org`, het adres op onrender.com en `RENDER_EXTERNAL_HOSTNAME`, die doorsturen naar het hoofddomein (308, met pad en query; `/health` en `/intern/tik` werken daar zonder doorsturen). Een onbekend domein krijgt een kale 404; `/health` antwoordt op elk domein (op een onbekend domein alleen dat de app draait, zonder database). Lokaal werken ook `localhost` en `127.0.0.1`. Links in mails gebruiken in productie altijd het hoofddomein. `HOST_CHECK=0` in Render zet de controle en het doorsturen uit, bijvoorbeeld als een nieuw domein nog niet in de lijst staat; de links in mails blijven dan op het hoofddomein.

### Migraties

`flask --app run migreren --alle` werkt de database van elk merk bij (tabellen, kolommen, het overzetten van oude gegevens, de demo-inhoud bij merken die die hebben, de tabel van de rate limit); `--tenant <slug>` doet één merk. Het commando mag vaker en tegelijk draaien (op PostgreSQL wacht het op een slot per merk, hoogstens een minuut: daarna stopt het met een duidelijke fout en mag je het opnieuw draaien; het slot komt ook vrij als de uitrol wordt afgebroken) en eindigt met een foutcode als een merk mislukt.

In Render staat het als Pre-Deploy Command, zodat elke uitrol eerst migreert en bij een fout niet live gaat. Volgorde bij het invoeren: eerst het Pre-Deploy Command `cd flask_registration && flask --app run migreren --alle` zetten, één uitrol laten slagen, en pas daarna `MIGRATE_AT_START=0`. Zolang `MIGRATE_AT_START` aan staat (standaard), migreert ook de start zelf, zoals vroeger.

### Meer merken (multi-tenant)

Eén installatie kan meer merken bedienen, elk met eigen domeinen, een eigen database en een eigen geheim (`app/tenants.py`, docs/multitenant-plan.md). Zolang `MULTITENANT` uit staat, is het merk altijd Global Union Forum (`gu`), met `DATABASE_URL` en `SECRET_KEY`. Met `MULTITENANT=1` leest een ander merk zijn database en geheim uit de omgevingsvariabelen die het merk noemt; de app start niet als een merk geen geheim heeft of twee merken hetzelfde.

Elk merk heeft zijn instellingen in het register (`app/tenants.py`), zijn eigen pagina's in `app/templates/brands/<slug>/` en zijn bestanden in `app/static/brands/<slug>/`; wat ontbreekt, komt uit de gedeelde, neutrale pagina's en uit `app/static/brands/default/`. Hoe je een merk toevoegt, staat in CLAUDE.md.

Elk commando werkt op één merk: zet `--tenant <slug>` achter het commando (standaard `gu`), bijvoorbeeld `flask --app run maandcijfers-vullen --tenant gu`. `reset-content` en `reset-for-test` eisen `--tenant` en vragen vóór het verwijderen om de slug opnieuw te typen. `flask --app run tenants list` toont de merken, hun domeinen en of een database en een geheim zijn ingesteld (nooit hun waarden).

### Merken dat de site plat ligt

`GET /health` geeft 200 (`{"status": "ok"}`) als de app draait en de database antwoordt, anders 503. `GET /health/all` doet dat op het hoofddomein voor elk merk dat aan staat (503 als er een niet antwoordt). De workflow `.github/workflows/uptime.yml` roept `/health/all` elke 15 minuten aan (en met de hand), en daarna `/health` op het domein van elk ander merk dat aan staat, met een paar nieuwe pogingen; faalt hij, dan wordt de run rood en mailt GitHub de eigenaar. Een ander adres: de repository-variabele `HEALTH_URL`. De workflow draait niet bij een push, zodat Render er nooit op wacht.

### Echt client-IP achter Cloudflare

De rate limiter telt per bezoekers-IP via `real_client_ip()` in `app/utils.py`. Dat IP komt uit de Cloudflare-header `CF-Connecting-IP`, maar alleen als het verzoek bewijsbaar via Cloudflare kwam:

1. Cloudflare: Rules > Transform Rules > Modify Request Header, zet op alle verzoeken de header `X-GU-Origin-Verify` op een lange willekeurige waarde.
2. Render: zet dezelfde waarde als `ORIGIN_VERIFY_SECRET`.

Een verzoek zonder de juiste header (bijvoorbeeld rechtstreeks op het `onrender.com`-adres) telt dan op het ruwe verbindingsadres, zodat een vervalste `CF-Connecting-IP` niets oplevert. Zolang `ORIGIN_VERIFY_SECRET` leeg is, wordt `CF-Connecting-IP` zonder controle gebruikt. `X-Forwarded-For` wordt nooit vertrouwd.

## Projectstructuur

```
flask_registration/
├── app/
│   ├── __init__.py        # App factory, extensies, migraties, seeding
│   ├── models.py          # User, Thread, Post, PostLike
│   ├── forms.py           # WTForms
│   ├── routes.py          # Alle routes en businesslogica
│   ├── translations.py    # NL/EN vertalingen
│   ├── utils.py           # Linkify filter
│   ├── templates/         # Jinja2 templates
│   └── static/            # CSS, afbeeldingen, uploads
├── config.py              # Configuratie via omgevingsvariabelen
├── run.py                 # Entrypoint
├── requirements.txt
├── Procfile               # gunicorn run:app
└── .gitignore
```
