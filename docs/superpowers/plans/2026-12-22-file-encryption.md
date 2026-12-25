# Stored File Encryption Implementation Plan

> **Status (25 Dec 2026, checked against git log; task level only):** All 5 tasks Done. Commits: `26864e5`, `7114b4d`, `c394448`, `03c8a60`, `ab99efa` (Task 3), `a345758`, `77b25ff` (Task 4), `008529a`, `175b27b`, `8fb7f70`, `abe8941` (Task 5); design and plan `89a48ff`; merged via `741dc12`.
> - **Later change:** `core.db` itself is now encrypted and re-keyed on install (`6d6c22e`, `77d31a8`); see the encrypted-database plan.
> - **Not verified:** step checkboxes stay unticked. Red-run steps leave no trace in git, and the commit-to-step mapping was not checked line by line. Manual server steps (installer on a real VM) were not run in this review.

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Every file the core stores on the server is encrypted, and existing files are converted on upgrade.

**Architecture:** All file access already goes through `core/storage.py`, so encryption lives there: gzip, then AES-256-GCM. The key comes from `FILE_KEY` in `core.env`. A one-off command converts old files; the installer runs it before starting the new version.

**Tech Stack:** Python 3.12, FastAPI, `cryptography` 51.0.1 (already pinned), pytest, bash.

**Spec:** `docs/superpowers/specs/2026-12-22-file-encryption-design.md`

## Global Constraints

- AES-256-GCM. Compress, then encrypt. On disk: `b"LPE1"` + 12 random bytes of nonce + ciphertext and tag.
- The storage key (`<client_id>/<job_id>[.unlocked]`, UTF-8) is the authenticated associated data.
- `FILE_KEY`: urlsafe base64 of 32 bytes; comma separated for rotation, first encrypts, any decrypts.
- `FILE_KEY` is never defaulted, logged, or quoted in an error message.
- Core and worker refuse to start without a valid key. Retention only deletes and needs none.
- No plaintext reading fallback.
- No new dependencies. One key per deployment.
- Run Python tests from `backend/`. The full suite takes several minutes: run it in the background.

## Review Focus

1. Conversion run as root leaves files the service user cannot read: it must run as `lipiparse-<client>` (Task 4).
2. An unreadable file during a Drive save must fail that save, not crash-loop the worker (Task 3).
3. A valid but wrong key (old key dropped too early) gives a clear `file_unreadable` error, not a 404 or a stack trace (Task 3).
4. Conversion interrupted halfway, then rerun, loses nothing (Task 2).
5. Conversion pointed at the wrong `DATA_DIR` must not report success (Task 2).

---

### Task 1: Encrypted storage and the required key

**Status: Done** (commit `26864e5`).

**Files:**
- Modify: `backend/core/storage.py`, `backend/core/store.py` (`Store.__init__`), `backend/core/config.py`, `backend/core/app.py`, `backend/core/worker.py` (`main`), `clients/example-client/core.env.example`, `clients/second-example/core.env.example`
- Create: `backend/tests/keys.py`, `backend/tests/test_file_encryption.py`
- Modify tests: every `Config(...)` given to `create_app` and every `Store(...)` that writes or reads files in `backend/tests/`; `test_history_search.py` (storage section, old-database test); `test_locked_pdf.py` (`stored_files`, `.gz` suffix checks); `test_two_clients.py` (`FILLED`)

**Interfaces (produces):**
- `storage.parse_keys(file_key: str) -> list[AESGCM]`: `ValueError` if empty or any part is not 32 bytes; the message names `FILE_KEY` only.
- `storage.StorageError(Exception)`: a stored file cannot be decrypted, or no key was given.
- `storage.LocalStorage(root, file_key: str = "")`: same `put/get/delete/list`; files are `<key>.enc`.
- `store.Store(db_path, files_dir, storage=None, file_key: str = "")`.
- `config.Config.file_key: str` (`repr=False`), read as `env.get("FILE_KEY", "").strip()`.
- `config.file_key_problem(config) -> str | None`.
- `tests.keys.FILE_KEY`, `tests.keys.OTHER_KEY`: two fixed test keys.

