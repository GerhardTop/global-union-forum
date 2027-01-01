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

## De instellingen (/profiel/meldingen)

- Bovenaan altijd de link terug "‹ Meldingen", want daar staat de knop Instellingen (B1, B3).
- Na opslaan (R1) kom je terug waar je vandaan kwam: een veilige `next` (verborgen veld) of de referrer binnen de site, anders de pagina Meldingen. Nooit naar een andere site (`safe_next`).

## De namen van de fasen (stap 1o4)

- Een melding, de e-mail per melding en de samenvatting noemen een fase met de naam van de fasebalk, tussen aanhalingstekens (T11): "Voorstellen maken", "Voorstellen aanpassen", "Stemmen", "Samenvattend voorstel", "Vervolg" (`issue_lifecycle.PHASE_LABELS`, één bron voor de fasebalk, de moderatorschermen en de meldingen). Een oud publiek voorstel in het forum gebruikt de namen van zijn eigen fasebalk ("Feiten en discussie", "Voorstel bijstellen", "Stemmen", "Vervolg").
- In de samenvatting is een nieuwe fase één regel: "De fase ‘<naam>’ is begonnen" (bij Stemmen met "tot <datum>").
- Opgeslagen meldingen bevatten codes, geen tekst: ze tonen vanzelf de nieuwe namen.

- Met FINAL_VOTE_PHASE heet de fase Stemmen overal "Stemmen voorstellen" en is er de fase "Eindstemming" (opdracht Gerhard, 1 januari 2027).

## Wanneer een melding gelezen is

- Een regel in de lijst linkt via /meldingen/<id>/open: dat zet read_at voor die melding (alleen je eigen; anders 404) en stuurt door naar haar pagina. Werkt zonder JavaScript.
- Rechtstreeks een pagina openen leest de ongelezen meldingen die precies naar die pagina wijzen, met één kleine UPDATE, en alleen als het belletje iets ongelezens heeft:
  - het vraagstuk (/vraagstuk/<id>): de meldingen van de uurtik over dat vraagstuk (fase, sluiten, uitslag, eindstemming; event_key `issue:<id>:...`) en een nieuw vraagstuk in een event (`event:<event>:issue:<id>`);
  - een voorstel van een vraagstuk: "je voorstel staat op de stemlijst" en "het voorstel ... is aangepast" (`issueproposal:<id>:...`);
  - een gesprek (/forum/<id>): de meldingen van de uurtik over het oude publieke voorstel (`proposal:...` met dat gesprek).
  Niet bij rechtstreeks openen: een reactie op je bijdrage, je feit, en de meldingen voor moderatoren; hun link wijst naar een plek binnen een pagina (een bijdrage, een feit) of naar de moderatorschermen. Die lees je via de lijst, de e-mail of "Alles gelezen".
- "Alles gelezen" leest alles, ook de samenvatting en de meldingen die alleen per e-mail kwamen.
- Het aantal in het belletje klopt daarna meteen (geen cache tussen verzoeken).

## Een nieuwe versie van een voorstel (soort "versie")

Besluit Gerhard, 30 december 2026 (bouwopdracht dialoog bij voorstellen, stap 2), achter de schakelaar PROPOSAL_DIALOGUE. Uit: de soort staat niet in de instellingen en er gaat niets uit.

- Na het aanpassen van een voorstel (proposal_revise) een melding aan wie op het voorstel reageerde (ook met een antwoord in zijn discussie) of het steunt. Niet aan wie het aanpaste, en bij een verborgen voorstel alleen aan wie het nog mag zien (wie het mag verbergen).
- Tekst: "Het voorstel ‘...’ is aangepast." (de stelling in de taal van de lezer). De link gaat naar het voorstel; dat openen leest de melding (mark_read_for_proposal).
- Instelling (sectie deelname): "Een voorstel waarop je reageerde of dat je steunt, is aangepast", standaard in de app aan en per e-mail uit.
- Bundelen: per voorstel hoogstens één ongelezen melding per persoon. Een volgende versie geeft de ongelezen melding de nieuwe tijd (en het nieuwe nummer); na het lezen maakt een volgende versie weer een nieuwe.
- De e-mail, voor wie die aanzet: hoogstens één per voorstel per dag (24 uur), ook als de melding in de app uit staat.
- event_key `issueproposal:<id>:version:<n>`; de melding "genoeg steun" houdt `issueproposal:<id>:threshold`.
- In de samenvatting: één regel per vraagstuk, "Aangepast: ‘A’, ‘B’ en ‘C’", bij meer dan drie "‘A’, ‘B’, ‘C’ en nog 2" (type `voorstel_aangepast` in issue_lifecycle.changes). Elk voorstel één keer, ook bij meer versies; een verborgen voorstel wordt niet genoemd. Het telt als belangrijke verandering: alleen hierom kan de samenvatting uitgaan, hoogstens zo vaak als iemand koos.

