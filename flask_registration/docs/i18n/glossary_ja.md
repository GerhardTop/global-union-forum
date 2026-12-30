# Woordenlijst Japans (ja)

De vaste Japanse vertaling van de kernbegrippen van het platform. Elke Japanse tekst (catalogus, mails, AI-prompt, landnamen, de voorbeeldvraagstukken van Wikipolitics) volgt deze lijst, zodat een begrip overal hetzelfde heet. Wie een begrip wil wijzigen, wijzigt het hier en daarna overal in `app/translations/ja/LC_MESSAGES/messages.po` (en in `app/brands/wp/translations/ja/`).

De Japanse vertaling is een machinevertaling (30 december 2026). `docs/i18n/review_ja.csv` is het naleesbestand voor een Japanstalige (lees eerst "Eerst voor de nalezer" hieronder); `python i18n_review.py apply ja` zet correcties daaruit terug in de catalogus.

## Eerst voor de nalezer

1. **課題 voor vraagstuk.** Een vraagstuk is een open vraag of probleem waarover deelnemers samen nadenken, in vaste fasen. 課題 is ook het woord in de uitlegvideo. Klinkt 「課題を始める」 (een vraagstuk starten) natuurlijk, of is 「課題を立ち上げる」 beter?
2. **提案の要旨 voor stelling.** De stelling is de korte tekst van een voorstel waarover gestemd wordt; als los label 「要旨」. Een alternatief is 「主張」 (bewering) of 「提案文」. Wat is het duidelijkst naast 「説明」 (toelichting)?
3. **話し合い en 議論.** Het gesprek (conversation, de forumpagina) is 話し合い; de discussie (discussion, de discussiekolom bij een vraagstuk) is 議論. Bij Wikipolitics heet de discussie 対話 (dialoog). Is het onderscheid duidelijk genoeg?
4. **Rolnamen.** 閲覧者 (Lezer), 投稿者 (Bijdrager), 投票者 (Stemmer), モデレーター, シニアモデレーター, 発起人 (initiatiefnemer). Passen ze op de statusladder in het profiel (op 320 pixels naast elkaar)?
5. **以前のアカウント voor "Voormalig account".** Het label dat staat waar een account er niet meer is; het zegt niet wie het verwijderde. Is 「退会済みのアカウント」 natuurlijker, ook als een moderator het verwijderde?
6. **Opleiding.** De drie niveaus (ISCED): 基礎教育 (中学校まで), 中等教育 (高校、高等専門学校の前半など), 高等教育 (専門学校、短大、大学、大学院). Kloppen de voorbeelden voor Japan?
7. **Beleefdheid.** Zinnen in です/ます; knoppen, labels en koppen in de korte vorm zonder です/ます (「保存」「送信」「投票する」), zoals op Japanse sites gebruikelijk. Graag melden waar het te stijf of te los klinkt, vooral in de mails.
8. **Typografie.** Volledige breedte voor 、。？！（）：, halve breedte voor cijfers en Latijnse letters, geen spatie tussen Japans en een placeholder. Aanhalingstekens rond namen van fasen en titels: 「 」 (via de code, T11). Graag melden waar het ergens niet klopt.
9. **Losse woordkeuzes om na te lopen:** 「一緒に考える」 (Denk mee, het menu-item), 「品質マーク」 (keurmerk), 「優良投稿」 (kwaliteitsbijdrage), 「背景データ」 (achtergrondcijfers), 「通報」 (melding aan de moderatie) naast 「通知」 (melding als notificatie), 「異議」 (bezwaar), 「まとめ提案」 (samenvattend voorstel), 「フォローアップ」 (vervolg).

## Stijlregels

