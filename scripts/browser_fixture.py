"""Synthetic recognizer used only by the browser smoke test."""
import os
from pathlib import Path
from app.config import Settings
from app.main import create_app
from app.services.attendance import DomainError

class SyntheticRecognizer:
    status = "ready"
    def warmup(self):
        pass
    def embed(self, data):
        if not data:
            raise DomainError("No image.")
        return [1.0] + [0.0] * 511

app = create_app(Settings(db_path=Path(os.environ["BROWSER_TEST_DB"]), database_url="",
                          pin="browser-test-only", autoload=False), SyntheticRecognizer())
