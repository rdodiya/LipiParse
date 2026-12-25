# Encrypted Database (SQLCipher) Implementation Plan

> **Status (25 Dec 2026, verified against git and the code): Complete.** All 4 tasks Done (commits `6d6c22e` to `77d31a8`, with fixes `8625f52`, `c7a2a81`, `5925ca4`).
> - **Pending / not verified:** Task 2 Step 5 (manual: start the core on the existing plain `backend/data/core.db` and confirm the "not encrypted" stop) and Task 4 Step 5 (`install_client.sh --dry-run` on the test bundle) were not run in this review. The user should delete `backend/data` themselves. Full `pytest -q` was not re-run in this review.
> - **Changed from the plan:** the key probe is read-only and a locked database is no longer reported as a wrong key (`8625f52`); test-suite fixes and the runbook update are in `5925ca4`.

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** `core.db` and its WAL file are encrypted with a key derived from `FILE_KEY`; every feature, the API and the frontend behave as before.

**Architecture:** `Store` is already the only code that opens `core.db`. One module-level `connect()` in `core/store.py` opens a `sqlcipher3` connection and gives the raw key first; `Store._db()` uses it, so schema and queries stay as they are. `Store.__init__` refuses an unencrypted database or a key that does not open it, before it writes anything. Retention now passes the key. A small command re-keys the database to the first `FILE_KEY` key, and the installer runs it with the services stopped.

**Tech Stack:** Python 3.12, `sqlcipher3==0.7.0` (SQLCipher 4.22.0 community, SQLite 3.55.0, OpenSSL 3.5 linked in; wheels for cp312 `win_amd64`, `manylinux_2_28_x86_64` and `manylinux_2_28_aarch64`), stdlib `hmac`, pytest, bash.

**Spec:** `docs/superpowers/specs/2026-12-25-encrypted-database-design.md`

## Global Constraints

- `FILE_KEY` is never defaulted, logged or quoted in an error message. Neither is the derived database key.
- One new dependency only: `sqlcipher3`, pinned `sqlcipher3==0.7.0` in `backend/requirements.txt`.
- No conversion: an unencrypted `core.db` stops the app, worker and retention with a message; nothing converts it.
- Wrong or missing key: stop with a clear message, never create a new empty database over an existing one, never change the file.
- First key in `FILE_KEY` encrypts, any listed key opens.
- `temp_store = MEMORY` on every connection.
- The schema and queries do not change. The policy modules' own databases (`policy_demo`, `policy_plans`) do not change.
- No change to the API, the frontend or wording shown to users.
- SQLCipher's (and the linked OpenSSL's) copyright notice ships with the product.
- Leave the uncommitted changes in `modules/ocr_liteparse`, `modules/doc_table`, `modules/export_xlsx` and `frontend/` alone.
- Commit messages never mention Claude, Anthropic or AI and carry no `Co-Authored-By` trailer.
- Run Python tests from `backend/` with `.venv`. The full suite takes several minutes: run it in the background.

### Verified `sqlcipher3` facts (probed in a throwaway venv, do not re-derive)

- Raw key: `PRAGMA key = "x'<64 hex chars>'"`. PRAGMA cannot bind parameters, so the hex is formatted in; validate it against `^[0-9a-f]{64}$` first. A raw key skips PBKDF2 (measured: about 2 ms more per connection than plain sqlite3; a passphrase costs about 150 ms).
- Exceptions are `sqlcipher3.IntegrityError`, `sqlcipher3.OperationalError`, `sqlcipher3.DatabaseError` (also under `sqlcipher3.dbapi2`). They are **not** subclasses of the `sqlite3` ones.
- `sqlcipher3.Row` works like `sqlite3.Row` (`r["col"]`, `r[0]`, `r.keys()`, `dict(r)`), but it is a different type, its `repr` shows no values, and it never equals a tuple.
- A wrong key, no key, or a plain SQLite file all fail at the first read with `sqlcipher3.DatabaseError: file is not a database`. Nothing is written, and the plain file stays byte-identical. A plain file starts with `b"SQLite format 3\x00"`. An encrypted file starts with a random salt.
- A missing or 0-byte file opens as a new database.
- A wrong key logs `ERROR CORE ... hmac check failed` to stderr. `PRAGMA cipher_log_level = NONE`, run before the key, silences it.
- WAL, FTS5 with the `unicode61 ... categories 'L* N* Co M*'` tokenizer, FTS5 `secure-delete`, `RETURNING` and `PRAGMA rekey = "x'<hex>'"` all work, and WAL mode survives a rekey.

