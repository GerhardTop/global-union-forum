// node scorecard.js BASE_URL LANG [SCREENSHOT_FOLDER]: the scorecard on
// /manifest and the country overview from 320 to 1280 pixels, as JSON: per page and
// width the problems found (empty is good), and the sorting of the new columns.
const { launch } = require('./launch');
const [base, lang, shots] = process.argv.slice(2);
// 1001: the smallest width with the table of the country overview.
const WIDTHS = { '/manifest': [320, 375, 700, 1024, 1280], '/manifest/landen': [320, 375, 700, 1001, 1024, 1280] };

const check = ([lang, width]) => {
  const problems = [];
  const visible = el => el.getClientRects().length > 0;
  if (document.documentElement.scrollWidth > width) problems.push(`page is ${document.documentElement.scrollWidth} wide`);
  document.querySelectorAll('.gu-wet-table-wrap, .gu-landen-table th, .gu-landen-table tr:nth-child(-n+40) td, .gu-landen-card__details').forEach(el => {
    if (visible(el) && el.scrollWidth > el.clientWidth + 1) problems.push(`${el.className || el.tagName} overflows: ${el.textContent.trim().slice(0, 40)}`);
  });
  if (lang !== 'ja') {   // Japanese has no spaces: a line may break inside a word
    document.querySelectorAll('.gu-wet-table th, .gu-landen-table th, .gu-landen-card__label').forEach(th => {
      if (!visible(th)) return;
      const walker = document.createTreeWalker(th, NodeFilter.SHOW_TEXT);
      while (walker.nextNode()) {
        for (const word of walker.currentNode.data.matchAll(/[^\s-]+/g)) {
          const range = document.createRange();
          range.setStart(walker.currentNode, word.index);
          range.setEnd(walker.currentNode, word.index + word[0].length);
          const tops = new Set([...range.getClientRects()].map(r => Math.round(r.top)));
          if (tops.size > 1) problems.push(`broken word: ${word[0]}`);
        }
      }
    });
  }
  const dates = document.querySelector('.gu-manifest__metaDates');
  if (dates) {
    const range = document.createRange();
    range.selectNodeContents(dates);
    const boxes = [...range.getClientRects()].filter(r => r.width > 0);
    if (boxes.some(r => r.left < 0 || r.right > width)) problems.push('the dates run outside the screen');
    const bottoms = boxes.map(r => r.bottom).sort((a, b) => a - b);
    const lines = bottoms.filter((b, i) => i === 0 || b - bottoms[i - 1] > 8).length;
    if (lines < 1 || lines > 2) problems.push(`the dates take ${lines} lines`);
  }
  const surcharge = document.getElementById('surcharge');
  if (surcharge && !visible(surcharge)) problems.push('the heading of the surcharge is not visible');
  const table = document.querySelector('.gu-landen-table');
  if (table) {
    const cards = document.querySelector('.gu-landen-card');
    if (visible(table) === visible(cards)) problems.push('table and cards: not exactly one of them');
    if (visible(cards)) {
      const card = document.querySelector('.gu-landen-card');
      const lefts = new Set([...card.querySelectorAll('.gu-landen-card__label + span')].map(s => Math.round(s.getBoundingClientRect().left)));
      if (lefts.size !== 1) problems.push(`values of a card start at ${[...lefts]}`);
    }
  }
  return [...new Set(problems)];
};

(async () => {
  const browser = await launch();
  const out = { problems: {}, sort: {} };
  const page = await (await browser.newContext({ viewport: { width: 1280, height: 900 } })).newPage();
  await page.goto(`${base}/lang/${lang}`);
  for (const path of Object.keys(WIDTHS)) {
    await page.goto(base + path);
    await page.addStyleTag({ content: 'html, body { overflow-x: visible !important; }' });
    await page.evaluate(() => { document.querySelectorAll('.gu-landen-card').forEach((c, i) => { c.open = i < 20; }); });
    for (const width of WIDTHS[path]) {
      await page.setViewportSize({ width, height: 900 });
      const problems = await page.evaluate(check, [lang, width]);
      if (problems.length) out.problems[`${path} ${width}`] = problems;
      if (shots) {
        if (path === '/manifest') await page.locator('.gu-manifest__hero').screenshot({ path: `${shots}/h-${lang}-${width}.png` });
        if (path === '/manifest') await page.locator('.gu-wet-table-wrap').first().screenshot({ path: `${shots}/m-${lang}-${width}.png` });
        else {
          await page.evaluate(() => window.scrollTo(0, 0));
          await page.screenshot({ path: `${shots}/l-${lang}-${width}.png`, fullPage: true, clip: { x: 0, y: 0, width, height: 1300 } });
        }
      }
    }
  }
  for (const key of ['climate', 'icc', 'tariff']) {
    out.sort[key] = [];
    for (let i = 0; i < 2; i++) {
      await page.click(`th[data-sort-key="${key}"]`);
      out.sort[key].push(await page.$$eval(`[data-sort-cell="${key}"]`, cells => cells.map(c => Number(c.dataset.sortValue))));
    }
  }
  console.log(JSON.stringify(out));
  await browser.close();
})();
