# LipiParse: project brief and storage options

Internal document. It describes what is not yet encrypted, so do not publish it.
Status as of 25 December 2026.

## 1. The project

LipiParse turns bank statements and similar documents into data you can check, edit, search and export to Excel.
It is for chartered accountants, bookkeepers and small finance teams in India, who otherwise retype this data.

The idea is not only "PDF in, Excel out". The user uploads a file, previews it, checks and edits the extracted rows,
searches them, and then exports.

### Features

| Feature | What it does | State |
|---|---|---|
| Sign in with Google | Shows the user's name, email and picture | built |
| Upload | PDF, PNG, JPG, TIFF and Word `.docx`, up to 10 MB by default | built |
| Password-protected PDFs | Opened with the user's password, which is not stored | built, not tried end to end with samples |
| Reading the file | Uses the PDF's own text, and OCR for scans (English, Hindi, Gujarati) | built; scans, Hindi and Gujarati not yet tested on real samples |
| Table extraction | One row per transaction, including descriptions that wrap over lines | built; see "Known limits" |
| Preview and edit | Original beside the data; every save is a new version | built |
| Search | Across the user's documents | built |
| Export | Excel (`.xlsx`), CSV, Markdown | built |
| History | List, reopen, download, delete | built |
| Parties | Group documents by customer | built |
| Templates | Reuse a column mapping | built |
| Compare two ledgers | Matched, missing and differing amounts | built |
| Google Drive | Saves a copy to the user's Drive after export | built, needs Google setup on the server |
| Retention | Deletes old documents automatically (30 days; 24 hours for demo) | built |
| Plans and demo limits | Free trial, page packs, annual plan, set in a config file | built; online payment not built |
| Contact form for firms | Opens an email | built |
| Encrypted uploaded files | Files on disk are encrypted | built, on branch `feat/file-encryption` |
| Customer details and images in Excel | The lines above and below the table, and the bank's pictures, in the same sheet; the details can be edited in the result screen | built (open check: Excel opens it with no silent repair prompt) |
| Word documents | `.docx` input | built: text and tables are read directly, no OCR; text in pictures, headers, footers, text boxes and nested tables are not read; the original is download-only |
| GST invoices, holding statements | Specific checks per document type | planned |

### How it is built

```
Browser (Next.js static site)
   |
Core API (Python, FastAPI) ---- core.db (SQLite): users, jobs, queue, results, search
   |                       \--- files folder: uploaded documents, encrypted
Worker (one job at a time)
   |
Modules, each a small separate service:
   ocr_liteparse  reads text and positions
   doc_table      turns them into columns and rows
   export_xlsx    makes Excel, CSV, Markdown
   compare_ledger compares two ledgers
   policy_demo / policy_plans  limits and plans
```

The target server is small: one VM with 1 GB RAM, no database server, no Docker, no Redis.

### Known limits

- Of 12 sample bank statements, Barclays and Bank of America layouts came out wrong. Both improved (Barclays 47 to 30
  rows with its balances agreeing on 27 of 27 checked; Bank of America 54 to 35 rows, about nine extra rows left) and
  neither is perfect. On 121 public example statements (run locally), 73 read cleanly, 28 have extra rows and 15 read
  wrong, by the share of rows carrying an amount (a heuristic, not a hand check).
- *(Updated 1 Jan 2027)* The app now runs a server-side `running_balance` check in `doc_table` for supported bank-statement layouts (`debit`/`withdrawal` + `credit`/`deposit` + `balance`, and `amount` + `type` + `balance`) and exports monetary columns as numeric cells in Excel.

## 2. The question: where should the parsed data live?

"Parsed data" means the columns, rows and checks read from a document, with every saved version.
Today it is **readable text inside SQLite**. Uploaded files are already encrypted.

Both options below run on your server. Encryption and location are **separate choices**: either option can be
encrypted.

### Option A: encrypted files on the server

```
files/<client>/<job>/results/1.enc, 2.enc ...   the data
core.db                                          file name, version, path, status
search.db                                        search index, words scrambled
```

**For**
- The database stays small.
- Backups can copy only new files, not the whole database every time.
- Easier to move to cloud object storage later.

**Against**
- Two places must stay in step. A crash or a clash between two saves can leave stray files or a stale search index,
  which needs extra repair code.
- Backups must cover the files as well as the database, which changes the current backup rule (database only).
- Existing data has to be moved out of the database into files.
- Delete has to remove files and rows.

### Option B: encrypted inside SQLite

```
core.db      file name, version, status, and the data as an encrypted value
core.db      search index, words scrambled
```

**For**
- A save, its search entries and a delete happen together or not at all.
- One thing to back up, so the current backup rule still works.
- Much less code to write and test.
- Removed data is overwritten in the database (already switched on).

**Against**
- The database grows with every document and every saved version. Retention limits this.
- A full backup copies everything each time.
- Very large volumes would later need a move to files or a bigger database.

### Side by side

| | A: files | B: SQLite |
|---|---|---|
| Data unreadable if someone copies it | yes | yes |
| Readable by someone controlling the running server | yes | yes |
| Open version k of a document | one lookup, then one file | one lookup |
| Search speed | same: both use the same index | same |
| Risk of the two getting out of step | yes, needs repair code | no |
| Backup | database and files | database |
| Effort to build | higher | lower |
| Room to grow | better | enough for this server's size |

Speed has not been measured for either option. Both need each found document decrypted to show its text.

## 3. Decision: SQLite with SQLCipher

The parsed data stays in the database, and SQLCipher encrypts the **whole database** with a key taken from `FILE_KEY`.

- Encryption happens automatically; no code encrypts individual values.
- Nothing extra to manage, unlike files.
- Search stays exactly as it is today, with no scrambled words.
- File names, party names and settings are encrypted too.
- Backups stay "database only", and the backup is encrypted.

It does not protect against someone controlling the running server. Losing the key loses all data, so keep a copy
apart from the backups. The design is in `docs/superpowers/specs/2026-12-25-encrypted-database-design.md`
(awaiting approval; not built yet).
