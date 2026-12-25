import { act, cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

const nav = vi.hoisted(() => ({ path: '/' }));
vi.mock('next/navigation', () => ({ usePathname: () => nav.path }));

import Landing from '@/app/page';
import ContactForm from '@/components/ContactForm';
import LandingDemo from '@/components/LandingDemo';
import PublicOnly from '@/components/PublicOnly';

function reducedMotion(reduced: boolean) {
  vi.stubGlobal('matchMedia', (q: string) => ({
    matches: reduced && q.includes('prefers-reduced-motion'), media: q,
    addEventListener() {}, removeEventListener() {}, addListener() {}, removeListener() {},
  }));
}
const status = () => screen.getByRole('status').textContent ?? '';
const tick = (ms: number) => act(() => { vi.advanceTimersByTime(ms); });

beforeEach(() => { vi.useFakeTimers(); nav.path = '/'; });
afterEach(() => { cleanup(); vi.useRealTimers(); vi.unstubAllGlobals(); });

const balance7 = () => screen.getByRole('cell', { name: /^33,[56]30\.00$/ });

describe('landing demo (DESIGN.md Motion 10)', () => {
  it('shows row 7 as read, then after 1200ms the correction a user makes, saved as a new revision', () => {
    reducedMotion(false);
    render(<LandingDemo />);
    expect(balance7().textContent).toBe('33,630.00');
    expect(balance7().className).not.toContain('is-changed');
    expect(status()).toMatch(/Row 7 was read as 33,630\.00\. Compare it with the original line/);

    tick(1199);
    expect(balance7().textContent).toBe('33,630.00');
    tick(1);
    expect(balance7().textContent).toBe('33,530.00');
    expect(balance7().className).toContain('is-changed');
    expect(status()).toMatch(/Row 7 corrected to 33,530\.00\. Saved as revision 2, edited by you/);
  });

  it('makes no check claim: no marks, no flagged row, no ring', () => {
    reducedMotion(false);
    const { container } = render(<LandingDemo />);
    expect(container.querySelector('.mk-ok, .mk-fail, .mk-swap, .is-fail, .cell-fail')).toBeNull();
    expect(container.textContent).not.toMatch(/agrees|check|flag|needs review/i);
  });

  it('Replay goes back to the reading and repeats the correction', () => {
    reducedMotion(false);
    render(<LandingDemo />);
    tick(1200);
    fireEvent.click(screen.getByRole('button', { name: 'Replay' }));
    expect(balance7().textContent).toBe('33,630.00');
    tick(1200);
    expect(balance7().textContent).toBe('33,530.00');
  });

  it('with reduced motion shows the end state straight away, and Replay swaps instantly', () => {
    reducedMotion(true);
    render(<LandingDemo />);
    expect(balance7().textContent).toBe('33,530.00'); // no wait
    fireEvent.click(screen.getByRole('button', { name: 'Replay' }));
    expect(balance7().textContent).toBe('33,630.00'); // swapped at once, no timer needed
    tick(1200);
    expect(balance7().textContent).toBe('33,530.00');
  });

  it('labels the data as sample data, not a real statement, and tags Gujarati text with its language', () => {
    reducedMotion(false);
    const { container } = render(<LandingDemo />);
    expect(screen.getByText('Sample data, not a real statement')).toBeTruthy();
    expect(container.querySelector('[lang="gu"]')).toBeTruthy();
  });
});

describe('landing page', () => {
  it('has the headline and actions that lead to existing routes', () => {
    reducedMotion(false);
    render(<Landing />);
    expect(screen.getByRole('heading', { level: 1 }).textContent).toBe('PDFs and scans in. Reviewed Excel out.');
    // next/link adds the trailing slash itself in the real build (trailingSlash: true); compare without it.
    const href = (name: string) => screen.getAllByRole('link', { name }).map((a) => a.getAttribute('href')?.replace(/\/$/, ''));
    expect(href('Upload a file')).toContain('/workspace');
    expect(href('See a sample')).toEqual(['/login']);
    expect(document.querySelector('[lang="gu"]')).toBeTruthy();
    expect(document.querySelector('[lang="hi"]')).toBeTruthy();
  });

  it('states the retention facts without inventing numbers about customers', () => {
    reducedMotion(false);
    render(<Landing />);
    const text = document.body.textContent ?? '';
    expect(text).toContain('kept for 30 days');
    expect(text).toContain('Your file, and everything read from it, is stored encrypted');
    expect(text).toContain('Stored encrypted');
    // The strip walks upload, stored encrypted, reviewed, deleted, and the page never over-claims.
    expect([...document.querySelectorAll('.vault > li h3')].map((h) => h.textContent)).toEqual(['Upload', 'Stored encrypted', 'Reviewed by you', 'Deleted']);
    expect(text).not.toMatch(/end-to-end|zero-knowledge|bank-grade|military|not even us|nobody can read/i);
    expect(text).not.toMatch(/\b(customers|rated|ratings|reviews|testimonials)\b|trusted by/i);
  });

  it('never names an engine, a model or an encryption algorithm, in text or in image descriptions', () => {
    reducedMotion(false);
    render(<Landing />);
    const alts = [...document.querySelectorAll('img, [role="img"]')].map((e) => e.getAttribute('alt') ?? e.getAttribute('aria-label') ?? '');
    const all = `${document.body.textContent} ${alts.join(' ')}`;
    expect(all).not.toMatch(/ocria|llama|liteparse|tesseract|paddle|\bAES\b|\bRSA\b|accuracy|\d+\s?%/i);
  });
});

describe('how a job runs (DESIGN.md Motion 12)', () => {
  it('walks through the four steps in order, each beside a crop of the app with a description', () => {
    reducedMotion(false);
    render(<Landing />);
    const list = document.querySelector('.flow')!;
    const steps = [...list.querySelectorAll(':scope > li')];
    expect(steps.map((li) => li.querySelector('h3')?.textContent)).toEqual([
      'Step 1: Upload', 'Step 2: Preview', 'Step 3: Edit and search', 'Step 4: Export',
    ]);
    steps.forEach((li) => expect(li.querySelector('.flow-fig img[alt]:not([alt=""])')).toBeTruthy());
    // A connector between steps, none after the last.
    expect(steps.map((li) => !!li.querySelector('.flow-link'))).toEqual([true, true, true, false]);
  });

  it('loads each screenshot lazily with its size set, one image per theme from public/landing/', () => {
    reducedMotion(false);
    render(<Landing />);
    const imgs = [...document.querySelectorAll<HTMLImageElement>('.flow img')];
    expect(imgs.length).toBe(10); // upload, review, edit, search, export: light and dark
    for (const img of imgs) {
      expect(img.getAttribute('loading')).toBe('lazy');
      expect(Number(img.getAttribute('width'))).toBeGreaterThan(0);
      expect(Number(img.getAttribute('height'))).toBeGreaterThan(0);
      expect(img.getAttribute('src')).toMatch(/\/landing\/[a-z]+-(light|dark)\.webp$/);
    }
    expect(imgs.filter((i) => i.closest('picture')?.className === 'only-dark').length).toBe(imgs.length / 2);
    // Every wide crop has a narrower, legible crop for phones (the upload box is already small).
    const phone = [...document.querySelectorAll('picture.only-light source[media="(max-width: 640px)"]')].map((s) => s.getAttribute('srcset')?.match(/landing\/([a-z-]+)-light\.webp$/)?.[1]);
    expect(phone).toEqual(['review-m', 'edit-m', 'search-m', 'export-m']);
  });

  it('the page-to-rows figure lands every numbered transaction as one row, and is labelled as sample data', () => {
    reducedMotion(false);
    render(<Landing />);
    const fig = document.querySelector('.p2r')!;
    const txns = fig.querySelectorAll('.p2r-page .p2r-txn');
    const rows = fig.querySelectorAll('.p2r-sheet tbody tr');
    expect(txns.length).toBe(5);
    expect(rows.length).toBe(txns.length);
    // A description wrapped over three lines on the page is one cell in the table.
    expect(txns[1].querySelectorAll('.p2r-line').length).toBe(3);
    expect(rows[1].querySelector('.p2r-desc')?.textContent).toBe('TRANSFER CR-Oakwood Traders-Invoice 2231 April supply');
    expect(fig.querySelector('.p2r-label')?.textContent).toBe('Sample data, not a real statement');
    // The customer block is drawn but never shown as extracted.
    expect(fig.querySelector('.p2r-sheet')?.textContent).not.toMatch(/Morgan|XXXXXX7342/);
    expect(fig.querySelector('[lang="gu"]')).toBeTruthy();
  });
});

describe('no balance or totals check is claimed (the app does not do one)', () => {
  const CLAIM = /\bcheck(s|ed|ing)?\b|\bflag|needs review|\btotals?\b|agrees?\b|validat|running balance|does not match/i;

  it('on the landing page, outside the contact form', () => {
    reducedMotion(false);
    render(<Landing />);
    document.querySelector('#contact form')?.remove();
    const alts = [...document.querySelectorAll('img, [role="img"], [aria-label]')].map((e) => e.getAttribute('alt') ?? e.getAttribute('aria-label') ?? '');
    expect(`${document.body.textContent} ${alts.join(' ')}`).not.toMatch(CLAIM);
    expect(document.querySelector('.mk-fail, .is-fail, .cell-fail')).toBeNull();
  });

  it('in the public pages under content/', async () => {
    const { readFileSync, readdirSync } = await import('node:fs');
    const { join } = await import('node:path');
    const walk = (d: string): string[] => readdirSync(d, { withFileTypes: true }).flatMap((e) => (e.isDirectory() ? walk(join(d, e.name)) : [join(d, e.name)]));
    for (const file of walk(join(process.cwd(), 'content')).filter((f) => f.endsWith('.md'))) {
      expect(readFileSync(file, 'utf8'), file).not.toMatch(CLAIM);
    }
  });
});

describe('the public site is for everyone, not one country', () => {
  const LOCAL = /\bGST|\bCGST|Tally|\bUPI\b|\bNEFT\b|\bIMPS\b|₹|\brupees?\b|\bINR\b|\blakh|\bIndia|\bCA firms?\b|Vadodara|\d,\d\d,\d\d\d\.\d\d/i;

  it('the landing names no India-specific tax, payment, currency, place or lakh-grouped amount', () => {
    reducedMotion(false);
    render(<Landing />);
    const alts = [...document.querySelectorAll('img, [role="img"], [aria-label]')].map((e) => e.getAttribute('alt') ?? e.getAttribute('aria-label') ?? '');
    expect(`${document.body.textContent} ${alts.join(' ')}`).not.toMatch(LOCAL);
  });

  it('nor do the pages under content/', async () => {
    const { readFileSync, readdirSync } = await import('node:fs');
    const { join } = await import('node:path');
    const walk = (d: string): string[] => readdirSync(d, { withFileTypes: true }).flatMap((e) => (e.isDirectory() ? walk(join(d, e.name)) : [join(d, e.name)]));
    for (const file of walk(join(process.cwd(), 'content')).filter((f) => f.endsWith('.md'))) {
      expect(readFileSync(file, 'utf8'), file).not.toMatch(LOCAL);
    }
  });

  it('states the three languages and offers more on request, with a link to contact', () => {
    reducedMotion(false);
    render(<Landing />);
    const contact = screen.getByRole('link', { name: 'contact us right away' });
    expect(contact.getAttribute('href')).toMatch(/#contact$/);
    expect(contact.closest('p')?.textContent).toMatch(/Gujarati, Hindi and English documents are supported today.*Need another language\?/);
  });
});

describe('contact us for firms', () => {
  const config = (body: object) => vi.stubGlobal('fetch', vi.fn(async () => ({ ok: true, json: async () => body }) as Response));

  it('without a contactEmail the form shows, submit is disabled and it says enquiries are not set up', async () => {
    vi.useRealTimers();
    config({ apiBase: 'http://api.test', contactEmail: '' });
    render(<ContactForm />);
    expect(await screen.findByText(/Enquiries are not set up yet/)).toBeTruthy();
    expect((screen.getByRole('button', { name: 'Write to us' }) as HTMLButtonElement).disabled).toBe(true);
    expect(screen.getByLabelText('Firm name')).toBeTruthy();
    expect(screen.getByLabelText(/Phone/)).toBeTruthy();
  });

  it('with a contactEmail, an incomplete form names each problem and focuses the first', async () => {
    vi.useRealTimers();
    config({ apiBase: 'http://api.test', contactEmail: 'hello@example.org' });
    render(<ContactForm />);
    const send = screen.getByRole('button', { name: 'Write to us' }) as HTMLButtonElement;
    await waitFor(() => expect(send.disabled).toBe(false));
    fireEvent.change(screen.getByLabelText('Your name'), { target: { value: 'Asha' } });
    fireEvent.click(send);
    expect(screen.getByText('Enter your firm’s name.')).toBeTruthy();
    expect(screen.getByLabelText('Firm name').getAttribute('aria-invalid')).toBe('true');
    expect(document.activeElement).toBe(screen.getByLabelText('Firm name'));
    expect(screen.queryByText('Enter your name.')).toBeNull();
  });

  it('the landing page has the contact section at #contact', () => {
    reducedMotion(false);
    render(<Landing />);
    expect(document.getElementById('contact')?.querySelector('form')).toBeTruthy();
  });
});

describe('public chrome', () => {
  it('shows on public pages and hides inside the workspace', () => {
    const { rerender } = render(<PublicOnly><a href="/pricing/">Pricing</a></PublicOnly>);
    expect(screen.getByRole('link', { name: 'Pricing' })).toBeTruthy();
    nav.path = '/workspace/history/';
    rerender(<PublicOnly><a href="/pricing/">Pricing</a></PublicOnly>);
    expect(screen.queryByRole('link', { name: 'Pricing' })).toBeNull();
  });
});
