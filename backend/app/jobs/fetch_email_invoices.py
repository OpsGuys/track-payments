"""CLI entrypoint: fetch Electrohold invoices from email and persist to DB."""
import asyncio
import sys
from pathlib import Path

# Ensure backend root is on path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from app.db import async_session_factory
from app.services.email_invoices import fetch_and_persist_email_invoices


def main() -> None:
    limit = 50
    if len(sys.argv) > 1:
        try:
            limit = int(sys.argv[1])
        except ValueError:
            pass

    async def run() -> None:
        async with async_session_factory() as session:
            try:
                count = await fetch_and_persist_email_invoices(session, limit=limit)
                await session.commit()
                print(f"Processed {count} electricity invoice(s) from email.")
            except Exception as e:
                await session.rollback()
                print(f"Error: {e}", file=sys.stderr)
                raise

    asyncio.run(run())


if __name__ == "__main__":
    main()
