import { cleanup, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it } from 'vitest';
import ContentPage, { dynamicParams, generateMetadata, generateStaticParams } from '@/app/[...slug]/page';
import robots, { dynamic as robotsDynamic } from '@/app/robots';
import sitemap, { dynamic as sitemapDynamic } from '@/app/sitemap';

afterEach(cleanup);
const params = (...slug: string[]) => ({ params: Promise.resolve({ slug }) });

describe('sitemap and robots', () => {
  it('are static and list every content page plus the home page, but not the app', () => {
    expect(sitemapDynamic).toBe('force-static');
    expect(robotsDynamic).toBe('force-static');
    const urls = sitemap().map((e) => e.url);
    expect(urls).toEqual(expect.arrayContaining([expect.stringMatching(/\/privacy\/$/), expect.stringMatching(/\/convert\/pdf-to-excel\/$/)]));
    expect(urls.every((u) => u.startsWith('http'))).toBe(true);
    expect(urls.some((u) => /workspace|login/.test(u))).toBe(false);
    expect(urls.filter((u) => u.endsWith('/')).length).toBe(urls.length); // trailingSlash: true
  });

  it('keeps crawlers out of the workspace and points at the sitemap', () => {
    const r = robots();
    const rule = Array.isArray(r.rules) ? r.rules[0] : r.rules;
    expect(rule.disallow).toEqual(expect.arrayContaining([expect.stringMatching(/\/workspace\/$/)]));
    expect(r.sitemap).toMatch(/\/sitemap\.xml$/);
  });
});

describe('content route', () => {
  it('prerenders only the markdown files and 404s the rest', async () => {
    expect(dynamicParams).toBe(false);
    const all = generateStaticParams();
    expect(all).toEqual(expect.arrayContaining([{ slug: ['privacy'] }, { slug: ['convert', 'pdf-to-excel'] }]));
    await expect(ContentPage(params('nope'))).rejects.toThrow();
  });

  it('builds title, description, canonical and Open Graph from front matter', async () => {
    const m = await generateMetadata(params('privacy'));
    expect(m.title).toBe('Privacy');
    expect(m.description).toBeTruthy();
    expect(m.alternates?.canonical).toMatch(/^https?:\/\/.+\/privacy\/$/);
    expect(m.openGraph).toMatchObject({ url: m.alternates?.canonical, siteName: 'LipiParse', title: 'Privacy | LipiParse' });
  });

  it('privacy page says files are kept for 30 days and are stored encrypted', async () => {
    render(await ContentPage(params('privacy')));
    expect(screen.getByRole('heading', { level: 1, name: 'Privacy' })).toBeTruthy();
    const text = document.body.textContent ?? '';
    expect(text).toContain('kept for 30 days');
    expect(text).toContain('Your file, and everything read from it, is stored encrypted');
    expect(text).not.toContain('sign-in token');
  });

  it('privacy page says saving to Google Drive is planned and does not work yet', async () => {
    render(await ContentPage(params('privacy')));
    const text = document.body.textContent ?? '';
    expect(text).toMatch(/Saving to your own Google Drive is planned and is not available yet/);
    expect(text).not.toMatch(/You can save originals|Copies already saved to your own Drive/);
  });

  it('pricing page says plainly that plans and prices are not set yet, with no price figures', async () => {
    render(await ContentPage(params('pricing')));
    const text = document.body.textContent ?? '';
    expect(text).toMatch(/not set yet/i);
    expect(text).not.toMatch(/₹|Rs\.?\s?\d|INR|\$\s?\d/);
  });

  it('keeps internal links inside the app (they go through next/link, so the base path is added)', async () => {
    render(await ContentPage(params('bank-statements')));
    // next/link adds the trailing slash itself in the real build (trailingSlash: true); compare without it.
    const hrefs = screen.getAllByRole('link').map((a) => a.getAttribute('href')?.replace(/\/$/, ''));
    expect(hrefs).toEqual(expect.arrayContaining(['/workspace', '/how-to/bank-statement-to-excel']));
  });
});
