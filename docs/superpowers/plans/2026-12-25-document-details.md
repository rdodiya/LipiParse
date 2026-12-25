# Customer details and images in Excel Implementation Plan

> **Status (25 Dec 2026, verified against git and the working tree):** Tasks 1 to 3 Done, Task 4 In progress, Tasks 5 to 10 Pending (0 of 10 fully done; 3 done, 1 in progress, 6 pending).
> - **Commits:** `6b5205f` (Task 2), `cecb080` and `0ff7c07` (Task 3). No commit yet for Task 4.
> - **Working tree (uncommitted):** `backend/core/store.py`, `backend/core/results.py`, `backend/tests/test_document_details.py`. `pytest tests/test_document_details.py` passes 8 of 8 today. The full `pytest tests -q` run was not completed in this review (it passed the time limit), so Task 4 Step 4 stays unticked.
> - **Pending:** Task 4 commit; Tasks 5 to 10. Task 10 is a manual regression on the 12 local samples and is not run.
> - **Could not verify:** Task 1 scratch outputs live outside the repo; red-run ("Expected: FAIL") steps leave no trace in git, so they stay unticked.
> - **Plan change:** Task 9 shows the "after" details below the grid (see Task 9 status).

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Keep every line of text outside the transaction table (as label/value pairs) and the document's embedded pictures, store them with the result, and write them into the Excel export around the unchanged table.

**Architecture:** `ocr_liteparse` also returns embedded pictures (filtered, de-duplicated, capped) as base64 in an optional `images` field. The core strips them before `/parse`, saves them once per document in a new `images` table, and keeps `details` (returned by `doc_table` from the lines the table did not use) inside each saved result revision. `export_xlsx` receives optional `details` and `images` and lays out images, "before" details, table, "after" details on one sheet; CSV and Markdown stay table only. The result screen shows the details above the grid, read only.

**Tech Stack:** Python 3.12, FastAPI, pydantic 2, LiteParse 2.26 (`extract_images`), openpyxl 3.1.5 write-only workbooks, Pillow (new, export module only), Next.js/React + vitest.

**Spec:** `docs/superpowers/specs/2026-12-25-document-details-design.md`

**Depends on:** `docs/superpowers/plans/2026-12-25-encrypted-database.md` (spec `2026-12-25-encrypted-database-design.md`) must be merged first. This plan only calls `Store` methods and adds one table to `SCHEMA`; it does not care whether `Store._db()` opens `sqlite3` or `sqlcipher3`. Where this plan catches a database error, use whatever exception name the encrypted-database plan left in `store.py`. Task 4's "nothing readable on disk" test only passes on the encrypted database.

## Global Constraints

- Modules stay separate services behind their contracts; every contract addition is an **optional** field, so an older module or result still works.
- Everything new is stored in the encrypted database and deleted with the document (`Store.delete_job` is the one delete path).
- Text goes into Excel as text, through the same formula guard (`export_xlsx.service.guard`) and `"@"` number format as table cells.
- Transactions come out exactly as they do today: `doc_table` columns and rows must stay byte-identical on all fixtures and the 12 local samples.
- Values are exactly as read; nothing is converted. Lines that continue a value are joined with one space (as `join_wrapped` joins cells).
- Pictures: a picture covering most of a page (bbox area > 0.5 of the page area) is left out; identical pictures are returned once; at most **20 pictures and 5 MB** (raw bytes) in total, the rest skipped with a note in the result's checks.
- Pictures are not sent to `doc_table`. Photo uploads and scanned pages give no pictures (the full-page rule drops them).
- `extract_text_metadata` must not be enabled on the main (OCR) parse; `extract_images=True` goes only on the existing second, native-text pass.
- CSV and Markdown exports are unchanged (table only).
- Trial limits (`max_rows`, `watermark`) apply to table rows only; details and images are exported in full. The trial note stays in row 1.
- No images or details above the table: the sheet is laid out exactly as today (freeze `A2`, or `A3` with the trial note). With any: no frozen rows.
- New dependency: `Pillow==13.0.0` in `backend/modules/export_xlsx/requirements.txt` only.
- Real sample statements are personal or third-party: never copy them or their text into the repo; tests use made-up data (`Mr. A B Example`, `12 Some Road`, `ABCD0000000`).
- Commit messages: conventional style, no mention of Claude, Anthropic or AI, no `Co-Authored-By` trailer.
- Run Python from `backend/` with `.venv/Scripts/python -m pytest ...`; frontend from `frontend/` with `npm test -- <file>`.

## Review Focus

1. **Value printed a few points off its label's line** (SBI): label and value still pair; two separate stacked lines (address line 1 and 2) do not merge into one pair. Test: `test_value_slightly_below_label_pairs` and `test_stacked_lines_do_not_pair` (Task 3).
2. **A colon that is not a separator** (a time `10:30`, a URL `https://`): the cell is not split. Test: `test_colon_between_digits_is_not_a_separator` (Task 3).
3. **A module answering with malformed `images` or `details`** (bad base64, wrong types): the job still finishes; bad entries are dropped. Test: `test_malformed_images_and_details_are_dropped` (Task 5).
4. **An embedded picture Pillow cannot read** (an odd PDF image format): the export still succeeds, that picture is left out. Test: `test_unreadable_image_is_skipped` (Task 6).
5. **An edit after the job finished**: details survive the PATCH, and the stored pictures are untouched. Test: `test_patch_keeps_details_and_images` (Task 5).

---

