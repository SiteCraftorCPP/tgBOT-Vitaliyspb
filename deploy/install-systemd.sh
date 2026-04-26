#!/usr/bin/env bash
# Установка unit в /etc/systemd/system/ (запускать с sudo).
# Пример: sudo ./deploy/install-systemd.sh deploy /home/deploy/apps/tg-bot-vitaliyspb
set -euo pipefail

USER_NAME="${1:?укажите Linux-пользователя (например deploy)}"
APP_DIR="${2:?укажите абсолютный путь к клону репозитория}"
GROUP_NAME="${3:-$USER_NAME}"

UNIT_SRC="$(cd "$(dirname "$0")" && pwd)/tg-bot-vitaliyspb.service"
UNIT_DST="/etc/systemd/system/tg-bot-vitaliyspb.service"

tmp="$(mktemp)"
sed \
  -e "s|__DEPLOY_USER__|$USER_NAME|g" \
  -e "s|__DEPLOY_GROUP__|$GROUP_NAME|g" \
  -e "s|__APP_DIR__|$APP_DIR|g" \
  "$UNIT_SRC" >"$tmp"
install -m 644 "$tmp" "$UNIT_DST"
rm -f "$tmp"

systemctl daemon-reload
systemctl enable tg-bot-vitaliyspb.service
echo "Установлено: $UNIT_DST"
echo "Запуск: sudo systemctl start tg-bot-vitaliyspb.service"
echo "Статус: sudo systemctl status tg-bot-vitaliyspb.service"
