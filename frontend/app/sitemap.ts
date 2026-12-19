import type { MetadataRoute } from 'next';
import { allPages } from '@/lib/content';
import { absUrl } from '@/lib/site';

export const dynamic = 'force-static';

// Public pages only: the login page and the workspace are not for search engines.
export default function sitemap(): MetadataRoute.Sitemap {
  return ['/', ...allPages().map((p) => `/${p.slug.join('/')}/`)].map((path) => ({ url: absUrl(path) }));
}
