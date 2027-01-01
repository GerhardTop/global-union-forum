import subprocess,sys,os
from playwright.sync_api import sync_playwright
L,f=sys.argv[1:3];H=720;page=f'film_{L}.html';out=f'uitvoer/{L}/{f}_stil'
open(page,'w').write(open('film.html').read().replace('tijd.js',f'tijd_{L}.js'))
with sync_playwright() as p:
    b=p.chromium.launch(executable_path='/usr/bin/google-chrome');g=b.new_page(viewport={'width':1280,'height':H})
    g.on('pageerror',lambda e:print('ERR',e));g.goto(f'file:///home/claude/wpvideo/{page}');g.wait_for_timeout(500)
    n=round(g.evaluate(f'TL.{f}.total')*30)
    q=subprocess.Popen(f'ffmpeg -y -loglevel error -f image2pipe -framerate 30 -c:v mjpeg -i - -c:v libx264 -preset veryfast -crf 19 -pix_fmt yuv420p -movflags +faststart {out}.tmp.mp4'.split(),stdin=subprocess.PIPE)
    for i in range(n): g.evaluate(f"void teken('{f}',{i/30})");q.stdin.write(g.screenshot(type='jpeg',quality=92))
    q.stdin.close();assert q.wait()==0;os.replace(out+'.tmp.mp4',out+'.mp4');subprocess.run(f'ffmpeg -y -v error -i {out}.mp4 -i uitvoer/{L}/{f}.m4a -map 0:v -map 1:a -c copy -shortest -movflags +faststart uitvoer/{L}/{f}.mp4',shell=True,check=True);os.remove(out+'.mp4');print('klaar',L,f,n)