- **Beleefd: です/ます.** In elke zin, ook in mails en in de AI-prompt. Knoppen, labels, koppen en menu-items zijn kort, zonder です/ます (「保存」「投票する」「課題を始める」). Geen 敬語 dat te formeel is (geen 〜でございます); gewoon beleefd, zoals een Japanse overheids- of burgersite.
- **Geen persoonlijk voornaamwoord waar het kan.** Japans laat "je" meestal weg; 「あなた」 alleen waar de zin zonder onduidelijk wordt ("Jouw events": 「参加中のイベント」 of 「あなたのイベント」).
- **Geen genderwoorden.** Neutrale woorden (参加者, 投稿者); geen 彼 of 彼女.
- **Eenvoudige taal.** Korte zinnen, op het niveau van de Nederlandse tekst. Kanji die een middelbare scholier leest; geen ambtelijke stijl.
- **Geen lange of korte streepjes**, ook niet het Japanse lange streepje (U+2015). Gebruik 、。： of haakjes. Het lengteteken ー in katakana is geen streepje en hoort gewoon in woorden (ユーザー, データ). `tests/test_i18n_safety.py` bewaakt dit.
- **Typografie:** leestekens in volledige breedte (、。？！（）：); cijfers, Latijnse letters, URL's en e-mailadressen in halve breedte. Geen spatie tussen Japanse tekst en een placeholder of een Latijns woord. Aanhalingstekens in HTML-attributen (`href="..."`) blijven gewone rechte aanhalingstekens. Rond namen van fasen en titels zet de code 「 」 (msgctxt `quotes`); zet ze niet zelf in een vertaling rond `%(phase)s`, `%(title)s`, `%(name)s`, `%(statement)s`, `%(what)s`, `%(snap)s`, `%(section)s` of `%(label)s`.
- **Datums en tijden** maakt Babel op (ja: 2026年12月30日, 19:00); een vertaling zet geen eigen datumvolgorde.
- **Niet vertalen:** "Global Union", "Global Union Forum", "Freedom for all", namen van organisaties, verdragen en standaarden; afkortingen in hun gangbare Japanse vorm (WTO, ILO, WHO, 国連 voor VN, OECD, IFRS, EU).
- **Placeholders en markup ongewijzigd:** `%(name)s`, `%(num)d`, `<strong>`, `<a href="...">` blijven precies zoals in de msgid. De volgorde in de zin mag veranderen (Japans zet het werkwoord achteraan).
- **Meervoud:** Japans heeft één vorm (`nplurals=1; plural=0`); die vorm bevat altijd het getal als de msgid dat heeft (`%(num)d件`, `%(num)d人`).
- **Tellers:** mensen 人, bijdragen en meldingen 件, stemmen 票, dagen 日, minuten 分.
- **Voorbeelden van Japan, niet van Nederland:** geen mbo of hbo, geen Nederlandse plaatsnamen in een voorbeeld waar de msgid een algemeen voorbeeld geeft.

## Kernbegrippen

