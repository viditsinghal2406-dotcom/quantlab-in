from quantlab.config import load_config


def test_defaults_match_brief():
    c = load_config()
    assert c.mode == "paper"
    assert c.risk.max_positions == 5
    assert c.risk.max_position_inr == 10000
    assert c.risk.min_cash_inr == 2500
    assert c.risk.kill_switch_drawdown == 0.15
    assert c.risk.max_orders_per_day == 10
    assert c.risk.fat_finger_pct == 0.03
    assert c.strategy.ma_days == 200
    assert c.strategy.buffer_rank == 15
    assert c.strategy.atr_stop_mult == 2.5
    assert c.strategy.lookback_days == 252
    assert c.strategy.skip_days == 21
    assert c.costs.slippage_pct == 0.001
