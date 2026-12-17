"""Fail when any ``domain.py`` file is below the required line coverage.

Usage: python scripts/check_domain_coverage.py coverage.json 95
"""

from __future__ import annotations

import json
import sys
from pathlib import Path


def main(argv: list[str]) -> int:
    report = json.loads(Path(argv[1]).read_text())
    threshold = float(argv[2])
    failures = []
    for name, data in sorted(report["files"].items()):
        if Path(name).name != "domain.py":
            continue
        pct = float(data["summary"]["percent_covered"])
        print(f"{pct:6.2f}%  {name}")
        if pct < threshold:
            failures.append(name)
    if failures:
        print(f"Below {threshold}%: {', '.join(failures)}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
