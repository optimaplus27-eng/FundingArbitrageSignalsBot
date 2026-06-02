#!/usr/bin/env python3
"""
Тест арбитражной ситуации с мок-данными.

Создаёт сценарий где на разных биржах funding rate отличается,
что позволяет выявить прибыльные arbitrage сигналы.
"""

import asyncio
from pathlib import Path
from typing import Any

import pandas as pd

from src.data.models import NormalizedFundingData, DataSourceKind
from src.data.pipeline import (
    validate_raw_data,
    normalize_and_group,
    calculate_metrics,
)
from src.core.signal_engine import SignalEngine
from src.utils.logging_setup import setup_logging

setup_logging()


async def create_arbitrage_scenario() -> None:
    """Создать мок-данные для тестирования арбитража."""
    
    # Сценарий: BTC имеет разные funding rates на разных биржах
    # Это должно создать arbitrage opportunity
    
    mock_data = [
        # BTC на binance - высокий funding rate (long выгоден)
        {
            "exchange_id": "binance",
            "symbol": "BTC/USDT",
            "funding_rate": 0.0002,  # 0.02% = 7.3% годовых
            "mark_price": 67_500.0,
            "open_interest": 5_000_000_000,
            "volume_24h": 25_000_000_000,
        },
        # BTC на bybit - низкий funding rate (short выгоден)
        {
            "exchange_id": "bybit",
            "symbol": "BTC/USDT",
            "funding_rate": 0.00005,  # 0.005% = 1.8% годовых
            "mark_price": 67_490.0,
            "open_interest": 3_000_000_000,
            "volume_24h": 15_000_000_000,
        },
        # BTC на okx - средний funding rate
        {
            "exchange_id": "okx",
            "symbol": "BTC/USDT",
            "funding_rate": 0.00012,  # 0.012% = 4.4% годовых
            "mark_price": 67_480.0,
            "open_interest": 2_500_000_000,
            "volume_24h": 12_000_000_000,
        },
        # ETH на binance
        {
            "exchange_id": "binance",
            "symbol": "ETH/USDT",
            "funding_rate": 0.00015,
            "mark_price": 3_500.0,
            "open_interest": 2_000_000_000,
            "volume_24h": 10_000_000_000,
        },
        # ETH на bybit
        {
            "exchange_id": "bybit",
            "symbol": "ETH/USDT",
            "funding_rate": 0.00008,
            "mark_price": 3_495.0,
            "open_interest": 1_500_000_000,
            "volume_24h": 8_000_000_000,
        },
    ]

    print("\n" + "="*80)
    print("🔍 ТЕСТ АРБИТРАЖНОГО СЦЕНАРИЯ")
    print("="*80)
    
    print("\n📊 Исходные данные по funding rates:")
    print("-" * 80)
    for data in mock_data:
        exchange = data["exchange_id"]
        symbol = data["symbol"]
        fr = data["funding_rate"]
        price = data["mark_price"]
        print(f"  {exchange:10} {symbol:10} funding={fr:8.6f} price=${price:12.2f}")

    # Конвертировать в DataFrame
    df = pd.DataFrame(mock_data)
    
    # Валидация
    print("\n✓ Валидация данных...")
    try:
        df_valid = validate_raw_data(df)
        print("  ✓ Валидация пройдена")
        print(f"    Валидных строк: {len(df_valid)}")
    except Exception as e:
        print(f"  ✗ Ошибка валидации: {e}")
        return

    # Нормализация и группировка
    print("\n✓ Нормализация и группировка...")
    try:
        grouped = normalize_and_group(df_valid)
        print(f"  ✓ Сгруппировано {len(grouped)} символов")
        for symbol, data_list in grouped.items():
            print(f"    - {symbol}: {len(data_list)} точек данных")
    except Exception as e:
        print(f"  ✗ Ошибка нормализации: {e}")
        return

    # Расчёт метрик
    print("\n✓ Расчёт метрик...")
    try:
        df_metrics = calculate_metrics(grouped)
        print(f"  ✓ Метрики рассчитаны для {len(df_metrics)} строк")
        print("\n  Структура DataFrame:")
        print(f"    Колонки: {list(df_metrics.columns)}")
    except Exception as e:
        print(f"  ✗ Ошибка расчёта метрик: {e}")
        return

    # Генерация сигналов
    print("\n✓ Генерация arbitrage сигналов...")
    try:
        engine = SignalEngine(
            liquidity_threshold=1_000_000,  # $1M минимум ликвидности
        )
        signals = await engine.generate_signals(df_metrics)
        print(f"  ✓ Сгенерировано {len(signals)} сигналов")
        
        if signals:
            print("\n🎯 НАЙДЕННЫЕ ARBITRAGE СИГНАЛЫ:")
            print("-" * 80)
            for i, signal in enumerate(signals, 1):
                print(f"\n  Сигнал #{i}:")
                print(f"    Пара: {signal.symbol}")
                print(f"    Long (покупать на):  {signal.leg_long_exchange:10} FR={signal.funding_rate_long:8.6f}")
                print(f"    Short (продавать):   {signal.leg_short_exchange:10} FR={signal.funding_rate_short:8.6f}")
                print(f"    Спред FR:            {signal.spread_fund:8.6f} ({signal.spread_fund*100:5.3f}%)")
                print(f"    Чистая прибыль:      ${signal.net_profit:12.2f} (за {signal.capital:,.0f} капитала)")
                print(f"    ROI:                 {signal.pnl_pct*100:5.2f}%")
                print(f"    Комиссия обе стороны: ${signal.total_commissions:10.2f}")
                print(f"    Liquidity Score:     {signal.liquidity_score:.2f}")
                print(f"    Источники:           {signal.source_status}")
        else:
            print("  ℹ️  Прибыльных arbitrage не найдено")
            print("     (спреды слишком маленькие или ликвидность недостаточна)")
    except Exception as e:
        print(f"  ✗ Ошибка генерации сигналов: {e}")
        import traceback
        traceback.print_exc()
        return

    print("\n" + "="*80)
    print("✅ ТЕСТ ЗАВЕРШЕН УСПЕШНО")
    print("="*80)


if __name__ == "__main__":
    asyncio.run(create_arbitrage_scenario())


if __name__ == "__main__":
    asyncio.run(create_arbitrage_scenario())
