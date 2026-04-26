# Деплой на VPS (systemd)

Отдельный каталог на сервере, свой виртуальный env и unit `tg-bot-vitaliyspb.service`, чтобы не пересекаться с другими проектами.

## 1. Подставить пользователя и путь

В `tg-bot-vitaliyspb.service` замените плейсхолдеры:

| Плейсхолдер | Пример |
|-------------|--------|
| `__DEPLOY_USER__` | `deploy` или ваш Linux-пользователь |
| `__DEPLOY_GROUP__` | обычно то же имя группы |
| `__APP_DIR__` | `/home/deploy/apps/tg-bot-vitaliyspb` |

Каталог **не должен** содержать пробелов в пути.

## 2. Команды на VPS (копировать по шагам)

```bash
# каталог только для этого бота
sudo mkdir -p /home/deploy/apps
sudo chown -R deploy:deploy /home/deploy/apps

sudo -u deploy -i bash -c '
set -e
APP_DIR="$HOME/apps/tg-bot-vitaliyspb"
git clone https://github.com/SiteCraftorCPP/tgBOT-Vitaliyspb.git "$APP_DIR"
cd "$APP_DIR"
python3 -m venv .venv
.venv/bin/pip install --upgrade pip
.venv/bin/pip install .
cp .env.example .env
nano .env   # BOT_TOKEN, ADMIN_TELEGRAM_IDS, при необходимости DATABASE_URL (PostgreSQL)
.venv/bin/python -m pytest -q || true
'
```

Проверка ручного запуска (всё ещё под `deploy`):

```bash
cd ~/apps/tg-bot-vitaliyspb
.venv/bin/python -m app.main
# Ctrl+C после проверки
```

## 3. Установка systemd

Вариант A — скрипт (подставит User, Group и путь к проекту):

```bash
cd /home/deploy/apps/tg-bot-vitaliyspb
chmod +x deploy/install-systemd.sh
sudo ./deploy/install-systemd.sh deploy /home/deploy/apps/tg-bot-vitaliyspb
sudo systemctl start tg-bot-vitaliyspb.service
sudo systemctl status tg-bot-vitaliyspb.service
```

Вариант B — вручную скопировать unit и заменить `__DEPLOY_USER__`, `__DEPLOY_GROUP__`, `__APP_DIR__`, затем:

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now tg-bot-vitaliyspb.service
sudo systemctl status tg-bot-vitaliyspb.service
```

Логи:

```bash
journalctl -u tg-bot-vitaliyspb.service -f
```

## 4. Обновление с Git

```bash
sudo systemctl stop tg-bot-vitaliyspb.service
cd ~/apps/tg-bot-vitaliyspb
git pull
.venv/bin/pip install .
sudo systemctl start tg-bot-vitaliyspb.service
```

## 5. База данных

По умолчанию в `.env.example` — SQLite, файл `bot.db` в корне приложения (рядом с `.env`). Для нагрузки укажите PostgreSQL в `DATABASE_URL`.

## 6. Файл `.env` и systemd

Бот сам читает **`APP_ROOT/.env`** (в unit задано `Environment=APP_ROOT=...` и `WorkingDirectory=...`). Так после `pip install .` конфиг не ищется внутри `site-packages`.

Переменные — обычный `.env`: `KEY=value`, без `export`. При обновлении unit с репозитория выполните `sudo systemctl daemon-reload && sudo systemctl restart tg-bot-vitaliyspb.service`.
