# LipiParse Frontend Implementation Plan (Next.js)

> **Status (25 Dec 2026, task level from the PRD section 0.4 and 0.3 tables, checked against git log; step checkboxes not verified, so none ticked):** Done for Tasks 1 to 4, 7, 8; Changed for Tasks 5, 6, 9, 10; Task 11 not verified.
> - **Commits (examples):** `66926eb` (static export and GitHub Pages), `e3920ba` (landing, SEO, privacy, sitemap), `366f99f` (teal redesign), `2aea61f` (signed-in user on public pages).
> - **Changed:** Task 5 uses native viewers (PDF iframe, CSV via papaparse, no PDF.js and no in-PDF search, Word preview removed); Task 6 is a plain editable table, not AG Grid or Tabulator; Task 9 has a handful of content pages, no per-bank pages, and the production API address and live deploy are not confirmed; Task 10 templates and compare exist (screens off by default), page packs and annual plan have no payment or prices.
> - **Test evidence:** the frontend unit and component suite ran green in the PRD review (202 tests in 26 files). Not re-run in this review.

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A static Next.js site, built by GitHub Actions and served from GitHub Pages, where a user uploads a file, previews it, edits and searches the extracted data, and exports it.

**Architecture:** Next.js App Router with `output: 'export'` produces plain static files in `out/`. Marketing, privacy and SEO pages are prerendered Server Components. The workspace screens (`/workspace/**`) are client components behind a client-side auth guard and talk only to the core API over HTTPS with a Bearer token. The API URL comes from a runtime `config.json`, so one build serves every client. A small Node mock of the core (`frontend/mock-core/`) lets us develop, test and run Playwright without the VM.

**Tech Stack:** Next.js (current stable, pinned at scaffold) + React + TypeScript, Tailwind CSS, TanStack Query (`@tanstack/react-query`) for fetching and polling, `gray-matter` + `react-markdown` for content pages, AG Grid Community (`ag-grid-community`, `ag-grid-react`), Open File Viewer (`@open-file-viewer/*`, React wrapper), Vitest + React Testing Library, Playwright, GitHub Actions + Pages. Each library is chosen because it removes code we would otherwise write.

**Spec:** `docs/ca-doc-extractor-prd-v0.5 (1).md` (sections 4.1, 4.1.1, 8.4, 10.1, 12.1 tasks 7 and 10 to 16). API additions the frontend needs but the PRD does not name are listed in `2026-12-19-lipiparse-backend.md` under "API additions"; this plan uses them verbatim.

## What static export changes (read before starting)

`output: 'export'` gives up everything that needs a Next server. This is deliberate (PRD 8: no Node server, free hosting), and it shapes the plan:

- **No middleware, rewrites, headers or redirects.** The auth guard is a client component; security headers become a CSP `<meta>` tag (Task 11); redirects are client-side.
- **No dynamic route for unknown ids.** `/workspace/job/[id]` cannot be prerendered. The job page is **`/workspace/job/?id=<id>`** (a query parameter read with `useSearchParams`), so one static file serves every job and a refresh or deep link always works.
- **No image optimization.** `images.unoptimized: true`.
- **`basePath` is not applied to plain `fetch` or `<a href>`.** `next/link` and `next/navigation` add it; code that fetches `config.json` or builds raw URLs must prefix it (tested in Task 2).
- `trailingSlash: true`, so every route becomes `route/index.html`, which GitHub Pages serves without rewrites.

## Global Constraints

