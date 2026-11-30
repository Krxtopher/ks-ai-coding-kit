#!/usr/bin/env python3
"""Preflight dependency check for narrator-kokoro skill.

Verifies all required packages are importable. If any are missing,
installs them from requirements.txt. Exits 0 on success, non-zero on failure.
"""

import importlib
import importlib.util
import shutil
import subprocess
import sys
from pathlib import Path

# Mapping of package names (as listed in requirements.txt) to their
# importable module names, for cases where they differ.
PACKAGE_TO_MODULE = {
    "kokoro-onnx": "kokoro_onnx",
    "pyyaml": "yaml",
    "sounddevice": "sounddevice",
    "soundfile": "soundfile",
    "boto3": "boto3",
    "numpy": "numpy",
}

SKILL_ROOT = Path(__file__).resolve().parent.parent
REQUIREMENTS_FILE = SKILL_ROOT / "requirements.txt"


def parse_requirements(path: Path) -> list[str]:
    """Extract package names from requirements.txt (ignoring version specifiers)."""
    packages = []
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        # Strip version specifiers: split on any of >= <= == != ~= < >
        for sep in (">=", "<=", "==", "!=", "~=", "<", ">"):
            line = line.split(sep)[0]
        packages.append(line.strip())
    return packages


def check_imports(packages: list[str]) -> list[str]:
    """Return list of packages whose modules can't be found.

    Uses find_spec rather than importing, because importing kokoro-onnx, numpy
    and the audio libraries takes about half a second on every session start.
    """
    importlib.invalidate_caches()  # see packages installed earlier in this process
    return [
        pkg for pkg in packages
        if importlib.util.find_spec(PACKAGE_TO_MODULE.get(pkg.lower(), pkg)) is None
    ]


def install_command() -> list[str] | None:
    """Pick an installer for this interpreter: pip if present, else uv (uv venvs have no pip)."""
    if importlib.util.find_spec("pip") is not None:
        return [sys.executable, "-m", "pip", "install", "-r", str(REQUIREMENTS_FILE), "--quiet"]
    if shutil.which("uv"):
        return ["uv", "pip", "install", "--python", sys.executable, "-r", str(REQUIREMENTS_FILE), "--quiet"]
    return None


def install_requirements() -> bool:
    """Install requirements.txt into this interpreter. Returns True on success."""
    cmd = install_command()
    if cmd is None:
        print(
            "ERROR: Neither pip nor uv is available to install packages. Install them with:\n"
            f"    {sys.executable} -m ensurepip\n"
            f"    {sys.executable} -m pip install -r {REQUIREMENTS_FILE}",
            file=sys.stderr,
        )
        return False
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        print(f"Package install failed ({cmd[0]}):\n{result.stderr}", file=sys.stderr)
        return False
    return True


def main() -> int:
    if not REQUIREMENTS_FILE.exists():
        print(f"ERROR: requirements.txt not found at {REQUIREMENTS_FILE}", file=sys.stderr)
        return 1

    packages = parse_requirements(REQUIREMENTS_FILE)
    if not packages:
        print("No dependencies listed in requirements.txt.")
        return 0

    missing = check_imports(packages)

    if not missing:
        print("All dependencies satisfied.")
        return 0

    print(f"Missing packages: {', '.join(missing)}. Installing...")
    if install_requirements():
        # Verify after install
        still_missing = check_imports(packages)
        if still_missing:
            print(
                f"ERROR: Still missing after install: {', '.join(still_missing)}",
                file=sys.stderr,
            )
            return 1
        print("All dependencies installed successfully.")
        return 0
    return 1


if __name__ == "__main__":
    sys.exit(main())
