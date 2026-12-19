import { mkdirSync, mkdtempSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { describe, expect, it } from 'vitest';
import { allPages, getPage } from '@/lib/content';

describe('content loader', () => {
  it('lists nested markdown files with slug, title, description and body', () => {
    const pages = allPages();
    const slugs = pages.map((p) => p.slug.join('/'));
    expect(slugs).toEqual(expect.arrayContaining(['privacy', 'pricing', 'bank-statements', 'convert/pdf-to-excel', 'how-to/bank-statement-to-excel']));
    for (const p of pages) {
      expect(p.title, p.slug.join('/')).not.toBe('');
      expect(p.description, p.slug.join('/')).not.toBe('');
      expect(p.body.trim(), p.slug.join('/')).not.toBe('');
    }
  });

  it('finds a page by slug and returns undefined for anything else, including path tricks', () => {
    expect(getPage(['convert', 'pdf-to-excel'])?.title).toBeTruthy();
    expect(getPage(['nope'])).toBeUndefined();
    expect(getPage(['..', 'package'])).toBeUndefined();
    expect(getPage([])).toBeUndefined();
  });

  it('fails the build, naming the file, when front matter lacks a description', () => {
    const dir = mkdtempSync(join(tmpdir(), 'lp-content-'));
    mkdirSync(join(dir, 'a'));
    writeFileSync(join(dir, 'a', 'broken.md'), '---\ntitle: Broken\n---\nBody\n');
    expect(() => allPages(dir)).toThrow(/broken\.md.*description/);
  });
});
