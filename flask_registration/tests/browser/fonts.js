// node fonts.js BASE_URL : Inter loads from the site itself (static/fonts),
// as JSON: the font faces the page uses, the font files it fetched, any
// request to Google Fonts, and whether text with accents (de, es, fr, pl) is set
// in Inter and not in a system font.
const { launch } = require('./launch');
const [base] = process.argv.slice(2);

(async () => {
  const browser = await launch();
  const page = await (await browser.newContext({ viewport: { width: 1280, height: 900 } })).newPage();
  const requests = [];
  page.on('request', r => requests.push(r.url()));
  const out = {};
  for (const lang of ['fr', 'de']) {
    await page.goto(`${base}/lang/${lang}`, { waitUntil: 'load' });
    await page.goto(`${base}/`, { waitUntil: 'networkidle' });
    await page.evaluate(() => document.fonts.ready);
    out[lang] = await page.evaluate(async () => {
      const sample = 'Éléphant à Zürich, ¿Señor? ŒŸ ő ą ć ę ł ń ó ś ź ż Ą Ć Ę Ł Ń Ó Ś Ź Ż';
      // Loads the faces for these letters (both files); empty when none is Inter.
      const used = await document.fonts.load('400 16px Inter', sample);
      const faces = Array.from(document.fonts).filter(f => f.family.replace(/['"]/g, '') === 'Inter');
      return {
        loaded: faces.filter(f => f.status === 'loaded').length,
        used: used.length,
        // True only when every face these letters need is loaded.
        check: document.fonts.check('400 16px Inter', sample),
        family: getComputedStyle(document.body).fontFamily,
      };
    });
  }
  out.fontFiles = [...new Set(requests.filter(u => /\.woff2(\?|$)/.test(u)).map(u => new URL(u).pathname))].sort();
  out.google = requests.filter(u => /fonts\.(googleapis|gstatic)\.com/.test(u));
  console.log(JSON.stringify(out));
  await browser.close();
})().catch(e => { console.error(e); process.exit(1); });
