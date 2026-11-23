# FM Radio Stream Scraper

This script captures radio stream URLs from configured station pages and records
them as segmented MP3 files using FFmpeg.

## Requirements

- Python with the `playwright` package installed in the environment used to run
  the script.
- A Chromium browser available through the configured Chrome DevTools Protocol
  (CDP) URL.
- `ffmpeg` and `pgrep` available on `PATH`.

## Running

Run the scraper from this directory so it can load `config.json`:

```bash
python fmscraper.py
```

To attempt an initial capture for each stream at startup before returning to
the normal schedule:

```bash
python fmscraper.py --capture-now
```

The scraper exits with an error if another `ffmpeg` process is already
running. Use the same Python environment that provides Playwright; this
project's local startup script may activate that environment before running
the scraper.

## Configuration

All scraper settings are in `config.json`:

| Setting | Description |
| --- | --- |
| `cdp_url` | Chromium CDP endpoint used for page capture. |
| `output_dir` | Base directory for recordings; relative paths are resolved from the working directory. |
| `segment_time_seconds` | Length of each output segment in seconds. |
| `capture_interval_minutes` | Capture/recording rotation interval in minutes; must be a positive divisor of 60. |
| `capture_now_delay_seconds` | Per-stream startup staggering when using `--capture-now`. |
| `capture_retries` | Number of retries after the initial failed capture attempt. |
| `capture_retry_delay_seconds` | Delay between capture retries. |
| `page_navigation_timeout_ms` | Page navigation timeout in milliseconds. |
| `play_button_timeout_ms` | Player button visibility timeout in milliseconds. |
| `capture_timeout` | Maximum time, in seconds, to wait for a stream URL after starting playback. |
| `audio_bitrate` | FFmpeg MP3 audio bitrate. |
| `loglevel` | FFmpeg log level. |
| `daily_shutdown_enabled` | Whether the scraper stops all workers at the configured daily time. |
| `daily_shutdown_time` | Local time for daily shutdown, in 24-hour `HH:MM` format. |
| `streams` | Stations to capture, each with a `name`, `page_url`, and optional `pause_time` intervals. |

Pause intervals use `HHMM:HHMM` and support intervals crossing midnight.
Recording files are stored under `<output_dir>/<DDMMYY>/<stream_name>/`.

The daily startup schedule and log rotation are managed separately by the
system crontab; they are not configured by this application.
