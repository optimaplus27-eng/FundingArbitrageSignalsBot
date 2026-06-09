#!/usr/bin/env python3
"""Debug liquidity score."""

import asyncio
import pandas as pd
from src.data.requests_fetcher import RequestsFetcher
from src.data.models import ExchangeConfig
from src.data.pipeline import calculate_metrics, normalize_and_group, validate_raw_data

async def test():
    exchanges = ['binance', 'bybit']
    all_rows = []
    
    for ex_id in exchanges:
        cfg = ExchangeConfig(id=ex_id, name=ex_id.capitalize(), enabled=True, priority=['rest'], default_commission=0.0001)
        fetcher = RequestsFetcher(cfg)
        for sym in ['AERGO/USDT', 'BTC/USDT']:
            data = fetcher.fetch(ex_id, [sym])
            if data:
                for d in data:
                    all_rows.append({
                        'exchange_id': ex_id,
                        'symbol': d.symbol,
                        'funding_rate': d.funding_rate,
                        'mark_price': d.mark_price,
                        'open_interest': d.open_interest or 0,
                        'volume_24h': d.volume_24h or 0,
                        'commission': 0.0001,
                    })
    
    df = pd.DataFrame(all_rows)
    print("Raw data:")
    print(df[['symbol', 'exchange_id', 'open_interest', 'volume_24h']].to_string())
    
    df = validate_raw_data(df)
    df = normalize_and_group(df)
    df_metrics = calculate_metrics(df)
    
    print("\nMetrics:")
    print(df_metrics[['symbol', 'exchange_id', 'liquidity_score', 'avg_spread']].to_string())

if __name__ == '__main__':
    asyncio.run(test())
