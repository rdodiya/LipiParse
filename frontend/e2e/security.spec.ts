import { devLogin, expect, samplePdf, test, uploadAndOpen } from './fixtures';

test('every page carries the Content-Security-Policy meta tag', async ({ page }) => {
  for (const path of ['', 'login/', 'privacy/', 'terms/', 'no-such-page/']) {
    await page.goto(path);
    const csp = await page.locator('meta[http-equiv="Content-Security-Policy"]').getAttribute('content');
    expect(csp, path).toContain("default-src 'self'");
  }
});

test('a file name containing script tags renders as text, not code', async ({ page }) => {
  const name = '<img src=x onerror=window.__pwned=1><script>window.__pwned=1</script>.pdf';
  await devLogin(page);
  await page.locator('input[type=file]').setInputFiles({ name, mimeType: 'application/pdf', buffer: samplePdf() });
  await page.getByRole('link', { name: 'Open the result' }).click();

  // The job page, the history table and the upload page's recent list all show the name as plain text.
  await expect(page.getByRole('heading', { name })).toBeVisible();
  await page.getByRole('link', { name: 'History and search' }).click();
  await expect(page.getByRole('link', { name }).first()).toBeVisible();
  await page.getByRole('link', { name: 'Upload', exact: true }).click();
  await expect(page.getByText(name, { exact: true }).first()).toBeVisible();

  expect(await page.evaluate(() => (window as unknown as { __pwned?: number }).__pwned)).toBeUndefined();
  expect(await page.locator('main img[src="x"], main script').count()).toBe(0);
});

test('the app calls only the page, the configured API origin and Google', async ({ page, baseURL }) => {
  const hosts = new Set<string>();
  page.on('request', (r) => {
    if (r.url().startsWith('http')) hosts.add(new URL(r.url()).host);
  });

  await page.goto('');
  await devLogin(page);
  await uploadAndOpen(page, 'hosts.pdf');
  await expect(page.getByText('1 row needs review')).toBeVisible();
  await page.getByRole('link', { name: 'History and search' }).click();
  await expect(page.getByRole('link', { name: 'hosts.pdf' }).first()).toBeVisible();

  const allowed = new Set([new URL(baseURL!).host, 'localhost:8000', 'accounts.google.com']); // fonts are served by the site itself
  expect([...hosts].filter((h) => !allowed.has(h))).toEqual([]);
  expect(hosts.has('localhost:8000')).toBe(true);
});

test('the token lives in sessionStorage only: no cookie, nothing in localStorage', async ({ page, context }) => {
  await devLogin(page);
  expect(await context.cookies()).toEqual([]);
  expect(await page.evaluate(() => Object.keys(localStorage).filter((k) => /token|auth/i.test(k)))).toEqual([]);
  expect(await page.evaluate(() => sessionStorage.getItem('lp-token'))).toBe('dev-token');
});