### The interface the next plan uses (customer details and images)

- New tables go into `store.SCHEMA` (`CREATE TABLE IF NOT EXISTS ...`). All reads and writes go through `Store` methods that use `self._db()` (autocommit) or `self._tx()` (`BEGIN IMMEDIATE`). Both yield a keyed `sqlcipher3` connection with `row_factory = sqlcipher3.Row`.
- Catch `sqlcipher3.IntegrityError` / `sqlcipher3.OperationalError`, never `sqlite3.*`.
- Tests inspect the database with `with store._db() as db:`. To build a database before any `Store` exists, use `closing(connect(path, db_keys(FILE_KEY)[0]))`.
- Never `import sqlite3` in `backend/core/`. A test enforces it (Task 1).

## Review Focus

1. **Rotated key list:** `core.db` was written under the second listed key (rotation started, re-key not yet run). The app must still open it. (Task 2: `test_any_listed_key_opens`)
2. **Retention timer on a box whose `core.env` lacks `FILE_KEY`:** a one-line message and a non-zero exit. No traceback, and no `core.db` created. (Task 3: `test_cli_without_a_key_stops_cleanly`)
3. **Installer re-run on a fresh client or an up-to-date database:** the re-key step must be a no-op that exits 0 and does not create `core.db`, or every first install breaks. (Task 4: `test_rekey_without_a_database_creates_nothing`)
4. **Inspection tests made blind by the driver swap:** `repr(rows)` and `rows == [tuples]` silently stop checking anything with `sqlcipher3.Row`. Convert them with `tuple(r)`. (Task 1, Step 4: `test_drive.py` lines 173 and 390)
5. **A code path that opens `core.db` without the key** (a later `sqlite3.connect` in core): the guard test fails on any `import sqlite3` under `backend/core/`. (Task 1: `test_core_never_imports_sqlite3`)

---

### Task 1: Store opens `core.db` with SQLCipher

**Status: Done** (commit `6d6c22e`; `tests/test_db_encryption.py` and `backend/THIRD_PARTY_NOTICES.md` exist).

**Files:**
- Modify: `backend/requirements.txt` (add `sqlcipher3==0.7.0`), `backend/core/storage.py` (`raw_keys`), `backend/core/store.py` (imports, `db_keys`, `connect`, `Store.__init__`, `_db`, type hints, the `except` clauses at lines 162 and 317), `backend/core/routes_results.py:8,92`
- Create: `backend/THIRD_PARTY_NOTICES.md`, `backend/tests/test_db_encryption.py`
- Modify tests: `tests/test_retention.py`, `tests/test_history_search.py`, `tests/test_drive.py`, `tests/test_revisions.py`, `tests/test_templates.py`, `tests/test_locked_pdf.py`, `tests/test_pipeline.py`
- Docs: `backend/core/README.md` (`store.py` row, `DATA_DIR` and `FILE_KEY` rows, test command at line 548), `backend/README.md:3`

**Interfaces:**
- Produces:
  - `storage.raw_keys(file_key: str) -> list[bytes]`: the decoded 32-byte keys. It raises the same `ValueError` as today, and `parse_keys` becomes `[AESGCM(r) for r in raw_keys(file_key)]`.
  - `store.db_keys(file_key: str) -> list[str]`: for each raw key, `hmac.new(raw, b"lipiparse core.db", "sha256").hexdigest()` (64 lowercase hex characters), in `FILE_KEY` order. `ValueError` from `raw_keys` when the key is empty or malformed.
  - `store.connect(db_path: str, key: str) -> sqlcipher3.Connection`: `sqlcipher3.connect(db_path, timeout=10, isolation_level=None)`, then in this order: `PRAGMA cipher_log_level = NONE`, `PRAGMA key = "x'<key>'"` (`ValueError` unless the key matches `^[0-9a-f]{64}$`), `PRAGMA temp_store = MEMORY`, `PRAGMA secure_delete = ON`, then `row_factory = sqlcipher3.Row`. The caller closes it.
  - `Store(db_path, files_dir, storage=None, file_key="")`: same signature. It sets `self._db_key = db_keys(file_key)[0]`, so an empty key now raises `ValueError`. `_db()` yields `closing(connect(self.db_path, self._db_key))`.

