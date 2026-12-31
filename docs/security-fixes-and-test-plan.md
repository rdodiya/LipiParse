# Security fixes after the audit: what changed, why, and how to test it

Source: the security audit of commit `483dd7a` (51 findings). This page covers the fixes made on `feat/file-encryption` after that audit, in the order of the audit's priority list. Finding numbers (#n) are the audit's. Each item says what changed, why, and what to check by hand. The automated tests are named so you can run them first.

Automated checks, from the repo root:

```
cd backend  && .venv/Scripts/python -m pytest -q                      # Linux and macOS: .venv/bin/python
cd frontend && npx vitest run && npx tsc --noEmit
cd frontend && NEXT_PUBLIC_BASE_PATH=/LipiParse NEXT_PUBLIC_API_ORIGIN=https://lipiparse-api.rajdodiya.site npm run build && npm run check:out
```

Last full backend run: 1160 passed, 1 skipped (a Linux-only memory test), 112 deselected by the repo's config. Last frontend run: 309 passed, `tsc` clean.

For the manual checks run the stack as in `backend/core/README.md`, "Run the whole stack locally" (add `policy: http://127.0.0.1:8104` to `modules.yaml` and start `policy_demo` to see usage and limits), and the site with `npm run dev`. To sign in locally use `DEV_LOGIN=1` ("Continue as dev user"), or Google sign-in with a local `public/config.json` that has `googleClientId` and `apiBase: http://localhost:8000`. Do not commit that config: `check:out` rejects an http `apiBase`.

## 1. Upload checks before any extraction (limits and credits)

| | |
|---|---|
| Commits | `222742d`, `752c087`, `8f7e503`, `bde2c72` (PDF), `3a8603c` (storage) |
| Why | A file must be refused before extraction when it breaks size, page, type or credit rules, so it costs no OCR work, no demo scan and no paid page. |
| Order at `POST /jobs` | body size, then type (magic bytes), party, template, password, then stored-jobs/bytes cap, then PDF open (pages), then the policy check (`authorize`), then the job is stored. |

What to test:

1. A file over `limits.maxFileMb` is refused (413). Check that the job list does not grow.
2. A PDF with more than 50 pages: 422 `page_limit`. Check the demo "scans used" count did not move.
3. A `.docx` that is huge when unpacked (more than 500 parts, 64 MB unpacked or 8 MB in one XML part): 422 `too_much_text`.
4. With `policy_demo` (5 pages per scan, 10 scans): upload a 6-page PDF and see the clear message; upload 10 files and see the 11th refused with the "no scans left" message.
5. Refused uploads show a readable message, not a code.

## 2. Credits and usage shown to the user (`f8857e5`, `92a3503`)

| | |
|---|---|
| What | `GET /me/plan` now returns scans used and left, pages used, pages left and max pages per scan. `policy_demo` answers `GET /balance` for this. Settings → Account and the sidebar show a "Usage" block that refreshes after each upload and when a job finishes or fails. |
| Why | Users need to see what they have used. |

What to test:

1. With `policy_demo` running, open Settings → Account: scans used, scans left, pages used, max pages per scan.
2. Upload a file. The scan count goes up at once; the pages count goes up when the job finishes (or stays if it fails).
3. With no policy module, `GET /me/plan` returns `{}` and the Usage block is hidden.
4. The sidebar block is hidden when the sidebar is collapsed.

## 3. CSV and Markdown export (#21, #51, #30) (`f56c3d9`, `19b5ca9`)

| | |
|---|---|
| What | CSV: a cell starting with `= + - @`, a tab, CR or LF, or the full-width forms of those signs, is prefixed so a spreadsheet does not run it as a formula. Text after `;` or a tab inside a cell is guarded too. Every CSV field is quoted. Markdown: `& < >` are encoded and `\ \| [ ] ! `` ` `` are escaped, so document text cannot inject HTML, links or remote images. |
| Why | A scanned document is untrusted text. A cell such as `=HYPERLINK(...)` would run when the CA opens the file, and Markdown could load remote images or links. |

What to test:

1. Make a result row with these cells: `=1+1`, `+cmd`, `@SUM(A1)`, `-5+5`, `＝1+1`, `ok;=1+1`. Export CSV and open it in Excel or LibreOffice. Each must show as text, not as a result.
2. Export Markdown for a cell `<img src=x onerror=1> [link](http://x) ![i](http://x/a.png)`. View it in a Markdown viewer: no image loads, no link is active, the text shows as typed.
3. Normal statements (dates, amounts, narrations in Hindi or Gujarati) look the same as before in xlsx, CSV and Markdown.

## 4. Published site must not point at localhost (#50) (`2458ca1`)

| | |
|---|---|
| What | `npm run check:out` fails when `apiBase` in the built `config.json` is http, localhost, 127.x, `::1` or `0.0.0.0`. Override for local work only: `CHECK_OUT_ALLOW_LOCAL_API=1`. |
| Why | The committed config once sent the published site to plain-HTTP localhost. The build now stops that. |

