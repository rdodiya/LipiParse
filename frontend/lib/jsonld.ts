// Structured data (schema.org JSON-LD) for the home page. Only facts the site already states:
// no Offer (prices are not set), no ratings or reviews, no address or phone.
import { absUrl } from '@/lib/site';

const NAME = 'LipiParse';

export function organizationLd() {
  return {
    '@context': 'https://schema.org',
    '@type': 'Organization',
    name: NAME,
    url: absUrl('/'),
    logo: absUrl('/apple-touch-icon.png'),
  };
}

export function softwareApplicationLd(description: string) {
  return {
    '@context': 'https://schema.org',
    '@type': 'SoftwareApplication',
    name: NAME,
    url: absUrl('/'),
    description,
    applicationCategory: 'FinanceApplication',
    operatingSystem: 'Web',
  };
}

export function webPageLd({ title, description, path }: { title: string; description: string; path: string }) {
  const url = absUrl(path);
  return {
    '@context': 'https://schema.org',
    '@type': 'WebPage',
    name: title,
    description,
    url,
    isPartOf: { '@type': 'WebSite', name: NAME, url: absUrl('/') },
  };
}

/** The script body: JSON with `<` escaped, so no value can close the tag early. */
export const jsonLdText = (data: object) => JSON.stringify(data).replace(/</g, '\\u003c');
