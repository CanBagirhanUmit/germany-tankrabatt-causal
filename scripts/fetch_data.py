"""Download the official Weekly Oil Bulletin price history into data/raw/."""

from __future__ import annotations

import argparse
import sys

from tankrabatt.config import MANIFEST_PATH, RAW_DIR
from tankrabatt.io import (
    ROLES,
    FetchError,
    discover_history_urls,
    store_workbook,
    write_manifest,
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    for role in ROLES:
        flag = role.replace("_", "-")
        group = parser.add_mutually_exclusive_group()
        group.add_argument(f"--{flag}-url", help=f"direct URL of the {flag} history workbook")
        group.add_argument(f"--{flag}-file", help=f"local copy of the {flag} history workbook")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    try:
        # role -> (source, is_file)
        sources: dict[str, tuple[str, bool]] = {}
        for role in ROLES:
            if url := getattr(args, f"{role}_url"):
                sources[role] = (url, False)
            elif file := getattr(args, f"{role}_file"):
                sources[role] = (file, True)
        if len(sources) < len(ROLES):
            print("Looking up the current history workbook on the EC page ...")
            for role, url in discover_history_urls().items():
                sources.setdefault(role, (url, False))

        entries = []
        for source, is_file in dict.fromkeys(sources.values()):
            roles = [role for role in ROLES if sources[role] == (source, is_file)]
            print(f"Fetching {' + '.join(roles)}: {source}")
            entries.append(store_workbook(source, RAW_DIR, roles, is_file=is_file))
        write_manifest(entries, MANIFEST_PATH)
    except FetchError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    for entry in entries:
        size, digest = entry["size_bytes"], entry["sha256"]
        print(f"Saved {entry['local_file']} ({size:,} bytes, sha256 {digest})")
    print(f"Wrote {MANIFEST_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
