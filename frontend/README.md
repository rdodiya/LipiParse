# LipiParse frontend

A static website for LipiParse: upload a PDF, scan, photo or Word file, follow its status, and (in later tasks) preview the original beside the extracted data, edit and search it, and export. It is built with Next.js `output: 'export'` into plain files in `out/`, served from GitHub Pages. There is no Node server at runtime. The browser talks only to the core API, over HTTPS, with `Authorization: Bearer <token>` (no cookies).

Today the app has: landing page, Google sign-in (and a dev login), a guarded workspace with a sidebar, the upload page (upload box, locked-PDF password prompt, live job status, recent jobs), and the runtime config and API client. The job page (split view, editing, export), history with search and party filter, parties and settings are built, and so are the real landing page and the prerendered content pages (privacy, terms, pricing, bank statements, invoices, audit ledger, how-to and convert pages), with a sitemap and robots.txt. See `docs/superpowers/plans/2026-12-19-lipiparse-frontend.md`.

## Stack

Next.js (App Router, static export) with React and TypeScript, Tailwind CSS v4 (design tokens in `app/globals.css`, see `DESIGN.md`), TanStack Query for fetching and polling, Vitest with React Testing Library for tests, Playwright for end-to-end tests (`e2e/`).

## Folder map

```
app/                    routes
  layout.tsx            html shell, header, <Providers>
  providers.tsx         QueryClient, ConfigProvider, AuthProvider
  page.tsx, login/      public pages (landing with the Motion 10 demo, sign in)
  [...slug]/page.tsx    markdown content pages (generateStaticParams over content/, dynamicParams = false)
  sitemap.ts, robots.ts force-static; sitemap lists / and every content page
  workspace/layout.tsx  title and noindex; renders components/WorkspaceShell.tsx, the client-side auth guard + sidebar shell (Upload, Current job, History and search, Settings)
  login/layout.tsx      title and noindex for the (client) sign-in page
  workspace/page.tsx    upload (with party picker) + recent jobs
  workspace/job/        job page: split view and export (one static route, id comes from ?id=)
  workspace/history/    history table, search, party filter
  workspace/settings/   keep-history switch, Google Drive (shown as Planned)
  workspace/templates/, compare/, plans/   optional screens, shown only when public-config.screens lists them
content/                markdown pages with front matter (title, description, optional cta and ctaHref)
components/             RequireScreen, SaveTemplate, TemplatePicker, LandingDemo, Markdown, PublicOnly, UploadBox, PartyPicker, PasswordPrompt, JobStatus, RecentJobs, FilePreview, ResultEditor, ResultGrid, ChecksPanel, Mark, ServiceDown, GoogleSignIn, HeaderControls
lib/
  content.ts            allPages, getPage: read content/**/*.md at build time (gray-matter); a missing title or description fails the build
  site.ts               SITE_ORIGIN, BASE_PATH, absUrl, PUBLIC_NAV (canonical, Open Graph and sitemap URLs)
  config.ts             loadConfig, AppConfig
  configContext.tsx     ConfigProvider, useConfig, RequireConfig
  api.ts                createApi, ApiError
  auth.tsx              AuthProvider, useAuth, safeNext
  preview.ts            previewKind(filename): pdf | image | grid | text | none
  results.ts            getResult, saveEdit, runChecks, formatMoney, parseMoney, JobResult, Check
  useResultEditor.ts    draft rows and document details, live checks, save, revert, stale-revision conflict, revisions, toast
  useJobPoll.ts         polls GET /jobs/{id} until done or failed
  currentJob.ts         remembers the job id for the sidebar's "Current job"
  download.ts           saveBlob(blob, fileName): download a blob fetched with the bearer token
mock-core/server.mjs    in-memory stand-in for the core API (no dependencies)
public/config.json      {"apiBase": "...", "contactEmail": ""}
scripts/check-out.mjs   asserts the generated site in out/ (checkOut(dir) is exported; check-out.test.mjs covers it)
scripts/serve-out.mjs   serves out/ like Pages does (base path, 404.html), for Playwright
lib/csp.ts              buildCsp, API_ORIGIN: the Content-Security-Policy for the root layout's meta tag
e2e/                    Playwright specs (job-flow, session, security) and fixtures.ts
playwright.config.ts    starts the mock core and serve-out as web servers
tests/                  Vitest specs (mock-core/server.test.mjs lives beside the mock)
```

