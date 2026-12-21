// node pw_toggle.js BASE_URL : the eye button in the password field of the
// login page, per language, as JSON: [aria-label, aria-pressed, input type]
// before a click, after one click and after a second click.
const { launch } = require('./launch');
const [base] = process.argv.slice(2);

(async () => {
  const browser = await launch();
  const page = await (await browser.newContext({ viewport: { width: 1280, height: 900 } })).newPage();
  const state = () => page.evaluate(() => {
    const btn = document.querySelector('.gu-pw-toggle');
    const input = btn.closest('.gu-pw-wrap').querySelector('input');
    return [btn.getAttribute('aria-label'), btn.getAttribute('aria-pressed'), input.type];
  });
  const out = {};
  for (const lang of ['en', 'nl', 'de', 'es', 'fr']) {
    await page.goto(`${base}/lang/${lang}`, { waitUntil: 'load' });
    await page.goto(`${base}/login`, { waitUntil: 'load' });
    const steps = [await state()];
    for (let i = 0; i < 2; i++) {
      await page.click('.gu-pw-toggle');
      steps.push(await state());
    }
    out[lang] = steps;
  }
  console.log(JSON.stringify(out));
  await browser.close();
})().catch(e => { console.error(e); process.exit(1); });
