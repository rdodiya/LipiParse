import { describe, expect, it, vi } from 'vitest';
import { ApiError, createApi } from '@/lib/api';

const reply = (status: number, body: unknown) =>
  ({ ok: status < 400, status, json: async () => body, blob: async () => new Blob(['x']) }) as Response;

const setup = (res: Response, token: string | null = 'dev-token') => {
  const fetchFn = vi.fn(async () => res);
  vi.stubGlobal('fetch', fetchFn);
  const onUnauthorized = vi.fn();
  return { api: createApi({ apiBase: 'http://api.test' }, () => token, onUnauthorized), fetchFn, onUnauthorized };
};

describe('createApi', () => {
  it('sends Bearer token', async () => {
    const { api, fetchFn } = setup(reply(200, { ok: 1 }));
    await api.get('/jobs', { q: 'a b' });
    const [url, init] = fetchFn.mock.calls[0] as unknown as [string, RequestInit];
    expect(url).toBe('http://api.test/jobs?q=a+b');
    expect((init.headers as Record<string, string>).Authorization).toBe('Bearer dev-token');
  });

  it('maps error body to ApiError with code and retryable', async () => {
    const { api } = setup(reply(422, { code: 'password_required', message: 'Locked PDF', retryable: true }));
    const err = await api.post('/jobs', {}).catch((e) => e);
    expect(err).toBeInstanceOf(ApiError);
    expect(err).toMatchObject({ code: 'password_required', message: 'Locked PDF', retryable: true, status: 422 });
  });

  it('calls onUnauthorized on 401', async () => {
    const { api, onUnauthorized } = setup(reply(401, { code: 'unauthorized', message: 'Sign in', retryable: false }));
    await expect(api.get('/jobs')).rejects.toMatchObject({ code: 'unauthorized', status: 401 });
    expect(onUnauthorized).toHaveBeenCalledOnce();
  });

  it('ignores a 401 for a token that is no longer the current one', async () => {
    let token = 'old';
    vi.stubGlobal('fetch', vi.fn(async () => { token = 'new'; return reply(401, { code: 'unauthorized' }); }));
    const onUnauthorized = vi.fn();
    const api = createApi({ apiBase: 'http://api.test' }, () => token, onUnauthorized);
    await expect(api.get('/jobs')).rejects.toMatchObject({ status: 401 });
    expect(onUnauthorized).not.toHaveBeenCalled();
  });
});
