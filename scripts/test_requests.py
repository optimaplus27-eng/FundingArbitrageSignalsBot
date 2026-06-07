#!/usr/bin/env python3
"""Test with requests library (like RestSharp in OsEngine)."""

import requests
import hmac
import hashlib
import time

BASE_URL = "https://fapi.binance.com"

def test_public_api():
    """Test public API endpoint."""
    print("Testing Binance Public API (requests library)...")
    
    try:
        response = requests.get(f"{BASE_URL}/fapi/v1/time", timeout=10)
        print(f"  Status: {response.status_code}")
        print(f"  Content: {response.text}")
        
        if response.status_code == 200:
            print("  [OK] Public API works!")
            return True
        else:
            print(f"  [FAILED] Status {response.status_code}")
            return False
            
    except Exception as e:
        print(f"  [ERROR] {type(e).__name__}: {e}")
        return False


def test_funding_rate():
    """Test funding rate endpoint."""
    print("\nTesting Binance Funding Rate (requests library)...")
    
    try:
        response = requests.get(f"{BASE_URL}/fapi/v1/premiumIndex?symbol=BTCUSDT", timeout=10)
        print(f"  Status: {response.status_code}")
        
        if response.status_code == 200:
            data = response.json()
            print(f"  [OK] Funding rate: {data.get('lastFundingRate')}")
            print(f"  Mark price: {data.get('markPrice')}")
            return True
        else:
            print(f"  [FAILED] Status {response.status_code}")
            print(f"  Response: {response.text}")
            return False
            
    except Exception as e:
        print(f"  [ERROR] {type(e).__name__}: {e}")
        return False


def main():
    print("=" * 60)
    print("Requests Library Test (like OsEngine RestSharp)")
    print("=" * 60)
    print()
    
    result1 = test_public_api()
    result2 = test_funding_rate()
    
    print()
    print("=" * 60)
    if result1 and result2:
        print("SUCCESS! requests library works like OsEngine.")
        print("Solution: Replace CCXT with direct requests calls")
    else:
        print("FAILED! requests also blocked.")
    print("=" * 60)
    
    return 0


if __name__ == "__main__":
    exit_code = main()
    import sys
    sys.exit(exit_code)
