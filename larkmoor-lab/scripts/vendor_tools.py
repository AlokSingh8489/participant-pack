"""Task 2.8: copy the shared larkmoor_tools package (src/larkmoor_tools) into each app's source folder.

A Databricks App only receives the files under its source folder, so each app (chat_app now, mcp_app in 2.9)
carries a copy of the package. The copies are committed; tests/test_chat_app.py and tests/test_mcp_app.py fail
if a copy differs from src/larkmoor_tools, so the code is still written in one place.

    python3 scripts/vendor_tools.py            # refresh the copies
    python3 scripts/vendor_tools.py --check    # exit 1 if a copy is out of date
"""

import argparse
import filecmp
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "src" / "larkmoor_tools" / "larkmoor_tools"
APPS = ["chat_app", "mcp_app"]


def targets() -> list:
    return [ROOT / "src" / app / "larkmoor_tools" for app in APPS if (ROOT / "src" / app).is_dir()]


def py_files(folder: Path) -> list:
    return sorted(p.name for p in folder.glob("*.py")) if folder.is_dir() else []


def differs(target: Path) -> bool:
    names = py_files(SOURCE)
    if py_files(target) != names:
        return True
    return any(not filecmp.cmp(SOURCE / n, target / n, shallow=False) for n in names)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    stale = [t for t in targets() if differs(t)]
    if args.check:
        for t in stale:
            print(f"{t.relative_to(ROOT)} differs from src/larkmoor_tools: run python3 scripts/vendor_tools.py")
        return 1 if stale else 0
    for t in stale:
        shutil.rmtree(t, ignore_errors=True)
        t.mkdir(parents=True)
        for name in py_files(SOURCE):
            shutil.copy2(SOURCE / name, t / name)
        print(f"copied src/larkmoor_tools into {t.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
