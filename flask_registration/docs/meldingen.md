# Meldingen: het belletje, gelezen per melding en de link in de e-mail

Besluit Gerhard, 5 december 2026 (bouwstap M1). De meldingen zelf (de soorten, de instellingen per soort en kanaal, de samenvatting) staan in de code (`app/notifications.py`, `app/digest.py`) en in `docs/design/notificaties.html`; dit document beschrijft hoe je ze ziet en wanneer ze gelezen zijn. Het ontwerp staat in `docs/design/meldingen.html`.

## Het belletje in de kop

- Voor ingelogde gebruikers, tussen de taalkeuze en de profielknop, ook op mobiel (dezelfde plek naast de profielknop): een link naar de pagina Meldingen met een belletje (raakvlak 40 bij 40 pixels, rond, grijs, bij hover een lichte achtergrond). Klassen `gu-header__bell` en `gu-header__badge`.
- Bij ongelezen meldingen een klein blauw rondje rechtsboven met het aantal; vanaf 10 "9+". Een ongelezen samenvatting telt als 1.
- Toegankelijke naam: "Meldingen", of "Meldingen, 3 nieuw" (ngettext); het getal zelf is aria-hidden. Op de pagina Meldingen heeft de link aria-current="page".
- Een klik opent de pagina; geen venster.
- Het aantal is één COUNT per verzoek (`notifications.unread_total`, bewaard op het request, zodat een pagina die eerst meldingen als gelezen markeert en de kop hetzelfde getal delen). Het aantal queries per pagina blijft gelijk (tests/test_proposal_queries.py).
- De balk "Je hebt %(num)d nieuwe melding(en)." en "Je hebt een nieuwe dagelijkse samenvatting." boven de pagina is weg.

## De pagina Meldingen (/meldingen)

- Een hoofdpagina: geen link terug, geen eyebrow, geen uitlegzin.
- Titel "Meldingen", rechts twee kleine witte knoppen: "Alles gelezen" (alleen als er iets ongelezen is; POST met CSRF, daarna terug op de pagina zonder melding) en "Instellingen" (/profiel/meldingen).
- Eén lijst in één kaart, nieuwste bovenaan (hoogstens 50): per melding één regel en rechts de tijd. Ongelezen: een blauwe stip vooraan, iets vettere tekst en voor schermlezers "Nieuw:". Gelezen: geen stip.
- De laatste samenvatting is één gewone regel ("Je dagelijkse samenvatting." of "Je wekelijkse samenvatting.") en opent de samenvattingen op een eigen pagina, /meldingen/samenvatting, met de link terug "‹ Meldingen". Die pagina openen leest de samenvatting.
- Geen meldingen: alleen "Nog geen meldingen."
- Het openen van de pagina markeert niets als gelezen.

## Wanneer een melding gelezen is

- Een regel in de lijst linkt via /meldingen/<id>/open: dat zet read_at voor die melding (alleen je eigen; anders 404) en stuurt door naar haar pagina. Werkt zonder JavaScript.
- Rechtstreeks een pagina openen leest de ongelezen meldingen die precies naar die pagina wijzen, met één kleine UPDATE, en alleen als het belletje iets ongelezens heeft:
  - het vraagstuk (/vraagstuk/<id>): de meldingen van de uurtik over dat vraagstuk (fase, sluiten, uitslag, eindstemming; event_key `issue:<id>:...`) en een nieuw vraagstuk in een event (`event:<event>:issue:<id>`);
  - een voorstel van een vraagstuk: "je voorstel staat op de stemlijst" (`issueproposal:<id>:...`);
  - een gesprek (/forum/<id>): de meldingen van de uurtik over het oude publieke voorstel (`proposal:...` met dat gesprek).
  Niet bij rechtstreeks openen: een reactie op je bijdrage, je feit, en de meldingen voor moderatoren; hun link wijst naar een plek binnen een pagina (een bijdrage, een feit) of naar de moderatorschermen. Die lees je via de lijst, de e-mail of "Alles gelezen".
- "Alles gelezen" leest alles, ook de samenvatting en de meldingen die alleen per e-mail kwamen.
- Het aantal in het belletje klopt daarna meteen (geen cache tussen verzoeken).

## De link in de e-mail

- De e-mail per melding houdt één korte regel over wat er gebeurde en een knop. De knop gaat niet meer direct naar het doel, maar naar /m/<token>: een code ondertekend met itsdangerous (eigen salt `notification-open`, geldig 30 dagen) met het nummer van de melding. Die zet de melding op gelezen, ook zonder dat je bent ingelogd, en stuurt door naar het doel; het doel vraagt daarna zoals altijd om in te loggen als dat nodig is.
- De samenvatting per e-mail heeft dezelfde soort knop ("Bekijken"), met het nummer van de samenvatting: die zet has_unread_digest uit (alleen als het de nieuwste samenvatting is) en opent /meldingen/samenvatting. De regels in de samenvatting zelf linken zoals voorheen rechtstreeks naar de voorstellen.
- Een verlopen of ongeldige code: gewoon naar de pagina Meldingen, zonder foutmelding.
- Geen pixel of andere manier om bij te houden of een e-mail geopend is; alleen een klik telt. Zo staat het ook in de privacyverklaring (alinea 4e, PRIVACY_UPDATED 5 december 2026).
