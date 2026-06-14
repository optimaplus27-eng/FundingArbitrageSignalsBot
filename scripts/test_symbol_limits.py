"""
Test script to determine optimal symbol limits for stable operation.
"""

import asyncio
import time
from src.data.fallback_adapter import FallbackAdapter


async def test_symbol_count(adapter: FallbackAdapter, count: int, label: str) -> dict:
    """Test fetching a specific number of symbols."""
    symbols = adapter.symbols[:count]
    
    print(f"\n{'='*60}")
    print(f"TEST: {label} ({count} symbols)")
    print(f"{'='*60}")
    
    start = time.time()
    results = {}
    errors = []
    
    for ex in adapter._exchanges.values():
        if not ex.enabled:
            continue
        
        t0 = time.time()
        try:
            data = await asyncio.wait_for(
                adapter.fetch_many(ex.id, symbols),
                timeout=60.0
            )
            elapsed = time.time() - t0
            results[ex.id] = {
                "success": True,
                "fetched": len(data),
                "elapsed": elapsed,
            }
            print(f"  {ex.id:10} OK  {len(data):3} symbols in {elapsed:.2f}s")
        except Exception as e:
            elapsed = time.time() - t0
            results[ex.id] = {
                "success": False,
                "error": str(e)[:100],
                "elapsed": elapsed,
            }
            errors.append(f"{ex.id}: {e}")
            print(f"  {ex.id:10} FAIL  {elapsed:.2f}s - {str(e)[:50]}")
    
    total_elapsed = time.time() - start
    
    return {
        "label": label,
        "symbol_count": count,
        "results": results,
        "errors": errors,
        "total_elapsed": total_elapsed,
    }


async def main():
    """Run tests with different symbol counts."""
    print("="*60)
    print("SYMBOL LIMIT STABILITY TEST")
    print("="*60)
    
    # Load adapter from config
    adapter = FallbackAdapter.from_yaml("config/exchanges.yaml")
    
    # Test different symbol counts
    test_cases = [
        (3, "Minimal (BTC, ETH, SOL)"),
        (10, "Small (10 symbols)"),
        (20, "Medium (20 symbols)"),
        (30, "Large (30 symbols)"),
        (43, "Full (all configured)"),
    ]
    
    all_results = []
    
    for count, label in test_cases:
        result = await test_symbol_count(adapter, count, label)
        all_results.append(result)
        
        # Brief pause between tests
        await asyncio.sleep(2)
    
    # Summary
    print("\n" + "="*60)
    print("SUMMARY")
    print("="*60)
    
    for result in all_results:
        status = "PASS" if not result["errors"] else "FAIL"
        print(f"\n{result['label']}")
        print(f"  Symbols: {result['symbol_count']}")
        print(f"  Status: {status}")
        print(f"  Time: {result['total_elapsed']:.2f}s")
        
        for ex_id, ex_result in result["results"].items():
            if ex_result["success"]:
                print(f"    {ex_id}: {ex_result['fetched']} symbols in {ex_result['elapsed']:.2f}s")
            else:
                print(f"    {ex_id}: FAILED - {ex_result.get('error', 'unknown')[:50]}")
        
        if result["errors"]:
            print(f"  Errors: {len(result['errors'])}")
            for err in result["errors"][:3]:
                print(f"    - {err[:80]}")
    
    # Recommendations
    print("\n" + "="*60)
    print("RECOMMENDATIONS")
    print("="*60)
    
    stable_counts = [
        r["symbol_count"] 
        for r in all_results 
        if not r["errors"] and r["total_elapsed"] < 30
    ]
    
    if stable_counts:
        optimal = max(stable_counts)
        print(f"\nOptimal symbol count: {optimal}")
        print(f"  - Up to {optimal} symbols should work reliably")
        print(f"  - Expected fetch time: ~{all_results[stable_counts.index(optimal)]['total_elapsed']:.1f}s")
    else:
        print("\nNo fully stable configuration found")
        print("  Consider reducing symbols or increasing timeouts")


if __name__ == "__main__":
    asyncio.run(main())
