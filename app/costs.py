"""Zerodha delivery (CNC) charges and slippage. Rates live in config.yaml (with the date checked).

Rounding follows Zerodha's own calculator: STT and stamp duty to the whole rupee (half up),
the other lines to 2 decimals.
"""
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal


def _q(x: float, places: int) -> float:
    """Round half up. Goes via round(x, 8) first so float noise (1.4999999999) cannot flip a .5."""
    step = Decimal(1).scaleb(-places)
    return float(Decimal(str(round(x, 8))).quantize(step, rounding=ROUND_HALF_UP))


@dataclass(frozen=True)
class Charges:
    brokerage: float
    stt: float
    exchange: float
    sebi: float
    stamp: float
    gst: float
    dp: float

    @property
    def total(self) -> float:
        return round(self.brokerage + self.stt + self.exchange + self.sebi + self.stamp + self.gst + self.dp, 2)


KINDS = ("equity", "etf_equity", "etf_exempt")


def charges(side: str, qty: int, price: float, cfg, dp: bool = True, kind: str = "equity") -> Charges:
    """All charges for one delivery order. `dp=False` skips the DP charge (already paid for this scrip today).

    kind: "equity" (STT both sides), "etf_equity" (STT only on the sell side, at cfg.etf_stt_pct) or
    "etf_exempt" (gold / liquid ETFs: no STT).
    """
    if side not in ("BUY", "SELL"):
        raise ValueError(f"side must be BUY or SELL, got {side!r}")
    if kind not in KINDS:
        raise ValueError(f"kind must be one of {KINDS}, got {kind!r}")
    value = qty * price
    stt_rate = {"equity": cfg.stt_pct,
                "etf_equity": cfg.etf_stt_pct if side == "SELL" else 0.0,
                "etf_exempt": 0.0}[kind]
    brokerage = _q(value * cfg.brokerage_pct, 2)
    exchange = _q(value * cfg.exchange_pct, 2)
    sebi = _q(value * cfg.sebi_pct, 2)
    return Charges(
        brokerage=brokerage,
        stt=_q(value * stt_rate, 0),
        exchange=exchange,
        sebi=sebi,
        stamp=_q(value * cfg.stamp_buy_pct, 0) if side == "BUY" else 0.0,
        gst=_q(cfg.gst_pct * (brokerage + exchange + sebi), 2),
        dp=cfg.dp_per_scrip if side == "SELL" and dp else 0.0,
    )


def fill_price(price: float, side: str, slippage_pct: float) -> float:
    """Price after slippage: buys fill higher, sells lower."""
    return price * (1 + slippage_pct) if side == "BUY" else price * (1 - slippage_pct)
