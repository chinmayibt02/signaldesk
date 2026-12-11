"""Environment-backed settings.

Blank optional credentials stay blank. Callers treat that as "not configured"
and keep running on historical data.
"""

from __future__ import annotations

import os
import shutil
from datetime import date, timedelta
from pathlib import Path
from typing import Literal
from zoneinfo import ZoneInfo

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

PRD_UNIVERSE = (
    "RELIANCE.NS",
    "TCS.NS",
    "INFY.NS",
    "HDFCBANK.NS",
    "ICICIBANK.NS",
    "SBIN.NS",
    "ITC.NS",
    "LT.NS",
    "BHARTIARTL.NS",
    "TATAMOTORS.NS",
    "SUNPHARMA.NS",
    "AXISBANK.NS",
    "MARUTI.NS",
    "TATASTEEL.NS",
    "WIPRO.NS",
)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    signal_desk_data_dir: Path = Path("data")
    signal_desk_db_path: Path = Path("data/database/signal_desk.sqlite")
    signal_desk_timezone: str = "Asia/Kolkata"
    signal_desk_universe: str = Field(default=",".join(PRD_UNIVERSE))
    signal_desk_benchmark: str = "^NSEI"
    signal_desk_history_years: int = 5
    signal_desk_bar_interval: str = "1d"
    signal_desk_risk_free_rate: float = 0.0

    forecast_horizon_sessions: int = 20
    forecast_min_train_sessions: int = 252
    forecast_random_seed: int = 42

    paper_starting_capital: float = 100000
    paper_max_position: float = 0.10
    paper_max_sector: float = 0.25
    paper_min_cash: float = 0.20
    paper_max_drawdown: float = 0.10

    upstox_api_key: str = ""
    upstox_api_secret: str = ""
    upstox_access_token: str = ""
    upstox_redirect_uri: str = ""

    llm_provider: str = "groq"
    llm_model: str = ""
    groq_api_key: str = ""
    llm_timeout_seconds: float = 60
    llm_max_retries: int = 4
    llm_response_mode: Literal["auto", "json_schema", "json_object"] = "auto"
    # Stay under Groq free-tier TPM (often 8k). Used to pace multi-agent research.
    llm_tpm_limit: int = 4500

    def universe(self) -> list[str]:
        return [part.strip() for part in self.signal_desk_universe.split(",") if part.strip()]

    def upstox_token(self) -> str:
        return self.upstox_access_token.strip()

    def upstox_configured(self) -> bool:
        return bool(self.upstox_token())

    def llm_configured(self) -> bool:
        return (
            self.llm_provider.strip().lower() == "groq"
            and bool(self.groq_api_key.strip())
            and bool(self.llm_model.strip())
        )

    def zone(self) -> ZoneInfo:
        return ZoneInfo(self.signal_desk_timezone)

    def history_window(self, today: date | None = None) -> tuple[date, date]:
        """Inclusive start and end dates for the configured history length."""
        end = today or date.today()
        start = end - timedelta(days=365 * self.signal_desk_history_years)
        return start, end


def load_settings(root: Path) -> Settings:
    """Load settings and resolve data paths against the repository root."""
    env_path = root / ".env"
    settings = Settings(_env_file=env_path if env_path.is_file() else None)
    data_dir = settings.signal_desk_data_dir
    db_path = settings.signal_desk_db_path
    if not data_dir.is_absolute():
        data_dir = root / data_dir
    if not db_path.is_absolute():
        db_path = root / db_path

    # Vercel (and similar) ship a read-only app image; only /tmp is writable.
    if os.getenv("VERCEL") == "1" or os.getenv("SIGNALDESK_USE_TMP_DATA", "").strip() == "1":
        data_dir, db_path = _writable_runtime_paths(root, data_dir, db_path)

    return settings.model_copy(
        update={
            "signal_desk_data_dir": data_dir,
            "signal_desk_db_path": db_path,
        }
    )


def _writable_runtime_paths(root: Path, data_dir: Path, db_path: Path) -> tuple[Path, Path]:
    """Copy packaged SQLite into /tmp when the bundle path is not writable."""
    tmp_root = Path(os.getenv("SIGNALDESK_TMP_DIR", "/tmp/signaldesk"))
    tmp_root.mkdir(parents=True, exist_ok=True)
    tmp_db_dir = tmp_root / "database"
    tmp_db_dir.mkdir(parents=True, exist_ok=True)
    (tmp_root / "models").mkdir(parents=True, exist_ok=True)
    (tmp_root / "shock").mkdir(parents=True, exist_ok=True)

    dest_db = tmp_db_dir / "signal_desk.sqlite"
    packaged_db = root / "data" / "database" / "signal_desk.sqlite"
    if not dest_db.is_file():
        if packaged_db.is_file():
            shutil.copy2(packaged_db, dest_db)
        else:
            # Empty file so SQLite can open; stores create schema on first use.
            dest_db.touch()
    return tmp_root, dest_db
