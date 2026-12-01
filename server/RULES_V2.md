# V0.8 规则 JSON（示例见 examples/rule_v2.json）
仅合成行情纸面执行；MT5 只读数据区不参与成交。不是通用 Python/MQL 执行器，也不是任何已回测的私有策略。
V1 仍兼容。V2: direction=both/long/short；entry.streak 连续方向K数，range_lookback 为信号K之前平均高低差（不是ATR），min_body_ratio 为信号实体/平均高低差，breakout_lookback 为收盘突破此前N根高低价，0关闭。入场在下一根合成K线开盘；退出 reverse_bars 连续反向K、stop_range_mult 平均高低差倍数、target_r 止盈R倍数（0关闭）、max_bars 持仓K数（含入场K）。同根同时触及止盈止损先按止损；跳空止损按不利开盘；止盈不模拟正向跳空改善。risk.cooldown_bars 退出后等待的完整K数；max_session_loss 是累计已实现模拟亏损阈值，不是最大可亏金额，跳空可超过；触发锁定需重新发布；cost_per_unit 为每笔往返单位成本。盈亏仍为价格差乘数量减成本，不代表真实美元盈亏。暂停清除未成交信号，已有持仓冻结；重启暂停，必须处理旧持仓。单一会话，不做任意代码执行。
