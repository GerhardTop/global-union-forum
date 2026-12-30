// node explainer_cue.js BASE_URL : the subtitle of the explainer video
// (explainer.js) in a real browser, as JSON. So that the test does not depend
// on the video codecs of the browser, the mp4 is answered with a small WebM
// of 1.2 seconds that the browser records itself (canvas and MediaRecorder);
// the real Dutch track stays, and its first cue (0.6 to 2.29 seconds) is the
// sentence. 1) The sentence appears under the video. 2) Mode 'disabled' hides
// the block. 3) After closing and opening again it stays off. 4) Mode
// 'showing' brings the sentence back. 5) The small button opens and closes the
// written-out text (aria-expanded follows); closing the window folds it. 6) With
// the text open and the window scrolled to the bottom, the top row stays at the
// top: the cross is visible and can be clicked, the first line was not behind
// the row (desktop, an upright and a sideways phone). 7) Picture in picture as
// on iOS, with a stand-in webkitSetPresentationMode that (a) works at once, (b)
// ignores the first two calls, (c) never works, and (d) the window closed while
// the tries run.
const { launch } = require('./launch');
const [base] = process.argv.slice(2);
const SENTENCE = 'De wereld verandert snel.';

(async () => {
  const browser = await launch();
  const page = await (await browser.newContext({ viewport: { width: 1440, height: 900 } })).newPage();
  await page.goto(`${base}/lang/nl`);
  const webm = Buffer.from(await page.evaluate(async () => {
    const canvas = document.createElement('canvas'); canvas.width = 64; canvas.height = 36;
    const g = canvas.getContext('2d');
    const recorder = new MediaRecorder(canvas.captureStream(25), { mimeType: 'video/webm' });
    const parts = []; recorder.ondataavailable = e => parts.push(e.data);
    const done = new Promise(resolve => { recorder.onstop = resolve; });
    recorder.start();
    const start = performance.now();
    await new Promise(resolve => { (function draw() {
      g.fillStyle = `hsl(${(performance.now() - start) / 4}, 60%, 50%)`; g.fillRect(0, 0, 64, 36);
      if (performance.now() - start < 1200) requestAnimationFrame(draw); else resolve();
    })(); });
    recorder.stop(); await done;
    const bytes = new Uint8Array(await new Blob(parts, { type: 'video/webm' }).arrayBuffer());
    let text = ''; for (const b of bytes) text += String.fromCharCode(b);
    return btoa(text);
  }), 'base64');
  await page.route('**/*.mp4*', route => route.fulfill({ status: 200, contentType: 'video/webm', body: webm }));
  await page.goto(`${base}/`, { waitUntil: 'networkidle' });

  const state = () => page.evaluate(() => {
    const video = document.querySelector('#guExplainer video');
    const cue = document.querySelector('#guExplainer .gu-video__cue');
    const v = video.getBoundingClientRect(), c = cue.getBoundingClientRect();
    return {
      mode: video.textTracks[0].mode, hidden: cue.hidden, display: getComputedStyle(cue).display,
      text: cue.textContent, underVideo: c.top >= v.bottom, height: Math.round(c.height),
    };
  });

  const out = {};
  await page.click('.gu-hero__video');
  out.opened = await state();
  await page.waitForFunction(s => document.querySelector('#guExplainer .gu-video__cue').textContent === s, SENTENCE);
  out.shown = await state();

  await page.evaluate(() => { document.querySelector('#guExplainer video').textTracks[0].mode = 'disabled'; });
  await page.waitForFunction(() => document.querySelector('#guExplainer .gu-video__cue').hidden);
  out.off = await state();

  await page.click('#guExplainer .gu-modal__close');
  await page.click('.gu-hero__video');
  await page.waitForTimeout(300);
  out.reopened = await state();

  await page.evaluate(() => { document.querySelector('#guExplainer video').textTracks[0].mode = 'showing'; });
  await page.waitForFunction(s => document.querySelector('#guExplainer .gu-video__cue').textContent === s, SENTENCE);
  out.on = await state();

  const textState = () => page.evaluate(() => ({
    expanded: document.querySelector('#guExplainer .gu-video__textbtn').getAttribute('aria-expanded'),
    hidden: document.getElementById('guExplainerText').hidden,
  }));
  await page.click('#guExplainer .gu-video__textbtn');
  out.textOpen = await textState();
  await page.click('#guExplainer .gu-video__textbtn');
  out.textClosed = await textState();
  await page.click('#guExplainer .gu-video__textbtn');
  await page.click('#guExplainer .gu-modal__close');
  await page.click('.gu-hero__video');
  out.textAfterReopen = await textState();

  const sticky = async (width, height) => {
    await page.setViewportSize({ width, height });
    await page.click('#guExplainer .gu-video__textbtn');
    await page.waitForTimeout(900);   // the smooth scroll
    const r = await page.evaluate(() => {
      const modal = document.querySelector('#guExplainer .gu-modal');
      const row = modal.querySelector('.gu-video__top').getBoundingClientRect();
      const first = document.querySelector('#guExplainerText p').getBoundingClientRect();
      const firstFree = first.top >= row.bottom;
      modal.scrollTop = modal.scrollHeight;
      const close = modal.querySelector('.gu-modal__close'), c = close.getBoundingClientRect();
      const m = modal.getBoundingClientRect(), top = modal.querySelector('.gu-video__top').getBoundingClientRect();
      return {
        scrolled: modal.scrollTop > 0, firstFree, rowAtTop: Math.abs(top.top - m.top) < 1,
        closeOnTop: document.elementFromPoint(c.left + c.width / 2, c.top + c.height / 2) === close,
        bandIsRow: modal.querySelector('.gu-video__top').contains(document.elementFromPoint(m.left + m.width / 2, m.top + 1)),
        closeInView: c.top >= m.top && c.bottom <= m.bottom,
      };
    });
    await page.click('#guExplainer .gu-modal__close');
    r.closed = await page.evaluate(() => document.getElementById('guExplainer').hidden);
    await page.click('.gu-hero__video');
    return r;
  };
  out.sticky = [await sticky(1440, 900), await sticky(390, 664), await sticky(844, 340)];
  await page.setViewportSize({ width: 1440, height: 900 });

  // ignore: how many calls the stand-in ignores before it works. Returns a function that reads
  // what happened.
  const pip = (ignore, closeDuring) => page.evaluate(([ignore, closeDuring]) => {
    const video = document.querySelector('#guExplainer video');
    let mode = 'fullscreen', paused = false, plays = 0; const asked = [];
    Object.defineProperty(video, 'webkitPresentationMode', { configurable: true, get: () => mode });
    Object.defineProperty(video, 'paused', { configurable: true, get: () => paused });
    video.play = () => { plays++; paused = false; return Promise.resolve(); };
    video.pause = () => { paused = true; };
    video.webkitSetPresentationMode = m => {
      asked.push(m);
      if (asked.length <= ignore) return;
      setTimeout(() => {   // back inline; iOS pauses the video on the way
        mode = m; paused = true; video.dispatchEvent(new Event('webkitpresentationmodechanged'));
      }, 0);
    };
    video.dispatchEvent(new Event('webkitpresentationmodechanged'));
    const fullscreenClass = video.classList.contains('is-fullscreen');
    mode = 'picture-in-picture';
    video.dispatchEvent(new Event('webkitpresentationmodechanged'));
    video.dispatchEvent(new Event('webkitpresentationmodechanged'));   // no second series
    if (closeDuring) document.querySelector('#guExplainer .gu-modal__close').click();
    window.__pipRead = () => ({
      fullscreenClass, asked: asked.length, mode, plays, paused,
      after: video.classList.contains('is-fullscreen'),
    });
  }, [ignore, closeDuring]);
  const read = () => page.evaluate(() => window.__pipRead());

  out.pip = {};
  await pip(0, false); await page.waitForTimeout(4000); out.pip.atOnce = await read();
  await pip(2, false); await page.waitForTimeout(4000); out.pip.third = await read();
  await pip(Infinity, false); await page.waitForTimeout(4000); out.pip.never = await read();
  await page.waitForTimeout(2000); out.pip.neverLater = await read();
  await pip(2, true); await page.waitForTimeout(4000); out.pip.closed = await read();

  console.log(JSON.stringify(out));
  await browser.close();
})();
