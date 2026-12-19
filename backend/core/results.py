"""The result of a job: what `GET /jobs/{id}/result` returns (frontend/lib/results.ts `JobResult`).

Revision 1 is the pipeline's output and is never overwritten; B9 adds later revisions on top.
"""
from dataclasses import asdict, dataclass


@dataclass
class JobResult:
    columns: list[dict]  # [{field, header}]
    rows: list[dict]  # {field: str | number | null}
    checks: list[dict]  # [{id, ok, message, row?, field?}]
    revision: int = 1
    edited_by_user: bool = False  # true from revision 2 (B9)

    def to_dict(self) -> dict:
        return asdict(self)
