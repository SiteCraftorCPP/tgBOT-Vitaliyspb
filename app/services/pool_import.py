"""Импорт участников из файла Excel/Numbers в пул."""
from __future__ import annotations

from pathlib import Path

from sqlalchemy.ext.asyncio import AsyncSession

from app.models import ImportBatch, Pool
from app.services.importer import load_dataframe, parse_rows
from app.services.pools import add_or_update_participants


async def import_participants_file(
    session: AsyncSession,
    pool: Pool,
    local_path: str,
    original_file_name: str,
) -> tuple[int, int]:
    try:
        frame = load_dataframe(local_path)
        rows = parse_rows(frame)
        imported, skipped = await add_or_update_participants(session, pool, rows)
        ext = original_file_name.rsplit(".", 1)[-1].lower() if original_file_name else "bin"
        batch = ImportBatch(
            pool_id=pool.id,
            source_file_name=original_file_name,
            source_format=ext,
            status="completed",
            imported_rows=imported,
            skipped_rows=skipped,
        )
        session.add(batch)
        await session.commit()
        return imported, skipped
    finally:
        Path(local_path).unlink(missing_ok=True)


def safe_unlink(path: str | None) -> None:
    if not path:
        return
    try:
        Path(path).unlink(missing_ok=True)
    except OSError:
        pass
