import { devLogin, expect, test, uploadAndOpen } from './fixtures';

test('refresh and a deep link on /workspace/job/?id= load the job', async ({ page }) => {
  await devLogin(page);
  const id = await uploadAndOpen(page, 'deep-link.pdf');

  await page.reload();
  await expect(page.getByRole('heading', { name: 'deep-link.pdf' })).toBeVisible();
  await expect(page.getByLabel('Balance, row 7')).toBeVisible();

  // A fresh visit to the same address, as from a bookmark (same tab, so still signed in).
  await page.goto(`workspace/job/?id=${id}`);
  await expect(page.getByRole('heading', { name: 'deep-link.pdf' })).toBeVisible();
});

test('a signed-out deep link goes to login and back to the same job after sign-in', async ({ page, browser }) => {
  await devLogin(page);
  const id = await uploadAndOpen(page, 'back-to-job.pdf');

  const fresh = await (await browser.newContext({ baseURL: page.url().split('workspace')[0] })).newPage();
  await fresh.goto(`workspace/job/?id=${id}`);
  await expect(fresh).toHaveURL(/\/login\/?\?next=/);
  await fresh.getByRole('button', { name: 'Continue as dev user' }).click();
  await expect(fresh).toHaveURL(new RegExp(`/workspace/job/\\?id=${id}$`));
  await expect(fresh.getByRole('heading', { name: 'back-to-job.pdf' })).toBeVisible();
  await fresh.context().close();
});

test('an expired token (401) returns to login and back to the same page', async ({ page }) => {
  await devLogin(page);
  await page.getByRole('link', { name: 'History and search' }).click();
  await expect(page).toHaveURL(/\/workspace\/history\/$/);

  // The token stops being valid: the next API call is answered 401.
  await page.evaluate(() => sessionStorage.setItem('lp-token', 'expired-token'));
  await page.reload();
  await expect(page).toHaveURL(/\/login\/?\?next=%2Fworkspace%2Fhistory/);

  await page.getByRole('button', { name: 'Continue as dev user' }).click();
  await expect(page).toHaveURL(/\/workspace\/history\/$/);
  await expect(page.getByRole('heading', { name: 'History and search' })).toBeVisible();
});

test('the workspace shows a service-unreachable screen with Retry when the API is down', async ({ page }) => {
  await devLogin(page);

  await page.route('**/public-config', (route) => route.abort());
  await page.reload();
  const down = page.getByRole('alert').filter({ hasText: 'Service unreachable' });
  await expect(down).toBeVisible();

  await page.unroute('**/public-config');
  await down.getByRole('button', { name: 'Retry' }).click();
  await expect(page.getByRole('heading', { name: 'Upload' })).toBeVisible();
});

test('an unknown address shows the 404 page, with status 404', async ({ page }) => {
  const res = await page.goto('no-such-page/');
  expect(res?.status()).toBe(404);
  await expect(page.getByRole('heading', { name: 'Page not found' })).toBeVisible();
  await page.getByRole('link', { name: 'Back to LipiParse' }).click();
  await expect(page.getByRole('heading', { level: 1 })).toBeVisible();
});
