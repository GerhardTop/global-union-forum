import json,re,subprocess,sys,os,wave
import numpy as np
T=json.load(open('talen.json'));NL=T['nl'];FILMS=[('home',0,6),('over',6,5),('vraag',11,5)]
SR=48000
def laad(f):
    r=subprocess.run(['ffmpeg','-v','error','-i',f,'-ac','1','-ar',str(SR),'-f','f32le','-'],capture_output=True).stdout
    return np.frombuffer(r,np.float32).copy()
def env(x,h=480):
    n=len(x)//h;e=np.sqrt((x[:n*h].reshape(n,h)**2).mean(1)+1e-12);return 20*np.log10(np.convolve(e,np.ones(3)/3,'same')+1e-9)
def stil(db,th,d):
    q=db<th;o=[];i=0
    while i<len(q):
        if q[i]:
            j=i
            while j<len(q) and q[j]: j+=1
            if (j-i)*.01>=d:o.append((i*.01,j*.01))
            i=j
        else:i+=1
    return o
zin=lambda s:[(m.start()+len(m[0])-len(m[0].lstrip()),m.end()) for m in re.finditer(r'[^.?!。？！]+[.?!。？！]+',s)]
alles={}
for L in sys.argv[1:]:
    x=laad(f'stem/{L}.mp3');db=env(x);piek=np.percentile(db,95)
    for th in (22,18,15,12,10):
        s=[p for p in stil(db,piek-th,.45) if p[0]>.5 and p[1]<len(x)/SR-.3]
        s=sorted(s,key=lambda p:p[0]-p[1]);
        if len(s)>=16 and (s[14][1]-s[14][0])-(s[15][1]-s[15][0])>.12: break
    k=sorted(s[:15]);print(L,'drempel',th,'pauzes',round(min(b-a for a,b in k),2),'volgende',round(s[15][1]-s[15][0],2) if len(s)>15 else '-')
    g=[0]+[(a+b)/2 for a,b in k]+[len(x)/SR]
    delen=[]
    for i in range(16):
        y=x[int(g[i]*SR):int(g[i+1]*SR)];d=env(y);v=np.where(d>piek-24)[0];a=max(0,v[0]*.01-.06);b=min(len(y)/SR,v[-1]*.01+.16)
        y=y[int(a*SR):int(b*SR)].copy();n=int(.03*SR);y[:n]*=np.linspace(0,1,n);y[-n:]*=np.linspace(1,0,n);delen.append(y)
    r=np.sqrt(np.concatenate(delen).__pow__(2).mean());dicht=[len(a)/len(y)*SR for a,y in zip(T[L],delen)];print('  tekens/s',[round(c,1) for c in dicht])
    os.makedirs(f'uitvoer/{L}',exist_ok=True);tl={}
    for f,o,n in FILMS:
        t=0;sc=[];spoor=[]
        for i in range(n):
            y=delen[o+i];txt=T[L][o+i];z=zin(txt);d=env(y);dur=len(y)/SR
            st=[p for p in stil(d,piek-20,.1) if p[0]>.15 and p[1]<dur-.15];w=np.ones(int(dur*100)+1)
            for a,b in st:w[int(a*100):int(b*100)]=0
            cs=np.cumsum(w)/w.sum();tijd=lambda c:float(np.searchsorted(cs,c/len(txt))*.01)
            grens=[0]
            for a,_ in z[1:]:
                g0=tijd(a);kand=[p for p in st if abs((p[0]+p[1])/2-g0)<1.4 and p[1]>grens[-1]+.35]
                p=max(kand,key=lambda p:(p[1]-p[0])-.28*abs((p[0]+p[1])/2-g0)) if kand else (g0-.05,g0)
                grens.append(p[1]);z_=p
                sc_end=p[0]
                if len(grens)>1: eind.append(p[0]) if len(grens)>2 else None
                if len(grens)==2: eind=[p[0]]
            ein=(eind if len(z)>1 else [])+[dur]
            v=.7 if i==0 else .35;staart=3.3 if i==n-1 else .55
            if f=='home' and i==3: v,staart=.6,max(.55,4.3-.6-dur)
            D=round((v+dur+staart)*30)/30
            sc.append(dict(text=NL[o+i],start=round(t,4),voice=v,d=round(dur,3),D=round(D,4),z=[[round(a,2),round(b,2)] for a,b in zip(grens,ein)],zin=[txt[a:b].strip() for a,b in z]))
            spoor.append((t+v,y));t+=D
        tot=round(t*30)/30;tr=np.zeros(int(tot*SR)+1,np.float32)
        for a,y in spoor:tr[int(a*SR):int(a*SR)+len(y)]+=y[:max(0,len(tr)-int(a*SR))]
        tr.tofile('/tmp/t.f32');m=subprocess.run(f'ffmpeg -hide_banner -f f32le -ar {SR} -ac 1 -i /tmp/t.f32 -af loudnorm=print_format=json -f null -',shell=True,capture_output=True,text=True).stderr
        lu=float(re.search(r'"input_i" : "([-0-9.]+)',m)[1]);tp=float(re.search(r'"input_tp" : "([-0-9.]+)',m)[1]);gain=-20-lu
        subprocess.run(f'ffmpeg -y -v error -f f32le -ar {SR} -ac 1 -i /tmp/t.f32 -af volume={gain}dB,alimiter=limit=0.82:attack=3:release=60:level=disabled,aresample=44100 -ac 2 -c:a aac -b:a 160k uitvoer/{L}/{f}.m4a',shell=True,check=True)
        tl[f]=dict(scenes=sc,total=tot);print('  ',f,round(tot,1),'s, volume',round(lu+gain,1))
        ts=lambda t:f'{int(t//60):02d}:{t%60:06.3f}'
        vtt='WEBVTT\n\n';
        for s in sc:
            for i,((a,b),q) in enumerate(zip(s['z'],s['zin'])):
                e=s['start']+s['voice']+b+(.15 if i==len(s['z'])-1 else 0);vtt+=f"{ts(s['start']+s['voice']+a)} --> {ts(e)}\n{q}\n\n"
        open(f'uitvoer/{L}/{f}.vtt','w').write(vtt)
        json.dump(dict(duration=round(tot,1),minutes=max(1,round(tot/60)),transcript=T[L][o:o+n]),open(f'uitvoer/{L}/{f}.json','w'),ensure_ascii=False,indent=1)
    alles[L]=tl;open(f'tijd_{L}.js','w').write('window.TL='+json.dumps(tl,ensure_ascii=False)+';')
