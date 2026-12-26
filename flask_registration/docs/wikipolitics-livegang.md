# Wikipolitics live zetten

Dit is de lijst voor Gerhard om Wikipolitics (wikipolitics.nl) aan te zetten, naast Global Union Forum, in dezelfde service bij Render. De code is klaar (stap 4).

Werk de stappen in deze volgorde af. Na elke stap staat wat je moet zien en hoe je teruggaat. globalunionforum.org blijft bij elke stap gewoon werken.

Zolang stap 9 niet gedaan is, staat Wikipolitics uit:

- wikipolitics.nl geeft een kale pagina "Not Found";
- de code doet niets met de nieuwe instellingen.

De stappen 1 tot en met 8 kun je dus rustig over een paar dagen verdelen.

Zet nooit een geheim, wachtwoord of databaseadres in een chat, mail, document of commit. Je plakt ze alleen in Render.

## 1. Een database bij Neon

1. Maak in Neon een nieuw project, met de naam `wikipolitics` en de regio **Frankfurt** (AWS Europe Central, `eu-central-1`). De privacyverklaring zegt dat de gegevens in Frankfurt staan.
2. Kies dezelfde PostgreSQL-versie als het project van Global Union Forum.
3. Kopieer het verbindingsadres (Connection string). Neem dezelfde soort als het adres in `DATABASE_URL` van Global Union Forum: met of zonder `-pooler`, en met `sslmode=require`.

**Wat je ziet:** een leeg project met één database. Er hoeven geen tabellen in; die maakt de app zelf in stap 9.

**Terug:** verwijder het project in Neon. Dat raakt Global Union Forum niet.

## 2. Een eigen geheim

Wikipolitics krijgt een eigen geheim. Gebruik nooit dat van Global Union Forum: dan start de site niet, ook globalunionforum.org niet.

1. Open de Terminal op je Mac.
2. Typ: `python3 -c "import secrets; print(secrets.token_urlsafe(48))"`
3. Je krijgt een regel van 64 willekeurige tekens. Dat is het geheim.
4. Bewaar het nergens anders dan in Render (stap 3).

**Wat je ziet:** een regel met letters, cijfers, `-` en `_`. Draai je het commando opnieuw, dan krijg je een andere regel. Elke regel is goed, zolang je er één kiest.

**Terug:** niet nodig.

## 3. De database en het geheim in Render

1. Open in Render de service en ga naar Environment.
2. Voeg toe:
   - `DATABASE_URL_WP`: het verbindingsadres uit stap 1;
   - `SECRET_KEY_WP`: het geheim uit stap 2.
3. Laat `MULTITENANT` nog uit: de variabele staat er niet, of staat op `0`.
4. Kies "Save and deploy" (of "Save, rebuild, and deploy").

**Wat je ziet:**

- de uitrol slaagt;
- globalunionforum.org werkt als altijd;
- https://globalunionforum.org/health/all noemt alleen gu: `"brands":[{"domain":"globalunionforum.org","slug":"gu","status":"ok"}]`.

De app leest de twee nieuwe variabelen pas in stap 9.

**Terug:** verwijder de twee variabelen en sla op.

## 4. Het domein bij Render

1. Ga in Render bij de service naar Settings, Custom Domains.
2. Voeg toe:
   - `wikipolitics.nl`;
   - `www.wikipolitics.nl`.
3. Render toont per domein welk DNS-record het verwacht: voor `wikipolitics.nl` een A-record of een CNAME, voor `www` een CNAME naar het adres van de service op `onrender.com`. Noteer die records.

**Wat je ziet:** de twee domeinen staan erbij, nog met de status "Verification pending" of iets vergelijkbaars. Dat klopt tot stap 6.

**Terug:** verwijder de domeinen bij Render.

## 5. wikipolitics.nl naar Cloudflare

globalunionforum.org loopt via Cloudflare. De app gaat ervan uit dat elk verzoek via Cloudflare komt: alleen dan kent hij het echte IP-adres van de bezoeker.

Cloudflare zet op elk verzoek een kenmerk: de kop `X-GU-Origin-Verify`, met dezelfde geheime waarde als `ORIGIN_VERIFY_SECRET` in Render. Zonder dat kenmerk ziet de app voor elke bezoeker hetzelfde adres. Dan gelden de limieten (bijvoorbeeld voor inlogpogingen) voor alle testers samen, en kunnen ze elkaar blokkeren.

Daarom gaat wikipolitics.nl ook naar Cloudflare. Het domein blijft geregistreerd bij TransIP; alleen de DNS verhuist naar Cloudflare. Dat kost niets: het gratis plan is genoeg.

