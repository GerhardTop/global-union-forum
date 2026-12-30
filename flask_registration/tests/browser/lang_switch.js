// node lang_switch.js BASE_URL : the language choice with every language of the
// register switched on (serve_demo.py with GUF_ALL_LANGUAGES=1), at 320 and 1280
// pixels, as JSON per width: the page width, the number of languages in the open
// menu of the header (desktop dropdown or the one in the mobile menu), the items
// of that menu, of the footer (visitor) and of the profile (member) that stick
// out of the viewport, and the page width of the profile.
const { launch } = require('./launch');
const [base] = process.argv.slice(2);

const outside = width => sel => Array.from(document.querySelectorAll(sel))
  .filter(el => el.getClientRects().length)
  .map(el => el.getBoundingClientRect())
  .filter(r => r.left < -0.5 || r.right > width + 0.5)
  .length;

(async () => {
  const browser = await launch();
  const out = {};
  for (const width of [320, 1280]) {
    const page = await (await browser.newContext({ viewport: { width, height: 900 } })).newPage();
    await page.goto(`${base}/lang/ja`);
    await page.goto(`${base}/`, { waitUntil: 'networkidle' });
    await page.addStyleTag({ content: 'html, body { overflow-x: visible !important; }' });
    const row = {};
    row.html = await page.evaluate(() => document.documentElement.scrollWidth);
    if (await page.isVisible('#langDdBtn')) {
      await page.click('#langDdBtn');
      row.menu = '.gu-lang-dd__item';
    } else {
      await page.click('#navBurger');
      await page.click('#navLangBtn');
      row.menu = '.gu-header__nav-lang-item';
    }
    row.menuItems = await page.evaluate(sel => Array.from(document.querySelectorAll(sel))
      .filter(el => el.getClientRects().length).length, row.menu);
    row.menuOutside = await page.evaluate(`(${outside.toString()})(${width})('${row.menu}')`);
    row.footerItems = await page.evaluate(() => document.querySelectorAll('.gu-footer__lang a').length);
    row.footerOutside = await page.evaluate(`(${outside.toString()})(${width})('.gu-footer__lang a')`);
    await page.goto(`${base}/_as_admin?lang=ja`);
    await page.goto(`${base}/profile`, { waitUntil: 'networkidle' });
    await page.addStyleTag({ content: 'html, body { overflow-x: visible !important; }' });
    row.profileHtml = await page.evaluate(() => document.documentElement.scrollWidth);
    row.profileItems = await page.evaluate(() => document.querySelectorAll('.gu-lang-switch__btn').length);
    row.profileOutside = await page.evaluate(`(${outside.toString()})(${width})('.gu-lang-switch__btn')`);
    out[width] = row;
  }
  console.log(JSON.stringify(out));
  await browser.close();
})().catch(e => { console.error(e); process.exit(1); });
