// The explainer videos of Wikipolitics in a real browser, as JSON. Usage: node wp_videos.js <base>.
// The mp4 files are answered with nothing: this is about which window opens with which files, not
// about playing. Per page every opener is used with the keyboard and with a click on its poster.
const { launch } = require('./launch');

(async () => {
  const [base] = process.argv.slice(2);
  const browser = await launch();
  const out = { windows: {}, widths: {}, pointer: {} };
  const context = await browser.newContext({ viewport: { width: 1280, height: 900 } });
  const page = await context.newPage();
  const asked = [];
  await page.route('**/*.mp4*', (route) => { asked.push(new URL(route.request().url()).pathname); route.abort(); });
  await page.goto(`${base}/lang/nl`);

  const state = () => page.evaluate(() => {
    const open = [...document.querySelectorAll('[role=dialog][id^=guExplainer]')].filter((d) => !d.hidden);
    const path = (url) => url && new URL(url, location.href).pathname.split('/uitleg/')[1];
    return open.map((d) => {
      const video = d.querySelector('video');
      const button = d.querySelector('.gu-video__textbtn');
      button.click();
      const text = document.getElementById(button.getAttribute('aria-controls'));
      return {
        id: d.id, name: d.getAttribute('aria-label'), video: path(video.getAttribute('src')), poster: path(video.poster),
        track: path(d.querySelector('track').src), mode: video.textTracks[0].mode, text: !text.hidden && d.contains(text) && text.textContent,
        autoplay: video.autoplay,
      };
    });
  });

  for (const path of ['/', '/about', '/_vraagstuk/1']) {
    await page.goto(base + path);
    const links = page.locator('[data-explainer]');
    const found = [];
    for (let i = 0; i < await links.count(); i++) {
      const link = links.nth(i);
      const before = asked.length;
      await link.focus();
      await page.keyboard.press('Enter');
      const byKey = await state();
      await page.keyboard.press('Escape');
      const back = await link.evaluate((el) => document.activeElement === el);
      // A click in the middle of the poster (on an issue there is none: on the link itself).
      const poster = page.locator('.wp-video__poster').nth(i);
      const target = await page.locator('.wp-video__poster').count() ? poster : link;
      await target.scrollIntoViewIfNeeded();
      const box = await target.boundingBox();
      await page.mouse.click(box.x + box.width / 2, box.y + box.height / 2);
      const byClick = await state();
      await page.keyboard.press('Escape');
      found.push({ byKey, back, byClick, askedBefore: before });
    }
    out.windows[path] = found;
  }

  // Subtitles turned off in one window stay off in the other.
  await page.goto(`${base}/about`);
  await page.locator('[data-explainer]').nth(0).click();
  await page.evaluate(() => { document.querySelector('#guExplainer-over video').textTracks[0].mode = 'disabled'; });
  await page.keyboard.press('Escape');
  await page.locator('[data-explainer]').nth(1).click();
  await page.waitForTimeout(200);
  out.subtitlesOff = (await state()).map((w) => [w.id, w.mode]);

  // The pointer of the block under the phase bar stands under the current phase.
  for (const width of [800, 1024, 1280]) {
    await page.setViewportSize({ width, height: 900 });
    await page.goto(`${base}/_vraagstuk/1`);
    out.pointer[width] = await page.evaluate(() => {
      const mid = (s) => { const b = document.querySelector(s).getBoundingClientRect(); return b.width ? b.left + b.width / 2 : null; };
      const arrow = mid('.gu-guide__pointer');
      return arrow === null ? null : Math.round(Math.abs(arrow - mid('.gu-phasebar__step.is-current .gu-phasebar__icon')));
    });
  }

  // Narrow: the poster above the text, no sideways scroll.
  for (const width of [320, 390, 768]) {
    await page.setViewportSize({ width, height: 844 });
    for (const path of ['/', '/about']) {
      await page.goto(base + path);
      out.widths[`${width} ${path}`] = await page.evaluate(() => {
        const cards = [...document.querySelectorAll('.wp-video')].map((c) => {
          const p = c.querySelector('.wp-video__poster').getBoundingClientRect();
          const t = c.querySelector('.wp-video__text').getBoundingClientRect();
          const s = getComputedStyle(c);
          const inner = c.clientWidth - parseFloat(s.paddingLeft) - parseFloat(s.paddingRight);
          return { above: p.bottom <= t.top, full: Math.abs(p.width - inner) <= 1 };
        });
        const over = document.querySelector('.wp-about__video');
        if (over) {
          const o = over.getBoundingClientRect(), t = document.querySelector('.wp-about__whytext').getBoundingClientRect();
          cards.push({ above: o.bottom <= t.top, full: Math.abs(o.width - t.width) <= 1 });
        }
        return { page: document.documentElement.scrollWidth, cards };
      });
    }
  }
  console.log(JSON.stringify(out));
  await browser.close();
})().catch((error) => { console.error(error); process.exit(1); });