- [ ] **Step 0: Baseline timings.** Before any change: `python -m pytest tests/test_revisions.py tests/test_history_search.py tests/test_pipeline.py --durations=15 -q`. Keep the output: Step 6 compares against it.

- [x] **Step 1: Write the failing tests** in `tests/test_db_encryption.py`:

```python
NEEDLES = ("SECRET-NAME.pdf", "SECRET-PARTY", "SECRET-CELL")

def test_database_and_wal_hold_no_readable_values(tmp_path):
    store = Store(str(tmp_path / "core.db"), str(tmp_path / "files"), file_key=FILE_KEY)
    with store._db():  # held open, so core.db-wal still exists while we scan
        party = store.add_party("t", "SECRET-PARTY")
        job = store.create_job("t", "u", "SECRET-NAME.pdf", b"x", party_id=party["id"])
        store.save_result("t", job.id, JobResult([{"field": "a", "header": "A"}], [{"a": "SECRET-CELL"}], []),
                          search_rows=[(0, "SECRET-CELL")])
        raw = b"".join(p.read_bytes() for p in tmp_path.glob("core.db*"))
        assert (tmp_path / "core.db-wal").exists()
    assert not any(n.encode() in raw for n in NEEDLES)
    plain = sqlite3.connect(tmp_path / "core.db")
    with pytest.raises(sqlite3.DatabaseError):
        plain.execute("SELECT count(*) FROM sqlite_master")
    plain.close()
    assert store.search("t", "u", fts_query("SECRET"), 10, 0)  # search still works

def test_temp_data_stays_in_memory(tmp_path):
    with Store(str(tmp_path / "core.db"), str(tmp_path / "files"), file_key=FILE_KEY)._db() as db:
        assert db.execute("PRAGMA temp_store").fetchone()[0] == 2

def test_database_key_is_derived_not_the_file_key():
    (key,) = db_keys(FILE_KEY)
    assert len(key) == 64 and key != base64.urlsafe_b64decode(FILE_KEY).hex()
    assert db_keys(f"{FILE_KEY},{OTHER_KEY}") == [key, db_keys(OTHER_KEY)[0]]

def test_core_never_imports_sqlite3():
    core = Path(__file__).resolve().parent.parent / "core"
    assert [p.name for p in core.glob("*.py") if re.search(r"^\s*(import|from)\s+sqlite3\b", p.read_text("utf-8"), re.M)] == []
```

- [ ] **Step 2:** `pip install -r requirements-dev.txt` in `.venv` (after adding the pin), then `python -m pytest tests/test_db_encryption.py -q`. Expected: FAIL (`db_keys` not importable).

