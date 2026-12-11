import pytest

from quantlab.config import load_config
from quantlab.costs import charges, fill_price

C = load_config().costs

# Hand calculation, rates as read from zerodha.com/charges on 2026-12-11 (delivery, NSE):
#   brokerage 0 | STT 0.1% each side, rounded to whole rupee (half up) | NSE txn 0.00307%
#   SEBI Rs10/crore | stamp 0.015% on BUY only, whole rupee | GST 18% on (brokerage+txn+SEBI)
#   DP Rs15.34 per scrip on SELL (Rs13 + Rs2.34 GST). Rounding follows Zerodha's own calculator
#   (zerodha.com/static/js/brokerage.js: STT and stamp via Math.round, other lines 2 dp).
#
# BUY 50 @ 200 = 10,000:
#   STT 10.00 -> 10 | txn 0.307 -> 0.31 | SEBI 0.01 | stamp 1.50 -> 2 | GST 0.18*(0.31+0.01)=0.0576 -> 0.06
#   total = 10 + 0.31 + 0.01 + 2 + 0.06 = 12.38
# SELL 50 @ 210 = 10,500:
#   STT 10.50 -> 11 | txn 0.32235 -> 0.32 | SEBI 0.0105 -> 0.01 | stamp 0 | GST 0.18*(0.32+0.01)=0.0594 -> 0.06
#   DP 15.34 -> total = 11 + 0.32 + 0.01 + 0.06 + 15.34 = 26.73
# round trip = 39.11


def test_buy_matches_hand_calculation():
    c = charges("BUY", 50, 200.0, C)
    assert c.brokerage == 0
    assert c.stt == 10
    assert c.exchange == 0.31
    assert c.sebi == 0.01
    assert c.stamp == 2
    assert c.gst == 0.06
    assert c.dp == 0
    assert c.total == pytest.approx(12.38, abs=1e-9)


def test_sell_matches_hand_calculation():
    c = charges("SELL", 50, 210.0, C)
    assert c.stt == 11
    assert c.exchange == 0.32
    assert c.sebi == 0.01
    assert c.stamp == 0
    assert c.gst == 0.06
    assert c.dp == 15.34
    assert c.total == pytest.approx(26.73, abs=1e-9)


def test_round_trip_total():
    assert charges("BUY", 50, 200.0, C).total + charges("SELL", 50, 210.0, C).total == pytest.approx(39.11, abs=1e-9)


def test_matches_zerodhas_own_calculator_formula_excluding_dp():
    # Zerodha's brokerage calculator (zerodha.com/static/js/brokerage.js, delivery, NSE) applied by hand to the
    # same trade, read 2026-12-11: turnover 20,500; STT round(20.5)=21; txn 0.00297%*20,500=0.61 + IPFT 0.02 = 0.63;
    # SEBI 0.02; GST 0.18*(0.63+0.02)=0.12; stamp round(1.5)=2; total 21+0.63+0.12+0.02+2 = 23.77.
    # (The calculator's JS still uses the older 0.00297% rate plus a Rs10/crore IPFT; this model uses the charges
    # page's 0.00307% and ignores IPFT. The two coincide to the paisa on this trade.)
    ours = charges("BUY", 50, 200.0, C).total + charges("SELL", 50, 210.0, C, dp=False).total
    assert ours == pytest.approx(23.77, abs=1e-9)


# ETFs (support.zerodha.com "stt-etfs" and "charges-for-trading-in-liquidbees", read 2026-12-11):
# gold and liquid ETFs: no STT. Other (equity) ETFs: STT 0.001% on the SELL side only for delivery.
# All other lines treated like equity (Liquid BeES page shows an older 0.00297% and a Rs9.50+GST DP; we keep the
# equity figures, which are slightly higher, i.e. conservative).
def test_equity_etf_buy_has_no_stt_and_sell_has_tiny_stt():
    buy = charges("BUY", 50, 200.0, C, kind="etf_equity")
    assert buy.stt == 0 and buy.total == pytest.approx(2.38, abs=1e-9)   # 0.31 + 0.01 + stamp 2 + gst 0.06
    assert charges("SELL", 1000, 100.0, C, kind="etf_equity").stt == 1   # 0.001% of 100,000 = 1.00
    assert charges("SELL", 50, 210.0, C, kind="etf_equity").stt == 0     # 0.105 rounds to 0


def test_gold_and_liquid_etfs_pay_no_stt_at_all():
    assert charges("SELL", 1000, 100.0, C, kind="etf_exempt").stt == 0
    assert charges("BUY", 1000, 100.0, C, kind="etf_exempt").stt == 0


def test_unknown_kind_rejected():
    with pytest.raises(ValueError):
        charges("BUY", 1, 100.0, C, kind="crypto")


def test_dp_charge_does_not_depend_on_quantity():
    assert charges("SELL", 1, 100.0, C).dp == charges("SELL", 500, 100.0, C).dp == 15.34


def test_dp_can_be_waived_for_second_sale_of_same_scrip_same_day():
    assert charges("SELL", 10, 100.0, C, dp=False).dp == 0


def test_slippage_hurts_both_sides():
    assert fill_price(200.0, "BUY", 0.001) == pytest.approx(200.2)
    assert fill_price(200.0, "SELL", 0.001) == pytest.approx(199.8)


def test_rejects_bad_side():
    with pytest.raises(ValueError):
        charges("HOLD", 1, 100.0, C)


def test_config_records_when_rates_were_checked():
    assert C.checked_on == "2026-12-11"
