import type { MetadataRoute } from 'next';
import { BASE_PATH, absUrl } from '@/lib/site';

export const dynamic = 'force-static';

// Crawlers read only /robots.txt at the host root. On a project path (https://host/LipiParse/robots.txt, as on GitHub Pages)
// they ignore this file, so the pages' own noindex (login and workspace layouts) is what keeps them out; on a custom domain
// with no base path this file is read as written.
export default function robots(): MetadataRoute.Robots {
  return {
    rules: { userAgent: '*', allow: '/', disallow: [`${BASE_PATH}/workspace/`, `${BASE_PATH}/login/`] },
    sitemap: absUrl('/sitemap.xml'),
  };
}