- [x] **Step 3: Implement** the Interfaces above. In `store.py`, `import sqlcipher3` replaces `import sqlite3`. The two `except sqlite3.X` clauses become `sqlcipher3.X`, and the `sqlite3.Row` hints (`Job.of`, `_template`, `take_drive_state`) become `sqlcipher3.Row`. `PRAGMA secure_delete` moves from `_db` into `connect`. In `routes_results.py`, catch `sqlcipher3.IntegrityError`. Write `backend/THIRD_PARTY_NOTICES.md` with two sections: SQLCipher (copy the licence text verbatim from upstream `LICENSE.md` at https://github.com/sqlcipher/sqlcipher, Zetetic LLC, BSD-style) and OpenSSL 3 (Apache License 2.0, linked into the `sqlcipher3` wheel). Note that the `sqlcipher3` wheel itself is zlib-licensed. Update the docs listed under Files: `DATA_DIR` becomes "`core.db` (SQLCipher: encrypted SQLite, WAL)", and in the `FILE_KEY` row "Lost key = lost files" becomes "lost database and files". Add a sentence that the `sqlite3` command-line tool cannot read `core.db`.

- [x] **Step 4: Update existing tests.** Every `sqlite3.connect(store.db_path)` / `sqlite3.connect(tmp_path / "data" / "core.db")` becomes `store._db()`. It is autocommit, so drop the extra `db.row_factory = sqlite3.Row` lines. `pytest.raises(sqlite3.IntegrityError)` (test_pipeline:182) and `pytest.raises(sqlite3.OperationalError)` (test_retention:114) become `sqlcipher3.*`. In `test_drive.py:173`, use `repr([tuple(r) for r in ...])`. In `test_drive.py:390`, use `[tuple(r) for r in ...]`. The old-schema setups (test_history_search:136, test_locked_pdf:287) open the new file with `closing(connect(str(db_path), db_keys(FILE_KEY)[0]))` and keep their assertions. `test_templates.py:283` uses `store._db()` on the first `Store`. Leave the `sqlite3` uses in `modules/policy_*` alone.

- [ ] **Step 5:** `python -m pytest -q` (background). Expected: all pass. The existing search tests (`test_history_search.py`, `test_revisions.py`) passing unchanged is the "same search results" check.

- [ ] **Step 6: Timings.** Re-run the Step 0 command and compare. Put the before and after for the slowest five tests in the commit body. If any rises more than 25%, stop and report before going on.

- [x] **Step 7: Commit**

```bash
git add backend/requirements.txt backend/core/storage.py backend/core/store.py backend/core/routes_results.py backend/THIRD_PARTY_NOTICES.md backend/core/README.md backend/README.md backend/tests
git commit -m "feat(core): encrypt core.db with SQLCipher under a key derived from FILE_KEY"
```

### Task 2: Refuse an unencrypted database or a key that does not open it

**Status: Done.** Commits `ce8aed1`, then `8625f52`. **Changed:** the key probe is read-only, and a locked database is not reported as a wrong key (`8625f52`). Step 5 is a manual check and was not run.

**Files:**
- Modify: `backend/core/store.py` (`DatabaseKeyError`, `open_key`, `Store.__init__`)
- Test: `backend/tests/test_db_encryption.py`
- Docs: `backend/core/README.md`: a short "Encrypted database" paragraph covering the key (derived from `FILE_KEY`, raw), the two refusals, and the development reset ("delete the data folder once and start again")

**Interfaces:**
- Consumes: `connect`, `db_keys` (Task 1).
- Produces:
  - `store.DatabaseKeyError(ValueError)`. Its messages name the path and `FILE_KEY`, never a key.
  - `store.open_key(db_path: str, keys: list[str]) -> str`: the first key in `keys` that opens the database. A missing or 0-byte file returns `keys[0]` without creating anything. If the first 16 bytes are `b"SQLite format 3\x00"`, it raises `DatabaseKeyError(f"{db_path} is not encrypted. This release keeps core.db encrypted with FILE_KEY and does not convert an unencrypted one: on a development machine, delete the data folder and start again")`. Each key is tried with `SELECT count(*) FROM sqlite_master` on a closed-after connection, moving on after `sqlcipher3.DatabaseError`. If none opens, it raises `DatabaseKeyError(f"FILE_KEY does not open {db_path}: wrong or replaced key, or the file is damaged")`.
  - `Store.__init__` sets `self._db_key = open_key(db_path, db_keys(file_key))` **before** `PRAGMA journal_mode=WAL` and the schema. `create_app` and `worker.main` need no change: the `ValueError` subclass propagates like their existing key checks.

- [ ] **Step 1: Write the failing tests:**

```python
def snapshot(d): return {p.name: p.read_bytes() for p in d.iterdir() if p.is_file()}

def test_wrong_key_stops_the_app_and_leaves_the_file(tmp_path):
    data = tmp_path / "data"
    Store(str(data / "core.db"), str(data / "files"), file_key=FILE_KEY)
    before = snapshot(data)
    with pytest.raises(ValueError, match="wrong or replaced key") as e:
        create_app(Config(file_key=OTHER_KEY, data_dir=str(data), modules_file=str(tmp_path / "none.yaml")))
    assert snapshot(data) == before
    assert not any(k in str(e.value) for k in (FILE_KEY, OTHER_KEY, *db_keys(f"{FILE_KEY},{OTHER_KEY}")))

def test_unencrypted_database_is_refused_unchanged(tmp_path):
    path = tmp_path / "core.db"
    with closing(sqlite3.connect(path)) as db:
        db.execute("CREATE TABLE jobs (id TEXT)"); db.commit()
    before = path.read_bytes()
    with pytest.raises(DatabaseKeyError, match="not encrypted"):
        Store(str(path), str(tmp_path / "files"), file_key=FILE_KEY)
    assert path.read_bytes() == before and sorted(p.name for p in tmp_path.iterdir()) == ["core.db"]

def test_any_listed_key_opens(tmp_path):
    db, files = str(tmp_path / "core.db"), str(tmp_path / "files")
    job = Store(db, files, file_key=OTHER_KEY).create_job("t", "u", "a.pdf", b"x")  # files also need OTHER_KEY to stay readable
    assert Store(db, files, file_key=f"{FILE_KEY},{OTHER_KEY}").get_job("t", job.id)
```

- [ ] **Step 2:** `python -m pytest tests/test_db_encryption.py -q`. Expected: the three new tests FAIL (each raises a raw `sqlcipher3.DatabaseError` from the schema step, not `DatabaseKeyError`).

- [x] **Step 3: Implement** the Interfaces above and the README paragraph.

- [ ] **Step 4:** `python -m pytest tests/test_db_encryption.py tests/test_file_encryption.py tests/test_history_search.py -q`. Expected: PASS.

- [ ] **Step 5: Manual check.** `backend/data/core.db` on this machine is still plain. Start the core once (`uvicorn --factory core.app:create_app`) and confirm it stops with the "not encrypted" message. Tell the user to delete `backend/data`. Do not delete it yourself.

- [x] **Step 6: Commit** `feat(core): refuse an unencrypted core.db or a FILE_KEY that does not open it`

### Task 3: Retention opens the database with the key

**Status: Done** (commit `c7a2a81`).

**Files:**
- Modify: `backend/core/retention.py` (`run_retention`, `main`, module docstring)
- Test: `backend/tests/test_retention.py`
- Docs: `backend/core/README.md` "Retention" section (it needs `FILE_KEY` from the same `core.env`)

**Interfaces:**
- Consumes: `Store(..., file_key=)`, `DatabaseKeyError` (Tasks 1 and 2), `config.file_key_problem`.
- Produces: `run_retention(now=None, *, store=None, config=None)` builds `Store(..., file_key=config.file_key)` when no store is given. `main()` exits through `sys.exit(message)` (exit code 1, no traceback) on `file_key_problem(config)`, and on any `ValueError` from `load_config` or `run_retention` (including `DatabaseKeyError`).

- [x] **Step 1: Write the failing test** and fix the existing CLI test (`test_cli_runs_against_core_env` adds `FILE_KEY={FILE_KEY}` to its `core.env`):

```python
def test_cli_without_a_key_stops_cleanly(tmp_path):
    env = tmp_path / "core.env"
    env.write_text(f"DATA_DIR={tmp_path / 'data'}\n", encoding="utf-8")
    r = subprocess.run([sys.executable, "-m", "core.retention"], cwd=BACKEND, capture_output=True, text=True, timeout=60,
                       env={**{k: v for k, v in os.environ.items() if k != "FILE_KEY"}, "CORE_ENV": str(env)})
    assert r.returncode == 1 and "FILE_KEY is not set" in r.stderr and "Traceback" not in r.stderr
    assert not (tmp_path / "data" / "core.db").exists()
```

- [ ] **Step 2:** `python -m pytest tests/test_retention.py -q`. Expected: `test_cli_runs_against_core_env` fails on the encrypted path, and the new test fails (traceback or exit 0).

- [x] **Step 3: Implement** the Interfaces above. In the docstring, replace "retention runs without a key" with "retention reads `FILE_KEY` from the same `core.env`".

- [ ] **Step 4:** `python -m pytest tests/test_retention.py tests/test_history_search.py -q`. Expected: PASS.

- [x] **Step 5: Commit** `feat(core): retention opens the encrypted database with FILE_KEY`

### Task 4: Re-key command, installer step and runbook

**Status: Done** (commit `77d31a8`; runbook section "File encryption key" present. Step 5 dry-run was not run in this review.)

**Files:**
- Create: `backend/core/rekey_db.py`
- Modify: `deploy/install_client.sh` (one step after `core.encrypt_files`), `deploy/RUNBOOK.md` ("File encryption key" section, lines 67-136)
- Test: `backend/tests/test_db_encryption.py`, `backend/tests/test_two_clients.py` (`test_dry_run_of_a_filled_bundle_prints_actions_and_touches_nothing`)

**Interfaces:**
- Consumes: `connect`, `db_keys`, `open_key`, `DatabaseKeyError` (Tasks 1 and 2), `load_config`, `file_key_problem`.
- Produces:
  - `rekey_db.rekey(db_path: str, file_key: str) -> bool`. With no file at `db_path` (or a 0-byte file), it returns `False` and creates nothing. Otherwise `current = open_key(...)`. If that is `keys[0]`, it returns `False`. Otherwise it runs `PRAGMA rekey = "x'<keys[0]>'"` then `PRAGMA wal_checkpoint(TRUNCATE)` on `connect(db_path, current)` and returns `True`. `DatabaseKeyError` propagates.
  - `python -m core.rekey_db`: reads `CORE_ENV` and `DATA_DIR` like `encrypt_files`. It prints one of `no core.db yet`, `core.db already uses the first FILE_KEY key`, or `core.db re-keyed to the first FILE_KEY key`, and exits 0. It exits 1 via `sys.exit(message)` on a key problem or a `DatabaseKeyError`. It never prints a key. Run it with the services stopped: SQLite's write lock covers a concurrent writer, but a running core keeps the old key.

- [ ] **Step 1: Write the failing tests:**

```python
def test_rekey_moves_the_database_to_the_first_key(tmp_path):
    db, files = str(tmp_path / "core.db"), str(tmp_path / "files")
    job = Store(db, files, file_key=OTHER_KEY).create_job("t", "u", "a.pdf", b"x")
    assert rekey(db, f"{FILE_KEY},{OTHER_KEY}") is True
    assert rekey(db, f"{FILE_KEY},{OTHER_KEY}") is False  # already done
    assert Store(db, files, file_key=f"{FILE_KEY},{OTHER_KEY}").get_job("t", job.id)
    assert open_key(db, db_keys(FILE_KEY)) == db_keys(FILE_KEY)[0]
    with pytest.raises(DatabaseKeyError):
        open_key(db, db_keys(OTHER_KEY))

def test_rekey_without_a_database_creates_nothing(tmp_path):
    assert rekey(str(tmp_path / "core.db"), FILE_KEY) is False and list(tmp_path.iterdir()) == []

def test_rekey_cli_never_prints_a_key(tmp_path, monkeypatch, capsys):
    Store(str(tmp_path / "core.db"), str(tmp_path / "files"), file_key=OTHER_KEY)
    monkeypatch.setenv("DATA_DIR", str(tmp_path)); monkeypatch.setenv("FILE_KEY", f"{FILE_KEY},{OTHER_KEY}")
    monkeypatch.setenv("CORE_ENV", str(tmp_path / "none.env"))
    rekey_db.main()
    out = capsys.readouterr()
    assert "re-keyed" in out.out
    assert not any(k in out.out + out.err for k in (FILE_KEY, OTHER_KEY, *db_keys(f"{FILE_KEY},{OTHER_KEY}")))
```

In `test_two_clients.py`, after the existing `convert` assertions:

```python
    rekey = next(i for i, l in enumerate(lines) if "core.rekey_db" in l)
    assert convert < rekey < restart and "env -i" in lines[rekey] and "runuser -u lipiparse-acme" in lines[rekey]
```

- [ ] **Step 2:** `python -m pytest tests/test_db_encryption.py tests/test_two_clients.py -q`. Expected: FAIL (`core.rekey_db` missing, no rekey line in the dry run).

- [x] **Step 3: Implement** `rekey_db.py` and the installer step. It copies line 255's `runuser ... env -i ... sh -c "umask 077 && cd ... && python -m core.rekey_db"` with its own `die` message: "core.db could not be opened with FILE_KEY (see the message above); the retention timer, core and worker of '$client' are STOPPED ...", pointing at `deploy/RUNBOOK.md`, 'File encryption key'.

- [x] **Step 4: Runbook.** In the "File encryption key" section:
  - The key now also encrypts the database. The core, the worker and retention refuse to start without it. Remove both "retention needs no key" sentences (lines 95 and 129).
  - **Lost key = lost everything:** accounts, history, parsed data and files.
  - The installer re-keys `core.db` to the first key after converting files.
  - Rotation: the database moves to the new key at once, while old files still need the old key in the list until retention removes them.
  - The `sqlite3` command-line tool cannot read `core.db`.
  - Backups: the rule (database only) is unchanged, and the backed-up database is now encrypted.
  - Add `python -m core.rekey_db` to the "run only the conversion" command block.

- [ ] **Step 5:** `python -m pytest -q` (background). Expected: all pass. Also run `bash deploy/install_client.sh --dry-run` on the test bundle as `test_two_clients.py` does. Expected: the rekey line appears once, after the conversion.

- [x] **Step 6: Commit** `feat(deploy): re-key core.db to the first FILE_KEY key on install`
