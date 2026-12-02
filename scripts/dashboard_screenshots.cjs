// Dashboard screenshots of circuits A, B and C, each in a fresh browser (Table 1 inputs, no saved state).
// Usage: (cd web && npm run build && npx vite preview --port 4173) then
//   node scripts/dashboard_screenshots.cjs results/screenshots [url]
const { chromium } = require('playwright');
const fs = require('fs');
(async () => {
  const out = process.argv[2];
  const browser = await chromium.launch();
  const record = {};
  for (const key of ['A', 'B', 'C']) {
    // Fresh context per circuit: no saved state, so the app starts from Table 1.
    const ctx = await browser.newContext({ viewport: { width: 2560, height: 1440 }, deviceScaleFactor: 2, colorScheme: 'light' });
    const page = await ctx.newPage();
    const errors = [];
    page.on('pageerror', e => errors.push(String(e)));
    page.on('console', m => { if (m.type() === 'error') errors.push(m.text()); });
    await page.goto((process.argv[3] || 'http://localhost:4173/'), { waitUntil: 'networkidle' });
    await page.evaluate((k) => {
      const btn = [...document.querySelectorAll('[aria-label="Reference circuit"] button, [role="radiogroup"][aria-label="Reference circuit"] [role="radio"]')]
        .find(b => b.textContent.trim().startsWith(k));
      btn.click();
    }, key);
    await page.waitForTimeout(2500);
    const inputs = await page.evaluate(() => [...document.querySelectorAll('aside input, aside select')].map(el => {
      const lab = el.id && document.querySelector(`label[for="${el.id}"]`);
      return { label: (el.getAttribute('aria-label') || (lab && lab.textContent) || el.name || '').trim().replace(/\s+/g, ' '), value: el.value, checked: el.type === 'checkbox' || el.type === 'radio' ? el.checked : undefined };
    }));
    const text = await page.evaluate(() => document.body.innerText);
    await page.screenshot({ path: `${out}/dashboard-circuit-${key}.png`, fullPage: false });
    record[key] = { inputs, errors, url: page.url() };
    fs.writeFileSync(`${out}/dashboard-circuit-${key}.txt`, text);
    await ctx.close();
  }
  fs.writeFileSync(`${out}/dashboard-inputs.json`, JSON.stringify(record, null, 2));
  await browser.close();
})();
