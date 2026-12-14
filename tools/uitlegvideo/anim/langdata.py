# Strings and timing anchors per language for the explainer video.
import json, re, subprocess, os
NB = ' '
BASE = '/home/claude/video/full'

STR = {
'nl': dict(ru='Rusland', eu='Europa', us='VS', un='VN-Veiligheidsraad', unsub='zit vaak vast',
  h2a='Een nieuw machtsblok', h2b='van democratieën die goed werken', cap='Landenlijst uit het manifest (uitgenodigde landen)', land='Land', src2='Gemeten door onafhankelijke instituten',
  pills=['democratie','mensenrechten','weinig corruptie','rechtsorde','veilige en leefbare wereld'],
  chart='Aandeel in de wereldeconomie (2025)', eu27='EU', l27='27 landen', eup='EU met partners', l54='54 landen', vs='VS', china='China', src34='Bron: IMF World Economic Outlook, oktober 2025',
  words=['Zuid','oost','noord','en west'],
  t5a='Niet door dwang', t5b='maar door aantrekkingskracht', t5c='Globale Unie',
  t6b='een open denktank', kn6='+ jouw kennis en ideeën',
  nav=['Denk mee','Manifest','Vragen','Over ons'], issue='Hoe zorgen we samen voor genoeg schoon drinkwater?', by='ingebracht door @amara · Voor iedereen · Wereld',
  phases=['Voorstellen maken','Voorstellen aanpassen','Stemmen','Vervolg'], left='nog 5 dagen',
  fact='Aandeel van de bevolking met veilig drinkwater', world='Wereld', ghana='Ghana', src7='Bron: WHO/UNICEF JMP, via Our World in Data',
  disc='Discussie', amara='In Ghana is het aandeel met veilig drinkwater sterk gestegen. Kleine projecten in dorpen werken goed.',
  lucas='Geld alleen is niet genoeg. Vaak gaat het mis bij het onderhoud van de pompen.', agree='Eens', disagree='Oneens',
  prop='Voorstel 1: een gezamenlijk fonds voor drinkwaterprojecten', body='Alle leden betalen mee naar draagkracht.', adjust='Aanpassen', support='Steun',
  ins=' Een deel van het geld gaat naar onderhoud en het opleiden van lokale vakmensen.',
  vote='Stemming', vfor='Voor', vagainst='Tegen', vabst='Onthouding', saved='✓ Je stem is opgeslagen',
  res='Uitslag: aangenomen', pctfor='voor', mm1='Het manifest · nieuwe versie', mm2='Een Globale Unie', mi10='+ Fonds voor drinkwaterprojecten',
  follow='Vervolg', f1='Krantenartikel over het drinkwaterfonds', f2='Vraag in het parlement over het voorstel',
  pairs=[['Weinig kennis','of','Expert'],['17','of','90+'],['Enthousiast','of','Twijfels']], btn='Denk mee'),
'en': dict(ru='Russia', eu='Europe', us='US', un='UN Security Council', unsub='often deadlocked',
  h2a='A new power bloc', h2b='of democracies that work well', cap='Country list from the manifesto (invited countries)', land='Country', src2='Measured by independent institutes',
  pills=['democracy','human rights','low corruption','legal order','a safe and liveable world'],
  chart='Share of the world economy (2025)', eu27='EU', l27='27 countries', eup='EU with partners', l54='54 countries', vs='US', china='China', src34='Source: IMF World Economic Outlook, October 2025',
  words=['South','east','north','and west'],
  t5a='Not through force', t5b='but through attraction', t5c='Global Union',
  t6b='an open think tank', kn6='+ your knowledge and ideas',
  nav=['Have your say','Manifesto','FAQ','About'], issue='How do we make sure there is enough clean drinking water?', by='raised by @amara · For everyone · World',
  phases=['Making proposals','Adjust the proposals','Voting','Follow-up'], left='5 days left',
  fact='Share of the population with safe drinking water', world='World', ghana='Ghana', src7='Source: WHO/UNICEF JMP, via Our World in Data',
  disc='Discussion', amara='In Ghana the share with safe drinking water has risen sharply. Small projects in villages work well.',
  lucas='Money alone is not enough. Things often go wrong with the maintenance of the pumps.', agree='Agree', disagree='Disagree',
  prop='Proposal 1: a joint fund for drinking water projects', body='All members contribute according to their means.', adjust='Adjust', support='Support',
  ins=' Part of the money goes to maintenance and to training local technicians.',
  vote='Vote', vfor='For', vagainst='Against', vabst='Abstain', saved='✓ Your vote has been saved',
  res='Result: adopted', pctfor='for', mm1='The manifesto · new version', mm2='A Global Union', mi10='+ Fund for drinking water projects',
  follow='Follow-up', f1='Newspaper article about the drinking water fund', f2='Question in parliament about the proposal',
  pairs=[['Little knowledge','or','Expert'],['17','or','90+'],['Excited','or','Doubts']], btn='Have your say'),
'de': dict(ru='Russland', eu='Europa', us='USA', un='UN-Sicherheitsrat', unsub='oft blockiert',
  h2a='Ein neuer Machtblock', h2b='aus Demokratien, die gut funktionieren', cap='Länderliste aus dem Manifest (eingeladene Länder)', land='Land', src2='Gemessen von unabhängigen Instituten',
  pills=['Demokratie','Menschenrechte','wenig Korruption','Rechtsordnung','eine sichere und lebenswerte Welt'],
  chart='Anteil an der Weltwirtschaft (2025)', eu27='EU', l27='27 Länder', eup='EU mit Partnern', l54='54 Länder', vs='USA', china='China', src34='Quelle: IMF World Economic Outlook, Oktober 2025',
  words=['Süden','Osten','Norden','und Westen'],
  t5a='Nicht durch Zwang', t5b='sondern durch Anziehungskraft', t5c='Global Union',
  t6b='eine offene Denkfabrik', kn6='+ dein Wissen und deine Ideen',
  nav=['Denk mit','Manifest','FAQ','Über uns'], issue='Wie sorgen wir gemeinsam für genug sauberes Trinkwasser?', by='eingebracht von @amara · Für alle · Welt',
  phases=['Vorschläge machen','Vorschläge anpassen','Abstimmung','Weiteres Vorgehen'], left='noch 5 Tage',
  fact='Anteil der Bevölkerung mit sicherem Trinkwasser', world='Welt', ghana='Ghana', src7='Quelle: WHO/UNICEF JMP, über Our World in Data',
  disc='Diskussion', amara='In Ghana ist der Anteil mit sicherem Trinkwasser stark gestiegen. Kleine Projekte in Dörfern funktionieren gut.',
  lucas='Geld allein reicht nicht. Oft hapert es an der Wartung der Pumpen.', agree='Zustimmen', disagree='Nicht zustimmen',
  prop='Vorschlag 1: ein gemeinsamer Fonds für Trinkwasserprojekte', body='Alle Mitglieder zahlen nach ihren Möglichkeiten ein.', adjust='Anpassen', support='Unterstützung',
  ins=' Ein Teil des Geldes geht in die Wartung und in die Ausbildung lokaler Fachkräfte.',
  vote='Abstimmung', vfor='Dafür', vagainst='Dagegen', vabst='Enthaltung', saved='✓ Deine Stimme wurde gespeichert',
  res='Ergebnis: angenommen', pctfor='dafür', mm1='Das Manifest · neue Version', mm2='Eine Global Union', mi10='+ Fonds für Trinkwasserprojekte',
  follow='Weiteres Vorgehen', f1='Zeitungsartikel über den Trinkwasserfonds', f2='Anfrage im Parlament zum Vorschlag',
  pairs=[['Wenig Wissen','oder','Vom Fach'],['17','oder','90+'],['Begeistert','oder','Zweifel']], btn='Denk mit'),
'es': dict(ru='Rusia', eu='Europa', us='EE. UU.', un='Consejo de Seguridad de la ONU', unsub='a menudo bloqueado',
  h2a='Un nuevo bloque de poder', h2b='de democracias que funcionan bien', cap='Lista de países del manifiesto (países invitados)', land='País', src2='Medido por institutos independientes',
  pills=['democracia','derechos humanos','poca corrupción','orden jurídico','un mundo seguro y habitable'],
  chart='Peso en la economía mundial (2025)', eu27='UE', l27='27 países', eup='UE con socios', l54='54 países', vs='EE. UU.', china='China', src34='Fuente: FMI, World Economic Outlook, octubre de 2025',
  words=['Sur','este','norte','y oeste'],
  t5a='No por la fuerza', t5b='sino por atracción', t5c='Global Union',
  t6b='un laboratorio de ideas abierto', kn6='+ tus conocimientos e ideas',
  nav=['Piensa con nosotros','Manifiesto','FAQ','Quiénes somos'], issue='¿Cómo garantizamos juntos suficiente agua potable limpia?', by='planteada por @amara · Para todos · Mundo',
  phases=['Hacer propuestas','Ajustar las propuestas','Votación','Seguimiento'], left='quedan 5 días',
  fact='Porcentaje de la población con agua potable segura', world='Mundo', ghana='Ghana', src7='Fuente: OMS/UNICEF JMP, vía Our World in Data',
  disc='Debate', amara='En Ghana, el porcentaje con agua potable segura ha subido mucho. Los proyectos pequeños en los pueblos funcionan bien.',
  lucas='El dinero solo no basta. A menudo falla el mantenimiento de las bombas.', agree='De acuerdo', disagree='En desacuerdo',
  prop='Propuesta 1: un fondo común para proyectos de agua potable', body='Todos los miembros contribuyen según sus posibilidades.', adjust='Ajustar', support='Apoyo',
  ins=' Una parte del dinero se destina al mantenimiento y a formar a técnicos locales.',
  vote='Votación', vfor='A favor', vagainst='En contra', vabst='Abstención', saved='✓ Tu voto se ha guardado',
  res='Resultado: aprobada', pctfor='a favor', mm1='El manifiesto · nueva versión', mm2='Una Global Union', mi10='+ Fondo para proyectos de agua potable',
  follow='Seguimiento', f1='Artículo de prensa sobre el fondo de agua potable', f2='Pregunta en el parlamento sobre la propuesta',
  pairs=[['Poco saber','o','Especialista'],['17','o','90+'],['Entusiasmo','o','Dudas']], btn='Piensa con nosotros'),
'fr': dict(ru='Russie', eu='Europe', us='États-Unis', un="Conseil de sécurité de l'ONU", unsub='souvent bloqué',
  h2a='Un nouveau bloc de puissance', h2b='de démocraties qui fonctionnent bien', cap='Liste des pays du manifeste (pays invités)', land='Pays', src2='Mesuré par des instituts indépendants',
  pills=['démocratie','droits humains','peu de corruption','ordre juridique','un monde sûr et vivable'],
  chart="Part de l'économie mondiale (2025)", eu27='UE', l27='27 pays', eup='UE et partenaires', l54='54 pays', vs='États-Unis', china='Chine', src34='Source'+NB+': FMI, World Economic Outlook, octobre 2025',
  words=['Sud','est','nord','et ouest'],
  t5a='Non par la contrainte', t5b="mais par l'attraction", t5c='Global Union',
  t6b="un laboratoire d'idées ouvert", kn6='+ vos connaissances et vos idées',
  nav=['Réfléchissez avec nous','Manifeste','FAQ','À propos'], issue="Comment garantir ensemble assez d'eau potable propre"+NB+'?', by='proposé par @amara · Pour tous · Monde',
  phases=['Faire des propositions','Ajuster les propositions','Vote','Suivi'], left='encore 5 jours',
  fact="Part de la population ayant une eau potable sûre", world='Monde', ghana='Ghana', src7='Source'+NB+': OMS/UNICEF JMP, via Our World in Data',
  disc='Débat', amara="Au Ghana, la part ayant une eau potable sûre a fortement augmenté. Les petits projets dans les villages fonctionnent bien.",
  lucas="L'argent ne suffit pas. Souvent, c'est l'entretien des pompes qui pose problème.", agree="D'accord", disagree="Pas d'accord",
  prop="Proposition 1"+NB+": un fonds commun pour des projets d'eau potable", body='Tous les membres contribuent selon leurs moyens.', adjust='Ajuster', support='Soutien',
  ins=" Une partie de l'argent va à l'entretien et à la formation de techniciens locaux.",
  vote='Vote', vfor='Pour', vagainst='Contre', vabst='Abstention', saved='✓ Votre vote est enregistré',
  res='Résultat'+NB+': adoptée', pctfor='pour', mm1='Le manifeste · nouvelle version', mm2='Une Global Union', mi10="+ Fonds pour des projets d'eau potable",
  follow='Suivi', f1="Article de presse sur le fonds pour l'eau potable", f2='Question au parlement sur la proposition',
  pairs=[['Peu de connaissances','ou','Spécialiste'],['17','ou','90+'],['Enthousiasme','ou','Doutes']], btn='Réfléchissez avec nous'),
}