- Static build only: `next build` with `output: 'export'`, output folder `out/`; no Node server at runtime (PRD section 8).
- Hosted on GitHub Pages; deployed by a GitHub Actions workflow (`.github/workflows/pages.yml`).
- Pages is public: no secrets, keys or client names in the repo or in `out/` (PRD 8.4). Client-specific settings come from the API's `GET /public-config`.
- `public/config.json` holds only `{ "apiBase": "<url>" }`; everything else comes from `GET {apiBase}/public-config` (PRD 8.4).
- Auth is `Authorization: Bearer <token>`; no cookies (PRD 8.4).
- The frontend talks only to the core, never to a module (PRD 8.4).
- Error body shape from the API: `{code, message, retryable}` (PRD 8.2).
- Licences: only MIT / Apache-2.0 / BSD dependencies. AG Grid Community and Open File Viewer are MIT per the PRD. SuperDoc, ONLYOFFICE and File Viewer (`@file-viewer/*`) are not used (PRD 4.1.1).
- Product name `LipiParse`; Drive folder `LipiParse/`.
- No document content in logs, analytics or error reports.
- Preview types: PDF, JPG/PNG, `.docx`, `.xlsx`/CSV (as grid), Markdown/text. Anything else shows "no preview, download only" (PRD 4.1).
- Privacy page states: files kept 30 days, not encrypted at rest (PRD 10.1).
- Base path: `/LipiParse/` on `github.io/<repo>`, empty on a custom domain; set by env `NEXT_PUBLIC_BASE_PATH`.

## Review Focus

Cases the PRD does not state but a user will hit; each is pinned by a test in the named task.

1. API unreachable or blocked by CORS: show a "service unreachable" screen with retry, never a blank page (Task 2).
2. Refresh or deep link on `/LipiParse/workspace/job/?id=123` on Pages: loads the app, because the job page is one static route (Task 1).
3. Token expires mid-session (HTTP 401): return to login and come back to the same page after sign-in (Task 3).
4. A file over the size limit, or a type with no preview: refuse with a clear message before upload / show download-only (Tasks 4 and 5).
5. Two tabs edit the same job: the stale tab gets a conflict message and keeps the user's typed edits until they choose to reload (Task 6).

---

## File Structure

```
frontend/
  next.config.mjs             output:'export', basePath, trailingSlash, images.unoptimized
  public/config.json          {apiBase} only
  app/layout.tsx              html shell, Providers (query client, config, auth)
  app/page.tsx                landing
  app/login/page.tsx
  app/not-found.tsx           becomes out/404.html
  app/[...slug]/page.tsx      content pages (generateStaticParams over content/)
  app/sitemap.ts, robots.ts   force-static
  app/workspace/layout.tsx    client auth guard
  app/workspace/page.tsx      upload + recent jobs
  app/workspace/job/page.tsx  split view, reads ?id=
  app/workspace/history/page.tsx
  app/workspace/settings/page.tsx
  app/workspace/{templates,compare,plans}/page.tsx   later tasks
  lib/config.ts               loadConfig, AppConfig
  lib/api.ts                  createApi, ApiError
  lib/preview.ts              previewKind
  lib/results.ts              getResult, saveEdit, JobResult, Check
  lib/auth.tsx                AuthProvider, useAuth
  lib/useJobPoll.ts           polling hook (TanStack Query)
  components/                 FilePreview, ResultGrid, ChecksPanel, UploadBox, PasswordPrompt, PartyPicker, ServiceDown
  content/                    markdown SEO and how-to pages
  mock-core/server.mjs        stand-in for the core API
  tests/                      Vitest; e2e/ Playwright
  scripts/check-out.mjs       asserts the generated site
.github/workflows/pages.yml
```

---

### Task 1: Scaffold, static export and GitHub Pages deploy

**Status: Done** (commit `66926eb`; the live deploy address is not confirmed).

**Files:**
- Create: `frontend/package.json`, `frontend/next.config.mjs`, `frontend/app/layout.tsx`, `frontend/app/page.tsx`, `frontend/app/not-found.tsx`, `frontend/app/workspace/job/page.tsx` (placeholder), `frontend/public/config.json`, `frontend/scripts/check-out.mjs`, `.github/workflows/pages.yml`
- Test: `frontend/scripts/check-out.mjs` (run as `npm run check:out`)

**Interfaces:**
- Produces: npm scripts `dev`, `build` (= `next build`), `test` (= `vitest run`), `check:out`, `e2e`; static site in `frontend/out`; env `NEXT_PUBLIC_BASE_PATH`.

