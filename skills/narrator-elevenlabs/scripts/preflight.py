#!/usr/bin/env python3
"""Preflight check for the narrator-elevenlabs skill.

Verifies that it's running from the skill's own virtual environment
(`<skill-path>/.venv`) and that every package in requirements.txt is there.
It never installs anything: when the venv is missing, incomplete, or not the
interpreter running this script, it prints the bootstrap command
(`scripts/setup_venv.py`) and the exact venv command to use instead. Then it
checks the things pip can't install: an audio player (mpv or ffplay) on PATH
and the ELEVENLABS_API_KEY environment variable. Prints setup steps for
anything missing.

Exits 0 when everything is ready, non-zero otherwise.
"""

# Lets this run under older Pythons too, so it can explain the venv setup.
from __future__ import annotations

import importlib.util
import os
import shutil
import sys
from pathlib import Path

# Mapping of package names (as listed in requirements.txt) to their
# importable module names, for cases where they differ.
PACKAGE_TO_MODULE = {
    "httpx": "httpx",
    "numpy": "numpy",
    "pyyaml": "yaml",
    "sounddevice": "sounddevice",
    "soundfile": "soundfile",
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

    Uses find_spec rather than importing, because importing numpy and the
    audio libraries takes about half a second on every session start.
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


# Where the Windows mpv installer puts mpv without adding it to PATH.
WINDOWS_MPV_DIRS = [
    Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "MPV Player",
    Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "mpv",
]


def _on_saved_windows_path(directory: Path) -> bool:
    """Whether directory is on the user or machine PATH saved in the registry (new shells' PATH)."""
    import winreg

    keys = [
        (winreg.HKEY_CURRENT_USER, r"Environment"),
        (winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment"),
    ]
    wanted = os.path.normcase(str(directory)).rstrip("\\")
    for root, sub in keys:
        try:
            with winreg.OpenKey(root, sub) as key:
                value, _ = winreg.QueryValueEx(key, "Path")
        except OSError:
            continue
        entries = (os.path.normcase(os.path.expandvars(e)).rstrip("\\") for e in value.split(";"))
        if wanted in entries:
            return True
    return False


def audio_player_problem() -> str | None:
    """Setup steps when neither mpv nor ffplay is on PATH, else None."""
    if shutil.which("mpv") or shutil.which("ffplay"):
        print("Audio player: OK")
        return None

    if sys.platform == "win32":
        installed = next((d for d in WINDOWS_MPV_DIRS if (d / "mpv.exe").exists()), None)
        if installed and _on_saved_windows_path(installed):
            return (
                f"mpv is installed in {installed} and on your saved PATH, but this shell started before "
                "PATH was changed. Restart the coding tool so new shells pick it up."
            )
        if installed:
            return (
                f"mpv is installed in {installed} but isn't on PATH. Add it for your user, then restart "
                "the coding tool so new shells see it:\n"
                f"    [Environment]::SetEnvironmentVariable('Path', [Environment]::GetEnvironmentVariable('Path', 'User') + ';{installed}', 'User')"
            )
        steps = (
            "    winget install --id shinchiro.mpv --exact\n"
            "  The installer doesn't add mpv to PATH; run this preflight again afterwards for the PATH step."
        )
    elif sys.platform == "darwin":
        steps = "    brew install mpv"
    else:
        steps = "    sudo apt install mpv    (or your distribution's mpv package)"
    return f"No audio player found. Speech is played through mpv (recommended) or ffplay. Install mpv:\n{steps}"


def api_key_problem() -> str | None:
    """Setup steps when ELEVENLABS_API_KEY isn't set, else None."""
    if os.environ.get("ELEVENLABS_API_KEY", "").strip():
        print("ElevenLabs API key: set")
        return None
    if sys.platform == "win32":
        how = "    [Environment]::SetEnvironmentVariable('ELEVENLABS_API_KEY', '<your key>', 'User')    (PowerShell)"
    else:
        how = "    export ELEVENLABS_API_KEY='<your key>'    (add to ~/.zshrc or ~/.bashrc)"
    return (
        "ELEVENLABS_API_KEY is not set. Create a key at https://elevenlabs.io/app/settings/api-keys "
        "(it needs Text to Speech access), then set it for your user:\n"
        f"{how}\n"
        "  Or, in Claude Code, add it to the \"env\" block of .claude/settings.local.json. "
        "Restart the coding tool afterwards so it picks up the variable."
    )


def main() -> int:
    problems = [p for p in (venv_problem(), audio_player_problem(), api_key_problem()) if p]
    if not problems:
        print("Ready.")
        return 0

    # On stdout with the status lines, so the steps read in order after them.
    print("\nSetup needed before the narrator can speak:")
    for i, problem in enumerate(problems, 1):
        print(f"\n{i}. {problem}")
    return 1


if __name__ == "__main__":
    sys.exit(main())
