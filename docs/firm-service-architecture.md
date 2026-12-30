# LipiParse: serving private CA firms (options, limits, packages, sign-in)

Date: 30 December 2026. Status: **options only, nothing here is decided or built.** No firm has been contacted. Firms will
get in touch for their own requirements, so there is no firms page and no firm-specific code until one does.

Related: [`jan-release-and-firm-roadmap.md`](jan-release-and-firm-roadmap.md) §3, [`launch-concepts-brief.md`](launch-concepts-brief.md) §3-4,
`deploy/DEPLOYMENT.md`, `backend/modules/policy_plans/README.md`.

## 1. Three ways to serve a firm

| | A. Private tenant on our cloud | B. Dedicated VM we run for the firm | C. Firm runs it on its own machine |
|---|---|---|---|
| Who runs it | us | us, one VM per firm | the firm's IT |
| Where documents sit | our server, encrypted, separated by tenant | our server, one machine per firm | the firm's network |
| Add a firm today | new tenant name, sign-in rule and plans file: **config only** | `deploy/install_client.sh` per firm (written, not yet run live for a second client) | **not built** |
| Limits | our plans file, we control it | our plans file | needs a signed licence file checked offline (**not built**) |
| Extra cost | none | about 1 GB RAM and a VM per firm | licence, updates, remote support |
| Support load | lowest | medium | highest |

Recommendation (a hypothesis until firms are asked): **A for almost every firm.** B only for a firm that needs its own
machine. C only when a firm insists and pays enough to cover the support. Selling C first carries the most risk.

The question that decides between A and C: *must the firm's documents stay off a shared server, or does the firm want its
own staff accounts, a fixed annual price and a guaranteed limit?* Ask it in the first conversation.

## 2. What works for a firm today (verified in the code)

- A firm is a **tenant** (`DEFAULT_CLIENT_ID`). Staff share the tenant's jobs, parties and templates; a public/demo tenant
  (`DEMO_CLIENT_IDS`) is the opposite, each user sees only their own.
- Sign-in per tenant: `ALLOWED_EMAIL_DOMAINS` (Google Workspace domain, checked against the token's `hd` claim) or
  `ALLOWED_EMAILS` (a list). Fail-closed.
- Per-tenant separate core process, port, `FILE_KEY`, files and database; `deploy/merged_modules.py` can share module
  processes between small tenants on one VM.

## 3. What does not exist: limits per firm

`policy_plans` keys every balance, grant, hold and usage row on **firm plus user**. So limits are per user. A firm-wide pool
("8 staff share 5,000 pages a year") is **not supported** in A, B or C, and it is the first thing to build when a firm signs.

Design sketch (to confirm with the first firm):
- A grant keyed to the firm alone (`user_id` empty or `*`) holds the firm's pool: pages, plan end, optional seat cap.
- The balance check spends the firm pool first, then the user's own balance (so a firm member can still hold a personal plan).
- Pages on hold and usage rows still record the user, so the firm can see who spent what (no document content).
- `GET /me/plan` returns the firm pool and the user's own balance, so the site can show "Firm: 3,120 pages left".
- Optional later: per-user soft cap inside the firm, seat limit, firm admin view of usage.
- Tests: two users of one firm drain one pool; another firm is untouched; a user's personal plan is not spent while the
  firm pool lasts.

## 4. Extra work if a firm is accepted (checklist, none started)

| Work | Needed for | Size |
|---|---|---|
| Firm-wide page pool in `policy_plans` (section 3) | A, B, C | small to medium |
| Per-firm tenant setup (domain or list, port, keys, `public-config.json`) | A, B | config, runbook exists |
| Firm admin: add or remove staff (today: edit `ALLOWED_EMAILS` and restart) | A, B | small; decide if a firm admin screen is needed |
| Firm usage report (pages per user per month) | A, B, C | small |
| Second-client live test of the installer (`deploy/test_two_clients.sh`) | B | one run on a real VM |
| Signed licence token (Ed25519, `{client_id, expires_at, max_pages_per_month, max_users}`) verified offline | C only | medium |
| Update delivery and remote support process | C only | process, not code |
| Access-key sign-in module | firms without Google Workspace | medium |
| Single sign-on (SAML or OIDC) | large firms | medium to large; not planned |

## 5. Sign-in methods for firms (decision needed per firm)

| Method | State | Fit |
|---|---|---|
| Google Workspace domain (`ALLOWED_EMAIL_DOMAINS`, `hd` check) | built | firms on Google Workspace |
| Allow-list of Google addresses (`ALLOWED_EMAILS`) | built | small firms, personal Gmail staff |
| Access key (no Google account) | planned module, not built | firms on Microsoft 365 or no Google |
| Microsoft or generic OIDC/SAML SSO | not built, not planned | only if a firm asks and pays |

Open: which firms use Google Workspace is unknown. If most use Microsoft 365, the access-key module or Microsoft sign-in
moves up the list.

## 6. Firm pricing and packages (hypotheses, not prices)

No firm price is set, and none may be published until agreed. The launch brief's starting range is **₹18,000-₹36,000 a
year (or $300-$600) for one firm up to a staff and page tier**. Package dimensions to decide once firms describe their volume:

| Dimension | Options |
|---|---|
| Pages | annual pool (e.g. small, medium, large tiers); overage as page packs |
| Seats | included staff accounts, price per extra seat |
| Hosting | A shared cloud (lowest), B dedicated VM (setup fee plus higher annual), C own machine (licence plus support fee) |
| Support | email only, or a named contact and response time |
| Setup | one-off fee for B and C; none for A |
| Term | annual, renewal sends a new plan grant (A, B) or licence string (C) |

Rules: public per-user prices (for individuals) stay separate from firm packages; a firm package is a contract, granted by an
operator through `POST /grant`, until a payment gateway exists (see the roadmap, section 3B). Do not copy competitor prices
(LedgerConnect ₹4,000 a year unlimited is a different product with Tally posting).

## 7. Decisions to take after the first firm conversations

1. A, B or C for this firm, from the "documents off a shared server?" answer.
2. Firm pool size, seat count and price tier.
3. Sign-in method (section 5).
4. Whether the firm needs Tally XML or plain Excel (separate decision, see the roadmap).
5. Who administers the staff list, the firm or us.
6. Retention: 30 days default, or a firm-specific period.