- [ ] **Step 1: Write the failing check.** `check-out.mjs` reads `out/` and exits non-zero unless: `index.html`, `404.html`, `config.json` and `workspace/job/index.html` exist; `config.json` parses and has only the key `apiBase`; no file in `out/` contains the string `client_secret`.
- [ ] **Step 2: Run it to see it fail.** Run: `cd frontend && npm run check:out`. Expected: FAIL, `out/` missing.
- [ ] **Step 3: Scaffold Next.js in `frontend/`** (TypeScript, App Router, Tailwind). `next.config.mjs`: `output: 'export'`, `trailingSlash: true`, `images: { unoptimized: true }`, `basePath: process.env.NEXT_PUBLIC_BASE_PATH ?? ''`. `public/config.json` = `{"apiBase":"http://localhost:8000"}`. The landing page shows the product name; `not-found.tsx` shows a short "page not found" with a link home.
- [ ] **Step 4: Build and check.** Run: `cd frontend && NEXT_PUBLIC_BASE_PATH=/LipiParse npm run build && npm run check:out`. Expected: PASS.
- [ ] **Step 5: Write `pages.yml`.** Trigger: push to `main` touching `frontend/**` or the workflow, plus `workflow_dispatch`. Job `build`: `actions/checkout`, `actions/setup-node` (LTS, npm cache on `frontend/package-lock.json`), `npm ci`, `npm test`, `npm run build` with `NEXT_PUBLIC_BASE_PATH: /${{ github.event.repository.name }}`, `npm run check:out`, `actions/upload-pages-artifact` with `path: frontend/out`. Job `deploy`: `needs: build`, `permissions: pages: write, id-token: write`, `environment: github-pages`, `actions/deploy-pages`. Top-level `permissions: contents: read`. Add an empty `frontend/out/.nojekyll` step only if Pages drops `_next/` (the Pages artifact action does not run Jekyll, so it should not be needed; verify in Step 7).
- [ ] **Step 6: Enable Pages.** In repo Settings, Pages, Source: GitHub Actions. (Manual, one time.)
- [ ] **Step 7: Verify live.** Push; the workflow is green; the landing page loads with its CSS and JS (the `_next/` assets return 200); opening `/LipiParse/workspace/job/?id=123` directly loads the app shell, not GitHub's 404 page.
- [ ] **Step 8: Commit.**

```bash
git add frontend .github
git commit -m "feat(frontend): Next.js static export and GitHub Pages deploy"
```

### Task 2: Runtime config, API client and mock core

**Status: Done.**

**Files:**
- Create: `frontend/lib/config.ts`, `frontend/lib/api.ts`, `frontend/components/ServiceDown.tsx`, `frontend/app/providers.tsx`, `frontend/mock-core/server.mjs`
- Test: `frontend/tests/config.test.ts`, `frontend/tests/api.test.ts`, `frontend/mock-core/server.test.mjs`

**Interfaces:**
- Produces:
  - `interface AppConfig { apiBase: string; googleClientId?: string; devLogin?: boolean; brand: { name: string }; documentTypes: string[]; limits: { maxPages: number; maxFileMb: number }; screens: string[]; plans?: unknown }`
  - `loadConfig(basePath: string, fetchFn?: typeof fetch): Promise<AppConfig>` fetches `${basePath}/config.json`, then `GET {apiBase}/public-config`, and merges them; throws `ApiError{code:'service_unreachable'}` if the API call fails.
  - `class ApiError extends Error { code: string; retryable: boolean; status: number }`
  - `createApi(cfg: {apiBase: string}, getToken: () => string | null, onUnauthorized: () => void): { get<T>(path: string, query?: Record<string,string>): Promise<T>; post<T>(path: string, body?: unknown | FormData): Promise<T>; patch<T>(path: string, body: unknown): Promise<T>; put<T>(path: string, body: unknown): Promise<T>; del(path: string): Promise<void>; blob(path: string): Promise<Blob> }`
  - `<Providers>` wraps the app with a TanStack `QueryClientProvider` and a `ConfigProvider` that loads config on mount and renders `<ServiceDown onRetry>` when loading failed.
  - Mock core: `node mock-core/server.mjs --port 8000 --origin http://localhost:3000` implements `GET /public-config`, `POST /jobs`, `GET /jobs/{id}`, `GET /jobs`, `GET /jobs/{id}/file`, `GET /jobs/{id}/result`, `PATCH /jobs/{id}/result`, `GET /jobs/{id}/export`, `GET /search`, `GET|POST /parties`, `PUT /me/settings`; in-memory; accepts token `dev-token`; allows CORS only for `--origin`.