### Task 1: Local baseline of the 12 samples (no commit)

**Status: Done** (per the coordinator; no commit. Scratch outputs are outside the repo, so they were not re-checked. Steps stay unticked.)

Captures today's OCR and table output before any code changes, for the regression in Task 10. Nothing here enters the repository.

**Files:** none in the repo. Output under `C:\Users\rdodiya\AppData\Local\Temp\claude\s\932576101819\scratchpad\work\details_base\` (`ocr\`, `parse\`).

**Interfaces:**
- Produces: `work/details_base/ocr/<sample>.json` (the `/extract` body per sample) and `work/details_base/parse/<sample>.tsv` (columns and rows, as `tools/dump.py` writes them).

- [ ] **Step 1:** With the working tree as it is now, write a scratch script `scratchpad/tools/ocr_dump.py <samples_dir> <out_dir>` that runs `modules.ocr_liteparse.service.extract(data, None, LiteParseEngine())` per PDF and writes the JSON. Run it on `scratchpad/samples` into `work/details_base/ocr`.
- [ ] **Step 2:** Run `tools/dump.py work/details_base/ocr work/details_base/parse`.
Expected: 12 JSON and 12 TSV files. Print only counts, never sample text.

---

### Task 2: Contract additions

**Status: Done** (commit `6b5205f`; contract tests pass in the review run).

**Files:**
- Modify: `backend/contracts/ocr.yaml`, `backend/contracts/document.yaml`, `backend/contracts/export.yaml`
- Test: `backend/contracts/tests/test_document.py`, `backend/contracts/tests/test_export.py`, `backend/contracts/tests/test_ocr.py`

**Interfaces:**
- Produces (all optional):
  - ocr `ExtractResult.images: [Image]`, `Image = {page: int>=1, bbox: [x0,y0,x1,y1] (page points, top-left), format: string, data: string (base64)}`; `ExtractResult.images_skipped: int>=0`.
  - document `ParseResult.details: [Detail]`, `Detail = {label: string, value: string, place: "before"|"after"}` (all three required inside a Detail).
  - export `RenderRequest.details: [Detail]` (same shape), `RenderRequest.images: [{data: string (base64)}]`; description: "xlsx only; csv and md ignore them".

- [x] **Step 1: Write the failing tests**

```python
# test_export.py
def test_render_accepts_details_and_images(http):
    body = {"rows": ROWS, "columns": COLUMNS, "format": "xlsx",
            "details": [{"label": "Account Name", "value": "Mr. A B Example", "place": "before"}],
            "images": [{"data": "iVBORw0KGgo="}]}
    assert http.post("/render", json=body).status_code == 200

# test_document.py
def test_details_schema_accepts_a_detail(validate):
    validate("ParseResult", {"columns": [], "rows": [], "details": [{"label": "IFSC Code", "value": "ABCD0000000", "place": "before"}]})

def test_details_schema_rejects_an_unknown_place(validate):
    with pytest.raises(jsonschema.ValidationError):
        validate("ParseResult", {"columns": [], "rows": [], "details": [{"label": "a", "value": "", "place": "middle"}]})

# test_ocr.py
PAGE = {"page": 1, "width": 1, "height": 1, "blocks": []}

def test_images_schema_accepts_a_picture(validate):
    validate("ExtractResult", {"pages": [PAGE], "images": [{"page": 1, "bbox": [0, 0, 1, 1], "format": "png", "data": "AA=="}], "images_skipped": 0})

def test_images_schema_rejects_page_0(validate):
    with pytest.raises(jsonschema.ValidationError):
        validate("ExtractResult", {"pages": [PAGE], "images": [{"page": 0, "bbox": [0, 0, 1, 1], "format": "png", "data": "AA=="}]})
