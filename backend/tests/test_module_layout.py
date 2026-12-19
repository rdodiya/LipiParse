"""Every module has the same layout (backend/README.md, "Module structure"). Applies to modules/_template too."""
from pathlib import Path

import pytest
import yaml

from contracts import CONTRACT_VERSION, KINDS

MODULES = Path(__file__).resolve().parent.parent / "modules"
FILES = ["__init__.py", "app.py", "service.py", "schemas.py", "manifest.yaml", "requirements.txt", "README.md"]
DIRS = sorted(p for p in MODULES.iterdir() if p.is_dir() and not p.name.startswith("__"))


def test_there_is_at_least_the_template():
    assert MODULES / "_template" in DIRS


@pytest.mark.parametrize("module", DIRS, ids=lambda p: p.name)
def test_module_has_the_standard_layout(module):
    missing = [f for f in FILES if not (module / f).is_file()]
    assert not missing, f"{module.name} is missing {missing}"
    assert (module / "tests").is_dir() and list((module / "tests").glob("test_*.py")), f"{module.name} needs tests/test_*.py"


@pytest.mark.parametrize("module", DIRS, ids=lambda p: p.name)
def test_manifest_yaml_matches_the_contract(module):
    manifest = yaml.safe_load((module / "manifest.yaml").read_text(encoding="utf-8"))
    assert manifest["contract_version"] == CONTRACT_VERSION
    assert manifest["kind"] in KINDS