# anchors per part: list of (NL time, {lang: keyword}) ; keyword found sequentially in that language's text
A = {
1: [(2.02, dict(en='Russia', de='Russland', es='Rusia', fr='La Russie')),
    (4.06, dict(en='The United States', de='Auf die', es='Estados Unidos', fr='Les États-Unis')),
    (6.3, dict(en='reliable', de='Verlass', es='fiable', fr='fiable')),
    (8.21, dict(en='And the UN', de='Und der', es='Y el Consejo', fr='Et le Conseil')),
    (9.5, dict(en='deadlocked', de='blockiert', es='bloqueado', fr='bloqué'))],
2: [(2.92, dict(en='Of democracies', de='Aus Demokratien', es='De democracias', fr='De démocraties')),
    (5.14, dict(en='Countries that score', de='Länder, die bei', es='Países con', fr='Des pays qui obtiennent')),
    (6.3, dict(en='democracy and', de='Demokratie und', es='democracia y', fr='démocratie et')),
    (7.3, dict(en='human rights', de='Menschenrechten', es='derechos humanos', fr='droits humains')),
    (8.85, dict(en='corruption', de='Korruption', es='corrupción', fr='corruption')),
    (10.07, dict(en='Independent institutes', de='Das messen', es='Lo miden', fr='Des instituts')),
    (12.52, dict(en='Countries that respect', de='Länder, die die', es='Países que respetan', fr='Des pays qui respectent')),
    (14.0, dict(en='legal order', de='Rechtsordnung', es='orden jurídico', fr='ordre juridique')),
    (17.0, dict(en='safe and', de='sichere', es='seguro', fr='sûr'))],
3: [(1.79, dict(en='Countries that together', de='Länder, die zusammen', es='Países que juntos', fr='Des pays qui, ensemble')),
    (5.43, dict(en='In twenty', de='Zweitausend', es='En dos mil', fr='En deux mille')),
    (7.25, dict(en='the EU and', de='die EU und', es='la UE y', fr="l'UE et")),
    (7.75, dict(en='Canada formed', de='Kanada', es='Canadá', fr='le Canada')),
    (9.61, dict(en='Large or small', de='Groß oder', es='Grande o', fr='Grand ou')),
    (13.67, dict(en='South', de='Süden', es='Sur,', fr='Sud,')),
    (14.2, dict(en='east', de='Osten', es='este', fr='est,')),
    (14.85, dict(en='north', de='Norden', es='norte', fr='nord')),
    (15.35, dict(en='and west', de='und Westen', es='y oeste', fr='et ouest'))],
4: [(1.88, dict(en='The EU alone', de='Die EU allein', es='La UE sola', fr="L'UE seule")),
    (5.78, dict(en='With countries', de='Mit Ländern', es='Con países', fr='Avec des pays')),
    (6.70, dict(en='United Kingdom', de='Vereinigten Königreich', es='Reino Unido', fr='Royaume-Uni')),
    (8.56, dict(en='Japan', de='Japan', es='Japón', fr='le Japon')),
    (8.96, dict(en='Canada', de='Kanada', es='Canadá', fr='le Canada')),
    (9.55, dict(en='Chile', de='Chile', es='Chile', fr='le Chili')),
    (9.95, dict(en='Ghana', de='Ghana', es='Ghana', fr='le Ghana')),
    (10.54, dict(en='Australia', de='Australien', es='Australia', fr="l'Australie")),
    (12.61, dict(en='More than', de='Mehr als', es='Más que', fr='Plus que'))],
5: [(1.2, dict(en='but through', de='sondern', es='sino', fr="mais par")),
    (3.05, dict(en='Countries in Eastern', de='Länder in Osteuropa', es='Países de Europa', fr="Des pays d'Europe")),
    (7.27, dict(en='That can', de='Das geht', es='Eso también', fr="C'est possible")),
    (8.82, dict(en='With a Global', de='Mit einer', es='Con una', fr='Avec une'))],
6: [(1.2, dict(en='open think tank', de='offene Denkfabrik', es='laboratorio de ideas', fr="laboratoire d'idées")),
    (2.96, dict(en='There is', de='Es gibt', es='Hay un', fr='Il existe')),
    (4.63, dict(en='our plan', de='unseren Plan', es='nuestro plan', fr='notre plan')),
    (5.73, dict(en='We are making', de='Den machen', es='Lo mejoramos', fr="Nous l'améliorons")),
    (7.3, dict(en='knowledge', de='Wissen', es='conocimientos', fr='connaissances'))],
7: [(1.51, dict(en='in fixed', de='in festen', es='en fases', fr='en phases')),
    (3.09, dict(en='First', de='Zuerst', es='Primero', fr="D'abord")),
    (6.55, dict(en='talk about', de='sprechen', es='hablamos', fr='nous en discutons')),
    (8.0, dict(en='make proposals', de='machen Vorschläge', es='hacemos propuestas', fr='nous faisons'))],
8: [(1.85, dict(en='with what', de='mit dem', es='con lo que', fr='avec ce que'))],
9: [],
10: [(2.03, dict(en='What is adopted', de='Was angenommen', es='Lo que se', fr='Ce qui est')),
     (4.4, dict(en='new manifesto', de='neues Manifest', es='nuevo manifiesto', fr='nouveau manifeste')),
     (5.46, dict(en='After that', de='Danach kannst', es='Luego puedes', fr='Vous pouvez')),
     (7.07, dict(en='media', de='Medien', es='medios', fr='médias')),
     (7.97, dict(en='politicians', de='Politik', es='política', fr='responsables'))],
11: [(1.76, dict(en='or are you', de='oder bist', es='o eres', fr='ou vous êtes')),
     (2.3, dict(en='expert', de='vom Fach', es='especialista', fr='spécialiste')),
     (3.47, dict(en='Just', de='Gerade', es='Acabas', fr='Tout juste')),
     (4.46, dict(en='or in your', de='oder schon', es='o tienes', fr='ou plus')),
     (4.75, dict(en='nineties', de='neunzig', es='noventa', fr='quatre-vingt')),
     (5.9, dict(en='Excited', de='Begeistert', es='Te entusiasma', fr='Cette idée')),
     (7.57, dict(en='or do you', de='oder hast', es='o tienes', fr='ou vous avez')),
     (7.85, dict(en='doubts', de='Zweifel', es='dudas', fr='doutes')),
     (9.07, dict(en='Everyone', de='Alle sind', es='Todo el mundo', fr='Tout le monde')),
     (10.36, dict(en='Have your say', de='Denk mit', es='Piensa', fr='Réfléchissez'))],
}
# NL part durations (the reference timing of the animation)
NL_DUR = {1:10.684,2:18.68,3:15.96,4:14.289,5:10.188,6:8.907,7:8.96,8:3.395,9:0.992,10:9.404,11:11.076}