| EN | NL | JA | Waarom |
|---|---|---|---|
| issue | vraagstuk | 課題 | Een open vraag of probleem waaraan samen gewerkt wordt; ook het woord van de uitlegvideo. |
| proposal | voorstel | 提案 | Het gewone woord. |
| summary proposal | samenvattend voorstel | まとめ提案 | Het voorstel dat de uitkomst samenvat; kort genoeg voor de fasebalk. |
| statement | stelling | 提案の要旨 (label: 要旨) | De korte tekst van een voorstel waarover gestemd wordt. |
| explanation | toelichting | 説明 | Standaardwoord. |
| conversation | gesprek | 話し合い | De forumpagina; onderscheiden van discussion. |
| discussion | discussie | 議論 | De discussiekolom bij een vraagstuk (wp: 対話). |
| contribution | bijdrage | 投稿 | Gangbaar voor forumberichten. |
| fact | feit | 事実 | Gangbaar. |
| research | onderzoek | 研究 | Als soort bron (naast ポッドキャスト, ニュース記事). |
| news article | nieuwsartikel | ニュース記事 | Gewone term. |
| support (steunbetuiging) | steunbetuiging, steunen | 支持、支持する | Gangbaar bij voorstellen en petities. |
| quality mark | keurmerk | 品質マーク | Letterlijk en duidelijk. |
| quality contribution | kwaliteitsbijdrage | 優良投稿 | Een bijdrage met het keurmerk. |
| ground rules (de pagina "Spelregels") | spelregels | 参加ルール | De regels van het platform. |
| conduct rules | gedragsregels | 行動規範 | De regels over gedrag (moderatie); onderscheiden van 参加ルール. |
| background page | achtergrondpagina | 背景ページ | Letterlijk. |
| background figures | achtergrondcijfers | 背景データ | Grafieken met cijfers uit open bronnen. |
| objection | bezwaar | 異議、異議を申し立てる | Bezwaar tegen een beslissing van de moderatie. Betwisten van een feit: 「異議を唱える」 bij een feit is ook 異議; "Betwiste feiten": 「異議のある事実」. |
| report (melding) | melding | 通報、通報する | Een melding van een bijdrage aan de moderatie. |
| notification | melding (notificatie) | 通知 | Het belletje en de pagina Meldingen. |
| summary (dagelijks/wekelijks) | samenvatting | まとめ | De mail met een overzicht. |
| decision (moderatie) | beslissing, besluit | 判断 | Neutraal. |
| phase bar: Making proposals | Voorstellen maken | 提案づくり | Fasebalk. |
| phase bar: Adjust the proposals | Voorstellen aanpassen | 提案の修正 | Fasebalk. |
| phase bar: Voting | Stemmen | 投票 | Fasebalk; werkwoord 投票する. |
| phase bar: Summary proposal | Samenvattend voorstel | まとめ提案 | Fasebalk. |
| phase bar: Follow-up | Vervolg | フォローアップ | Wat er na de stemming met de uitkomst gebeurt. |
| phase: Facts and discussion | Feiten en discussie | 事実と議論 | Oude fasebalk van een voorstel in het forum. |
| phase: Revise the proposal | Voorstel bijstellen | 提案の修正 | Idem. |
| role: Reader | Lezer | 閲覧者 | Vaste label. |
| role: Contributor | Bijdrager | 投稿者 | Vaste label. |
| role: Voter | Stemmer | 投票者 | Vaste label. |
| role: Moderator | Moderator | モデレーター | Vaste label. |
| role: Senior moderator | Senior moderator | シニアモデレーター | Vaste label. |
| initiator | initiatiefnemer | 発起人 | Wie een vraagstuk start. |
| right to vote | stemrecht | 投票権 | Het gewone woord. |
| follow / unfollow | volgen / ontvolgen | フォローする / フォローをやめる | Gangbaar op platforms. |
| Have your say (menu) | Denk mee | 一緒に考える | Het menu-item en de oproep ("Denk mee!"). |
| Co-thinkers | Meedenkers | 参加者 | Wie meedenkt. |
| think tank | denktank | シンクタンク | Ook in de uitlegvideo. |
| manifesto | manifest | マニフェスト | Ook in de uitlegvideo. |
| moderation | moderatie | モデレーション | Gangbaar. |
| online / event | online / event | オンライン / イベント | Gangbaar. |
| username | gebruikersnaam | ユーザー名 | Het ene woord voor de naam waaronder je meedoet (@naam); nergens ペンネーム of 仮名. |
| Former account | Voormalig account | 以前のアカウント | Zonder @; zegt niet wie het verwijderde. Zie de nalezer, punt 5. |
| organiser | organisator | 主催者 | Wie een event maakt en beheert. |
| New event | Nieuw event | 新しいイベント | De knop en de titel van het formulier. |
| Everyone may vote | Iedereen mag stemmen | 誰でも投票できる | De instelling op een event. |
| Participants may add issues | Deelnemers mogen vraagstukken toevoegen | 参加者が課題を追加できる | De instelling op een event. |
| At a location / Online / At a location and online | Op een locatie / Online / Op een locatie en online | 会場 / オンライン / 会場とオンライン | De drie vormen van een event. |
| For everyone | Voor iedereen | すべての人向け | De soort vraagstuk buiten een event. |
| From events | Van events | イベントから | Het filter in Denk mee. |
| Planned | Gepland | 予定 | Toestand van een event. |
| Your events | Jouw events | 参加中のイベント | Het blok in Denk mee en op /events. |
| event code | eventcode | イベントコード | De code van 8 tekens. |
| Copy link | Link kopiëren | リンクをコピー | Icoonknop. |
| Scan to take part | Scan om mee te doen | スキャンして参加 | Onder de QR-code. |
| Take part | Meedoen / Doe mee | 参加する | Met de link of de code. |
| Stop taking part | Niet meer meedoen | 参加をやめる | Het prullenbakje in Jouw events. |
| Time in <city> | Tijd in <stad> | <都市>の時間 | De tooltip van het tijdzone-icoon. |
| Time zone | Tijdzone | タイムゾーン | Het veld in het eventformulier. |
| Send request / Withdraw request | Verzoek indienen / Verzoek intrekken | 申請する / 申請を取り下げる | Het verzoek om events te organiseren. |
| Allow / Reject | Toestaan / Afwijzen | 承認 / 却下 | De knoppen van een moderator. |
| Make public / No longer public | Publiek maken / Niet meer publiek | 公開する / 公開をやめる | Na afloop van een event. |
| Phase of the event | Fase van het event | イベントのフェーズ | Eén fase voor alle vraagstukken. |
| Voting rules | Stemregels | 投票ルール | Sectie van een vraagstuk en een event. |
| Delete event | Event verwijderen | イベントを削除 | De sectie onderaan de instellingen. |
| Only for participants | Alleen voor deelnemers | 参加者のみ | De pil bij een vraagstuk van een event dat niet publiek is. |
| Create account | Account aanmaken | アカウントを作成 | De aanmeldpagina. |
| AI selection | AI-selectie | AIによる選択 | Het label op een achtergrondcijfer. |
| About me (profile section) | Over mij | あなたについて | De sectie met de vrijwillige vragen. |
| Who votes? | Wie stemt er mee? | 投票に参加するのは誰？ | De kop boven de vrijwillige vragen. |
| Prefer not to say | Zeg ik liever niet | 回答しない | Het antwoord in formulieren. |
| education: Basic / Secondary / Higher | Basis / Middelbaar / Hoger | 基礎教育 / 中等教育 / 高等教育 | ISCED 0 tot en met 2, 3 en 4, 5 tot en met 8; voorbeelden: 中学校まで; 高校、高等専門学校の前半; 専門学校、短大、大学、大学院. Nooit mbo of hbo. |
| Who voted (block) | Wie stemde mee | 投票した人 | Het blok bij de uitslag. |
| Not filled in | Niet ingevuld | 未回答 | Niets ingevuld of samengevoegd. |
| Smaller groups combined / Other countries combined | Kleinere groepen samen / Andere landen samen | 少人数のグループ（合計）/ その他の国（合計） | Groepen onder de 10 mensen. |
| Frozen | Bevroren | 確定 | De totalen aan het eind van de stemfase. |
| signing in with Google | inloggen met Google | Googleでログイン | De knop en de privacyverklaring. |
| service providers | dienstverleners | サービス提供者 | De privacyverklaring. |
| in Frankfurt, inside the European Union | in Frankfurt, binnen de Europese Unie | 欧州連合（EU）域内のフランクフルト | Waar de database en de hosting staan. |
| Take part under your own name (optional) | Onder je eigen naam meedoen (optioneel) | 本名で参加する（任意） | De kop boven voornaam, achternaam en LinkedIn. |
| I am 16 or older | Ik ben 16 jaar of ouder | 16歳以上です | Het verplichte vinkje. |
| Global Union, Global Union Forum, Freedom for all | (niet vertaald) | (niet vertaald) | Merknamen en slogan. |

