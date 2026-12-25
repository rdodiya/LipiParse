"""B11: per-client bundles (`clients/<id>/`) and the deployment files (`deploy/`).

Runs anywhere (Windows, CI): the registry check uses stub servers; the shell script checks need a working `bash` and
are skipped without one. What these tests cannot prove (systemd, Caddy, the VM) is listed in `deploy/RUNBOOK.md`.
"""
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

from contracts.stubs import create_stub, serve_in_thread
from core.registry import load_registry
from tests.keys import FILE_KEY

REPO = Path(__file__).resolve().parents[2]
CLIENTS, DEPLOY = REPO / "clients", REPO / "deploy"
BUNDLES = sorted(p for p in CLIENTS.iterdir() if p.is_dir()) if CLIENTS.is_dir() else []
EXAMPLE, SECOND = CLIENTS / "example-client", CLIENTS / "second-example"
INSTALL = DEPLOY / "install_client.sh"
# Set by the systemd units (so the paths always match the sandbox), not by a client's core.env.
SET_BY_UNIT = {"CORE_ENV", "DATA_DIR", "MODULES_FILE", "PUBLIC_CONFIG_FILE"}


def known_config_vars() -> set[str]:
    """Every variable core/config.py reads: `env.get("X")` / `env["X"]` / `os.environ.get("X")`."""
    src = (REPO / "backend" / "core" / "config.py").read_text(encoding="utf-8")
    found = set(re.findall(r'(?:env\.get\(|env\[|environ\.get\()\s*"([A-Z][A-Z_]+)"', src))
    assert len(found) >= 14, found  # the pattern must still match how config.py is written
    return found


def env_keys(path: Path, commented: bool = False) -> set[str]:
    pattern = r"^\s*#?\s*([A-Z][A-Z_]+)=" if commented else r"^\s*([A-Z][A-Z_]+)="
    return set(re.findall(pattern, path.read_text(encoding="utf-8"), re.M))


def find_bash() -> str | None:
    for cand in (r"C:\Program Files\Git\bin\bash.exe", "bash"):  # Git Bash first: Windows' own bash.exe is the WSL launcher
        exe = shutil.which(cand) or (cand if Path(cand).is_file() else None)
        if not exe:
            continue
        try:
            if subprocess.run([exe, "-c", "echo ok"], capture_output=True, text=True, timeout=30).stdout.strip() == "ok":
                return exe
        except (OSError, subprocess.SubprocessError):
            pass
    return None


BASH = find_bash()
needs_bash = pytest.mark.skipif(BASH is None, reason="no working bash on this machine")


def test_bundles_exist_and_are_complete():
    assert EXAMPLE in BUNDLES and SECOND in BUNDLES
    for b in BUNDLES:
        for name in ("core.env.example", "service.env", "modules.yaml", "public-config.json"):
            assert (b / name).is_file(), f"{b.name} lacks {name}"
        json.loads((b / "public-config.json").read_text(encoding="utf-8"))


def test_two_clients_have_different_document_urls():
    a, b = load_registry(str(EXAMPLE / "modules.yaml")), load_registry(str(SECOND / "modules.yaml"))
    assert a.url("document.table") and b.url("document.table")
    assert a.url("document.table") != b.url("document.table")


def test_registry_reports_each_clients_own_module_independently():
    """The PRD Task 9 check: two clients use different URLs for the same module name, with no code change."""
    a, b = load_registry(str(EXAMPLE / "modules.yaml")), load_registry(str(SECOND / "modules.yaml"))
    with serve_in_thread(create_stub("document")) as url_a, serve_in_thread(create_stub("document")) as url_b:
        assert url_a != url_b
        a.modules, b.modules = {"document.table": url_a}, {"document.table": url_b}  # each client's own module, now a stub
        sa, sb = a.check()["document.table"], b.check()["document.table"]
        assert (sa.url, sa.status, sa.kind) == (url_a, "ok", "document")
        assert (sb.url, sb.status, sb.kind) == (url_b, "ok", "document")
    # Both stubs are stopped now; bring up only one again at a fresh port: the other client must report down.
    with serve_in_thread(create_stub("document")) as url_c:
        a.modules, b.modules = {"document.table": url_c}, {"document.table": url_a}  # url_a no longer listens
        assert a.check()["document.table"].status == "ok"
        assert b.check()["document.table"].status == "down"


