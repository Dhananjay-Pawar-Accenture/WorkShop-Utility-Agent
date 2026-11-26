import os
from dataclasses import dataclass
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]


def _default_db() -> Path:
    base = Path(os.getenv("LOCALAPPDATA", Path.home()))
    return base / "workshop-agent" / "workshop.db"  # outside OneDrive on purpose


@dataclass
class Settings:
    claude_model: str = os.getenv("CLAUDE_MODEL", "claude-sonnet-5-5")
    claude_login_model: str | None = os.getenv("CLAUDE_LOGIN_MODEL") or None  # None = account default
    whisper_model: str = os.getenv("WHISPER_MODEL", "small")
    mask_pii: bool = os.getenv("MASK_PII", "false").lower() == "true"
    input_dir: Path = PROJECT_ROOT / "data" / "input"
    output_dir: Path = PROJECT_ROOT / "data" / "output"
    db_path: Path = Path(os.getenv("WORKSHOP_DB", _default_db()))


settings = Settings()