## Scripts

Run from `frontend/`.

| Script | What it does |
| --- | --- |
| `npm run dev` | Next dev server on http://localhost:3000 |
| `npm run build` | Static export into `out/` |
| `npm test` | Vitest, all unit and component tests |
| `npm run check:out` | Fails unless `out/` has `index.html`, `404.html`, `config.json`, `workspace/job/index.html`, `sitemap.xml`, `robots.txt`, `privacy/index.html` (saying "kept for 30 days" and "Your file, and everything read from it, is stored encrypted", and never "not encrypted at rest" or "not yet encrypted"), `terms/index.html`, `login/index.html`, `workspace/index.html`, `icon.svg`, `icon-32.png`, `apple-touch-icon.png` and `og.png`, a sitemap that lists the privacy and terms pages and not sign-in or the workspace, `noindex` on sign-in and the workspace, an absolute `og:image` ending `/og.png` and icon links that name files in `out/`, `convert/*/index.html` with a title, description and canonical, `config.json` holds only `apiBase` and an optional `contactEmail` (empty or a plain address), every `.html` has the CSP meta tag (no `unsafe-eval`, and `connect-src` allows the `apiBase` origin), `apiBase` is an `https:` URL on a public host (a `http:` or loopback one fails; `CHECK_OUT_ALLOW_LOCAL_API=1 npm run check:out` allows it for a local development build), no file contains `client_secret`, a private-key header, `artifactory`, a Google Fonts host or `navaera`, and the scripts `index.html` loads stay under 250 KB gzip |
| `npm run mock` | Mock core on http://localhost:8000, CORS allowed for http://localhost:3000 |
| `npm run e2e` | Playwright against the built `out/` and the mock core (see End-to-end tests) |

## Environment

`NEXT_PUBLIC_BASE_PATH` is read at build time. Use `/LipiParse` for `github.io/<repo>`, leave it empty on a custom domain. It becomes Next's `basePath`, and `lib/configContext.tsx` uses it to fetch `config.json`. Because it is baked in at build, build with it set when you want to check a Pages build:

```
NEXT_PUBLIC_BASE_PATH=/LipiParse npm run build && npm run check:out
```

(On Windows shells without inline env, use `env NEXT_PUBLIC_BASE_PATH=/LipiParse npm run build`.)

`NEXT_PUBLIC_SITE_ORIGIN` (default `https://rdodiya.github.io`, no trailing slash; `pages.yml` sets it from the repository owner) is the origin used for canonical links, the absolute `og:image` URL, `sitemap.xml` and `robots.txt`. Set it when the site moves to a custom domain, and leave `NEXT_PUBLIC_BASE_PATH` empty there.

The favicon (`public/icon.svg`, `public/icon-32.png`), the apple touch icon (`public/apple-touch-icon.png`) and the social preview (`public/og.png`, 1200x630) are plain files drawn from the logo mark and the tokens in `globals.css`. `app/layout.tsx` links them with the base path in front, and `OG_IMAGE` in `lib/site.ts` gives the preview's absolute URL; a page that sets its own `openGraph` must repeat `images: [OG_IMAGE]`. Sign-in and the workspace set `noindex` in their layouts. On a project path such as `/LipiParse/` (GitHub Pages) crawlers ignore `robots.txt`, because they only read it at the host root, so `noindex` is what keeps those pages out; `robots.txt` and the sitemap take effect on a custom domain with an empty base path.

The home page carries two JSON-LD blocks (`lib/jsonld.ts`, `components/JsonLd.tsx`): a `SoftwareApplication` (category `FinanceApplication`, operating system `Web`) and an `Organization` (name, URL, logo). There is no `Offer` (prices are not set), no rating or review and no address or phone, and no `FAQPage` because no page shows questions and answers. They are inert data under the CSP, and `npm run check:out` fails if the home page's JSON-LD does not parse, lacks either type, or carries `offers`, `aggregateRating` or `review`.

