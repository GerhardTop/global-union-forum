# Woordenlijst Portugees (pt, Portugal)

De vaste Portugese vertaling van de kernbegrippen van het platform. Elke Portugese tekst (catalogus, mails, AI-prompt, landnamen, de voorbeeldvraagstukken van Wikipolitics) volgt deze lijst, zodat een begrip overal hetzelfde heet. Wie een begrip wil wijzigen, wijzigt het hier en daarna overal in `app/translations/pt/LC_MESSAGES/messages.po` (en in `app/brands/wp/translations/pt/`).

De taal is het Portugees van Portugal (pt-PT): woorden, spelling volgens het spellingsakkoord van 1990 zoals in Portugal gebruikt, en de vormen van Portugal, nooit Braziliaans. Babel maakt datums en getallen op met `pt_PT` (`format` in `config.py`), omdat Babel's "pt" Braziliaans is.

De Portugese vertaling is een machinevertaling (januari 2027). `docs/i18n/review_pt.csv` is het naleesbestand voor een Portugees uit Portugal (lees eerst "Eerst voor de nalezer" hieronder); `python i18n_review.py apply pt` zet correcties daaruit terug in de catalogus.

## Eerst voor de nalezer

1. **Aanspreekvorm: tu.** Overal de tweede persoon enkelvoud (tu podes, a tua conta, escreve, partilha), ook in mails. Op Portugese sites is ook "você" of de onpersoonlijke vorm gebruikelijk. Klinkt tu hier te familiair, vooral in de mails en de privacyverklaring?
2. **questão voor vraagstuk** (vast, besluit Gerhard). Een vraagstuk is een open vraag of probleem waarover deelnemers samen nadenken, in vaste fasen. Klinkt «Iniciar uma questão» natuurlijk, of is «Lançar uma questão» beter?
3. **afirmação voor stelling.** De korte tekst van een voorstel waarover gestemd wordt, naast «explicação» (toelichting). Alternatieven: «enunciado», «tese». Wat is het duidelijkst?
4. **Rolnamen en gender.** Leitor, Contribuidor, Votante, Moderador, Moderador sénior, Iniciador: generiek mannelijk als vaste labels, behalve Votante (voor iedereen gelijk). Graag per rol een neutrale en korte vorm voorstellen die op de statusladder in het profiel past (naast elkaar, op 320 pixels); geen schuine streep (Leitor/a). «Contribuinte» kan niet (belastingbetaler).
5. **Neutraal formuleren.** «Qualquer pessoa pode votar» in plaats van «Todos podem votar», «Para todas as pessoas» in plaats van «Para todos», «organização» voor de organisator, «Sem resposta» in plaats van een bijvoeglijk naamwoord. Graag melden waar dat stijf klinkt of waar toch een mannelijke vorm is blijven staan.
6. **Pensa connosco voor Denk mee.** Het menu-item en de oproep. Past het in het menu, en klinkt het als een uitnodiging en niet als reclame?
7. **Losse woordkeuzes om na te lopen:** «denúncia» (melding aan de moderatie) naast «notificação» (melding als notificatie), «contestação» (bezwaar, en het betwisten van een feit), «selo de qualidade» (keurmerk), «dados de contexto» (achtergrondcijfers), «proposta de síntese» (samenvattend voorstel), «Seguimento» (vervolg), «Antiga conta» (voormalig account), «link» naast «ligação», «Presencial» (op een locatie).
8. **Opleiding.** Ensino básico (até ao 9.º ano), ensino secundário (12.º ano, também cursos profissionais), ensino superior (politécnico e universidade: licenciatura, mestrado, doutoramento). Kloppen de voorbeelden voor Portugal?
9. **Braziliaans.** Graag elk woord of elke vorm melden die Braziliaans klinkt (tela, usuário, registrar, salvar, deletar, time, celular, compartilhar, senha, "está fazendo").

## Stijlregels

