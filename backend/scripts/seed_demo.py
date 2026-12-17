"""Seed the public demo tenant (idempotent). Uses the application role, like the API.

Usage: uv run python -m scripts.seed_demo [--reset]
"""

from __future__ import annotations

import argparse
import asyncio

from app.core.clock import SystemClock
from app.core.config import get_settings
from app.core.db import Database
from app.modules.demo import service as demo


async def run(reset: bool) -> None:
    settings = get_settings()
    db = Database.from_settings(settings)
    try:
        if reset:
            await demo.reset(db, clock=SystemClock(), secret=settings.jwt_secret)
        else:
            await demo.seed(db, now=SystemClock().now(), secret=settings.jwt_secret)
    finally:
        await db.dispose()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reset", action="store_true", help="purge the demo tenant first")
    args = parser.parse_args(argv)
    asyncio.run(run(args.reset))
    print("Demo studio 'pulso-demo' ready.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
