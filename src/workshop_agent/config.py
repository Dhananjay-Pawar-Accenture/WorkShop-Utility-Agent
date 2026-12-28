import os
from dataclasses import dataclass
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
# In a container, WORKSHOP_DATA_DIR points at the mounted volume (the source tree is read-only there).
DATA_DIR = Path(os.getenv("WORKSHOP_DATA_DIR") or PROJECT_ROOT / "data")


def _default_db() -> Path:
    base = Path(os.getenv("LOCALAPPDATA", Path.home()))
    return base / "workshop-agent" / "workshop.db"  # outside OneDrive on purpose


@dataclass
class Settings:
    claude_model: str = os.getenv("CLAUDE_MODEL", "claude-sonnet-5-5")
    claude_login_model: str | None = os.getenv("CLAUDE_LOGIN_MODEL") or None  # None = account default
    whisper_model: str = os.getenv("WHISPER_MODEL", "small")
    input_dir: Path = DATA_DIR / "input"
    output_dir: Path = DATA_DIR / "output"
    db_path: Path = Path(os.getenv("WORKSHOP_DB", _default_db()))


settings = Settings()