- **Aanspreekvorm: tu.** De tweede persoon enkelvoud in elke zin, ook in mails en in de AI-prompt (past bij je/jij in het Nederlands): tu podes, a tua conta, o teu perfil. Een opdracht in de tu-vorm: escreve, clica, partilha, escolhe. Het voornaamwoord "tu" zelf meestal weglaten (Portugees laat het weg: «Podes mudar isto»).
- **Knoppen en labels: de infinitief of een zelfstandig naamwoord**, zoals op Portugese sites gebruikelijk. Knoppen in de infinitief (Guardar, Enviar, Votar, Partilhar, Eliminar, Cancelar); labels, koppen en velden als zelfstandig naamwoord (Nome de utilizador, Palavra-passe, Fuso horário). Geen tu-imperatief op een knop; wel in een zin en in de oproep van het menu-item (Pensa connosco).
- **Geen genderwoorden waar het kan.** Neutraal formuleren: «a pessoa», «quem», «participantes» (zonder lidwoord waar het kan), «qualquer pessoa», «todas as pessoas». Geen schuine strepen of dubbele vormen («Bem-vindo/a», «o(a) utilizador(a)»): herschrijf de zin («Olá», «Boas-vindas», «quem se regista»). Een rolnaam zonder neutrale vorm blijft een vaste label in de mannelijke vorm (zie de tabel) en wordt in een zin zo mogelijk vermeden.
- **Eenvoudige taal.** Korte zinnen, op het niveau van de Nederlandse tekst. Geen ambtelijke stijl, geen «outrossim» of «mediante».
- **Portugal, nooit Brazilië.** ecrã (niet tela), utilizador (niet usuário), registar (niet registrar), equipa (niet time), telemóvel (niet celular), partilhar (niet compartilhar), palavra-passe (niet senha), guardar (niet salvar), eliminar (niet deletar of excluir), iniciar sessão en terminar sessão (niet fazer login), ficheiro (niet arquivo), contacto, facto, receção (spelling van Portugal). De progressieve vorm met "a" en de infinitief: «estás a fazer» (niet «está fazendo»). Een clitisch voornaamwoord achter het werkwoord in een hoofdzin: «Regista-te», «Inscreve-te».
- **Geen lange of korte streepjes** (U+2013, U+2014 en U+2015). Gebruik een komma, dubbele punt of haakjes. Een koppelteken in een woord (e-mail, palavra-passe, regista-te) is gewoon toegestaan. `tests/test_i18n_safety.py` bewaakt dit.
- **Aanhalingstekens:** rond namen van fasen en titels zet de code « » (msgctxt `quotes`, `«%(text)s»`, zonder spatie binnen de tekens, T11). Zet ze niet zelf in een vertaling rond `%(phase)s`, `%(title)s`, `%(name)s`, `%(statement)s`, `%(what)s`, `%(snap)s`, `%(section)s` of `%(label)s`. Aanhalingstekens in HTML-attributen (`href="..."`) blijven gewone rechte aanhalingstekens.
- **Getallen en datums zoals in Portugal**, opgemaakt door Babel (`pt_PT`): 1 234,5 (een vaste spatie voor de duizendtallen, een komma voor de decimalen); 8 de dezembro de 2026 (maanden en dagen met een kleine letter); 19:00. Een vertaling zet geen eigen datumvolgorde. Rangtelwoorden als 9.º ano.
- **Niet vertalen:** "Global Union", "Global Union Forum", "Freedom for all", namen van organisaties, verdragen en standaarden; afkortingen in hun gangbare Portugese vorm (OMC voor WTO, OIT voor ILO, OMS voor WHO, ONU voor VN, OCDE, UE, IA voor AI, RGPD voor AVG).
- **Placeholders en markup ongewijzigd:** `%(name)s`, `%(num)d`, `<strong>`, `<a href="...">` blijven precies zoals in de msgid. Een taalnaam in een placeholder is altijd mannelijk (o inglês, do neerlandês): «Traduzido automaticamente do %(language)s».
- **Lidwoord en geslacht bij een placeholder:** een placeholder met een naam van een land of een titel krijgt geen vast lidwoord uit de vertaling (zie Landnamen). Zelfstandige naamwoorden om een placeholder heen (a questão, a proposta, o evento) bepalen het geslacht van het bijvoeglijk naamwoord in de zin.
- **Meervoud:** Portugees heeft twee vormen (`nplurals=2; plural=(n != 1)`), beide invullen; in Portugal is 0 meervoud (0 contribuições).
- **Voorbeelden van Portugal, niet van Nederland:** geen mbo of hbo, geen Nederlandse plaatsnamen of namen in een voorbeeld waar de msgid een algemeen voorbeeld geeft. Een voorbeeldnaam wordt een Portugese naam (Ana Ferreira, João Costa; gebruikersnaam @ana.ferreira), een voorbeeldplaats een Portugese plaats (Lisboa, Porto, Coimbra, Braga).

