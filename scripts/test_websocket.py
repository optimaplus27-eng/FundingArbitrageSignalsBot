#!/usr/bin/env python3
"""Test WebSocket fetch."""

import asyncio
import sys
import websockets
import json

async def test_binance_websocket():
    """Test Binance WebSocket for funding rates."""
    print("Testing Binance WebSocket...")
    
    # Binance Futures WebSocket endpoint
    ws_url = "wss://fstream.binance.com/ws/btcusdt@fundingRate"
    
    try:
        async with websockets.connect(ws_url) as websocket:
            print(f"  [OK] Connected to WebSocket")
            
            # Wait for message
            message = await asyncio.wait_for(websocket.recv(), timeout=10)
            data = json.loads(message)
            
            print(f"  [OK] Received: {json.dumps(data, indent=2)}")
            
            if 'fundingRate' in data:
                print(f"  Funding Rate: {data['fundingRate']}")
                print(f"  Symbol: {data.get('symbol', 'BTCUSDT')}")
                return True
            
            return True
            
    except Exception as e:
        print(f"  [ERROR] {type(e).__name__}: {e}")
        return False


async def main():
    print("=" * 60)
    print("WebSocket Test")
    print("=" * 60)
    print()
    
    result = await test_binance_websocket()
    
    print()
    if result:
        print("SUCCESS! WebSocket works.")
        print("Solution: Use WebSocket fetcher instead of REST")
    else:
        print("FAILED! WebSocket also blocked.")
    
    print("=" * 60)
    return 0


if __name__ == "__main__":
    exit_code = asyncio.run(main())
    sys.exit(exit_code)