- [ ] **Step 1: Write failing tests.**
  - `config.test.ts`: `loadConfig merges static and public config`; `loadConfig requests config.json under the base path` (fake fetch records the URL; with basePath `/LipiParse` it is `/LipiParse/config.json`); `loadConfig throws service_unreachable when API fails`; `ServiceDown renders a Retry button when config fails` (React Testing Library; Review Focus 1).
  - `api.test.ts`: `sends Bearer token`; `maps error body to ApiError with code and retryable`; `calls onUnauthorized on 401`.
  - `server.test.mjs`: `allows the configured origin`; `rejects another origin with 403`; `POST /jobs then GET /jobs/{id} reaches status done within 3 polls`; `request without token returns 401 with {code:'unauthorized'}`.
- [ ] **Step 2: Run to confirm failure.** Run: `cd frontend && npm test`. Expected: FAIL (modules not found).
- [ ] **Step 3: Implement** the interfaces above. The mock uses only Node's `http` module, no dependencies.
- [ ] **Step 4: Run to confirm pass.** Run: `cd frontend && npm test`. Expected: PASS, all tests green.
- [ ] **Step 5: Commit** (`feat(frontend): runtime config, API client, mock core`).

### Task 3: Google sign-in and route guard

**Status: Done.** Google verification tested with fakes only.

**Files:**
- Create: `frontend/lib/auth.tsx`, `frontend/app/login/page.tsx`, `frontend/app/workspace/layout.tsx`
- Test: `frontend/tests/auth.test.tsx`

**Interfaces:**
- Consumes: `loadConfig`, `createApi` (Task 2).
- Produces: `<AuthProvider>` and `useAuth(): { token: string | null; user: { email: string } | null; signIn(idToken: string): void; signOut(): void; api: ReturnType<typeof createApi> }`. `app/workspace/layout.tsx` is a client component: with no token it calls `router.replace('/login?next=' + encodeURIComponent(path))`; the login page returns to `next` after sign-in (only paths starting with `/workspace` are accepted as `next`, to avoid open redirects).

- [ ] **Step 1: Write failing tests.** `workspace layout redirects to /login with next param when no token`; `after sign-in returns to the next path`; `ignores a next param that is not under /workspace`; `a 401 from the API clears the token and redirects to login with next` (Review Focus 3); `landing and privacy pages render without a token`.
- [ ] **Step 2: Run to confirm failure.** Run: `cd frontend && npm test -- auth`. Expected: FAIL.
- [ ] **Step 3: Implement.** Token held in React state and `sessionStorage` (cleared on tab close). Real login loads Google Identity Services (`https://accounts.google.com/gsi/client`) with `config.googleClientId` and passes the ID token to `signIn` as the Bearer token (PRD 8.3). When `config.devLogin` is true, the login page shows a "Dev login" button that signs in with `dev-token`; the production API never sets `devLogin`.
- [ ] **Step 4: Run to confirm pass.** Run: `cd frontend && npm test -- auth`. Expected: PASS.
- [ ] **Step 5: Commit** (`feat(frontend): Google sign-in and route guard`).

### Task 4: Upload and job status

**Status: Done.**

**Files:**
- Create: `frontend/components/UploadBox.tsx`, `frontend/components/PasswordPrompt.tsx`, `frontend/lib/useJobPoll.ts`, `frontend/app/workspace/page.tsx`
- Test: `frontend/tests/jobpoll.test.tsx`, `frontend/tests/upload-validate.test.ts`