## Een reactie op je voorstel (soort "reactie")

Opdracht Gerhard, 1 januari 2027, achter de schakelaar PROPOSAL_DIALOGUE.

- Een reactie op het eerste niveau bij een voorstel geeft een melding aan wie het voorstel maakte: "Er is op je voorstel ‘...’ gereageerd.", met de link naar die reactie. Niet voor je eigen reactie, en bij een verborgen voorstel alleen als de maker het nog mag zien. Een antwoord op een reactie gaat, zoals altijd, naar wie het antwoord krijgt.
- De bestaande instelling, met het label "Reactie op je bijdrage of voorstel" (schakelaar uit: "Reactie op je bijdrage").
- Bundelen zoals bij een nieuwe versie: per voorstel hoogstens één ongelezen melding (een volgende reactie geeft die de nieuwe tijd en link) en hoogstens één e-mail per 24 uur. Het voorstel openen leest de melding. event_key `issueproposal:<id>:reaction:<bijdrage>`.

## Het samenvattende voorstel en de eindstemming (1 januari 2027)

Alleen bij een vraagstuk met de fase Eindstemming (FINAL_VOTE_PHASE, docs/vraagstuk-ontwerp.md). Andere vraagstukken houden de meldingen van eerder.

- Geplaatst: de volgers, niet de maker, krijgen "Het samenvattende voorstel bij ‘...’ staat open voor reacties." (soort `gevolgd`), met de link naar het voorstel; dat openen leest de melding. event_key `issueproposal:<id>:ultiem_placed`. In de samenvatting één regel (type `ultiem_gedaan`).
- Aangepast: dezelfde melding en dezelfde regel als bij een ander voorstel (soort `versie`).
- "De eindstemming over ‘...’ is begonnen." gaat uit als de fase begint, niet bij het plaatsen. Wie over dezelfde overgang al een andere melding krijgt (de initiatiefnemer over de eigen fase, een deelnemer van het event over de fase van het event), krijgt deze niet.
- De uitslag komt één keer, bij het sluiten van de eindstemming, ook bij een event. Een vraagstuk dat de eindstemming oversloeg, krijgt geen uitslag van een eindstemming.

## De AI verborg een bijdrage als spam (31 december 2026)

- Verbergt de AI een bijdrage als spam of misbruik, dan krijgen alle moderatoren de melding "De AI heeft een bijdrage als spam verborgen." (soort `hidden`, onder Moderatie; standaard in de app aan en per e-mail uit). Niet de schrijver, ook niet als die zelf moderator is, en niet de organisator van een besloten event.
- De link gaat naar de rij in /moderator, tab "Door de AI". Achter "Beoordelen" staat de volledige tekst.
- Een kopie van de tekst (tabel `spam_copies`) blijft 90 dagen vanaf het verbergen, ook als de schrijver de bijdrage verwijdert; alleen moderatoren zien hem. Terugplaatsen of verplaatsen verwijdert de kopie meteen, de uurtik na 90 dagen (`app/conduct.py`).

## De link in de e-mail

- De e-mail per melding houdt één korte regel over wat er gebeurde en een knop. De knop gaat niet meer direct naar het doel, maar naar /m/<token>: een code ondertekend met itsdangerous (eigen salt `notification-open`, geldig 30 dagen) met het nummer van de melding. Die zet de melding op gelezen, ook zonder dat je bent ingelogd, en stuurt door naar het doel; het doel vraagt daarna zoals altijd om in te loggen als dat nodig is.
- De samenvatting per e-mail heeft dezelfde soort knop ("Bekijken"), met het nummer van de samenvatting: die zet has_unread_digest uit (alleen als het de nieuwste samenvatting is) en opent /meldingen/samenvatting. De regels in de samenvatting zelf linken zoals voorheen rechtstreeks naar de voorstellen.
- Een verlopen of ongeldige code: gewoon naar de pagina Meldingen, zonder foutmelding.
- Geen pixel of andere manier om bij te houden of een e-mail geopend is; alleen een klik telt. Zo staat het ook in de privacyverklaring (alinea 4e, PRIVACY_UPDATED 5 december 2026).
