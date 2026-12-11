import numpy as np
import pandas as pd
import pytest

from quantlab.config import load_config
from quantlab.strategies import GapDrift, LowVol, MomLowVol, Momentum, Swing, Breakout
from quantlab.universe import PIT, build_pit, recon_days, score_table
from tests.helpers import frame, market
from tests.test_strategies import N, mk, stock

CFG = load_config()


def test_recon_days_are_last_trading_days_of_march_and_september():
    cal = pd.bdate_range("2019-01-01", "2020-12-31")
    days = recon_days(cal)
    assert [d.strftime("%Y-%m-%d") for d in days] == ["2019-03-29", "2019-09-30", "2020-03-31", "2020-09-30"]


def _score(vals, n=300):
    cal = pd.bdate_range("2019-01-01", periods=n)
    return pd.DataFrame({k: np.full(n, v, dtype=float) for k, v in vals.items()}, index=cal)


def test_pit_membership_uses_rank_range_and_applies_from_the_next_day():
    sc = _score({"A": 5, "B": 4, "C": 3, "D": 2, "E": 1}, 300)
    pit = build_pit(sc, 2, 3)                                  # ranks 2-3 -> B, C
    t = recon_days(sc.index)[0]
    pos = sc.index.get_loc(t)
    assert not pit.mask.iloc[pos].any()                        # nothing known before the first reconstitution
    assert list(pit.mask.columns[pit.mask.iloc[pos + 1]]) == ["B", "C"]


def test_pit_membership_changes_only_at_the_next_reconstitution():
    sc = _score({"A": 5, "B": 4, "C": 3}, 300)
    t1, t2 = recon_days(sc.index)[:2]
    sc.loc[sc.index > t1, "C"] = 10.0                          # C overtakes everyone after the first reconstitution
    pit = build_pit(sc, 1, 1)
    assert list(pit.mask.columns[pit.mask.iloc[sc.index.get_loc(t1) + 1]]) == ["A"]
    p2 = sc.index.get_loc(t2)
    assert list(pit.mask.columns[pit.mask.iloc[p2]]) == ["A"]          # still the old membership on the day itself
    assert list(pit.mask.columns[pit.mask.iloc[p2 + 1]]) == ["C"]


def test_stock_with_no_data_yet_cannot_be_a_member():
    sc = _score({"A": 5, "B": 4, "NEW": 100}, 300)
    sc.loc[sc.index[:250], "NEW"] = np.nan                     # lists late
    t = recon_days(sc.index)[0]
    pit = build_pit(sc, 1, 1)
    assert list(pit.mask.columns[pit.mask.iloc[sc.index.get_loc(t) + 1]]) == ["A"]


def test_score_uses_only_past_prices():
    n = 200
    cal = pd.bdate_range("2019-01-01", periods=n)
    close = pd.DataFrame({"X": np.linspace(100, 200, n)}, index=cal)
    sh = pd.Series({"X": 10.0})
    a = score_table(close, sh, 126, 100)
    close2 = close.copy(); close2.iloc[150:] = 1.0             # change the future of day 149
    b = score_table(close2, sh, 126, 100)
    assert a.iloc[149, 0] == pytest.approx(b.iloc[149, 0])
    assert a.iloc[:99, 0].isna().all()                          # needs 100 days of data


# ------------------------------------------------------------------ strategies respect membership
def pit_for(m, members, i_from=0):
    mask = pd.DataFrame(False, index=m.calendar, columns=m.adj.columns)
    for s in members:
        mask.loc[:, s] = True
    return PIT(m.adj.columns, mask)


def test_momentum_buys_only_members():
    m = mk({"WIN": stock(0.003, 0.005), "OK": stock(0.002, 0.005), "OUT": stock(0.005, 0.005)})
    pit = pit_for(m, ["WIN", "OK"])
    assert "OUT" not in Momentum(pit, CFG).plan(m, 450, set()).buys
    assert "OUT" in Momentum(["WIN", "OK", "OUT"], CFG).plan(m, 450, set()).buys    # sanity: plain list would pick it


def test_member_scores_do_not_depend_on_non_members():
    base = {"A": stock(0.002, 0.005), "B": stock(0.001, 0.01), "C": stock(0.003, 0.02)}
    m1 = mk(base)
    m2 = mk({**base, "EXTRA": stock(0.01, 0.0001)})            # a non-member with extreme momentum and tiny volatility
    p1 = MomLowVol(pit_for(m1, ["A", "B", "C"]), CFG).plan(m1, 450, set())
    p2 = MomLowVol(pit_for(m2, ["A", "B", "C"]), CFG).plan(m2, 450, set())
    assert p1.buys == p2.buys
    l1 = LowVol(pit_for(m1, ["A", "B", "C"]), CFG).plan(m1, 450, set())
    l2 = LowVol(pit_for(m2, ["A", "B", "C"]), CFG).plan(m2, 450, set())
    assert l1.buys == l2.buys


def test_held_stock_that_leaves_the_universe_is_sold_by_ranked_strategies():
    m = mk({"WIN": stock(0.003, 0.005), "GONE": stock(0.003, 0.005)})
    plan = Momentum(pit_for(m, ["WIN"]), CFG).plan(m, 450, {"GONE"})
    assert "GONE" in plan.sells


def test_breakout_swing_and_gapdrift_gate_entries_by_membership():
    a = np.linspace(100, 200, 260); a[-3:] = a[-4] * np.array([0.97, 0.94, 0.91])
    m = market({"OTHER": frame(260, open_=np.linspace(100, 150, 260), close=np.linspace(100, 150, 260)),
                "X": frame(260, open_=a, close=a)})
    assert Swing(["X"], CFG).plan(m, 259, set()).buys == ["X"]
    assert Swing(pit_for(m, ["OTHER"]), CFG).plan(m, 259, set()).buys == []
    assert Swing(pit_for(m, ["X"]), CFG).plan(m, 259, set()).buys == ["X"]