## Landing and content pages

- **Landing** (`app/page.tsx`): the prototype home page. `components/LandingDemo.tsx` is the one authored animation on the public pages (DESIGN.md Motion 10): on first view, after 600 ms, sample row 7's balance corrects to 2,13,530.00 and the check clears (cross cross-fades to tick, tint and ring fade, status text changes), with a Replay button. It reuses `runChecks` and `StateMark`, so the result comes from the real check, not a scripted flag. With `prefers-reduced-motion` the first view is the end state, and Replay swaps to the failing state at once and back after 600 ms with no transition. All its figures are labelled sample data.
- **Header and footer** (`components/SiteHeader.tsx`, `app/layout.tsx`): Bank statements, Invoices, Audit ledger, Pricing, Contact, the light/dark toggle, Sign in and Upload a file. In `/workspace` the header shows the user (avatar and email) instead. Under 1024px the nav moves into a menu sheet, and the footer repeats the links. The footer's last line, "Built by rdodiya" with Email and LinkedIn links (`components/BuiltBy.tsx`), shows on every page including the workspace. The LinkedIn address is `LINKEDIN_URL` in `lib/site.ts`; it is empty, so the link is not shown until one is pasted there.
- **Contact (firms)**: `components/ContactForm.tsx` at `/#contact`. `lib/contact.ts` validates the enquiry and builds the encoded `mailto:` (`tests/contact.test.ts`). The CSP has `form-action 'self'`, so the form navigates to the `mailto:` instead of posting.
- **Content pages**: add a markdown file under `content/` and it becomes a page at the same path (`content/how-to/x.md` is `/how-to/x/`), is listed in the sitemap, and gets its title, description, canonical and Open Graph tags from the front matter. `title` and `description` are required. `cta` and `ctaHref` (an in-app path) add a button under the lead. Links to `/...` paths in the body go through `next/link` so the base path is added. Raw HTML is not rendered, so a Gujarati or Hindi snippet that needs `lang` belongs in a component, not in markdown.
- **Pricing** says plainly that plans and prices are not set yet. Do not add prices, customer numbers or compliance claims until they exist (PRODUCT.md).
- `next dev` logs "missing param" errors for `/favicon.ico` and similar paths, because the catch-all route has `dynamicParams = false` under `output: 'export'`. The static build is not affected.

## Configuration: `config.json` and `/public-config`

The site is built once and works for any client, so settings are read at runtime in two steps (`loadConfig`):

1. `config.json` next to the site (`public/config.json`) holds `{"apiBase": "<url of the core API>", "contactEmail": ""}`. The file is public. It never holds secrets, keys or client names. `contactEmail` is the address the landing page's firms contact form opens a `mailto:` to; it is read straight from this file (not from the API) so the form works when the API is down. Leave it empty until a real enquiries address exists: the form then says enquiries are not set up yet and cannot be sent.
2. `GET {apiBase}/public-config` returns everything else: `brand`, `documentTypes`, `limits` (`maxPages`, `maxFileMb`), `screens`, and optionally `googleClientId`, `devLogin`, `plans`.

The two are merged into `AppConfig`. If either request fails the app shows a "Service unreachable" screen with a Retry button in the workspace and on the login page; public pages still render. Upload limits in the browser come from `limits.maxFileMb`: an oversize, empty or unsupported file is refused with a message before anything is sent. The page limit (`maxPages`) is enforced by the server.

## Run it against the mock core

```
npm run mock        # terminal 1: mock core on :8000
npm run dev         # terminal 2: site on :3000
```

Open http://localhost:3000/login/ and choose "Continue as dev user" (the mock sets `devLogin: true` and accepts the token `dev-token`). Mock conventions for trying the flows:

- A job reaches `done` on its third status check or after 3 seconds.
- A file name containing `locked` asks for a password; the right one is `secret` (a wrong one gets `password_wrong`).
- A file name containing `fail` ends as a failed job.
- `npm run mock -- --screens upload,history` sets `public-config.screens` (default: all six); `--plans none` leaves `plans` out; `--drive` turns Google Drive on (see History, search, parties and settings). Names containing `other` or `may` give the compare screen ledgers that differ (see Templates, compare and plans below). The plan prices in the mock are sample numbers, not real prices.

