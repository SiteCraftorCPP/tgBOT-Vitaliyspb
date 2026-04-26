"""Создаёт templates/import_template.xlsx для импорта участников."""
from __future__ import annotations

from pathlib import Path

from openpyxl import Workbook

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "templates" / "import_template.xlsx"

HEADERS = [
    "Telegram ID",
    "username",
    "contribution amount",
    "transfer amount",
    "payout per day",
    "total user contributions",
    "total transfer amount",
]

EXAMPLE_ROW = [
    123456789,
    "example_user",
    1000,
    500,
    25,
    50000,
    25000,
]


def main() -> None:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    wb = Workbook()
    ws = wb.active
    ws.title = "participants"
    ws.append(HEADERS)
    ws.append(EXAMPLE_ROW)
    wb.save(OUT)
    print(f"Written: {OUT}")


if __name__ == "__main__":
    main()
