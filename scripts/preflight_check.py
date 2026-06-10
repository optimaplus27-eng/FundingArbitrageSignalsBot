#!/usr/bin/env python3
"""
Pre-flight check script for Docker container.
Validates all dependencies, configurations, and environment before starting the application.
"""

from __future__ import annotations

import os
import sys
import importlib.util
import json
from pathlib import Path
from typing import NamedTuple

# ANSI color codes for terminal output
class Colors:
    OK = '\033[92m'
    WARNING = '\033[93m'
    FAIL = '\033[91m'
    END = '\033[0m'
    BOLD = '\033[1m'


class CheckResult(NamedTuple):
    name: str
    status: bool
    message: str
    critical: bool = True


def print_header(title: str) -> None:
    """Print section header."""
    print(f"\n{Colors.BOLD}{'='*60}{Colors.END}")
    print(f"{Colors.BOLD}{title}{Colors.END}")
    print(f"{Colors.BOLD}{'='*60}{Colors.END}")


def print_check(result: CheckResult) -> None:
    """Print individual check result."""
    icon = "[OK]" if result.status else "[FAIL]" if result.critical else "[WARN]"
    color = Colors.OK if result.status else Colors.FAIL if result.critical else Colors.WARNING
    print(f"{icon} {result.name}: {color}{result.message}{Colors.END}")


def check_python_version() -> CheckResult:
    """Check Python version."""
    required = (3, 11)
    current = sys.version_info[:2]
    status = current >= required
    return CheckResult(
        "Python Version",
        status,
        f"{'.'.join(map(str, current))} (required >= {'.'.join(map(str, required))})",
        critical=True
    )


def check_package(package_name: str, import_name: str | None = None) -> CheckResult:
    """Check if package is installed."""
    if import_name is None:
        import_name = package_name
    
    try:
        spec = importlib.util.find_spec(import_name)
        if spec is None:
            return CheckResult(package_name, False, "Not installed", critical=True)
        
        # Try to import and get version
        module = importlib.import_module(import_name)
        version = getattr(module, '__version__', 'unknown')
        return CheckResult(package_name, True, f"Installed ({version})", critical=True)
        
    except ImportError:
        return CheckResult(package_name, False, "Import failed", critical=True)
    except Exception as e:
        return CheckResult(package_name, False, f"Error: {e}", critical=False)


def check_config_file(file_path: str) -> CheckResult:
    """Check if config file exists."""
    path = Path(file_path)
    exists = path.exists()
    return CheckResult(
        f"Config: {file_path}",
        exists,
        "Found" if exists else "Missing",
        critical=True
    )


def check_directory(dir_path: str, writable: bool = False) -> CheckResult:
    """Check if directory exists and is writable."""
    path = Path(dir_path)
    exists = path.exists()
    
    if not exists:
        # Try to create
        try:
            path.mkdir(parents=True, exist_ok=True)
            exists = True
        except Exception as e:
            return CheckResult(
                f"Directory: {dir_path}",
                False,
                f"Cannot create: {e}",
                critical=True
            )
    
    if writable:
        writable_check = os.access(dir_path, os.W_OK)
        return CheckResult(
            f"Directory: {dir_path}",
            writable_check,
            "Writable" if writable_check else "Not writable",
            critical=True
        )
    
    return CheckResult(
        f"Directory: {dir_path}",
        True,
        "Exists",
        critical=False
    )


def check_environment_variable(var_name: str, required: bool = False) -> CheckResult:
    """Check if environment variable is set."""
    import os
    value = os.getenv(var_name)
    exists = value is not None
    
    if required and not exists:
        return CheckResult(
            f"ENV: {var_name}",
            False,
            "Not set (required)",
            critical=True
        )
    
    return CheckResult(
        f"ENV: {var_name}",
        exists,
        "Set" if exists else "Not set (optional)",
        critical=False
    )


