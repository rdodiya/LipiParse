// @vitest-environment node
import { afterAll, beforeAll, describe, expect, it } from 'vitest';
import { createMockCore } from './server.mjs';

const ORIGIN = 'http://localhost:3000';
let server, base;
const auth = { Authorization: 'Bearer dev-token' };

beforeAll(async () => {
  server = createMockCore({ origin: ORIGIN });
  await new Promise((r) => server.listen(0, '127.0.0.1', r));
  base = `http://127.0.0.1:${server.address().port}`;
});
afterAll(() => new Promise((r) => server.close(r)));

describe('mock core', () => {
  it('allows the configured origin', async () => {
    const res = await fetch(`${base}/public-config`, { headers: { Origin: ORIGIN } });
    expect(res.status).toBe(200);
    expect(res.headers.get('access-control-allow-origin')).toBe(ORIGIN);
  });

  it('rejects another origin with 403', async () => {
    const res = await fetch(`${base}/public-config`, { headers: { Origin: 'http://evil.test' } });
    expect(res.status).toBe(403);
    expect(res.headers.get('access-control-allow-origin')).toBeNull();
  });

  it('POST /jobs then GET /jobs/{id} reaches status done within 3 polls', async () => {
    const form = new FormData();
    form.append('file', new Blob(['%PDF-1.4 sample']), 'statement.pdf');
    const created = await fetch(`${base}/jobs`, { method: 'POST', headers: auth, body: form });
    expect(created.status).toBe(200);
    const { id } = await created.json();
    let status;
    for (let i = 0; i < 3; i++) {
      status = (await (await fetch(`${base}/jobs/${id}`, { headers: auth })).json()).status;
      if (status === 'done') break;
    }
    expect(status).toBe('done');
    const result = await (await fetch(`${base}/jobs/${id}/result`, { headers: auth })).json();
    expect(result.rows).toHaveLength(10);
    expect(result.checks.filter((c) => !c.ok && c.row !== undefined).map((c) => c.row)).toEqual([6]);
  });

  it('GET /me/settings reads what PUT /me/settings wrote', async () => {
    expect(await (await fetch(`${base}/me/settings`, { headers: auth })).json()).toEqual({ keep_history: true });
    await fetch(`${base}/me/settings`, { method: 'PUT', headers: auth, body: JSON.stringify({ keep_history: false }) });
    expect(await (await fetch(`${base}/me/settings`, { headers: auth })).json()).toEqual({ keep_history: false });
  });

  it('request without token returns 401 with {code:"unauthorized"}', async () => {
    const res = await fetch(`${base}/jobs`);
    expect(res.status).toBe(401);
    expect(await res.json()).toMatchObject({ code: 'unauthorized', retryable: false });
  });
});
