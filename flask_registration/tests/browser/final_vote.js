// node final_vote.js BASE_URL WIDTH LANG[,LANG...] [PATH...] : FINAL_VOTE_PHASE at one width, as JSON.
// The phase bar with six phases in every language (also with all phases open on a phone),
// the planning that follows the checkbox with the keyboard, adjusting and voting, and
// nothing wider than the screen. With paths: only the phase bar of those pages.
const { launch } = require('./launch');
const [base, widthArg, langs, ...paths] = process.argv.slice(2);
const width = Number(widthArg);

(async () => {
  const browser = await launch();
  const out = { bars: {}, overflow: {} };
  const page = await (await browser.newContext({ viewport: { width, height: 900 } })).newPage();
  const go = path => page.goto(base + path, { waitUntil: 'load' });
  const measure = async name => {
    await page.addStyleTag({ content: 'html, body { overflow-x: visible !important; }' });
    out.overflow[name] = await page.evaluate(() => document.documentElement.scrollWidth);
  };
  const bar = async name => {
    const toggle = page.locator('.gu-phasebar__toggle');
    if (await toggle.count() && await toggle.isVisible()) await toggle.click();
    out.bars[name] = await page.evaluate(w => {
      const steps = [...document.querySelectorAll('.gu-phasebar__step')];
      const titles = steps.map(s => s.querySelector('.gu-proposal-steps__title'));
      const cut = titles.filter(t => t.scrollWidth > t.clientWidth + 1 && getComputedStyle(t).display !== 'inline')
        .map(t => t.textContent);
      // No label runs into the next phase or past the screen.
      const boxes = titles.map(t => { const r = document.createRange(); r.selectNode(t.firstChild); /* without the hidden state */ return r.getBoundingClientRect(); });
      const clash = [];
      boxes.forEach((a, i) => {
        if (a.right > w + 0.5) clash.push(`${titles[i].textContent} past the screen`);
        boxes.slice(i + 1).forEach((b, j) => {
          if (a.left < b.right - 1 && b.left < a.right - 1 && a.top < b.bottom - 1 && b.top < a.bottom - 1)
            clash.push(`${titles[i].textContent} / ${titles[i + 1 + j].textContent}`);
        });
      });
      return { steps: steps.length, cut, clash };
    }, width);
  };
  if (paths.length) {
    for (const lang of langs.split(',')) {
      await go(`/lang/${lang}`);
      for (const path of paths) { await go(path); await bar(`${lang} ${path}`); await measure(`${lang} ${path}`); }
    }
    console.log(JSON.stringify(out));
    return browser.close();
  }
  await go('/_as_admin');
  const at = await (await page.request.get(base + '/_final_vote')).json();
  for (const lang of langs.split(',')) {
    await go(`/lang/${lang}`);
    for (const path of [at.summary.issue, at.vote.proposal, at.event]) {
      await go(path); await bar(`${lang} ${path}`); await measure(`${lang} ${path}`);
    }
    await go('/gesprekken/nieuw');
    await go(at.confirm);
    await measure(`${lang} confirm`);
  }
  await go('/lang/nl');

  // The planning follows the checkbox, with the keyboard.
  await go('/gesprekken/nieuw');
  const rows = () => page.evaluate(() => [...document.querySelectorAll('.gu-schedule__row')]
    .filter(r => r.offsetParent !== null).map(r => r.querySelector('label').textContent));
  const box = page.locator('input[name=final_vote]');
  await box.focus();
  if (await box.isChecked()) await page.keyboard.press('Space');
  out.without = await rows();
  await page.keyboard.press('Space');
  out.with = await rows();
  out.labelled = await page.evaluate(() => [...document.querySelectorAll('.gu-schedule__row input')]
    .every(i => i.getAttribute('aria-label') || document.querySelector(`label[for="${i.id}"]`)));

  // The maker adjusts; no vote yet.
  await go(at.summary.proposal);
  out.summary = { adjust: await page.locator('.gu-pv__revisebtn').isVisible(), vote: await page.locator('#stemming').count() };
  await page.locator('.gu-pv__revisebtn').focus();
  await page.keyboard.press('Enter');
  out.summary.form = await page.locator('#bijstellen form').isVisible();
  await measure('adjusting');
  // The final vote: the block, and no adjusting.
  await go(at.vote.proposal);
  out.vote = { adjust: await page.locator('.gu-pv__revisebtn').count(), heading: await page.locator('#voteTitle').textContent() };
  await measure('voting');
  await go(at.confirm);
  out.confirm = await page.locator('main, .gu-forum').first().innerText();
  await measure('confirm');
  console.log(JSON.stringify(out));
  await browser.close();
})().catch(e => { console.error(e); process.exit(1); });
