import numpy as np
import pandas as pd
import pytest

from quantlab.backtest import run
from quantlab.config import load_config
from quantlab.report import clear_pass
from quantlab.strategies import GapDrift, MomLowVol, SectorRotation, TrendETF
from quantlab.strategy import mom_lowvol_scores
from tests.helpers import frame, market
from tests.test_strategies import N, mk, stock, trend

CFG = load_config()


def etfs(**mu):
    base = {"NIFTYBEES": 0.0005, "JUNIORBEES": 0.0004, "GOLDBEES": -0.0005, "LIQUIDBEES": 0.0001,
            "BANKBEES": 0.0003, "PSUBNKBEES": 0.0002, "CPSEETF": 0.0002}
    base.update(mu)
    return {s: stock(m, 0.0005) for s, m in base.items()}


# ------------------------------------------------------------------ H
def test_mom_lowvol_score_orders_high_momentum_low_vol_first():
    cols = {"S1": trend(0.002, 0.002, 300), "S2": trend(0.002, 0.02, 300),
            "S3": trend(0.0, 0.002, 300), "S4": trend(0.0, 0.02, 300)}
    sc = mom_lowvol_scores(pd.DataFrame(cols), 299, 252, 21)
    assert sc.idxmax() == "S1" and sc.idxmin() == "S4"
    assert sc["S2"] < sc["S1"] and sc["S3"] < sc["S1"]


def test_mom_lowvol_score_is_nan_without_full_history():
    df = pd.DataFrame({"X": trend(0.001, 0.01, 300)})
    df.iloc[100:130, 0] = np.nan
    assert np.isnan(mom_lowvol_scores(df, 299, 252, 21)["X"])


def test_mom_lowvol_ranks_before_the_200dma_filter_and_then_filters():
    frames = {"UP": stock(0.002, 0.005), "DOWN": stock(-0.002, 0.005)}
    m = mk(frames)
    plan = MomLowVol(["UP", "DOWN"], CFG).plan(m, 450, set())
    assert plan.buys == ["UP"]


# ------------------------------------------------------------------ I
def test_sector_rotation_can_pick_a_sector_etf():
    m = mk(etfs(BANKBEES=0.002))
    assert SectorRotation(CFG).plan(m, 450, set()).buys == ["BANKBEES"]


def test_sector_rotation_falls_back_to_liquidbees():
    neg = {k: -0.001 for k in ("NIFTYBEES", "JUNIORBEES", "GOLDBEES", "BANKBEES", "PSUBNKBEES", "CPSEETF")}
    m = mk(etfs(**neg))
    assert SectorRotation(CFG).plan(m, 450, set()).buys == ["LIQUIDBEES"]


def test_sector_rotation_knows_the_charge_kind_of_every_candidate():
    s = SectorRotation(CFG)
    for sym in s.risky + [s.cash_etf]:
        assert s.charge_kind(sym) in ("etf_equity", "etf_exempt")
    assert s.charge_kind("BANKBEES") == "etf_equity" and s.charge_kind("GOLDBEES") == "etf_exempt"


# ------------------------------------------------------------------ J
def test_trend_etf_holds_niftybees_above_200dma_and_liquid_below():
    up = mk(etfs(NIFTYBEES=0.001))
    assert TrendETF(CFG).plan(up, 450, set()).buys == ["NIFTYBEES"]
    dn = mk(etfs(NIFTYBEES=-0.001))
    assert TrendETF(CFG).plan(dn, 450, set()).buys == ["LIQUIDBEES"]


def test_trend_etf_switches_both_ways():
    dn = mk(etfs(NIFTYBEES=-0.001))
    p = TrendETF(CFG).plan(dn, 450, {"NIFTYBEES"})
    assert p.buys == ["LIQUIDBEES"] and p.sells == ["NIFTYBEES"]
    up = mk(etfs(NIFTYBEES=0.001))
    p = TrendETF(CFG).plan(up, 450, {"LIQUIDBEES"})
    assert p.buys == ["NIFTYBEES"] and p.sells == ["LIQUIDBEES"]


def test_trend_etf_stays_put_when_already_in_the_right_one():
    up = mk(etfs(NIFTYBEES=0.001))
    p = TrendETF(CFG).plan(up, 450, {"NIFTYBEES"})
    assert p.buys == [] and p.sells == []


# ------------------------------------------------------------------ K
M = 260