```

- [ ] **Step 2:** Run `.venv/Scripts/python -m pytest contracts/tests -q`. Expected: `test_details_schema_rejects_an_unknown_place` and `test_images_schema_rejects_page_0` FAIL (the schemas allow any extra field today); the two "accepts" tests may already pass and stay as guards.
- [x] **Step 3:** Add the schemas above to the three YAML files (`Detail` defined in `document.yaml` and repeated in `export.yaml`; kinds do not reference each other). The stubs validate against these files, so they accept the fields without code changes.
- [x] **Step 4:** Run `.venv/Scripts/python -m pytest contracts/tests -q`. Expected: PASS.
- [x] **Step 5: Commit**

```bash
git add backend/contracts
git commit -m "feat(contracts): optional details and images fields"
```

---

### Task 3: `doc_table` returns details

**Status: Done.** Commits `cecb080`, then `0ff7c07`. **Changed:** text under the last transaction is a detail, not a table row (fix in `0ff7c07`); not in the plan.

**Files:**
- Create: `backend/modules/doc_table/details.py`
- Create: `backend/modules/doc_table/tests/test_details.py`
- Modify: `backend/modules/doc_table/service.py` (`parse`), `backend/modules/doc_table/app.py` (`/parse`), `backend/modules/doc_table/schemas.py`, `backend/modules/doc_table/tests/samples.py`, `backend/modules/doc_table/tests/test_service.py:9-10` (helper), `backend/modules/doc_table/README.md`

**Interfaces:**
- Consumes: `service.page_lines`, `service.Line`, `service.Cell`, `service.key`, `service.LINE_TOL`, `service.CELL_GAP`, `service.WRAP`.
- Produces:
  - `service.parse(ocr: Ocr) -> tuple[list[dict], list[dict], list[dict]]` — `(columns, rows, details)`; columns and rows unchanged.
  - `details.find_details(pages: list[tuple[list[Line], float]], used: set[tuple[int, int]], header_at: tuple[int, int] | None) -> list[dict]` — `[{label, value, place}]` in page order, top to bottom. `used` = (page index, line index) pairs the table consumed; `header_at` = (page, line) of the first header line (`heads[0]`), `None` when there is no table.
  - `details.split_pairs(cells: list[Cell]) -> list[tuple[str, str]]` — one merged printed line as `(label, value)` pairs; a line with no pair is `[(whole text, "")]`.
  - `schemas.Detail(label: str, value: str, place: Literal["before", "after"])`; `ParseResult.details: list[Detail] = []`.

Decisions the tests pin:
- **Used lines:** the header lines (`heads`), every repeated header line (`key(line) == header_key` or in `head_keys`) and every line in `kept`. All other lines of `pages` are candidates. In `parse`, carry the line index alongside each line in `marked`/`kept` to build `used`. When `find_header` is `None` or there are no bands, `used` is empty and `header_at` is `None`.
- **Place:** `"before"` when `(page, line) < header_at`, else `"after"`; all `"before"` when `header_at is None`.
- **Once per document:** a candidate line whose shape (cell texts joined, casefolded, digit runs → `#`) already appeared on an **earlier page** is dropped. Same shape twice on one page is kept twice.
- **Slack:** on each page, a candidate line is merged into the previous candidate line when their centres are within `PAIR_TOL = 0.8` × the page text height and their x ranges do not overlap (cells re-sorted by x). `0.8` is tunable against the local SBI check in Task 10.
- **Separator colon:** a `:` at the end or start of a cell, or a `:` whose nearest non-space character on the left is not a digit and which is followed by whitespace or the cell end. Separators are dropped; a cell that is only `:` is a separator block.
- **Pairing:** the merged line becomes a sequence of pieces (cells split at separators). A piece followed by a separator is a label; the pieces after it up to the next label, joined by one space, are its value. Pieces before the first label form a label-only detail. A line with no separator and exactly two cells is one pair `(cell0, cell1)`. Anything else is one label-only detail: cell texts joined by one space.
- **Continuation:** checked before pairing. A merged line with its first cell's `x0` at or right of the previous detail's value `x0` minus `CELL_GAP` × height, more than the label's right edge, on the same page, centre within `WRAP` × height below the previous detail line, and the previous detail has a non-empty value, is appended to that value with one space, even if it contains a colon.

- [x] **Step 1: Write the failing tests** in `test_details.py`, using new helpers in `samples.py`: `detail_block(y) -> list[dict]` (a made-up header block above `statement_header()`: `Account Name` / `:` block / `Mr. A B Example`; `Address :` / `12 Some Road` with a second line `Near Some Park, Town: Example` aligned under the value; `Account Number : 00000000000    IFSC Code : ABCD0000000` on one line) and `footer(y)` (`This is a computer generated statement.`).

```python
def details_of(ocr):
    return service.parse(ParseRequest(ocr=ocr, document_type="table").ocr)[2]

def test_label_value_pairs_before_the_table():
    d = details_of(s.ocr(s.detail_block(20) + s.statement_page()["blocks"]))
    assert {"label": "Account Name", "value": "Mr. A B Example", "place": "before"} in d
    assert {"label": "IFSC Code", "value": "ABCD0000000", "place": "before"} in d
    assert {"label": "Account Number", "value": "00000000000", "place": "before"} in d

def test_second_address_line_continues_the_value_even_with_a_colon():
    assert {"label": "Address", "value": "12 Some Road Near Some Park, Town: Example", "place": "before"} in details_of(...)

def test_value_slightly_below_label_pairs():          # value block 6 pt (0.6 x H) lower than its label
    assert details_of(...) == [{"label": "Branch", "value": "Example Branch", "place": "before"}, ...]

def test_stacked_lines_do_not_pair():                 # two label-only lines 12 pt apart, x ranges overlapping
    assert [x["value"] for x in details_of(...)][:2] == ["", ""]

def test_colon_between_digits_is_not_a_separator():
    assert {"label": "Generated at 10:30 on 01/04/2026", "value": "", "place": "before"} in details_of(...)

def test_text_after_the_table_is_after():
    assert details_of(...)[-1] == {"label": "This is a computer generated statement.", "value": "", "place": "after"}

def test_line_repeated_on_pages_is_kept_once_even_when_numbers_differ():   # "Page 1 of 2" / "Page 2 of 2"
    assert [x["label"] for x in details_of(two_pages)].count("Page 1 of 2") == 1
    assert "Page 2 of 2" not in [x["label"] for x in details_of(two_pages)]

def test_repeated_table_header_is_not_a_detail():
    assert not any(x["label"].startswith("Date") for x in details_of(two_pages))

def test_file_without_a_table_gives_its_details():
    columns, rows, d = service.parse(...)  # only detail_block
    assert (columns, rows) == ([], []) and d and all(x["place"] == "before" for x in d)

def test_rows_are_unchanged_with_details_present():
    with_block = service.parse(...)[:2]
    assert with_block == service.parse(...plain statement...)[:2]
```

Also in `test_app.py`: `/parse` response carries `details` (a list) and still validates against `ParseResult`.

