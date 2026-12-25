import { devLogin, expect, test, uploadAndOpen } from './fixtures';

// Motion (DESIGN.md Motion 7, 9, 11) against the built site: the landing reveal plays in both scroll directions and never hides content
// it should not; the tab thumb and nav marks move.
const FACT = '.facts > .card:first-child'; // well below the fold in a 1280x720 window
const opacity = (page: import('@playwright/test').Page) => page.locator(FACT).evaluate((e) => getComputedStyle(e).opacity);
const settled = (page: import('@playwright/test').Page, want: string) => expect.poll(() => opacity(page), { timeout: 3000 }).toBe(want);
const go = (page: import('@playwright/test').Page, y: number | 'end' | 'fact') =>
  page.evaluate((to) => {
    const at = to === 'end' ? document.documentElement.scrollHeight : to === 'fact' ? -1 : to;
    if (at === -1) document.querySelector('.facts > .card')!.scrollIntoView({ behavior: 'instant', block: 'center' });
    else scrollTo({ top: at, behavior: 'instant' });
  }, y);

test('landing: a below-fold section is hidden, then visible, on every entry, scrolling down and back up', async ({ page }) => {
  await page.goto('./');
  await settled(page, '1'); // nothing is hidden before the first scroll (crawlers, print, a screenshot at load)
  await go(page, 1);
  await settled(page, '0'); // armed by the first scroll: off screen below, so it waits
  await go(page, 'fact');
  await settled(page, '1'); // entry 1, from below
  await go(page, 'end');
  await settled(page, '0'); // left over the top
  await go(page, 'fact');
  await settled(page, '1'); // entry 2, back up from above
  await go(page, 0);
  await settled(page, '0'); // left below again
  await go(page, 'fact');
  await settled(page, '1'); // entry 3
});

test('landing: a step picture slides in from its side and the connector draws once it is on screen (Motion 12)', async ({ page }) => {
  await page.goto('./');
  const fig = page.locator('.flow-step:nth-child(2) > .flow-fig');
  const link = page.locator('.flow-step:nth-child(2) > .flow-link');
  await expect(link).toHaveCSS('clip-path', 'none'); // nothing hidden before the first scroll
  await go(page, 1);
  await expect.poll(() => fig.evaluate((e) => getComputedStyle(e).transform)).toMatch(/matrix\(1, 0, 0, 1, -32, 0\)/); // even step: waits on the left
  await expect.poll(() => link.evaluate((e) => getComputedStyle(e).clipPath)).toBe('inset(0px 100% 0px 0px)');
  await fig.evaluate((e) => e.scrollIntoView({ behavior: 'instant', block: 'center' }));
  await expect.poll(() => fig.evaluate((e) => getComputedStyle(e).transform), { timeout: 3000 }).toBe('none');
  await expect.poll(() => link.evaluate((e) => getComputedStyle(e).clipPath), { timeout: 3000 }).toBe('inset(0px)');
});

test('landing: the contact anchor is visible when you arrive by #contact', async ({ page }) => {
  await page.goto('./#contact');
  await expect(page.locator('#contact form')).toBeInViewport();
  await go(page, 1);
  await expect(page.locator('#contact form')).toHaveCSS('opacity', '1');
  await expect(page.locator('#contact .band-head')).toHaveCSS('opacity', '1');
});

test.describe('reduced motion', () => {
  test.use({ reducedMotion: 'reduce' });
  test('landing: nothing is ever hidden', async ({ page }) => {
    await page.goto('./');
    for (const y of [1, 'fact', 'end', 0] as const) {
      await go(page, y);
      expect(await page.locator('[data-r]').count()).toBe(0);
      expect(await page.evaluate(() => document.documentElement.hasAttribute('data-reveal'))).toBe(false);
      expect(await opacity(page)).toBe('1');
    }
  });
});

test.describe('without script', () => {
  test.use({ javaScriptEnabled: false });
  test('landing: every section is there and visible', async ({ page }) => {
    await page.goto('./');
    await expect(page.locator(FACT)).toHaveCSS('opacity', '1');
    await expect(page.locator('#contact form')).toHaveCSS('opacity', '1');
  });
});

test('public nav: the mark sits under the current link and the press scale applies while the button is down', async ({ page }) => {
  await page.goto('pricing/');
  const nav = page.locator('.pub-nav');
  await expect(nav).toHaveCSS('--io', '1');
  const link = nav.locator('a[aria-current="page"]');
  const mark = await nav.evaluate((n) => ({ x: parseFloat(n.style.getPropertyValue('--ix')), w: parseFloat(n.style.getPropertyValue('--iw')) * 100 }));
  const box = (await link.boundingBox())!;
  const navBox = (await nav.boundingBox())!;
  expect(Math.abs(navBox.x + mark.x - box.x)).toBeLessThan(1.5);
  expect(Math.abs(mark.w - box.width)).toBeLessThan(1.5);

  const btn = page.getByRole('button', { name: 'Dark mode' });
  const b = (await btn.boundingBox())!;
  await page.mouse.move(b.x + b.width / 2, b.y + b.height / 2);
  await page.mouse.down();
  await expect.poll(() => btn.evaluate((e) => getComputedStyle(e).scale)).toBe('0.95');
  await page.mouse.up();
  await expect.poll(() => btn.evaluate((e) => getComputedStyle(e).scale)).toBe('none');
});

test('workspace: the sidebar thumb slides to the new page and the view tab thumb slides on click', async ({ page }) => {
  await devLogin(page);
  const nav = page.locator('.side .side-nav');
  const y = () => nav.evaluate((n) => parseFloat(n.style.getPropertyValue('--iy')));
  const upload = await y();
  await page.getByRole('link', { name: 'History and search' }).click();
  await expect(page).toHaveURL(/history\/$/);
  await expect.poll(y).toBeGreaterThan(upload);

  await nav.getByRole('link', { name: 'Upload' }).click();
  await uploadAndOpen(page, 'motion.pdf');
  const tabs = page.getByRole('group', { name: 'View' });
  await expect(tabs).toHaveCSS('--i', '0');
  const thumb = () => tabs.evaluate((t) => getComputedStyle(t, '::before').transform);
  const before = await thumb();
  await tabs.getByRole('button', { name: 'Editor' }).click();
  await expect(tabs).toHaveCSS('--i', '1');
  await expect.poll(thumb).not.toBe(before);
  await tabs.getByRole('button', { name: 'Split view' }).click(); // leave the remembered view as it was
});
