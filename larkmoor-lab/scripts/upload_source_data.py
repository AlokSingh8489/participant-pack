"""Upload the repo's source data to the raw volume and verify it (PRD FR-0b, FR-0c; ADR-0002).

Run by CI after `databricks bundle deploy`, never by hand:

    python3 scripts/upload_source_data.py --data-dir ../data --target /Volumes/ai_workshop/as1063/raw

Copies data/tables and data/pdfs to <target>/tables and <target>/pdfs (overwriting), then
lists the volume and checks every local file is there with the same size. Exits 1 on any mismatch.
"""

import argparse
import json
import subprocess
import sys
from pathlib import Path

SUBDIRS = ("tables", "pdfs")


def local_files(folder: Path) -> dict:
    """{file name: size in bytes} for the files directly in folder, ignoring hidden files."""
    return {p.name: p.stat().st_size for p in folder.iterdir() if p.is_file() and not p.name.startswith(".")}


def remote_files(listing: list) -> dict:
    """{file name: size} from `databricks fs ls -o json` output, ignoring directories."""
    return {e["name"]: e["size"] for e in listing if not e.get("is_directory")}


def compare(expected: dict, actual: dict) -> list:
    """Problems found when checking the uploaded files against the local ones."""
    problems = [f"missing in volume: {n}" for n in sorted(expected.keys() - actual.keys())]
    problems += [
        f"size mismatch: {n} local={expected[n]} volume={actual[n]}"
        for n in sorted(expected.keys() & actual.keys())
        if expected[n] != actual[n]
    ]
    return problems


def databricks(*args: str) -> str:
    result = subprocess.run(["databricks", *args], check=False, capture_output=True, text=True)
    if result.returncode != 0:
        sys.exit(f"databricks {' '.join(args)} failed:\n{result.stderr}")
    return result.stdout


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--data-dir", default="../data", type=Path)
    parser.add_argument("--target", default="/Volumes/ai_workshop/as1063/raw")
    args = parser.parse_args()

    problems = []
    for sub in SUBDIRS:
        src, dst = args.data_dir / sub, f"dbfs:{args.target}/{sub}"
        expected = local_files(src)
        print(f"Uploading {len(expected)} files: {src} -> {dst}")
        databricks("fs", "cp", "-r", "--overwrite", str(src), dst)
        actual = remote_files(json.loads(databricks("fs", "ls", dst, "-o", "json")))
        found = compare(expected, actual)
        print(f"  verified {len(expected) - len(found)}/{len(expected)} files")
        problems += found

    for p in problems:
        print(f"ERROR: {p}", file=sys.stderr)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
