# Scorecard: tarieven per land

De scorecard van de Global Union (alleen merk gu): per land een tarief op basis van vijf criteria. De tekst staat in het manifest (`/manifest`, principe 01 en Landen), de cijfers per land op `/manifest/landen` en in de downloads (Excel en PDF, nl en en). Besluit Gerhard, 31 december 2026.

## Criteria en rekenregel

Vijf criteria tellen even zwaar mee: 0%, 2% of 4% invoerrechten per criterium, samen maximaal 20%.

| Criterium | 0% | 2% | 4% |
|---|---|---|---|
| Democracy Index | 8,0 of hoger | 6,0 tot 8,0 | lager dan 6,0 |
| Corruption Perceptions Index | 70 of hoger | 40 tot 70 | lager dan 40 |
| Human Rights Index | 0,75 of hoger | 0,70 tot 0,75 | lager dan 0,70 |
| Klimaatoverleg (`climate`) | `current` | `outdated` | `none` |
| Internationaal Strafhof (`icc`) | `member` | `signed` | `none` |

- `current` is een nieuw klimaatplan (NDC) in de huidige ronde, ingediend sinds november 2024.
- `na` (Taiwan, Kosovo) telt als 0.
- Ontbreekt een van de drie indices, dan is er geen tarief (n.v.t.).
- Het niveau (Op niveau, Boven minimum) en uitnodigen gaan alleen over de drie indices.

De codes staan per land in `app/data/landenlijst_data.json`. Het tarief staat er niet in: `tariff()` in `app/routes/main.py` berekent het bij het inladen.

## Toeslag

Landen die een agressor steunen betalen een toeslag van 5% per soort steun (energie, militaire goederen), dus 5% of 10%. De GU besluit daarover met 80% van de stemmen, op basis van openbaar bewijs. De toeslag en uitsluitingen staan niet in de data en tellen niet mee in het getoonde tarief.

## Landen, geen producten

De scorecard beoordeelt landen. Regels voor producten en sectoren staan er bewust buiten: de CO2-heffing, het verbod op producten van dwangarbeid en kinderarbeid, en tijdelijke heffingen na een onderzoek naar oneerlijke subsidies of dumping.

## Bronnen en jaarlijks bijwerken

- Klimaat: het NDC-register van de VN (unfccc.int/NDCREG).
- Strafhof: de ledenlijst van het Statuut van Rome (VN-verdragenregister).
- De drie indices: zie het tweede tabblad van de Excel-bestanden.

Elk jaar:

1. werk `climate` en `icc` bij in `app/data/landenlijst_data.json`, en de datum `SCORECARD_DATE` in `app/routes/main.py`;
2. nieuwe scores van de indices: ook in de kolommen B, C en D van de Excel-bestanden (het script verandert die niet);
3. draai `.venv/bin/python scripts/country_downloads.py` (na het compileren van de catalogi), dat Excel en PDF bijwerkt; ook na een wijziging van de tekst onder Landen in het manifest;
4. pas de aantallen in `tests/test_scorecard.py` aan.

Een land blijft lid van het Strafhof tot zijn vertrek ingaat. In 2027 vertrekken: Niger (NE) 18 juni, Burkina Faso (BF) en Mali (ML) 24 juni, Venezuela (VE) 24 juli, Tsjaad (TD) 27 juli, Tadzjikistan (TJ) 20 november. Zij gaan dan van `member` naar `none`.

Israël, Rusland, Soedan en de Verenigde Staten tekenden het verdrag, maar lieten weten niet toe te treden. Zij tellen daarom als `none`, niet als `signed`.
