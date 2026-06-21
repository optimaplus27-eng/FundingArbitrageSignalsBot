"""Tests for security pre-flight check script."""

import pytest
from pathlib import Path
from scripts.security_check import (
    check_yaml_secrets,
    check_env_file,
    PLACEHOLDER_PATTERNS,
    SECRET_PATTERNS,
)


class TestPlaceholderPatterns:
    """Test placeholder detection patterns."""
    
    def test_detects_env_variable_placeholder(self):
        """Should detect ${VAR_NAME} pattern."""
        assert any(p.match("${BINANCE_API_KEY}") for p in PLACEHOLDER_PATTERNS)
    
    def test_detects_your_here_placeholder(self):
        """Should detect your_xxx_here pattern."""
        assert any(p.match("your_api_key_here") for p in PLACEHOLDER_PATTERNS)
        assert any(p.match("YOUR_SECRET_HERE") for p in PLACEHOLDER_PATTERNS)
    
    def test_detects_xxx_placeholder(self):
        """Should detect xxx pattern."""
        assert any(p.match("xxxx") for p in PLACEHOLDER_PATTERNS)
        assert any(p.match("XXXXXXXX") for p in PLACEHOLDER_PATTERNS)
    
    def test_detects_placeholder_word(self):
        """Should detect 'placeholder' word."""
        assert any(p.match("placeholder") for p in PLACEHOLDER_PATTERNS)
    
    def test_detects_angle_bracket_placeholder(self):
        """Should detect <value> pattern."""
        assert any(p.match("<your_token>") for p in PLACEHOLDER_PATTERNS)
    
    def test_detects_change_me(self):
        """Should detect change_me pattern."""
        assert any(p.match("change_me") for p in PLACEHOLDER_PATTERNS)
        assert any(p.match("CHANGE_ME") for p in PLACEHOLDER_PATTERNS)


class TestSecretPatterns:
    """Test secret detection patterns."""
    
    def test_detects_base64_like_secret(self):
        """Should detect Base64-like API secrets."""
        # 40+ character Base64 string
        secret = "V4VBsJhv9D8ZW06pKKdVZRyx8hzEKsUeWwBaPSNY2J08Ph0tVZAjQuB3VOhYSckO"
        assert any(p.match(secret) for p in SECRET_PATTERNS)
    
    def test_detects_hex_string(self):
        """Should detect hex string secrets."""
        hex_secret = "8d3f17c07772436cf985e58350c6d30463811b6189c4c7bffab3e06682888b39"
        assert any(p.match(hex_secret) for p in SECRET_PATTERNS)
    
    def test_detects_telegram_bot_token(self):
        """Should detect Telegram bot token pattern."""
        token = "8900568760:AAGtIgFJICL0fCoe-y0b5Ou608PWXZUIh38"
        assert any(p.match(token) for p in SECRET_PATTERNS)
    
    def test_detects_telegram_chat_id(self):
        """Should detect Telegram chat ID pattern."""
        chat_id = "8037233474"
        assert any(p.match(chat_id) for p in SECRET_PATTERNS)
    
    def test_does_not_detect_short_string(self):
        """Should not flag short strings as secrets."""
        short = "abc123"
        assert not any(p.match(short) for p in SECRET_PATTERNS)


