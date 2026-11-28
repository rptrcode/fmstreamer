import pytest

from instance_lock import acquire_instance_lock, is_instance_running


def test_lock_file_is_created_and_reports_active_instance(tmp_path):
    lock_path = tmp_path / ".scraper.lock"

    lock_file = acquire_instance_lock(lock_path)
    try:
        assert lock_path.exists()
        assert is_instance_running(lock_path) is True
    finally:
        lock_file.close()

    assert is_instance_running(lock_path) is False


def test_second_lock_acquisition_fails_while_first_is_held(tmp_path):
    lock_path = tmp_path / ".scraper.lock"

    lock_file = acquire_instance_lock(lock_path)
    try:
        with pytest.raises(BlockingIOError):
            acquire_instance_lock(lock_path)
    finally:
        lock_file.close()

    next_lock = acquire_instance_lock(lock_path)
    next_lock.close()