- [ ] **Step 1: Write the failing tests** in `test_file_encryption.py`:

```python
def test_stored_file_holds_no_readable_content(tmp_path):
    s = LocalStorage(tmp_path, FILE_KEY)
    data = b"Opening balance 1,24,500.00 " * 50
    s.put("t/job1", data)
    raw = (tmp_path / "t" / "job1.enc").read_bytes()
    assert raw[:4] == b"LPE1" and b"Opening" not in raw and s.get("t/job1") == data

def test_tampered_moved_or_wrong_key_fails(tmp_path):
    s = LocalStorage(tmp_path, FILE_KEY); s.put("t/job1", b"x" * 100)
    path = tmp_path / "t" / "job1.enc"
    good = path.read_bytes()
    (tmp_path / "t" / "job2.enc").write_bytes(good)            # moved to another job
    with pytest.raises(StorageError): s.get("t/job2")
    with pytest.raises(StorageError): LocalStorage(tmp_path, OTHER_KEY).get("t/job1")
    path.write_bytes(good[:-1] + bytes([good[-1] ^ 1]))       # tampered
    with pytest.raises(StorageError): s.get("t/job1")

def test_rotation_reads_old_and_writes_new(tmp_path):
    LocalStorage(tmp_path, OTHER_KEY).put("t/old", b"old")
    both = LocalStorage(tmp_path, f"{FILE_KEY},{OTHER_KEY}")
    assert both.get("t/old") == b"old"
    both.put("t/new", b"new")
    assert LocalStorage(tmp_path, FILE_KEY).get("t/new") == b"new"

def test_old_plaintext_files_are_not_served(tmp_path):
    (tmp_path / "t").mkdir(parents=True)
    (tmp_path / "t" / "job1.gz").write_bytes(gzip.compress(b"plain"))
    with pytest.raises(FileNotFoundError): LocalStorage(tmp_path, FILE_KEY).get("t/job1")
    LocalStorage(tmp_path, FILE_KEY).delete("t/job1")          # retention can still remove it
    assert not (tmp_path / "t" / "job1.gz").exists()

@pytest.mark.parametrize("key", ["", "short", FILE_KEY + ",bad"])
def test_core_refuses_to_start_without_a_valid_key(tmp_path, key):
    with pytest.raises(ValueError, match="FILE_KEY") as e:
        create_app(Config(data_dir=str(tmp_path), modules_file=str(tmp_path / "none.yaml"), file_key=key))
    assert not key or key not in str(e.value)
```

- [ ] **Step 2:** `python -m pytest tests/test_file_encryption.py -q`. Expected: FAIL at import (`StorageError`).

- [ ] **Step 3: Implement.** `put` writes to a temp file in the same folder and `os.replace`s it. `get` reads only `.enc`, tries each key, raises `StorageError` naming the storage key only. `delete` removes `.enc`, `.gz` and the raw name. `list` strips `.enc` and `.gz`. `create_app` and `worker.main` raise `ValueError(file_key_problem(config))`; pass `file_key=config.file_key` to `Store` in both. Add a commented `# FILE_KEY=REPLACE_ME` block with the generate command to both example env files:
  `python -c "import base64,os;print(base64.urlsafe_b64encode(os.urandom(32)).decode())"`

- [ ] **Step 4: Update existing tests** as listed under Files. The old-database test in `test_history_search.py` drops its `read_file` assertion on the raw file (Task 2 covers conversion); its delete assertion stays.

- [ ] **Step 5:** `python -m pytest -q` (background). Expected: all pass.

- [ ] **Step 6: Commit** `feat(core): encrypt stored files with FILE_KEY`