## Wikipolitics (wp)

Wikipolitics heeft eigen woorden (`app/brands/wp/translations/ja/`): aanbeveling (recommendation) in plaats van voorstel en dialoog (dialogue) in plaats van discussie.

| EN | NL (wp) | JA (wp) | Waarom |
|---|---|---|---|
| recommendation | aanbeveling | 提言 | Het woord van een burgerberaad of adviesraad voor een aanbeveling. |
| summary recommendation | samenvattende aanbeveling | まとめの提言 | Volgt まとめ提案. |
| dialogue | dialoog | 対話 | Het gangbare woord voor een open gesprek tussen burgers. |
| proposer (wie een aanbeveling doet) | indiener | 提言者 | Volgt 提言; in het gedeelde Japans 提案者. |

## Landnamen

Eigen Japanse namen in `app/data/landenlijst_data.json` voor de vier gevoelige gebieden: パレスチナ (PS; niet Babel's パレスチナ自治区), 香港 (HK; niet 中華人民共和国香港特別行政区), 台湾 (TW), コソボ (XK). Ook eigen namen waar Babel een toevoeging heeft: ミャンマー (MM, zonder (ビルマ)), コンゴ民主共和国 (CD) en コンゴ共和国 (CG), zonder de hoofdstad tussen haakjes. Een naam in kanji heeft een leesvorm in kana onder `sort` (日本: にほん, 韓国: かんこく), zodat de lijst in de volgorde van de kana staat.

## Wat ik niet zeker weet (machinevertaling, 30 december 2026)

- De punten onder "Eerst voor de nalezer" hierboven.
- De lange juridische en beleidsteksten (privacyverklaring, manifest, spelregels): de termen van het Europese recht (AVG: 一般データ保護規則（GDPR）) en van de verdragen staan er in hun gangbare Japanse vorm, maar een jurist zou ze moeten nalezen.
- Tijdvakken staan met 〜 (8〜72文字, 2016〜2025, 12月8日〜2026年12月23日); in lopende zinnen soms 「から…まで」. Dat is het gangbare Japanse teken, geen streepje, maar kies zo nodig één vorm.
- Wie wat deed, in het logboek: de zin begint na de vette naam met が, met een spatie ervoor ("<b>naam</b> が…"), omdat de naam buiten de zin staat.
- Tellers bij een vet getal ("<b>3</b> 件の課題"): de teller staat in het label, niet bij het getal.
- De sorteerknoppen in een gesprek: おすすめ順 (Best) en 投稿順 (Time); 新しい順 (Newest).
- "Have your say" is 一緒に考える (samen nadenken), als menu-item en in zinnen.
- Rollen en status: 閲覧者, 投稿者, 投票者; geschorst als 一時停止; de samenvattingen als 毎週のまとめ en 毎日のまとめ.
- "Translate to English" en dergelijke knoppen zeggen de taal van de lezer (日本語に翻訳).
- Reacties heten コメント, de bijdragen 投稿; de moderator die een gesprek leidt 進行役.
- Mailto-onderwerp van de motie: Japans in URL-codering (Global%20Union%20%E5%8B%95%E8%AD%B0). Controleer dat de link nog werkt.
- De drempels in het manifest: 可決要件, 可決ライン, "%(pct)sの賛成が必要"; 判断基準 voor Criterion.
- Juridische formules in de motie (以下を確認し, 以下を考慮し, 欧州議会代表団に対し) en de verdragen (108号条約（108+）, HS条約): door een jurist laten nalezen.
- Plaats en locatie: 場所 (Place), 開催地 (Location), 会場 (een event op een locatie).
- Wikipolitics: wie een aanbeveling doet is 提言者; 公開提言 als label (of 公開の提言 zoals in de zin).
- Voorbeeldvraagstukken van Wikipolitics: middelbare scholen als 中学校や高校, sociale media als SNS, plaatsnamen in katakana (アハテルフック, ナイメーヘン, ワッデン海); Jantje Beton in Latijnse letters.
- In plaats van een voornaamwoord ("he") staat de naam (Gerhard Top), zonder woord dat een gender noemt.
- Bekend, ook in de andere talen: in het profiel (na "N kwaliteitsbijdragen in N thema's", profile.html) en bij aanmelden (na "Herhaal je wachtwoord", aanmelden.html) staat de punt vast in de template, buiten de vertaling; in het Japans staat er daardoor een Westerse punt. Op te lossen met een msgid met de hele zin.
