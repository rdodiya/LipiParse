import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

const nav = vi.hoisted(() => ({ replace: vi.fn(), path: '/workspace/' }));
vi.mock('next/navigation', () => ({
  useRouter: () => ({ replace: nav.replace, push: nav.replace }),
  usePathname: () => nav.path,
  useSearchParams: () => new URLSearchParams(window.location.search),
}));

import Providers from '@/app/providers';
import Workspace from '@/app/workspace/page';
import WorkspaceLayout from '@/app/workspace/layout';

const json = (body: unknown, status = 200) => ({ ok: status < 400, status, json: async () => body }) as Response;
const publicConfig = { brand: { name: 'LipiParse' }, documentTypes: [], limits: { maxPages: 3, maxFileMb: 10 }, screens: [] };

/** Fake core: POST /jobs creates job 101; GET /jobs/101 answers `poll`; GET /jobs lists it. */
function stubCore(poll: Record<string, unknown>) {
  const posts: FormData[] = [];
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string, init?: RequestInit) => {
      if (url.endsWith('/config.json')) return json({ apiBase: 'http://api.test' });
      if (url.endsWith('/public-config')) return json(publicConfig);
      if (url.endsWith('/jobs') && init?.method === 'POST') {
        posts.push(init.body as FormData);
        return json({ id: '101', status: 'queued', name: 'april.pdf' });
      }
      if (url.endsWith('/jobs')) return json([]);
      if (url.endsWith('/jobs/101')) return json({ id: '101', name: 'april.pdf', ...poll });
      return json({ code: 'not_found' }, 404);
    }),
  );
  return posts;
}

// next/link adds the trailing slash only when the build sets trailingSlash, so accept both.
const jobUrl = (id: string) => new RegExp(`/workspace/job/?\\?id=${id}$`);

const open = (path = '/workspace/') => {
  nav.path = path.split('?')[0]; // usePathname has no query string
  window.history.pushState({}, '', path);
  return render(
    <Providers>
      <WorkspaceLayout>{path === '/workspace/' ? <Workspace /> : 'page'}</WorkspaceLayout>
    </Providers>,
  );
};
const upload = async (name = 'april.pdf') => {
  await screen.findByText('Drop a PDF, image or Word file here');
  const input = document.querySelector('input[type=file]') as HTMLInputElement;
  fireEvent.change(input, { target: { files: [new File(['%PDF-1.4 x'], name, { type: 'application/pdf' })] } });
};

beforeEach(() => {
  sessionStorage.clear();
  sessionStorage.setItem('lp-token', 'dev-token');
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe('workspace shell', () => {
  it('has Upload, Current job and History and search; marks the page you are on', async () => {
    stubCore({ status: 'queued' });
    open();
    const side = await screen.findByRole('navigation', { name: 'Workspace' });
    expect(within(side).getByRole('link', { name: 'Upload' }).getAttribute('aria-current')).toBe('page');
    expect(within(side).getByRole('link', { name: 'History and search' }).getAttribute('aria-current')).toBeNull();
    expect(within(side).getByRole('link', { name: 'Settings' }).getAttribute('href')).toMatch(/\/workspace\/settings\/?$/);
    // no job yet: Current job is not a link
    expect(within(side).queryByRole('link', { name: 'Current job' })).toBeNull();
    expect(within(side).getByText('Current job').getAttribute('aria-disabled')).toBe('true');
  });

  it('Current job links to the job opened by deep link', async () => {
    stubCore({ status: 'queued' });
    open('/workspace/job/?id=42');
    const link = await screen.findByRole('link', { name: 'Current job' });
    expect(link.getAttribute('href')).toMatch(jobUrl('42'));
    expect(link.getAttribute('aria-current')).toBe('page');
  });
});

describe('upload page', () => {
  it('sends the file and shows a queued job as text only', async () => {
    const posts = stubCore({ status: 'queued' });
    const { container } = open();
    await upload();
    expect(await screen.findByText('Waiting in queue')).toBeTruthy();
    expect((posts[0].get('file') as File).name).toBe('april.pdf');
    expect(container.querySelector('.sweep')).toBeNull(); // no motion while only waiting
    const current = within(screen.getByRole('navigation', { name: 'Workspace' })).getByRole('link', { name: 'Current job' });
    expect(current.getAttribute('href')).toMatch(jobUrl('101'));
  });

  it('shows the hairline only while the job is running', async () => {
    stubCore({ status: 'running' });
    const { container } = open();
    await upload();
    expect(await screen.findByText('Reading the document')).toBeTruthy();
    expect(container.querySelector('.sweep')).not.toBeNull();
  });

  it('links to the result when done and drops the hairline', async () => {
    stubCore({ status: 'done' });
    const { container } = open();
    await upload();
    const link = await screen.findByRole('link', { name: 'Open the result' });
    expect(link.getAttribute('href')).toMatch(jobUrl('101'));
    expect(container.querySelector('.sweep')).toBeNull();
  });

  it('a failed job shows the server message and what to do next', async () => {
    stubCore({ status: 'failed', error: { code: 'ocr_failed', message: 'The text could not be read from this file.' } });
    open();
    await upload('fail.pdf');
    const status = await screen.findByText(/The text could not be read from this file\./);
    expect(status.textContent).toMatch(/upload it again or choose another/);
  });

  it('an unsupported file is refused with its reason and nothing is sent', async () => {
    const posts = stubCore({ status: 'queued' });
    open();
    await upload('notes.txt');
    await waitFor(() => expect(screen.getByRole('alert').textContent).toMatch(/notes\.txt is not a type LipiParse can read/));
    expect(posts).toHaveLength(0);
  });
});
