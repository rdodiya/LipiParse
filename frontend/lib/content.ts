// Markdown content pages (frontend/content/**/*.md). Read at build time only: the site is a static export,
// so there is no server to read files at runtime. Front matter: title and description are required.
import { readdirSync, readFileSync } from 'node:fs';
import { join, relative, sep } from 'node:path';
import matter from 'gray-matter';

const DIR = join(process.cwd(), 'content');

export interface ContentPage {
  /** Path segments, from the file path: content/how-to/x.md -> ['how-to', 'x'] */
  slug: string[];
  title: string;
  description: string;
  body: string;
  /** Optional action under the lead: label and an in-app path. */
  cta?: { label: string; href: string };
  /** Optional label above the title, for example "Planned". */
  status?: string;
}

const files = (dir: string): string[] =>
  readdirSync(dir, { withFileTypes: true }).flatMap((e) => (e.isDirectory() ? files(join(dir, e.name)) : e.name.endsWith('.md') ? [join(dir, e.name)] : []));

export function allPages(dir = DIR): ContentPage[] {
  return files(dir).sort().map((file) => {
    const { data, content } = matter(readFileSync(file, 'utf8'));
    for (const key of ['title', 'description'] as const) {
      if (typeof data[key] !== 'string' || !data[key].trim()) throw new Error(`${relative(dir, file)}: front matter needs a "${key}"`);
    }
    const cta = typeof data.cta === 'string' && typeof data.ctaHref === 'string' ? { label: data.cta, href: data.ctaHref } : undefined;
    const status = typeof data.status === 'string' ? data.status : undefined;
    return { slug: relative(dir, file).replace(/\.md$/, '').split(sep), title: data.title, description: data.description, body: content, cta, status };
  });
}

/** Looked up in the list of known files, never by building a path from the slug, so "../x" finds nothing. */
export const getPage = (slug: string[]) => allPages().find((p) => p.slug.length === slug.length && p.slug.every((s, i) => s === slug[i]));
