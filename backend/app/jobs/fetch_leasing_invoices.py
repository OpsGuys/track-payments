"""CLI entrypoint: scrape e-Leasing invoices and persist to DB."""
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from app.db import async_session_factory
from app.services.leasing_scraper import fetch_and_persist_leasing_invoices


def main() -> None:
    async def run() -> None:
        async with async_session_factory() as session:
            try:
                count = await fetch_and_persist_leasing_invoices(session)
                await session.commit()
                print(f"Processed {count} leasing invoice(s).")
            except Exception as e:
                await session.rollback()
                print(f"Error: {e}", file=sys.stderr)
                raise

    asyncio.run(run())


if __name__ == "__main__":
    main()