- [ ] **Step 2:** Change the `test_service.py` helper to `return service.parse(...)[:2]`. Run `.venv/Scripts/python -m pytest modules/doc_table -q`. Expected: the new tests FAIL (`parse` returns two values / `IndexError`); all existing tests still PASS.
- [x] **Step 3:** Implement `details.py` (`find_details`, `split_pairs`, `PAIR_TOL`), extend `parse` to compute `used`/`header_at` and return the third value, add `Detail` to `schemas.py`, return `details` from `app.py`'s `/parse`. Document the rules in the module docstring of `details.py` and in `README.md`.
- [x] **Step 4:** Run `.venv/Scripts/python -m pytest modules/doc_table contracts/tests -q`. Expected: PASS.
- [x] **Step 5: Commit**

```bash
git add backend/modules/doc_table
git commit -m "feat(doc_table): return the lines outside the table as details"
```

---

### Task 4: Store keeps details and images

**Status: In progress.** Tests written and passing (8 of 8), implementation in the working tree; not committed. Full suite run and commit pending.

**Files:**
- Modify: `backend/core/results.py` (`JobResult`), `backend/core/store.py` (`SCHEMA`, `save_result`, `get_result`, new `get_images`, `delete_job`)
- Create: `backend/tests/test_document_details.py`
- Modify (expected-body updates only): `backend/tests/test_pipeline.py:76` and any other test comparing a whole `/result` body

**Interfaces:**
- Produces:
  - `JobResult.details: list[dict] = field(default_factory=list)` — stored in the revision body and served by `to_dict()`.
  - `JobResult.images: list[dict] | None = field(default=None, compare=False)` — `[{page: int, format: str, data: bytes}]`, never in the body or `to_dict()`; `None` means "leave stored images alone".
  - `SCHEMA` adds `images (job_id TEXT NOT NULL, seq INTEGER NOT NULL, page INTEGER NOT NULL, format TEXT NOT NULL, data BLOB NOT NULL, PRIMARY KEY (job_id, seq))`.
  - `Store.save_result(...)` unchanged signature; when `result.images is not None` it replaces the job's `images` rows in the same transaction as the revision.
  - `Store.get_images(client_id: str, job_id: str) -> list[dict]` — `[{page, format, data: bytes}]` in `seq` order; `[]` for another tenant's or unknown job.
  - `Store.delete_job` also deletes the job's `images` rows in its transaction.

- [x] **Step 1: Write the failing tests** in `test_document_details.py` (a bare `Store(tmp_path/"core.db", tmp_path/"files", file_key=FILE_KEY)`):

```python
DETAILS = [{"label": "Account Name", "value": "Mr. A B Example", "place": "before"}]
PNG = <a 40x20 PNG built with Pillow>  # or any bytes: the store does not parse images

def test_details_are_saved_with_the_revision_and_served(store):
    store.save_result("t", job.id, JobResult(COLUMNS, ROWS, [], details=DETAILS))
    assert store.get_result("t", job.id).details == DETAILS
    assert store.get_result("t", job.id).to_dict()["details"] == DETAILS

def test_images_are_saved_once_and_not_in_the_result_body(store):
    store.save_result("t", job.id, JobResult(COLUMNS, ROWS, [], images=[{"page": 1, "format": "png", "data": PNG}]))
    assert store.get_images("t", job.id) == [{"page": 1, "format": "png", "data": PNG}]
    assert "images" not in store.get_result("t", job.id).to_dict()

def test_a_later_revision_without_images_keeps_them(store): ...   # revision 2 with images=None
def test_images_are_tenant_scoped(store): assert store.get_images("other", job.id) == []
def test_images_are_deleted_with_the_job(store):
    store.delete_job("t", job.id); assert store.get_images("t", job.id) == []  # and no row left: SELECT COUNT(*) FROM images
def test_old_result_bodies_without_details_still_load(store): ...   # insert a body without "details" -> details == []
def test_details_and_images_are_not_readable_on_disk(tmp_path, store):   # needs the encrypted-database plan
    ...; raw = b"".join(p.read_bytes() for p in tmp_path.glob("core.db*"))
    assert b"Mr. A B Example" not in raw and PNG[8:40] not in raw
```

- [ ] **Step 2:** Run `.venv/Scripts/python -m pytest tests/test_document_details.py -q`. Expected: FAIL (`unexpected keyword argument 'details'`).
- [ ] **Step 3:** Implement the interfaces above. `save_result` writes `details` into the body JSON next to columns, rows and checks. Update expected `/result` bodies in existing tests to include `"details": []`.
- [ ] **Step 4:** Run `.venv/Scripts/python -m pytest tests -q`. Expected: PASS.
- [ ] **Step 5: Commit**

```bash
git add backend/core/results.py backend/core/store.py backend/tests
git commit -m "feat(core): store details with each revision and images per document"
```

---

### Task 5: Pipeline carries details and images; edits keep details

**Status: Pending.**

**Files:**
- Modify: `backend/core/pipeline.py` (`run_pipeline`, new `clean_images`, `clean_details`), `backend/core/routes_results.py` (`save_edit`)
- Test: `backend/tests/test_document_details.py`

