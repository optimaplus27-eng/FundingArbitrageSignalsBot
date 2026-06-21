#!/usr/bin/env python3
"""Security pre-flight check for Funding Arbitrage Signals Bot.

This script validates that no real secrets are committed to config files
and that environment variables are properly configured.

Usage:
    python scripts/security_check.py
"""

import os
import re
import sys
from pathlib import Path

import yaml


# Patterns that indicate placeholder values
PLACEHOLDER_PATTERNS = [
    re.compile(r"^\$\{.*\}$"),  # ${VAR_NAME}
    re.compile(r"^your_.*_here$", re.IGNORECASE),
    re.compile(r"^xxx+$", re.IGNORECASE),
    re.compile(r"^placeholder$", re.IGNORECASE),
    re.compile(r"^<.*>$"),
    re.compile(r"^change_me$", re.IGNORECASE),
]

# Patterns that look like real secrets (should NOT be in YAML)
SECRET_PATTERNS = [
    re.compile(r"^[A-Za-z0-9+/]{40,}={0,2}$"),  # Base64-like (API secrets)
    re.compile(r"^[a-f0-9]{32,}$", re.IGNORECASE),  # Hex strings
    re.compile(r"^\d{8,10}:[A-Za-z0-9_-]+$"),  # Telegram bot token
    re.compile(r"^-?\d{9,13}$"),  # Telegram chat ID
]

# Sensitive keys that should use env vars
SENSITIVE_KEYS = {
    "api_key",
    "api_secret",
    "api_passphrase",
    "bot_token",
    "chat_id",
    "password",
    "secret",
    "token",
}


def check_yaml_secrets(config_path: Path) -> tuple[bool, list[str], list[str]]:
    """Check YAML config for leaked secrets.
    
    Returns:
        Tuple of (is_safe, warnings, errors)
    """
    warnings = []
    errors = []
    
    if not config_path.exists():
        return True, warnings, errors
    
    with config_path.open(encoding="utf-8") as f:
        try:
            data = yaml.safe_load(f)
        except yaml.YAMLError as e:
            return False, warnings, [f"Invalid YAML: {e}"]
    
    if not isinstance(data, dict):
        return True, warnings, errors
    
    def check_value(key: str, value: any, path: str = "") -> None:
        current_path = f"{path}.{key}" if path else key
        
        if isinstance(value, str):
            is_placeholder = any(p.match(value) for p in PLACEHOLDER_PATTERNS)
            is_secret_like = any(p.match(value) for p in SECRET_PATTERNS)
            is_sensitive = any(sk in key.lower() for sk in SENSITIVE_KEYS)
            
            if is_sensitive and is_secret_like and not is_placeholder:
                errors.append(
                    f"🚨 SECURITY: Real secret detected at '{current_path}'. "
                    f"Use environment variables instead!"
                )
            elif is_sensitive and is_placeholder:
                warnings.append(
                    f"⚠️  Placeholder at '{current_path}' - ensure .env is configured"
                )
        
        elif isinstance(value, dict):
            for k, v in value.items():
                check_value(k, v, current_path)
        elif isinstance(value, list):
            for i, item in enumerate(value):
                check_value(f"[{i}]", item, current_path)
    
    check_value("root", data)
    return len(errors) == 0, warnings, errors


def check_env_file(env_path: Path) -> tuple[bool, list[str]]:
    """Check if .env file exists and has required variables.
    
    Returns:
        Tuple of (has_env, missing_vars)
    """
    required_vars = [
        "BINANCE_API_KEY",
        "BINANCE_API_SECRET",
        "BYBIT_API_KEY",
        "BYBIT_API_SECRET",
        "OKX_API_KEY",
        "OKX_API_SECRET",
        "BITGET_API_KEY",
        "BITGET_API_SECRET",
    ]
    
    if not env_path.exists():
        return False, required_vars
    
    with env_path.open(encoding="utf-8") as f:
        env_content = f.read()
    
    # Parse .env (simple key=value)
    env_vars = {}
    for line in env_content.splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, _, value = line.partition("=")
            env_vars[key.strip()] = value.strip()
    
    missing = []
    for var in required_vars:
        if var not in env_vars or not env_vars[var] or env_vars[var].startswith("your_"):
            missing.append(var)
    
    return True, missing


def check_git_tracked_secrets() -> list[str]:
    """Check if sensitive files are tracked by git.
    
    Returns:
        List of problematic files
    """
    problematic = []
    
    # Files that should NEVER be tracked
    sensitive_files = [".env", ".env.local", "secrets.yaml", "credentials.json"]
    
    for fname in sensitive_files:
        if Path(fname).exists():
            # Check if git tracks it
            result = os.popen(f"git ls-files {fname}").read().strip()
            if result:
                problematic.append(fname)
    
    return problematic


def main() -> int:
    """Run security checks and return exit code."""
    # Set UTF-8 encoding for Windows console
    if sys.platform == "win32":
        import codecs
        sys.stdout = codecs.getwriter("utf-8")(sys.stdout.buffer, "strict")
        sys.stderr = codecs.getwriter("utf-8")(sys.stderr.buffer, "strict")
    
    print("Security Pre-flight Check\n")
    
    config_path = Path("config/exchanges.yaml")
    env_path = Path(".env")
    env_example_path = Path(".env.example")
    
    all_ok = True
    
    # 1. Check YAML for secrets
    print("1. Checking config/exchanges.yaml for leaked secrets...")
    is_safe, warnings, errors = check_yaml_secrets(config_path)
    
    for warning in warnings:
        print(f"   [WARN] {warning}")
    
    for error in errors:
        print(f"   [ERROR] {error}")
        all_ok = False
    
    if is_safe and not warnings:
        print("   [OK] Config file is secure\n")
    elif is_safe:
        print("   [WARN] Config has placeholders (ensure .env is configured)\n")
    else:
        print("   [CRITICAL] Remove secrets from YAML immediately!\n")
    
    # 2. Check .env file
    print("2. Checking .env configuration...")
    has_env, missing = check_env_file(env_path)
    
    if not has_env:
        print(f"   [WARN] .env file not found")
        if env_example_path.exists():
            print(f"   [INFO] Copy .env.example to .env and fill in your credentials:")
            print(f"          cp .env.example .env\n")
        all_ok = False
    elif missing:
        print(f"   [WARN] Missing or empty variables in .env:")
        for var in missing:
            print(f"          - {var}")
        print(f"   [INFO] Edit .env and add your API credentials\n")
        all_ok = False
    else:
        print("   [OK] .env file exists and appears configured\n")
    
    # 3. Check git-tracked sensitive files
    print("3. Checking for sensitive files in git...")
    git_problems = check_git_tracked_secrets()
    
    if git_problems:
        print(f"   [CRITICAL] Sensitive files tracked by git:")
        for fname in git_problems:
            print(f"          - {fname}")
        print(f"   [INFO] Remove immediately:")
        print(f"          git rm --cached {' '.join(git_problems)}")
        print(f"          # Then rotate ALL exposed secrets!\n")
        all_ok = False
    else:
        print("   [OK] No sensitive files tracked by git\n")
    
    # Summary
    print("=" * 60)
    if all_ok:
        print("[OK] All security checks passed! Ready to run.")
        return 0
    else:
        print("[FAILED] Security issues detected. Please fix before running.")
        print("\n[WARNING] If you previously committed secrets:")
        print("   1. Remove them from git history")
        print("   2. ROTATE ALL EXPOSED API KEYS IMMEDIATELY")
        print("   3. Update .env with new credentials")
        return 1


if __name__ == "__main__":
    sys.exit(main())
