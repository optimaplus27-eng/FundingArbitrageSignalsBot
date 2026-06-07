#!/usr/bin/env python3
"""Check API keys configuration for exchanges."""

import sys
from pathlib import Path

# Add src to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.utils.config_manager import ConfigManager


def check_api_keys(config_path: str = "config/exchanges.yaml") -> bool:
    """Check if API keys are configured for any exchange."""
    manager = ConfigManager(config_path)
    config = manager.load()
    
    print("API Keys Configuration Status")
    print("=" * 50)
    
    all_empty = True
    for ex in config.exchanges:
        has_key = bool(ex.api_key)
        has_secret = bool(ex.api_secret)
        has_passphrase = bool(ex.api_passphrase)
        
        status = "[OK]" if (has_key and has_secret) else "[--]"
        print(f"{status} {ex.id.upper():10s} | API Key: {has_key} | Secret: {has_secret} | Passphrase: {has_passphrase}")
        
        if has_key and has_secret:
            all_empty = False
    
    print("=" * 50)
    
    if all_empty:
        print("\n[WARNING] No API keys configured. System will use public API only.")
        print("\nTo enable private API access:")
        print("  1. Edit config/exchanges.yaml")
        print("  2. Add your API keys:")
        print("     api_key: 'your_api_key'")
        print("     api_secret: 'your_api_secret'")
        print("     api_passphrase: 'your_passphrase'  # For OKX only")
        print("\n[WARNING] NEVER commit API keys to git!")
        print("Use environment variables or encrypted storage in production.")
        return False
    else:
        print("\n[OK] API keys configured for some exchanges.")
        return True


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Check API keys configuration")
    parser.add_argument(
        "--config",
        default="config/exchanges.yaml",
        help="Path to config file",
    )
    args = parser.parse_args()
    
    check_api_keys(args.config)
