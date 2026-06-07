#!/usr/bin/env python3
"""Debug OKX API response."""

import requests

url = "https://www.okx.com/api/v5/market/tickers"
params = {"instType": "SWAP", "instId": "BTC-USDT-SWAP"}

response = requests.get(url, params=params, timeout=10)
print(f"Status: {response.status_code}")
print(f"Response: {response.text}")