`public/config.json` points at `http://localhost:8000`, so no other setup is needed.

## File preview

`<FilePreview jobId fileName contentType? />` shows the original upload read-only, on a light page in a 4px halo (light in dark mode too). It fetches `GET /jobs/{id}/file` with the bearer token through `api.blob`, so there is no plain link; the Download button does the same fetch. Object URLs are revoked on unmount. Nothing about the document is logged.

Rendering is native, chosen after checking the Open File Viewer packages on npm (`@open-file-viewer/core` and `/react`, both MIT 1.0.0): they pull in about 25 runtime dependencies (three, mermaid, leaflet, a fork of SheetJS and more) whose licences we have not vetted, so they were not added. Used instead:

| Kind | Rendering | Library (licence) |
| --- | --- | --- |
| pdf | `<iframe>` of an object URL typed `application/pdf` | browser |
| jpg, jpeg, png | `<img>` | browser |
| csv | read-only table, first 500 rows, loaded on demand | `papaparse` 5.7.2 (MIT) |
| md, txt | plain text in a `<pre>` (never parsed as HTML), first 200,000 characters | browser |
| xlsx and anything else | "No preview, download only" and a Download button | none: no MIT spreadsheet parser was vetted; the extracted rows are in the result grid (Task 6) |

Word (.docx) is uploaded (the OCR module reads its text and tables natively) but never previewed: it is a download-only card, like any other type without a viewer. Only Word 2007+ is accepted (the file chooser lists `.docx` and its MIME type); old `.doc` and macro-enabled `.docm` are refused in the browser and by the core (`415 unsupported_type`). The earlier `docx-preview` renderer stays removed: it set links from the document as `href` with no scheme check, and the CSP's `'unsafe-inline'` would have let a `javascript:` link run.

The CSP allows exactly this: `frame-src blob:` and `img-src blob: data:` (checked in a real browser: the PDF viewer renders under `object-src 'none'`).

## Result grid, checks and revisions

Compose with `const editor = useResultEditor(jobId)` (`lib/useResultEditor.ts`) and `<ResultEditor editor={editor} readOnly? />`. The hook loads `GET /jobs/{id}/result`, keeps the user's draft rows and document details (the lines before and after the table: editable label and value, Add detail, Remove; Tab moves, Enter commits, Escape abandons) apart from the saved revision, re-runs checks live, and exposes `save()` (returns `true` on success, so a page can save before exporting), `revert()`, `reload()`, `saveOverLatest()`, `revisions` (newest first, "Edited by you" / "Original OCR output" / "Restored original OCR output"), `dirty`, `conflict` and `toast`. The pieces are exported too: `<ResultGrid columns rows checks baseline readOnly selectedRow onSelectRow onEdit onInvalid filter />` and `<ChecksPanel checks onSelectRow />`.

- `lib/results.ts`: `getResult(api, jobId, revision?)`, `saveEdit(api, jobId, baseRevision, rows, details?)` (`PATCH` with `{base_revision, rows}` and `details` only when they changed, so a rows-only save keeps the stored ones; a newer revision rejects with `ApiError` 409 `stale_revision`), `runChecks(rows, columns)` (running balance hint, see below), `formatMoney` (Indian grouping, two decimals) and `parseMoney`.
- Grid: a plain `<table>` with an `<input>` per cell, not AG Grid. AG Grid Community (MIT, 37.0.0) was checked; it is a large dependency for 10 to 500 rows, and the mark column, the ringed failing cell and the ruled look would mean overriding its theme. Tab moves, Enter commits, Escape abandons, an invalid number reverts with "Enter a number, for example 2,13,530.00".
- Two tabs: a save rejected as `stale_revision` keeps the typed edits and offers "Reload newer revision" (drops them) or "Save mine as a new revision" (on top of the newer one; both stay in the history).
- Revert loads revision 1 and saves it as a new revision; revision 1 is never overwritten.
- The running-balance check is an editor hint only, and it prefers silence to a false alarm. It reads lakh and thousands grouping, currency symbols, `CR`/`DR` suffixes (DR on a balance is negative), a leading minus and parentheses; `-` or empty debit/credit is zero. A row it cannot read with certainty is skipped, with the row after it. It detects oldest-first or newest-first from which direction agrees, and shows nothing when that is unclear, when a comma is used as decimal, or when one column each for debit, credit and balance (by the word in the name) cannot be found. The API gives no opening balance, so the first row in time order is not checked. When the columns are not found, the server's checks are shown.
- Motion (DESIGN.md 1 to 5) is CSS transitions only, with `@starting-style` for entering elements; `prefers-reduced-motion` turns it off and the marks and text carry every change.

