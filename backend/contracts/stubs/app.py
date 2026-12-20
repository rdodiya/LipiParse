"""One FastAPI stub per kind. Requests are validated against the kind's OpenAPI file, so the stub cannot drift from it.

`broken=` produces the variants the contract suite must reject:
  no_manifest      GET /manifest does not exist
  bad_error_shape  errors look like FastAPI's default {"detail": ...}
  wrong_version    manifest says contract_version ca-extract/9
"""
import csv
import io
import zipfile

import jsonschema
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from starlette.exceptions import HTTPException

from .. import CONTRACT_VERSION, load_spec, schema_for

BROKEN = ("no_manifest", "bad_error_shape", "wrong_version")

MANIFESTS = {
    "ocr": ("stub_ocr", ["en", "hi", "gu"]),
    "document": ("stub_document", ["table"]),
    "export": ("stub_export", ["xlsx", "csv", "md"]),
    "policy": ("stub_policy", ["scan", "export", "compare"]),
    "compare": ("stub_compare", ["ledger"]),
}


class ContractError(Exception):
    def __init__(self, code: str, message: str, status: int = 400, retryable: bool = False):
        self.code, self.message, self.status, self.retryable = code, message, status, retryable


def create_stub(kind: str, broken: str | None = None) -> FastAPI:
    app = FastAPI(title=f"stub {kind}")
    spec = load_spec(kind)

    def body_of(name: str, payload):
        try:
            jsonschema.validate(payload, schema_for(spec, name))
        except jsonschema.ValidationError as e:
            raise ContractError("invalid_request", f"request does not match {name}: {e.message[:120]}", 422)
        return payload

    @app.exception_handler(ContractError)
    async def contract_error(_: Request, e: ContractError):
        if broken == "bad_error_shape":
            return JSONResponse({"detail": e.message}, status_code=e.status)
        return JSONResponse({"code": e.code, "message": e.message, "retryable": e.retryable}, status_code=e.status)

    @app.exception_handler(RequestValidationError)
    async def validation_error(_: Request, e: RequestValidationError):
        return await contract_error(_, ContractError("invalid_request", "request body is not valid JSON", 422))

    @app.exception_handler(HTTPException)
    async def http_error(_: Request, e: HTTPException):
        return await contract_error(_, ContractError("not_found" if e.status_code == 404 else "http_error", str(e.detail), e.status_code))

    async def json_body(request: Request):
        try:
            return await request.json()
        except ValueError:
            raise ContractError("invalid_request", "request body is not valid JSON", 422)

    @app.get("/health")
    def health():
        return {"status": "ok"}

    if broken != "no_manifest":
        @app.get("/manifest")
        def manifest():
            name, capabilities = MANIFESTS[kind]
            return {"name": name, "kind": kind, "version": "0.0.0-stub",
                    "contract_version": "ca-extract/9" if broken == "wrong_version" else CONTRACT_VERSION,
                    "capabilities": capabilities}

    ROUTES[kind](app, body_of, json_body)
    return app


# ---- ocr -------------------------------------------------------------------------------------------------------

def ocr_routes(app, body_of, json_body):
    @app.post("/extract")
    async def extract(request: Request, lang: str | None = None):
        data = await request.body()
        if not data:
            raise ContractError("empty_file", "no file bytes received")
        if not (data.startswith(b"%PDF") or data.startswith((b"\x89PNG", b"\xff\xd8\xff"))):
            raise ContractError("corrupt_file", "the file is not a readable PDF or image")
        return {"pages": [{"page": 1, "width": 200, "height": 200, "blocks": [{"text": "Hello", "bbox": [20, 88, 60, 100], "confidence": 0.99}]}]}


# ---- document --------------------------------------------------------------------------------------------------

