"""ci/check_layering.py: core/ must never import modules/ (PRD 8.3)."""
import subprocess
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
FIXTURES = Path(__file__).resolve().parent / "fixtures"


def check(core_dir: Path | None = None) -> subprocess.CompletedProcess:
    cmd = [sys.executable, "ci/check_layering.py"] + ([str(core_dir)] if core_dir else [])
    return subprocess.run(cmd, cwd=BACKEND, capture_output=True, text=True)


def test_check_layering_fails_when_core_imports_modules():
    result = check(FIXTURES / "layering_bad")
    assert result.returncode == 1
    for name in ("import_plain.py", "import_from.py", "import_from_package.py", "import_nested.py"):
        assert name in result.stdout


def test_check_layering_passes_on_clean_core():
    result = check(FIXTURES / "layering_good")
    assert result.returncode == 0, result.stdout


def test_real_core_has_no_module_imports():
    result = check()
    assert result.returncode == 0, result.stdout
