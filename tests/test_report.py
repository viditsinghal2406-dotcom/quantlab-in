from quantlab.report import BENCH, MAIN, recommendation


def _table(p1, p2, bench=(0.7, 0.5)):
    """p1/p2: dict strategy-letter -> Sharpe."""
    t = {BENCH: {"p1": {"sharpe": bench[0]}, "p2": {"sharpe": bench[1]}}}
    for n in MAIN:
        k = n[0]
        t[n] = {"p1": {"sharpe": p1[k]}, "p2": {"sharpe": p2[k]}}
    return t


LOW = dict(A=0.1, B=0.1, C=0.1, D=0.1, E=0.1, F=0.1, G=0.1)


def test_stop_when_nothing_beats_the_benchmark():
    rec = recommendation(_table(LOW, LOW))
    assert rec["verdict"] == "STOP" and "winner" not in rec


def test_high_risk_winner_with_unconfirmed_low_risk_pick():
    p1 = dict(LOW, E=1.2, D=0.85)
    p2 = dict(LOW, E=1.4, D=0.45)                     # D fails confirmation (0.45 < 0.5)
    rec = recommendation(_table(p1, p2))
    assert rec["verdict"] == "RULE" and rec["winner"].startswith("E") and rec["winner_confirmed"]
    assert rec["best_low_risk"].startswith("D") and not rec["low_confirmed"]


def test_low_risk_winner_has_no_separate_pick_and_confirmation_is_required():
    p1 = dict(LOW, A=0.9)
    p2 = dict(LOW, A=0.4)
    rec = recommendation(_table(p1, p2))
    assert rec["winner"].startswith("A") and not rec["winner_confirmed"]


def test_alt_cash_rate_rows_can_flip_the_confirmation():
    t = _table(dict(LOW, E=1.2, D=0.85), dict(LOW, E=1.4, D=0.45))
    for k in "ABCDEFG":
        n = next(x for x in MAIN if x[0] == k)
        t[f"{k} (cash 6.5% flat)"] = {"p1": dict(t[n]["p1"]), "p2": dict(t[n]["p2"])}
    t["D (cash 6.5% flat)"]["p2"]["sharpe"] = 0.6
    t["Benchmark (cash 6.5% flat)"] = {"p1": {"sharpe": 0.55}, "p2": {"sharpe": 0.4}}
    rec = recommendation(t)
    assert not rec["low_confirmed"] and rec["alt"]["low_confirmed"] and rec["alt"]["best_low_risk"].startswith("D")