def check_api_credentials() -> CheckResult:
    """Check if at least one exchange has API credentials."""
    import os
    import yaml
    
    config_path = Path("config/exchanges.yaml")
    if not config_path.exists():
        return CheckResult(
            "API Credentials",
            False,
            "No config file found",
            critical=False
        )
    
    try:
        with open(config_path) as f:
            config = yaml.safe_load(f)
        
        exchanges = config.get('exchanges', [])
        if not exchanges:
            return CheckResult(
                "API Credentials",
                False,
                "No exchanges configured",
                critical=False
            )
        
        enabled_exchanges = [e for e in exchanges if e.get('enabled', False)]
        if not enabled_exchanges:
            return CheckResult(
                "API Credentials",
                False,
                "No enabled exchanges",
                critical=False
            )
        
        # Check if at least one has API keys
        has_credentials = any(
            e.get('api_key') and e.get('api_secret')
            for e in enabled_exchanges
        )
        
        return CheckResult(
            "API Credentials",
            has_credentials,
            "Configured" if has_credentials else "Missing for enabled exchanges",
            critical=has_credentials
        )
        
    except Exception as e:
        return CheckResult(
            "API Credentials",
            False,
            f"Error reading config: {e}",
            critical=False
        )


def run_all_checks() -> tuple[bool, list[CheckResult]]:
    """Run all pre-flight checks."""
    import os
    
    results = []
    
    # Python environment
    print_header("Python Environment")
    results.append(check_python_version())
    results.append(check_package("pydantic"))
    results.append(check_package("pandas"))
    results.append(check_package("numpy"))
    results.append(check_package("requests"))
    results.append(check_package("websockets"))
    results.append(check_package("nicegui"))
    results.append(check_package("pyyaml"))
    results.append(check_package("python-dotenv"))
    
    # Configuration files
    print_header("Configuration")
    results.append(check_config_file("config/exchanges.yaml"))
    results.append(check_config_file("config/alerts.yaml"))
    results.append(check_config_file("VERSION"))
    
    # Directories
    print_header("Directories")
    results.append(check_directory("data/signals", writable=True))
    results.append(check_directory("logs", writable=True))
    
    # API credentials
    print_header("Credentials")
    results.append(check_api_credentials())
    
    # Optional environment variables
    print_header("Optional Environment Variables")
    results.append(check_environment_variable("TELEGRAM_BOT_TOKEN", required=False))
    results.append(check_environment_variable("EMAIL_ENABLED", required=False))
    
    # Print all results
    for result in results:
        print_check(result)
    
    return (
        all(r.status or not r.critical for r in results),
        results
    )


def print_summary(all_passed: bool, results: list[CheckResult]) -> None:
    """Print summary of all checks."""
    print_header("Summary")
    
    total = len(results)
    passed = sum(1 for r in results if r.status)
    failed = total - passed
    critical_failed = sum(1 for r in results if not r.status and r.critical)
    
    print(f"\nTotal checks: {total}")
    print(f"{Colors.OK}Passed: {passed}{Colors.END}")
    print(f"{Colors.FAIL if critical_failed > 0 else Colors.WARNING}Failed: {failed}{Colors.END}")
    
    if critical_failed > 0:
        print(f"\n{Colors.FAIL}{Colors.BOLD}Pre-flight checks FAILED ({critical_failed} critical issues){Colors.END}")
        print("\nPlease fix the critical issues above before running the application.")
        return False
    
    if failed > 0:
        print(f"\n{Colors.WARNING}{Colors.BOLD}Pre-flight checks completed with warnings{Colors.END}")
        print("Some optional checks failed, but the application can still run.")
    else:
        print(f"\n{Colors.OK}{Colors.BOLD}All pre-flight checks PASSED{Colors.END}")
        print("Ready to start the application!")
    
    return True


def main():
    """Main entry point."""
    print(f"\n{Colors.BOLD}Pre-flight Checks - Funding Arbitrage Bot{Colors.END}")
    print("Checking environment before container startup...\n")
    
    all_passed, results = run_all_checks()
    success = print_summary(all_passed, results)
    
    # Exit with appropriate code
    sys.exit(0 if success else 1)


if __name__ == "__main__":
    main()