## Job page and export

`app/workspace/job/page.tsx` is one static route, `/workspace/job/?id=<id>`, so a refresh or deep link works on Pages. It reads `id` with `useSearchParams()` inside `<Suspense>`. No `id` shows "No job selected" and a link to Upload; an unknown id shows "This job was not found". Queued, running and failed jobs show `JobStatus` (a failed one shows the server message and "Upload another file"); a done job shows the split view: the original (`FilePreview`) beside the grid, with checks and revisions below the data.

- **Split view / Editor** toggle: Editor hides the original and moves checks to a 340px right column; the choice is kept in `localStorage` (`lp-job-view`). Under 1100px everything is one column: data, checks, original.
- **Row to original**: selecting a row (click, focus or from the check list) highlights the original's matching line (text and CSV previews, matched on the row's longest text cell) and scrolls it into view over 240ms. A PDF or image cannot be searched, so there the row is only selected in the grid. `ResultEditor` takes `onSelectRow` and `footer` props for this.
- **Export** (Excel, CSV, Markdown): `GET /jobs/{id}/export?format=xlsx|csv|md` through `api.blob`, then a download named `<file name>.<format>`. It always exports the latest saved revision, so unsaved edits are saved as a new revision first; if that save fails (for example a conflict) nothing is exported.
- The sidebar's "Current job" link is set from this page's `?id=` by `components/WorkspaceShell.tsx` (`lib/currentJob.ts`).

## History, search, parties and settings

