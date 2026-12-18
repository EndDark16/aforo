"""Write the OpenAPI schema to a file (used to generate the frontend's TypeScript types).

Usage: python -m scripts.export_openapi ../frontend/openapi.json
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from app.core.config import Settings
from app.main import create_app


def main(argv: list[str]) -> int:
    target = Path(argv[1] if len(argv) > 1 else "openapi.json")
    # Placeholder settings: only the route table is needed, nothing connects anywhere.
    settings = Settings(jwt_secret="o" * 48, jobs_secret="o" * 32)
    app = create_app(settings, start_dispatcher=False)
    target.write_text(json.dumps(app.openapi(), indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    print(f"OpenAPI schema written to {target}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