### Task 2: Conversion command

**Status: Done** (commit `7114b4d`).

**Files:**
- Create: `backend/core/encrypt_files.py`
- Test: `backend/tests/test_file_encryption.py`

**Interfaces:**
- Consumes: `LocalStorage`, `load_config`, `file_key_problem` from Task 1.
- Produces: `encrypt_files(root: Path, file_key: str) -> int` (number converted); `python -m core.encrypt_files`, reading `CORE_ENV` and `DATA_DIR`, printing the folder and count. Exit code 1 if the key is invalid or `<DATA_DIR>/files` does not exist.

- [ ] **Step 1: Write the failing tests:**

```python
def test_converts_gzip_and_raw_files_and_can_be_rerun(tmp_path):
    (tmp_path / "t").mkdir(parents=True)
    (tmp_path / "t" / "a.gz").write_bytes(gzip.compress(b"A"))
    (tmp_path / "t" / "a.unlocked.gz").write_bytes(gzip.compress(b"U"))
    (tmp_path / "t" / "b").write_bytes(b"B")
    assert encrypt_files(tmp_path, FILE_KEY) == 3
    s = LocalStorage(tmp_path, FILE_KEY)
    assert [s.get(k) for k in ("t/a", "t/a.unlocked", "t/b")] == [b"A", b"U", b"B"]
    assert sorted(p.name for p in (tmp_path / "t").iterdir()) == ["a.enc", "a.unlocked.enc", "b.enc"]
    assert encrypt_files(tmp_path, FILE_KEY) == 0

def test_rerun_after_interruption_keeps_the_encrypted_copy(tmp_path):
    LocalStorage(tmp_path, FILE_KEY).put("t/a", b"A")
    (tmp_path / "t" / "a.gz").write_bytes(gzip.compress(b"A"))   # source not yet removed
    encrypt_files(tmp_path, FILE_KEY)
    assert LocalStorage(tmp_path, FILE_KEY).get("t/a") == b"A" and not (tmp_path / "t" / "a.gz").exists()

def test_command_fails_when_the_data_folder_is_missing(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_DIR", str(tmp_path / "nope")); monkeypatch.setenv("FILE_KEY", FILE_KEY)
    with pytest.raises(SystemExit) as e: main()
    assert e.value.code
```

- [ ] **Step 2:** run them. Expected: FAIL (module missing).

- [ ] **Step 3: Implement.** Handle `.gz` files before raw ones, so a raw file next to its `.gz` is just removed. For each source: `put`, `get` and compare, then unlink. If `.enc` already exists, only unlink the source, and only after `get` succeeds. Skip `.enc` and temp files.

- [ ] **Step 4:** run. Expected: PASS.

- [ ] **Step 5: Commit** `feat(core): convert existing files to encrypted storage`

### Task 3: Unreadable files fail cleanly

**Status: Done** (commits `c394448`, `03c8a60`, `ab99efa`; the "never drop a source that differs" rule was added in `c394448`).

**Files:**
- Modify: `backend/core/jobs.py` (`get_file`), `backend/core/drive_worker.py` (`upload`)
- Test: `backend/tests/test_file_encryption.py`, `backend/tests/test_drive.py`

**Interfaces:** Consumes `StorageError`. The worker's `process` already marks a job failed on any exception; do not change it.

- [ ] **Step 1: Write the failing tests.**
  - `test_download_of_an_unreadable_file`: create a job, overwrite its `.enc` with `b"LPE1junk"`, `GET /jobs/{id}/file` returns 500 with body `{"code": "file_unreadable", "retryable": false, ...}`.
  - `test_unreadable_original_fails_the_drive_save` in `test_drive.py`, using that file's fixtures: same corruption, then one `drive_worker.run_once`: it returns without raising and the job's `drive_status` is `"failed"`.