**Interfaces:**
- Consumes: Task 4's `JobResult.details`, `JobResult.images`; Task 2's contract shapes.
- Produces:
  - `pipeline.clean_images(raw) -> tuple[list[dict], int]` — valid entries (`dict`, `int page >= 1`, `str format`, `str data` that `base64.b64decode(data, validate=True)` accepts) decoded to `{page, format, data: bytes}`, keeping the first `MAX_IMAGES = 20` within `MAX_IMAGE_BYTES = 5 * 1024 * 1024`; returns `(images, number dropped for the caps)`. Anything that is not a list gives `([], 0)`.
  - `pipeline.clean_details(raw) -> list[dict]` — entries with `str label`, `str value`, `place in ("before", "after")`, at most `results.MAX_ROWS`; others dropped.
  - `run_pipeline` pops `images` and `images_skipped` from the OCR body **before** `/parse` (the document module never sees pictures), and returns `JobResult(..., details=clean_details(parsed.get("details")), images=images)`. When `images_skipped` (module's count, if an `int >= 0`) plus the core's own cap drops is above 0, it appends a check `{"id": "images_skipped", "ok": False, "message": f"{n} more pictures in the document were not kept: at most 20 pictures and 5 MB are kept."}` after the `/validate` checks.
  - `save_edit` builds the new revision with `details=latest.details` (and `images` left `None`). The PATCH body rules (`parse_edit`) do not change.

- [ ] **Step 1: Write the failing tests** (custom FastAPI ocr and document apps served with `serve_in_thread`, as in `test_pipeline.py::system`):

```python
def test_pictures_are_stored_and_not_sent_to_the_document_module(tmp_path):
    # ocr app returns the stub page plus images=[{page:1, bbox:[0,0,10,10], format:"png", data:b64(PNG)}]
    # document app records each /parse body and returns details=DETAILS
    ...
    assert all("images" not in body["ocr"] for body in seen_parse)
    assert store.get_images("tenant-a", job.id) == [{"page": 1, "format": "png", "data": PNG}]
    assert client.get(f"/jobs/{job.id}/result", headers=A).json()["details"] == DETAILS

def test_skipped_pictures_are_a_check(tmp_path):   # ocr answers images_skipped=3
    assert {"id": "images_skipped", "ok": False} <= set(...)  # the check is present with ok False and the count 3 in its message

def test_malformed_images_and_details_are_dropped(tmp_path):
    # images=[{"page": 1, "format": "png", "data": "not base64!"}, "junk"], details=[{"label": 1}, {"label": "a", "value": "b", "place": "before"}]
    assert job.status == "done" and store.get_images(...) == [] and result.details == [{"label": "a", "value": "b", "place": "before"}]

def test_old_modules_without_the_new_fields_still_work(tmp_path):   # plain stubs
    assert result.details == [] and store.get_images(...) == []

def test_patch_keeps_details_and_images(tmp_path):
    # done job saved with details and images; PATCH rows (real doc_table app as the validator, as in test_revisions.py)
    assert body["revision"] == 2 and body["details"] == DETAILS and store.get_images(...) == [IMAGE]
```

- [ ] **Step 2:** Run `.venv/Scripts/python -m pytest tests/test_document_details.py -q`. Expected: the new tests FAIL.
- [ ] **Step 3:** Implement the interfaces above.
- [ ] **Step 4:** Run `.venv/Scripts/python -m pytest tests -q`. Expected: PASS.
- [ ] **Step 5: Commit**

```bash
git add backend/core/pipeline.py backend/core/routes_results.py backend/tests/test_document_details.py
git commit -m "feat(core): carry details and pictures through the pipeline and edits"
```

---

### Task 6: Excel layout with details and images

**Status: Pending.**

**Files:**
- Modify: `backend/modules/export_xlsx/service.py` (`render`, `to_xlsx`), `backend/modules/export_xlsx/schemas.py`, `backend/modules/export_xlsx/app.py`, `backend/modules/export_xlsx/requirements.txt` (`Pillow==13.0.0`), `backend/modules/export_xlsx/README.md`
- Test: `backend/modules/export_xlsx/tests/test_service.py`, `backend/modules/export_xlsx/tests/test_app.py`

**Interfaces:**
- Consumes: Task 2's export contract.
- Produces:
  - `schemas.Detail(label: str, value: str, place: Literal["before", "after"])`, `schemas.Picture(data: Base64Bytes)` (pydantic decodes; bad base64 becomes the existing 422 `invalid_request`), `RenderRequest.details: list[Detail] | None = None`, `RenderRequest.images: list[Picture] | None = None`.
  - `service.render(columns, rows, fmt, max_rows=None, watermark=None, details: list[dict] | None = None, images: list[bytes] | None = None) -> tuple[bytes, str]`; `details`/`images` reach `to_xlsx` only; `max_rows` cuts table rows only.
  - New ceilings, refused with `RenderError`: more than `MAX_IMAGES = 20` images or over `MAX_IMAGE_BYTES = 5 * 1024 * 1024` in total → `too_many_images`; more than `MAX_ROWS` details → `too_many_rows`; a detail over `MAX_CELL` → `cell_too_long`.
  - Layout (`to_xlsx`), rows from the top: trial note (if any) → each image anchored at column A of the current row, scaled to fit `IMAGE_BOX = (240, 80)` px keeping its aspect (never enlarged), followed by `ceil(height_px / 20)` empty rows → one empty row → "before" details as `[label, value]` (label-only: `[label]`) → one empty row → bold header and table rows → one empty row → "after" details. Empty groups and their separating empty row are left out. Freeze panes: as today when there are no images and no "before" details, else none. Column widths: as today, with detail labels counted for column A and values for column B (same `MAX_WIDTH`). No columns: no header row is written.
  - An image Pillow cannot open (`PIL.UnidentifiedImageError`/`OSError`) is skipped. Write-only sheets support `ws.add_image` (`WriteOnlyWorksheet.add_image = Worksheet.add_image`); set `img.anchor = f"A{row}"` and advance rows with `ws.append([])`.

- [ ] **Step 1: Write the failing tests** (`PNG` built in the test with `PIL.Image.new("RGB", (400, 100)).save(buf, "PNG")`):

```python
BEFORE = [{"label": "Account Name", "value": "Mr. A B Example", "place": "before"},
          {"label": "Branch", "value": "", "place": "before"}]
AFTER = [{"label": "This is a computer generated statement.", "value": "", "place": "after"}]

def test_xlsx_without_details_or_images_is_laid_out_as_today():
    ws = sheet(render("xlsx")[0]); assert ws.freeze_panes == "A2" and grid_of("xlsx", render("xlsx")[0])[0] == ["Date", "Narration", "Amount"]

def test_details_wrap_the_table_in_reading_order():
    g = grid_of("xlsx", render("xlsx", details=BEFORE + AFTER)[0])
    assert g[0][:2] == ["Account Name", "Mr. A B Example"] and g[1][0] == "Branch"
    assert g[3] == ["Date", "Narration", "Amount"] and g[-1][0] == AFTER[0]["label"]
    assert sheet(...).freeze_panes is None and sheet(...)["A4"].font.b

def test_only_after_details_keep_the_freeze_pane(): assert sheet(render("xlsx", details=AFTER)[0]).freeze_panes == "A2"

def test_image_is_at_the_top_once_and_scaled():
    ws = sheet(render("xlsx", images=[PNG], details=BEFORE)[0])
    assert len(ws._images) == 1 and ws._images[0].anchor._from.row == 0
    assert (ws._images[0].width, ws._images[0].height) == (240, 60)
    assert header_row_index(ws) > 60 // 20   # the table starts below the picture

def test_trial_note_stays_in_row_1_above_the_image(): ...   # watermark="DEMO": A1 is the note, image anchored at row index 1

def test_detail_formula_is_text(): assert g[0][0] == "'=1+1"   # detail label "=1+1"

def test_trial_limit_cuts_table_rows_only():
    g = grid_of("xlsx", render("xlsx", max_rows=2, details=BEFORE + AFTER)[0]); assert data_rows(g) == 2 and len(details_in(g)) == 3

def test_details_without_a_table(): assert grid_of("xlsx", render("xlsx", columns=[], rows=[], details=BEFORE)[0])[0][:2] == ["Account Name", "Mr. A B Example"]

def test_unreadable_image_is_skipped(): assert sheet(render("xlsx", images=[b"not an image"])[0])._images == []

def test_more_than_20_images_is_refused():
    with pytest.raises(RenderError) as e: render("xlsx", images=[PNG] * 21)
    assert e.value.code == "too_many_images"

@pytest.mark.parametrize("fmt", ["csv", "md"])
def test_csv_and_md_ignore_details_and_images(fmt):
    assert render(fmt, details=BEFORE, images=[PNG])[0] == render(fmt)[0]
```

`test_app.py`: POST `/render` with `images=[{"data": base64(PNG)}]` and `details` returns an xlsx with one image; `images=[{"data": "%%%"}]` is 422 `invalid_request`.

- [ ] **Step 2:** Install the module's requirements into the dev venv (`.venv/Scripts/python -m pip install -r requirements-dev.txt`), then run `.venv/Scripts/python -m pytest modules/export_xlsx -q`. Expected: new tests FAIL.
- [ ] **Step 3:** Implement the interfaces above; `app.py` passes `[d.model_dump() for d in req.details or []]` and `[p.data for p in req.images or []]`. Update the module docstring and README (layout, Pillow).
- [ ] **Step 4:** Run `.venv/Scripts/python -m pytest modules/export_xlsx contracts/tests -q`. Expected: PASS.
- [ ] **Step 5: Commit**

```bash
git add backend/modules/export_xlsx
git commit -m "feat(export_xlsx): images and details around the table in xlsx"
```

---

### Task 7: Download and Drive exports send details and images

**Status: Pending.**

**Files:**
- Modify: `backend/core/routes_export.py` (`render`, `export_job`), `backend/core/drive_worker.py` (`upload`)
- Test: `backend/tests/test_export.py`, `backend/tests/test_drive.py`

**Interfaces:**
- Consumes: `Store.get_images` (Task 4), `JobResult.details` (Task 4), export request shape (Task 2).
- Produces: `routes_export.render(registry, result, fmt, options, images: list[dict] = ()) -> bytes` — for `fmt == "xlsx"` the request body adds `"details": result.details` and `"images": [{"data": base64(i["data"])} for i in images]`; for csv/md the body is as today. `export_job` passes `store.get_images(who.client_id, job_id)` only for xlsx; `drive_worker.upload` passes `store.get_images(job.client_id, job.id)`.

- [ ] **Step 1: Write the failing tests**

```python
# test_export.py (real export module)
def test_xlsx_export_has_details_and_the_image(tmp_path):
    # done_job saved with JobResult(COLUMNS, ROWS, [], details=BEFORE, images=[{"page": 1, "format": "png", "data": PNG}])
    ws = load_workbook(io.BytesIO(client.get(f"/jobs/{job.id}/export?format=xlsx", headers=A).content)).active
    cells = [[c.value for c in r] for r in ws.iter_rows()]
    assert ["Account Name", "Mr. A B Example"] in [r[:2] for r in cells] and len(ws._images) == 1

def test_csv_export_is_table_only(tmp_path):
    assert "Mr. A B Example" not in client.get(f"/jobs/{job.id}/export?format=csv", headers=A).text

# test_drive.py
def test_drive_xlsx_has_details_and_the_image(tmp_path):
    # connect, done job with details and an image, run_drive; open the uploaded xlsx from FakeDrive
    assert "Mr. A B Example" in cells and len(ws._images) == 1
```

- [ ] **Step 2:** Run `.venv/Scripts/python -m pytest tests/test_export.py tests/test_drive.py -q`. Expected: new tests FAIL.
- [ ] **Step 3:** Implement the interface above.
- [ ] **Step 4:** Run `.venv/Scripts/python -m pytest tests -q`. Expected: PASS.
- [ ] **Step 5: Commit**

```bash
git add backend/core/routes_export.py backend/core/drive_worker.py backend/tests/test_export.py backend/tests/test_drive.py
git commit -m "feat(core): xlsx downloads and Drive saves include details and pictures"
```

---

### Task 8: `ocr_liteparse` returns pictures

**Status: Pending.**

**Files:**
- Modify: `backend/modules/ocr_liteparse/service.py` (`Engine`, `extract`, `LiteParseEngine.extract`, new `pick_images`), `backend/modules/ocr_liteparse/schemas.py`, `backend/modules/ocr_liteparse/app.py`, `backend/modules/ocr_liteparse/bench.py:47`, `backend/modules/ocr_liteparse/README.md`
- Test: `backend/modules/ocr_liteparse/tests/test_app.py`

(Ordered after the core so that a module sending pictures is never deployed against a core that would pass them to `doc_table`.)

**Interfaces:**
- Produces:
  - `Engine.extract(data, langs) -> dict` — `{"pages": [...], "images": [raw]}` (`images` may be absent); raw image `{page: int, bbox: [x0, y0, x1, y1], format: str, bytes: bytes, duplicate_of: str | None}`. `FakeEngine` in the tests returns `{"pages": [...]}`.
  - `service.pick_images(raw: list[dict], pages: list[dict]) -> tuple[list[dict], int]` — pure: drops pictures whose bbox area is over `FULL_PAGE = 0.5` of their page's `width * height`, those with `duplicate_of` set, and those whose `hashlib.sha256(bytes)` was already kept; sorts by `(page, y0, x0)`; keeps the first `MAX_IMAGES = 20` within `MAX_IMAGE_BYTES = 5 * 1024 * 1024` total raw bytes; returns `([{page, bbox, format, data: base64 str}], number dropped for the caps)`.
  - `service.extract(data, lang, engine) -> dict` — `{"pages": ..., "images": ..., "images_skipped": n}`, `images` omitted when empty and `images_skipped` omitted when 0. `app.py` returns it as is; `schemas.ExtractResult` gains `images: list[Image] | None`, `images_skipped: int | None` (`response_model_exclude_none` already drops `None`).
  - `LiteParseEngine.extract`: add `extract_images=True` to the existing `coded` pass only (with `ocr_enabled=False, extract_text_metadata=True`); map `coded.images` (`ExtractedImage`: `page`, `bbox.x/y/width/height`, `format`, `bytes`, `duplicate_of`) to raw images with `bbox = [x, y, x + width, y + height]`. The main OCR parse call is unchanged.
  - `bench.py`: `pages = service.extract(...)["pages"]`.

- [ ] **Step 1: Write the failing tests**

```python
PAGE = {"page": 1, "width": 600, "height": 800, "blocks": []}
def raw(page=1, bbox=(40, 20, 140, 60), data=b"logo", dup=None): return {"page": page, "bbox": list(bbox), "format": "png", "bytes": data, "duplicate_of": dup}

def test_full_page_picture_is_left_out(): assert service.pick_images([raw(bbox=(0, 0, 600, 800))], [PAGE]) == ([], 0)
def test_identical_pictures_are_returned_once():
    imgs, _ = service.pick_images([raw(), raw(page=2), raw(page=3, dup="p1_1")], [PAGE, {**PAGE, "page": 2}, {**PAGE, "page": 3}])
    assert len(imgs) == 1 and imgs[0]["page"] == 1 and base64.b64decode(imgs[0]["data"]) == b"logo"
def test_caps_skip_with_a_count():
    imgs, skipped = service.pick_images([raw(data=bytes([i])) for i in range(25)], [PAGE]); assert (len(imgs), skipped) == (20, 5)
    imgs, skipped = service.pick_images([raw(data=bytes([i]) * 3_000_000) for i in range(3)], [PAGE]); assert (len(imgs), skipped) == (1, 2)
def test_route_returns_images_and_omits_empty_fields():  # FakeEngine with and without images
    ...
def test_real_engine_returns_an_embedded_picture_once():   # pdf_with_image(pages=2): one 2x2 RGB image XObject drawn 40x20 pt on each page
    body = client(service.LiteParseEngine()).post("/extract", content=pdf_with_image(2)).json()
    assert len(body["images"]) == 1 and body["images"][0]["page"] == 1
def test_real_engine_blocks_are_unchanged_by_picture_extraction():  # same PDF: blocks equal those of a run with extract_images off
    ...
```

`pdf_with_image(pages: int, full_page: bool = False) -> bytes` is a test helper built like `contracts/tests/conftest.py::tiny_pdf`.

- [ ] **Step 2:** Run `.venv/Scripts/python -m pytest modules/ocr_liteparse -q`. Expected: new tests FAIL.
- [ ] **Step 3:** Implement the interfaces above. If `extract_images=True` changes the `coded` pass's text items (the blocks test or Task 10's comparison shows it), move it to a third native pass `self._parse(data, ocr_enabled=False, extract_images=True)` instead and note the extra time in the README. `# ponytail:` comment on the pass: all embedded pictures (scanned pages too) are held in memory before filtering; stream per page if memory on the 1 GB VM becomes a problem.
- [ ] **Step 4:** Run `.venv/Scripts/python -m pytest modules/ocr_liteparse contracts/tests tests -q`. Expected: PASS.
- [ ] **Step 5: Commit**

