import pandas as pd

from app.services.importer import parse_rows


def test_parse_rows_normalizes_column_names() -> None:
    frame = pd.DataFrame(
        {
            "Telegram ID": [1],
            "Имя пользователя": ["test_user"],
            "Размер взноса": [100],
            "Сумма к переводу": [120],
            "Выплата за день": [2],
            "Общий размер взносов пользователей": [100],
            "Общая сумма к переводу": [120],
        }
    )

    rows = parse_rows(frame)

    assert len(rows) == 1
    assert rows[0].telegram_id == 1
    assert rows[0].telegram_username == "test_user"
    assert rows[0].contribution_amount == 100
