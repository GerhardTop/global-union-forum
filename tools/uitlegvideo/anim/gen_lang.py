import json,sys
sys.path.insert(0,'/home/claude/video/full')
import langdata as LD
S=json.load(open('/home/claude/video/script_talen.json'))
CN={'nl':dict(GB='Verenigd Koninkrijk',JP='Japan',CA='Canada',CL='Chili',GH='Ghana',AU='Australië'),
'en':dict(GB='United Kingdom',JP='Japan',CA='Canada',CL='Chile',GH='Ghana',AU='Australia'),
'de':dict(GB='Vereinigtes Königreich',JP='Japan',CA='Kanada',CL='Chile',GH='Ghana',AU='Australien'),
'es':dict(GB='Reino Unido',JP='Japón',CA='Canadá',CL='Chile',GH='Ghana',AU='Australia'),
'fr':dict(GB='Royaume-Uni',JP='Japon',CA='Canada',CL='Chili',GH='Ghana',AU='Australie')}
P7={'en':[[0,0],[2.19,1.51],[3.79,3.09],[7.35,6.55],[8.6,8.0],[9.6,8.96]],
'de':[[0,0],[2.39,1.51],[3.8,3.09],[7.45,6.55],[8.6,8.0],[9.84,8.96]],
'es':[[0,0],[1.0,1.51],[2.19,3.09],[5.31,6.55],[8.4,8.0],[9.67,8.96]],
'fr':[[0,0],[2.46,1.51],[3.6,3.09],[7.49,6.55],[8.41,8.0],[10.54,8.96]]}
for l in ['nl','en','de','es','fr']:
    W={}
    if l!='nl':
        for p in range(1,12):
            W[p]=LD.anchors(l,p,S[l][p-1],f'/home/claude/video/audio_talen/{l}/beeld{p:02d}.mp3')
        W[7]=P7[l]
    open(f'/home/claude/video/full/lang_{l}.js','w').write('window.LANG='+json.dumps(l)+';window.STR='+json.dumps(LD.STR[l],ensure_ascii=False)+';window.WARP='+json.dumps(W)+';window.COUNTRY='+json.dumps(CN[l],ensure_ascii=False)+';window.MANIF='+json.dumps(f'site/manif_{l}.png')+';')