What to test: set `apiBase` to `http://localhost:8000` in `frontend/public/config.json`, run the build and `npm run check:out`: it must fail. Restore the https value: it must pass. `frontend/scripts/check-out.test.mjs` has the cases.

## 5. A crafted PDF cannot hurt the core (#14) (`222742d`, `bde2c72`)

| | |
|---|---|
| What | The upload opens the PDF in a short-lived child process (20 s timeout; on Linux a 768 MB memory limit; the core's environment, including `FILE_KEY`, is not given to it). pypdf limits stay: 16 MB per decoded stream, 10,000 array items, dictionary pairs or page-tree entries. A timeout, crash or memory kill is a 422 `pdf_too_complex` for that upload only. `deploy/lipiparse-core@.service` gets `OOMPolicy=continue` (`MemoryMax=128M` is unchanged). |
| Why | The core is a small shared process. A PDF made to blow up the parser must fail its own upload, not stop everyone's service. |
| Cost | About half a second extra per PDF upload; PDF uploads wait for each other briefly. |

What to test:

1. Normal, locked (right and wrong password) and truncated PDFs behave as before. `backend/tests/test_pdf_isolation.py` compares the child with the old code on 8 sample files.
2. A PDF whose stream inflates past the limit: 422 `pdf_too_complex`, and `GET /status` still shows the core `ok`.
3. On the Linux VM, upload a PDF close to the file limit and watch `journalctl -u lipiparse-core@<client>`. Not measured yet: if the core is killed, raise `MemoryMax` to `192M`.

## 6. Open redirect after sign-in (#48) (`7f3bb17`)

| | |
|---|---|
| What | `safeNext` in `frontend/lib/auth.tsx` now resolves the `next` path first. Only a path that stays under `/workspace` on the same site is accepted. Dot segments, encoded dot segments, `//host`, backslashes and control characters are refused. |
| Why | `/workspace/..//evil.example` passed the old check and the browser resolved it to another site after sign-in. |

What to test (`frontend/tests/safe-next.test.ts` covers these):

1. Open `/login/?next=/workspace/job?id=1`. After sign-in you land on that job.
2. Open each of these; after sign-in you must land on `/workspace/`, never on another site:
   - `/login/?next=/workspace/..//example.com`
   - `/login/?next=/workspace/%2e%2e//example.com`
   - `/login/?next=//example.com/workspace`
   - `/login/?next=/workspace/..%5Cexample.com`

## 7. Stored files and jobs per user (#8) (`3a8603c`)

| | |
|---|---|
| What | An upload is refused with 429 `storage_limit` when the user's stored jobs or stored upload bytes would go over a cap. Failed jobs count, so a loop of bad uploads cannot fill the disk. Settings: `MAX_STORED_JOBS_PER_USER` (default 1000) and `MAX_STORED_MB_PER_USER` (default 1000). The check is per user and tenant, and runs before the PDF is parsed and before any demo scan or policy hold is taken. |
| Why | Failed jobs kept their file and gave their hold back, so nothing limited stored data. |
| Known limits | Jobs stored before this release count as 0 bytes (the job-count cap covers them). Two parallel uploads can each pass the check, so the cap can be exceeded by one file. Failed jobs keep their original on purpose: History offers a Download for them. |

What to test:

1. Start the core with `MAX_STORED_JOBS_PER_USER=3`. Upload 3 files, then a 4th: 429 `storage_limit` with a message to delete files in History. Delete one job: the next upload works.
2. Same with `MAX_STORED_MB_PER_USER=1` and a 2 MB file.
3. A second user (another Google account or tenant) is not affected by the first user's cap.
4. A refused upload does not change "scans used" in Settings.

## 8. Footer credit (`2fffbff`, `feea6db`, `3ecd5f0`)

"Built by rdodiya", with LinkedIn and Email links, on every page including the workspace. The links are underlined, in the accent colour, and open in a new tab. Check it in light and dark mode and on a phone width. `frontend/tests/footer.test.tsx` covers the links.

## Not fixed yet (from the audit)

- **Client IP behind Cloudflare.** `deploy/Caddyfile` has no `trusted_proxies`. If Cloudflare proxies the API, all users share one per-IP limit.
- **#45** the Caddy log keeps document names from the `Content-Disposition` header.
- **#2** `PATCH /jobs/{id}/result` takes up to 10 MB from a signed-in user and parses it whole.
- **#9** every save stores the whole table again as a new revision and none is pruned. The API can return revision k (`GET /jobs/{id}/result?revision=k`); the page does not offer it.
- Upload slot starvation (two slow uploads can block all others), no concurrency limit in the OCR and export modules (#22, #20), and the quadratic-time items (#10, #11, #12).

The full list, with status for every finding, is in the audit report's "Fix status (2026-12-31)" section.
