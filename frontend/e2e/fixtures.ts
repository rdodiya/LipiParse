import { expect, test as base, type Page } from '@playwright/test';

// Every spec uses this `test`: Google Fonts are blocked (so runs do not need the internet), and a CSP violation
// reported by the browser fails the test, so the policy is checked against every flow, not only against its text.
export const test = base.extend<{ cspViolations: string[] }>({
  page: async ({ page }, use, testInfo) => {
    await page.route(/https:\/\/fonts\.(googleapis|gstatic)\.com\//, (route) => route.abort());
    const log: string[] = [];
    page.on('console', (m) => log.push(`console ${m.type()}: ${m.text()}`));
    page.on('pageerror', (e) => log.push(`pageerror: ${e.message}`));
    page.on('requestfailed', (r) => log.push(`failed: ${r.url()} ${r.failure()?.errorText}`));
    page.on('response', (r) => r.status() >= 400 && log.push(`status ${r.status()}: ${r.url()}`));
    page.on('framenavigated', (f) => f === page.mainFrame() && log.push(`nav: ${f.url()}`));
    await use(page);
    if (testInfo.status !== testInfo.expectedStatus) {
      const state = await page.evaluate(() => `${location.href}\ntoken=${sessionStorage.getItem('lp-token')}\n${document.body.innerHTML.slice(0, 1500)}`).catch(() => 'page gone');
      await testInfo.attach('browser-log', { body: `${log.join('\n')}\n---\n${state}`, contentType: 'text/plain' });
    }
  },
  cspViolations: [
    async ({ page }, use) => {
      const seen: string[] = [];
      page.on('console', (m) => /Content Security Policy/i.test(m.text()) && seen.push(m.text()));
      await use(seen);
      expect(seen, 'the browser reported Content-Security-Policy violations').toEqual([]);
    },
    { auto: true },
  ],
});
export { expect };

/** A one-page PDF with one line of text (valid enough for a browser's viewer; the mock core never reads it). */
export function samplePdf(): Buffer {
  const stream = 'BT /F1 14 Tf 20 50 Td (LipiParse e2e sample) Tj ET';
  const objects = [
    '<</Type/Catalog/Pages 2 0 R>>',
    '<</Type/Pages/Kids[3 0 R]/Count 1>>',
    '<</Type/Page/Parent 2 0 R/MediaBox[0 0 200 100]/Contents 4 0 R/Resources<</Font<</F1 5 0 R>>>>>>',
    `<</Length ${stream.length}>>\nstream\n${stream}\nendstream`,
    '<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>',
  ];
  let pdf = '%PDF-1.4\n';
  const offsets = objects.map((o, i) => {
    const at = pdf.length;
    pdf += `${i + 1} 0 obj\n${o}\nendobj\n`;
    return at;
  });
  const xref = pdf.length;
  pdf += `xref\n0 ${objects.length + 1}\n0000000000 65535 f \n${offsets.map((o) => `${String(o).padStart(10, '0')} 00000 n \n`).join('')}`;
  pdf += `trailer\n<</Size ${objects.length + 1}/Root 1 0 R>>\nstartxref\n${xref}\n%%EOF\n`;
  return Buffer.from(pdf);
}

/** Signs in with the mock's dev login button and waits for the workspace. */
export async function devLogin(page: Page) {
  await page.goto('login/');
  await page.getByRole('button', { name: 'Continue as dev user' }).click();
  await expect(page).toHaveURL(/\/workspace\/$/);
}

/** Uploads `name` from the workspace page, waits for the job to be done, and returns its id. */
export async function uploadAndOpen(page: Page, name: string): Promise<string> {
  await page.locator('input[type=file]').setInputFiles({ name, mimeType: 'application/pdf', buffer: samplePdf() });
  await page.getByRole('link', { name: 'Open the result' }).click(); // appears once the job is done
  await expect(page).toHaveURL(/\/workspace\/job\/\?id=\d+$/);
  return new URL(page.url()).searchParams.get('id')!;
}
