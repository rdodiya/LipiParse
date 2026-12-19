import { cleanup, render, screen, within } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

const nav = vi.hoisted(() => ({ path: '/workspace/' }));
vi.mock('next/navigation', () => ({
  useRouter: () => ({ replace: vi.fn(), push: vi.fn() }),
  usePathname: () => nav.path,
  useSearchParams: () => new URLSearchParams(),
}));

import Providers from '@/app/providers';
import Compare from '@/app/workspace/compare/page';
import WorkspaceLayout from '@/app/workspace/layout';
import Plans from '@/app/workspace/plans/page';
import Templates from '@/app/workspace/templates/page';
import { json, signIn, stubCore } from './stubCore';

beforeEach(signIn);
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  nav.path = '/workspace/';
});

const open = (screens: string[], page: React.ReactNode = 'page') => {
  stubCore(({ url }) => (['/jobs', '/parties', '/templates'].includes(url.pathname) ? json([]) : undefined), { screens });
  return render(
    <Providers>
      <WorkspaceLayout>{page}</WorkspaceLayout>
    </Providers>,
  );
};

describe('feature-flagged screens', () => {
  it('the sidebar lists Templates, Compare ledgers and Plans only when public-config.screens has them', async () => {
    open(['templates', 'plans']);
    await screen.findByText('page'); // the config has loaded
    const side = await screen.findByRole('navigation', { name: 'Workspace' });
    expect(within(side).getByRole('link', { name: 'Templates' }).getAttribute('href')).toMatch(/\/workspace\/templates\/?$/);
    expect(within(side).getByRole('link', { name: 'Plans' }).getAttribute('href')).toMatch(/\/workspace\/plans\/?$/);
    expect(within(side).queryByRole('link', { name: 'Compare ledgers' })).toBeNull();
    expect(within(side).getByRole('link', { name: 'Upload' })).toBeTruthy(); // the core screens are always there
  });

  it('shows none of them when the service lists none', async () => {
    open([]);
    await screen.findByText('page');
    const side = await screen.findByRole('navigation', { name: 'Workspace' });
    for (const name of ['Templates', 'Compare ledgers', 'Plans']) expect(within(side).queryByRole('link', { name })).toBeNull();
  });

  it.each([
    ['Templates', <Templates key="t" />],
    ['Compare ledgers', <Compare key="c" />],
    ['Plans', <Plans key="p" />],
  ])('visiting %s on a service without it says so and links to Upload', async (_name, page) => {
    open([], page);
    const note = await screen.findByText(/not available on this service/i);
    expect(within(note.closest('div')!).getByRole('link', { name: 'Upload' }).getAttribute('href')).toMatch(/\/workspace\/?$/);
  });
});