class TestCheckYamlSecrets:
    """Test YAML security validation."""
    
    def test_safe_config_with_placeholders(self, tmp_path: Path):
        """Should pass when config uses placeholders."""
        config_content = """
exchanges:
  - id: binance
    api_key: ${BINANCE_API_KEY}
    api_secret: ${BINANCE_API_SECRET}
notifications:
  telegram:
    bot_token: ${TELEGRAM_BOT_TOKEN}
"""
        config_file = tmp_path / "exchanges.yaml"
        config_file.write_text(config_content)
        
        is_safe, warnings, errors = check_yaml_secrets(config_file)
        
        assert is_safe is True
        assert len(errors) == 0
        assert len(warnings) > 0  # Warnings about placeholders
    
    def test_detects_real_secrets(self, tmp_path: Path):
        """Should fail when config contains real-looking secrets."""
        config_content = """
exchanges:
  - id: binance
    api_key: W2DqwLxy3YQ8fKF2XZNOBeD7iWVbvo2wn6y3B7twpfOAL789cGvbMLWXMfzyZl8Y
    api_secret: V4VBsJhv9D8ZW06pKKdVZRyx8hzEKsUeWwBaPSNY2J08Ph0tVZAjQuB3VOhYSckO
"""
        config_file = tmp_path / "exchanges.yaml"
        config_file.write_text(config_content)
        
        is_safe, warnings, errors = check_yaml_secrets(config_file)
        
        assert is_safe is False
        assert len(errors) > 0
        assert "SECURITY" in errors[0] or "security" in errors[0].lower()
    
    def test_detects_telegram_secrets(self, tmp_path: Path):
        """Should detect Telegram credentials in YAML."""
        config_content = """
notifications:
  telegram:
    bot_token: 8900568760:AAGtIgFJICL0fCoe-y0b5Ou608PWXZUIh38
    chat_id: 8037233474
"""
        config_file = tmp_path / "exchanges.yaml"
        config_file.write_text(config_content)
        
        is_safe, warnings, errors = check_yaml_secrets(config_file)
        
        assert is_safe is False
        assert len(errors) > 0
    
    def test_empty_config(self, tmp_path: Path):
        """Should handle empty config gracefully."""
        config_file = tmp_path / "exchanges.yaml"
        config_file.write_text("")
        
        is_safe, warnings, errors = check_yaml_secrets(config_file)
        
        assert is_safe is True
        assert len(errors) == 0
        assert len(warnings) == 0
    
    def test_nonexistent_file(self, tmp_path: Path):
        """Should handle nonexistent file gracefully."""
        config_file = tmp_path / "nonexistent.yaml"
        
        is_safe, warnings, errors = check_yaml_secrets(config_file)
        
        assert is_safe is True
        assert len(errors) == 0
        assert len(warnings) == 0


class TestCheckEnvFile:
    """Test .env file validation."""
    
    def test_missing_env_file(self, tmp_path: Path):
        """Should detect missing .env file."""
        env_file = tmp_path / ".env"
        
        has_env, missing = check_env_file(env_file)
        
        assert has_env is False
        assert len(missing) > 0
    
    def test_empty_env_file(self, tmp_path: Path):
        """Should detect empty .env file."""
        env_file = tmp_path / ".env"
        env_file.write_text("")
        
        has_env, missing = check_env_file(env_file)
        
        assert has_env is True
        assert len(missing) > 0  # All required vars missing
    
    def test_complete_env_file(self, tmp_path: Path):
        """Should pass with complete .env file."""
        env_file = tmp_path / ".env"
        env_content = """
BINANCE_API_KEY=test_key
BINANCE_API_SECRET=test_secret
BYBIT_API_KEY=test_key
BYBIT_API_SECRET=test_secret
OKX_API_KEY=test_key
OKX_API_SECRET=test_secret
BITGET_API_KEY=test_key
BITGET_API_SECRET=test_secret
"""
        env_file.write_text(env_content)
        
        has_env, missing = check_env_file(env_file)
        
        assert has_env is True
        assert len(missing) == 0
    
    def test_partial_env_file(self, tmp_path: Path):
        """Should detect missing variables in partial .env."""
        env_file = tmp_path / ".env"
        env_content = """
BINANCE_API_KEY=test_key
BINANCE_API_SECRET=test_secret
"""
        env_file.write_text(env_content)
        
        has_env, missing = check_env_file(env_file)
        
        assert has_env is True
        assert len(missing) > 0  # Other vars missing
    
    def test_ignores_comments(self, tmp_path: Path):
        """Should ignore comments in .env file."""
        env_file = tmp_path / ".env"
        env_content = """
# This is a comment
BINANCE_API_KEY=test_key
# Another comment
BINANCE_API_SECRET=test_secret
BYBIT_API_KEY=test_key
BYBIT_API_SECRET=test_secret
OKX_API_KEY=test_key
OKX_API_SECRET=test_secret
BITGET_API_KEY=test_key
BITGET_API_SECRET=test_secret
"""
        env_file.write_text(env_content)
        
        has_env, missing = check_env_file(env_file)
        
        assert has_env is True
        assert len(missing) == 0
