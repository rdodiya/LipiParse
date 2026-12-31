# policy_plans

Kind `policy`, port 8107. A free trial with a page cap, page packs and an annual plan (PRD Task 16), on the `ca-extract/1`
policy contract (`contracts/policy.yaml`). **No price or limit is in the code**: everything comes from a plans YAML.
Payment (Razorpay) is a later step; for now an operator grants packs and annual plans by hand.

## The rules

A user is `client_id` + `user_id`. Their balance of pages is `trial_pages` (config) plus the pages of every pack granted to
them, minus the pages their finished jobs used. Pages are spent trial first, then pack pages.

| Situation | `/authorize` (action `scan`) |
|---|---|
| Pages known (a readable PDF) and the balance covers them | allow; `limits.max_pages` = the pages held, so the core's worker fails a longer file (`page_limit`) |
| Pages known and the balance does not cover them | deny, reason `trial_exhausted`, `limits.pages_left` = what is left (core: 402 with "This file has 7 pages but you have 3 pages left.", the frontend then offers "See plans") |
| Pages unknown (an image, an unreadable PDF) and the balance is above 0 | allow; 1 page is held and `limits.max_pages` is the whole balance, enforced by the worker after OCR |
| Annual plan running | allow, no limits, no pages spent |
| Any other action (`export`, `compare`) | allow, no limits |

- **Reserve, then record.** `/authorize` reserves the pages in one SQLite write transaction (`BEGIN IMMEDIATE`), so a burst
  of uploads cannot pass a balance that is not there (tested with 24 threads). Nothing is *spent* then. `/usage`, called by the
  worker when a job is done, records the pages the job used (once per `job_id`: a replay changes nothing) and releases the
  oldest hold of that user. The worker also calls `/usage` with `pages: 0` for a failed job, which gives its hold back. A
  hold nobody reports on (job deleted while queued, worker crash) expires after `hold_minutes` (default 120).
- **The soft spot.** Holds are matched to reports by user and order, not by job (the contract has no job id at `authorize`).
  Jobs of one user run in upload order, so this is exact in practice. And for an upload whose page count the core could not
  read, only 1 page is held, so several of those at once can each be bounded by the same balance: the balance can end up
  a few pages negative, never more pages than the files really have.
- **Annual plan.** `annual.days` per grant; granting again extends from the end of the plan still running. It is active while
  `now < annual_until` (the end instant itself is already expired). Pages used while it runs do not touch the pack balance.
- **Packs** are fixed when granted: changing `pages` in the config later does not change what a user already got.
- No free-trial time cap yet (the PRD also mentions one); only the page cap.

## Config

`POLICY_PLANS_CONFIG` (required) is a YAML file, see `plans.example.yaml` (its numbers are **samples, not real prices**):

```yaml
trial_pages: 10          # required; 0 = no free trial
currency: INR            # optional
packs: [{id: pack-s, pages: 100, price: 100}]   # optional; id is letters, digits, - and _
annual: {price: 1000, days: 365}                # optional
hold_minutes: 120        # optional
```

A bad file stops the module at start with a one-line reason (negative or zero pages, duplicate pack ids, a price that is
not a number, a misspelled key, a missing `trial_pages`). Error text never quotes a value.

### One source for prices

The core serves `plans` from the client's `public-config.json` and does not import this module, so the same numbers must
be in both. This YAML is the source: `python -m modules.policy_plans.service plans.yaml` prints the `{"plans": ...}` block to
paste into `public-config.json` (`trial_pages` and `days` are not public; with no packs and no annual plan there is no block,
and the frontend says plans are not available yet). Set `POLICY_PLANS_PUBLIC_CONFIG=<that public-config.json>` and the module
refuses to start when its `plans` differ from the YAML, so they cannot drift silently. One module process has one config, so
clients that share it share prices; a client with other prices needs its own instance on another port.

## `GET /balance?client_id=&user_id=`

The optional contract route behind the core's `GET /me/plan`: `{trial_pages_left?, pages_left?, annual_until?}`. Keys appear
only when they mean something (`trial_pages_left` when `trial_pages` > 0; `pages_left` once a pack was granted;
`annual_until` while the plan runs). Pages on hold count as used. The core sends only the signed-in caller's ids.

## Operator grants: `POST /grant`

```
curl -X POST http://127.0.0.1:8107/grant -H "X-Admin-Token: $POLICY_PLANS_ADMIN_TOKEN" -H "Content-Type: application/json" \
     -d '{"client_id":"acme","user_id":"person@firm.example","kind":"pack","pack_id":"pack-s","grant_id":"order-1042"}'
```

- `kind` is `pack` (needs `pack_id`) or `annual`. Answers `{ok, replayed, grant_id, <balance>}`.
- **Idempotent by `grant_id`** (use the order or payment id): the same call again is `replayed: true` and credits nothing
  more. The same id for a different grant is `409 grant_conflict`. Without a `grant_id` every call is a new grant.
- Secured by a shared secret in `POLICY_PLANS_ADMIN_TOKEN` (at least 16 characters, compared in constant time):
  missing header `401 unauthorized`, wrong `403 forbidden`, checked before the body is read. **With the variable unset the route
  is not mounted** (`404`), and the policy still works. A too-short token stops the module at start.
- The `grants` table is the audit trail: grant id, tenant, user, kind, pack, pages, plan end, time. No document content.
- **Loopback only.** The module binds `127.0.0.1` and Caddy does not proxy it. `/grant` is for the operator on the VM (and
  later a payment webhook behind its own signature check); it is not a user-facing route.

## Run

From `backend/`:

```
POLICY_PLANS_CONFIG=plans.yaml POLICY_PLANS_ADMIN_TOKEN=<16+ characters> POLICY_PLANS_DB=data/policy_plans.db \
  uvicorn --factory modules.policy_plans.app:create_app --host 127.0.0.1 --port 8107
```

`POLICY_PLANS_DB` (default `data/policy_plans.db`) is the module's own SQLite file. Then in `modules.yaml`:
`policy: http://127.0.0.1:8107`. Nothing in the logs holds a token, a document or a file name.

## Deploy

`deploy/modules/policy_plans.conf` is the systemd drop-in (port 8107, `MemoryMax=64M`). Create, outside the repository:
`/etc/lipiparse/policy_plans.yaml` (readable by user `lipiparse`) and `/etc/lipiparse/policy_plans.env` (root-owned, mode 0640)
with `POLICY_PLANS_ADMIN_TOKEN=...` and, optionally, `POLICY_PLANS_PUBLIC_CONFIG=/etc/lipiparse/<id>/public-config.json`. Restart
`lipiparse-module@policy_plans` after changing either.

## Test

```
python -m pytest modules/policy_plans/tests ../tests/test_plan.py -q
```

`test_service.py`: the rules without HTTP (trial cap, packs, annual boundary with an injected clock, burst, holds, replay-safe
usage, grants, config errors). `test_app.py`: the routes, the admin token, and the core in front of the real module over HTTP
(402 through `POST /jobs`, a pack and the annual plan raising the cap, the worker's usage report, `/me/plan` scoped to the
caller, prices from config into `/public-config`), plus the contract suite (`--kind policy`).
