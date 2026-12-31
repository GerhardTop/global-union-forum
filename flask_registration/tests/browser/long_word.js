// node long_word.js BASE_URL LANG WIDTH PATH... : per path, at WIDTH pixels, the
// page width and every element whose own text holds the long word or link of
// serve_demo.py (/_long) but sticks out of its box, as JSON. A long word or
// link must break, not widen the page or run out of its column. Truncation on
// purpose (text-overflow: ellipsis, a line clamp) does not count.
const { launch } = require('./launch');
const [base, lang, widthArg, ...paths] = process.argv.slice(2);
const width = Number(widthArg);
(async () => {
  const browser = await launch();
  const page = await (await browser.newContext({ viewport: { width, height: 800 } })).newPage();
  await page.goto(`${base}/_as_admin?lang=${lang}`);
  const out = {};
  for (const path of paths) {
    const resp = await page.goto(base + path, { waitUntil: 'networkidle' });
    await page.addStyleTag({ content: 'html, body { overflow-x: visible !important; }' });
    out[path] = await page.evaluate(([status, w]) => {
      const marks = ['Arbeidsmarktontwikkeling', 'voorbeeld.example'];
      const out = [];
      for (const el of document.querySelectorAll('body *')) {
        const own = [...el.childNodes].filter(n => n.nodeType === 3).map(n => n.textContent).join('');
        if (!marks.some(m => own.includes(m)) || el.offsetParent === null) continue;
        let truncated = false;
        for (let n = el; n && n !== document.body; n = n.parentElement) {
          const cs = getComputedStyle(n);
          if (cs.textOverflow === 'ellipsis' || cs.webkitLineClamp !== 'none') { truncated = true; break; }
        }
        if (truncated || el.closest('.gu-sr-only')) continue;   // cut off on purpose, or only for a screen reader
        const r = el.getBoundingClientRect();
        const range = document.createRange();
        range.selectNodeContents(el);
        const text = range.getBoundingClientRect();
        if (r.right > w + 0.5 || text.right > r.right + 1 || text.right > w + 0.5) {
          let named = el;
          while (named.parentElement && !named.classList.length) named = named.parentElement;
          const where = named === el ? '' : ` in ${named.tagName.toLowerCase()}.${[...named.classList].join('.')}`;
          out.push(`${el.tagName.toLowerCase()}.${[...el.classList].join('.')}${where} (box ${Math.round(r.right)}, text ${Math.round(text.right)})`);
        }
      }
      return { status, html: document.documentElement.scrollWidth, wide: out };
    }, [resp.status(), width]);
  }
  console.log(JSON.stringify(out));
  await browser.close();
})();
