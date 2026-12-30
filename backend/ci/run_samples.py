"""Run local sample statements (PDFs in backend/samples/) through the real extraction path, in this process, and print a
markdown report: ocr_liteparse `extract` then doc_table `parse` (the chain core/pipeline.py runs over HTTP).

    python ci/run_samples.py [samples_dir] [--out report.md]      # run from backend/; default dir: backend/samples

The samples are third-party files kept out of git (see .gitignore): with none, this says so and exits 0. Per file: pages,
whether a table was found, rows, columns, how many dates and amounts parse, whether a balance column follows its debit and
credit (or amount) column, and suspicious rows (no date, no amount, a repeated header, footer text). A locked PDF is
recorded as `locked` and skipped. This reports; it judges nothing (that is the reader's triage).
"""
import logging
import re
import sys
import time
from pathlib import Path

logging.getLogger("pypdf").setLevel(logging.CRITICAL)  # damaged samples make pypdf print one line per object
BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND))

HEAD = {
    "date": re.compile(r"date", re.I),
    "balance": re.compile(r"balance|\bbal\b", re.I),
    "debit": re.compile(r"debit|withdraw|paid out|money out|\bdr\b|payments?", re.I),
    "credit": re.compile(r"credit|deposit|paid in|money in|\bcr\b|receipts?", re.I),
    "amount": re.compile(r"amount", re.I),
}
FOOTER = re.compile(r"page\s*\d|\bof\s+\d+\s*$|statement (?:period|generated|date)|disclaimer|end of statement|"
                    r"this is a computer|registered office|terms and conditions|customer care|toll free|continued", re.I)


def number(text: str, balance: bool = False) -> float | None:
    """A printed amount as a float: (980.50), -1,200.00, R27 333.78, 300.00 Dr (negative only in a balance), 13.53+."""
    s = str(text).strip()
    m = re.search(r"\d[\d,\s]*(?:\.\d+)?|\.\d+", s)
    if not m:
        return None
    value = float(re.sub(r"[,\s]", "", m[0]))
    before, after = s[:m.start()], s[m.end():]
    if "(" in before or "-" in before or after.strip().startswith("-") or (balance and re.search(r"\bdr\b", after, re.I)):
        value = -value
    return value


def pick(columns: list[dict]) -> dict[str, int | None]:
    found = {}
    for k, p in HEAD.items():
        hits = [i for i, c in enumerate(columns) if p.search(c["header"])]
        found[k] = (hits[-1] if k == "balance" else hits[0]) if hits else None
    if found["date"] is None and columns:
        found["date"] = 0
    return found


def balance_check(rows: list[dict], columns: list[dict], idx: dict) -> str:
    """Share of consecutive rows where balance moves by credit - debit (or by the amount, either sign). Oldest-first and
    newest-first are both tried; the better one counts. '-' when there is no balance or nothing to compare."""
    b = idx["balance"]
    if b is None:
        return "-"
    f = [c["field"] for c in columns]

    def cell(row, i, bal=False):
        return number(row[f[i]], bal) if i is not None and row[f[i]].strip() else None
    two = idx["debit"] is not None and idx["credit"] is not None and idx["debit"] != idx["credit"] and idx["debit"] != b
    one = idx["amount"] if idx["amount"] not in (None, b) else None
    if not two and one is None:
        return "no debit/credit"
    pairs = []  # (balance, signed move that led to it); debit and credit are compared by size, so a statement that prints
    for row in rows:  # money out as -3.49, or whose headers are swapped, still checks
        bal = cell(row, b, True)
        if bal is None:
            continue
        if two:
            d, c = cell(row, idx["debit"]), cell(row, idx["credit"])
            pairs.append((bal, None if d is None and c is None else abs(c or 0) - abs(d or 0)))
        else:
            a = cell(row, one)
            pairs.append((bal, None if a is None else abs(a)))
    best = (0, 0)
    for order in (pairs, pairs[::-1]):  # oldest first, or newest first
        for sign in (1, -1) if two else (1,):  # credit - debit, or the headers the other way round
            good = total = 0
            for (pb, _), (cb, move) in zip(order, order[1:]):
                if move is None:
                    continue
                total += 1
                good += abs((cb - pb) - sign * move) < 0.015 if two else abs(abs(cb - pb) - move) < 0.015
            if total and (best[1] == 0 or good / total > best[0] / best[1]):
                best = (good, total)
    return f"{best[0]}/{best[1]}" if best[1] else "-"


