// @vitest-environment node
// Drive, template at upload and name-only search hits in the mock core (the rest is in server.test.mjs).
import { afterAll, beforeAll, describe, expect, it } from 'vitest';
import { createMockCore } from './server.mjs';

const ORIGIN = 'http://localhost:3000';
const auth = { Authorization: 'Bearer dev-token' };
let server, base;

beforeAll(async () => {
  server = createMockCore({ origin: ORIGIN });
  await new Promise((r) => server.listen(0, '127.0.0.1', r));
  base = `http://127.0.0.1:${server.address().port}`;
});
afterAll(() => new Promise((r) => server.close(r)));

const call = (path, method = 'GET', body) =>
  fetch(`${base}${path}`, { method, headers: auth, body: body === undefined ? undefined : JSON.stringify(body) });

/** A second mock with Drive on, so the default one still matches a service without it. */
async function withDrive(fn) {
  const s = createMockCore({ origin: ORIGIN, drive: true });
  await new Promise((r) => s.listen(0, '127.0.0.1', r));
  const b = `http://127.0.0.1:${s.address().port}`;
  const c = (path, method = 'GET', body) =>
    fetch(`${b}${path}`, { method, headers: auth, body: body === undefined ? undefined : JSON.stringify(body) });
  try {
    await fn(c, b);
  } finally {
    await new Promise((r) => s.close(r));
  }
}

describe('mock core: Google Drive', () => {
  it('without Drive: no flag in public-config, Drive routes are 404 not_available', async () => {
    expect((await (await fetch(`${base}/public-config`)).json()).drive).toBeUndefined();
    const res = await call('/me/drive/connect', 'POST');
    expect(res.status).toBe(404);
    expect(await res.json()).toMatchObject({ code: 'not_available' });
  });

  it('connect gives a local authorize_url, callback with its state marks Drive connected, the state is single use', async () => {
    await withDrive(async (c, b) => {
      expect((await (await fetch(`${b}/public-config`)).json()).drive).toBe(true);
      expect((await (await c('/me/settings')).json()).drive_connected).toBe(false);

      const { authorize_url } = await (await c('/me/drive/connect', 'POST')).json();
      const u = new URL(authorize_url);
      expect(u.origin).toBe(b); // a local mock path, not Google
      const state = u.searchParams.get('state');
      expect(state).toBeTruthy();

      expect((await c('/me/drive/callback', 'POST', { code: 'x', state: 'nope' })).status).toBe(400);
      const ok = await c('/me/drive/callback', 'POST', { code: 'mock-code', state });
      expect(await ok.json()).toEqual({ drive_connected: true });
      expect((await (await c('/me/settings')).json()).drive_connected).toBe(true);

      const replay = await c('/me/drive/callback', 'POST', { code: 'mock-code', state });
      expect(replay.status).toBe(400);
      expect(await replay.json()).toMatchObject({ code: 'invalid_state' });
    });
  });

  it('the mock authorize path redirects to the settings page with code and state', async () => {
    await withDrive(async (c) => {
      const { authorize_url } = await (await c('/me/drive/connect', 'POST')).json();
      const res = await fetch(authorize_url, { redirect: 'manual' });
      expect(res.status).toBe(302);
      const to = new URL(res.headers.get('location'));
      expect(to.origin).toBe(ORIGIN);
      expect(to.pathname).toBe('/workspace/settings/');
      expect(to.searchParams.get('code')).toBeTruthy();
      expect(to.searchParams.get('state')).toBe(new URL(authorize_url).searchParams.get('state'));
    });
  });

  it('disconnect (POST or DELETE) takes an optional body; delete_server_copies removes the jobs', async () => {
    await withDrive(async (c, b) => {
      const connect = async () => {
        const { authorize_url } = await (await c('/me/drive/connect', 'POST')).json();
        await c('/me/drive/callback', 'POST', { code: 'mock-code', state: new URL(authorize_url).searchParams.get('state') });
      };
      const form = new FormData();
      form.append('file', new Blob(['x']), 'one.pdf');
      await fetch(`${b}/jobs`, { method: 'POST', headers: auth, body: form });

      await connect();
      expect(await (await c('/me/drive/disconnect', 'POST', { delete_server_copies: false })).json()).toEqual({ drive_connected: false, deleted_jobs: 0 });
      expect((await (await c('/jobs')).json()).length).toBe(1);

      await connect();
      expect(await (await c('/me/drive', 'DELETE', { delete_server_copies: true })).json()).toEqual({ drive_connected: false, deleted_jobs: 1 });
      expect(await (await c('/jobs')).json()).toEqual([]);
      expect((await (await c('/me/settings')).json()).drive_connected).toBe(false);
    });
  });
});

describe('mock core: template at upload and name-only search hits', () => {
  it('POST /jobs takes template_id: unknown is 404, a party mismatch is 422 template_party_mismatch, a fitting one is accepted', async () => {
    const t = (name, party_id) => call('/templates', 'POST', { name, party_id, mapping: { date: 'Date' } }).then((r) => r.json());
    const [mine, theirs, any] = [await t('Mine', 'p1'), await t('Theirs', 'p2'), await t('Any', undefined)];
    const upload = async (fields) => {
      const form = new FormData();
      form.append('file', new Blob(['x']), 'tpl.pdf');
      for (const [k, v] of Object.entries(fields)) form.append(k, v);
      return fetch(`${base}/jobs`, { method: 'POST', headers: auth, body: form });
    };
    expect((await upload({ template_id: 'nope' })).status).toBe(404);
    const bad = await upload({ party_id: 'p1', template_id: theirs.id });
    expect(bad.status).toBe(422);
    expect(await bad.json()).toMatchObject({ code: 'template_party_mismatch' });
    expect((await upload({ template_id: mine.id })).status).toBe(422); // a party template needs a job of that party
    expect((await upload({ party_id: 'p1', template_id: mine.id })).status).toBe(200);
    expect((await upload({ party_id: 'p2', template_id: any.id })).status).toBe(200); // no-party template: any party
    expect((await upload({ template_id: '' })).status).toBe(200); // an empty field is no template
  });

  it('search: a job whose name alone matches is a hit with row null', async () => {
    const form = new FormData();
    form.append('file', new Blob(['x']), 'zzquarterly.pdf');
    const { id } = await (await fetch(`${base}/jobs`, { method: 'POST', headers: auth, body: form })).json();
    for (let i = 0; i < 3; i++) await call(`/jobs/${id}`);
    expect(await (await call('/search?q=zzquarterly')).json()).toEqual([{ job_id: id, job_name: 'zzquarterly.pdf', row: null, text: 'zzquarterly.pdf' }]);
    const rows = await (await call('/search?q=GST')).json();
    expect(rows.length).toBeGreaterThan(0);
    expect(rows.every((h) => Number.isInteger(h.row))).toBe(true);
  });
});