## Kernbegrippen

| EN | NL | PT | Waarom |
|---|---|---|---|
| issue | vraagstuk | questão (mv. questões) | Vast, besluit Gerhard. Een open vraag waarover samen nagedacht wordt; vrouwelijk (a questão). |
| proposal | voorstel | proposta | Het gewone woord in participação pública en orçamento participativo; vrouwelijk. |
| summary proposal | samenvattend voorstel | proposta de síntese | «Síntese» is in Portugal het gewone woord voor een samenvatting van standpunten; kort genoeg voor de fasebalk. |
| statement | stelling | afirmação | De korte tekst van een voorstel waarover gestemd wordt; zie de nalezer, punt 3. |
| explanation | toelichting | explicação | Standaardwoord; «justificação» klinkt als een verantwoording. |
| conversation | gesprek | conversa | De forumpagina; onderscheiden van discussion. |
| discussion | discussie | discussão | De discussiekolom bij een vraagstuk (wp: diálogo). |
| contribution | bijdrage | contribuição | Gangbaar voor een bericht in een gesprek; «publicação» is een post op sociale media. |
| fact | feit | facto | Spelling van Portugal (niet fato, dat in Portugal een pak is). |
| research | onderzoek | estudo | Als soort bron (naast podcast, notícia) de natuurlijke term; «investigação» in lopende tekst mag. |
| news article | nieuwsartikel | notícia | Het gewone woord in Portugal; «artigo de notícias» klinkt vertaald. |
| support (steunbetuiging) | steunbetuiging, steunen | apoio, apoiar | Gangbaar bij petities en voorstellen. |
| quality mark | keurmerk | selo de qualidade | Het gangbare woord voor een keurmerk. |
| quality contribution | kwaliteitsbijdrage | contribuição de qualidade | Een bijdrage met het selo de qualidade; consequent. |
| ground rules (de pagina "Spelregels") | spelregels | regras de participação | De regels van het platform; «regras do jogo» klinkt speels als paginatitel. |
| conduct rules | gedragsregels | regras de conduta | De regels over gedrag (moderatie); onderscheiden van regras de participação. |
| background page | achtergrondpagina | página de contexto | «Contexto» is in het Portugees het woord voor achtergrond bij nieuws. |
| background figures | achtergrondcijfers | dados de contexto | Grafieken met cijfers uit open bronnen; volgt página de contexto. |
| objection | bezwaar | contestação, contestar | Bezwaar tegen een beslissing van de moderatie; ook het betwisten van een feit («contestar um facto», «factos contestados»), één woord voor beide. |
| report (melding) | melding | denúncia, denunciar | Een melding van een bijdrage aan de moderatie; «Denunciar» is de knop op Portugese platforms. |
| notification | melding (notificatie) | notificação | Het belletje en de pagina Meldingen; Portugees houdt de twee meldingen uit elkaar. |
| summary (dagelijks/wekelijks) | samenvatting | resumo (resumo diário, resumo semanal) | De mail met een overzicht; «síntese» is voor het voorstel. |
| decision (moderatie) | beslissing, besluit | decisão | Neutraal en gewoon. |
| phase bar: Making proposals | Voorstellen maken | Fazer propostas | Fasebalk; infinitief zoals de knoppen. |
| phase bar: Adjust the proposals | Voorstellen aanpassen | Ajustar as propostas | Fasebalk. |
| phase bar: Voting | Stemmen | Votação | Fasebalk; het zelfstandig naamwoord, werkwoord votar. |
| phase bar: Voting on proposals | Stemmen voorstellen | Votação das propostas | De naam van dezelfde fase zodra de eindstemming een eigen fase is (FINAL_VOTE_PHASE); wp: Votação das recomendações. |
| phase bar: Final vote | Eindstemming | Votação final | De fase waarin over het samenvattende voorstel wordt gestemd (FINAL_VOTE_PHASE). |
| phase bar: Summary proposal | Samenvattend voorstel | Proposta de síntese | Fasebalk; volgt summary proposal. |
| phase bar: Follow-up | Vervolg | Seguimento | Wat er na de stemming met de uitkomst gebeurt («dar seguimento»); alternatief «Acompanhamento». |
| phase: Facts and discussion | Feiten en discussie | Factos e discussão | Oude fasebalk van een voorstel in het forum. |
| phase: Revise the proposal | Voorstel bijstellen | Rever a proposta | Idem. |
| role: Reader | Lezer | Leitor | Vaste label, generiek mannelijk (geen neutrale vorm); zie de nalezer, punt 4. |
| role: Contributor | Bijdrager | Contribuidor | Vaste label, generiek mannelijk; «contribuinte» is een belastingbetaler. |
| role: Voter | Stemmer | Votante | Vaste label; voor iedereen dezelfde vorm. «Eleitor» hoort bij verkiezingen. |
| role: Moderator | Moderator | Moderador | Vaste label, generiek mannelijk. |
| role: Senior moderator | Senior moderator | Moderador sénior | Vaste label; «sénior» met accent, zoals in Portugal. |
| initiator | initiatiefnemer | Iniciador (in een zin: quem iniciou a questão) | Wie een vraagstuk start; als label generiek mannelijk, in een zin neutraal met «quem». |
| right to vote | stemrecht | direito de voto | Het gewone woord. |
| follow / unfollow | volgen / ontvolgen | seguir / deixar de seguir | Gangbaar op platforms. |
| Have your say (menu) | Denk mee | Pensa connosco | Het menu-item en de oproep («Pensa connosco!»); «connosco» is de spelling van Portugal (niet conosco). |
| Co-thinkers | Meedenkers | participantes | Wie meedenkt; voor iedereen dezelfde vorm. |
| think tank | denktank | laboratório de ideias | Vast, besluit Gerhard. |
| manifesto | manifest | manifesto | Vast, besluit Gerhard. |
| moderation | moderatie | moderação | Gangbaar. |
| online / event | online / event | online / evento | Gangbaar; o evento is mannelijk (Agendado, Público). |
| username | gebruikersnaam | nome de utilizador | Het ene woord voor de naam waaronder je meedoet (@naam); nergens pseudónimo. |
| password | wachtwoord | palavra-passe | Portugal (niet senha). |
| sign in / sign out | inloggen / uitloggen | iniciar sessão / terminar sessão | Portugal (niet fazer login). |
| Former account | Voormalig account | Antiga conta | Zonder @; zegt niet wie het verwijderde; «conta» is vrouwelijk en zegt niets over de persoon. |
| organiser | organisator | organização | Wie een event maakt en beheert; «a organização» is in Portugal gewoon voor de organiserende partij en neutraal. In een zin ook «quem organiza». |
| New event | Nieuw event | Novo evento | De knop en de titel van het formulier. |
| Everyone may vote | Iedereen mag stemmen | Qualquer pessoa pode votar | De instelling op een event; neutraal, zonder «todos». |
| Participants may add issues | Deelnemers mogen vraagstukken toevoegen | Participantes podem adicionar questões | De instelling op een event; zonder lidwoord, dus zonder gender. |
| At a location / Online / At a location and online | Op een locatie / Online / Op een locatie en online | Presencial / Online / Presencial e online | De drie vormen van een event; «presencial» is in Portugal het gewone woord. |
| For everyone | Voor iedereen | Para todas as pessoas | De soort vraagstuk buiten een event; neutraal in plaats van «Para todos». |
| From events | Van events | De eventos | Het filter in Denk mee. |
| Planned | Gepland | Agendado | Toestand van een event (o evento). |
| Your events | Jouw events | Os teus eventos | Het blok in Denk mee en op /events. |
| event code | eventcode | código do evento | De code van 8 tekens; als label «Código do evento». |
| Copy link | Link kopiëren | Copiar link | Icoonknop; «link» is op Portugese sites gewoon, «ligação» kan ook (zie de nalezer). |
| Scan to take part | Scan om mee te doen | Lê o código para participar | Onder de QR-code; in Portugal «ler o código QR». |
| Take part | Meedoen / Doe mee | Participar / Participa | Knop in de infinitief, oproep in de tu-vorm. |
| Stop taking part | Niet meer meedoen | Deixar de participar | Het prullenbakje in Jouw events. |
| Time in <city> | Tijd in <stad> | Hora em <cidade> | De tooltip van het tijdzone-icoon (Hora em Amesterdão, Hora em Lisboa). |
| Time zone | Tijdzone | Fuso horário | Het veld in het eventformulier. |
| Send request / Withdraw request | Verzoek indienen / Verzoek intrekken | Enviar pedido / Retirar pedido | Het verzoek om events te organiseren; «pedido» is Portugal. |
| Allow / Reject | Toestaan / Afwijzen | Permitir / Recusar | De knoppen van een moderator. |
| Make public / No longer public | Publiek maken / Niet meer publiek | Tornar público / Deixar de ser público | Na afloop van een event (o evento). |
| Phase of the event | Fase van het event | Fase do evento | Eén fase voor alle vraagstukken. |
| Voting rules | Stemregels | Regras de votação | Sectie van een vraagstuk en een event. |
| Delete event | Event verwijderen | Eliminar evento | Portugal (niet excluir of deletar). |
| Only for participants | Alleen voor deelnemers | Só para participantes | De pil bij een vraagstuk van een event dat niet publiek is. |
| Create account | Account aanmaken | Criar conta | De aanmeldpagina. |
| Save / Cancel / Share | Opslaan / Annuleren / Delen | Guardar / Cancelar / Partilhar | Portugal (niet salvar of compartilhar). |
| AI selection | AI-selectie | Seleção da IA | Het label op een achtergrondcijfer; Portugees zegt IA. |
| About me (profile section) | Over mij | Sobre mim | De sectie met de vrijwillige vragen. |
| Who votes? | Wie stemt er mee? | Quem vota? | De kop boven de vrijwillige vragen. |
| Prefer not to say | Zeg ik liever niet | Prefiro não dizer | Het gangbare antwoord in Portugese formulieren; ik-vorm zoals het Nederlands. |
| education: Basic / Secondary / Higher | Basis / Middelbaar / Hoger | Ensino básico / Ensino secundário / Ensino superior | ISCED 0 tot en met 2, 3 en 4, 5 tot en met 8; de namen van het Portugese onderwijs. Voorbeelden: até ao 9.º ano; 12.º ano, também cursos profissionais; politécnico e universidade. Nooit mbo of hbo. |
| Who voted (block) | Wie stemde mee | Quem votou | Het blok bij de uitslag. |
| Not filled in | Niet ingevuld | Sem resposta | Niets ingevuld of samengevoegd; geen bijvoeglijk naamwoord, dus geen geslacht. |
| Smaller groups combined / Other countries combined | Kleinere groepen samen / Andere landen samen | Grupos mais pequenos juntos / Outros países juntos | Groepen onder de 10 mensen; «mais pequeno» is Portugal (Brazilië: menor). |
| Frozen | Bevroren | Definitivo | De totalen worden aan het eind van de stemfase vastgelegd en niet meer gewijzigd. |
| signing in with Google | inloggen met Google | iniciar sessão com o Google | De knop en de privacyverklaring. |
| service providers | dienstverleners | prestadores de serviços | De privacyverklaring. |
| in Frankfurt, inside the European Union | in Frankfurt, binnen de Europese Unie | em Frankfurt, na União Europeia | Waar de database en de hosting staan. |
| Take part under your own name (optional) | Onder je eigen naam meedoen (optioneel) | Participar com o teu nome (opcional) | De kop boven voornaam, achternaam en LinkedIn. |
| I am 16 or older | Ik ben 16 jaar of ouder | Tenho 16 anos ou mais | Het verplichte vinkje; ik-vorm. |
| Machine-translated from <language> | Machinaal vertaald uit het <taal> | Traduzido automaticamente do <língua> | Het label bij een machinevertaling; een taalnaam is altijd mannelijk en met een kleine letter (do inglês). |
| Global Union, Global Union Forum, Freedom for all | (niet vertaald) | (niet vertaald) | Merknamen en slogan. |

