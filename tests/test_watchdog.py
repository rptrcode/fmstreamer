import json
import os
import subprocess
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from instance_lock import is_instance_running
from scripts import check_scraper


def test_disabled_watchdog_exits_without_side_effects(tmp_path, monkeypatch):
    monkeypatch.setattr(check_scraper, "PROJECT_DIR", tmp_path)

    def unexpected_process_check(*args, **kwargs):
        raise AssertionError("disabled watchdog must not check processes")

    monkeypatch.setattr(check_scraper.subprocess, "run", unexpected_process_check)

    check_scraper.ensure_scraper_running({"watchdog_enabled": False})

    assert list(tmp_path.iterdir()) == []


def test_watchdog_starts_scraper_when_not_running(tmp_path, monkeypatch):
    output_dir = tmp_path / "recordings"
    monkeypatch.setattr(check_scraper, "PROJECT_DIR", tmp_path)
    monkeypatch.setattr(check_scraper, "SCRAPER_PATH", tmp_path / "fmscraper.py")
    monkeypatch.setattr(check_scraper, "INSTANCE_LOCK_PATH", tmp_path / ".scraper.lock")
    run_mock = Mock(
        side_effect=lambda *args, **kwargs: subprocess.CompletedProcess(
            args, 1, "", ""
        )
    )
    monkeypatch.setattr(check_scraper.subprocess, "run", run_mock)
    popen_calls = []
    inherited_descriptors = []

    def fake_popen(*args, **kwargs):
        popen_calls.append((args, kwargs))
        inherited_descriptors.extend(os.dup(fd) for fd in kwargs["pass_fds"])
        return SimpleNamespace(pid=4321)

    monkeypatch.setattr(check_scraper.subprocess, "Popen", fake_popen)

    check_scraper.ensure_scraper_running(
        {"watchdog_enabled": True, "output_dir": str(output_dir)}
    )

    try:
        assert len(popen_calls) == 1
        process_args, kwargs = popen_calls[0]
        assert process_args[0] == [
            check_scraper.sys.executable,
            str(tmp_path / "fmscraper.py"),
        ]
        lock_fd = kwargs["pass_fds"][0]
        assert kwargs["cwd"] == tmp_path
        assert kwargs["stdin"] == subprocess.DEVNULL
        assert kwargs["start_new_session"] is True
        assert kwargs["env"][check_scraper.INSTANCE_LOCK_FD_ENV] == str(lock_fd)
        assert (output_dir / "watchdog.log").read_text(encoding="utf-8").endswith(
            "Started scraper process (PID 4321).\n"
        )
        process_check_args = run_mock.call_args.args[0]
        assert process_check_args[0:2] == ["pgrep", "-f"]
        assert "fmscraper[.]py" in process_check_args[2]
        assert is_instance_running(check_scraper.INSTANCE_LOCK_PATH) is True
        os.close(inherited_descriptors[0])
        inherited_descriptors.clear()
        assert is_instance_running(check_scraper.INSTANCE_LOCK_PATH) is False
    finally:
        for descriptor in inherited_descriptors:
            os.close(descriptor)


def test_watchdog_does_not_start_second_scraper(tmp_path, monkeypatch):
    output_dir = tmp_path / "recordings"
    monkeypatch.setattr(check_scraper, "PROJECT_DIR", tmp_path)
    monkeypatch.setattr(check_scraper, "SCRAPER_PATH", tmp_path / "fmscraper.py")
    monkeypatch.setattr(check_scraper, "INSTANCE_LOCK_PATH", tmp_path / ".scraper.lock")
    monkeypatch.setattr(
        check_scraper.subprocess,
        "run",
        lambda *args, **kwargs: subprocess.CompletedProcess(args, 0, "1234\n", ""),
    )

    def unexpected_start(*args, **kwargs):
        raise AssertionError("running scraper must not be started again")

    monkeypatch.setattr(check_scraper.subprocess, "Popen", unexpected_start)

    check_scraper.ensure_scraper_running(
        {"watchdog_enabled": True, "output_dir": str(output_dir)}
    )

    assert not (output_dir / "watchdog.log").exists()


def test_watchdog_reports_process_check_failure(tmp_path, monkeypatch):
    monkeypatch.setattr(check_scraper, "PROJECT_DIR", tmp_path)
    monkeypatch.setattr(check_scraper, "INSTANCE_LOCK_PATH", tmp_path / ".scraper.lock")
    monkeypatch.setattr(
        check_scraper.subprocess,
        "run",
        lambda *args, **kwargs: subprocess.CompletedProcess(
            args, 2, "", "pgrep failed"
        ),
    )

    with pytest.raises(RuntimeError, match="pgrep failed"):
        check_scraper.ensure_scraper_running(
            {"watchdog_enabled": True, "output_dir": str(tmp_path / "recordings")}
        )


def test_watchdog_does_not_run_process_check_when_scraper_lock_is_held(
    tmp_path, monkeypatch
):
    output_dir = tmp_path / "recordings"
    monkeypatch.setattr(check_scraper, "PROJECT_DIR", tmp_path)
    monkeypatch.setattr(check_scraper, "INSTANCE_LOCK_PATH", tmp_path / ".scraper.lock")
    scraper_lock = check_scraper.acquire_instance_lock(check_scraper.INSTANCE_LOCK_PATH)

    def unexpected_process_check(*args, **kwargs):
        raise AssertionError("running scraper should be detected by its lock")

    monkeypatch.setattr(check_scraper.subprocess, "run", unexpected_process_check)
    try:
        check_scraper.ensure_scraper_running(
            {"watchdog_enabled": True, "output_dir": str(output_dir)}
        )
    finally:
        scraper_lock.close()

    assert not (output_dir / "watchdog.log").exists()


def test_disabled_watchdog_main_is_silent(tmp_path, monkeypatch, capsys):
    example_path = Path(check_scraper.PROJECT_DIR) / "config.example.json"
    config = json.loads(example_path.read_text(encoding="utf-8"))
    config["watchdog_enabled"] = False
    config_path = tmp_path / "config.json"
    config_path.write_text(json.dumps(config), encoding="utf-8")
    monkeypatch.setattr(check_scraper, "CONFIG_PATH", config_path)
    monkeypatch.setattr(check_scraper, "PROJECT_DIR", tmp_path)

    check_scraper.main()

    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == ""
    assert list(tmp_path.iterdir()) == [config_path]
