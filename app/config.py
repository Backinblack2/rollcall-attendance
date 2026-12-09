from dataclasses import dataclass
from pathlib import Path
import os
from urllib.parse import urlsplit
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

@dataclass
class Settings:
    db_path: Path = Path(os.getenv("ATTENDANCE_DB", str(ROOT / "data/attendance.sqlite3")))
    pin: str = os.getenv("OPERATOR_PIN", "")
    threshold: float = float(os.getenv("MATCH_THRESHOLD", "0.30"))
    margin: float = float(os.getenv("MATCH_MARGIN", "0.05"))
    observations: int = int(os.getenv("CONFIRM_OBSERVATIONS", "3"))
    window: float = float(os.getenv("CONFIRM_WINDOW_SECONDS", "8"))
    frame_interval: int = int(os.getenv("FRAME_INTERVAL_MS", "1000"))
    autoload: bool = os.getenv("MODEL_AUTOLOAD", "1") == "1"
    ephemeral_storage: bool = os.getenv("EPHEMERAL_STORAGE", "0") == "1"
    frontend_origins: tuple[str, ...] = tuple(
        value.strip() for value in os.getenv("FRONTEND_ORIGINS", "").split(",") if value.strip())
    public_backend_url: str = os.getenv("PUBLIC_BACKEND_URL", os.getenv("RENDER_EXTERNAL_URL", "")).rstrip("/")

    def __post_init__(self):
        for origin in (*self.frontend_origins, *([self.public_backend_url] if self.public_backend_url else [])):
            parsed = urlsplit(origin)
            if (parsed.scheme not in ("http", "https") or not parsed.hostname or parsed.username
                    or parsed.password or parsed.path or parsed.query or parsed.fragment):
                raise ValueError("Deployment URLs must be exact http(s) origins without a trailing slash")
            if parsed.scheme != "https" and parsed.hostname not in ("localhost", "127.0.0.1", "::1"):
                raise ValueError("Public deployment URLs require HTTPS")
        if os.getenv("RENDER") == "true" and not self.pin:
            raise ValueError("Set a private OPERATOR_PIN in Render before starting the service")
        if not 0 < self.threshold < 1 or not 0 <= self.margin < 1:
            raise ValueError("Invalid matching settings")
        if not 2 <= self.observations <= 10 or not 2 <= self.window <= 60:
            raise ValueError("Invalid confirmation settings")
        if not 500 <= self.frame_interval <= 10000:
            raise ValueError("FRAME_INTERVAL_MS must be between 500 and 10000")