- **Parties.** `<PartyPicker value onChange noneLabel? canCreate? />` lists `GET /parties` and adds one inline with `POST /parties {name}`. The upload page uses it and `UploadBox` sends `party_id` in the form. History uses it as the party filter (`canCreate={false}`, "All parties"). `useParties()` is the shared query. If parties cannot be loaded the upload still works, without one.
- **History** (`/workspace/history/`): `GET /jobs` (or `GET /jobs?party_id=`), a ruled table of file (opens `/workspace/job/?id=`), party, date, status, with an "Edited by you" label when the job carries `edited_by_user`, and Preview, Download (the original, `GET /jobs/{id}/file`) and Delete (asks first, `DELETE /jobs/{id}`). While any job is queued or running the list re-checks every 3 s.
- **Search**: the box debounces 300 ms, then one `GET /search?q=`. Hits show job name, party, row and the matched snippet with the word marked, and open the job. The core answers `row: null` when only the job's name matched; such a hit says "Job name" where a row hit says "row N". With a party chosen only that party's hits show. Empty and failed searches say what happened and what to do.
- **Usage** (`components/Usage.tsx`, `lib/usePlan.ts`): `GET /me/plan` answers `{trial_pages_left?, pages_left?, annual_until?, scans_used?, scans_left?, pages_used?, max_pages_per_scan?}`; the Usage block lists the fields that are present (nothing at all for `{}`) in the Account card in Settings and at the foot of the sidebar (hidden in the collapsed rail). One query key (`['plan']`) feeds it and the Plans page; it is refetched when a polled job goes from queued or running to done or failed (`useJobPoll`), after an upload starts, and on window focus.
- **Settings** (`/workspace/settings/`): `GET /me/settings` gives `{keep_history, drive_connected?}`. Turning keep history off opens the warning (kept 7 days, then deleted and not recoverable, switch back on within 7 days to cancel) and sends `PUT /me/settings {keep_history: false}` only after "Turn history off". Turning it on sends the PUT at once. The page also says files are kept 30 days and your file and everything read from it is stored encrypted.
- **Google Drive is Planned and switched off.** It has never run end to end. `driveLive()` in `lib/config.ts` is the one switch: unless the site is built with `NEXT_PUBLIC_DRIVE=1`, Settings shows a "Planned" card with no controls and History has no Drive column, whatever `public-config` says; the landing page and `content/privacy.md` say it is planned (rewrite them when switching it on). With the switch on, `public-config` must also include `"drive": true`, and Settings does the whole OAuth round trip (the core keeps the PKCE verifier and the single-use state; the frontend only carries them):
  1. **Connect** (also "Reconnect Drive" when `GET /me/settings` has `drive_reconnect_needed: true`): `POST /me/drive/connect` answers `{authorize_url}`. The page navigates there with `window.location.assign` only when it is `https://accounts.google.com/...` (parsed, so `accounts.google.com.evil.test` or `http:` are refused); anything else shows "Google Drive could not be connected" and nothing opens.
  2. **Return.** Google redirects to the core's `DRIVE_REDIRECT_URI`, which **must be the Settings page**: `https://<site>/<base path>/workspace/settings/` (for example `https://rdodiya.github.io/LipiParse/workspace/settings/`), and the same URI must be registered on the Google OAuth client. On load Settings reads `?code=&state=`, removes them from the address at once (`history.replaceState`, so a refresh or a copied link never replays the single-use code), sends `POST /me/drive/callback {code, state}` with the bearer token (kept in `sessionStorage`, so it survives the trip to Google in the same tab; a signed-out visitor goes through login and back with the query kept), refetches settings and says "Google Drive is connected." `?error=access_denied` says "Drive connection was cancelled" and sends nothing. An API error (`invalid_state`, `drive_error`, ...) shows the server's message with a "Try again" button that starts the connection over. `code` and `state` are never logged, shown or stored.
  3. **Disconnect**: `POST /me/drive/disconnect {delete_server_copies}` (the core also serves `DELETE /me/drive`, but a body on DELETE is dropped by some proxies, and `api.del` stays body-less). The checkbox "Also delete my files from this service" sends `true` after a confirmation ("cannot be recovered"), otherwise `false`; the answer's `deleted_jobs` is reported and the History list is refetched. Files already in the user's Drive are never touched.
  - Also: a Drive column with `drive_status` (`pending|done|failed`) per job in History, and Retry on a failed one (`POST /jobs/{id}/drive/retry`).
  - The mock core (`npm run mock -- --drive`, or `createMockCore({drive: true})`) simulates it without Google: connect answers a local `authorize_url` (`/mock/drive/authorize?state=`), callback accepts an issued state once (any other: `400 invalid_state`), disconnect and `deleted_jobs` work. A browser will not follow that local URL (by design, see 1), so by hand open `GET <authorize_url>` (it redirects to `/workspace/settings/?code=&state=` on the mock's allowed origin), and the tests stub `window.location.assign`.

## Templates, compare and plans

These three screens are optional. `<RequireScreen name>` (`components/RequireScreen.tsx`) renders a page only when `public-config.screens` lists it; the sidebar links (Templates, Compare ledgers, Plans) follow the same list. Visiting a disabled one shows "This screen is not available on this service" with a link to Upload. The core screens (upload, history, settings) are not gated.

The PRD names no endpoints for these, so the frontend assumed the shapes below. The mock core implements them; the core must match, or these names change here first.

- **Templates** (`/workspace/templates/`): `GET /templates?party_id=` lists the party's templates (without `party_id`, those saved with no party), `POST /templates {name, party_id, mapping}` saves one (`mapping` is column field to header, taken from the job's columns), `DELETE /templates/{id}` (the page asks first). The page also filters by party in the browser. "Save as template" sits under the export buttons on the job page when `templates` is listed. Applying a template to a new job is the service's work; the upload page chooses it (below).
- **Template picker at upload** (`components/TemplatePicker.tsx`, next to the party picker on `/workspace/`): shown only when `screens` lists `templates`. An optional "Template" select, default "None". With no party it lists `GET /templates` (the no-party templates, which fit any job); with a party chosen it lists that party's (`GET /templates?party_id=`) and the no-party ones, marked "(any party)". It resets to None when the party changes. `UploadBox` sends `template_id` in the form only when one is chosen. The core answers `422 template_party_mismatch` when a party's template meets a job of another party (shown with "Choose that template's party, or set Template to None.") and `404` for an unknown one. The mock records `template_id` without applying it and applies the same two checks.
- **Compare** (`/workspace/compare/`): pick two finished jobs from `GET /jobs`, then `POST /compare {job_id_1, job_id_2}` returns `{matched, only_in_1, only_in_2, amount_differs, period_mismatch?}`. Entries are `{date, narration, amount}`; `amount_differs` entries are `{date, narration, amount_1, amount_2}`. Four labelled groups with counts, a ruled table each (amounts right-aligned, Indian grouping), a tick on Matched and a cross on Amount differs, "None in this group" for an empty one, and a bordered warning when `period_mismatch` is true.
- **Plans** (`/workspace/plans/`): prices come only from `public-config.plans`: `{currency?: "INR", packs?: [{id, pages, price}], annual?: {price}}`. With none, the page says "Plans and prices are not available yet." Trial pages left come from `GET /me/plan` as `{trial_pages_left?: number}`. There is no buy button yet (payment is a later step); the page says buying online is not open.
- **Trial claim**: the sign-in page states the trial ("N scans of up to M pages each") only from `public-config.trial` (`{scans, pages}`); without it the site makes no trial claim, and the landing page never does (it is prerendered, with no config).
- **`trial_exhausted`**: the upload box adds a "See plans" link to that error when the plans screen is on (`PlansLink`).