```bash
git add backend/modules/ocr_liteparse
git commit -m "feat(ocr_liteparse): return embedded pictures, filtered and capped"
```

---

### Task 9: Result screen shows the details

**Status: Pending. Changed:** the "after" details are shown below the grid, not above it (amended plan; the goal and architecture text above still say "above the grid" for the "before" details).

**Files:**
- Modify: `frontend/lib/results.ts`, `frontend/components/ResultEditor.tsx`, `frontend/app/globals.css`, `frontend/mock-core/server.mjs` (`resultOf`: a made-up `details` list), `DESIGN.md` (one line under the job view)
- Test: `frontend/tests/results.test.tsx`

**Interfaces:**
- Consumes: `/jobs/{id}/result` now has `details` (Task 4); older results may lack it.
- Produces: `export interface Detail { label: string; value: string; place: 'before' | 'after' }`; `JobResult.details?: Detail[]`.
- In `ResultEditor`, inside the `data-pane` section: the `place === 'before'` details above the toolbar and the `place === 'after'` details below the grid, matching the order in the Excel file. Each non-empty group is a native `<details className="doc-details" open>` (summaries "Document details" above and "Text after the table" below) holding a `<dl>` with one `<div><dt>{label}</dt><dd>{value}</dd></div>` per detail in the order given (an empty value renders an empty `dd`); an empty group renders nothing. Read only: no inputs. Styling with existing tokens (`--border`, `--muted-foreground`) in a two-column grid (`max-content 1fr`), per `DESIGN.md`. Tests cover both positions. No Next.js API is touched; if one is needed, read `frontend/node_modules/next/dist/docs/` first (see `frontend/AGENTS.md`).

