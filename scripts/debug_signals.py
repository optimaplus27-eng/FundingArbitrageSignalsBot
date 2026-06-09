#!/usr/bin/env python3
"""Debug script to test signal generation with real data."""

import asyncio
import pandas as pd
from src.data.requests_fetcher import RequestsFetcher
from src.data.models import ExchangeConfig
from src.data.pipeline import calculate_metrics, normalize_and_group, validate_raw_data
from src.core.signal_engine import SignalEngine, SignalEngineConfig
from src.core.pnl_calculator import calculate_pnl

async def test():
    print("Testing AERGO arbitrage...")
    
    # Manual PnL test
    leg_a = {'exchange_id': 'bybit', 'funding_rate': -0.000173, 'mark_price': 1.0, 'commission': 0.0001}
    leg_b = {'exchange_id': 'binance', 'funding_rate': -0.002147, 'mark_price': 1.0, 'commission': 0.0001}
    
    pnl = calculate_pnl(10000.0, leg_a, leg_b)
    print(f"PnL test: spread={pnl['spread_fund']:.6f}, net_profit={pnl['net_profit']:.2f}")
    
    # Real data
    exchanges = ['binance', 'bybit']
    cfg_b = ExchangeConfig(id='binance', name='Binance', enabled=True, priority=['rest'], default_commission=0.0001)
    cfg_by = ExchangeConfig(id='bybit', name='Bybit', enabled=True, priority=['rest'], default_commission=0.0001)
    
    data_b = RequestsFetcher(cfg_b).fetch('binance', ['AERGO/USDT'])
    data_by = RequestsFetcher(cfg_by).fetch('bybit', ['AERGO/USDT'])
    
    if data_b and data_by:
        print(f"\nReal data:")
        print(f"  Binance: rate={data_b[0].funding_rate:.6f}")
        print(f"  Bybit: rate={data_by[0].funding_rate:.6f}")
        
        pnl = calculate_pnl(
            10000.0,
            {'exchange_id': 'bybit', 'funding_rate': data_by[0].funding_rate, 'mark_price': data_by[0].mark_price, 'commission': 0.0001},
            {'exchange_id': 'binance', 'funding_rate': data_b[0].funding_rate, 'mark_price': data_b[0].mark_price, 'commission': 0.0001}
        )
        print(f"  Manual PnL: net_profit=${pnl['net_profit']:.2f}")
    
    # Full pipeline
    print("\nFull pipeline test...")
    all_rows = []
    for ex_id in exchanges:
        cfg = ExchangeConfig(id=ex_id, name=ex_id.capitalize(), enabled=True, priority=['rest'], default_commission=0.0001)
        fetcher = RequestsFetcher(cfg)
        for sym in ['AERGO/USDT', 'ESPORTS/USDT', 'BTC/USDT']:
            data = fetcher.fetch(ex_id, [sym])
            if data:
                for d in data:
                    all_rows.append({
                        'exchange_id': ex_id,
                        'symbol': d.symbol,
                        'funding_rate': d.funding_rate,
                        'mark_price': d.mark_price,
                        'commission': 0.0001,
                    })
    
    df = pd.DataFrame(all_rows)
    df = validate_raw_data(df)
    df = normalize_and_group(df)
    df_metrics = calculate_metrics(df)
    
    print(f"Metrics shape: {df_metrics.shape}")
    print(df_metrics[['symbol', 'exchange_id', 'funding_rate']].to_string())
    
    engine = SignalEngine(SignalEngineConfig(trade_amount_per_leg=10000, liquidity_threshold=0.1, top_n=10))
    signals = engine.generate_signals(df_metrics, active_exchange_ids=exchanges)
    
    print(f"\nSignals: {len(signals)}")
    for sig in signals:
        print(f"  {sig.symbol}: {sig.leg_long_exchange} -> {sig.leg_short_exchange}, profit=${sig.net_profit:.2f}")

if __name__ == '__main__':
    asyncio.run(test())
