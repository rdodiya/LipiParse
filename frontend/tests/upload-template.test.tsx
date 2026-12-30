import { cleanup, fireEvent, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

vi.mock('next/navigation', () => ({
  useRouter: () => ({ replace: vi.fn(), push: vi.fn() }),
  usePathname: () => '/workspace/',
  useSearchParams: () => new URLSearchParams(window.location.search),
}));

import Workspace from '@/app/workspace/page';
import { json, renderPage, signIn, stubCore, type Call } from './stubCore';

const PARTIES = [{ id: 'p1', name: 'Patel & Co' }, { id: 'p2', name: 'Mehta Textiles' }];
const TEMPLATES = [
  { id: 't0', name: 'Any bank', party_id: null, mapping: { date: 'Date' } },
  { id: 't1', name: 'Patel April layout', party_id: 'p1', mapping: { date: 'Date' } },
  { id: 't2', name: 'Mehta layout', party_id: 'p2', mapping: { date: 'Date' } },
];

function core(opts: { screens?: string[]; uploadError?: Response } = {}) {
  return stubCore(
    ({ method, path, url }) => {
      if (path === '/parties') return json(PARTIES);
      if (url.pathname === '/templates') {
        const party = url.searchParams.get('party_id');
        return json(TEMPLATES.filter((t) => (t.party_id ?? null) === (party ?? null)));
      }
      if (path === '/jobs' && method === 'POST') return opts.uploadError ?? json({ id: '101', status: 'queued', name: 'april.pdf' });
      if (path === '/jobs') return json([]);
      if (path === '/jobs/101') return json({ id: '101', status: 'queued', name: 'april.pdf' });
    },
    { screens: opts.screens ?? ['templates'] },
  );
}
const optionNames = () => screen.getAllByRole('option').map((o) => o.textContent);
const templateSelect = () => screen.findByRole('combobox', { name: 'Template' });
const partySelect = async () => {
  await screen.findByRole('option', { name: 'Mehta Textiles' });
  return screen.getByRole('combobox', { name: 'Party' });
};
const upload = async () => {
  await screen.findByText('Drop a PDF, image or Word file here');
  const input = document.querySelector('input[type=file]') as HTMLInputElement;
  fireEvent.change(input, { target: { files: [new File(['%PDF-1.4 x'], 'april.pdf', { type: 'application/pdf' })] } });
};
const posted = async (calls: Call[]) => {
  await waitFor(() => expect(calls.some((c) => c.method === 'POST' && c.path === '/jobs')).toBe(true));
  return calls.find((c) => c.method === 'POST' && c.path === '/jobs')!.body as FormData;
};

beforeEach(signIn);
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe('template picker at upload', () => {
  it('lists the no-party templates, defaults to None and sends template_id only when chosen', async () => {
    const calls = core();
    renderPage(<Workspace />);
    const select = await templateSelect();
    await screen.findByRole('option', { name: 'Any bank' });
    expect((select as HTMLSelectElement).value).toBe('');
    expect(screen.getByRole('option', { name: 'None' })).toBeTruthy();
    expect(screen.queryByRole('option', { name: 'Patel April layout' })).toBeNull();

    await upload();
    expect((await posted(calls)).has('template_id')).toBe(false);

    calls.length = 0;
    fireEvent.change(select, { target: { value: 't0' } });
    await upload();
    expect((await posted(calls)).get('template_id')).toBe('t0');
  });

  it('with a party chosen it lists that party\'s templates and the no-party ones, and resets when the party changes', async () => {
    const calls = core();
    renderPage(<Workspace />);
    fireEvent.change(await partySelect(), { target: { value: 'p1' } });
    await screen.findByRole('option', { name: 'Patel April layout' });
    expect(calls.some((c) => c.path === '/templates?party_id=p1')).toBe(true);
    expect(await screen.findByRole('option', { name: /Any bank/ })).toBeTruthy();
    expect(screen.queryByRole('option', { name: 'Mehta layout' })).toBeNull();

    fireEvent.change(await templateSelect(), { target: { value: 't1' } });
    expect((screen.getByRole('combobox', { name: 'Template' }) as HTMLSelectElement).value).toBe('t1');
    await upload();
    const form = await posted(calls);
    expect(form.get('party_id')).toBe('p1');
    expect(form.get('template_id')).toBe('t1');

    fireEvent.change(screen.getByRole('combobox', { name: 'Party' }), { target: { value: 'p2' } });
    await screen.findByRole('option', { name: 'Mehta layout' });
    expect((screen.getByRole('combobox', { name: 'Template' }) as HTMLSelectElement).value).toBe('');
    expect(optionNames()).not.toContain('Patel April layout');
  });

  it('is not shown, and asks for nothing, when the templates screen is off', async () => {
    const calls = core({ screens: ['upload'] });
    renderPage(<Workspace />);
    await partySelect();
    expect(screen.queryByRole('combobox', { name: 'Template' })).toBeNull();
    expect(calls.some((c) => c.path.startsWith('/templates'))).toBe(false);
  });

  it('explains a template_party_mismatch and what to change', async () => {
    core({ uploadError: json({ code: 'template_party_mismatch', message: 'That template belongs to another party.' }, 422) });
    renderPage(<Workspace />);
    fireEvent.change(await templateSelect(), { target: { value: '' } });
    await screen.findByRole('option', { name: 'Any bank' });
    fireEvent.change(screen.getByRole('combobox', { name: 'Template' }), { target: { value: 't0' } });
    await upload();
    const alert = await screen.findByRole('alert');
    expect(alert.textContent).toMatch(/belongs to another party/);
    expect(alert.textContent).toMatch(/set Template to None/);
  });
});