**Interfaces:**
- Consumes: `useAuth().api` (Task 3); `AppConfig.limits`.
- Produces:
  - `validateUpload(file: {name: string; size: number}, limits: AppConfig['limits']): { ok: true } | { ok: false; reason: 'too_large' | 'empty' }`
  - `useJobPoll(jobId: string | null, intervalMs = 1500): { job: Job | undefined; error: ApiError | null }` using `useQuery` with `refetchInterval` that returns `false` once status is `done` or `failed`; `Job = { id: string; status: 'queued'|'running'|'done'|'failed'; error?: {code: string; message: string}; party_id?: string }`.
  - Upload sends `POST /jobs` multipart: `file`, optional `party_id`, optional `password` (used once, never kept in React state beyond the request, never put in `localStorage` or the query cache).

- [ ] **Step 1: Write failing tests.** `validateUpload rejects a file over maxFileMb`; `validateUpload rejects an empty file`; `useJobPoll stops after done`; `useJobPoll stops after failed and exposes the error`; `a password_required error opens PasswordPrompt and the retry sends the password` (component test, mock API).
- [ ] **Step 2: Run to confirm failure.** Run: `cd frontend && npm test -- jobpoll upload-validate`. Expected: FAIL.
- [ ] **Step 3: Implement** as specified. Page-count limits (`maxPages`) are enforced by the server (`page_limit` error); the page shows the server message. File size is checked client-side first (Review Focus 4). A queued job shows "Waiting in queue".
- [ ] **Step 4: Run to confirm pass.** Expected: PASS.
- [ ] **Step 5: Commit** (`feat(frontend): upload and job status`).

### Task 5: File preview

**Status: Changed.** Native viewers: PDF in the browser's viewer (no PDF.js, no in-PDF search), images, CSV read-only (first 500 rows), Markdown and text as plain text; Word preview removed; `.xlsx` download only.

**Files:**
- Create: `frontend/lib/preview.ts`, `frontend/components/FilePreview.tsx`
- Test: `frontend/tests/preview.test.tsx`

**Interfaces:**
- Produces: `previewKind(filename: string): 'pdf' | 'image' | 'docx' | 'grid' | 'text' | 'none'`; `<FilePreview jobId filename />` loads the original from `GET /jobs/{id}/file`.

- [ ] **Step 1: Verify the plugin before using it.** Run `npm view @open-file-viewer/core license version` (and the React wrapper and `lite` entry the PRD names). Expected: license `MIT`. If the React wrapper does not exist, use the core SDK inside a client component with a ref. If the licence is not MIT, stop and ask the owner (PRD question 22).
- [ ] **Step 2: Write failing tests.** `previewKind maps extensions`: `a.pdf`→`pdf`, `a.JPG`→`image`, `a.png`→`image`, `a.docx`→`docx`, `a.xlsx`→`grid`, `a.csv`→`grid`, `a.md`→`text`, `a.txt`→`text`, `a.pages`→`none`, `noextension`→`none`. `FilePreview shows download-only for none` (text "no preview" and a download link).
- [ ] **Step 3: Implement** `previewKind` (case-insensitive extension map). `FilePreview` loads the viewer with `next/dynamic(() => import(...), { ssr: false })` so it is a separate chunk and not in the first load; `grid` kind renders `ResultGrid` read-only (Task 6); `none` renders the download-only message and link.
- [ ] **Step 4: Run to confirm pass.** Run: `cd frontend && npm test -- preview`. Expected: PASS.
- [ ] **Step 5: Check bundle impact.** Run `npm run build` and confirm from the build output that the viewer is not in the first-load JS of `/`; record the first-load size in the commit message.
- [ ] **Step 6: Commit** (`feat(frontend): file preview with lazy viewer`).

### Task 6: Editable result grid, checks and revisions

**Status: Changed.** Plain editable table, not AG Grid or Tabulator (AG Grid judged too large for 10 to 500 rows). Revisions, restore and stale-tab prompt done. The plan's check set is reduced to the three server checks.

