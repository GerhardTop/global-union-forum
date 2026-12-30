// node dialogue.js BASE_URL WIDTH : the dialogue at a proposal (PROPOSAL_DIALOGUE)
// and closing an event (EVENT_MANUAL_CLOSE) at one width, as JSON. Replying,
// collapsing and posting with the keyboard only; a link to a reaction under an
// earlier version; two drafts on one page; the branch past level 4; Manage
// open and closed and both confirmations; nothing wider than the screen.
const { launch } = require('./launch');
const [base, widthArg] = process.argv.slice(2);
const width = Number(widthArg);

(async () => {
  const browser = await launch();
  const page = await (await browser.newContext({ viewport: { width, height: 900 } })).newPage();
  const out = { overflow: {} };
  const go = async path => page.goto(base + path, { waitUntil: 'load' });
  const measure = async name => {
    await page.addStyleTag({ content: 'html, body { overflow-x: visible !important; }' });
    out.overflow[name] = await page.evaluate(w => {
      const wide = [];
      for (const el of document.querySelectorAll('body *')) {
        const r = el.getBoundingClientRect();
        // Inside a horizontal scroller (the tab bar, overflow-x: auto) running past the edge is the design.
        const scroller = el.parentElement.closest('*') && [...function* up(n) { while ((n = n.parentElement)) yield n; }(el)]
          .some(n => ['auto', 'scroll'].includes(getComputedStyle(n).overflowX));
        if (r.width && r.right > w + 0.5 && el.parentElement.getBoundingClientRect().right <= w + 0.5
            && el.offsetParent !== null && !scroller) {
          wide.push(`${el.tagName.toLowerCase()}.${[...el.classList].join('.')} (right ${Math.round(r.right)})`);
        }
      }
      return { html: document.documentElement.scrollWidth, wide };
    }, width);
  };
  // Tab from the focused element until `selector` has the focus (keyboard only).
  const tabTo = async selector => {
    for (let i = 0; i < 40; i++) {
      if (await page.evaluate(s => document.activeElement && document.activeElement.matches(s), selector)) return true;
      await page.keyboard.press('Tab');
    }
    return false;
  };
  const replyByKeyboard = async (postId, text) => {
    await page.locator(`#post-${postId} .gu-post__reply-btn`).first().focus();
    await page.keyboard.press('Enter');
    const formOpen = await page.locator(`#reply-form-${postId}`).isVisible();
    const inField = await tabTo(`#reply-body-${postId}`);
    await page.keyboard.type(text);
    const onSubmit = await tabTo(`#reply-form-${postId} button[type=submit]`);
    await Promise.all([page.waitForNavigation({ waitUntil: 'load' }), page.keyboard.press('Enter')]);
    return { formOpen, inField, onSubmit, url: page.url(), shown: (await page.content()).includes(text) };
  };

  await page.goto(`${base}/_as_admin?lang=nl`);
  const data = await (await page.request.get(`${base}/_dialogue`)).json();
  // A reaction to the proposal is level 2 (as a first reply on the issue page), so chain[1] is level 3.
  const [l2, l3, l4] = data.chain;

  await go(data.proposal);
  await measure('proposal');
  out.l3Reply = await replyByKeyboard(l3, `Antwoord op niveau drie ${width}`);
  out.l3ReplyInBranch = await page.evaluate(id => {
    const box = document.getElementById(`replies-${id}`);
    return !!box && box.textContent.includes('Antwoord op niveau drie');
  }, l3);
  await go(data.proposal);
  out.l4Reply = await replyByKeyboard(l4, `Antwoord op niveau vier ${width}`);
  out.l4ReplyBranchView = out.l4Reply.url.includes('/tak/');
  // The branch past level 4: the link at level 4, the branch page with one link back.
  await go(data.proposal);
  const more = page.locator(`#node-${l4} > .gu-node__more`);
  out.moreLink = await more.count();
  if (out.moreLink) {
    await Promise.all([page.waitForNavigation({ waitUntil: 'load' }), more.click()]);
    await measure('branch');
    out.branchBack = await page.locator('.gu-back__link').count();
    out.branchBackHref = await page.locator('.gu-back__link').first().getAttribute('href');
  }

  // Collapse and expand with the keyboard.
  await go(data.proposal);
  const toggle = page.locator(`button.gu-node__toggle[aria-controls="replies-${l2}"]`);
  await toggle.focus();
  await page.keyboard.press('Enter');
  out.collapsed = { expanded: await toggle.getAttribute('aria-expanded'), hidden: !(await page.locator(`#replies-${l2}`).isVisible()) };
  await page.keyboard.press('Enter');
  out.expanded = { expanded: await toggle.getAttribute('aria-expanded'), visible: await page.locator(`#replies-${l2}`).isVisible() };

  // A link to a reply under the earlier version: that version opens, and the tab "Proposal".
  await go(`${data.proposal}#post-${data.old_reply}`);
  await page.waitForTimeout(200);
  out.oldVersion = {
    open: await page.evaluate(() => document.getElementById('versie-1').open),
    visible: await page.locator(`#post-${data.old_reply}`).isVisible(),
    tab: await page.evaluate(() => {
      const tabs = document.querySelector('.gu-cockpit__tabs');
      const tab = document.getElementById('tab-proposal');
      return { tabsShown: !!tabs && !tabs.hidden && tabs.offsetParent !== null, selected: tab.getAttribute('aria-selected') };
    }),
  };

  // Two drafts on one page: a reply and a new contribution.
  await go(data.proposal);
  await page.locator('#composerBody').fill(`Concept nieuw ${width}`);
  await page.locator(`#post-${l2} .gu-post__reply-btn`).first().click();
  await page.locator(`#reply-body-${l2}`).fill(`Concept antwoord ${width}`);
  await page.waitForTimeout(400);
  await page.reload({ waitUntil: 'load' });
  await page.waitForTimeout(200);
  out.drafts = {
    composer: await page.locator('#composerBody').inputValue(),
    reply: await page.locator(`#reply-body-${l2}`).inputValue(),
    keys: await page.evaluate(() => Object.keys(localStorage).filter(k => k.startsWith('guf.draft.')).length),
  };
  // Cancelling the reply leaves the new contribution.
  await page.locator(`#reply-form-${l2} [data-draft-cancel]`).click();
  await page.reload({ waitUntil: 'load' });
  out.afterCancel = { composer: await page.locator('#composerBody').inputValue(),
                      reply: await page.locator(`#reply-body-${l2}`).inputValue() };

  // Posting a new contribution with the keyboard only.
  await page.locator('#composerBody').focus();
  await page.keyboard.press('Control+A');
  await page.keyboard.type(`Nieuwe bijdrage met het toetsenbord ${width}`);
  out.composerSubmit = await tabTo('#composerSubmit');
  await Promise.all([page.waitForNavigation({ waitUntil: 'load' }), page.keyboard.press('Enter')]);
  out.composerPosted = (await page.content()).includes(`Nieuwe bijdrage met het toetsenbord ${width}`);

  // EVENT_MANUAL_CLOSE: Manage open, the two confirmations, Manage closed.
  const ev = data.plain;   // at each width closed, then open again
  await go(`/events/${ev}/beheer`);
  await measure('manage_open');
  out.manageOpen = { close: await page.locator('a.gu-btn--ghost', { hasText: 'Event sluiten' }).count(),
                     next: await page.locator('a', { hasText: 'Alle vraagstukken naar' }).count() };
  await go(`/events/${data.voting}/sluiten`);
  await measure('confirm_vote');
  out.confirmVote = await page.locator('.gu-alert--warn').count();
  await go(`/events/${ev}/sluiten`);
  await measure('confirm_plain');
  out.confirmPlain = (await page.content()).includes('Deelnemers kunnen dan niet meer meedoen.');
  await Promise.all([page.waitForNavigation({ waitUntil: 'load' }),
                     page.locator('form button[type=submit]', { hasText: 'Event sluiten' }).click()]);
  await measure('manage_closed');
  out.manageClosed = { reopen: await page.locator('button', { hasText: 'Weer openen' }).count(),
                       close: await page.locator('a', { hasText: 'Event sluiten' }).count(),
                       share: await page.locator('#shareTitle').count() };
  await Promise.all([page.waitForNavigation({ waitUntil: 'load' }),
                     page.locator('button', { hasText: 'Weer openen' }).click()]);
  out.reopened = await page.locator('a', { hasText: 'Event sluiten' }).count();

  console.log(JSON.stringify(out));
  await browser.close();
})();
