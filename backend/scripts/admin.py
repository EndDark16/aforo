"""Platform administration CLI (there is no super-admin UI by design).

Commands:
  create-studio      Create a studio and its owner
  list-studios       List all studios
  deactivate-studio  Deactivate a studio by slug
  create-app-role    Create/update the aforo_app database role
  seed-demo          Seed (or --reset) the demo tenant
  verify-ledger      Check rule 12 in every studio; exit code 1 on any mismatch
"""

from __future__ import annotations

import argparse
import asyncio
import getpass
import os
import sys

import asyncpg

from app.core.clock import SystemClock
from app.core.config import get_settings, to_asyncpg_url
from app.core.db import Database
from app.modules.credits import service as credits
from app.modules.identity import service as identity
from app.modules.identity.schemas import OwnerIn, RegisterStudioIn
from scripts import create_app_role, seed_demo


def _owner_dsn() -> tuple[str, object]:
    url = get_settings().migrations_database_url
    if not url:
        raise SystemExit("MIGRATIONS_DATABASE_URL is not set")
    async_url, args = to_asyncpg_url(url)
    return async_url.replace("postgresql+asyncpg://", "postgresql://", 1), args.get("ssl")


async def _list_studios() -> int:
    dsn, ssl = _owner_dsn()
    conn = await asyncpg.connect(dsn, ssl=ssl)
    try:
        rows = await conn.fetch(
            "SELECT s.slug, s.name, s.active, s.created_at, "
            "(SELECT count(*) FROM studio_members m WHERE m.studio_id = s.id) AS members "
            "FROM studios s ORDER BY s.created_at"
        )
    finally:
        await conn.close()
    for r in rows:
        print(f"{r['slug']:<32} {'active' if r['active'] else 'inactive':<9} {r['members']:>5} members  {r['name']}")
    return 0


async def _deactivate(slug: str) -> int:
    dsn, ssl = _owner_dsn()
    conn = await asyncpg.connect(dsn, ssl=ssl)
    try:
        status = await conn.execute("UPDATE studios SET active = false WHERE slug = $1", slug)
    finally:
        await conn.close()
    print(status)
    return 0 if status.endswith("1") else 1


async def _create_studio(name: str, slug: str, owner_name: str, owner_email: str, timezone: str) -> int:
    password = os.environ.get("OWNER_PASSWORD") or getpass.getpass("Owner password (min 10 chars): ")
    settings = get_settings()
    db = Database.from_settings(settings)
    try:
        issued = await identity.register_studio(
            db,
            RegisterStudioIn(
                studio_name=name,
                studio_slug=slug,
                timezone=timezone,
                owner=OwnerIn(full_name=owner_name, email=owner_email, password=password),
            ),
            secret=settings.jwt_secret,
            clock=SystemClock(),
        )
    finally:
        await db.dispose()
    print(f"Studio {issued.body.studio.slug} created ({issued.body.studio.id}).")
    return 0


async def verify_ledger(db: Database) -> list[tuple[object, dict[str, object]]]:
    async with db.tenant(None) as uow:
        ids = [r.id for r in await uow.all("SELECT app_active_studio_ids() AS id")]
    problems: list[tuple[object, dict[str, object]]] = []
    for studio_id in ids:
        async with db.tenant(studio_id) as uow:
            for row in await credits.ledger_mismatches(uow):
                problems.append((studio_id, row))
            negative = await uow.scalar("SELECT count(*) FROM credit_lots WHERE remaining < 0")
            oversold = await uow.scalar(
                "SELECT count(*) FROM class_sessions s WHERE s.booked_count > s.capacity OR "
                "(SELECT count(*) FROM bookings b WHERE b.session_id = s.id AND b.status = 'confirmed') > s.capacity"
            )
            if negative or oversold:
                problems.append((studio_id, {"negative_lots": negative, "oversold_sessions": oversold}))
    return problems


async def _verify_ledger() -> int:
    db = Database.from_settings(get_settings())
    try:
        problems = await verify_ledger(db)
    finally:
        await db.dispose()
    for studio_id, row in problems:
        print(f"MISMATCH studio={studio_id} {row}")
    print("Ledger OK" if not problems else f"{len(problems)} problem(s) found")
    return 1 if problems else 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    cs = sub.add_parser("create-studio")
    cs.add_argument("--name", required=True)
    cs.add_argument("--slug", required=True)
    cs.add_argument("--owner-name", required=True)
    cs.add_argument("--owner-email", required=True)
    cs.add_argument("--timezone", default="America/Bogota")
    sub.add_parser("list-studios")
    ds = sub.add_parser("deactivate-studio")
    ds.add_argument("slug")
    sub.add_parser("create-app-role")
    sd = sub.add_parser("seed-demo")
    sd.add_argument("--reset", action="store_true")
    sub.add_parser("verify-ledger")
    args = parser.parse_args(argv)

    if args.command == "create-studio":
        return asyncio.run(_create_studio(args.name, args.slug, args.owner_name, args.owner_email, args.timezone))
    if args.command == "list-studios":
        return asyncio.run(_list_studios())
    if args.command == "deactivate-studio":
        return asyncio.run(_deactivate(args.slug))
    if args.command == "create-app-role":
        return create_app_role.main([])
    if args.command == "seed-demo":
        return seed_demo.main(["--reset"] if args.reset else [])
    return asyncio.run(_verify_ledger())


if __name__ == "__main__":
    sys.exit(main())