def jump_market(jump=1.06, vol_mult=4.0, drop_day=None, trend_dir=1):
    c = np.linspace(100, 150, M) if trend_dir > 0 else np.linspace(150, 100, M)
    c[-1] = c[-2] * jump
    v = np.full(M, 1_000_000.0)
    v[-1] = 1_000_000.0 * vol_mult
    f = frame(M, open_=c, close=c, volume=v)
    if drop_day is not None:
        f = f.drop(f.index[drop_day])
    return market({"OTHER": frame(M, open_=np.linspace(100, 150, M), close=np.linspace(100, 150, M)), "X": f})


def test_gap_drift_fires_only_with_both_jump_and_volume():
    assert GapDrift(["X"], CFG).plan(jump_market(), M - 1, set()).buys == ["X"]
    assert GapDrift(["X"], CFG).plan(jump_market(vol_mult=2.0), M - 1, set()).buys == []     # not loud enough
    assert GapDrift(["X"], CFG).plan(jump_market(jump=1.04), M - 1, set()).buys == []        # not big enough


def test_gap_drift_needs_the_stock_above_its_200dma():
    assert GapDrift(["X"], CFG).plan(jump_market(trend_dir=-1), M - 1, set()).buys == []


def test_gap_drift_ignores_stale_signal_day_or_previous_day():
    assert GapDrift(["X"], CFG).plan(jump_market(drop_day=M - 1), M - 1, set()).buys == []   # no bar on signal day
    assert GapDrift(["X"], CFG).plan(jump_market(drop_day=M - 2), M - 1, set()).buys == []   # no bar the day before


def test_gap_drift_does_not_retrigger_on_a_held_stock():
    assert GapDrift(["X"], CFG).plan(jump_market(), M - 1, {"X"}).buys == []


def test_gap_drift_plan_does_not_depend_on_future_data():
    a = jump_market()
    assert GapDrift(["X"], CFG).plan(a, M - 1, set()).buys == ["X"]
    c = np.linspace(100, 150, M); c[-1] = c[-2] * 1.06
    ext = np.concatenate([c, np.full(20, 10.0)])
    v = np.full(M + 20, 1_000_000.0); v[M - 1] = 4_000_000.0
    other = np.linspace(100, 150, M + 20)
    m = market({"OTHER": frame(M + 20, open_=other, close=other), "X": frame(M + 20, open_=ext, close=ext, volume=v)})
    assert GapDrift(["X"], CFG).plan(m, M - 1, set()).buys == ["X"]


def test_gap_drift_rules_are_the_fixed_ones():
    g = GapDrift(["X"], CFG)
    assert (g.trailing, g.stop_mult, g.max_hold_days, g.max_positions) == (False, 2.5, 40, 5)


def _engine_k(after):
    c = np.linspace(100, 150, M); c[-1] = c[-2] * 1.06
    arr = np.concatenate([c, after])
    v = np.full(len(arr), 1_000_000.0); v[M - 1] = 4_000_000.0
    other = np.linspace(100, 150, len(arr))
    m = market({"OTHER": frame(len(arr), open_=other, close=other), "X": frame(len(arr), open_=arr, close=arr, volume=v)})
    return run(GapDrift(["X"], CFG), m, 0, len(arr) - 1, CFG)


def test_gap_drift_time_exit_after_40_days():
    res = _engine_k(np.full(60, 159.0))
    sells = res.trades[res.trades.side == "SELL"]
    assert list(sells.reason) == ["time"]
    buy = res.trades[res.trades.side == "BUY"].iloc[0]
    assert 40 <= len(pd.bdate_range(buy["date"], sells.iloc[0]["date"])) - 1 <= 42


def test_gap_drift_stop_exit_when_price_collapses():
    res = _engine_k(np.concatenate([[159.0], np.full(5, 100.0)]))      # fills at 159, then collapses
    assert "stop" in set(res.trades[res.trades.side == "SELL"].reason)


# ------------------------------------------------------------------ clear_pass
def _t(p1, p2, b1=0.73, b2=0.52):
    return {"Benchmark: NIFTYBEES buy & hold": {"p1": {"sharpe": b1}, "p2": {"sharpe": b2}},
            "H: x": {"p1": {"sharpe": p1}, "p2": {"sharpe": p2}}}


def test_clear_pass_requires_margin_and_confirmation():
    assert clear_pass(_t(1.10, 0.6), "H: x")["passed"]                  # +0.37 and above in 2023+
    assert not clear_pass(_t(0.95, 0.6), "H: x")["passed"]              # +0.22: fails the margin
    assert not clear_pass(_t(1.10, 0.40), "H: x")["passed"]             # fails confirmation
    r = clear_pass(_t(1.10, 0.6), "H: x")
    assert r["gap1"] == pytest.approx(0.37) and r["confirmed"]
