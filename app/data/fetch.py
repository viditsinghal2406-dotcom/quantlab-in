"""Download and cache prices for every universe the backtest needs.

Usage: python -m app.data.fetch [END_DATE]    (default: today)
"""
import sys
import datetime as dt
from concurrent.futures import ThreadPoolExecutor

from app.config import load_config
from app.data.base import DataError
from app.data.cache import CachedSource
from app.data.constituents import get_constituents
from app.data.yf import YFinanceSource

CORE_ETFS = ["NIFTYBEES", "JUNIORBEES", "GOLDBEES", "LIQUIDBEES"]
SECTOR_ETFS = ["BANKBEES", "PSUBNKBEES", "CPSEETF"]
ETFS = CORE_ETFS + SECTOR_ETFS
INDEX = ["^NSEI"]


def universe_symbols(cache_dir: str) -> list[str]:
    syms = set(ETFS) | set(INDEX)
    for name in ("nifty100", "nifty500", "niftymidcap150", "niftysmallcap250"):
        syms |= set(get_constituents(name, cache_dir))
    return sorted(syms)


def main(end: str) -> None:
    cfg = load_config()
    src = CachedSource(YFinanceSource(), cfg.data.cache_dir)
    syms = universe_symbols(cfg.data.cache_dir)
    failed = []

    def one(s):
        try:
            src.get_daily(s, cfg.data.history_start, end)
        except DataError:
            failed.append(s)

    with ThreadPoolExecutor(6) as ex:
        list(ex.map(one, syms))
    print(f"fetched {len(syms) - len(failed)}/{len(syms)} symbols to {end}; failed: {sorted(failed)}")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else dt.date.today().isoformat())
