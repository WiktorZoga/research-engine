import assert from 'node:assert/strict';
import { execFileSync, spawn } from 'node:child_process';
import { mkdtempSync, rmSync } from 'node:fs';
import { createRequire } from 'node:module';
import { tmpdir } from 'node:os';
import { join, resolve } from 'node:path';
import { after, before, test } from 'node:test';

const ROOT = resolve(import.meta.dirname, '../..');
const require = createRequire(new URL('../../dashboard-assets/package.json', import.meta.url));
const { chromium } = require('playwright');
const assets = process.env.DASHBOARD_ASSETS || join(process.env.HOME, '.local/share/rengine/dashboard');
const port = 8100 + Math.floor(Math.random() * 800);
const base = `http://127.0.0.1:${port}`;
let folder;
let server;
let browser;

before(async () => {
  folder = mkdtempSync(join(tmpdir(), 'rengine-e2e-'));
  execFileSync('python3', ['-m', 'tests.browser.fixture', folder], { cwd: ROOT });
  server = spawn('python3', ['-m', 'rengine.cli', 'dashboard', folder, '--port', String(port), '--assets', assets],
    { cwd: ROOT, stdio: 'ignore' });
  for (let i = 0; i < 50; i++) {
    try { if ((await fetch(`${base}/api/projects`)).ok) break; } catch { /* Starting. */ }
    await new Promise((done) => setTimeout(done, 100));
  }
  browser = await chromium.launch();
});

after(async () => {
  await browser?.close();
  server?.kill();
  if (folder) rmSync(folder, { recursive: true, force: true });
});

async function open(t, path = '', viewport) {
  const page = await browser.newPage({ viewport });
  page.setDefaultTimeout(7500);
  const errors = [];
  page.on('pageerror', (error) => errors.push(error.message));
  t.after(async () => { await page.context().close(); assert.deepEqual(errors, []); });
  await page.goto(`${base}/#/${path}`);
  await page.waitForSelector('main h1');
  return page;
}

test('lab opens a project and preserves all four views on mobile', async (t) => {
  const page = await open(t, '', { width: 390, height: 844 });
  assert.equal(await page.locator('.project-row').count(), 2);
  await page.locator('.project-title', { hasText: 'Parity' }).click();
  await page.waitForURL(/p\/parity$/);
  assert.deepEqual(await page.locator('.nav-item').allTextContents(), ['Overview', 'Reports', 'Library', 'Team']);
  await page.getByText('Parity report', { exact: true }).waitFor();
  assert.equal(await page.evaluate(() => document.querySelector('main').scrollWidth <= document.querySelector('main').clientWidth), true);
});

test('report math links to the proof and its exact-version review', async (t) => {
  const page = await open(t, 'p/parity/reports');
  await page.locator('.report-title').first().waitFor();
  assert.equal(await page.locator('.report-title').count(), 2);
  await page.locator('.report-title').nth(1).click();
  await page.locator('main .katex').first().waitFor();
  await page.getByText('Saved versions (2)').waitFor();
  await page.getByText('for every integer').waitFor();
  await page.getByRole('link', { name: 'result', exact: true }).click();
  await page.waitForURL(/\/claims\/1$/);
  await page.locator('.proof .katex').first().waitFor();
  await page.locator('.reviews').getByText('Checked the factorization.', { exact: true }).waitFor();
  assert.match(await page.locator('main').textContent(), /Proof draft/);
});

test('Library renders project Markdown and Team shows live status and checkpoints', async (t) => {
  const page = await open(t, 'p/parity');
  await page.getByRole('heading', { name: 'State of research' }).waitFor();
  await page.getByText('Every even square is divisible by').waitFor();
  assert.equal(await page.locator('.overview-text h3').count(), 0);
  await page.getByRole('link', { name: 'Library', exact: true }).click();
  await page.getByRole('heading', { name: 'Counterexamples and failed approaches' }).waitFor();
  await page.getByText('Odd squares are not even.').waitFor();
  await page.getByRole('heading', { name: 'Literature' }).waitFor();
  await page.getByRole('link', { name: 'Baseline results' }).click();
  await page.getByRole('heading', { name: 'Baseline results' }).waitFor();
  await page.locator('main .katex').first().waitFor();
  await page.getByRole('link', { name: 'Team', exact: true }).click();
  const roles = page.locator('.agent');
  await roles.first().waitFor();
  assert.equal(await roles.count(), 4);
  const row = roles.filter({ hasText: 'Check the even square identity.' });
  await row.getByText('Closed', { exact: true }).waitFor();
  await row.getByText('Check the even square identity.').waitFor();
  await row.getByText('Checkpoint,', { exact: false }).click();
  await row.getByText('The argument handles negative integers.').waitFor();
  await row.getByText('herdr --session research-lab').waitFor();
  await page.getByRole('link', { name: 'Diagnostic history' }).click();
  await page.getByRole('heading', { name: 'Diagnostic history' }).waitFor();
});

test('Results filter by latest verdict and window, and Windows counts them', async (t) => {
  const page = await open(t, 'p/parity/claims?verdict=gaps');
  await page.getByText('No results match').waitFor();
  await page.locator('.chip', { hasText: 'Accepted' }).click();
  await page.waitForURL(/verdict=pass/);
  await page.locator('.result-line').first().waitFor();
  assert.equal(await page.locator('.result-line').count(), 1);
  assert.match(await page.locator('.result-line').textContent(), /by Verifier/);
  await page.goto(`${base}/#/p/parity/windows`);
  await page.locator('.data-table tbody tr').first().waitFor();
  assert.equal(await page.locator('.data-table tbody tr').count(), 1);
  await page.getByRole('link', { name: 'Window 1' }).click();
  await page.waitForURL(/windows\/1/);
  await page.locator('.agent').first().waitFor();
  const acts = page.locator('.timeline .act');
  const outcomes = await acts.count();
  await page.locator('.chip', { hasText: 'Everything' }).click();
  await page.waitForURL(/show=all/);
  await page.locator('.chip[aria-current="true"]', { hasText: 'Everything' }).waitFor();
  assert.ok(await acts.count() > outcomes);
  await page.getByRole('link', { name: 'Results of this window' }).click();
  await page.waitForURL(/claims\?window=1/);
  await page.locator('.chip[aria-current="true"]', { hasText: 'Window 1' }).waitFor();
  assert.equal(await page.locator('.result-line').count(), 1);
});