@pytest.mark.parametrize("bundle", BUNDLES, ids=lambda p: p.name)
def test_core_env_example_uses_only_known_variables(bundle):
    known = known_config_vars()
    unknown = env_keys(bundle / "core.env.example", commented=True) - known
    assert not unknown, f"{bundle.name}/core.env.example has variables core/config.py does not read: {sorted(unknown)}"
    assert not env_keys(bundle / "core.env.example") & SET_BY_UNIT, "paths are set by the systemd unit, not core.env"


def test_example_documents_every_variable():
    """The other direction: a new variable in config.py must be added to the example file."""
    missing = known_config_vars() - SET_BY_UNIT - env_keys(EXAMPLE / "core.env.example", commented=True)
    assert not missing, f"core.env.example does not mention: {sorted(missing)}"


@pytest.mark.parametrize("bundle", BUNDLES, ids=lambda p: p.name)
def test_service_env_is_only_the_core_port(bundle):
    lines = [l.strip() for l in (bundle / "service.env").read_text(encoding="utf-8").splitlines() if l.strip() and not l.startswith("#")]
    assert len(lines) == 1 and re.fullmatch(r"CORE_PORT=\d{4,5}", lines[0]), lines


def test_clients_use_different_core_ports():
    ports = [re.search(r"CORE_PORT=(\d+)", (b / "service.env").read_text()).group(1) for b in BUNDLES]
    assert len(set(ports)) == len(ports)


def test_secrets_are_never_tracked_and_always_ignored():
    if not (REPO / ".git").exists() or not shutil.which("git"):
        pytest.skip("not a git checkout")
    tracked = subprocess.run(["git", "ls-files", "clients"], cwd=REPO, capture_output=True, text=True).stdout.split()
    assert not [t for t in tracked if t.endswith("/core.env") or "/secrets/" in t], tracked
    for path in ("clients/x/core.env", "clients/x/secrets/key.json"):
        assert subprocess.run(["git", "check-ignore", "-q", path], cwd=REPO).returncode == 0, f"{path} is not ignored"


