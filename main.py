"""Entry point: env check, scheduler, orchestrator, NiceGUI."""

from __future__ import annotations

import argparse
import asyncio
import os
import signal
import subprocess
import sys
from pathlib import Path

import structlog
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from dotenv import load_dotenv
from nicegui import app as ng_app
from nicegui import ui

from src.core.orchestrator import Orchestrator
from src.data.fallback_adapter import FallbackAdapter
from src.ui.app import AppState, create_app
from src.utils.config_manager import ConfigManager
from src.utils.logging_setup import setup_logging
from src import __version__ as bot_version

# Load environment variables from .env file
load_dotenv()

log = structlog.get_logger(__name__)


def get_base_path() -> Path:
    """Get base path for bundled application (PyInstaller) or development."""
    if getattr(sys, "frozen", False):
        # Running as bundled executable (PyInstaller)
        # type: ignore[attr-defined]
        return Path(sys._MEIPASS)  # type: ignore
    else:
        # Running in development mode
        return Path(__file__).resolve().parent


PROJECT_ROOT = get_base_path()
CONFIG_PATH = PROJECT_ROOT / "config" / "exchanges.yaml"
ALERTS_PATH = PROJECT_ROOT / "config" / "alerts.yaml"


def run_env_check(*, ci_mode: bool = False) -> int:
    """Run scripts/check_env.py on startup."""
    cmd = [sys.executable, str(PROJECT_ROOT / "scripts" / "check_env.py")]
    if ci_mode:
        cmd.append("--ci-mode")
    subprocess.run(cmd, cwd=PROJECT_ROOT, check=False)  # noqa: F841
    # Ignore exit code - allow startup even if env check fails
    return 0


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Funding Arbitrage Signals Bot")
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=8080)
    parser.add_argument("--log-level", default="INFO")
    parser.add_argument(
        "--run-once", action="store_true", help="Run one cycle and exit"
    )
    parser.add_argument(
        "--no-ui", action="store_true", help="Scheduler only, no NiceGUI"
    )
    parser.add_argument(
        "--env-ci", action="store_true", help="Fail startup if env check fails"
    )
    parser.add_argument("--version", action="store_true", help="Show version and exit")
    return parser.parse_args()


def build_orchestrator(app_state: AppState) -> tuple[Orchestrator, AsyncIOScheduler]:
    orchestrator = Orchestrator.from_paths(CONFIG_PATH, ALERTS_PATH, app_state)
    scheduler = AsyncIOScheduler()

    async def scheduled_cycle() -> None:
        try:
            await orchestrator.run_cycle()
        except Exception:
            log.exception("cycle_error")

    # Main signal generation cycle - every 30 minutes
    scheduler.add_job(
        scheduled_cycle,
        CronTrigger(minute=30),
        id="signal_cycle",
        replace_existing=True,
    )

    if os.getenv("FUNDING_BOT_COINGLASS_AUTO", "true").lower() in {
        "1",
        "true",
        "yes",
        "on",
    }:

        async def coinglass_update() -> None:
            try:
                from scripts.coinglass_scraper import parse_coinglass_frarbitrage

                manager = ConfigManager(CONFIG_PATH)
                cfg = manager.load()
                enabled_exchanges = [ex.id for ex in cfg.exchanges if ex.enabled]

                if len(enabled_exchanges) >= 2:
                    new_symbols = await parse_coinglass_frarbitrage(top_n=15)
                    if new_symbols:
                        manager.set_auto_symbols(new_symbols)
                        log.info(
                            "coinglass_auto_update",
                            count=len(new_symbols),
                            symbols=new_symbols,
                        )
            except Exception:
                log.exception("coinglass_update_error")

        scheduler.add_job(
            coinglass_update,
            CronTrigger(minute="*/30"),
            id="coinglass_update",
            replace_existing=True,
        )

    return orchestrator, scheduler


def main() -> None:
    args = parse_args()

    # Handle --version flag
    if args.version:
        print(f"Funding Arbitrage Signals Bot v{bot_version}")
        return

    setup_logging(level=args.log_level)
    log.info("startup", root=str(PROJECT_ROOT))

    env_code = run_env_check(ci_mode=args.env_ci)
    if env_code != 0:
        log.warn("env_check_failed", exit_code=env_code)
        if args.env_ci:
            sys.exit(env_code)

    # Create ConfigManager with security check enabled for initial load
    config_manager = ConfigManager(CONFIG_PATH)
    # Run security check once at startup
    config_manager.load(run_security_check=True)
    
    adapter = FallbackAdapter.from_yaml(str(CONFIG_PATH))

    if args.no_ui or args.run_once:
        app_state = AppState(config=config_manager.load())
    else:
        app_state = create_app(config_path=CONFIG_PATH, adapter=adapter)

    orchestrator, scheduler = build_orchestrator(app_state)

    def shutdown_scheduler() -> None:
        if scheduler.running:
            scheduler.shutdown(wait=False)
            log.info("scheduler_stopped")

    def handle_sigint(signum: int, frame: object | None) -> None:
        log.info("sigint_received", signum=signum)
        shutdown_scheduler()
        sys.exit(0)

    signal.signal(signal.SIGINT, handle_sigint)

    if args.run_once:
        asyncio.run(orchestrator.run_cycle())
        shutdown_scheduler()
        return

    if args.no_ui:

        async def run_headless() -> None:
            scheduler.start()
            log.info(
                "scheduler_started",
                signal_cycle="minute_30",
                coinglass="every_30_minutes",
                mode="headless",
            )
            await asyncio.Event().wait()

        try:
            asyncio.run(run_headless())
        except KeyboardInterrupt:
            log.info("keyboard_interrupt")
        finally:
            shutdown_scheduler()
        return

    @ng_app.on_startup
    async def start_scheduler() -> None:
        scheduler.start()
        log.info(
            "scheduler_started",
            signal_cycle="minute_30",
            coinglass="every_30_minutes",
            mode="ui",
        )

    ng_app.on_shutdown(shutdown_scheduler)

    log.info("ui_starting", host=args.host, port=args.port)
    print(f"\n   Starting UI on http://{'127.0.0.1' if args.host == '0.0.0.0' else args.host}:{args.port}")
    if args.host == "0.0.0.0":
        print("   (available on all network interfaces)")
    print("   Press Ctrl+C to stop\n")

    try:
        # show=True opens browser automatically, False for remote/headless
        show_browser = args.host == "0.0.0.0"  # Don't open browser when binding to all interfaces
        ui.run(
            host=args.host,
            port=args.port,
            reload=False,
            title="Funding Arbitrage Signals",
            show=show_browser,
            storage_secret="cache_buster_v3",
        )
    except Exception as e:
        log.error("ui_startup_failed", error=str(e))
        print(f"❌ Failed to start UI: {e}")
        raise


def run_ui_main():
    """Entry point for 'funding-bot-ui' command."""
    main()


def run_cli_main():
    """Entry point for 'funding-bot-cli' command - single cycle."""
    # Parse args manually for CLI mode
    sys.argv = [sys.argv[0], "--run-once"]
    main()


if __name__ == "__main__":
    main()