- [ ] **Step 1: Write the failing tests**

```tsx
it('shows the document details above the grid, read only', async () => {
  fake.api.get.mockResolvedValue({ ...result(1), details: [{ label: 'Account Name', value: 'Mr. A B Example', place: 'before' }] });
  render(<Page jobId="7" />);
  const group = await screen.findByRole('group');            // <details>
  expect(within(group).getByText('Account Name')).toBeTruthy();
  expect(within(group).getByText('Mr. A B Example')).toBeTruthy();
  expect(within(group).queryByRole('textbox')).toBeNull();
});

it('shows no details section for a result without details', async () => {
  fake.api.get.mockResolvedValue(result(1));
  render(<Page jobId="7" />);
  await screen.findByRole('textbox', { name: 'Balance, row 1' });
  expect(screen.queryByText('Document details')).toBeNull();
});
```

- [ ] **Step 2:** Run `npm test -- results`. Expected: the first test FAILS.
- [ ] **Step 3:** Implement as above.
- [ ] **Step 4:** Run `npm test` and `npm run build`. Expected: all tests PASS, build succeeds.
- [ ] **Step 5: Commit**

```bash
git add frontend/lib/results.ts frontend/components/ResultEditor.tsx frontend/app/globals.css frontend/mock-core/server.mjs frontend/tests/results.test.tsx DESIGN.md
git commit -m "feat(frontend): show document details above the result grid"
```