1. Kijk eerst bij TransIP welke DNS-records wikipolitics.nl nu heeft. Let vooral op de mail:
   - `MX`;
   - de `TXT` met `v=spf1`;
   - eventuele `CNAME`'s voor `autodiscover` of webmail.

   info@wikipolitics.nl moet na de verhuizing blijven werken. Maak een schermafdruk van de lijst.
2. Voeg wikipolitics.nl in Cloudflare toe als nieuwe site (Add a site), met het plan Free.
3. Cloudflare leest de bestaande records in. Vergelijk die met je schermafdruk en vul aan wat ontbreekt. De mailrecords blijven "DNS only" (grijze wolk).
4. Zet de twee records uit stap 4 erin, eerst op **DNS only** (grijze wolk). Bij `wikipolitics.nl` mag Cloudflare een CNAME op het hoofddomein zetten; dat heet CNAME flattening.
5. Cloudflare toont twee nameservers. Zet die bij TransIP in plaats van de huidige nameservers. Doe dat bij het domein, onder Nameservers, en kies daar "andere nameservers".
6. Neem in Cloudflare voor deze site dezelfde instellingen over als bij globalunionforum.org:
   - SSL/TLS op **Full (strict)**;
   - Always Use HTTPS aan;
   - de regel onder Rules, Transform Rules, Modify Request Header. Die zet de kop `X-GU-Origin-Verify` op dezelfde waarde als bij globalunionforum.org. Een regel geldt per site, dus maak hem hier opnieuw.

**Wat je ziet:**

- na een paar uur (soms tot een dag) zegt Cloudflare dat de site actief is;
- een mail van buiten naar info@wikipolitics.nl komt nog steeds aan. Stuur er zelf een om het te testen.

**Terug:** zet bij TransIP de oude nameservers van TransIP terug. Na een paar uur geldt de oude DNS weer.

## 6. Het certificaat en de proxy

1. Wacht tot Render bij beide domeinen "Certificate issued" (of "Verified") toont. Klik zo nodig op Verify.
2. Zet in Cloudflare beide records van stap 4 op **Proxied** (oranje wolk).

**Wat je ziet:**

- https://wikipolitics.nl geeft een kale pagina "Not Found" met een geldig slotje;
- https://wikipolitics.nl/health zegt `{"status":"ok"}`;
- in de headers van het antwoord staat `server: cloudflare` (in de browser: Ontwikkelaarstools, Netwerk).

Dat is goed: Wikipolitics staat nog uit.

**Terug:** zet de records terug op DNS only.

## 7. Mail via Resend

1. Voeg in Resend het domein `wikipolitics.nl` toe (Domains, Add domain), in dezelfde regio als globalunionforum.org.
2. Resend toont een paar DNS-records. Meestal zijn dat:
   - een `TXT` voor `resend._domainkey`;
   - een `MX` en een `TXT` voor `send`.
3. Zet ze precies zo in Cloudflare, allemaal **DNS only** (grijze wolk).
4. Raak het `MX`-record van info@wikipolitics.nl zelf niet aan: dat van Resend staat op `send`, niet op het hoofddomein.
5. Klik in Resend op Verify.

Dezelfde sleutel (`RESEND_API_KEY`) werkt voor beide domeinen; je zet niets nieuws in Render.

**Wat je ziet:** in Resend staat wikipolitics.nl op "Verified". Dat kan een paar minuten tot een paar uur duren.

**Terug:** verwijder het domein in Resend en de records in Cloudflare.

## 8. Even controleren voor je aanzet

- [ ] Neon: het project `wikipolitics` in Frankfurt.
- [ ] Render: `DATABASE_URL_WP` en `SECRET_KEY_WP` staan erin. Ze zijn anders dan `DATABASE_URL` en `SECRET_KEY`.
- [ ] https://wikipolitics.nl/health zegt `{"status":"ok"}`.
- [ ] Resend: wikipolitics.nl is Verified.
- [ ] info@wikipolitics.nl ontvangt mail.
- [ ] Render, Settings: het Pre-Deploy Command is `cd flask_registration && flask --app run migreren --alle` (staat er sinds stap 2).
- [ ] Render, Settings: de Health Check Path is `/livez`, niet `/health`. `/livez` gebruikt de database niet, zodat die bij Neon tussendoor kan slapen.

## 9. Wikipolitics aanzetten

1. Zet in Render bij Environment `MULTITENANT` op `1`.
2. Kies "Save and deploy".

Het Pre-Deploy Command (`flask --app run migreren --alle`) doet dan bij de uitrol ook Wikipolitics:

