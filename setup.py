#!/usr/bin/env python3
"""Bootstrap script: makes sure `uv` and `just` are installed, then runs `just setup`.

This is a plain script, not a setuptools config (the build uses pyproject.toml).
Usage:  python3 setup.py
"""

from __future__ import annotations

import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
LOCAL_BIN = Path.home() / ".local" / "bin"


def log(msg: str) -> None:
    print(f"[bootstrap] {msg}", flush=True)


def run(cmd: list[str] | str, shell: bool = False) -> None:
    log(f"$ {cmd if isinstance(cmd, str) else ' '.join(cmd)}")
    subprocess.run(cmd, check=True, shell=shell, cwd=ROOT)


def find(tool: str) -> str | None:
    # Freshly installed tools land in ~/.local/bin, which may not be on PATH yet.
    os.environ["PATH"] = f"{LOCAL_BIN}{os.pathsep}{os.environ.get('PATH', '')}"
    return shutil.which(tool)


def ensure_uv() -> str:
    uv = find("uv")
    if uv:
        log(f"uv found at {uv}")
        return uv
    log("uv not found, installing with the official installer")
    if platform.system() == "Windows":
        run(
            'powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"',
            shell=True,
        )
    else:
        run("curl -LsSf https://astral.sh/uv/install.sh | sh", shell=True)
    uv = find("uv")
    if not uv:
        sys.exit("uv install failed. See https://docs.astral.sh/uv/getting-started/installation/")
    return uv


def ensure_just(uv: str) -> str:
    just = find("just")
    if just:
        log(f"just found at {just}")
        return just
    log("just not found, installing it as a uv tool (PyPI package rust-just)")
    run([uv, "tool", "install", "rust-just"])
    just = find("just")
    if not just:
        sys.exit("just install failed. See https://just.systems/man/en/packages.html")
    return just


def main() -> None:
    if sys.version_info < (3, 9):  # noqa: UP036 - runs on system Python, before uv
        sys.exit("Python 3.9+ is needed to run this bootstrap script.")
    uv = ensure_uv()
    just = ensure_just(uv)
    run([just, "setup"])
    if not shutil.which("just"):
        log(f"Note: add {LOCAL_BIN} to your PATH to use `just` and `uv` directly.")
    log("Done.")


if __name__ == "__main__":
    main()
