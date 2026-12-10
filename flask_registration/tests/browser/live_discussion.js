// node live_discussion.js BASE_URL : the live discussion (step 1t2, B) in a
// real browser, as JSON. The clock of the page is faked, the answers of
// /forum/<id>/live are stubbed: first 304, then a tree with a new contribution
// at the bottom, a reply under the first reaction, a changed agree count and
// one contribution less. Measures how often the page asks: active (5 s),
// hidden (never), back on the tab (at once), idle (30 s), active again.
const { chromium } = require('playwright');
const [base] = process.argv.slice(2);
const sleep = ms => new Promise(r => setTimeout(r, ms));

(async () => {
  const browser = await chromium.launch();
  const page = await (await browser.newContext({ viewport: { width: 1000, height: 500 } })).newPage();
  await page.goto(`${base}/_as_admin?lang=nl`);
  // A paused clock: the page's timers run only when the script moves the time on.
  const t0 = Date.now();
  await page.clock.install({ time: t0 });
  await page.clock.pauseAt(t0 + 1000);
  let asked = 0, reply = null;
  await page.route(url => url.pathname.startsWith('/forum/') && url.pathname.endsWith('/live'), route => {
    asked += 1;
    if (!reply) return route.fulfill({ status: 304, headers: { ETag: '"zelfde"' } });
    const body = JSON.stringify(reply);
    reply = null;
    return route.fulfill({ status: 200, contentType: 'application/json', headers: { ETag: '"nieuw"' }, body });
  });
  await page.goto(`${base}/_discussion?sorteer=tijd`, { waitUntil: 'load' });
  const out = { url: page.url(), live: await page.evaluate(() => !!document.querySelector('.gu-thread[data-live-url]')) };

  async function tick(ms) { await page.clock.runFor(ms); await sleep(400); }

  // Active (the page just loaded): one question after 5 seconds, not before.
  await tick(4500);
  out.before5 = asked;
  await tick(800);
  out.after5 = asked;

  // A tree as the server would send it: built from the page itself.
  const built = await page.evaluate(() => {
    const tree = document.querySelector('.gu-thread');
    const order = Array.from(tree.querySelectorAll('.gu-node')).map(n => n.id);
    const t = tree.cloneNode(true);
    const tops = Array.from(t.children).filter(n => n.classList.contains('gu-node'));
    const node = (id, level, text) => {
      const d = document.createElement('div');
      d.className = 'gu-node gu-node--l' + level;
      d.id = 'node-' + id;
      d.innerHTML = '<article class="gu-post" id="post-' + id + '"><p>' + text + '</p></article>';
      return d;
    };
    t.appendChild(node(900001, 1, 'Nieuw onderaan'));
    // A reply under the first reaction (its branch comes along when it had none).
    const first = tops[0];
    let box = first.querySelector(':scope > .gu-node__branch > .gu-node__children');
    if (!box) {
      const branch = document.createElement('div');
      branch.className = 'gu-node__branch';
      branch.innerHTML = '<div class="gu-node__children" id="replies-' + first.id.replace('node-', '') + '"></div>';
      first.appendChild(branch);
      box = branch.firstChild;
    }
    box.appendChild(node(900002, 2, 'Antwoord bovenaan'));
    // Agree on the last reaction becomes 42; the second reaction is gone (a moderator hid it).
    const last = tops[tops.length - 1];
    const count = last.querySelector(':scope > article .gu-stance__count');
    if (count) count.textContent = '42';
    const removed = tops.length > 2 ? tops[1].id : null;
    if (removed) tops[1].remove();
    return { html: t.outerHTML, order, removed, first: first.id, last: last.id, counted: !!count };
  });
  out.built = { removed: built.removed, counted: built.counted, order: built.order };

  // Scrolled down: the last reaction is in view, the new reply comes above it.
  const before = await page.evaluate(id => {
    const a = document.querySelector('#' + id + ' > article');
    a.scrollIntoView({ block: 'center' });
    return a.getBoundingClientRect().top;
  }, built.last);
  reply = { html: built.html, announce: '2 nieuwe reacties' };
  await tick(5300);
  out.applied = await page.evaluate(([b, removed, first, last]) => {
    const tree = document.querySelector('.gu-thread');
    const order = Array.from(tree.querySelectorAll('.gu-node')).map(n => n.id);
    const lastArticle = document.querySelector('#' + last + ' > article');
    const count = lastArticle.querySelector('.gu-stance__count');
    const tops = Array.from(tree.children).filter(n => n.classList.contains('gu-node')).map(n => n.id);
    return {
      order,
      tops,
      replyUnderFirst: !!document.querySelector('#' + first + ' #node-900002'),
      removedGone: removed ? !document.getElementById(removed) : true,
      count: count ? count.textContent : null,
      shift: Math.round(lastArticle.getBoundingClientRect().top - b),
      announce: (document.getElementById('discussionLive') || {}).textContent,
    };
  }, [before, built.removed, built.first, built.last]);

  // A hidden tab asks nothing; back on the tab it asks at once.
  await page.evaluate(() => {
    Object.defineProperty(document, 'visibilityState', { configurable: true, get: () => 'hidden' });
    document.dispatchEvent(new Event('visibilitychange'));
  });
  let start = asked;
  await tick(130000);
  out.hidden = asked - start;
  await page.evaluate(() => {
    Object.defineProperty(document, 'visibilityState', { configurable: true, get: () => 'visible' });
    document.dispatchEvent(new Event('visibilitychange'));
  });
  await sleep(400);
  out.back = asked - start;

  // Idle (no scroll, key or click for over 2 minutes): every 30 seconds.
  start = asked;
  await tick(25000);
  out.idle25 = asked - start;
  await tick(6000);
  out.idle31 = asked - start;

  // Active again (a key): within 5 seconds.
  start = asked;
  await page.keyboard.press('Shift');
  await tick(5300);
  out.active = asked - start;

  console.log(JSON.stringify(out));
  await browser.close();
})().catch(e => { console.error(e); process.exit(1); });
