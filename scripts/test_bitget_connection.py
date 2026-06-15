"""Test BitGet API connection."""
import asyncio
from pathlib import Path
from src.data.fallback_adapter import FallbackAdapter
from src.utils.config_manager import ConfigManager


async def main():
    print("=" * 60)
    print("BitGet Connection Test")
    print("=" * 60)
    
    # Load config
    config_path = Path("config/exchanges.yaml")
    manager = ConfigManager(config_path)
    cfg = manager.load()
    
    # Find BitGet config
    bitget_cfg = next((ex for ex in cfg.exchanges if ex.id == 'bitget'), None)
    if not bitget_cfg:
        print("[ERROR] BitGet not found in config!")
        return
    
    print(f"\n[OK] BitGet found in config:")
    print(f"   ID: {bitget_cfg.id}")
    print(f"   Name: {bitget_cfg.name}")
    print(f"   Enabled: {bitget_cfg.enabled}")
    print(f"   API Key: {bitget_cfg.api_key[:10]}...")
    print(f"   API Secret: {'*' * len(bitget_cfg.api_secret)}")
    print(f"   Passphrase: {bitget_cfg.api_passphrase}")
    print(f"   Symbol Format: {bitget_cfg.symbol_format}")
    print(f"   Commission: {bitget_cfg.commission}")
    
    # Create adapter
    adapter = FallbackAdapter.from_yaml(str(config_path))
    
    # Check config
    print(f"\n[CONFIG] Exchange configs:")
    for ex in adapter._exchanges.values():
        has_key = bool(ex.api_key)
        print(f"   {ex.id}: api_key={has_key}, enabled={ex.enabled}")
    
    # Test fetch
    symbols = ["BTC/USDT", "ETH/USDT"]
    print(f"\n[TEST] Fetch for symbols: {symbols}")
    
    try:
        data = await adapter.fetch_many('bitget', symbols)
        print(f"[OK] Fetch successful! Got {len(data)} data points")
        
        if data:
            for d in data[:3]:
                print(f"   - {d.symbol}: funding={d.funding_rate:.6f}, price={d.mark_price:.2f}")
    except Exception as e:
        print(f"[ERROR] Fetch failed: {e}")
    
    # Check status
    print("\n[STATUS] Exchange Status:")
    for ex_id in ['binance', 'bybit', 'okx', 'bitget']:
        status = adapter.get_status(ex_id)
        print(f"   {ex_id}: {status.indicator} (source={status.active_source})")
    
    print("\n" + "=" * 60)


if __name__ == "__main__":
    asyncio.run(main())
