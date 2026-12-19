import type { MetadataRoute } from 'next';
import { BASE_PATH, absUrl } from '@/lib/site';

export const dynamic = 'force-static';

export default function robots(): MetadataRoute.Robots {
  return {
    rules: { userAgent: '*', allow: '/', disallow: [`${BASE_PATH}/workspace/`, `${BASE_PATH}/login/`] },
    sitemap: absUrl('/sitemap.xml'),
  };
}
