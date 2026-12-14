import json, subprocess, sys
LANG = sys.argv[1] if len(sys.argv) > 1 else 'nl'
AUD = '/home/claude/video/audio_nl/beeld%02d.mp3' if LANG == 'nl' else '/home/claude/video/audio_talen/' + LANG + '/beeld%02d.mp3'
def dur(i):
    return float(subprocess.check_output(['ffprobe','-v','error','-show_entries','format=duration','-of','csv=p=0',AUD % i]))
d = {i: dur(i) for i in range(1, 12)}
A = {}; G = []
t = 0.0
def group(name, start, end):
    G.append([name, round(start,3), round(end,3)])
# 1
s=t; A[1]=s+0.6; t=A[1]+d[1]+0.6; group('sc1',s,t)
s=t; A[2]=s+0.3; t=A[2]+d[2]+0.5; group('sc2',s,t)
s=t; A[3]=s+0.3; A[4]=A[3]+d[3]+0.64; t=A[4]+d[4]+1.3; group('sc34',s,t)
s=t; A[5]=s+0.3; t=A[5]+d[5]+0.8; group('sc5',s,t)
s=t; A[6]=s+0.3; t=A[6]+d[6]+0.5; group('sc6',s,t)
s=t; A[7]=s+0.3; A[8]=A[7]+d[7]+2.5; A[9]=A[8]+d[8]+2.5; A[10]=A[9]+d[9]+2.5; t=A[10]+d[10]+2.5; group('scS',s,t)
s=t; A[11]=s+0.3; t=A[11]+d[11]+2.8; group('sc11',s,t)
TOTAL = round(t, 3)
A = {k: round(v, 3) for k, v in A.items()}
suf = '' if LANG == 'nl' else '_' + LANG
json.dump({'A': A, 'G': G, 'TOTAL': TOTAL, 'd': d}, open('/home/claude/video/full/timeline' + suf + '.json', 'w'), indent=1)
open('/home/claude/video/full/timeline' + suf + '.js', 'w').write('window.TL=' + json.dumps({'A': A, 'G': G, 'TOTAL': TOTAL}) + ';')
print(A, TOTAL); print(G)
