// The shared start of the browser checks. Under the full suite (pytest-xdist,
// a demo server per test module, all starting at once) the first page of a
// demo server can take longer than Playwright's default of 30 seconds, so
// every context gets 90 seconds for navigation and waiting.
const { chromium } = require('playwright');

const TIMEOUT = 90000;

module.exports.launch = async () => {
  const browser = await chromium.launch();
  const newContext = browser.newContext.bind(browser);
  browser.newContext = async options => {
    const context = await newContext(options);
    context.setDefaultTimeout(TIMEOUT);
    context.setDefaultNavigationTimeout(TIMEOUT);
    return context;
  };
  return browser;
};