def table_stats(columns: list[dict], rows: list[dict]) -> dict:
    idx = pick(columns)
    f = [c["field"] for c in columns]
    from modules.doc_table import service as t
    d_i = idx["date"]
    dated = [bool(d_i is not None and t.DATE.match(r[f[d_i]]) and r[f[d_i]].strip()) for r in rows]
    amt_cols = [i for k in ("debit", "credit", "amount", "balance") if (i := idx[k]) is not None]
    amt_cols = sorted(set(amt_cols)) or [i for i in range(len(f)) if i != d_i]
    has_amount = [any(number(r[f[i]]) is not None and t.AMOUNT.fullmatch(r[f[i]].strip() or "x") for i in amt_cols) for r in rows]
    heads = [c["header"].lower().replace(" ", "") for c in columns]
    flags: dict[str, list[int]] = {"no date": [], "no amount": [], "header row": [], "footer-like": []}
    mostly_dated = sum(dated) >= 0.5 * max(len(rows), 1)
    for n, r in enumerate(rows):
        vals = [str(r[x]).strip() for x in f]
        text = " ".join(vals)
        if mostly_dated and not dated[n]:
            flags["no date"].append(n)
        if not has_amount[n]:
            flags["no amount"].append(n)
        if sum(v.lower().replace(" ", "") == h for v, h in zip(vals, heads) if h) >= max(2, len([h for h in heads if h]) // 2):
            flags["header row"].append(n)
        if FOOTER.search(text):
            flags["footer-like"].append(n)
    return {"idx": idx, "dated": sum(dated), "amounts": sum(has_amount), "flags": flags, "balance": balance_check(rows, columns, idx)}


def run(path: Path) -> dict:
    from modules.doc_table import service as table
    from modules.doc_table.schemas import Ocr
    from modules.ocr_liteparse import service as ocr
    out = {"file": path.name, "status": "ok", "pages": 0, "blocks": 0, "ocr": False, "columns": [], "rows": [], "details": 0, "secs": 0.0}
    start = time.time()
    try:
        extracted = ocr.extract(path.read_bytes(), None, ocr.LiteParseEngine())
    except ocr.ExtractError as e:
        out["status"] = "locked" if e.code == "password_required" else f"extract error: {e.code}"
        return out
    except Exception as e:  # a sample that crashes the reader is a finding, not a reason to stop the run
        out["status"] = f"extract crash: {type(e).__name__}: {str(e)[:80]}"
        return out
    pages = extracted["pages"]
    out.update(pages=len(pages), blocks=sum(len(p["blocks"]) for p in pages),
               ocr=any("confidence" in b for p in pages for b in p["blocks"]))
    try:
        columns, rows, details = table.parse(Ocr.model_validate({"pages": pages}))
    except Exception as e:
        out["status"] = f"parse error: {getattr(e, 'code', type(e).__name__)}"
        return out
    out.update(columns=columns, rows=rows, details=len(details), secs=round(time.time() - start, 1))
    out["status"] = "table" if columns and rows else "no table"
    if rows:
        out["stats"] = table_stats(columns, rows)
    return out


def report(results: list[dict]) -> str:
    lines = ["| file | status | pages | ocr | rows | columns | dates | amounts | balance ok | flags |", "|---|---|---|---|---|---|---|---|---|---|"]
    notes = []
    for r in results:
        s = r.get("stats")
        rows = len(r["rows"])
        if s:
            flags = ", ".join(f"{k} {len(v)}" for k, v in s["flags"].items() if v) or "-"
            cols = " / ".join(c["header"] or "?" for c in r["columns"])
            lines.append(f"| {r['file']} | {r['status']} | {r['pages']} | {'y' if r['ocr'] else ''} | {rows} | {cols} | {s['dated']}/{rows} | "
                         f"{s['amounts']}/{rows} | {s['balance']} | {flags} |")
            for k, v in s["flags"].items():
                if v:
                    notes.append(f"- **{r['file']}** {k}: " + "; ".join(" | ".join(str(x)[:30] for x in r["rows"][n].values() if str(x).strip()) for n in v[:3]))
        else:
            lines.append(f"| {r['file']} | {r['status']} | {r['pages']} | {'y' if r['ocr'] else ''} | 0 | | | | | |")
    return "\n".join(lines + ["", "Flagged rows (first 3 each):", *notes])


def main(argv: list[str]) -> int:
    out = None
    if "--out" in argv:
        i = argv.index("--out")
        out = Path(argv[i + 1])
        argv = argv[:i] + argv[i + 2:]
    folder = Path(argv[0]) if argv else BACKEND / "samples"
    pdfs = sorted(folder.glob("*.pdf")) if folder.is_dir() else []
    if not pdfs:
        print(f"No sample PDFs in {folder}. Put local test statements there (the folder is git-ignored) and run again.")
        return 0
    results = []
    for p in pdfs:
        print(f"... {p.name}", file=sys.stderr, flush=True)
        results.append(run(p))
    text = report(results)
    print(text)
    if out:
        out.write_text(text, encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
