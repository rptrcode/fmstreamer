"""Single-instance lock shared by the scraper and its cron watchdog."""

import fcntl
import os
from pathlib import Path

INSTANCE_LOCK_PATH = Path(__file__).resolve().with_name(".scraper.lock")
INSTANCE_LOCK_FD_ENV = "FMSCRAPER_INSTANCE_LOCK_FD"


def acquire_instance_lock(path=INSTANCE_LOCK_PATH):
    """Acquire and return the exclusive lock file handle."""
    lock_file = path.open("a", encoding="utf-8")
    try:
        fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        lock_file.close()
        raise
    return lock_file


def is_instance_running(path=INSTANCE_LOCK_PATH):
    """Return whether another process currently holds the scraper lock."""
    try:
        lock_file = acquire_instance_lock(path)
    except BlockingIOError:
        return True

    lock_file.close()
    return False


def get_inherited_instance_lock():
    """Return a lock handle inherited from the watchdog, if present."""
    descriptor = os.environ.pop(INSTANCE_LOCK_FD_ENV, None)
    if descriptor is None:
        return None
    return os.fdopen(int(descriptor), "a", encoding="utf-8")