**Files:**
- Create: `frontend/lib/results.ts`, `frontend/components/ResultGrid.tsx`, `frontend/components/ChecksPanel.tsx`
- Test: `frontend/tests/results.test.tsx`

**Interfaces:**
- Produces:
  - `interface Check { id: string; ok: boolean; message: string; row?: number }`
  - `interface JobResult { revision: number; edited_by_user: boolean; columns: {field: string; header: string}[]; rows: Record<string, string | number | null>[]; checks: Check[] }`
  - `getResult(api, jobId: string): Promise<JobResult>`
  - `saveEdit(api, jobId: string, baseRevision: number, rows: JobResult['rows']): Promise<JobResult>` calls `PATCH /jobs/{id}/result` with `{base_revision, rows}`; a `409 stale_revision` is thrown as `ApiError`.
  - `<ResultGrid result readOnly onSave={(rows) => void} />` using AG Grid Community, loaded with `next/dynamic({ssr:false})`, with a quick-filter box and cell editing; `<ChecksPanel checks onSelectRow>` lists failures first, and selecting one scrolls to and highlights its `row`.

- [ ] **Step 1: Write failing tests.** `saveEdit sends base_revision and returns the new revision`; `saveEdit surfaces stale_revision as ApiError with status 409` (Review Focus 5); `ChecksPanel lists failed checks before passed ones`; `a result with edited_by_user shows the label "edited by you"`; `on stale_revision the page offers Reload and keeps the user's typed edits until they choose` (component test).
- [ ] **Step 2: Run to confirm failure.** Run: `cd frontend && npm test -- results`. Expected: FAIL.
- [ ] **Step 3: Implement** as specified. Revision 1 (the OCR output) is never overwritten: a "Revert to original" button loads revision 1 into the grid and saves it as a new revision.
- [ ] **Step 4: Run to confirm pass.** Expected: PASS.
- [ ] **Step 5: Commit** (`feat(frontend): editable grid, checks, revisions`).

### Task 7: Split-view job page and export

**Status: Done.** Export `xlsx`, `csv`, `md`; `tally` export is not built.

**Files:**
- Create: `frontend/app/workspace/job/page.tsx` (replaces the Task 1 placeholder)
- Test: `frontend/e2e/job-flow.spec.ts` (Playwright, against the mock core)

**Interfaces:**
- Consumes: `FilePreview` (Task 5), `ResultGrid` and `ChecksPanel` (Task 6), `useJobPoll` (Task 4).
- Produces: the page reads `id` from `useSearchParams()` and is wrapped in `<Suspense>` (required for static export); a missing `id` shows "No job selected" with a link to history. Export buttons call `GET /jobs/{id}/export?format=xlsx|csv|md` (backend "API additions") and download the returned blob; the page always exports the latest saved revision, so unsaved edits are saved first.

- [ ] **Step 1: Write the failing e2e test.** Start the mock core and `next dev`; dev-login; upload a sample PDF; wait for `done`; the browser URL is `/workspace/job/?id=<id>`; preview is on the left and the grid on the right; **reload the page and it still shows the job** (Review Focus 2); edit one cell; save; the label "edited by you" and revision 2 appear; click Export xlsx and a download starts whose name ends `.xlsx`.
- [ ] **Step 2: Run to confirm failure.** Run: `cd frontend && npm run e2e`. Expected: FAIL.
- [ ] **Step 3: Implement the page**: two columns on wide screens, tabs on narrow ones; status banner above the grid while the job is not `done`; a failed job shows the server message.
- [ ] **Step 4: Run to confirm pass.** Expected: PASS.
- [ ] **Step 5: Add `npm run e2e` to the `build` job in `pages.yml`**, running against `next start`-less static output served by `npx serve out` (install Playwright browsers with `npx playwright install --with-deps chromium`), so the exact files that get deployed are the ones tested and a broken flow blocks the deploy.
- [ ] **Step 6: Commit** (`feat(frontend): job split view and export`).

### Task 8: History, search, parties and settings

**Status: Done.**

