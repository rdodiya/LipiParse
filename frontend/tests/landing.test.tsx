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
    expect(screen.queryByRole('link', { name: 'See a sample' })).toBeNull();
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

  it('says each retention fact once: the journey carries encryption and 30 days, the fact cards add only what is new', () => {
    reducedMotion(false);
    render(<Landing />);
    expect([...document.querySelectorAll('.facts .big')].map((e) => e.textContent?.replace(/\s+/g, ' ').trim())).toEqual(['7-day grace', 'Saving to Google Drive Planned']);
    const journey = document.querySelector('.vault')!.textContent ?? '';
    expect(journey).toMatch(/search text/);
    expect(journey).toMatch(/30 days/);
    expect(document.body.textContent?.match(/Stored encrypted/g)).toHaveLength(1);
  });

  it('shows Debit and Credit as columns that a phone can drop, so the corrected Balance stays in view', () => {
    reducedMotion(false);
    render(<LandingDemo />);
    const grid = screen.getByRole('table', { name: 'Sample extracted rows' });
    const dropped = [...grid.querySelectorAll('.c-dc')].map((e) => e.textContent);
    expect(dropped.slice(0, 2)).toEqual(['Debit', 'Credit']);
    expect(grid.querySelectorAll('thead th:not(.c-dc)')).toHaveLength(4); // #, Date, Narration, Balance
  });

  it('lists every input type, says what a Word file gives up, and claims no Tally export', () => {
    reducedMotion(false);
    render(<Landing />);
    const text = document.body.textContent ?? '';
    expect(text).toMatch(/Digital PDFs, scanned PDFs, phone photos \(JPG, PNG, TIFF\) and Word files \(\.docx\)/);
    expect(text).toMatch(/pictures inside it are not read/);
    expect(text).toMatch(/A PDF, a scan, a phone photo or a Word file/);
    expect(text).not.toMatch(/tally/i);
  });

  it('says Google Drive saving is planned and claims no working Drive', () => {
    reducedMotion(false);
    render(<Landing />);
    const card = screen.getByText('Saving to Google Drive').closest('.card')!;
    expect(card.textContent).toMatch(/Planned/);
    expect(card.textContent).toMatch(/not available yet/i);
    expect(document.body.textContent).not.toMatch(/sign-in token for your Google Drive|save results to this folder/i);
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
    // Step 2 is drawn in HTML (readable at any width); the others are crops of the app.
    steps.forEach((li, i) => expect(li.querySelector(i === 1 ? '.flow-fig [role="img"][aria-label]' : '.flow-fig img[alt]:not([alt=""])')).toBeTruthy());
    // A connector between steps, none after the last.
    expect(steps.map((li) => !!li.querySelector('.flow-link'))).toEqual([true, true, true, false]);
  });

  it('loads each screenshot lazily with its size set, one image per theme from public/landing/', () => {
    reducedMotion(false);
    render(<Landing />);
    const imgs = [...document.querySelectorAll<HTMLImageElement>('.flow img')];
    expect(imgs.length).toBe(8); // upload, edit, search, export: light and dark (the preview step is drawn in HTML)
    for (const img of imgs) {
      expect(img.getAttribute('loading')).toBe('lazy');
      expect(Number(img.getAttribute('width'))).toBeGreaterThan(0);
      expect(Number(img.getAttribute('height'))).toBeGreaterThan(0);
      expect(img.getAttribute('src')).toMatch(/\/landing\/[a-z]+-(light|dark)\.webp$/);
    }
    expect(imgs.filter((i) => i.closest('picture')?.className === 'only-dark').length).toBe(imgs.length / 2);
    // Every wide crop has a narrower, legible crop for phones (the upload box is already small).
    const phone = [...document.querySelectorAll('picture.only-light source[media="(max-width: 640px)"]')].map((s) => s.getAttribute('srcset')?.match(/landing\/([a-z-]+)-light\.webp$/)?.[1]);
    expect(phone).toEqual(['edit-m', 'search-m', 'export-m']);
  });

  it('draws the preview step as text: the original line for row 7 above the rows, row 7 selected, labelled as sample data', () => {
    reducedMotion(false);
    render(<Landing />);
    const fig = document.querySelector('.pv')!;
    expect(fig.getAttribute('aria-label')).toMatch(/Sample data, not a real statement/);
    expect(fig.querySelectorAll('.doc-line')).toHaveLength(3);
    expect(fig.querySelector('.doc-line.is-line')?.textContent).toContain('Transfer / Oakwood Traders');
    expect(fig.querySelector('.doc-line.is-line')?.textContent).toContain('33,530.00');
    expect(fig.querySelector('tr.is-sel')?.textContent).toContain('33,630.00');
    expect(fig.querySelectorAll('tbody tr')).toHaveLength(3);
  });

  it('the page figure marks four parts and the sheet lays them out in the order the Excel file is written, labelled as sample data', () => {
    reducedMotion(false);
    render(<Landing />);
    expect(document.querySelector('#read')?.textContent).toBe('The whole page, not just the rows');
    const fig = document.querySelector('.p2r')!;
    expect([...fig.querySelectorAll('.p2r-page .p2r-chip')].map((c) => c.textContent)).toEqual(['1 Picture', '2 Details above', '3 Table', '4 Text after']);
    // The sheet: picture rows, empty row, details (bank name alone, then label | value), empty row, header and table rows, empty row, footer text.
    const rows = [...fig.querySelectorAll('.p2r-sheet tbody tr')];
    const text = (tr: Element) => [...tr.querySelectorAll('td:not(.p2r-gut):not(.p2r-pic)')].map((td) => td.textContent).filter(Boolean);
    expect(rows.map((tr) => tr.querySelector('th')?.textContent)).toEqual(rows.map((_, i) => String(i + 1)));
    expect(rows.map(text)).toEqual([
      [], [], [], ['Harbor Sample Bank'], ['Account holder', 'Alex J. Morgan'], ['Account no.', 'XXXXXX7342'], ['Address', '12 Sample Street, Riverside'], [],
      ['Date', 'Description', 'Debit', 'Credit', 'Balance'],
      ['02-04-26', 'CARD 4821/Northwind Grocers/groceries', '1,250.00', '48,750.00'],
      ['04-04-26', 'TRANSFER CR-Oakwood Traders-Invoice 2231 April supply', '6,000.00', '54,750.00'],
      ['10-04-26', 'ભાડું દુકાન નં. 4/Rent April', '1,800.00', '52,950.00'],
      ['15-04-26', 'TRANSFER/ग्राहक भुगतान/Order 7781', '2,730.00', '55,680.00'],
      [], ['Computer-generated, no signature required.'],
    ]);
    expect(rows[0].querySelector('.p2r-pic .p2r-logo')).toBeTruthy(); // the picture sits in the first rows, before any text
    // The gutter numbers match the chips and each spans its part's rows.
    expect([...fig.querySelectorAll('.p2r-sheet .p2r-tag')].map((t) => [t.textContent, t.parentElement?.getAttribute('rowspan')])).toEqual([['1', '2'], ['2', '4'], ['3', '5'], ['4', '1']]);
    expect(fig.querySelector('.p2r-label')?.textContent).toBe('Sample data, not a real statement');
    expect(fig.querySelectorAll('.p2r-page .p2r-txn').length).toBe(4);
    expect(fig.querySelectorAll('.p2r-page .p2r-txn')[1].querySelectorAll('.p2r-line').length).toBe(3); // a description wrapped over three lines
    expect(fig.querySelector('[lang="gu"]')).toBeTruthy();
    expect(fig.querySelector('[lang="hi"]')).toBeTruthy();
    // What the figure says about pictures and the editor matches the code: pictures only in the Excel file, no full-page scans, and a review.
    const note = fig.querySelector('figcaption')?.textContent ?? '';
    expect(note).toMatch(/Pictures are in the Excel file only/);
    expect(note).toMatch(/full-page scans are not copied/);
    expect(note).toMatch(/look them over before you export/);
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
    const contact = screen.getByRole('link', { name: 'contact us' });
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
