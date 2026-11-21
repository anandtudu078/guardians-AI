#!/usr/bin/env python
"""Cross-platform task runner so `make` is optional.

Git Bash on Windows has no `make` by default, so every documented task lives
here and the Makefile just delegates. Run `python scripts/dev.py help`.
"""

import argparse
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
FRONTEND = ROOT / "frontend"
PYTHON = sys.executable
PG_URL = "postgresql+psycopg://guardians:guardians@127.0.0.1:5433/guardians_test"


def _npm() -> str:
    return shutil.which("npm") or "npm"


def shell(command: str, cwd: Path = ROOT, env: dict | None = None) -> int:
    print(f"\n$ {command}", flush=True)
    return subprocess.call(command, cwd=str(cwd), env=env, shell=True)


def python(*args: str, cwd: Path = ROOT, env: dict | None = None) -> int:
    return shell(" ".join([f'"{PYTHON}"', *args]), cwd=cwd, env=env)


def npm_run(script: str, cwd: Path = FRONTEND) -> int:
    return shell(f'"{_npm()}" run {script}', cwd=cwd)


def run_steps(steps) -> int:
    for step in steps:
        if step() != 0:
            return 1
    return 0


def doctor() -> int:
    return python(str(BACKEND / "scripts" / "doctor.py"))


def test() -> int:
    return run_steps(
        [
            lambda: python("-m", "pytest", "-q", cwd=BACKEND),
            lambda: npm_run("test"),
        ]
    )


def test_pg() -> int:
    if shutil.which("docker") is None:
        print("Docker is required for `test-pg`.")
        return 1
    if shell("docker compose up -d --wait db") != 0:
        return 1
    env = {**os.environ, "DATABASE_URL": PG_URL}
    return python("-m", "pytest", "-q", "tests/test_postgres_smoke.py", cwd=BACKEND, env=env)


def lint() -> int:
    return run_steps(
        [
            lambda: python("-m", "ruff", "check", "backend", "scripts"),
            lambda: npm_run("lint"),
        ]
    )


def format_backend() -> int:
    return python("-m", "ruff", "format", ".", cwd=BACKEND)


def typecheck() -> int:
    return shell(f'"{_npm()}" exec -- tsc --noEmit', cwd=FRONTEND)


def build() -> int:
    return npm_run("build")


def check() -> int:
    return run_steps([lint, typecheck, test, build])


def dev() -> int:
    api = subprocess.Popen(
        f'"{PYTHON}" -m uvicorn app.main:app --reload --port 8000',
        cwd=str(BACKEND),
        shell=True,
    )
    web = subprocess.Popen(f'"{_npm()}" run dev', cwd=str(FRONTEND), shell=True)
    processes = [api, web]
    print("\nGateway: http://127.0.0.1:8000  Console: http://localhost:3000\n", flush=True)
    try:
        while True:
            for process in processes:
                if process.poll() is not None:
                    return process.returncode or 0
            time.sleep(0.5)
    except KeyboardInterrupt:
        return 0
    finally:
        for process in processes:
            if process.poll() is None:
                process.terminate()


TASKS = {
    "doctor": doctor,
    "dev": dev,
    "test": test,
    "test-pg": test_pg,
    "lint": lint,
    "format": format_backend,
    "typecheck": typecheck,
    "build": build,
    "check": check,
}


def main() -> int:
    parser = argparse.ArgumentParser(description="Guardians AI task runner")
    parser.add_argument("task", choices=sorted(TASKS) + ["help"], nargs="?", default="help")
    args = parser.parse_args()
    if args.task == "help":
        print("Tasks:")
        for name in sorted(TASKS):
            print(f"  {name}")
        return 0
    return TASKS[args.task]()


if __name__ == "__main__":
    sys.exit(main())
