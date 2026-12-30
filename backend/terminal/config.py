"""Runtime configuration. Every value can be overridden with a TERMINAL_* environment variable."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict

from .compact import COMPACT

UI = Path(__file__).parent / "ui"  # present only in the Vercel bundle


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="TERMINAL_", env_file=".env", extra="ignore")

    data_dir: Path = Path("/tmp/terminal" if COMPACT else "data")
    # Compact hosting has no user accounts. Set this to ask every visitor for one shared password.
    password: str = ""
    # "simulated" exists for tests and demos only. It is never selected automatically, and the UI shows
    # a permanent banner while it is on.
    data_provider: Literal["yahoo", "simulated"] = "yahoo"
    static_dir: Path | None = UI if UI.exists() else None

    # security
    cookie_secure: bool = True
    allowed_origins: str = ""  # comma separated extra origins; same-origin is always allowed
    session_hours: int = 12
    login_max_failures: int = 5
    login_lockout_minutes: int = 15
    require_second_approver: bool = True

    # streaming
    live_max_age_s: int = 60
    delayed_max_age_s: int = 20 * 60
    poll_interval_s: float = 5.0
    ws_silence_s: float = 30.0
    max_symbols_per_client: int = 60

    # news
    news_refresh_s: int = 120
    news_min_relevance: float = 0.35
    news_max_feed_age_min: int = 30
    google_news: bool = True

    # sentiment
    finbert_model: str = "ProsusAI/finbert"
    finbert_revision: str | None = None  # pin to a commit hash in production
    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    embedding_revision: str | None = None
    enable_transformers: bool = True

    # market assumptions (annual, decimal). Review these; they feed CAPM, Sharpe and option pricing.
    risk_free_rate: float = 0.065
    equity_risk_premium: float = 0.07
    tax_rate: float = 0.25
    base_currency: str = "INR"  # capital, holdings and position sizes are in this currency
    benchmark: str = "^NSEI"
    trading_days: int = 252

    # firm risk limits used by the recommendation engine
    risk_per_trade: float = 0.005
    max_position_weight: float = 0.10
    target_position_vol: float = 0.02  # max contribution of one position to annual portfolio vol
    max_adv_participation: float = 0.05
    round_trip_cost_bps: float = 30.0

    # Load the NSE company list and the end-of-day F&O file automatically
    auto_reference: bool = True

    heavy_workers: int = 3


@lru_cache
def get_settings() -> Settings:
    s = Settings()
    s.data_dir.mkdir(parents=True, exist_ok=True)
    return s
