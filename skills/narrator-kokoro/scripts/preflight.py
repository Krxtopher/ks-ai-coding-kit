#!/usr/bin/env python3
"""Preflight dependency check for the narrator-kokoro skill.

Verifies that it's running from the skill's own virtual environment
(`<skill-path>/.venv`) and that every package in requirements.txt is there.
It never installs anything: when the venv is missing, incomplete, or not the
interpreter running this script, it prints the bootstrap command
(`scripts/setup_venv.py`) and the exact venv command to use instead.

Exits 0 when ready, non-zero otherwise.
"""

# Lets this run under older Pythons too, so it can explain the venv setup.
from __future__ import annotations

import importlib.util
import os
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

# abspath, not resolve: keep the path the caller used (a symlinked skills
# folder, for example) so the printed commands match the user's allow rules.
SKILL_ROOT = Path(os.path.abspath(__file__)).parent.parent
REQUIREMENTS_FILE = SKILL_ROOT / "requirements.txt"
VENV_DIR = SKILL_ROOT / ".venv"
SETUP_SCRIPT = SKILL_ROOT / "scripts" / "setup_venv.py"


def venv_python() -> Path:
    """Path of the skill venv's interpreter for this platform."""
    if sys.platform == "win32":
        return VENV_DIR / "Scripts" / "python.exe"
    return VENV_DIR / "bin" / "python3"


def running_in_skill_venv() -> bool:
    """Whether this interpreter is the skill's own venv (symlinks resolved)."""
    try:
        return Path(sys.prefix).resolve() == VENV_DIR.resolve()
    except OSError:
        return False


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
    return [
        pkg for pkg in packages
        if importlib.util.find_spec(PACKAGE_TO_MODULE.get(pkg.lower(), pkg)) is None
    ]


def venv_problem() -> str | None:
    """Setup steps when this isn't the skill's venv or packages are missing, else None."""
    if not REQUIREMENTS_FILE.exists():
        return f"requirements.txt not found at {REQUIREMENTS_FILE}. Reinstall the skill."

    script = Path(os.path.abspath(sys.argv[0])).name if sys.argv and sys.argv[0] else "startup.py"
    if not script.endswith(".py"):
        script = "startup.py"
    venv_cmd = f"{venv_python()} {SKILL_ROOT / 'scripts' / script}"
    system_python = "python" if sys.platform == "win32" else "python3"
    bootstrap_cmd = f"{system_python} {SETUP_SCRIPT}"

    if running_in_skill_venv():
        missing = check_imports(parse_requirements(REQUIREMENTS_FILE))
        if not missing:
            print("Python packages: OK")
            return None
        return (
            f"The skill's virtual environment is missing packages: {', '.join(missing)}. "
            "Reinstall them with:\n"
            f"    {bootstrap_cmd}\n"
            "  then run this again:\n"
            f"    {venv_cmd}"
        )

    if venv_python().exists():
        return (
            f"This was run with {sys.executable}, not the skill's virtual environment. "
            "Run every script in this skill with the venv's interpreter instead:\n"
            f"    {venv_cmd}\n"
            "  If that reports missing packages, reinstall them with:\n"
            f"    {bootstrap_cmd}"
        )

    return (
        f"The skill's virtual environment doesn't exist yet ({VENV_DIR}). Create it and install "
        "the packages with:\n"
        f"    {bootstrap_cmd}\n"
        "  then run this with the venv's interpreter:\n"
        f"    {venv_cmd}"
    )


def main() -> int:
    problem = venv_problem()
    if not problem:
        print("Ready.")
        return 0
    print("\nSetup needed before the narrator can speak:")
    print(f"\n1. {problem}")
    return 1


if __name__ == "__main__":
    sys.exit(main())