## Wikipolitics (wp)

Wikipolitics heeft eigen woorden (`app/brands/wp/translations/pt/`): aanbeveling (recommendation) in plaats van voorstel en dialoog (dialogue) in plaats van discussie.

| EN | NL (wp) | PT (wp) | Waarom |
|---|---|---|---|
| recommendation | aanbeveling | recomendação | Het woord van een assembleia de cidadãos of een adviesraad; vrouwelijk, zoals proposta. |
| summary recommendation | samenvattende aanbeveling | recomendação de síntese | Volgt proposta de síntese; ook in de fasebalk. |
| dialogue | dialoog | diálogo | Het gangbare woord voor een open gesprek tussen burgers; mannelijk. |
| proposer (wie een aanbeveling doet) | indiener | proponente | Voor iedereen dezelfde vorm (o proponente, a proponente); in een zin zo mogelijk «quem fez a recomendação». |

Schrijf elke zin in zijn geheel opnieuw, nooit zoeken en vervangen. Recomendação is vrouwelijk, net als proposta: lidwoorden en bijvoeglijke naamwoorden blijven meestal gelijk, maar de zin wordt langer («a proposta aprovada» wordt «a recomendação aprovada»; «Fazer propostas» wordt «Fazer recomendações»). Diálogo is mannelijk en discussão vrouwelijk: daar verandert alles mee («a discussão está aberta» wordt «o diálogo está aberto», «na discussão» wordt «no diálogo», «uma discussão nova» wordt «um diálogo novo»). Let ook op samengetrokken voorzetsels (da proposta, na proposta, à proposta) en op een verwijzend voornaamwoord verderop in de zin (a, la, ela).