## Security headers (CSP) and hardening

GitHub Pages cannot set response headers, so the Content-Security-Policy is a `<meta http-equiv>` tag in `app/layout.tsx`, built by `lib/csp.ts` (`buildCsp`, unit-tested in `tests/csp.test.ts`). A meta CSP cannot carry `frame-ancestors`, `report-uri` or `sandbox`, so none are used; clickjacking protection needs a host that sets headers.

| Directive | Allows | Why |
| --- | --- | --- |
| `default-src` | `'self'` | everything not listed below |
| `script-src` | `'self'`, `'unsafe-inline'`, `https://accounts.google.com/gsi/client` | Next's inline bootstrap, the light/dark pre-paint script, Google sign-in |
| `style-src` | `'self'`, `'unsafe-inline'`, `https://accounts.google.com/gsi/style` | React `style` attributes, Google's button |
| `font-src` | `'self'` | The fonts `next/font` downloads at build time and serves from the site (Inter, Noto Sans Gujarati, Noto Sans Devanagari; `app/layout.tsx`) |
| `img-src` | `'self'`, `blob:`, `data:`, `https://lh3.googleusercontent.com` | image preview from an object URL; the signed-in user's Google profile photo (that one host only, `lib/csp.ts` `GOOGLE_PHOTO_HOST`) |
| `connect-src` | `'self'`, the API origin, `https://accounts.google.com/gsi/` | `config.json`, the core API, Google sign-in |
| `frame-src` | `blob:`, `https://accounts.google.com/gsi/` | PDF preview iframe, Google's button |
| `object-src`, `base-uri`, `form-action` | `'none'`, `'self'`, `'self'` | no plugins, no `<base>` hijack, no off-site form posts |