**Files:**
- Create: `frontend/app/workspace/history/page.tsx`, `frontend/app/workspace/settings/page.tsx`, `frontend/components/PartyPicker.tsx`
- Test: `frontend/tests/history.test.tsx`, `frontend/e2e/history.spec.ts`

**Interfaces:**
- Consumes: `GET /jobs?party_id=`, `GET /search?q=`, `GET|POST /parties`, `PUT /me/settings {keep_history}`, `POST /me/drive/connect`, `DELETE /me/drive`.
- Produces: history list (name, date, party, status; Preview, Download, Delete per row; Preview links to `/workspace/job/?id=`); search box queries `/search` with a 300 ms debounce; settings toggle for keep history shows the 7-day grace warning from PRD 10.1 before confirming; Drive connect and disconnect buttons, with upload status per job (`pending|done|failed`, failed shows Retry).

- [ ] **Step 1: Write failing tests.** `search is debounced and sends one request for fast typing`; `turning keep_history off shows the 7-day warning and sends PUT only after confirm`; `history filters by party`; `a job with drive_status failed shows Retry`.
- [ ] **Step 2: Run to confirm failure.** Expected: FAIL.
- [ ] **Step 3: Implement** pages and `PartyPicker` (also used by the upload page from Task 4, which then sends `party_id`).
- [ ] **Step 4: Run unit and e2e tests.** Run: `cd frontend && npm test && npm run e2e`. Expected: PASS.
- [ ] **Step 5: Commit** (`feat(frontend): history, search, parties, settings`).

### Task 9: SEO pages, privacy page, sitemap

**Status: Changed (partly).** Privacy page and sitemap exist; only a handful of content pages, no per-bank pages.

**Files:**
- Create: `frontend/content/` (markdown with front matter `title`, `description`: `privacy.md`, `how-to/*.md`, `convert/*.md`), `frontend/app/[...slug]/page.tsx`, `frontend/app/sitemap.ts`, `frontend/app/robots.ts`
- Test: `frontend/scripts/check-out.mjs` (extend)

**Interfaces:**
- Produces: `app/[...slug]/page.tsx` with `export const dynamicParams = false`, `generateStaticParams()` listing every markdown file under `content/`, and `generateMetadata()` from front matter; `sitemap.ts` and `robots.ts` set `export const dynamic = 'force-static'`. Privacy page contains the exact statements "kept for 30 days" and "not encrypted at rest".

- [ ] **Step 1: Extend `check-out.mjs` (failing).** Assert `privacy/index.html` exists and contains both statements; `sitemap.xml` lists the privacy page; at least one `convert/*/index.html` exists with a non-empty `<title>` and a `<meta name="description">`.
- [ ] **Step 2: Run to confirm failure.** Run: `cd frontend && npm run build && npm run check:out`. Expected: FAIL.
- [ ] **Step 3: Implement the content route** with `gray-matter` and `react-markdown`, and write the privacy page plus one sample each for `convert/pdf-to-excel` and `how-to/bank-statement-to-excel`. Real SEO copy per bank is content work tracked outside this plan (PRD 12.1).
- [ ] **Step 4: Run to confirm pass.** Expected: PASS.
- [ ] **Step 5: Commit** (`feat(frontend): prerendered SEO and privacy pages`).

### Task 10: Templates, ledger compare and plans screens

**Status: Changed (partly).** Templates and ledger compare done (screens off by default); plans screen exists, page packs and annual plan have no payment or prices.

These screens depend on backend Tasks B13 to B15 and ship after them. Each is a small page on the same patterns; do them in this order.

**Files:**
- Create: `frontend/app/workspace/templates/page.tsx`, `frontend/app/workspace/compare/page.tsx`, `frontend/app/workspace/plans/page.tsx`
- Test: `frontend/tests/templates.test.tsx`, `frontend/tests/compare.test.tsx`, `frontend/tests/plans.test.tsx`

