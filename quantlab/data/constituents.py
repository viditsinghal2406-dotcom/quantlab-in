"""Current index constituents from NSE's published CSVs, cached as a dated copy.

Verified 2026-12-11: both hosts return HTTP 200 for these files when a browser User-Agent is sent.
Current constituents only, so every backtest on them has survivorship bias.
"""
import datetime as dt
from io import StringIO
from pathlib import Path

import pandas as pd
import requests

from quantlab.data.base import DataError

BASE = "https://nsearchives.nseindia.com/content/indices/"
FILES = {
    "nifty50": "ind_nifty50list.csv",
    "nifty100": "ind_nifty100list.csv",
    "niftymidcap150": "ind_niftymidcap150list.csv",
    "niftysmallcap250": "ind_niftysmallcap250list.csv",
    "nifty500": "ind_nifty500list.csv",
}
_HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120 Safari/537.36",
            "Referer": "https://www.niftyindices.com/"}


def _fetch(url: str) -> str:
    r = requests.get(url, headers=_HEADERS, timeout=30)
    r.raise_for_status()
    return r.text


def get_constituents(index_name: str, cache_dir, fetch=_fetch, today: str | None = None) -> list[str]:
    if index_name not in FILES:
        raise DataError(f"unknown index {index_name!r}; choose from {sorted(FILES)}")
    today = today or dt.date.today().isoformat()
    path = Path(cache_dir) / f"constituents_{index_name}_{today}.csv"
    text = path.read_text(encoding="utf-8") if path.exists() else fetch(BASE + FILES[index_name])
    try:
        symbols = pd.read_csv(StringIO(text))["Symbol"].dropna().astype(str).str.strip().tolist()
    except Exception as e:
        raise DataError(f"could not parse constituents for {index_name}: {e}") from e
    if not symbols:
        raise DataError(f"empty constituents for {index_name}")
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return symbols