---

### Task 10: Local regression on the 12 samples (no commit)

**Status: Pending** (manual regression on local samples; not run. Steps 4 and 5 are manual checks.)

**Files:** none in the repo; scratch only, under `scratchpad/work/details_after/`. Print counts and pass/fail only, never sample text.

- [ ] **Step 1:** Re-run Task 1's `ocr_dump.py` into `work/details_after/ocr`. Compare each page's `blocks` with `work/details_base/ocr`. Expected: identical on all 12 (pictures excluded from the comparison).
- [ ] **Step 2:** Make `tools/dump.py` take `parse(ocr)[:2]` and write `work/details_after/parse`; diff against `work/details_base/parse`. Expected: no difference on any sample.
- [ ] **Step 3:** Coverage script: for each sample, every line from `page_lines` that is not vertical margin text either lies in a used table line or matches a detail (by text; a line dropped as a repeat of an earlier page's shape counts as matched). Expected: 100% on all 12.
- [ ] **Step 4:** On the SBI sample, print the detail labels with whether their value is non-empty. Expected: account name, address, account number, CIF number, IFSC, MICR, branch and the balances each appear as a label with a non-empty value; 123 transaction rows. Tune `PAIR_TOL` in `details.py` only if this fails, then re-run Task 3's tests.
- [ ] **Step 5:** Run the full stack (`tools/launch_e2e.py` / `tools/e2e_samples.py`) and open the SBI xlsx in Excel. Expected: the bank logo appears once, the details sit above the table, a detail starting with `=` shows as text, and Excel opens it without a repair prompt.
- [ ] **Step 6:** If tuning changed code, commit it: `git commit -m "fix(doc_table): tune detail pairing tolerance"`.
