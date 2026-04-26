"""Разбор SOCKS5/HTTP прокси для Telegram API (aiogram + aiohttp + python_socks)."""
from __future__ import annotations

from pathlib import Path
from urllib.parse import quote


def proxy_url_for_aiogram(url: str) -> str:
    """python_socks (внутри aiogram) не принимает схему socks5h — только socks5/socks4/http."""
    u = url.strip()
    if u.lower().startswith("socks5h://"):
        return "socks5://" + u.split("://", 1)[1]
    return u


def _four_part_line_to_url(line: str, scheme: str) -> str:
    line = line.strip()
    if not line or line.startswith("#"):
        raise ValueError("пустая строка прокси")
    if "://" in line:
        return proxy_url_for_aiogram(line)
    parts = line.split(":", 3)
    if len(parts) != 4:
        raise ValueError("ожидается host:port:user:pass (ровно четыре части через двоеточие)")
    host, port, user, password = parts
    if not port.isdigit():
        raise ValueError("port должен быть числом")
    scheme = (scheme or "socks5").strip().lower()
    if scheme == "socks5h":
        scheme = "socks5"
    if scheme not in {"socks5", "socks4", "http", "https"}:
        scheme = "socks5"
    user_q = quote(user, safe="")
    pass_q = quote(password, safe="")
    return f"{scheme}://{user_q}:{pass_q}@{host}:{port}"


def normalize_proxy_env(raw: str) -> str | None:
    """TELEGRAM_PROXY: полный URL или host:port:user:pass."""
    s = (raw or "").strip()
    if not s:
        return None
    return _four_part_line_to_url(s, "socks5")


def _is_scheme_line(line: str) -> bool:
    return line.strip().lower() in {"socks5", "socks5h", "socks4", "http", "https"}


def _skip_noise_line(line: str) -> bool:
    t = line.strip()
    if not t:
        return True
    if t.startswith("#"):
        return True
    if t.startswith(("from ", "import ", "class ", "def ", "@")):
        return True
    if t.startswith('"""') or t.startswith("'''"):
        return True
    if "BaseSettings" in t or "pydantic" in t or "Field(" in t:
        return True
    return False


def load_proxy_from_file(path: str) -> str | None:
    """Текстовый файл: строка host:port:user:pass (или URL) и отдельно строка схемы."""
    p = Path(path).expanduser()
    if not p.is_file():
        raise FileNotFoundError(f"файл прокси не найден: {p}")

    scheme = "socks5"
    credential_line: str | None = None

    for raw in p.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw.strip()
        if _skip_noise_line(line):
            continue
        if _is_scheme_line(line):
            scheme = line.strip().lower()
            continue
        if "://" in line:
            credential_line = line
            break
        parts = line.split(":", 3)
        if len(parts) == 4 and parts[1].isdigit() and parts[2] and parts[3]:
            credential_line = line
            break

    if not credential_line:
        return None
    return _four_part_line_to_url(credential_line, scheme)


def resolve_effective_proxy_url(*, env_value: str, file_path: str) -> str | None:
    if (env_value or "").strip():
        return normalize_proxy_env(env_value)
    if (file_path or "").strip():
        return load_proxy_from_file(file_path)
    return None
