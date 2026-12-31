# policy_demo

Kind `policy`, port 8104. The free demo's limits (PRD 5), on the `ca-extract/1` policy contract (`contracts/policy.yaml`).

| Rule | Limit | Denial `reason` (core status) |
|---|---|---|
| Scans per user, lifetime (user = `client_id` + `user_id`) | 10 | `trial_exhausted` (402) |
| Scans per IP address per UTC day, across users and tenants | 10 | `trial_exhausted` (402) |
| Pages per scan | 5 | `page_limit` (422) when `pages` is sent; allowed scans return `limits.max_pages: 5`, which the core stores on the job and the worker enforces after OCR (the job fails with `page_limit`) |

- `action: scan` is limited as above. `action: export` is allowed with `limits: {max_rows, watermark}` (PRD 5: the demo's
  download is watermarked and holds only the first rows): `max_rows` is `DEMO_EXPORT_MAX_ROWS` from the environment
  (default 100, the January 2027 alpha value; the PRD gives no number), `watermark` a short note naming the cap. Other
  actions (`compare`, ...) are allowed with no limits.
- A scan is counted when `/authorize` allows it, in one SQLite write transaction, so parallel uploads cannot pass the
  limit. A job that later fails still used its scan. A refused request counts nothing.
- Without `caller.ip` only the per-user limit applies. The core always sends `ip` (the peer address, or the
  `X-Forwarded-For` client from a trusted proxy, see `core/README.md`).
- `/usage` records pages used by finished jobs (the worker calls it after `done`); it does not change the limits.
- The numbers are constants in `service.py`. Prices and plans are in `modules/policy_plans` (PRD Task 16), another `policy` module.
- `GET /balance?client_id=&user_id=` answers `{scans_used, scans_left, pages_used, max_pages_per_scan}` (lifetime scans, the
  pages of finished scans, the per-scan page limit); the core passes it on in `GET /me/plan`. A scan counts when it is
  allowed, `pages_used` when its job finishes. The per-IP daily limit is not shown.
- Taking `policy` out of `modules.yaml` removes every limit: the core then allows every scan.

## Run

From `backend/`:

```
POLICY_DEMO_DB=data/policy_demo.db uvicorn --factory modules.policy_demo.app:create_app --host 127.0.0.1 --port 8104
```

`POLICY_DEMO_DB` (default `data/policy_demo.db`) is the module's own SQLite file. Then in `modules.yaml`:
`policy: http://127.0.0.1:8104`.

## Test

```
python -m pytest modules/policy_demo/tests -q
```

`test_service.py` checks the rules without HTTP (limits, restart, concurrency, parameterised SQL). `test_app.py` checks
the routes, the core in front of the module (402 `trial_exhausted`, removing the policy allows, the per-IP limit,
`X-Forwarded-For`, the page limit in the worker, usage after a job) and runs the contract suite against the real app.
