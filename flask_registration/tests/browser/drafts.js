// node drafts.js BASE_URL : drafts in the browser (app/static/js/drafts.js),
// as JSON. In the composer of a discussion: typed text survives a reload, is
// gone after posting, survives the session running out and comes back after
// signing in again, and is gone after signing out.
const { launch } = require('./launch');
const [base] = process.argv.slice(2);

(async () => {
  const browser = await launch();
  const page = await (await browser.newContext({ viewport: { width: 390, height: 844 } })).newPage();
  const out = {};
  const field = () => page.locator('#composerBody');
  const drafts = () => page.evaluate(() => Object.keys(localStorage).filter(k => k.startsWith('guf.draft.')));
  const open = async () => {
    await page.goto(`${base}/_discussion`, { waitUntil: 'load' });
    return page.url();
  };

  await page.goto(`${base}/_as_admin?lang=nl`);
  const url = await open();

  // Type, reload: still there, and the button can be used.
  await field().fill('Concept een');
  await page.reload({ waitUntil: 'load' });
  out.afterReload = await field().inputValue();
  out.buttonOn = await page.locator('#composerSubmit').isEnabled();

  // Post: gone, also after opening the page again.
  await Promise.all([page.waitForNavigation({ waitUntil: 'load' }), page.locator('#composerSubmit').click()]);
  out.posted = (await page.content()).includes('Concept een');
  await page.goto(url, { waitUntil: 'load' });
  out.afterPost = await field().inputValue();
  out.keysAfterPost = await drafts();

  // The session runs out: the page as a visitor keeps the text, and after
  // signing in again it is back.
  await field().fill('Concept twee');
  await page.goto(`${base}/_expire`, { waitUntil: 'load' });
  // 27 December 2026: a page for visitors after the session ran out says nothing.
  const expiredPage = await page.content();
  out.noExpiredMessage = !expiredPage.includes('Je sessie is verlopen') && !expiredPage.includes('Je bent uitgelogd');
  out.keysWhenExpired = (await drafts()).length;
  await page.goto(`${base}/_as_admin?lang=nl`);
  await page.goto(url, { waitUntil: 'load' });
  out.afterSignIn = await field().inputValue();

  // Sign out: gone.
  await page.goto(`${base}/logout`, { waitUntil: 'load' });
  out.keysAfterLogout = await drafts();
  await page.goto(`${base}/_as_admin?lang=nl`);
  await page.goto(url, { waitUntil: 'load' });
  out.afterLogout = await field().inputValue();

  console.log(JSON.stringify(out));
  await browser.close();
})().catch(e => { console.error(e); process.exit(1); });
