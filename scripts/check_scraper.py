#!/usr/bin/env python3
"""Start the scraper from cron when it is enabled and not already running."""

import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parents[1]
CONFIG_PATH = PROJECT_DIR / "config.json"
SCRAPER_PATH = PROJECT_DIR / "fmscraper.py"

sys.path.insert(0, str(PROJECT_DIR))

from instance_lock import (  # noqa: E402
    INSTANCE_LOCK_FD_ENV,
    INSTANCE_LOCK_PATH,
    acquire_instance_lock,
)
from settings import load_config  # noqa: E402


def append_log(log_path, message):
    """Append one timestamped watchdog message to its log file."""
    with log_path.open("a", encoding="utf-8") as log_file:
        log_file.write(f"[{datetime.now().isoformat(timespec='seconds')}] {message}\n")


def ensure_scraper_running(config):
    """Start the scraper if watchdog is enabled and its process is not running."""
    if not config["watchdog_enabled"]:
        return

    output_dir = Path(config["output_dir"])
    if not output_dir.is_absolute():
        output_dir = PROJECT_DIR / output_dir
    output_dir.mkdir(parents=True, exist_ok=True)
    log_path = output_dir / "watchdog.log"
    try:
        lock_file = acquire_instance_lock(INSTANCE_LOCK_PATH)
    except BlockingIOError:
        return

    with lock_file:
        process_pattern = r"(^|[ /])fmscraper[.]py([ ]|$)"
        result = subprocess.run(
            ["pgrep", "-f", process_pattern],
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode == 0:
            return
        if result.returncode != 1:
            raise RuntimeError(
                f"Could not check scraper process state: {result.stderr.strip()}"
            )

        with log_path.open("a", encoding="utf-8") as log_file:
            child_env = os.environ.copy()
            child_env[INSTANCE_LOCK_FD_ENV] = str(lock_file.fileno())
            process = subprocess.Popen(
                [sys.executable, str(SCRAPER_PATH)],
                cwd=PROJECT_DIR,
                env=child_env,
                stdin=subprocess.DEVNULL,
                stdout=log_file,
                stderr=subprocess.STDOUT,
                start_new_session=True,
                pass_fds=(lock_file.fileno(),),
            )
        append_log(log_path, f"Started scraper process (PID {process.pid}).")


def main():
    """Load settings and run one watchdog check."""
    config = load_config(CONFIG_PATH)
    if not config["watchdog_enabled"]:
        return

    try:
        ensure_scraper_running(config)
    except (OSError, RuntimeError) as error:
        output_dir = Path(config["output_dir"])
        if not output_dir.is_absolute():
            output_dir = PROJECT_DIR / output_dir
        output_dir.mkdir(parents=True, exist_ok=True)
        append_log(output_dir / "watchdog.log", f"Watchdog check failed: {error}")
        print(f"Watchdog check failed: {error}", file=sys.stderr)
        raise SystemExit(1) from error


if __name__ == "__main__":
    main()