def speech(path):
    o = subprocess.run(['ffmpeg','-i',path,'-af','silencedetect=noise=-40dB:d=0.12','-f','null','-'],capture_output=True,text=True).stderr
    dur = float(subprocess.check_output(['ffprobe','-v','error','-show_entries','format=duration','-of','csv=p=0',path]))
    ss = [float(x) for x in re.findall(r'silence_start: ([\d.]+)', o)]
    se = [float(x) for x in re.findall(r'silence_end: ([\d.]+)', o)]
    sil = list(zip(ss, se + [dur]*(len(ss)-len(se))))
    iv = []; t = 0.0
    for a, b in sil:
        if a > t + 0.01: iv.append((t, a))
        t = b
    if t < dur - 0.01: iv.append((t, dur))
    return iv, dur

def char_time(text, idx, iv):
    """map a character index to a time: proportional over speech time, snapped to a speech start if close"""
    total = sum(b - a for a, b in iv)
    pos = idx / max(1, len(text)) * total
    for a, b in iv:
        if pos <= b - a:
            t = a + pos
            break
        pos -= b - a
    else:
        t = iv[-1][1]
    # snap to the start of a speech interval when the keyword starts a clause
    if idx == 0 or text[idx-2:idx].strip() in '.,:;?!' and text[idx-2:idx].strip():
        best = min(iv, key=lambda x: abs(x[0] - t))
        if abs(best[0] - t) < 0.8: t = best[0]
    return t

def anchors(lang, part, text, path):
    iv, dur = speech(path)
    pairs = [(0.0, 0.0)]
    pos = 0
    for nl_t, kw in A[part]:
        k = kw[lang]
        i = text.find(k, pos)
        if i < 0: raise SystemExit(f'{lang} part {part}: keyword {k!r} not found after {pos}')
        pos = i + len(k)
        pairs.append((round(char_time(text, i, iv), 3), nl_t))
    pairs.append((round(dur, 3), NL_DUR[part]))
    # keep monotone
    out = [pairs[0]]
    for p in pairs[1:]:
        if p[0] > out[-1][0] + 0.05 and p[1] > out[-1][1]: out.append(p)
    return out
