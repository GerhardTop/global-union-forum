// node join_fields.js BASE_URL : the username and the confirm field in the
// browser (docs/design/aanmelden.html), per language and width, as JSON.
// For /aanmelden and /kies-gebruikersnaam: after sending with an empty name,
// with a wrong format and after typing again, the error text and whether the
// hint shows; on /aanmelden also the confirm field (empty, different) and the
// widths of the username box, its hint and the form field.
const { launch } = require('./launch');
const [base] = process.argv.slice(2);

(async () => {
  const browser = await launch();
  const out = {};
  const user = page => page.evaluate(() => {
    const err = document.getElementById('usernameError'), hint = document.getElementById('usernameHint');
    const shown = el => getComputedStyle(el).display !== 'none';
    return { error: shown(err) ? err.textContent.trim() : null, hint: shown(hint), focus: document.activeElement.id };
  });
  const send = page => page.click('form button[type=submit]');
  for (const [width, tag] of [[1280, 'desktop'], [390, 'phone']]) {
    for (const lang of ['en', 'nl', 'de', 'es', 'fr']) {
      const context = await browser.newContext({ viewport: { width, height: 900 } });
      const page = await context.newPage();
      await page.goto(`${base}/lang/${lang}`, { waitUntil: 'load' });
      await page.goto(`${base}/aanmelden`, { waitUntil: 'load' });
      const r = { start: await user(page) };
      await send(page);
      r.empty = await user(page);
      await page.fill('#username', 'a!');
      await send(page);
      r.format = await user(page);
      await page.fill('#username', 'good_name');
      r.typing = await user(page);
      const confirm = () => page.evaluate(() => {
        const el = document.getElementById('pwMismatchError');
        return getComputedStyle(el).display === 'none' ? null : el.textContent.trim();
      });
      r.confirmEmpty = await confirm();
      await page.fill('#password', 'Sterk1!ww');
      await page.fill('#password_confirm', 'Sterk1!xx');
      await send(page);
      r.confirmDifferent = await confirm();
      r.widths = await page.evaluate(() => {
        const w = id => Math.round(document.getElementById(id).getBoundingClientRect().width);
        const field = document.getElementById('username').closest('.gu-join__field');
        return { input: w('username'), hint: w('usernameHint'), field: Math.round(field.getBoundingClientRect().width),
                 pwWrap: Math.round(document.getElementById('password').closest('.gu-pw-wrap').getBoundingClientRect().width),
                 pwHint: w('pwHint'),
                 overflow: document.documentElement.scrollWidth > document.documentElement.clientWidth };
      });
      // After signing up with Google.
      await context.clearCookies();
      await page.goto(`${base}/_as_google?lang=${lang}`, { waitUntil: 'load' });
      const k = { start: await user(page) };
      await send(page);
      k.empty = await user(page);
      await page.fill('#username', 'a!');
      await send(page);
      k.format = await user(page);
      await page.fill('#username', 'good_name');
      k.typing = await user(page);
      k.overflow = await page.evaluate(() => document.documentElement.scrollWidth > document.documentElement.clientWidth);
      out[`${lang}-${tag}`] = { aanmelden: r, kies: k };
      await context.close();
    }
  }
  console.log(JSON.stringify(out));
  await browser.close();
})().catch(e => { console.error(e); process.exit(1); });
