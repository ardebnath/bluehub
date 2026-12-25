from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


def load_local_environment() -> None:
    """Read simple KEY=VALUE settings without requiring another package."""
    env_file = BASE_DIR / ".env"
    if not env_file.exists():
        return
    for raw_line in env_file.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        name, value = line.split("=", 1)
        name, value = name.strip(), value.strip().strip("\"'")
        if name:
            os.environ.setdefault(name, value)


load_local_environment()

DEFAULT_DATA_DIR = Path(os.getenv("BLUEHUB_DATA_DIR", str(BASE_DIR / "clint_data")))


def _csv(name: str, default: str = "") -> tuple[str, ...]:
    return tuple(
        item.strip() for item in os.getenv(name, default).split(",") if item.strip()
    )


@dataclass(frozen=True)
class Settings:
    data_dir: Path = DEFAULT_DATA_DIR
    admin_username: str = os.getenv("BLUEHUB_ADMIN_USERNAME", "").strip().casefold()
    database_url: str = os.getenv(
        "BLUEHUB_DATABASE_URL", f"sqlite:///{(DEFAULT_DATA_DIR / 'rooms.db').as_posix()}"
    )
    session_seconds: int = int(os.getenv("BLUEHUB_SESSION_SECONDS", "2592000"))
    invitation_seconds: int = int(os.getenv("BLUEHUB_INVITATION_SECONDS", "604800"))
    cookie_secure: bool = os.getenv("BLUEHUB_COOKIE_SECURE", "false").lower() == "true"
    public_base_url: str = os.getenv("PUBLIC_BASE_URL", "http://127.0.0.1:8000").rstrip(
        "/"
    )
    allowed_origins: tuple[str, ...] = _csv("BLUEHUB_ALLOWED_ORIGINS")
    stun_urls: tuple[str, ...] = _csv(
        "BLUEHUB_STUN_URLS", "stun:stun.l.google.com:19302"
    )
    turn_url: str = os.getenv("BLUEHUB_TURN_URL", "").strip()
    turn_username: str = os.getenv("BLUEHUB_TURN_USERNAME", "").strip()
    turn_credential: str = os.getenv("BLUEHUB_TURN_CREDENTIAL", "").strip()
    max_message_bytes: int = 131072


settings = Settings()