- **Known limit: `script-src 'unsafe-inline'`.** A static host cannot issue per-request nonces and Next's export inlines small scripts, so inline scripts are allowed. This weakens the policy against injected inline script. The main defence there is that nothing renders HTML from user data (file names and cells are React text; Markdown is rendered without raw HTML; `e2e/security.spec.ts` pins the script-tag case). Tighten with script hashes if the build ever emits them.
- **API origin.** The meta tag is fixed at build time, so the origin the site may call comes from `NEXT_PUBLIC_API_ORIGIN` (default `http://localhost:8000`, the same as `public/config.json`). To point the site at a real API, change both `public/config.json` `apiBase` and `NEXT_PUBLIC_API_ORIGIN` (in CI, the repository variable `NEXT_PUBLIC_API_ORIGIN`, read by the build step in `pages.yml`). `npm run check:out` fails when they disagree, so a mismatch is caught at build, not by users. Any HTTPS origin is fine; the value is reduced to its origin, and an invalid one fails the build.
- **Dev server.** `next dev` adds `'unsafe-eval'` and `ws://localhost:*` (React debugging and hot reload). The production build never has them, and `check:out` rejects `unsafe-eval`.
- **Google sign-in** is the only third party (the site's own fonts are served from the site): `accounts.google.com`. If Google changes the hosts its button needs, loosen only `accounts.google.com`, nothing else.
- **No secrets.** `config.json` holds only `apiBase`; the Google client id is public and comes from `/public-config`. `check:out` fails on `client_secret`, a private-key header, the private registry host and client company names anywhere in `out/`. There is no `clients/` folder in this repository, so there is no client-value scan.
- **No cookies, no document content in logs.** The bearer token is in `sessionStorage` only (an e2e test asserts no cookies and nothing token-like in `localStorage`); the app never logs file names, cells or results.
- **404.** `app/not-found.tsx` becomes `404.html`; GitHub Pages serves it with status 404 for unknown paths, and `scripts/serve-out.mjs` does the same.
- **Bundle budget.** `check:out` fails when the scripts `index.html` loads exceed 250 KB gzip.

## End-to-end tests

`e2e/` holds the Playwright specs. They run against the built `out/` (the files that get deployed) served by `scripts/serve-out.mjs` under the same base path as the build, and the mock core on :8000, both started by `playwright.config.ts` (ports 3000 and 8000 must be free, or set `PW_PORT` to serve the site on another port; the mock allows CORS only from the site's origin). Specs share one mock core, so they run one at a time and each uses its own file names.

```
env NEXT_PUBLIC_BASE_PATH=/LipiParse npm run build     # same base path as the e2e run (default /LipiParse)
npx playwright install chromium                        # once
npm run e2e
env PW_CHANNEL=msedge npm run e2e                      # no Chromium download: use the installed Edge (or chrome)
```

- `job-flow.spec.ts`: dev login, upload, job done, fix row 7's balance so the check clears, save revision 2, export Excel; history and search; a failed job's message.
- `session.spec.ts`: refresh and deep link on `/workspace/job/?id=`; a signed-out deep link returns to the same job after sign-in; an expired token (401) goes to login and back to the same page; the API down shows "Service unreachable" and Retry recovers; unknown address gives 404.
- `security.spec.ts`: every page carries the CSP; a script-tag file name renders as text; during the job flow the browser contacts only the page, the API origin and Google; the token is not in a cookie or `localStorage`.
- `fixtures.ts` makes every spec fail if the browser reports a CSP violation, blocks Google Fonts (the site no longer calls them; the hosts test in `security.spec.ts` would catch a return), and on a failed test attaches the browser console, failed requests and DOM as `browser-log`.

Local note (Windows): Next 16.5 writes its route-segment files in folders (`__next.workspace/__PAGE__.txt`) on Windows but as `__next.workspace.__PAGE__.txt` on Linux, which is what the browser asks for. The 404 made soft navigation flaky in local runs, so `serve-out.mjs` maps the request to the folder form when the file is missing. A Linux build (CI, Pages) is not affected.

## Deploy

`.github/workflows/pages.yml` runs on every push to `main` that touches `frontend/**`. Job `build`: `npm ci`, `npm test`, `npm run build` (with `NEXT_PUBLIC_BASE_PATH=/<repo name>`), `npm run check:out`, then uploads `frontend/out`. Job `deploy` (needs `build`) publishes it with GitHub Pages. Job `e2e` (needs `build`, runs beside `deploy`) installs Playwright's Chromium, rebuilds the same way and runs `npm run e2e`; on failure it uploads the report. `e2e` is deliberately not a dependency of `deploy`: a flaky browser run must not block a release whose unit tests and `check:out` passed. Make it required by adding `e2e` to `deploy.needs` once it has been stable. Pages must be set to the "GitHub Actions" source once in the repository settings. Before a real deploy, point `public/config.json` at the real API and set the `NEXT_PUBLIC_API_ORIGIN` variable to its origin.
