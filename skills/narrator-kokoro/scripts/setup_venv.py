#!/usr/bin/env python3
"""Create this skill's virtual environment and install its packages.

Run once with any Python 3 (the system `python3`, or `python` on Windows):

    python3 <skill-path>/scripts/setup_venv.py

It creates `<skill-path>/.venv` if it doesn't exist yet and installs
requirements.txt into it. Kokoro runs on onnxruntime, which only ships for
some Python versions (SUPPORTED below), so the venv is built from a
supported interpreter: the one running this script when it qualifies, else
the newest supported `python3.X` on PATH, else one that uv provides
(downloading it if needed). Every other script in this skill runs with the
venv's interpreter, never the system one, so nothing is installed into an
externally managed Python (PEP 668, e.g. Homebrew's).

Uses only the standard library. Falls back to uv when the venv module or pip
is unavailable. Safe to run again: it reuses an existing venv and reinstalls
only what's missing.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

# abspath, not resolve: keep the path the caller used (a symlinked skills
# folder, for example) so the printed commands match the user's allow rules.
SKILL_ROOT = Path(os.path.abspath(__file__)).parent.parent
# Python versions onnxruntime publishes wheels for, newest first.
SUPPORTED = ((3, 14), (3, 13), (3, 12), (3, 11))
UV_PYTHON = "3.12"  # what uv installs when no supported Python is around
VENV_DIR = SKILL_ROOT / ".venv"
REQUIREMENTS_FILE = SKILL_ROOT / "requirements.txt"


def venv_python(venv_dir: Path = VENV_DIR) -> Path:
    """Path of the venv's interpreter for this platform."""
    if sys.platform == "win32":
        return venv_dir / "Scripts" / "python.exe"
    return venv_dir / "bin" / "python3"


def run(cmd: list[str]) -> bool:
    print("+ " + " ".join(cmd), flush=True)
    return subprocess.run(cmd).returncode == 0


def python_version(python: str | Path) -> tuple[int, int] | None:
    """The (major, minor) version of an interpreter, or None if it won't run."""
    try:
        out = subprocess.run(
            [str(python), "-c", "import sys; print(sys.version_info[0], sys.version_info[1])"],
            capture_output=True, text=True, timeout=20,
        ).stdout.split()
        return (int(out[0]), int(out[1]))
    except (OSError, ValueError, IndexError, subprocess.TimeoutExpired):
        return None


def find_supported_python() -> str | None:
    """A Python that onnxruntime supports: this one, or the newest python3.X on PATH."""
    if sys.version_info[:2] in SUPPORTED:
        return sys.executable
    for major, minor in SUPPORTED:
        for name in (f"python{major}.{minor}", f"python{major}{minor}"):
            path = shutil.which(name)
            if path and python_version(path) == (major, minor):
                return path
    return None


def supported_list() -> str:
    return ", ".join(f"{a}.{b}" for a, b in reversed(SUPPORTED))


def create_venv() -> bool:
    """Create the venv from a supported Python, with its venv module or with uv."""
    python = find_supported_python()
    uv = shutil.which("uv")
    if python:
        if run([python, "-m", "venv", str(VENV_DIR)]) and venv_python().exists():
            return True
        if uv:
            # A failed `python -m venv` (missing ensurepip) can leave a partial venv behind.
            return run([uv, "venv", "--allow-existing", "--python", python, str(VENV_DIR)])
    elif uv:
        print(f"No Python {supported_list()} found; asking uv for Python {UV_PYTHON}.")
        return run([uv, "venv", "--allow-existing", "--python", UV_PYTHON, str(VENV_DIR)])
    if python is None:
        print(
            f"\nERROR: Kokoro needs Python {supported_list()} (its onnxruntime dependency doesn't\n"
            f"support Python {sys.version_info[0]}.{sys.version_info[1]} yet). Install one of those versions\n"
            "(for example `brew install python@3.13`), or install uv (https://docs.astral.sh/uv/),\n"
            "which fetches one automatically, then run this script again.",
            file=sys.stderr,
        )
        return False
    print(
        "\nERROR: Could not create the virtual environment. On Debian or Ubuntu, install the\n"
        "venv module (sudo apt install python3-venv), or install uv\n"
        "(https://docs.astral.sh/uv/), then run this script again.",
        file=sys.stderr,
    )
    return False


def has_pip(python: Path) -> bool:
    return subprocess.run(
        [str(python), "-c", "import pip"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
    ).returncode == 0


def install_requirements() -> bool:
    """Install requirements.txt into the venv with its pip, or with uv (uv venvs have no pip)."""
    python = venv_python()
    if has_pip(python):
        return run([str(python), "-m", "pip", "install", "--quiet", "-r", str(REQUIREMENTS_FILE)])
    uv = shutil.which("uv")
    if uv:
        return run([uv, "pip", "install", "--quiet", "--python", str(python), "-r", str(REQUIREMENTS_FILE)])
    print(
        f"\nERROR: The venv at {VENV_DIR} has no pip and uv isn't installed. Delete the .venv\n"
        "folder and run this script again, or install uv (https://docs.astral.sh/uv/).",
        file=sys.stderr,
    )
    return False


def main() -> int:
    if not REQUIREMENTS_FILE.exists():
        print(f"ERROR: requirements.txt not found at {REQUIREMENTS_FILE}", file=sys.stderr)
        return 1

    if venv_python().exists() and python_version(venv_python()) not in SUPPORTED:
        print(f"Replacing {VENV_DIR}: its Python isn't one Kokoro supports ({supported_list()}).")
        shutil.rmtree(VENV_DIR)
    if venv_python().exists():
        print(f"Using existing virtual environment: {VENV_DIR}")
    else:
        print(f"Creating virtual environment: {VENV_DIR}")
        if not create_venv():
            return 1

    print("Installing packages from requirements.txt...")
    if not install_requirements():
        print("\nERROR: Package install failed; see the output above.", file=sys.stderr)
        return 1

    print("\nDone. Run this skill's scripts with the venv's interpreter, for example:")
    print(f"    {venv_python()} {SKILL_ROOT / 'scripts' / 'startup.py'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
