#!/usr/bin/env python3
"""Check that every narrator skill ships an identical narrator_bus.py.

Each narrator skill installs on its own, so each one carries a copy of the
shared speech-queue module. The copies must stay byte-for-byte identical, or
narrators from different skills could disagree about the queue format.

Usage:
    python3 tools/check_narrator_bus.py          # exit 1 if copies differ
    python3 tools/check_narrator_bus.py --sync   # copy the newest over the rest

Compatibility: Kiro IDE, Claude Code, Codex, Cursor
"""

import argparse
import hashlib
import shutil
import sys
from pathlib import Path

SKILLS = Path(__file__).resolve().parent.parent / "skills"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--sync", action="store_true", help="Copy the most recently modified copy over the others")
    args = parser.parse_args()

    copies = sorted(SKILLS.glob("narrator-*/scripts/narrator_bus.py"))
    missing = [d for d in sorted(SKILLS.glob("narrator-*")) if d.is_dir() and (d / "SKILL.md").exists()
               and not (d / "scripts" / "narrator_bus.py").exists()]
    if not copies:
        print("No narrator_bus.py copies found.", file=sys.stderr)
        return 1

    if args.sync:
        source = max(copies, key=lambda p: p.stat().st_mtime)
        for p in copies:
            if p != source:
                shutil.copy2(source, p)
        print(f"Synced {len(copies) - 1} copies from {source.relative_to(SKILLS)}")
        return 0

    digests = {p: hashlib.sha256(p.read_bytes()).hexdigest()[:12] for p in copies}
    ok = len(set(digests.values())) == 1
    for p, d in digests.items():
        print(f"{d}  {p.relative_to(SKILLS)}")
    for d in missing:
        print(f"MISSING  {d.name}/scripts/narrator_bus.py")
    if not ok:
        print("Copies differ. Edit one, then run with --sync.", file=sys.stderr)
    return 0 if ok and not missing else 1


if __name__ == "__main__":
    sys.exit(main())
