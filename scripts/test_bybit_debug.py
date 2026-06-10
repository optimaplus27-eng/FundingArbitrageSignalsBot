#!/usr/bin/env python3
"""Test Bybit API with debug output."""

import requests
import json

# Current Bybit API key from config
API_KEY = "pCARKBUkGGdf59uWJR"
API_SECRET = "ZeAFeZ8kLvBo5G89botyP87FxXAnFpuj9VZT"

print("Testing Bybit API...")
print(f"API Key: {API_KEY[:10]}...")
print()

# Test 1: Public API (no auth)
print("1. Testing Public API (no auth)...")
try:
    response = requests.get(
        "https://api.bybit.com/v5/market/tickers",
        params={"category": "linear", "symbol": "BTCUSDT"},
        timeout=10
    )
    print(f"Status: {response.status_code}")
    print(f"Response: {json.dumps(response.json(), indent=2)}")
except Exception as e:
    print(f"Error: {e}")

print()
print("2. Testing Private API (with auth)...")
# Test 2: Private API (requires auth)
try:
    import time
    import hmac
    
    timestamp = str(int(time.time() * 1000))
    recv_window = "5000"
    key = API_KEY
    secret = API_SECRET
    
    param_str = f"timestamp={timestamp}&recvWindow={recv_window}&symbol=BTCUSDT"
    signature = hmac.new(
        secret.encode("utf-8"),
        param_str.encode("utf-8"),
        digestmod="sha256"
    ).hexdigest()
    
    headers = {
        "X-BAPI-API-KEY": key,
        "X-BAPI-TIMESTAMP": timestamp,
        "X-BAPI-RECV-WINDOW": recv_window,
        "X-BAPI-SIGN": signature,
    }
    
    response = requests.get(
        "https://api.bybit.com/v5/market/tickers",
        params={"category": "linear", "symbol": "BTCUSDT"},
        headers=headers,
        timeout=10
    )
    
    print(f"Status: {response.status_code}")
    print(f"Response: {json.dumps(response.json(), indent=2)}")
    
except Exception as e:
    print(f"Error: {e}")