- het maakt de tabellen in de nieuwe database;
- het zet er eenmalig de zes voorbeeldvraagstukken in, met de acht voorbeeldaccounts.

Een tweede uitrol doet dat niet opnieuw. Een voorbeeldvraagstuk dat een moderator verwijdert, komt niet terug.

**Wat je ziet:**

- de uitrol slaagt;
- globalunionforum.org werkt als altijd;
- https://globalunionforum.org/health/all noemt twee merken, allebei `"status":"ok"`;
- https://wikipolitics.nl toont de homepage van Wikipolitics;
- https://wikipolitics.nl/gesprekken (Vraagstukken in het menu) toont zes vraagstukken met "(demo)" achter de titel;
- https://wikipolitics.nl/robots.txt weigert alles (`Disallow: /`): zoekmachines nemen de site nog niet op, want hij staat op "voorbereiding".

**Als de uitrol mislukt** of globalunionforum.org niet meer werkt:

1. Zet `MULTITENANT` terug op `0` (of verwijder de variabele) en kies "Save and deploy".
2. Alles is dan weer zoals na stap 8.
3. De database van Wikipolitics blijft bewaard; een volgende keer gaat de app verder waar hij was.
4. Staat er in het log van Render een regel over "the same secret" of "the same database": dan is in stap 3 een waarde van Global Union Forum overgenomen. Maak een nieuw geheim of kies het adres uit stap 1.

**Als alleen wikipolitics.nl een foutpagina (503) geeft:** dan kon de app de database of het geheim van Wikipolitics niet lezen. globalunionforum.org werkt dan gewoon door. Je krijgt een foutmail met het merk in het onderwerp. Controleer `DATABASE_URL_WP` en `SECRET_KEY_WP`.

**Terug:** zet `MULTITENANT` op `0` en sla op. wikipolitics.nl wordt weer een kale pagina "Not Found".

## 10. De eerste tests

1. Maak op https://wikipolitics.nl een account met je eigen e-mailadres.
2. Je krijgt de bevestigingsmail van "Wikipolitics <noreply@wikipolitics.nl>". Bevestig je account.
3. Kijk of je kunt inloggen en een reactie kunt plaatsen bij een voorbeeldvraagstuk.

**Wat je ziet:** de mail komt binnen, met het logo en de naam van Wikipolitics, niet die van Global Union Forum.

**Terug:** niet nodig. Je account kun je later verwijderen via je profiel.

## 11. Jezelf beheerder maken

1. Open in Render de Shell van de service.
2. Typ:

   ```
   cd flask_registration
   flask --app run rechten beheerder <jouw e-mailadres> --tenant wp
   ```

3. Het commando toont het account en vraagt "Doorgaan?". Typ `y`.

Het geldt alleen voor Wikipolitics; je rechten op globalunionforum.org veranderen niet.

**Wat je ziet:** na opnieuw inloggen op wikipolitics.nl staan Moderator en Admin in je menu. Moderators wijs je daarna aan op de pagina Admin.

**Terug:** `flask --app run rechten intrekken <jouw e-mailadres> --tenant wp`. Dat lukt alleen als er nog een andere beheerder is.

## 12. Testers uitnodigen

Wikipolitics blijft op "voorbereiding": niet in zoekmachines, wel open voor iedereen met de link.

Stemrecht krijgt een tester, net als bij Global Union Forum, na drie keurmerken voor goede bijdragen. Wil je dat testers meteen in een stemfase kunnen stemmen (het voorbeeldvraagstuk over de Wadden staat in de stemfase), geef ze op de pagina Admin de rol Stemmer.

Kosten van de AI: Wikipolitics heeft een eigen maandlimiet van 3 miljoen tokens. Dat is ruim genoeg voor ongeveer 20 testers; volgens de prijslijst is het hooguit enkele tientallen dollars per maand. Op /admin/ai-gebruik zie je het gebruik per maand.

Boven de limiet stopt alleen wat kan wachten:

- de achtergrondcijfers;
- het bepalen van het gebied van een vraagstuk.

Vertalen, de kwaliteitsbeoordeling en de controle op de spelregels gaan door: zonder die drie werkt de site niet goed.

Wil je een andere limiet, dan past de code die aan (`AI_MONTHLY_TOKEN_LIMIT` bij Wikipolitics in `app/tenants.py`).

**Wat je ziet:** op https://wikipolitics.nl/admin/ai-gebruik het gebruik van deze maand, apart van dat van Global Union Forum.

**Terug:** niet nodig.

## Later, als de test klaar is

Wikipolitics echt openbaar maken (in zoekmachines) gaat in de code: de status van het merk wordt dan `live`. Daarvoor hoef je in Render niets te veranderen.
