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

Create a local configuration from the example, then edit it for your
environment and stream pages:

```bash
cp config.example.json config.json
python fmscraper.py
```

`config.json` is intentionally ignored by Git because it may contain local
stream lists, schedules, paths, or credentials. Do not commit credentials or
temporary authorization tokens in stream URLs.

For compatibility with older invocations, the following flag is accepted;
startup URL captures are immediate by default:

```bash
python fmscraper.py --capture-now
```

To capture each stream at startup and begin the first recording at the next
occurrence of a specific local clock time (which must align with the configured
recording interval):

```bash
python fmscraper.py --start-at 1500
```

URL capture starts immediately at startup by default; `--capture-now` remains
available as a compatibility alias. `--capture-now` and `--start-at` cannot be
used together. `--start-at` captures URLs at startup but delays the first
recording until the requested local time. If a stream's URL capture is still
in progress at that time, that stream starts recording as soon as its URL is
ready; it does not wait for another interval boundary.

The scraper exits with an error if any `ffmpeg` process is already running.
Use the same Python environment that provides Playwright; this project's local
startup script may activate that environment before running the scraper.

## Configuration

All scraper settings are in your local `config.json`; the repository includes
`config.example.json` with placeholder stream settings:

| Setting | Description |
| --- | --- |
| `cdp_url` | Chromium CDP endpoint used for page capture. |
| `output_dir` | Base directory for recordings; relative paths are resolved from the working directory. |
| `segment_time_seconds` | Length of each output segment in seconds; must equal `capture_interval_minutes` × 60. |
| `capture_interval_minutes` | Wall-clock segment interval in minutes; must be a positive divisor of 60. |
| `status_refresh_seconds` | Interval in seconds between console status table updates; defaults to 300 seconds (5 minutes) and must be a positive integer. |
| `url_refresh_interval_hours` | Time between successful URL captures for each stream; defaults to 3 hours. |
| `url_capture_gap_seconds` | Minimum delay between completion of one URL capture and the start of the next capture across all streams; defaults to 120 seconds. |
| `capture_retries` | Failed capture attempts per retry cycle before logging that retries continue. |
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
Each stream starts recording immediately after its initial URL is captured,
unless `--start-at` was provided. URL captures never overlap: a shared
coordinator enforces the configured gap after each capture completes. While a
stream's URL is being refreshed, its current FFmpeg recording continues.
Successful captures schedule the next refresh relative to that stream's last
successful capture. URLs are compared exactly, including their query strings.
An identical complete URL keeps the current FFmpeg process; a changed URL
stops that process and starts a new one immediately. Failed refreshes leave an
active recording untouched and are retried.
The next retry waits at least `capture_retry_delay_seconds`; the shared
`url_capture_gap_seconds` may make the actual wait longer.

When a configured pause begins, the stream's FFmpeg process is stopped and
URL captures are suspended. On resume, a fresh URL capture is required before
recording starts again. Application shutdown also stops the stream workers and
their FFmpeg processes.

FFmpeg output segments remain aligned to local wall-clock interval boundaries
(`:00`, `:15`, `:30`, `:45` with a 15-minute interval). Immediate recording
starts and URL changes can produce a shortened segment; pauses, shutdown, or
process failures can also end a segment early. Segment filenames use the
`HHMM_DDMMYY.mp3` format (for example, `1439_251126.mp3`) without a per-run
session ID. Before recording starts, the application checks whether the
current minute's output filename already exists; if it does, recording waits
until the next minute boundary and checks again. If FFmpeg exits unexpectedly,
the worker immediately queues a fresh URL capture and restarts recording after
the shared capture gap permits it.

The status table prints at startup and then every `status_refresh_seconds`
(300 seconds by default; change this value in `config.json` to adjust the
interval). It reports each stream's URL state, FFmpeg state and PID, next
scheduled action and time, and a stopped reason. Lifecycle logs use events
such as `url_capture`, `stream_record_started`, and
`stream_recording_stopped`; captured URLs are not printed.

The daily startup schedule and log rotation are managed separately by the
system crontab; they are not configured by this application.
