# Encrypted database (SQLCipher): design

Status: approved 25 December 2026. Replaces the earlier draft that moved parsed data into files.

## Intent

Uploaded files are already encrypted on disk. Everything else (parsed rows, every saved version, the search index,
file names, party names, settings) is readable in `data/core.db`. Anyone who copies the database can read it.
This change encrypts the whole database.

It comes before the next piece of work (customer details and images in Excel), so those are never written
unencrypted.

## Goals

- `core.db` and its WAL file are unreadable without `FILE_KEY`.
- Every feature behaves as before, including search.
- The API contract and the frontend do not change.

## Non-goals

- Protecting against someone with full access to the running server, who can read `FILE_KEY`.
- The policy modules' own databases (usage counts and plans). They stay as they are.
- Moving parsed data into files, or changing the search engine.
- Customer details and images (the next piece of work).
- Changing the wording shown to users.

## Constraints

- 1 GB VM (PRD), no database server.
- `FILE_KEY` is never defaulted, logged or quoted in an error message.
- One new dependency: `sqlcipher3` (ships SQLCipher and FTS5 ready-built for Python 3.12 on Windows and Linux).
  SQLCipher's licence asks for its copyright notice to be included with the product.

## Approaches

| Approach | Trade-off |
|---|---|
| **SQLCipher, whole database (chosen)** | Encrypts everything automatically and search stays as it is. Adds one dependency. |
| Encrypt parsed values inside plain SQLite | No dependency, but each value is encrypted by our code, search needs scrambled words, and names stay readable. |
| Parsed data in encrypted files | Small database, but a second place to keep in step, back up, convert and delete from. |

The user chose SQLCipher: the database encrypts by itself, and files would add a layer to manage.

## Design

- **Where:** `Store` is the one place that opens `core.db`. It uses `sqlcipher3` in place of `sqlite3` and gives the key
  first on every connection. The error types caught in `store.py` and `routes_results.py` change with it. The schema
  and queries do not.
- **Key** *(my call)*: derived from `FILE_KEY`, so there is no new setting. It is handed to SQLCipher as a raw key,
  which skips the slow password-stretching step that would otherwise run on every connection.
- **Temporary data** stays in memory (`temp_store = MEMORY`), so sorting never writes readable data to disk.
- **Retention** now needs the key, because it has to open the database. It reads it from the same configuration as
  the app. This changes today's rule that retention runs without a key.
- **Wrong or missing key:** the app, worker and retention stop with a clear message. They never create a new empty
  database over an existing one.
- **Changing the key:** the first key in `FILE_KEY` encrypts, any listed key opens. A command re-keys the database,
  run with the services stopped.

### No conversion

The backend is not deployed, so there is no data to convert. If `core.db` is found unencrypted, the app, worker and
retention stop with a message saying so. A developer deletes the local data folder once and starts again.

### Backups

No change to the rule: the database only, not documents. The backed-up database is now encrypted.

## Risks

- **Losing `FILE_KEY` now loses everything:** accounts, history, parsed data and files. Keep a copy apart from the
  backups.
- The `sqlite3` command-line tool can no longer read `core.db`.
- Security fixes to SQLCipher arrive only by updating the `sqlcipher3` package.
- Opening an encrypted database costs more. Measure upload, result and search times before and after.

## How we know it works

- The existing tests pass against the encrypted database.
- The plain SQLite library cannot open `core.db`, and no known cell value from the samples appears in the database or
  WAL files.
- Search returns the same results as before for the same documents.
- A wrong key, or an unencrypted database, stops the app without changing the file.

## Left to the builder

Function names, the commands' names, and how a plain database is detected.