- [ ] **Step 2:** run. Expected: FAIL (`StorageError` propagates).
- [ ] **Step 3: Implement.** `get_file`: catch `StorageError`, log the job id, raise `ApiError(500, "file_unreadable", "This file cannot be read. Contact support.")`. `upload`: `finish(store, job, "failed", "original unreadable")`.
- [ ] **Step 4:** run both test files. Expected: PASS.
- [ ] **Step 5: Commit** `fix(core): report unreadable stored files`

### Task 4: Installer and operator docs

**Status: Done** (commits `a345758`, `77b25ff`). **Changed:** the installer also re-keys `core.db` on install (`77d31a8`, from the encrypted-database plan). Install on a real server not run.

**Files:**
- Modify: `deploy/install_client.sh`, `deploy/RUNBOOK.md`, `backend/core/README.md`, `clients/example-client/README.md`
- Test: `backend/tests/test_two_clients.py`

- [ ] **Step 1: Write the failing tests:** add `({"FILE_KEY": "REPLACE_ME"}, "FILE_KEY")` and `({"FILE_KEY": "tooshort"}, "FILE_KEY")` to the bad-bundle parametrize; in the dry-run test assert `"core.encrypt_files"` appears in the output, before the `systemctl restart "lipiparse-core@` line, and the line holding it names user `lipiparse-acme`. Assert the bad value `tooshort` is not echoed.
- [ ] **Step 2:** `python -m pytest tests/test_two_clients.py -q`. Expected: FAIL.
- [ ] **Step 3: Implement** in the installer: `need FILE_KEY`, then match `^[A-Za-z0-9_-]{43}=(,[A-Za-z0-9_-]{43}=)*$` with an error that does not print the value. Before enabling services, a step that stops this client's core and worker if running, then runs `runuser -u "$user" -- env CORE_ENV="$cfg/core.env" DATA_DIR="$VAR/$client" sh -c "cd $PREFIX/backend && $PREFIX/venv/bin/python -m core.encrypt_files"`, creating `$VAR/$client/files` first. A failure stops the install.
- [ ] **Step 4: Docs.** `FILE_KEY` row and local-run line in `core/README.md`; replace "gzip at rest" and the "no encryption at rest" sentence; variable row in the client README. RUNBOOK: generate the key; keep a copy apart from file backups (lost key means lost files); rotation; and that code is shared, so every client on the VM needs `FILE_KEY` and its installer run again.
- [ ] **Step 5:** run `test_two_clients.py`. Expected: PASS (bash checks skip without bash).
- [ ] **Step 6: Commit** `feat(deploy): require FILE_KEY and convert files on install`

### Task 5: Website wording

**Status: Done** (commits `008529a`, `175b27b`, `8fb7f70`, `abe8941`).

**Files:**
- Modify: `frontend/content/privacy.md`, `frontend/app/page.tsx` (files section and card), `frontend/app/layout.tsx` (footer), `frontend/app/[...slug]/page.tsx` (card footer), `frontend/app/workspace/settings/page.tsx`
- Test: `frontend/tests/landing.test.tsx`, `history.test.tsx`, `seo.test.tsx`

- [ ] **Step 1:** change the three `not encrypted at rest` assertions to expect `Uploaded files are encrypted at rest` and `not yet`.
- [ ] **Step 2:** `npm test` in `frontend/`. Expected: those three FAIL.
- [ ] **Step 3: Copy.** Full form (privacy page, landing text, settings): "Uploaded files are encrypted at rest. Extracted text, file names and search data are not yet encrypted." Short form (footer, card footer): "Files are kept for 30 days. Uploaded files are encrypted at rest; extracted data is not yet." Landing card: title "Files encrypted", text "Extracted data is not yet. Google Drive tokens are." Update the privacy `description` front matter to match.
- [ ] **Step 4:** `npm test`, `npm run build`, `npm run check:out`. Expected: all pass.
- [ ] **Step 5: Commit** `docs(frontend): say uploaded files are encrypted`
