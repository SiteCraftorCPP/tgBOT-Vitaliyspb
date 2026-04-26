# Telegram bot for investment pools

This project implements an administrative Telegram bot for tracking investment pools, participants, daily yield, and notifications.

## Features

- multiple pools
- manual participant management
- Excel and Apple Numbers import
- daily yield calculation
- separate broadcast after data updates
- user cabinet with contribution and balance
- allowlist-based access control

## Setup

1. Install dependencies:

```bash
pip install -e .
```

2. Copy `.env.example` to `.env` and fill in at least `BOT_TOKEN` and `ADMIN_TELEGRAM_IDS`.

   По умолчанию `DATABASE_URL` — локальный SQLite (`bot.db` в каталоге запуска), отдельная установка PostgreSQL не обязательна. Для production укажите `postgresql+asyncpg://...`.

3. Проверка без Telegram:
   - только таблицы: `python scripts/smoke_db.py`;
   - юнит-тесты: `python -m pytest -q`.

4. Таблицы создаются автоматически при первом запуске бота (`create_all`).

5. Запуск бота локально

PowerShell (из папки проекта):

```powershell
cd "C:\Users\MOD PC COMPANY\Desktop\tgBOT@Vitaliyspb"
pip install -e ".[dev]"
Copy-Item .env.example .env
# Отредактируйте .env: BOT_TOKEN и ADMIN_TELEGRAM_IDS (несколько id через запятую)
python -m app.main
```

Альтернатива: `tg-bot-pool-income` после `pip install -e .` (точка входа из `pyproject.toml`).

### Прокси SOCKS5 для Telegram

В `.env` задайте **`TELEGRAM_PROXY`** (URL или `host:port:user:pass`) или **`TELEGRAM_PROXY_FILE`** — путь к **простому текстовому** файлу из двух строк: учётные данные и `socks5`.

Файл `proxy TELEGRAM.txt` на рабочем столе сейчас содержит **чужой Python-код**, а не строки прокси — для работы парсера создайте отдельный `.txt`, например:

```text
154.81.199.66:64181:ВАШ_ЛОГИН:ВАШ_ПАРОЛЬ
socks5
```

и укажите путь в `TELEGRAM_PROXY_FILE`.

## Import format

Готовый шаблон: **[templates/import_template.xlsx](templates/import_template.xlsx)**. Пересоздать: `python scripts/generate_import_template.py`. В Telegram: кнопка **«Загрузить Excel»** → файл с подписью `pool:ID`.

Supported columns:

- Telegram ID
- username
- contribution amount
- transfer amount
- payout per day
- total contributions
- total transfer total

The importer accepts common aliases for these fields and normalizes them before saving.

## Git и GitHub

Репозиторий: [SiteCraftorCPP/tgBOT-Vitaliyspb](https://github.com/SiteCraftorCPP/tgBOT-Vitaliyspb).

**Важно:** инициализируйте git **только в каталоге этого проекта**, а не в домашней папке или на всём диске — иначе в коммит попадёт лишнее.

```bash
cd /path/to/tgBOT-Vitaliyspb
git init
git branch -M main
git remote add origin https://github.com/SiteCraftorCPP/tgBOT-Vitaliyspb.git
git add .
git status   # убедитесь, что нет .env, .venv, bot.db, bot.log
git commit -m "Initial commit"
git push -u origin main
```

Файл с секретами — только локально: скопируйте `.env.example` → `.env` и не коммитьте `.env`.

## Деплой на VPS (отдельная папка, systemd)

Пошагово: **[deploy/README.md](deploy/README.md)**. Unit-файл: [deploy/tg-bot-vitaliyspb.service](deploy/tg-bot-vitaliyspb.service) — сервис с именем `tg-bot-vitaliyspb`, свой каталог и venv, не конфликтует с другими ботами на том же сервере.
