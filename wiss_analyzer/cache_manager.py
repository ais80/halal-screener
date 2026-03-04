"""
WISS - Cache Manager

Unified caching layer with TTL support. Uses the parent Tool/cache/
for shared macro data and a local wiss_analyzer/cache/ for WISS-specific data.
"""

import json
import logging
from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd

from . import config

logger = logging.getLogger(__name__)


class CacheManager:
    """JSON and CSV caching with time-to-live expiration."""

    def __init__(self) -> None:
        self.cache_dir = config.CACHE_DIR
        self.cache_dir.mkdir(parents=True, exist_ok=True)

    def _meta_path(self, name: str) -> Path:
        return self.cache_dir / f"{name}.meta.json"

    def _data_path(self, name: str, ext: str = "json") -> Path:
        return self.cache_dir / f"{name}.{ext}"

    def _is_fresh(self, name: str, ttl_hours: int) -> bool:
        """Check if cached data is still within TTL."""
        meta = self._meta_path(name)
        if not meta.exists():
            return False
        try:
            with open(meta) as f:
                info = json.load(f)
            cached_at = datetime.fromisoformat(info["cached_at"])
            return datetime.now() - cached_at < timedelta(hours=ttl_hours)
        except (json.JSONDecodeError, KeyError, ValueError):
            return False

    def _write_meta(self, name: str) -> None:
        with open(self._meta_path(name), "w") as f:
            json.dump({"cached_at": datetime.now().isoformat()}, f)

    # -- JSON cache --

    def save_json(self, name: str, data: dict | list) -> None:
        """Save data as JSON."""
        path = self._data_path(name, "json")
        with open(path, "w") as f:
            json.dump(data, f, indent=2, default=str)
        self._write_meta(name)
        logger.debug("Cached %s -> %s", name, path)

    def load_json(self, name: str, ttl_hours: int = 24) -> dict | list | None:
        """Load JSON if not expired."""
        if not self._is_fresh(name, ttl_hours):
            return None
        path = self._data_path(name, "json")
        if not path.exists():
            return None
        try:
            with open(path) as f:
                return json.load(f)
        except (json.JSONDecodeError, OSError):
            return None

    # -- CSV cache (for DataFrames) --

    def save_csv(self, name: str, df: pd.DataFrame) -> None:
        """Save DataFrame as CSV."""
        path = self._data_path(name, "csv")
        df.to_csv(path)
        self._write_meta(name)
        logger.debug("Cached %s -> %s", name, path)

    def load_csv(self, name: str, ttl_hours: int = 24) -> pd.DataFrame | None:
        """Load CSV if not expired."""
        if not self._is_fresh(name, ttl_hours):
            return None
        path = self._data_path(name, "csv")
        if not path.exists():
            return None
        try:
            return pd.read_csv(path, index_col=0)
        except Exception:
            return None

    # -- Convenience: fundamentals per ticker --

    @staticmethod
    def _normalize_ticker(ticker: str) -> str:
        """Normalize ticker for consistent cache keys (e.g. BRK.B -> BRK-B)."""
        return ticker.replace(".", "-")

    def save_fundamentals(self, ticker: str, data: dict) -> None:
        self.save_json(f"fund_{self._normalize_ticker(ticker)}", data)

    def load_fundamentals(self, ticker: str, ttl_hours: int = 24) -> dict | None:
        return self.load_json(f"fund_{self._normalize_ticker(ticker)}", ttl_hours)
