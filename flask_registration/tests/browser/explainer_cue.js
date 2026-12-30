// node explainer_cue.js BASE_URL : the subtitle of the explainer video
// (explainer.js) in a real browser, as JSON. So that the test does not depend
// on the video codecs of the browser, the mp4 is answered with a small WebM
// of 1.2 seconds that the browser records itself (canvas and MediaRecorder);
// the real Dutch track stays, and its first cue (0.6 to 2.29 seconds) is the
// sentence. 1) The sentence appears under the video. 2) Mode 'disabled' hides
// the block. 3) After closing and opening again it stays off. 4) Mode
// 'showing' brings the sentence back. 5) The small button opens and closes the
// written-out text (aria-expanded follows); closing the window folds it. 6) A
// change to picture in picture (webkitpresentationmodechanged, as on iOS) asks
// for 'inline' once and takes is-fullscreen away.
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

  out.pip = await page.evaluate(() => {
    const video = document.querySelector('#guExplainer video');
    let mode = 'fullscreen'; const asked = [];
    Object.defineProperty(video, 'webkitPresentationMode', { configurable: true, get: () => mode });
    video.webkitSetPresentationMode = m => { asked.push(m); };   // the browser keeps it: no loop
    video.dispatchEvent(new Event('webkitpresentationmodechanged'));
    const fullscreenClass = video.classList.contains('is-fullscreen');
    mode = 'picture-in-picture';
    video.dispatchEvent(new Event('webkitpresentationmodechanged'));
    video.dispatchEvent(new Event('webkitpresentationmodechanged'));
    return { fullscreenClass, asked, after: video.classList.contains('is-fullscreen') };
  });

  console.log(JSON.stringify(out));
  await browser.close();
})();
