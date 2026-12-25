import type { Page } from '@playwright/test';
import { expect, test } from './fixtures';

// Layout of the signed-in pages, measured in a real browser (jsdom has no layout). The core is faked with page.route, so these
// specs need no running core: a fake session in sessionStorage and a handful of canned answers.
async function signedIn(page: Page, config: Record<string, unknown> = {}) {
  await page.addInitScript(() => sessionStorage.setItem('lp-token', 'dev-token'));
  await page.route('http://localhost:8000/**', (route) => {
    const req = route.request();
    const cors = { 'access-control-allow-origin': '*', 'access-control-allow-headers': '*', 'access-control-allow-methods': '*' };
    if (req.method() === 'OPTIONS') return route.fulfill({ status: 204, headers: cors });
    const path = new URL(req.url()).pathname;
    const body =
      path === '/public-config' ? { brand: { name: 'LipiParse' }, documentTypes: [], limits: { maxPages: 3, maxFileMb: 10 }, screens: ['templates', 'compare', 'plans'], ...config }
      : path === '/me/settings' ? { keep_history: true }
      : [];
    return route.fulfill({ status: 200, headers: cors, contentType: 'application/json', body: JSON.stringify(body) });
  });
}

test.describe('search field', () => {
  test('history: the icon sits left of the text, so it never covers the placeholder', async ({ page }) => {
    // The .search input is inside a .field here, whose generic input rule (more specific) once reset the left padding to 12px.
    await signedIn(page);
    await page.goto('workspace/history/');
    const input = page.getByRole('searchbox', { name: 'Search inside your documents' });
    await expect(input).toBeVisible();
    const gap = await input.evaluate((el) => {
      const icon = el.parentElement!.querySelector('.i')!.getBoundingClientRect();
      return el.getBoundingClientRect().left + parseFloat(getComputedStyle(el).paddingLeft) - icon.right;
    });
    expect(gap).toBeGreaterThanOrEqual(4); // text starts at least 4px after the icon ends
  });

});

test.describe('settings', () => {
  test('History and Google Drive cards are the same height side by side', async ({ page }) => {
    await signedIn(page);
    await page.goto('workspace/settings/');
    const history = page.getByRole('region', { name: 'History' });
    const drive = page.getByRole('region', { name: 'Google Drive' });
    await expect(drive).toBeVisible();
    const [h, d] = [(await history.boundingBox())!, (await drive.boundingBox())!];
    expect(Math.abs(h.y - d.y)).toBeLessThan(1); // side by side
    expect(Math.abs(h.height - d.height)).toBeLessThan(1);
  });
});

test.describe('workspace sidebar', () => {
  const side = (page: Page) => page.locator('aside.side');
  const toggle = (page: Page) => page.getByRole('button', { name: 'Sidebar' });
  const width = async (page: Page) => (await side(page).boundingBox())!.width;

  test('starts expanded, collapses to an icon rail, and is remembered across reloads', async ({ page }) => {
    await signedIn(page);
    await page.goto('workspace/');
    await expect(toggle(page)).toHaveAttribute('aria-expanded', 'true');
    expect(await width(page)).toBeCloseTo(240, 0);

    await toggle(page).click();
    await expect(toggle(page)).toHaveAttribute('aria-expanded', 'false');
    expect(await width(page)).toBeLessThan(80);
    // icon-only items keep their names and show a tooltip
    const history = page.getByRole('link', { name: 'History and search' });
    await expect(history).toHaveAttribute('title', 'History and search');
    await expect(side(page).getByText('History and search')).not.toBeInViewport(); // the words are visually hidden
    await expect(page.getByRole('link', { name: 'Settings' })).toHaveAttribute('title', 'Settings');
    await expect(page.getByRole('button', { name: 'Sign out' })).toHaveAttribute('title', 'Sign out');

    await page.reload();
    await expect(toggle(page)).toHaveAttribute('aria-expanded', 'false');
    expect(await width(page)).toBeLessThan(80);

    await toggle(page).click();
    await expect(toggle(page)).toHaveAttribute('aria-expanded', 'true');
    expect(await width(page)).toBeCloseTo(240, 0);
    await expect(page.getByRole('link', { name: 'History and search' })).not.toHaveAttribute('title');
    await page.reload();
    await expect(toggle(page)).toHaveAttribute('aria-expanded', 'true');
  });

  test('works from the keyboard', async ({ page }) => {
    await signedIn(page);
    await page.goto('workspace/');
    await toggle(page).focus();
    await page.keyboard.press('Enter');
    await expect(toggle(page)).toHaveAttribute('aria-expanded', 'false');
    await page.keyboard.press('Space');
    await expect(toggle(page)).toHaveAttribute('aria-expanded', 'true');
  });

  test('the page gets the room the rail gives back', async ({ page }) => {
    await signedIn(page);
    await page.goto('workspace/');
    const main = page.locator('.shell-main');
    const before = (await main.boundingBox())!.width;
    await toggle(page).click();
    await expect.poll(async () => (await main.boundingBox())!.width).toBeGreaterThan(before + 150);
  });

  test('narrow screens still use the menu sheet, whatever was saved', async ({ page }) => {
    await page.setViewportSize({ width: 800, height: 900 });
    await signedIn(page);
    await page.addInitScript(() => localStorage.setItem('lp-side', 'collapsed'));
    await page.goto('workspace/');
    await expect(side(page)).toBeHidden();
    const main = (await page.locator('.shell-main').boundingBox())!;
    expect(main.width).toBeGreaterThan(780);
  });

  test.describe('reduced motion', () => {
    test.use({ reducedMotion: 'reduce' });
    test('nothing transitions', async ({ page }) => {
      await signedIn(page);
      await page.goto('workspace/');
      await expect(toggle(page).locator('.i')).toHaveCSS('transition-duration', '0s');
    });
  });
});
