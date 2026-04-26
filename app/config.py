import os
from functools import lru_cache
from pathlib import Path

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


def resolve_project_root() -> Path:
    """Где лежит .env и bot.db: APP_ROOT, иначе каталог с pyproject.toml.

    После «pip install .» без editable пакет оказывается в site-packages — parent.parent
    это не каталог деплоя. systemd задаёт WorkingDirectory; тогда находим корень по cwd.
    """
    explicit = (os.environ.get("APP_ROOT") or "").strip()
    if explicit:
        return Path(explicit).resolve()
    pkg_parent = Path(__file__).resolve().parent.parent
    if (pkg_parent / "pyproject.toml").is_file():
        return pkg_parent
    cwd = Path.cwd()
    if (cwd / "pyproject.toml").is_file():
        return cwd.resolve()
    return pkg_parent


PROJECT_ROOT = resolve_project_root()
_ENV_FILE = PROJECT_ROOT / ".env"


class Settings(BaseSettings):
    # .env: PROJECT_ROOT/.env (APP_ROOT, pyproject рядом с пакетом или cwd при systemd)
    model_config = SettingsConfigDict(env_file=str(_ENV_FILE), env_file_encoding="utf-8", extra="ignore")

    bot_token: str = Field(default="", alias="BOT_TOKEN")
    # По умолчанию SQLite — бот запускается сразу локально. Для production укажите PostgreSQL в .env
    database_url: str = Field(default="sqlite+aiosqlite:///./bot.db", alias="DATABASE_URL")
    admin_telegram_ids: str = Field(default="", alias="ADMIN_TELEGRAM_IDS")
    telegram_proxy: str = Field(default="", alias="TELEGRAM_PROXY")
    telegram_proxy_file: str = Field(default="", alias="TELEGRAM_PROXY_FILE")
    # 0 / false / no — не использовать прокси (если TELEGRAM_PROXY всё равно задан)
    telegram_use_proxy: bool = Field(default=True, alias="TELEGRAM_USE_PROXY")
    # Таймаут первого запроса getMe (сек). При блокировке api.telegram.org зависание обрывается с сообщением.
    telegram_connect_timeout: float = Field(default=45.0, alias="TELEGRAM_CONNECT_TIMEOUT")
    # Путь к файлу логов относительно корня проекта (пусто — только консоль)
    log_file: str = Field(default="bot.log", alias="LOG_FILE")
    log_level: str = Field(default="INFO", alias="LOG_LEVEL")

    @field_validator("telegram_use_proxy", mode="before")
    @classmethod
    def _coerce_telegram_use_proxy(cls, value: object) -> bool:
        if value is None or value == "":
            return True
        if isinstance(value, bool):
            return value
        s = str(value).strip().lower()
        if s in ("0", "false", "no", "off", "n"):
            return False
        return True

    @property
    def admin_ids(self) -> set[int]:
        """Несколько админов: в .env перечислите числовые Telegram user id через запятую или точку с запятой."""
        raw = self.admin_telegram_ids.strip()
        if not raw:
            return set()
        normalized = raw.replace(";", ",").replace("\n", ",")
        ids: set[int] = set()
        for part in normalized.split(","):
            s = part.strip()
            if not s:
                continue
            if s.isdigit():
                ids.add(int(s))
        return ids

    @property
    def telegram_proxy_url(self) -> str | None:
        if not self.telegram_use_proxy:
            return None
        from app.telegram_proxy import resolve_effective_proxy_url

        return resolve_effective_proxy_url(env_value=self.telegram_proxy, file_path=self.telegram_proxy_file)


@lru_cache
def get_settings() -> Settings:
    return Settings()
