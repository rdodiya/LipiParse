import { cleanup, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';

// next/font only works inside the Next build; the layout's metadata is all this file needs from it.
vi.mock('next/font/google', () => {
  const font = () => ({ variable: '--font-x', className: 'font-x' });
  return { Inter: font, Noto_Sans_Gujarati: font, Noto_Sans_Devanagari: font };
});

import ContentPage, { dynamicParams, generateMetadata, generateStaticParams } from '@/app/[...slug]/page';
import { metadata as rootMeta } from '@/app/layout';
import { metadata as loginMeta } from '@/app/login/layout';
import { metadata as notFoundMeta } from '@/app/not-found';
import { metadata as landingMeta } from '@/app/page';
import robots, { dynamic as robotsDynamic } from '@/app/robots';
import sitemap, { dynamic as sitemapDynamic } from '@/app/sitemap';
import { metadata as workspaceMeta } from '@/app/workspace/layout';
import { OG_IMAGE } from '@/lib/site';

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

describe('titles, indexing and the social preview', () => {
  it('sign-in and workspace have their own title and description and ask not to be indexed; 404 has a title', () => {
    for (const [meta, title] of [[loginMeta, 'Sign in'], [workspaceMeta, 'Workspace'], [notFoundMeta, 'Page not found']] as const) {
      expect(meta.title).toBe(title);
      expect(meta.description).toBeTruthy();
    }
    expect(loginMeta.robots).toEqual({ index: false, follow: false });
    expect(workspaceMeta.robots).toEqual({ index: false, follow: false });
    expect(rootMeta.robots).toBeUndefined(); // the public pages stay indexable
  });

  it('lists terms and privacy in the sitemap, and only pages that may be indexed', () => {
    const urls = sitemap().map((e) => e.url);
    expect(urls).toEqual(expect.arrayContaining([expect.stringMatching(/\/terms\/$/), expect.stringMatching(/\/privacy\/$/)]));
    expect(urls.some((u) => /\/(login|workspace)\//.test(u))).toBe(false);
  });

  it('points every page that sets its own Open Graph at the same absolute 1200x630 image', async () => {
    expect(OG_IMAGE).toMatchObject({ width: 1200, height: 630 });
    expect(OG_IMAGE.url).toMatch(/^https?:\/\/.+\/og\.png$/);
    expect(rootMeta.openGraph).toMatchObject({ images: [OG_IMAGE] });
    expect(rootMeta.twitter).toMatchObject({ card: 'summary_large_image', images: [OG_IMAGE] });
    expect(landingMeta.openGraph).toMatchObject({ images: [OG_IMAGE] });
    expect((await generateMetadata(params('terms'))).openGraph).toMatchObject({ images: [OG_IMAGE] });
  });

  it('has a favicon (svg and png) and an apple touch icon', () => {
    const icons = rootMeta.icons as { icon: { url: string }[]; apple: string };
    expect(icons.icon.map((i) => i.url)).toEqual(expect.arrayContaining([expect.stringMatching(/\/icon\.svg$/), expect.stringMatching(/\/icon-32\.png$/)]));
    expect(icons.apple).toMatch(/\/apple-touch-icon\.png$/);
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

  it('terms and privacy name the contact address and keep to the public copy rules', async () => {
    for (const slug of ['terms', 'privacy']) {
      const { container } = render(await ContentPage(params(slug)));
      const text = container.textContent ?? '';
      expect(container.querySelector('a[href="mailto:rdodiya2601@gmail.com"]'), slug).toBeTruthy();
      // no algorithm or engine names, no statement about what is not encrypted, no tax or country words, no totals claims, no company
      expect(text, slug).not.toMatch(/\bAES\b|GCM|SQLCipher|Fernet|OCR|tesseract|ocria|llama|paddle/i);
      expect(text, slug).not.toMatch(/not (yet )?encrypted|unencrypted|in the clear/i);
      expect(text, slug).not.toMatch(/\bGST|India|rupee|balance|totals?\b|governing law|Pvt|Ltd|certified|ISO ?27001|SOC ?2/i);
      cleanup();
    }
  });

  it('terms page says the result must be reviewed, keeps files for 30 days and calls Drive planned', async () => {
    render(await ContentPage(params('terms')));
    expect(screen.getByRole('heading', { level: 1, name: 'Terms' })).toBeTruthy();
    const text = document.body.textContent ?? '';
    expect(text).toMatch(/responsible for reviewing the result against the original/);
    expect(text).toMatch(/kept for 30 days/);
    expect(text).toMatch(/Planned, such as saving to your own Google Drive, are not available/);
  });

  it('pricing page says plainly that plans and prices are not set yet, with no price figures', async () => {
    render(await ContentPage(params('pricing')));
    const text = document.body.textContent ?? '';
    expect(text).toMatch(/not set yet/i);
    expect(text).not.toMatch(/₹|Rs\.?\s?\d|INR|\$\s?\d/);
  });

  it('every page that lists inputs names all of them (PDF, JPG, PNG, TIFF, Word) and claims no Tally export', async () => {
    for (const slug of [['bank-statements'], ['convert', 'pdf-to-excel'], ['how-to', 'bank-statement-to-excel'], ['invoices']]) {
      const { container } = render(await ContentPage(params(...slug)));
      const text = container.textContent ?? '';
      expect(text, slug.join('/')).toMatch(/PDF/);
      expect(text, slug.join('/')).toMatch(/JPG/);
      expect(text, slug.join('/')).toMatch(/PNG/);
      expect(text, slug.join('/')).toMatch(/TIFF/);
      expect(text, slug.join('/')).toMatch(/Word file \(\.docx\)/);
      expect(text, slug.join('/')).not.toMatch(/tally/i);
      cleanup();
    }
    const { container } = render(await ContentPage(params('bank-statements')));
    expect(container.textContent).toMatch(/Pictures inside a Word file are not read/);
  });

  it('keeps internal links inside the app (they go through next/link, so the base path is added)', async () => {
    render(await ContentPage(params('bank-statements')));
    // next/link adds the trailing slash itself in the real build (trailingSlash: true); compare without it.
    const hrefs = screen.getAllByRole('link').map((a) => a.getAttribute('href')?.replace(/\/$/, ''));
    expect(hrefs).toEqual(expect.arrayContaining(['/workspace', '/how-to/bank-statement-to-excel']));
  });
});
