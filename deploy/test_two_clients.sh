#!/bin/sh
# Plan B11, Step 1: two client bundles point `document.table` at different URLs and the core registry reports each.
# Starts two document stubs, points each bundle's modules.yaml at its own stub, loads them with core.registry,
# then stops one stub: that client must go `down` while the other stays `ok`.
#
#   sh deploy/test_two_clients.sh            (PYTHON=<interpreter> to override; default: backend/.venv, then python3)
set -eu

root=$(cd "$(dirname "$0")/.." && pwd)
cd "$root/backend"

py=${PYTHON:-}
if [ -z "$py" ]; then
  for c in .venv/bin/python .venv/Scripts/python.exe; do
    [ -x "$c" ] && py=$c && break
  done
fi
py=${py:-python3}

tmp=$(mktemp -d)
pid_a=""
pid_b=""

# Stop a background stub. Git Bash on Windows needs taskkill: the venv's python.exe is a launcher with a child process.
stop() {
  [ -n "$1" ] || return 0
  win=$(cat "/proc/$1/winpid" 2>/dev/null || true)
  if [ -n "$win" ] && command -v taskkill >/dev/null 2>&1; then
    taskkill //F //T //PID "$win" >/dev/null 2>&1 || true
  else
    kill "$1" 2>/dev/null || true
  fi
}
trap 'stop "$pid_a"; stop "$pid_b"; rm -rf "$tmp"' EXIT

port_a=${PORT_A:-18102}
port_b=${PORT_B:-18105}
"$py" -m contracts.stubs --kind document --port "$port_a" >"$tmp/stub_a.log" 2>&1 &
pid_a=$!
"$py" -m contracts.stubs --kind document --port "$port_b" >"$tmp/stub_b.log" 2>&1 &
pid_b=$!

# Each client's own modules.yaml, with only its document.table URL pointed at its stub.
sed "s#^\( *document\.table:\).*#\1 http://127.0.0.1:$port_a#" "$root/clients/example-client/modules.yaml" >"$tmp/a.yaml"
sed "s#^\( *document\.table:\).*#\1 http://127.0.0.1:$port_b#" "$root/clients/second-example/modules.yaml" >"$tmp/b.yaml"
# The bundles themselves must differ before the rewrite (that is the point of the check).
if cmp -s "$root/clients/example-client/modules.yaml" "$root/clients/second-example/modules.yaml"; then
  echo "FAIL: both clients have the same modules.yaml" >&2
  exit 1
fi

"$py" - "$tmp/a.yaml" "$tmp/b.yaml" "$port_a" "$port_b" <<'EOF'
import sys, time
from core.registry import load_registry

a_file, b_file, port_a, port_b = sys.argv[1:]
a, b = load_registry(a_file), load_registry(b_file)
for r in (a, b):
    r.modules = {"document.table": r.modules["document.table"]}  # only the module under test

def wait(reg):
    for _ in range(100):
        if reg.check()["document.table"].status == "ok":
            return
        time.sleep(0.1)

wait(a), wait(b)
sa, sb = a.check()["document.table"], b.check()["document.table"]
assert sa.url == f"http://127.0.0.1:{port_a}" and sa.status == "ok", sa
assert sb.url == f"http://127.0.0.1:{port_b}" and sb.status == "ok", sb
assert sa.url != sb.url
print("both clients report their own document.table:", sa.url, sb.url)
EOF

stop "$pid_b"
pid_b=""
sleep 1
"$py" - "$tmp/a.yaml" "$tmp/b.yaml" <<'EOF'
import sys
from core.registry import load_registry

a, b = load_registry(sys.argv[1]), load_registry(sys.argv[2])
for r in (a, b):
    r.modules = {"document.table": r.modules["document.table"]}
sa, sb = a.check()["document.table"], b.check()["document.table"]
assert (sa.status, sb.status) == ("ok", "down"), (sa.status, sb.status)
print("stopping one client's module leaves the other client ok")
EOF
echo "PASS: two clients, two document.table URLs"
