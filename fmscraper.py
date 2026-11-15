import os
import sys
import json
import asyncio
import subprocess
import time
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
AUDIO_BITRATE = config["audio_bitrate"]
LOG_LEVEL = config["loglevel"]
CAPTURE_TIMEOUT = config["capture_timeout"]
STREAMS = config["streams"]

from playwright.async_api import async_playwright

def get_current_hourly_dir(stream_name):
    """
    Creates and returns a structured output directory per stream, date, and 
    hourly block in the format: stream/date_month_year/hourmin.
    """
    now = datetime.now()
    date_str = now.strftime("%d%m%y")
    hour_minute_str = now.strftime("%H00")

    hourly_dir = os.path.join(BASE_OUTPUT_DIR, date_str, stream_name, hour_minute_str)
    os.makedirs(hourly_dir, exist_ok=True)
    return hourly_dir


def get_seconds_until_next_hour():
    """Calculates exact seconds remaining until minutes = 00 of the next hour."""
    now = datetime.now()
    next_hour = (now + timedelta(hours=1)).replace(minute=0, second=0, microsecond=0)
    return (next_hour - now).total_seconds()


async def capture_m3u8_for_stream(stream_name, page_url):
    """
    Connects via CDP, opens an isolated background tab for a specific stream, 
    clicks #play_pause_button, captures the m3u8 link, and closes only that tab.
    """
    captured_m3u8 = []
    async with async_playwright() as p:
        try:
            browser = await p.chromium.connect_over_cdp(CDP_URL)
        except Exception as e:
            log(f"[-] Failed to connect via CDP: {e}", stream=stream_name)
            return None

        context = await browser.new_context()
        page = await context.new_page()

        def handle_request(request):
            if ".m3u8" in request.url and request.url not in captured_m3u8:
                captured_m3u8.append(request.url)
                log(f"[+] Captured Fresh M3U8 Stream URL: {request.url}", stream=stream_name)

        page.on("request", handle_request)

        try:
            log(f"Navigating to {page_url}...", stream=stream_name)
            await page.goto(page_url, timeout=60000, wait_until="domcontentloaded")

            play_button = page.locator("#play_pause_button")
            await play_button.wait_for(state="visible", timeout=15000)
            await play_button.click()
            log("Clicked #play_pause_button successfully!", stream=stream_name)

            elapsed = 0
            while not captured_m3u8 and elapsed < CAPTURE_TIMEOUT:
                await asyncio.sleep(1)
                elapsed += 1

        except Exception as e:
            log(f"[-] Error during interaction: {e}", stream=stream_name)
        finally:
            await page.close()
            await context.close()

    if captured_m3u8:
        return captured_m3u8[0]
    return None


async def record_stream_worker(stream_config):
    """
    A persistent background worker for a single stream. Loops indefinitely, 
    recapturing links, recording via FFmpeg, and restarting precisely at the top of every hour.
    """
    stream_name = stream_config.get("name")
    page_url = stream_config.get("page_url")

    if not stream_name or not page_url:
        log(f"[-] Error: Stream entry must contain both 'name' and 'page_url': {stream_config}")
        return

    session_count = 1
    capture_retries = 0

    try:
        while True:
            log(f"\n--- [Session #{session_count}] Starting cycle ---", stream=stream_name)
            m3u8_url = await capture_m3u8_for_stream(stream_name, page_url)

            if not m3u8_url:
                if capture_retries >= 5:
                    retry_at = (datetime.now() + timedelta(hours=1)).replace(minute=0, second=0, microsecond=0)
                    seconds_until_retry = (retry_at - datetime.now()).total_seconds()
                    retry_folder = retry_at.strftime("%H00")
                    log(f"[-] URL capture failed after 5 retries. Retrying at {retry_folder} in {int(seconds_until_retry)} seconds...", stream=stream_name)
                    await asyncio.sleep(seconds_until_retry)
                else:
                    capture_retries += 1
                    log(f"[-] Failed to capture URL. Retry {capture_retries}/5 in 10s...", stream=stream_name)
                    await asyncio.sleep(10)
                continue

            capture_retries = 0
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
                "-strftime", "1",
                "-reset_timestamps", "1",
                output_pattern
            ]

            seconds_to_next_hour = get_seconds_until_next_hour()
            log(f"[FFmpeg] Recording. Will restart automatically at the top of the hour in {int(seconds_to_next_hour)} seconds...", stream=stream_name)

            process = subprocess.Popen(cmd)
            start_time = time.time()

            try:
                while process.poll() is None:
                    if time.time() - start_time >= seconds_to_next_hour:
                        log("[!] Hour boundary reached (Minutes = 00). Restarting session cleanly...", stream=stream_name)
                        break
                    await asyncio.sleep(2)
            except asyncio.CancelledError:
                log("[!] Stopping stream worker due to shutdown request...", stream=stream_name)
                raise
            finally:
                if process.poll() is None:
                    process.terminate()
                    try:
                        process.wait(timeout=3)
                    except subprocess.TimeoutExpired:
                        process.kill()

            session_count += 1
            await asyncio.sleep(2)

    except asyncio.CancelledError:
        log("Worker successfully shut down.", stream=stream_name)


async def main():
    if not STREAMS:
        log("[-] Error: No streams defined in config.json.")
        return

    log(f"[+] Starting parallel recording for {len(STREAMS)} stream(s) aligned to hourly marks (00 minutes). Press Ctrl+C to stop all.")
    
    worker_tasks = [asyncio.create_task(record_stream_worker(stream)) for stream in STREAMS]

    try:
        await asyncio.gather(*worker_tasks)
    except asyncio.CancelledError:
        pass
    finally:
        for task in worker_tasks:
            if not task.done():
                task.cancel()
        await asyncio.gather(*worker_tasks, return_exceptions=True)
        log("\n[!] All streams and subprocesses have been stopped safely.")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        log("\n[!] Application interrupted by user (Ctrl+C / Ctrl+Z). Exiting...")