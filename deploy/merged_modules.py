"""Fallback when separate module processes do not fit in 1 GB: the low-use modules in ONE process (deploy/RUNBOOK.md, step 12).

Each module keeps its contract unchanged and is served under its own path prefix, so `/doc_table/health`,
`/export/manifest`, `/policy/authorize`, `/compare/compare` ... exist. In modules.yaml the URLs gain that prefix:
`document.table: http://127.0.0.1:8109/doc_table`. The core joins `<url>/<path>`, so it needs no change.
The OCR module stays its own process (its memory limit is the point of the exercise).
"""
from starlette.applications import Starlette
from starlette.routing import Mount

from modules.compare_ledger.app import create_app as compare_ledger
from modules.doc_table.app import create_app as doc_table
from modules.export_xlsx.app import create_app as export_xlsx
from modules.policy_demo.app import create_app as policy_demo


def create_app() -> Starlette:
    return Starlette(routes=[Mount("/doc_table", doc_table()), Mount("/export", export_xlsx()), Mount("/policy", policy_demo()),
                                Mount("/compare", compare_ledger())])