def document_routes(app, body_of, json_body):
    @app.post("/parse")
    async def parse(request: Request):
        req = body_of("ParseRequest", await json_body(request))
        if req["document_type"] != "table":
            raise ContractError("unsupported_document_type", f"document type {req['document_type']!r} is not supported", 422)
        # ponytail: stub groups blocks into rows by their top coordinate; the first row is the header.
        blocks = [b for p in req["ocr"]["pages"] for b in p.get("blocks", [])]
        lines: dict[float, list[dict]] = {}
        for b in blocks:
            lines.setdefault(b["bbox"][1], []).append(b)
        table = [[b["text"] for b in sorted(line, key=lambda b: b["bbox"][0])] for _, line in sorted(lines.items())]
        header, body = (table[0], table[1:]) if table else ([], [])
        fields = [f"c{i + 1}" for i in range(len(header))]
        return {"columns": [{"field": f, "header": h} for f, h in zip(fields, header)],
                "rows": [dict(zip(fields, r)) for r in body]}

    @app.post("/validate")
    async def validate(request: Request):
        req = body_of("ValidateRequest", await json_body(request))
        width = len(req["columns"])
        checks = [{"id": "not-empty", "ok": bool(req["rows"]), "message": "table has rows" if req["rows"] else "table has no rows"}]
        checks += [{"id": f"ragged-{i + 1}", "ok": len(r) == width, "message": f"row {i + 1} has {len(r)} of {width} cells", "row": i}
                   for i, r in enumerate(req["rows"]) if len(r) != width]
        return {"checks": checks}


# ---- export ----------------------------------------------------------------------------------------------------

def export_routes(app, body_of, json_body):
    @app.post("/render")
    async def render(request: Request):
        req = body_of("RenderRequest", await json_body(request))
        options = req.get("options") or {}
        rows = req["rows"][: options["max_rows"]] if "max_rows" in options else req["rows"]
        headers = [c["header"] for c in req["columns"]]
        cells = [[r.get(c["field"], "") if r.get(c["field"]) is not None else "" for c in req["columns"]] for r in rows]
        fmt = req["format"]
        if fmt == "csv":
            out = io.StringIO()
            csv.writer(out, lineterminator="\n").writerows([headers, *cells])
            return Response(out.getvalue(), media_type="text/csv")
        if fmt == "md":
            lines = ["| " + " | ".join(headers) + " |", "| " + " | ".join("---" for _ in headers) + " |"]
            lines += ["| " + " | ".join(str(c) for c in row) + " |" for row in cells]
            return Response("\n".join(lines) + "\n", media_type="text/markdown")
        if fmt == "xlsx":
            # ponytail: a zip with a marker, not a real workbook; the real module uses openpyxl.
            buf = io.BytesIO()
            with zipfile.ZipFile(buf, "w") as z:
                z.writestr("stub.txt", "stub workbook")
            return Response(buf.getvalue(), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        raise ContractError("unsupported_format", f"format {fmt!r} is not supported", 422)


# ---- policy ----------------------------------------------------------------------------------------------------

def policy_routes(app, body_of, json_body):
    @app.post("/authorize")
    async def authorize(request: Request):
        body_of("AuthorizeRequest", await json_body(request))
        return {"allow": True, "reason": None, "limits": {}}

    @app.post("/usage")
    async def usage(request: Request):
        body_of("UsageRequest", await json_body(request))
        return {"ok": True}

    @app.get("/balance")
    def balance(client_id: str, user_id: str):
        return {}  # nothing to report; the route is optional in the contract


# ---- compare ---------------------------------------------------------------------------------------------------

def compare_routes(app, body_of, json_body):
    @app.post("/compare")
    async def compare(request: Request):
        req = body_of("CompareRequest", await json_body(request))
        rows_1, rows_2 = list(req["ledger_1"]["rows"]), list(req["ledger_2"]["rows"])
        matched, differs = [], []
        for r1 in list(rows_1):  # exact date and amount first
            hit = next((r2 for r2 in rows_2 if (r2["date"], r2.get("amount")) == (r1["date"], r1.get("amount"))), None)
            if hit:
                rows_1.remove(r1), rows_2.remove(hit), matched.append({"ledger_1": r1, "ledger_2": hit})
        for r1 in list(rows_1):  # then same date and narration, different amount
            hit = next((r2 for r2 in rows_2 if r2["date"] == r1["date"] and r1.get("narration") and r2.get("narration") == r1["narration"]), None)
            if hit:
                rows_1.remove(r1), rows_2.remove(hit), differs.append({"ledger_1": r1, "ledger_2": hit})
        p1, p2 = req["ledger_1"].get("period"), req["ledger_2"].get("period")
        warnings = [{"code": "period_mismatch", "message": "the two ledgers cover different periods"}] if p1 and p2 and p1 != p2 else []
        return {"matched": matched, "only_in_1": rows_1, "only_in_2": rows_2, "amount_differs": differs, "warnings": warnings}


ROUTES = {"ocr": ocr_routes, "document": document_routes, "export": export_routes, "policy": policy_routes, "compare": compare_routes}
