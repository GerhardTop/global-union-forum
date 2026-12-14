import sys,os
LANG=os.environ.get('VLANG','nl')
from playwright.sync_api import sync_playwright
ts=[float(x) for x in sys.argv[1:]]
with sync_playwright() as p:
    b=p.chromium.launch(executable_path='/usr/bin/google-chrome')
    pg=b.new_page(viewport={'width':1280,'height':720})
    msgs=[]
    pg.on('console',lambda m: msgs.append(m.text)); pg.on('pageerror',lambda e: msgs.append('ERR '+str(e)))
    pg.goto('file:///home/claude/video/full/index.html?lang='+LANG); pg.wait_for_timeout(800)
    for t in ts:
        pg.evaluate(f'render({t})')
        pg.screenshot(path=f'/home/claude/video/full/st_{LANG}_{t:06.2f}.jpg',type='jpeg',quality=80)
    print('\n'.join(msgs[:10]))
    b.close()
