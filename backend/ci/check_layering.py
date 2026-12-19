"""Exit 1 if any file under core/ imports the modules package (PRD 8.3: the core knows nothing about modules).

    python ci/check_layering.py [core_dir]      # default: ../core, relative to this file
"""
import ast
import sys
from pathlib import Path

FORBIDDEN = "modules"


def imported_names(tree: ast.AST):
    for node in ast.walk(tree):  # ast.walk also reaches imports inside functions
        if isinstance(node, ast.Import):
            yield from (a.name for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            yield node.module
            yield from (f"{node.module}.{a.name}" for a in node.names)


def is_forbidden(name: str) -> bool:
    parts = name.split(".")
    return parts[0] == FORBIDDEN or parts[:2] == ["backend", FORBIDDEN]


def violations(core_dir: Path) -> list[str]:
    found = []
    for path in sorted(core_dir.rglob("*.py")):
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        except SyntaxError as e:
            found.append(f"{path.relative_to(core_dir)}: cannot parse ({e.msg}, line {e.lineno})")
            continue
        bad = sorted({n for n in imported_names(tree) if is_forbidden(n)})
        if bad:
            found.append(f"{path.relative_to(core_dir)}: imports {', '.join(bad)}")
    return found


def main(argv: list[str]) -> int:
    core_dir = Path(argv[1]) if len(argv) > 1 else Path(__file__).resolve().parent.parent / "core"
    if not core_dir.is_dir():
        print(f"core directory not found: {core_dir}")
        return 1
    found = violations(core_dir)
    for line in found:
        print(f"LAYERING VIOLATION {line}")
    print(f"layering: {'FAILED' if found else 'ok'} ({core_dir})")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
