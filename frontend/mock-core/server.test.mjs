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

const call = (path, method = 'GET', body) =>
  fetch(`${base}${path}`, { method, headers: auth, body: body === undefined ? undefined : JSON.stringify(body) });

/** Uploads a file and polls until the job is done. */
async function finishedJob(name) {
  const form = new FormData();
  form.append('file', new Blob(['%PDF-1.4 sample']), name);
  const { id } = await (await fetch(`${base}/jobs`, { method: 'POST', headers: auth, body: form })).json();
  for (let i = 0; i < 3; i++) await call(`/jobs/${id}`);
  return id;
}

describe('mock core: templates, compare, plans', () => {
  it('lists templates, compare and plans in screens by default, and screens can be set', async () => {
    const all = await (await fetch(`${base}/public-config`)).json();
    expect(all.screens).toEqual(expect.arrayContaining(['templates', 'compare', 'plans']));
    expect(all.plans.packs.length).toBeGreaterThan(0);

    const few = createMockCore({ origin: ORIGIN, screens: ['upload'], plans: null });
    await new Promise((r) => few.listen(0, '127.0.0.1', r));
    const cfg = await (await fetch(`http://127.0.0.1:${few.address().port}/public-config`)).json();
    await new Promise((r) => few.close(r));
    expect(cfg.screens).toEqual(['upload']);
    expect(cfg.plans).toBeUndefined();
  });

  it('GET /me/plan says how many trial pages are left', async () => {
    expect(await (await call('/me/plan')).json()).toEqual({ trial_pages_left: expect.any(Number) });
  });

  it('templates: POST saves, GET lists only the asked party, DELETE removes', async () => {
    const mapping = { date: 'Date', narration: 'Narration' };
    const t1 = await (await call('/templates', 'POST', { name: 'Patel layout', party_id: 'p1', mapping })).json();
    await call('/templates', 'POST', { name: 'Mehta layout', party_id: 'p2', mapping });
    expect(t1).toMatchObject({ name: 'Patel layout', party_id: 'p1', mapping });
    expect(t1.id).toBeTruthy();

    const p1 = await (await call('/templates?party_id=p1')).json();
    expect(p1.map((t) => t.name)).toEqual(['Patel layout']); // another party's template is not visible
    expect(await (await call('/templates')).json()).toEqual([]); // no party: only templates saved without one

    expect((await call(`/templates/${t1.id}`, 'DELETE')).status).toBe(204);
    expect(await (await call('/templates?party_id=p1')).json()).toEqual([]);
    expect((await call(`/templates/${t1.id}`, 'DELETE')).status).toBe(404);
  });

  it('POST /templates without a name or mapping is refused with 422', async () => {
    const res = await call('/templates', 'POST', { party_id: 'p1' });
    expect(res.status).toBe(422);
    expect(await res.json()).toMatchObject({ code: 'invalid' });
  });

  it('POST /compare sorts two finished jobs into four buckets', async () => {
    const [a, b] = [await finishedJob('ours.pdf'), await finishedJob('other-party.pdf')];
    const res = await (await call('/compare', 'POST', { job_id_1: a, job_id_2: b })).json();
    expect(res.matched.length).toBeGreaterThan(0);
    expect(res.only_in_1.length).toBeGreaterThan(0);
    expect(res.only_in_2.length).toBeGreaterThan(0);
    expect(res.amount_differs).toEqual([expect.objectContaining({ amount_1: -9450, amount_2: -9540 })]);
    expect(res.period_mismatch).toBe(false);
    expect(res.matched[0]).toEqual({ date: '02 Apr', narration: expect.any(String), amount: expect.any(Number) });
  });

  it('POST /compare warns when the two ledgers cover different months', async () => {
    const [a, b] = [await finishedJob('ours.pdf'), await finishedJob('ours-may.pdf')];
    const res = await (await call('/compare', 'POST', { job_id_1: a, job_id_2: b })).json();
    expect(res.period_mismatch).toBe(true);
  });

  it('POST /compare refuses an unfinished job (409), a missing job (404) and the same job twice (422)', async () => {
    const form = new FormData();
    form.append('file', new Blob(['x']), 'new.pdf');
    const { id } = await (await fetch(`${base}/jobs`, { method: 'POST', headers: auth, body: form })).json();
    const done = await finishedJob('x.pdf');
    expect((await call('/compare', 'POST', { job_id_1: id, job_id_2: done })).status).toBe(409);
    expect((await call('/compare', 'POST', { job_id_1: '9999', job_id_2: done })).status).toBe(404);
    expect((await call('/compare', 'POST', { job_id_1: done, job_id_2: done })).status).toBe(422);
  });
});
