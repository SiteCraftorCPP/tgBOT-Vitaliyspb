import tempfile
from pathlib import Path

from app.telegram_proxy import load_proxy_from_file, normalize_proxy_env, proxy_url_for_aiogram


def test_proxy_url_for_aiogram_strips_socks5h() -> None:
    assert proxy_url_for_aiogram("socks5h://u:p@10.0.0.1:1080") == "socks5://u:p@10.0.0.1:1080"


def test_normalize_host_port_user_pass() -> None:
    u = normalize_proxy_env("10.0.0.1:1080:u1:p1")
    assert u == "socks5://u1:p1@10.0.0.1:1080"


def test_normalize_full_url_socks5h() -> None:
    u = normalize_proxy_env("socks5h://u1:p1@10.0.0.1:1080")
    assert u == "socks5://u1:p1@10.0.0.1:1080"


def test_load_proxy_one_line_defaults_socks5() -> None:
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "p.txt"
        p.write_text("10.0.0.1:1080:u1:p1\n", encoding="utf-8")
        u = load_proxy_from_file(str(p))
        assert u == "socks5://u1:p1@10.0.0.1:1080"


def test_load_proxy_from_simple_file() -> None:
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "p.txt"
        p.write_text("socks5\n10.0.0.1:1080:u1:p1\n", encoding="utf-8")
        u = load_proxy_from_file(str(p))
        assert u == "socks5://u1:p1@10.0.0.1:1080"
