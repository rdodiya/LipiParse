import { cleanup, render } from '@testing-library/react';
import { afterEach, describe, expect, it } from 'vitest';
import Landing from '@/app/page';
import { jsonLdText, organizationLd, softwareApplicationLd, webPageLd } from '@/lib/jsonld';
import { SITE_ORIGIN } from '@/lib/site';

afterEach(cleanup);

describe('structured data', () => {
  it('describes the software as a finance web app, with no offer, rating, review, address or phone', () => {
    const d = softwareApplicationLd('A description.') as Record<string, unknown>;
    expect(d).toMatchObject({ '@context': 'https://schema.org', '@type': 'SoftwareApplication', name: 'LipiParse', applicationCategory: 'FinanceApplication', operatingSystem: 'Web', description: 'A description.' });
    expect(Object.keys(d).join()).not.toMatch(/offers|aggregateRating|review|address|telephone/i);
  });

  it('names the organization with absolute URLs and invents no address or phone', () => {
    const d = organizationLd() as Record<string, string>;
    expect(d).toMatchObject({ '@type': 'Organization', name: 'LipiParse' });
    expect(d.url.startsWith(SITE_ORIGIN)).toBe(true);
    expect(d.logo).toMatch(/^https?:\/\/.+\/apple-touch-icon\.png$/);
    expect(Object.keys(d).join()).not.toMatch(/address|telephone|email|sameAs/i);
  });

  it('escapes < so a value cannot close the script tag, and still parses back to the same data', () => {
    const data = { description: '</script><b>x</b>' };
    const text = jsonLdText(data);
    expect(text).not.toContain('<');
    expect(JSON.parse(text)).toEqual(data);
  });

  it('the landing page carries one SoftwareApplication and one Organization block, and nothing else', () => {
    render(<Landing />);
    const blocks = [...document.querySelectorAll('script[type="application/ld+json"]')].map((s) => JSON.parse(s.textContent ?? ''));
    expect(blocks.map((b) => b['@type'])).toEqual(['SoftwareApplication', 'Organization']);
  });

  it('builds WebPage structured data with absolute URLs for content pages', () => {
    const d = webPageLd({ title: 'Privacy', description: 'Privacy notes.', path: '/privacy/' }) as Record<string, unknown>;
    expect(d).toMatchObject({
      '@context': 'https://schema.org',
      '@type': 'WebPage',
      name: 'Privacy',
      description: 'Privacy notes.',
    });
    expect(String(d.url)).toMatch(/^https?:\/\/.+\/privacy\/$/);
    expect(Object.keys(d).join()).not.toMatch(/offers|aggregateRating|review/i);
  });
});
