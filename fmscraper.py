import argparse
import os
import sys
import json
import asyncio
import heapq
import subprocess
from contextlib import asynccontextmanager
from datetime import datetime, timedelta

def log(msg, stream=None, **kwargs):
    """
    Centralized logging function: handles timestamping, optional stream tagging,
    newline preservation, and output flushing.
    """
    prefix = ""
    if isinstance(msg, str) and msg.startswith("\n"):
        prefix = "\n"
        msg = msg.lstrip("\n")
    timestamp = datetime.now().strftime("%H:%M:%S")
    stream_tag = f"[{stream}] " if stream else ""
    print(f"{prefix}[{timestamp}] {stream_tag}{msg}", flush=True, **kwargs)


def get_running_ffmpeg_pids():
    try:
        result = subprocess.run(
            ["pgrep", "-x", "ffmpeg"],
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError as e:
        log(f"[-] Error: Could not check for running FFmpeg processes: {e}")
        raise SystemExit(1) from e

    if result.returncode == 0:
        return result.stdout.splitlines()
    if result.returncode == 1:
        return []

    log(f"[-] Error: Could not check for running FFmpeg processes: {result.stderr.strip()}")
    raise SystemExit(1)


# Load configuration from config.json
CONFIG_FILE = "config.json"
if not os.path.exists(CONFIG_FILE):
    log(f"[-] Error: Configuration file '{CONFIG_FILE}' not found. Exiting...")
    sys.exit(1)

with open(CONFIG_FILE, "r", encoding="utf-8") as f:
    try:
        config = json.load(f)
    except json.JSONDecodeError as e:
        log(f"[-] Error: Failed to parse '{CONFIG_FILE}': {e}. Exiting...")
        sys.exit(1)

required_keys = [
    "cdp_url",
    "output_dir",
    "segment_time_seconds",
    "capture_interval_minutes",
    "capture_now_delay_seconds",
    "capture_retries",
    "capture_retry_delay_seconds",
    "page_navigation_timeout_ms",
    "play_button_timeout_ms",
    "daily_shutdown_enabled",
    "daily_shutdown_time",
    "audio_bitrate",
    "loglevel",
    "capture_timeout",
    "streams",
]
missing_keys = [k for k in required_keys if k not in config]
if missing_keys:
    log(f"[-] Error: Missing required configuration keys in '{CONFIG_FILE}': {', '.join(missing_keys)}. Exiting...")
    sys.exit(1)

CDP_URL = config["cdp_url"]
BASE_OUTPUT_DIR = config["output_dir"]
SEGMENT_TIME = str(config["segment_time_seconds"])
CAPTURE_INTERVAL_MINUTES = config["capture_interval_minutes"]
CAPTURE_NOW_DELAY_SECONDS = config["capture_now_delay_seconds"]
CAPTURE_RETRIES = config["capture_retries"]
CAPTURE_RETRY_DELAY_SECONDS = config["capture_retry_delay_seconds"]
PAGE_NAVIGATION_TIMEOUT_MS = config["page_navigation_timeout_ms"]
PLAY_BUTTON_TIMEOUT_MS = config["play_button_timeout_ms"]
DAILY_SHUTDOWN_ENABLED = config["daily_shutdown_enabled"]
DAILY_SHUTDOWN_TIME = config["daily_shutdown_time"]
AUDIO_BITRATE = config["audio_bitrate"]
LOG_LEVEL = config["loglevel"]
CAPTURE_TIMEOUT = config["capture_timeout"]
STREAMS = config["streams"]
if (
    type(CAPTURE_INTERVAL_MINUTES) is not int
    or CAPTURE_INTERVAL_MINUTES <= 0
    or 60 % CAPTURE_INTERVAL_MINUTES != 0
):
    log("[-] Error: 'capture_interval_minutes' must be a positive integer that divides 60.")
    sys.exit(1)
if type(CAPTURE_RETRIES) is not int or CAPTURE_RETRIES < 0:
    log("[-] Error: 'capture_retries' must be a non-negative integer.")
    sys.exit(1)
for key, value in (
    ("capture_now_delay_seconds", CAPTURE_NOW_DELAY_SECONDS),
    ("capture_retry_delay_seconds", CAPTURE_RETRY_DELAY_SECONDS),
    ("page_navigation_timeout_ms", PAGE_NAVIGATION_TIMEOUT_MS),
    ("play_button_timeout_ms", PLAY_BUTTON_TIMEOUT_MS),
):
    if type(value) is not int or value <= 0:
        log(f"[-] Error: '{key}' must be a positive integer.")
        sys.exit(1)
if type(DAILY_SHUTDOWN_ENABLED) is not bool:
    log("[-] Error: 'daily_shutdown_enabled' must be a boolean.")
    sys.exit(1)
if not isinstance(DAILY_SHUTDOWN_TIME, str):
    log("[-] Error: 'daily_shutdown_time' must be a string in HH:MM format.")
    sys.exit(1)
try:
    parsed_shutdown_time = datetime.strptime(DAILY_SHUTDOWN_TIME, "%H:%M")
except ValueError:
    log("[-] Error: 'daily_shutdown_time' must be a valid time in HH:MM format.")
    sys.exit(1)
if parsed_shutdown_time.strftime("%H:%M") != DAILY_SHUTDOWN_TIME:
    log("[-] Error: 'daily_shutdown_time' must be in HH:MM format.")
    sys.exit(1)

class PriorityAsyncLock:
    def __init__(self):
        self._condition = asyncio.Condition()
        self._waiters = []
        self._next_ticket = 0
        self._locked = False

    @asynccontextmanager
    async def acquire(self, priority=False):
        async with self._condition:
            waiter = (0 if priority else 1, self._next_ticket)
            self._next_ticket += 1
            heapq.heappush(self._waiters, waiter)
            try:
                while self._locked or self._waiters[0] != waiter:
                    await self._condition.wait()
                heapq.heappop(self._waiters)
                self._locked = True
            except BaseException:
                self._waiters.remove(waiter)
                heapq.heapify(self._waiters)
                self._condition.notify_all()
                raise

        try:
            yield
        finally:
            async with self._condition:
                self._locked = False
                self._condition.notify_all()


M3U8_CAPTURE_LOCK = PriorityAsyncLock()


class CaptureSlotScheduler:
    def __init__(self):
        self._condition = asyncio.Condition()
        self._waiters = []
        self._next_ticket = 0
        self._next_slot_time = None
        self._busy = False

    @asynccontextmanager
    async def reserve(self, requested_slot, priority=False):
        async with self._condition:
            waiter = (0 if priority else 1, self._next_ticket)
            self._next_ticket += 1
            heapq.heappush(self._waiters, waiter)
            try:
                while True:
                    if not self._busy and self._waiters[0] == waiter:
                        now = datetime.now()
                        slot_time = requested_slot
                        if slot_time + timedelta(seconds=5) < now:
                            slot_time = get_next_interval_time(now)
                        if self._next_slot_time and slot_time < self._next_slot_time:
                            slot_time = self._next_slot_time

                        wait_seconds = (slot_time - now).total_seconds()
                        if wait_seconds <= 0:
                            heapq.heappop(self._waiters)
                            self._busy = True
                            self._next_slot_time = slot_time + timedelta(
                                minutes=CAPTURE_INTERVAL_MINUTES
                            )
                            break
                        try:
                            await asyncio.wait_for(
                                self._condition.wait(), timeout=wait_seconds
                            )
                        except asyncio.TimeoutError:
                            pass
                    else:
                        await self._condition.wait()
            except BaseException:
                if waiter in self._waiters:
                    self._waiters.remove(waiter)
                    heapq.heapify(self._waiters)
                self._condition.notify_all()
                raise

        try:
            yield slot_time
        finally:
            async with self._condition:
                self._busy = False
                self._condition.notify_all()


CAPTURE_SLOT_SCHEDULER = CaptureSlotScheduler()


@asynccontextmanager
async def reserve_capture_slot(requested_slot, immediate, priority=False):
    if immediate:
        yield None
    else:
        async with CAPTURE_SLOT_SCHEDULER.reserve(
            requested_slot, priority=priority
        ) as slot_time:
            yield slot_time


from playwright.async_api import async_playwright

def get_current_hourly_dir(stream_name):
    """
    Creates and returns the output directory for a stream and date.
    Files are stored in: date/stream_name/
    """
    now = datetime.now()
    date_str = now.strftime("%d%m%y")

    hourly_dir = os.path.join(BASE_OUTPUT_DIR, date_str, stream_name)
    os.makedirs(hourly_dir, exist_ok=True)
    return hourly_dir


def parse_pause_intervals(raw_intervals, stream_name=""):
    """
    Parses a list of 'HHMM:HHMM' pause time strings into:
    [((start_hour, start_min), (end_hour, end_min), raw_string), ...]
    """
    parsed = []
    for item in raw_intervals:
        try:
            start_str, end_str = item.split(":")
            sh, sm = int(start_str[:2]), int(start_str[2:])
            eh, em = int(end_str[:2]), int(end_str[2:])
            if not (0 <= sh <= 23 and 0 <= sm <= 59 and 0 <= eh <= 23 and 0 <= em <= 59):
                raise ValueError("Hour or minute out of valid 24h range (00-23 / 00-59)")
            parsed.append(((sh, sm), (eh, em), item.strip()))
        except Exception as e:
            log(f"[-] Error: Invalid pause_time '{item}' for stream '{stream_name}': {e}. Expected 'HHMM:HHMM'.")
            sys.exit(1)
    return parsed


def get_current_pause_state(now, parsed_intervals):
    """
    Checks if 'now' falls inside any configured pause window.
    Returns: (is_paused, remaining_seconds, raw_interval_str, end_datetime)
    """
    now_minutes = now.hour * 60 + now.minute

    for (sh, sm), (eh, em), raw in parsed_intervals:
        start_min = sh * 60 + sm
        end_min = eh * 60 + em

        is_paused = False
        if start_min < end_min:
            # Same-day interval (e.g., 0800:0830)
            if start_min <= now_minutes < end_min:
                is_paused = True
                end_dt = now.replace(hour=eh, minute=em, second=0, microsecond=0)
        else:
            # Crosses midnight (e.g., 2315:0550)
            if now_minutes >= start_min:
                is_paused = True
                end_dt = (now + timedelta(days=1)).replace(hour=eh, minute=em, second=0, microsecond=0)
            elif now_minutes < end_min:
                is_paused = True
                end_dt = now.replace(hour=eh, minute=em, second=0, microsecond=0)

        if is_paused:
            remaining = max(1.0, (end_dt - now).total_seconds())
            return True, remaining, raw, end_dt

    return False, 0.0, None, None


async def wait_until_unpaused(stream_name, parsed_pauses):
    """Waits out any active pause windows, including directly adjacent windows."""
    was_paused = False
    while True:
        is_paused, wait_secs, raw_pause, end_dt = get_current_pause_state(datetime.now(), parsed_pauses)
        if not is_paused:
            if was_paused:
                log("[+] Pause window ended. Resuming stream...", stream=stream_name)
            return was_paused

        if not was_paused:
            log(
                f"[!] Stream in pause window ({raw_pause}). Pausing until "
                f"{end_dt.strftime('%H:%M:%S')} ({int(wait_secs)}s remaining)...",
                stream=stream_name,
            )
        was_paused = True
        await asyncio.sleep(wait_secs + 1)


async def await_unless_paused(operation, stream_name, parsed_pauses):
    """Runs an async operation unless the stream enters a pause window."""
    task = asyncio.create_task(operation())
    try:
        while True:
            is_paused, _, raw_pause, _ = get_current_pause_state(datetime.now(), parsed_pauses)
            if is_paused:
                log(f"[!] Pause window reached ({raw_pause}); cancelling pending browser operation.", stream=stream_name)
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)
                return False, None
            if task.done():
                return True, task.result()
            await asyncio.wait({task}, timeout=1)
    except BaseException:
        if not task.done():
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
        raise


