// Shared by the screen tests (templates, compare, plans): a fake core behind `fetch` and a page wrapper.
import { render } from '@testing-library/react';
import type { ReactNode } from 'react';
import { vi } from 'vitest';
import Providers from '@/app/providers';
import { RequireConfig } from '@/lib/configContext';

export const json = (body: unknown, status = 200) => ({ ok: status < 400, status, json: async () => body }) as Response;
export type Call = { method: string; path: string; body?: any };
type Req = Call & { url: URL };

export const baseConfig = { brand: { name: 'LipiParse' }, documentTypes: [], limits: { maxPages: 3, maxFileMb: 10 }, screens: ['templates', 'compare', 'plans'] };

/** Answers config and public-config itself; `handle` answers the rest (return undefined for 404). Returns every other request made. */
export function stubCore(handle: (r: Req) => Response | undefined, config: Record<string, unknown> = {}) {
  const calls: Call[] = [];
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: string, init?: RequestInit) => {
      const url = new URL(input, 'http://api.test'); // config.json is fetched with a relative URL
      if (url.pathname.endsWith('/config.json')) return json({ apiBase: 'http://api.test' });
      if (url.pathname === '/public-config') return json({ ...baseConfig, ...config });
      const body = typeof init?.body === 'string' ? JSON.parse(init.body) : init?.body;
      const call = { method: init?.method ?? 'GET', path: url.pathname + url.search, body };
      calls.push(call);
      return handle({ ...call, url }) ?? json({ code: 'not_found', message: 'No such endpoint.' }, 404);
    }),
  );
  return calls;
}

export const renderPage = (ui: ReactNode) =>
  render(
    <Providers>
      <RequireConfig>{ui}</RequireConfig>
    </Providers>,
  );

export const signIn = () => {
  sessionStorage.clear();
  sessionStorage.setItem('lp-token', 'dev-token');
};
