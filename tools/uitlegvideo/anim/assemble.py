import json,sys,subprocess,os,re
sys.path.insert(0,'/home/claude/video/full')
import langdata as LD
L=sys.argv[1];F='/home/claude/video/full';AU=f'/home/claude/video/audio_talen/{L}'
TL=json.load(open(f'{F}/timeline_{L}.json'));A={int(k):v for k,v in TL['A'].items()};TOTAL=TL['TOTAL']
S=json.load(open('/home/claude/video/script_talen.json'))[L]
OUT=f'/home/claude/video/pakket/app/static/video/uitleg';os.makedirs(OUT,exist_ok=True)
PD=f'{F}/parts_{L}'
def run(c):subprocess.run(c,check=True)
# video
open(f'{PD}/list.txt','w').write(''.join(f"file '{PD}/{g[0]}.mp4'\n" for g in TL['G']))
run(['ffmpeg','-y','-loglevel','error','-f','concat','-safe','0','-i',f'{PD}/list.txt','-c','copy',f'{PD}/silent.mp4'])
# voice
ins=[];fl=[]
for i in range(1,12):
    ins+=['-i',f'{AU}/beeld{i:02d}.mp3'];ms=int(round(A[i]*1000));fl.append(f'[{i-1}]adelay={ms}|{ms}[a{i}]')
fl.append(''.join(f'[a{i}]' for i in range(1,12))+f'amix=inputs=11:normalize=0,apad,atrim=0:{TOTAL}[o]')
run(['ffmpeg','-y','-loglevel','error']+ins+['-filter_complex',';'.join(fl),'-map','[o]','-c:a','aac','-b:a','160k',f'{PD}/voice.m4a'])
run(['ffmpeg','-y','-loglevel','error','-i',f'{PD}/silent.mp4','-i',f'{PD}/voice.m4a','-map','0:v','-map','1:a','-c:v','copy','-c:a','copy','-shortest','-movflags','+faststart',f'{OUT}/{L}.mp4'])
# captions
def ts(t):m=int(t//60);return f'{m:02d}:{t-60*m:06.3f}'
cues=[]
for i in range(1,12):
    text=S[i-1];iv,dur=LD.speech(f'{AU}/beeld{i:02d}.mp3')
    sents=[m for m in re.finditer(r'[^.?!]+[.?!]+',text)]
    starts=[LD.char_time(text,m.start()+(len(m.group())-len(m.group().lstrip())),iv) for m in sents]
    starts[0]=iv[0][0]
    for k,m in enumerate(sents):
        st=starts[k];nx=starts[k+1] if k+1<len(sents) else dur+1
        en=max([b for a,b in iv if b<=nx+0.01 and b>st] or [min(nx,dur)])
        cues.append((A[i]+st,A[i]+en,m.group().strip()))
v='WEBVTT\n\n'+''.join(f'{ts(a)} --> {ts(b)}\n{t}\n\n' for a,b,t in cues)
open(f'{OUT}/{L}.vtt','w').write(v)
dur=float(subprocess.check_output(['ffprobe','-v','error','-show_entries','format=duration','-of','csv=p=0',f'{OUT}/{L}.mp4']))
join=[g for g in TL['G'] if g[0]=='sc6'][0][1]
json.dump({'duration':round(dur,1),'minutes':max(1,round(dur/60)),'join_at':round(join,1),'join_minutes':max(1,round(join/60)),'transcript':S},open(f'{OUT}/{L}.json','w'),ensure_ascii=False,indent=1)
# poster of the issue page: language time whose warped time is 8.7 in part 7
a=json.loads(re.search(r'window\.WARP=(\{.*?\});window\.COUNTRY',open(f'{F}/lang_{L}.js').read()).group(1))['7']
for k in range(1,len(a)):
    if a[k][1]>=8.7: x0,y0=a[k-1];x1,y1=a[k];t=x0+(8.7-y0)*(x1-x0)/(y1-y0);break
run(['ffmpeg','-y','-loglevel','error','-ss',str(A[7]+t),'-i',f'{OUT}/{L}.mp4','-frames:v','1','-q:v','3',f'{OUT}/poster_vraagstuk_{L}.jpg'])
print(L,round(dur,1),len(cues),'cues','poster at',round(A[7]+t,2))