## Landnamen

Portugees zet een lidwoord voor de meeste landen: os Países Baixos, a Alemanha, o Japão, os Estados Unidos, a França; een aantal heeft geen lidwoord: Portugal, Angola, Moçambique, Cabo Verde, Israel, Timor-Leste. De namen volgen Portugal (Irão, Quénia, Vietname, Chéquia, Países Baixos; Babel `pt_PT` geeft ze al zo).

"in <land>" vraagt het samengetrokken voorzetsel: em Portugal, nos Países Baixos, na Alemanha, no Japão, nos Estados Unidos, em Angola. De zin `in %(name)s` uit de catalogus wordt «em %(name)s» en klopt dus alleen voor een land zonder lidwoord; elk land met een lidwoord krijgt de hele woordgroep onder `in` in `app/data/landenlijst_data.json` (`countries.in_phrase`). Een zin die de naam als onderwerp of na een ander voorzetsel gebruikt («dados de %(name)s»), wordt zo geschreven dat hij zonder lidwoord klopt, of met de naam achter een dubbele punt.

Eigen Portugese namen voor de vier gevoelige gebieden (verplicht; zij vallen nooit terug op Babel):

| Code | PT | in | Waarom |
|---|---|---|---|
| PS | Palestina | na Palestina | Babel geeft «Territórios palestinianos»; het platform gebruikt in elke taal de korte naam. |
| HK | Hong Kong | em Hong Kong | Babel geeft «Hong Kong, RAE da China»; zonder toevoeging, zoals in de andere talen. |
| TW | Taiwan | em Taiwan | Gelijk aan Babel, maar vastgelegd zodat een Babel-update niets stil verandert. |
| XK | Kosovo | no Kosovo | Idem; met lidwoord (o Kosovo). |

