from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

import pandas as pd

from app.services.calculator import quantize_money


CANONICAL_COLUMNS = {
    "telegram_id": {"telegram id", "telegram_id", "tg id", "id telegram"},
    "telegram_username": {"username", "telegram username", "user name", "имя пользователя", "никнейм"},
    "contribution_amount": {"размер взноса", "contribution", "contribution amount", "deposit"},
    "transfer_amount": {"сумма к переводу", "transfer amount", "transfer", "to transfer"},
    "payout_per_day": {"выплата за день", "payout per day", "daily payout", "daily yield"},
    "total_user_contributions": {"общий размер взносов пользователей", "total user contributions", "pool total contributions"},
    "total_transfer_amount": {"общая сумма к переводу", "total transfer amount", "pool transfer total"},
}


@dataclass(slots=True)
class ImportedParticipantRow:
    telegram_id: int
    telegram_username: str | None
    contribution_amount: Decimal
    transfer_amount: Decimal
    payout_per_day: Decimal
    total_user_contributions: Decimal
    total_transfer_amount: Decimal


def _normalize_column(name: str) -> str:
    cleaned = name.strip().lower().replace("\n", " ").replace("\t", " ")
    cleaned = " ".join(cleaned.split())
    for canonical, aliases in CANONICAL_COLUMNS.items():
        if cleaned == canonical or cleaned in aliases:
            return canonical
    return cleaned


def _build_frame_from_numbers(path: Path) -> pd.DataFrame:
    try:
        from numbers_parser import Document
    except ImportError as exc:  # pragma: no cover - dependency guard
        raise RuntimeError(
            "numbers-parser is not installed. Install the project dependencies to read .numbers files."
        ) from exc

    document = Document(str(path))
    table = document.sheets[0].tables[0]
    rows = list(table.rows(values_only=True))
    if not rows:
        return pd.DataFrame()
    return pd.DataFrame(rows[1:], columns=rows[0])


def load_dataframe(path: str | Path) -> pd.DataFrame:
    file_path = Path(path)
    suffix = file_path.suffix.lower()
    if suffix in {".xlsx", ".xls"}:
        return pd.read_excel(file_path)
    if suffix == ".numbers":
        return _build_frame_from_numbers(file_path)
    raise ValueError("Supported formats are .xlsx, .xls, and .numbers")


def normalize_dataframe(frame: pd.DataFrame) -> pd.DataFrame:
    renamed = {column: _normalize_column(str(column)) for column in frame.columns}
    normalized = frame.rename(columns=renamed)
    missing = [column for column in CANONICAL_COLUMNS if column not in normalized.columns]
    if missing:
        raise ValueError(f"Missing required columns: {', '.join(missing)}")
    return normalized[list(CANONICAL_COLUMNS.keys())].copy()


def parse_rows(frame: pd.DataFrame) -> list[ImportedParticipantRow]:
    normalized = normalize_dataframe(frame)
    rows: list[ImportedParticipantRow] = []
    for _, row in normalized.iterrows():
        telegram_id = int(row["telegram_id"])
        username = None if pd.isna(row["telegram_username"]) else str(row["telegram_username"]).strip() or None
        rows.append(
            ImportedParticipantRow(
                telegram_id=telegram_id,
                telegram_username=username,
                contribution_amount=quantize_money(row["contribution_amount"]),
                transfer_amount=quantize_money(row["transfer_amount"]),
                payout_per_day=quantize_money(row["payout_per_day"]),
                total_user_contributions=quantize_money(row["total_user_contributions"]),
                total_transfer_amount=quantize_money(row["total_transfer_amount"]),
            )
        )
    return rows
