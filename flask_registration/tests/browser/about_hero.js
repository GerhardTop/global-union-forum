// The top of the page About of Wikipolitics: per width whether the photos are
// next to the text, and the heights of both. Usage: node about_hero.js <base> <lang> <width>...
const { launch } = require('./launch');

(async () => {
  const [base, lang, ...widths] = process.argv.slice(2);
  const browser = await launch();
  try {
    const page = await browser.newPage();
    await page.goto(`${base}/lang/${lang}`);
    await page.goto(`${base}/about`);
    await page.evaluate(() => document.fonts.ready);
    const result = {};
    for (const width of widths) {
      await page.setViewportSize({ width: Number(width), height: 900 });
      result[width] = await page.evaluate(() => {
        const box = (name) => document.querySelector(name).getBoundingClientRect();
        const text = box('.wp-about__herotext');
        const photos = box('.wp-about__photos');
        const bubbles = [...document.querySelectorAll('.wp-about__bubble')].map((b) => b.getBoundingClientRect());
        return {
          beside: photos.left >= text.right,
          text: text.height,
          photos: Math.max(...bubbles.map((b) => b.bottom)) - Math.min(...bubbles.map((b) => b.top)),
        };
      });
    }
    console.log(JSON.stringify(result));
  } finally {
    await browser.close();
  }
})().catch((error) => { console.error(error); process.exit(1); });