Loop bij de landnamen ook de Babel-namen na die een toevoeging tussen haakjes of na een komma hebben (Myanmar, de twee Congo's) en neem waar nodig een eigen korte naam op.

## Wat ik niet zeker weet (machinevertaling, januari 2027)

- De punten onder "Eerst voor de nalezer" hierboven.
- Geslacht: in zinnen staat "a moderação" in plaats van "o moderador" en "Olá de novo" in plaats van "Bem-vindo de volta"; een label als "Oculto: %(name)s" zet het woord voorop. Leest dat natuurlijk? De rolnamen (Leitor, Contribuidor, Moderador, Iniciador) blijven mannelijk als vaste labels; alleen Votante is neutraal. Enkele zinnen houden een mannelijke vorm omdat er geen natuurlijke neutrale vorm was ("anónimo", "aos políticos", "uns com os outros").
- "A autoria fica anónima e pode ser contestada" voor "The author stays anonymous and can object": de betekenis verschuift (wie bezwaar maakt). Graag een betere neutrale zin.
- Sorteren in een gesprek: Melhores en Data; "Mais recentes" voor Newest.
- Getallen in de drempels met een komma (≥ 8,0), zoals in het Duits.
- Scorecard als "tabela de pontuação", tarief als "tarifa", invoerrechten als "direitos de importação"; UNFCCC als CQNUAC; "Relato financeiro" voor Reporting.
- "Abster-me" voor Abstain (een knop); als label zou "Abstenção" beter passen.
- Tijden: "das"/"às" bij een tijd van de dag; "Reabre: %(day)s às %(time)s" en "O evento continua: %(day)s às %(time)s" met een dubbele punt, zodat de zin werkt met een weekdag en met een datum.
- Het onderwerp van de mail bij de motie staat in URL-codering ("Mo%C3%A7%C3%A3o%20Global%20Union"); controleer dat de link werkt.
- Voorbeelden: ana.ferreira@example.com, nome@example.com en linkedin.com/in/o-teu-nome (example.com blijft, omdat exemplo.pt een echt domein kan zijn). "Países Baixos" blijft waar de zin een feit over Nederland noemt (de leeftijdsregel, het publiek van Wikipolitics).
- "Traduzir para português" en "Traduzir sempre para português": de knop noemt de taal van de lezer, zoals in het Frans en Spaans.
- Landen: "em Itália", "em Espanha" en "em França" zonder lidwoord (gangbaar in Portugal; "na Itália" komt ook voor); twijfel bij "nas Honduras", "nas Fiji", "no Jibuti" en "no Essuatíni". Eigen namen in plaats van Babel: Bangladesh, Sri Lanka, Myanmar, El Salvador, Costa do Marfim; Babel blijft voor Chéquia, Baamas, Maláui, Koweit en Barém.
- Wikipolitics: "discutir" wordt "conversar" ("conversa-se em conjunto", "conversa sobre a recomendação"), omdat diálogo geen gangbaar werkwoord heeft. Bij "the author" staat "quem fez a recomendação" in plaats van "proponente".
- Voorbeeldvraagstukken: "médico de família" voor huisarts; mannelijke meervouden waar geen natuurlijke neutrale vorm was ("os pais", "os médicos jovens"); "22h00", "scroll infinito", "pingue-pongue".
