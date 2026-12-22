# Encrypt stored files

## Intent
Someone who gets a copy of the stored files, without the key, cannot read them. Server holds the key, so an
administrator with full access still can.

## Goals
- Every file written through `core/storage.py` is encrypted: originals and unlocked copies of locked PDFs.
- Downloads, processing and Drive upload behave as today.
- Existing files are converted.

## Not now
- The database (extracted rows, file names, search index) stays readable. SQLCipher is the second stage.
- Per-user keys.

## Approaches
1. Files and database (SQLCipher): covers content in both places; adds a dependency.
2. Files and selected database fields: search index stays readable, or cross-document search goes.
3. Disk encryption: no code, but no protection on a running server.

Picked: 1, delivered in two stages, files first.

## Design
- AES-256-GCM from `cryptography` (already a dependency). Compress, then encrypt.
- On disk: a 4-byte format marker, a random 12-byte nonce, then ciphertext and tag. The storage key
  (`<client_id>/<job_id>`) is authenticated, so a file moved to another job or tenant fails to open.
- `FILE_KEY` in `core.env`: 32 random bytes, base64. Comma separated for rotation: the first encrypts, any decrypts.
- The core and the worker refuse to start without a valid key. It is never defaulted or logged.
- No plaintext reading fallback. `python -m core.encrypt_files` converts existing files; it is safe to run twice.
  It runs with the services stopped, before the new version starts.
- A file that fails to decrypt is an error, never returned as is.

## Also changes
- Privacy page, landing page and footer: uploaded files are encrypted at rest; extracted data is not yet.
- `deploy/RUNBOOK.md`, `core.env` example, `backend/core/README.md`: key generation, conversion step, and keeping
  the key apart from file backups. A lost key means the files are lost.

## Known limit
The web server may hold a large upload in a temporary file while receiving it, before it is encrypted. The service
has a private `/tmp`.

## Done when
Tests show: a stored file contains no readable content; download returns the original bytes; a tampered or moved
file fails; the conversion command converts old files and can be rerun; startup fails without a key.
