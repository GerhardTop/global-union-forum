import subprocess,json,sys,os,time
from playwright.sync_api import sync_playwright
LANG=os.environ.get('VLANG','nl');SUF='' if LANG=='nl' else '_'+LANG
TL=json.load(open('/home/claude/video/full/timeline'+SUF+'.json'));FPS=30
only=sys.argv[1:]
PD='/home/claude/video/full/parts'+SUF
os.makedirs(PD,exist_ok=True)
with sync_playwright() as p:
    b=p.chromium.launch(executable_path='/usr/bin/google-chrome')
    pg=b.new_page(viewport={'width':1280,'height':720})
    pg.goto('file:///home/claude/video/full/index.html?lang='+LANG); pg.wait_for_timeout(800)
    for name,s,e in TL['G']:
        if only and name not in only: continue
        t0=time.time()
        f0=round(s*FPS); f1=round(e*FPS)
        tmp=f'{PD}/{name}.tmp.mp4'
        ff=subprocess.Popen(['ffmpeg','-y','-loglevel','error','-f','image2pipe','-framerate',str(FPS),'-c:v','mjpeg','-i','-','-c:v','libx264','-preset','veryfast','-crf','18','-pix_fmt','yuv420p','-r',str(FPS),tmp],stdin=subprocess.PIPE)
        for i in range(f0,f1):
            pg.evaluate(f'render({i/FPS})')
            ff.stdin.write(pg.screenshot(type='jpeg',quality=92))
        ff.stdin.close(); rc=ff.wait()
        if rc==0: os.replace(tmp,f'{PD}/{name}.mp4')
        print(name,f1-f0,'frames',round(time.time()-t0,1),'s rc',rc,flush=True)
    b.close()
