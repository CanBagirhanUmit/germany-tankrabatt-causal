"""Build and validate the tidy EU-27 fuel price panel."""

from __future__ import annotations

import sys

from tankrabatt.config import MANIFEST_PATH, PROCESSED_DIR
from tankrabatt.io import FetchError, resolve_from_manifest
from tankrabatt.panel import ParseError, build_panel, save_panel
from tankrabatt.validation import PanelValidationError, validate_panel


def main() -> int:
    try:
        sources = resolve_from_manifest(MANIFEST_PATH)
        panel = build_panel(sources["with_tax"], sources["without_tax"])
        gaps = validate_panel(panel)
    except (FetchError, ParseError, PanelValidationError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    print(
        f"Validated {len(panel):,} rows: {panel['country_code'].nunique()} countries, "
        f"{panel['fuel'].nunique()} fuels, {panel['date'].nunique()} weekly dates"
    )
    print(f"Reporting gaps: {len(gaps)}")
    if len(gaps):
        print(gaps.to_string(index=False))
    for path in save_panel(panel, PROCESSED_DIR):
        print(f"Wrote {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