def get_next_capture_time(now, stream_index, stream_count, strictly_after=False):
    """Returns this stream's next slot in the repeating capture sequence."""
    next_mark = now.replace(second=0, microsecond=0)
    next_mark -= timedelta(minutes=next_mark.minute % CAPTURE_INTERVAL_MINUTES)
    if next_mark < now or (strictly_after and next_mark == now):
        next_mark += timedelta(minutes=CAPTURE_INTERVAL_MINUTES)

    while (
        (next_mark.date().toordinal() * 24 * 60 // CAPTURE_INTERVAL_MINUTES
         + next_mark.hour * 60 // CAPTURE_INTERVAL_MINUTES
         + next_mark.minute // CAPTURE_INTERVAL_MINUTES) % stream_count
        != stream_index
    ):
        next_mark += timedelta(minutes=CAPTURE_INTERVAL_MINUTES)
    return next_mark


def get_next_interval_time(now):
    """Returns the next wall-clock interval boundary after now."""
    next_mark = now.replace(second=0, microsecond=0)
    next_mark -= timedelta(minutes=next_mark.minute % CAPTURE_INTERVAL_MINUTES)
    return next_mark + timedelta(minutes=CAPTURE_INTERVAL_MINUTES)


async def wait_for_segment_start(stream_name, parsed_pauses, requested_start_time=None):
    """Wait until the requested or next interval boundary, respecting pauses."""
    while True:
        if requested_start_time is None:
            start_time = get_next_interval_time(datetime.now())
        else:
            start_time = requested_start_time
        await asyncio.sleep(max(0, (start_time - datetime.now()).total_seconds()))

        if await wait_until_unpaused(stream_name, parsed_pauses):
            requested_start_time = None
            continue
        if datetime.now() >= start_time + timedelta(seconds=1):
            if requested_start_time is not None:
                log(
                    f"[!] Requested start time {start_time.strftime('%H:%M')} was missed; "
                    "starting at the next interval boundary.",
                    stream=stream_name,
                )
                requested_start_time = None
            continue
        return start_time


async def capture_m3u8_for_stream(stream_name, page_url, parsed_pauses):
    """
    Connects via CDP, opens an isolated background tab for a specific stream, 
    clicks #play_pause_button, captures the m3u8 link, and closes only that tab.
    """
    captured_m3u8 = []
    browser = None
    context = None
    page = None
    pause_interrupted = False
    async with async_playwright() as p:
        try:
            completed, browser = await await_unless_paused(
                lambda: p.chromium.connect_over_cdp(CDP_URL), stream_name, parsed_pauses
            )
            if not completed:
                pause_interrupted = True
            else:
                completed, context = await await_unless_paused(
                    browser.new_context, stream_name, parsed_pauses
                )
                if not completed:
                    pause_interrupted = True
            if not pause_interrupted:
                completed, page = await await_unless_paused(
                    context.new_page, stream_name, parsed_pauses
                )
                if not completed:
                    pause_interrupted = True
        except Exception as e:
            log(f"[-] Failed to connect via CDP: {e}", stream=stream_name)
            if context:
                await context.close()
            return None, False

        if pause_interrupted:
            if context:
                await context.close()
            return None, True

        def handle_request(request):
            if ".m3u8" in request.url and request.url not in captured_m3u8:
                captured_m3u8.append(request.url)
                log(f"[+] Captured Fresh M3U8 Stream URL: {request.url}", stream=stream_name)

        page.on("request", handle_request)

        try:
            log(f"Navigating to {page_url}...", stream=stream_name)
            completed, _ = await await_unless_paused(
                lambda: page.goto(
                    page_url,
                    timeout=PAGE_NAVIGATION_TIMEOUT_MS,
                    wait_until="domcontentloaded",
                ),
                stream_name,
                parsed_pauses,
            )
            if not completed:
                pause_interrupted = True
                return None, True

            play_button = page.locator("#play_pause_button")
            completed, _ = await await_unless_paused(
                lambda: play_button.wait_for(state="visible", timeout=PLAY_BUTTON_TIMEOUT_MS),
                stream_name,
                parsed_pauses,
            )
            if not completed:
                pause_interrupted = True
                return None, True
            completed, _ = await await_unless_paused(
                play_button.click, stream_name, parsed_pauses
            )
            if not completed:
                pause_interrupted = True
                return None, True
            log("Clicked #play_pause_button successfully!", stream=stream_name)

            elapsed = 0
            while not captured_m3u8 and elapsed < CAPTURE_TIMEOUT:
                completed, _ = await await_unless_paused(
                    lambda: asyncio.sleep(1), stream_name, parsed_pauses
                )
                if not completed:
                    pause_interrupted = True
                    return None, True
                elapsed += 1

        except Exception as e:
            log(f"[-] Error during interaction: {e}", stream=stream_name)
        finally:
            try:
                if page:
                    await page.close()
            finally:
                if context:
                    await context.close()

    if pause_interrupted:
        return None, True
    if captured_m3u8:
        return captured_m3u8[0], False
    return None, False


async def record_stream_worker(
    stream_config, stream_index, stream_count, capture_immediately=False, requested_start_time=None
):
    """
    A persistent background worker for a single stream. Loops indefinitely, 
    recapturing links and restarting FFmpeg at its assigned capture slots.
    Respects stream-specific pause windows.
    """
    stream_name = stream_config.get("name")
    page_url = stream_config.get("page_url")
    raw_pauses = stream_config.get("pause_time", [])
    parsed_pauses = parse_pause_intervals(raw_pauses, stream_name)

    if not stream_name or not page_url:
        log(f"[-] Error: Stream entry must contain both 'name' and 'page_url': {stream_config}")
        return

    session_count = 1

    try:
        first_capture_immediate = capture_immediately
        if first_capture_immediate:
            startup_delay = (
                0
                if requested_start_time
                else CAPTURE_NOW_DELAY_SECONDS * (stream_index + 1)
            )
            startup_description = (
                f"scheduled for {requested_start_time.strftime('%H:%M')}"
                if requested_start_time
                else "starting immediately"
            )
            log(
                f"[+] Initial capture {startup_description}; starts in {startup_delay} seconds "
                f"(stream {stream_index + 1}/{stream_count}).",
                stream=stream_name,
            )
            await asyncio.sleep(startup_delay)

        scheduled_capture_time = (
            datetime.now()
            if first_capture_immediate
            else get_next_capture_time(datetime.now(), stream_index, stream_count)
        )
        prioritize_next_capture = False
        consecutive_failed_capture_rounds = 0
        while True:
            if not first_capture_immediate:
                wait_until_capture = (scheduled_capture_time - datetime.now()).total_seconds()
                if wait_until_capture > 0:
                    log(f"[+] Waiting for next M3U8 capture slot at {scheduled_capture_time.strftime('%d %H:%M')}...", stream=stream_name)
                    await asyncio.sleep(wait_until_capture)

            if await wait_until_unpaused(stream_name, parsed_pauses):
                first_capture_immediate = False
                scheduled_capture_time = get_next_capture_time(datetime.now(), stream_index, stream_count)
                continue

            log(f"\n--- [Session #{session_count}] Starting cycle ---", stream=stream_name)
            m3u8_url = None
            pause_interrupted_capture = False
            requested_capture_slot = scheduled_capture_time
            async with reserve_capture_slot(
                scheduled_capture_time,
                first_capture_immediate,
                priority=prioritize_next_capture,
            ) as capture_slot_start:
                if capture_slot_start:
                    if capture_slot_start != requested_capture_slot:
                        log(
                            f"[+] Capture moved to {capture_slot_start.strftime('%d %H:%M')} "
                            "by the shared capture queue.",
                            stream=stream_name,
                        )
                    scheduled_capture_time = capture_slot_start
                    capture_slot_end = capture_slot_start + timedelta(
                        minutes=CAPTURE_INTERVAL_MINUTES
                    )
                else:
                    capture_slot_end = None

                for attempt in range(CAPTURE_RETRIES + 1):
                    if capture_slot_end and datetime.now() >= capture_slot_end:
                        break
                    if get_current_pause_state(datetime.now(), parsed_pauses)[0]:
                        pause_interrupted_capture = True
                        break

                    async with M3U8_CAPTURE_LOCK.acquire(priority=prioritize_next_capture):
                        is_paused = get_current_pause_state(datetime.now(), parsed_pauses)[0]
                        if capture_slot_end and datetime.now() >= capture_slot_end:
                            break
                        if is_paused:
                            pause_interrupted_capture = True
                        else:
                            m3u8_url, pause_interrupted_capture = await capture_m3u8_for_stream(
                                stream_name, page_url, parsed_pauses
                            )

                    if pause_interrupted_capture or m3u8_url:
                        break
                    if capture_slot_end and datetime.now() >= capture_slot_end:
                        break
                    if attempt < CAPTURE_RETRIES:
                        log(
                            f"[-] Failed to capture URL. Retry {attempt + 1}/{CAPTURE_RETRIES} "
                            f"in {CAPTURE_RETRY_DELAY_SECONDS}s...",
                            stream=stream_name,
                        )
                        completed, _ = await await_unless_paused(
                            lambda: asyncio.sleep(CAPTURE_RETRY_DELAY_SECONDS),
                            stream_name,
                            parsed_pauses,
                        )
                        if not completed:
                            pause_interrupted_capture = True
                            break

            if pause_interrupted_capture:
                await wait_until_unpaused(stream_name, parsed_pauses)
                first_capture_immediate = False
                scheduled_capture_time = get_next_capture_time(datetime.now(), stream_index, stream_count)
                continue

            if not m3u8_url:
                consecutive_failed_capture_rounds += 1
                if capture_slot_end and datetime.now() >= capture_slot_end:
                    failure_message = "[-] Capture slot missed or expired."
                else:
                    failure_message = (
                        f"[-] URL capture failed after {CAPTURE_RETRIES} retries."
                    )
                if consecutive_failed_capture_rounds < 2:
                    log(
                        f"{failure_message} Prioritizing retry at the next interval "
                        f"boundary (failure round {consecutive_failed_capture_rounds}/2).",
                        stream=stream_name,
                    )
                    prioritize_next_capture = True
                    scheduled_capture_time = get_next_interval_time(datetime.now())
                else:
                    log(
                        f"{failure_message} Failed {consecutive_failed_capture_rounds} "
                        "consecutive rounds; moving to the back of the capture queue.",
                        stream=stream_name,
                    )
                    prioritize_next_capture = False
                    scheduled_capture_time = get_next_interval_time(datetime.now())
                first_capture_immediate = False
                continue

            consecutive_failed_capture_rounds = 0
            prioritize_next_capture = False
            recording_start_time = await wait_for_segment_start(
                stream_name,
                parsed_pauses,
                requested_start_time if session_count == 1 else None,
            )
            next_capture_time = (
                capture_slot_start
                + timedelta(minutes=CAPTURE_INTERVAL_MINUTES * stream_count)
                if capture_slot_start
                else get_next_capture_time(
                    recording_start_time,
                    stream_index,
                    stream_count,
                    strictly_after=True,
                )
            )
            first_capture_immediate = False

            if await wait_until_unpaused(stream_name, parsed_pauses):
                first_capture_immediate = False
                scheduled_capture_time = get_next_capture_time(datetime.now(), stream_index, stream_count)
                continue

            current_output_dir = get_current_hourly_dir(stream_name)
            output_pattern = os.path.join(current_output_dir, f"%H%M_%d%m%y.mp3")

            cmd = [
                "ffmpeg",
                "-loglevel", LOG_LEVEL,
                "-hide_banner",
                "-reconnect", "1",
                "-reconnect_streamed", "1",
                "-reconnect_delay_max", "5",
                "-i", m3u8_url,
                "-vn",
                "-acodec", "libmp3lame",
                "-b:a", AUDIO_BITRATE,
                "-f", "segment",
                "-segment_time", SEGMENT_TIME,
                "-segment_atclocktime", "1",
                "-strftime", "1",
                "-reset_timestamps", "1",
                output_pattern
            ]

            log(f"[FFmpeg] Recording. Will stop and recapture the M3U8 URL at {next_capture_time.strftime('%d %H:%M')}...", stream=stream_name)

            process = subprocess.Popen(cmd)

            try:
                while process.poll() is None:
                    # Check if stream entered a pause window during active recording
                    is_paused, _, raw_pause, _ = get_current_pause_state(datetime.now(), parsed_pauses)
                    if is_paused:
                        log(f"[!] Pause window reached ({raw_pause}). Stopping FFmpeg cleanly...", stream=stream_name)
                        break

                    if datetime.now() >= next_capture_time:
                        log("[!] Capture slot reached. Restarting session cleanly...", stream=stream_name)
                        break
                    await asyncio.sleep(1)
            except asyncio.CancelledError:
                log("[!] Stopping stream worker due to shutdown request...", stream=stream_name)
                raise
            finally:
                if process.poll() is None:
                    process.terminate()
                    try:
                        await asyncio.to_thread(process.wait, timeout=3)
                    except subprocess.TimeoutExpired:
                        log("[!] FFmpeg did not stop gracefully; forcing it to exit...", stream=stream_name)
                        process.kill()
                        await asyncio.to_thread(process.wait)

            session_count += 1
            scheduled_capture_time = next_capture_time

    except asyncio.CancelledError:
        log("Worker successfully shut down.", stream=stream_name)


async def stop_workers_at_configured_time(worker_tasks):
    now = datetime.now()
    shutdown_time = datetime.strptime(DAILY_SHUTDOWN_TIME, "%H:%M").time()
    shutdown_at = now.replace(
        hour=shutdown_time.hour,
        minute=shutdown_time.minute,
        second=0,
        microsecond=0,
    )
    if shutdown_at <= now:
        shutdown_at += timedelta(days=1)
    await asyncio.sleep((shutdown_at - now).total_seconds())
    log(
        f"[!] Daily shutdown time reached ({DAILY_SHUTDOWN_TIME}). "
        "Stopping all stream workers..."
    )
    for task in worker_tasks:
        if not task.done():
            task.cancel()


async def main():
    parser = argparse.ArgumentParser(description="Capture and record configured radio streams.")
    startup_options = parser.add_mutually_exclusive_group()
    startup_options.add_argument(
        "--capture-now",
        action="store_true",
        help="Capture each stream once immediately at startup, then follow its regular schedule.",
    )
    startup_options.add_argument(
        "--start-at",
        metavar="HHMM",
        help="Capture streams at startup and start the first recording at the next occurrence of this local time.",
    )
    args = parser.parse_args()

    requested_start_time = None
    if args.start_at:
        try:
            parsed_start_time = datetime.strptime(args.start_at, "%H%M")
        except ValueError:
            parser.error("--start-at must be a valid time in HHMM format (for example, 1500).")
        if parsed_start_time.strftime("%H%M") != args.start_at:
            parser.error("--start-at must be a valid time in HHMM format (for example, 1500).")
        if parsed_start_time.minute % CAPTURE_INTERVAL_MINUTES:
            parser.error(
                f"--start-at must be on a {CAPTURE_INTERVAL_MINUTES}-minute interval boundary."
            )
        now = datetime.now()
        requested_start_time = now.replace(
            hour=parsed_start_time.hour,
            minute=parsed_start_time.minute,
            second=0,
            microsecond=0,
        )
        if requested_start_time <= now:
            requested_start_time += timedelta(days=1)

    ffmpeg_pids = get_running_ffmpeg_pids()
    if ffmpeg_pids:
        log(
            f"[-] Error: FFmpeg is already running (PID(s): {', '.join(ffmpeg_pids)}). "
            "Stop the existing process before starting the scraper."
        )
        raise SystemExit(1)

    if not STREAMS:
        log("[-] Error: No streams defined in config.json.")
        return

    # Validate all streams and pause configurations upfront
    for stream in STREAMS:
        name = stream.get("name", "unknown")
        raw_pauses = stream.get("pause_time", [])
        parse_pause_intervals(raw_pauses, name)

    if requested_start_time:
        startup_mode = (
            f"with the first recording scheduled for "
            f"{requested_start_time.strftime('%d %H:%M')}"
        )
    elif args.capture_now:
        startup_mode = (
            f"with one startup capture per stream staggered by "
            f"{CAPTURE_NOW_DELAY_SECONDS} seconds, then scheduled slots"
        )
    else:
        startup_mode = f"on scheduled {CAPTURE_INTERVAL_MINUTES}-minute slots"
    log(f"[+] Starting {len(STREAMS)} stream(s) {startup_mode}, rotating through configured streams. Press Ctrl+C to stop all.")
    
    stream_count = len(STREAMS)
    worker_tasks = [
        asyncio.create_task(
            record_stream_worker(
                stream,
                index,
                stream_count,
                args.capture_now or requested_start_time is not None,
                requested_start_time,
            )
        )
        for index, stream in enumerate(STREAMS)
    ]
    shutdown_task = (
        asyncio.create_task(stop_workers_at_configured_time(worker_tasks))
        if DAILY_SHUTDOWN_ENABLED
        else None
    )
    if DAILY_SHUTDOWN_ENABLED:
        log(f"[+] Daily shutdown enabled for {DAILY_SHUTDOWN_TIME}.")

    try:
        await asyncio.gather(*worker_tasks)
    except asyncio.CancelledError:
        pass
    finally:
        for task in worker_tasks:
            if not task.done():
                task.cancel()
        await asyncio.gather(*worker_tasks, return_exceptions=True)
        if shutdown_task:
            shutdown_task.cancel()
            await asyncio.gather(shutdown_task, return_exceptions=True)
        log("\n[!] All streams and subprocesses have been stopped safely.")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        log("\n[!] Application interrupted by user (Ctrl+C / Ctrl+Z). Exiting...")