**Interfaces:**
- Templates: "Save as template" on the job page sends `{name, party_id, mapping}`; applying a template to a new job happens server-side before review; the page lists and deletes templates for the current party only.
- Compare: two uploads, then four tables: `matched`, `only_in_1`, `only_in_2`, `amount_differs`, with a visible warning when the response includes `period_mismatch: true`.
- Plans: shows trial pages left, pack purchase and annual plan; on `trial_exhausted` anywhere in the app, the error message links to this page; prices come from `GET /public-config` (`plans`), never hard-coded.

- [ ] **Step 1: Write failing tests.** `compare renders four buckets from a response fixture`; `compare shows the period warning when period_mismatch is true`; `trial_exhausted error links to /workspace/plans`; `plans page renders prices from config, not constants`; `templates list shows only the current party's templates`.
- [ ] **Step 2: Run to confirm failure.** Expected: FAIL.
- [ ] **Step 3: Implement the three pages** and extend the mock core with `/templates`, `/compare` and `/plans` responses.
- [ ] **Step 4: Run to confirm pass.** Run: `cd frontend && npm test`. Expected: PASS.
- [ ] **Step 5: Commit** (`feat(frontend): templates, compare, plans screens`).

### Task 11: Hardening for a public static site

**Status: Pending (not verified in this review).** Check the security e2e and `check:out` scripts before marking.

**Files:**
- Modify: `frontend/app/layout.tsx`, `.github/workflows/pages.yml`
- Test: `frontend/e2e/security.spec.ts`

**Interfaces:**
- Produces: a CSP `<meta http-equiv="Content-Security-Policy">` in the root layout (Pages cannot set headers, PRD 8.4) allowing `self`, the configured API origin and Google's sign-in origins. **Known ceiling:** Next's static export inlines small bootstrap scripts, so `script-src` needs `'unsafe-inline'` until the build can emit hashes; record this in the layout comment and tighten when practical. A CI step fails the build if `out/` contains `client_secret`, a private-key header, or a value from `clients/`. A bundle budget check fails if the first-load JS of `/` exceeds 250 KB gzip (adjust once Task 5 reports the real number).

- [ ] **Step 1: Write the failing e2e test.** `a file name containing script tags renders as text, not code`; `the app calls only the page, the configured API origin and Google` (record network request hosts during the job flow).
- [ ] **Step 2: Run to confirm failure.** Run: `cd frontend && npm run e2e -- security`. Expected: FAIL.
- [ ] **Step 3: Implement** the CSP meta, the CI secret scan and the budget check.
- [ ] **Step 4: Run all checks.** Run: `cd frontend && npm test && npm run build && npm run check:out && npm run e2e`. Expected: all PASS.
- [ ] **Step 5: Commit** (`chore(frontend): CSP, secret scan, bundle budget`).

---

## Self-Review

- **Spec coverage:** GitHub Pages deploy and runtime config (8.4: T1, T2); Google sign-in (T3); upload, password-protected PDFs, parties (4.1, 12.1 T13: T4, T8); preview of any type and download-only fallback (4.1: T5); editable grid, revisions, "edited by you" (4.1, 4.1.1: T6); split view and export (4.1: T7); history, search, keep-history setting, Drive (10.1: T8); SEO pages and privacy statements (2.2, 10.1: T9); templates, compare, plans (12.1 T14 to T16: T10); public-site security (8.4: T11). Gap noted: Google Drive OAuth consent screen verification is not a frontend task (PRD question 20).
- **Next.js-specific risks covered:** `basePath` not applied to raw `fetch` (T2 test); job page uses `?id=` so refresh works (T1 check, T7 e2e); `useSearchParams` needs Suspense under export (T7); no middleware, so guard is client-side (T3); CSP limit (T11).
- **Types:** `ApiError`, `AppConfig`, `Job`, `JobResult`, `Check` are defined once (Tasks 2, 4, 6) and used with the same names later.
- **Assumptions to confirm** (also in the backend plan): export endpoint `GET /jobs/{id}/export?format=`, party endpoints, `stale_revision` (409) code, `password_required` / `password_wrong` / `page_limit` / `trial_exhausted` codes, `/public-config` shape. The PRD names none of these; the backend plan defines them so both sides match.
