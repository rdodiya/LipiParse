import { devLogin, expect, test, uploadAndOpen } from './fixtures';

test('sign in, upload, fix row 7, save a revision, export', async ({ page }) => {
  await devLogin(page);
  await uploadAndOpen(page, 'statement-flow.pdf');

  // The original beside the data, and the one failing check.
  await expect(page.getByRole('heading', { name: 'statement-flow.pdf' })).toBeVisible();
  await expect(page.getByRole('region', { name: 'Original' })).toBeVisible();
  await expect(page.getByText('1 row needs review')).toBeVisible();
  await expect(page.getByText('Revision 1', { exact: true })).toBeVisible();

  // Row 7's balance was misread as 2,13,630.00; the right figure clears the check.
  const balance = page.getByLabel('Balance, row 7');
  await expect(balance).toHaveValue('2,13,630.00');
  await balance.fill('2,13,530.00');
  await balance.press('Enter');
  await expect(page.getByText('All rows pass. Ready to export')).toBeVisible();
  await expect(page.getByText('Unsaved changes')).toBeVisible();

  await page.getByRole('button', { name: 'Save revision' }).click();
  await expect(page.getByText('Revision 2, edited by you')).toBeVisible();
  await expect(page.getByText('Unsaved changes')).toBeHidden();

  const download = page.waitForEvent('download');
  await page.getByRole('button', { name: 'Excel' }).click();
  expect((await download).suggestedFilename()).toBe('statement-flow.xlsx');
});

test('history lists a job and search finds text inside it', async ({ page }) => {
  await devLogin(page);
  await uploadAndOpen(page, 'ledger-history.pdf');

  await page.getByRole('link', { name: 'History and search' }).click();
  await expect(page.getByRole('link', { name: 'ledger-history.pdf' }).first()).toBeVisible();

  await page.getByLabel('Search inside your documents').fill('Shah Brothers');
  const hit = page.getByRole('region', { name: 'Search results' }).getByRole('link', { name: 'ledger-history.pdf' }).first();
  await expect(hit).toBeVisible();
  await expect(page.getByRole('region', { name: 'Search results' }).locator('mark').first()).toHaveText('Shah Brothers');

  await hit.click();
  await expect(page).toHaveURL(/\/workspace\/job\/\?id=\d+$/);
  await expect(page.getByLabel('Narration, row 7')).toHaveValue('NEFT / Shah Brothers');

  await page.goBack();
  await page.getByLabel('Search inside your documents').fill('no such words anywhere');
  await expect(page.getByText(/No document contains/)).toBeVisible();
});

test('a failed job shows the server message', async ({ page }) => {
  await devLogin(page);
  await page.locator('input[type=file]').setInputFiles({ name: 'fail-me.pdf', mimeType: 'application/pdf', buffer: Buffer.from('%PDF-1.4') });
  await expect(page.getByText('The text could not be read from this file.')).toBeVisible({ timeout: 15_000 });
});
