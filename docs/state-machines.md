# Implicit state machines in LipiParse

Read from the code on 2026-12-26 (branch `feat/file-encryption`). Nothing was run or reproduced.
**Confirmed** = the path was traced in the code. **Suspected** = needs a particular timing or environment.
Line numbers are as of that date.

## Backend (`backend/core`, `backend/modules`)

### 1. Job lifecycle (highest risk)
State: `jobs.status`, `error_code`, `locked`, `created_at`; rows in `results`, `search_index`; the policy hold.
No `started_at`, no retry route.

`queued` → `running` (`store.claim_next_job`, guarded) → `done` | `failed` (`store.finish_job`, **not** guarded).
`running` → `failed` (`store.fail_running_jobs`, at worker start and by retention).

Confirmed:
- A crash between `save_result` and `finish_job` (`worker.py:53-62`) leaves a saved result on a job that recovery marks `failed`. The result cannot be opened and the pages are not charged.
- `finish_job` has no status guard, so it can turn `failed` back into `done`.
- Retention's stuck sweep uses `created_at`, not the start time. A job queued for more than 24 h and then claimed can be failed while it runs.
- A module that is restarting fails the job for good (`worker.py:35`, `pipeline.py:39-42`). No retry; a demo scan is still used.
- A failed `reindex` is logged only (`worker.py:58-61`); the job stays unsearchable.

Suspected: a busy database at `finish_job` ends the worker process.

### 2. Policy reservation (`holds`, `usage`, demo `scans`)
`authorize` creates a hold; `usage` records and releases it.

Confirmed:
- A hold is not linked to a job. `usage` deletes the first matching hold (`policy_plans/service.py:258`), so an expired hold's report can delete another job's live hold.
- `authorize` runs before `create_job` (`jobs.py:119-123`): if the create fails, the hold or demo scan is spent with no job.
- Deleting a queued job does not release its hold; it expires by itself.
- A failed `usage` call after `done` is only logged, so the pages are never charged.
- A 0-page release for a job blocks any later real charge for it.

Suspected: an annual plan expiring mid-job can push the balance negative.

### 3. Drive upload (dormant while Drive is off)
`jobs.drive_status`: none → `pending` → `uploading` → `done` | `failed`.

Confirmed:
- The worker queues uploads even with Drive off (`worker.py:66-69`); with old tokens, jobs would stay `pending`.
- A newer revision exported during `uploading` is not uploaded.
- A partial failure then retry uploads the original twice.
- A worker holding an old token can flag a fresh connection `needs_reconnect`.

### 4. Stored files against rows
Confirmed:
- A crash between file write and row insert leaves orphan encrypted files; nothing sweeps them.
- A crash inside `delete_job` leaves a row with no file.
- Key rotation never re-encrypts old files, so dropping the old key from `FILE_KEY` would make them unreadable.

### 5. DB start-up and migrations
- Confirmed: two `ALTER`s behind one column check (`store.py:216-218`); a crash between them leaves `drive_revision` missing for good.
- Suspected: two processes starting together can both try the `ALTER`.

### 6. Module health (`ok` | `down` | `refused`)
- Suspected: a policy module `refused` at start keeps refusing uploads until `/status` is called or core restarts.

Sound: result revisions, OAuth state, history on/off with retention.

## Frontend (`frontend/`)

### 1. Sign-in session (highest risk)
`ready` + `token` + `sessionStorage lp-token`. Expiry is noticed only by a 401.

Confirmed:
- A 401 during Save unmounts the workspace and **the unsaved edits are lost**, right after the message saying they are kept.
- Sign out has no unsaved-changes guard, and nothing uses `beforeunload`.
- The query cache is not cleared on sign-out, so **the next user in the same tab can see the previous user's lists** for a few minutes.
- `lp-current-job` survives sign-out.

Suspected: a late 401 from an old token signs out a fresh session.

### 2. Result editor
loading / clean / dirty / saving / conflict / load error, held in separate booleans.

Confirmed:
- "Save mine" and "Revert" stay clickable while they work; a double click shows a false conflict.
- "Reload" is not blocked during a save, so dropped edits can end up in the saved revision.
- Revert on a clean sheet creates an empty revision.
- Blanking the only number in a column turns it into a text column.

### 3. Upload and PDF password
Confirmed:
- Drag and drop ignores `busy`, so a second drop starts a second job.
- Cancel works while the request is in flight, and the reply can reopen the prompt or start the job.
- The prompt for one file can show with the error for another.

### 4. Job polling
Confirmed: polling stops on any non-retryable error (`lib/useJobPoll.ts:35`) but the page keeps saying "Reading the document".

### 5. History and search
Confirmed:
- Search hits are filtered by the job list query, so changing party shows "No matches" until it loads, or for good if it fails.
- Deleting a job does not clear cached search results.

### 6. Smaller ones
- Confirmed: find-and-replace's current match jumps to another cell when the filter or a cell changes.
- Confirmed: Compare can show the old pair's result under a new selection.
- Confirmed: a failed download replaces the loaded preview with an error.
- Suspected: find-and-replace undo after a reload can write into the wrong row; Settings can stay disabled after using Back from Google.

Sound: delete modal (no double submit), menu sheet, demo timer, avatar.

## Suggested order

1. Clear the query cache and current job on sign-out.
2. Keep unsaved edits through an expired sign-in, and warn before leaving.
3. Make saving a result and finishing the job one step; guard `finish_job` to `running` only.
4. Block drop, save, revert and reload while busy.
5. Show the polling error with a retry.
