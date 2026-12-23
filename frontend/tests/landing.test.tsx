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
const row7 = () => screen.getByRole('cell', { name: /^2,13,[56]30\.00$/ }).closest('tr') as HTMLElement;
const status = () => screen.getByRole('status').textContent ?? '';
const tick = (ms: number) => act(() => { vi.advanceTimersByTime(ms); });

beforeEach(() => { vi.useFakeTimers(); nav.path = '/'; });
afterEach(() => { cleanup(); vi.useRealTimers(); vi.unstubAllGlobals(); });

describe('landing demo (DESIGN.md Motion 10)', () => {
  it('starts with row 7 failing, then after 600ms corrects the balance and clears the check', () => {
    reducedMotion(false);
    render(<LandingDemo />);
    expect(screen.getByRole('cell', { name: '2,13,630.00' })).toBeTruthy();
    expect(row7().className).toContain('is-fail');
    expect(row7().querySelector('.mk-swap')?.getAttribute('data-ok')).toBe('false');
    expect(status()).toMatch(/Row 7: read 2,13,630\.00\. The original says 2,13,530\.00/);

    tick(599);
    expect(screen.queryByRole('cell', { name: '2,13,530.00' })).toBeNull();
    tick(1);
    expect(screen.getByRole('cell', { name: '2,13,530.00' })).toBeTruthy();
    expect(row7().className).not.toContain('is-fail');
    expect(row7().querySelector('.mk-swap')?.getAttribute('data-ok')).toBe('true');
    expect(status()).toMatch(/Row 7 now agrees with the original/);
  });

  it('Replay goes back to the failing state and repeats the correction', () => {
    reducedMotion(false);
    render(<LandingDemo />);
    tick(600);
    fireEvent.click(screen.getByRole('button', { name: 'Replay' }));
    expect(screen.getByRole('cell', { name: '2,13,630.00' })).toBeTruthy();
    expect(status()).toMatch(/Row 7: read/);
    tick(600);
    expect(screen.getByRole('cell', { name: '2,13,530.00' })).toBeTruthy();
    expect(status()).toMatch(/now agrees/);
  });

  it('with reduced motion shows the end state straight away, and Replay swaps instantly', () => {
    reducedMotion(true);
    render(<LandingDemo />);
    expect(screen.getByRole('cell', { name: '2,13,530.00' })).toBeTruthy(); // no 600ms wait
    expect(row7().className).not.toContain('is-fail');
    fireEvent.click(screen.getByRole('button', { name: 'Replay' }));
    expect(screen.getByRole('cell', { name: '2,13,630.00' })).toBeTruthy(); // swapped at once, no timer needed
    tick(600);
    expect(screen.getByRole('cell', { name: '2,13,530.00' })).toBeTruthy();
  });

  it('labels the data as sample data and tags Gujarati text with its language', () => {
    reducedMotion(false);
    const { container } = render(<LandingDemo />);
    expect(screen.getByText(/Sample data/)).toBeTruthy();
    expect(container.querySelector('[lang="gu"]')).toBeTruthy();
  });
});

describe('landing page', () => {
  it('has the headline and actions that lead to existing routes', () => {
    reducedMotion(false);
    render(<Landing />);
    expect(screen.getByRole('heading', { level: 1 }).textContent).toBe('PDFs and scans in. Checked Excel out.');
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
    expect(text).toContain('Every stored file is protected with strong encryption');
    expect(text).toContain('Files encrypted');
    expect(text).not.toMatch(/\b(customers|rated|ratings|reviews|testimonials)\b|trusted by/i);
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
