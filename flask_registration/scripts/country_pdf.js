// node country_pdf.js FILE.html FILE.pdf: print a page to PDF with the
// Chromium of Playwright (scripts/country_downloads.py calls this).
const { launch } = require('../tests/browser/launch');
const [html, pdf] = process.argv.slice(2);
(async () => {
  const browser = await launch();
  const page = await (await browser.newContext()).newPage();
  await page.goto('file://' + encodeURI(html));
  await page.pdf({ path: pdf, format: 'A4', printBackground: true, tagged: true });
  await browser.close();
})();