@needs_bash
def test_install_script_parses():
    assert INSTALL.is_file()
    r = subprocess.run([BASH, "-n", "deploy/install_client.sh"], cwd=REPO, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr


FILLED = {
    "GOOGLE_CLIENT_ID": "123456789012-abcdefghijklmnop.apps.googleusercontent.com",
    "CORS_ORIGIN": "https://firm.github.io",
    "DEFAULT_CLIENT_ID": "acme",
    "ALLOWED_EMAIL_DOMAINS": "firm.test",
    "FILE_KEY": FILE_KEY,
}


def make_bundle(tmp_path: Path, **overrides) -> Path:
    """A copy of the example client with the placeholders filled in, named `acme`."""
    bundle = tmp_path / "acme"
    shutil.copytree(EXAMPLE, bundle)
    values, lines, seen = {**FILLED, **overrides}, [], set()
    for line in (bundle / "core.env.example").read_text(encoding="utf-8").splitlines():
        key = line.split("=", 1)[0].strip()
        active = "=" in line and not line.lstrip().startswith("#")
        lines.append(f"{key}={values[key]}" if active and key in values else line)
        seen.add(key if active else "")
    lines += [f"{k}={v}" for k, v in values.items() if k not in seen]  # a variable the example only mentions in a comment
    (bundle / "core.env").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return bundle


def dry_run(bundle: Path) -> subprocess.CompletedProcess:
    return subprocess.run([BASH, "deploy/install_client.sh", "--dry-run", bundle.as_posix()], cwd=REPO, capture_output=True, text=True, timeout=60)


@needs_bash
def test_dry_run_of_a_filled_bundle_prints_actions_and_touches_nothing(tmp_path):
    r = dry_run(make_bundle(tmp_path))
    assert r.returncode == 0, r.stdout + r.stderr
    for expected in ("useradd", "lipiparse-acme", "/etc/lipiparse/acme", "/opt/lipiparse", "systemctl enable", "lipiparse-retention@acme.timer", "OCR_TESSDATA"):
        assert expected in r.stdout, f"dry run does not mention {expected}"
    enabled = "\n".join(l for l in r.stdout.splitlines() if "systemctl enable" in l)
    assert "lipiparse-module@ocr_liteparse" in enabled and "policy_demo" not in enabled, "only the modules the client uses are enabled"
    lines = r.stdout.splitlines()
    convert = next(i for i, l in enumerate(lines) if "core.encrypt_files" in l)
    restart = next(i for i, l in enumerate(lines) if 'systemctl restart "lipiparse-core@' in l or "systemctl restart lipiparse-core@" in l)
    stops = [i for i, l in enumerate(lines) if "systemctl stop" in l and all(u in l for u in (
        "lipiparse-core@acme", "lipiparse-worker@acme", "lipiparse-retention@acme.timer", "lipiparse-retention@acme.service"))]
    new_code = next(i for i, l in enumerate(lines) if "backend.new" in l)
    assert stops and stops[0] < new_code, "the services stop before the code is replaced"
    assert stops[0] < convert < restart, "stop core, worker and retention, convert the files, then start the new core"
    assert "env -i" in lines[convert] and "CORE_ENV=/etc/lipiparse/acme/core.env" in lines[convert], "a clean environment: an exported FILE_KEY cannot override core.env"
    assert "runuser -u lipiparse-acme" in lines[convert], "files must end up owned by the client's service user"
    rekey = next(i for i, l in enumerate(lines) if "core.rekey_db" in l)
    assert convert < rekey < restart and "env -i" in lines[rekey] and "runuser -u lipiparse-acme" in lines[rekey]
    assert FILE_KEY not in r.stdout + r.stderr, "the key is never printed"


@needs_bash
@pytest.mark.parametrize("override,named", [
    ({"GOOGLE_CLIENT_ID": "REPLACE_ME.apps.googleusercontent.com"}, "GOOGLE_CLIENT_ID"),
    ({"CORS_ORIGIN": "https://example.invalid"}, "CORS_ORIGIN"),
    ({"CORS_ORIGIN": "http://localhost:3000"}, "CORS_ORIGIN"),
    ({"CORS_ORIGIN": "https://firm.github.io/"}, "CORS_ORIGIN"),
    ({"ALLOWED_EMAIL_DOMAINS": ""}, "ALLOWED_EMAIL_DOMAINS"),
    ({"DEFAULT_CLIENT_ID": "example-client"}, "DEFAULT_CLIENT_ID"),
    ({"DEV_LOGIN": "1"}, "DEV_LOGIN"),
    ({"TRUSTED_PROXIES": "0.0.0.0"}, "TRUSTED_PROXIES"),
    ({"ALLOWED_EMAIL_DOMAINS": "*"}, "DEMO_CLIENT_IDS"),  # a public demo whose strangers would share one workspace
    ({"ALLOWED_EMAIL_DOMAINS": "*", "DEMO_CLIENT_IDS": "other"}, "DEMO_CLIENT_IDS"),
    ({"FILE_KEY": "REPLACE_ME"}, "FILE_KEY"),
    ({"FILE_KEY": "tooshort"}, "FILE_KEY"),
    ({"FILE_KEY": ""}, "FILE_KEY"),
    ({"FILE_KEY": FILE_KEY + "," + FILE_KEY[:-2]}, "FILE_KEY"),  # a good key, then a broken one
])
def test_installer_refuses_placeholders_and_unsafe_values_before_doing_anything(tmp_path, override, named):
    r = dry_run(make_bundle(tmp_path, **override))
    assert r.returncode != 0
    assert named in r.stdout + r.stderr
    assert "useradd" not in r.stdout  # validation happens before any action is planned
    for secret in (v for v in override.values() if v and named == "FILE_KEY"):
        assert secret not in r.stdout + r.stderr, "a bad FILE_KEY is never echoed"


@needs_bash
@pytest.mark.parametrize("key", [FILE_KEY, FILE_KEY + "," + FILE_KEY, "tooshort" + FILE_KEY[8:] + "x"], ids=["good", "two", "bad"])
def test_the_key_is_not_in_a_shell_trace(tmp_path, key):
    """`sh -x` prints every variable and argument it expands: the key must only ever travel through pipes."""
    r = subprocess.run([BASH, "-x", "deploy/install_client.sh", "--dry-run", make_bundle(tmp_path, FILE_KEY=key).as_posix()],
                       cwd=REPO, capture_output=True, text=True, timeout=60)
    assert "FILE_KEY" in r.stderr or r.returncode == 0  # the trace really ran
    for part in key.split(","):
        assert part not in r.stdout + r.stderr, "FILE_KEY is in the output of a traced run"


@needs_bash
def test_installer_accepts_two_keys_for_rotation(tmp_path):
    r = dry_run(make_bundle(tmp_path, FILE_KEY=FILE_KEY + "," + FILE_KEY))
    assert r.returncode == 0, r.stdout + r.stderr


@needs_bash
def test_installer_accepts_a_public_demo_that_lists_its_tenant(tmp_path):
    r = dry_run(make_bundle(tmp_path, ALLOWED_EMAIL_DOMAINS="*", DEMO_CLIENT_IDS="x,acme"))
    assert r.returncode == 0, r.stdout + r.stderr


@needs_bash
def test_installer_refuses_the_untouched_example(tmp_path):
    bundle = tmp_path / "acme"
    shutil.copytree(EXAMPLE, bundle)
    shutil.copy(bundle / "core.env.example", bundle / "core.env")
    r = dry_run(bundle)
    assert r.returncode != 0 and "placeholder" in (r.stdout + r.stderr).lower()


@needs_bash
def test_installer_without_root_refuses_a_real_run(tmp_path):
    r = subprocess.run([BASH, "deploy/install_client.sh", make_bundle(tmp_path).as_posix()], cwd=REPO, capture_output=True, text=True, timeout=60)
    assert r.returncode != 0 and "root" in (r.stdout + r.stderr).lower()


def unit(name: str) -> str:
    return (DEPLOY / name).read_text(encoding="utf-8")


SERVICES = ["lipiparse-core@.service", "lipiparse-worker@.service", "lipiparse-module@.service", "lipiparse-retention@.service"]
HARDENING = ("NoNewPrivileges=yes", "ProtectSystem=strict", "ProtectHome=yes", "PrivateTmp=yes")


@pytest.mark.parametrize("name", SERVICES)
def test_units_are_sandboxed_limited_and_never_run_as_root(name):
    text = unit(name)
    for line in HARDENING:
        assert line in text, f"{name} lacks {line}"
    assert re.search(r"^MemoryMax=\d+M$", text, re.M), f"{name} has no MemoryMax"
    assert re.search(r"^User=lipiparse", text, re.M)
    assert "0.0.0.0" not in text
    if "retention" not in name:
        assert "Restart=on-failure" in text
    if "core@" in name or "module@" in name:
        assert "--host 127.0.0.1" in text
        assert "--no-access-log" in text  # access lines carry query strings (search terms): no document content in logs
    if "module@" not in name:
        assert re.search(r"^ReadWritePaths=/var/lib/lipiparse/%i$", text, re.M)


def test_module_dropins_have_unique_ports_and_ocr_gets_the_biggest_limit():
    drop = {p.stem: p.read_text(encoding="utf-8") for p in (DEPLOY / "modules").glob("*.conf")}
    assert set(drop) == {"ocr_liteparse", "doc_table", "export_xlsx", "policy_demo", "compare_ledger", "policy_plans"}
    ports = {m: re.search(r"PORT=(\d+)", t).group(1) for m, t in drop.items()}
    assert ports == {"ocr_liteparse": "8101", "doc_table": "8102", "export_xlsx": "8103", "policy_demo": "8104", "compare_ledger": "8105",
                     "policy_plans": "8107"}  # as in backend/README.md
    limits = {m: int(re.search(r"^MemoryMax=(\d+)M$", t, re.M).group(1)) for m, t in drop.items()}
    assert limits["ocr_liteparse"] == max(limits.values())
    assert "OCR_TESSDATA" in drop["ocr_liteparse"] and "AssertPathExists" in drop["ocr_liteparse"]
    assert "POLICY_DEMO_DB" in drop["policy_demo"]
    plans = drop["policy_plans"]
    assert "POLICY_PLANS_DB" in plans and "POLICY_PLANS_CONFIG" in plans and re.search(r"^MemoryMax=64M$", plans, re.M)
    assert "POLICY_PLANS_ADMIN_TOKEN" not in re.sub(r"(?m)^#.*$", "", plans)  # the secret is never in the repository


def test_retention_timer_is_daily_and_persistent():
    t = unit("lipiparse-retention@.timer")
    assert "OnCalendar=*-*-* " in t and "Persistent=true" in t
    exec_line = re.search(r"^ExecStart=.*$", unit("lipiparse-retention@.service"), re.M).group(0)
    assert "flock" not in exec_line and "core.retention" in exec_line  # systemd never runs one oneshot unit twice at once


def test_caddyfile_is_api_only_without_cors_and_caps_the_body():
    text = unit("Caddyfile")
    code = "\n".join(l for l in text.splitlines() if not l.strip().startswith("#"))
    assert "encode zstd gzip" in code and "reverse_proxy 127.0.0.1:8000" in code
    assert not re.search(r"access-control|cors", code, re.I), "CORS belongs to the core"
    assert "file_server" not in code  # the frontend is on GitHub Pages
    cap = int(re.search(r"max_size\s+(\d+)MB", code).group(1))
    max_mb = json.loads((EXAMPLE / "public-config.json").read_text(encoding="utf-8"))["limits"]["maxFileMb"]
    assert max_mb < cap <= 21, "the cap must cover the upload ceiling plus multipart overhead and stay under the OCR module's 20 MB"
    assert "request>uri regexp" in code  # the access log drops the query string (search terms)


def test_merged_process_fallback_keeps_the_contract(tmp_path, monkeypatch):
    """RUNBOOK step 12: doc_table, export, policy and compare in one process, each under a path prefix; the registry accepts all four."""
    import importlib.util

    monkeypatch.setenv("POLICY_DEMO_DB", str(tmp_path / "policy.db"))
    spec = importlib.util.spec_from_file_location("merged_modules", DEPLOY / "merged_modules.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    with serve_in_thread(mod.create_app()) as url:
        reg = load_registry(str(EXAMPLE / "modules.yaml"))
        reg.modules = {"document.table": f"{url}/doc_table", "export": f"{url}/export", "policy": f"{url}/policy", "compare": f"{url}/compare"}
        got = {n: (s.status, s.kind) for n, s in reg.check().items()}
    assert got == {"document.table": ("ok", "document"), "export": ("ok", "export"), "policy": ("ok", "policy"), "compare": ("ok", "compare")}


@needs_bash
def test_two_clients_shell_check():
    """deploy/test_two_clients.sh is the plan's Step 1 check; it must pass too (needs the backend venv or `python` with the requirements)."""
    r = subprocess.run([BASH, "deploy/test_two_clients.sh"], cwd=REPO, capture_output=True, text=True, timeout=120,
                       env={**os.environ, "PYTHON": Path(sys.executable).as_posix()})
    assert r.returncode == 0, r.stdout + r.stderr
