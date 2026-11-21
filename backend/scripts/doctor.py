#!/usr/bin/env python
"""Pre-flight environment checks for local Guardians development.

The most common local failure is a silent database outage: the gateway starts,
`/health` answers 503, and nothing explains why. This script validates the
parts a developer can fix and points at the Supabase pooler host when the
direct database host is only reachable over an unavailable IPv6 route.

Run with `make doctor` from the repository root.
"""

import re
import shutil
import socket
import subprocess
import sys
from pathlib import Path
from typing import Dict, List, Tuple
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[2]
EXPECTED_PYTHON = "3.12"
MIN_NODE_MAJOR = 20

BACKEND_REQUIRED = ("DATABASE_URL", "GATEWAY_API_KEY")
FRONTEND_REQUIRED = (
    "NEXT_PUBLIC_SUPABASE_URL",
    "NEXT_PUBLIC_SUPABASE_ANON_KEY",
    "GATEWAY_API_KEY",
    "OPERATOR_EMAILS",
)

results: List[Tuple[str, str]] = []


def ok(message: str) -> None:
    results.append(("PASS", message))


def warn(message: str) -> None:
    results.append(("WARN", message))


def fail(message: str) -> None:
    results.append(("FAIL", message))


def read_env(path: Path) -> Dict[str, str]:
    """Parse a dotenv file without depending on the app's virtualenv."""
    values: Dict[str, str] = {}
    if not path.exists():
        return values
    for raw_line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip().strip("\"'")
    return values


def check_python() -> None:
    actual = f"{sys.version_info.major}.{sys.version_info.minor}"
    if actual == EXPECTED_PYTHON:
        ok(f"Python {actual} matches runtime.txt")
    else:
        warn(
            f"Python {actual} is active; deployments pin {EXPECTED_PYTHON}. "
            "Use the interpreter from .python-version to match production."
        )


def check_node() -> None:
    node = shutil.which("node")
    if not node:
        fail("Node.js is not installed; the frontend needs Node 20 or newer.")
        return
    try:
        version = subprocess.run(
            [node, "--version"], capture_output=True, text=True, timeout=10
        ).stdout.strip()
    except Exception:
        warn("Could not determine the Node.js version.")
        return
    major = re.sub(r"\D", "", version.split(".")[0])
    if major and int(major) >= MIN_NODE_MAJOR:
        ok(f"Node.js {version} is supported")
    else:
        fail(f"Node.js {version} is older than {MIN_NODE_MAJOR}.")


def check_env_file(path: Path, required: Tuple[str, ...], label: str) -> Dict[str, str]:
    if not path.exists():
        fail(f"{label} is missing. Create it from {path.name}.example.")
        return {}
    values = read_env(path)
    missing = [key for key in required if not values.get(key)]
    if missing:
        fail(f"{label} is missing values for: {', '.join(missing)}")
    else:
        ok(f"{label} defines all required keys")
    if values.get("GATEWAY_API_KEY", "").startswith("replace-"):
        warn("GATEWAY_API_KEY is still the example placeholder")
    return values


def check_dependencies() -> None:
    if (ROOT / ".venv").exists():
        ok("Python virtualenv found at .venv")
    else:
        warn("No .venv at the repo root; activate the backend virtualenv first.")
    if (ROOT / "frontend" / "node_modules").exists():
        ok("Frontend dependencies are installed")
    else:
        fail("frontend/node_modules is missing; run `npm --prefix frontend install`.")


def probe_database(database_url: str) -> None:
    parsed = urlparse(database_url.replace("postgresql+psycopg://", "postgresql://", 1))
    host = parsed.hostname
    port = parsed.port or 5432
    if not host:
        fail("DATABASE_URL does not contain a host.")
        return

    try:
        addresses = socket.getaddrinfo(host, port, proto=socket.IPPROTO_TCP)
    except socket.gaierror as exc:
        fail(f"Cannot resolve database host '{host}': {exc}")
        return

    families = {family for family, *_ in addresses}
    has_ipv4 = socket.AF_INET in families
    has_ipv6 = socket.AF_INET6 in families

    try:
        connection = socket.create_connection((host, port), timeout=5)
        connection.close()
    except OSError as exc:
        fail(f"Cannot reach PostgreSQL at {host}:{port} ({exc})")
        if has_ipv6 and not has_ipv4:
            warn(
                "This host resolves to IPv6 only. Use the Supabase pooler host "
                "(port 6543), which is reachable over IPv4."
            )
        return

    ok(f"PostgreSQL is reachable at {host}:{port}")


def check_configuration() -> None:
    backend_env = check_env_file(
        ROOT / "backend" / ".env", BACKEND_REQUIRED, "backend/.env"
    )
    check_env_file(
        ROOT / "frontend" / ".env.local", FRONTEND_REQUIRED, "frontend/.env.local"
    )

    database_url = backend_env.get("DATABASE_URL", "")
    if database_url:
        probe_database(database_url)


def main() -> int:
    print("Guardians environment check\n")
    check_python()
    check_node()
    check_dependencies()
    check_configuration()

    width = max(len(status) for status, _ in results)
    for status, message in results:
        print(f"[{status:<{width}}] {message}")

    failures = sum(1 for status, _ in results if status == "FAIL")
    warnings = sum(1 for status, _ in results if status == "WARN")
    print(f"\n{failures} failure(s), {warnings} warning(s)")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
