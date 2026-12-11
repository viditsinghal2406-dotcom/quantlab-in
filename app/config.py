"""Settings loaded from config.yaml; MODE may be overridden from .env / environment."""
import os
from dataclasses import dataclass
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]


@dataclass(frozen=True)
class StrategyCfg:
    ma_days: int
    lookback_days: int
    skip_days: int
    max_positions: int
    buffer_rank: int
    atr_days: int
    atr_stop_mult: float


@dataclass(frozen=True)
class RiskCfg:
    capital_inr: float
    max_positions: int
    max_position_inr: float
    min_cash_inr: float
    kill_switch_drawdown: float
    max_orders_per_day: int
    fat_finger_pct: float
    high_risk_max_capital: float


@dataclass(frozen=True)
class CostsCfg:
    slippage_pct: float
    checked_on: str
    brokerage_pct: float
    stt_pct: float
    etf_stt_pct: float
    exchange_pct: float
    sebi_pct: float
    stamp_buy_pct: float
    gst_pct: float
    dp_per_scrip: float


@dataclass(frozen=True)
class DataCfg:
    cache_dir: str
    history_start: str


@dataclass(frozen=True)
class Config:
    mode: str
    strategy: StrategyCfg
    risk: RiskCfg
    costs: CostsCfg
    data: DataCfg


def load_config(path: str | Path = ROOT / "config.yaml") -> Config:
    with open(path, encoding="utf-8") as f:
        raw = yaml.safe_load(f)
    mode = os.environ.get("MODE", raw["mode"])
    return Config(
        mode=mode,
        strategy=StrategyCfg(**raw["strategy"]),
        risk=RiskCfg(**raw["risk"]),
        costs=CostsCfg(**raw["costs"]),
        data=DataCfg(**raw["data"]),
    )
