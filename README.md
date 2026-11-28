# FM Radio Stream Scraper

Capture radio stream URLs from station web pages and record the streams as
wall-clock-aligned MP3 segments using FFmpeg.

## Table of contents

- [Features](#features)
- [Requirements](#requirements)
- [Configuration setup](#configuration-setup)
- [Code flow](#code-flow)
- [Implementation reference](#implementation-reference)
- [Commands](#commands)
  - [Start recording as soon as URLs are captured](#start-recording-as-soon-as-urls-are-captured)
  - [Use the `--capture-now` compatibility option](#use-the---capture-now-compatibility-option)
  - [Schedule the first recording with `--start-at`](#schedule-the-first-recording-with---start-at)
  - [Display command help](#display-command-help)
- [Configuration reference](#configuration-reference)
- [Recording and recovery behavior](#recording-and-recovery-behavior)
- [Console status and logs](#console-status-and-logs)
- [Enhancement todo list](#enhancement-todo-list)
- [Shutdown and scheduling](#shutdown-and-scheduling)

## Features

- Captures each stream URL in a dedicated browser tab through Chromium's
  Chrome DevTools Protocol (CDP) endpoint.
- Starts recording after a stream's first URL is captured. URL captures are
  serialized across all streams, with a configurable delay after each capture
  finishes before another begins.
- Refreshes each stream URL on its own schedule. A successful capture schedules
  that stream's next refresh relative to the capture time.
- Compares the complete URLs, including query strings. If a refreshed URL is
  unchanged, its current FFmpeg process continues. If it differs, the old
  process is stopped and recording switches to the new URL immediately.
- Keeps an active FFmpeg process running if a scheduled URL refresh fails.
  Failed captures are retried; an unexpected FFmpeg exit triggers a fresh URL
  capture and recovery attempt.
- Supports per-stream daily pause windows, including windows crossing
  midnight. Recording and URL capture pause during the configured window; a
  fresh URL is captured before recording resumes.
- Splits output at local wall-clock interval boundaries. With the example
  configuration, segments align to `:00`, `:15`, `:30`, and `:45`.
- Checks for a same-name output file before starting a recording. If that
  minute's file already exists, it waits until the next minute and checks
  again. This avoids overwriting existing output; it does not add a delay when
  there is no collision.
- Prints a status table at startup and at the configured interval, including
  URL state, FFmpeg state and PID, next scheduled action/time, and stopped
  reason.
- Runs FFmpeg with terminal input disabled so it cannot change console echo or
  consume keystrokes intended for the shell.
- Emits lifecycle events such as `url_capture`, `stream_record_started`, and
  `stream_recording_stopped`. Captured stream URLs are not printed.
- Stops worker tasks and their FFmpeg processes on Ctrl+C or configured daily
  shutdown.

Recording starts, URL switches, pauses, shutdowns, and process failures can
produce a shorter segment than the configured interval. FFmpeg segments remain
aligned to local clock boundaries.

## Requirements

- Python 3.9 or later.
- The `playwright` Python package.
- Chromium running with remote debugging/CDP enabled at the configured
  `cdp_url`. The scraper connects to the existing browser; it does not launch
  or install Chromium.
- `ffmpeg` (with the `libmp3lame` encoder) and `pgrep` available on `PATH`.
- A station page with a visible player control matching `#play_pause_button`
  that causes an `.m3u8` request when clicked.

Install the Python dependency in the environment used to run the scraper:

```bash
python -m pip install playwright
```

Configure Chromium's CDP endpoint and make sure it is reachable before
starting the scraper.

## Configuration setup

The application reads `config.json` from the current working directory. Create
it from the tracked example and customize it locally:

```bash
cp config.example.json config.json
```

Edit `config.json` for your CDP endpoint, output location, station pages, and
pause schedules. Then run one of the commands in [Commands](#commands).

`config.json` is intentionally ignored by Git. Keep private station lists,
local schedules, credentials, and temporary authorization tokens in the local
file; do not commit them.

## Code flow

The following sequence describes the application's normal execution path:

1. `fmscraper.py` loads `config.json`, validates required settings and stream
   definitions, and resolves optional URL-refresh and capture-gap settings.
2. `main()` parses `--capture-now` and `--start-at`, rejects overlapping
   startup options or invalid times, and prevents startup when FFmpeg or
   configured streams are unavailable.
3. `main()` initializes shared stream status, creates one URL-capture
   coordinator, and starts one `record_stream_worker()` task per stream.
4. Each worker waits for configured pause windows to end, requests a stream
   URL from the coordinator, and schedules URL refreshes independently.
5. `UrlCaptureCoordinator.capture()` grants one browser capture at a time,
   waits out pauses and the shared capture gap, and calls
   `capture_m3u8_for_stream()`.
6. The capture function connects through Chromium CDP, opens an isolated
   browser context, navigates to the station page, clicks
   `#play_pause_button`, and records the first `.m3u8` network request.
7. The worker compares the complete captured URL with the URL currently used
   for recording. An unchanged URL keeps FFmpeg running; a changed URL stops
   the old process and starts a new one.
8. `start_ffmpeg_recording()` launches FFmpeg with wall-clock-aligned MP3
   segments. Recording and URL state continue independently until a pause,
   process failure, daily shutdown, or Ctrl+C ends the run.
9. Cleanup cancels worker and status tasks, stops FFmpeg processes gracefully,
   and rejects any pending URL captures.

## Implementation reference

| Function or class | Purpose |
| --- | --- |
| `log()` | Prints timestamped, optionally stream-tagged output and flushes stdout. |
| `update_stream_status()` | Updates one stream's shared status fields. |
| `log_lifecycle_event()` | Writes structured key/value lifecycle events. |
| `print_stream_status()` | Renders the console status table once. |
| `print_stream_status_periodically()` | Reprints status at the configured refresh interval. |
| `log_ffmpeg_output()` | Forwards FFmpeg stderr lines to the stream log. |
| `get_running_ffmpeg_pids()` | Detects existing `ffmpeg` processes and prevents conflicting startup. |
| `UrlCaptureCoordinator` | Serializes browser captures and enforces pauses and the shared gap. |
| `capture()` | Acquires the shared capture slot and runs one coordinated URL capture. |
| `stop_accepting()` | Stops the coordinator from accepting future URL captures. |
| `get_current_hourly_dir()` | Creates and returns today's `<output_dir>/<DDMMYY>/<stream>` directory. |
| `parse_pause_intervals()` | Converts `HHMM:HHMM` strings into validated pause tuples. |
| `get_current_pause_state()` | Determines whether a time is paused and when that pause ends. |
| `wait_until_unpaused()` | Waits through one or more adjacent pause windows. |
| `await_unless_paused()` | Runs a browser operation and cancels it if a pause begins. |
| `capture_m3u8_for_stream()` | Discovers one M3U8 URL through Chromium CDP and cleans up its context. |
| `stop_ffmpeg_recording()` | Stops one FFmpeg process, drains stderr logging, and records the reason. |
| `start_ffmpeg_recording()` | Starts segmented MP3 recording for a captured M3U8 URL. |
| `record_stream_worker()` | Owns one stream's URL refresh, retry, pause, recording, and recovery loop. |
| `report_unexpected_exit()` | Handles an exited FFmpeg process and schedules URL re-capture. |
| `launch_recording()` | Checks duplicate output names and starts FFmpeg when ready. |
| `stop_for_pause()` | Stops recording and clears URL state during a pause. |
| `stop_workers_at_configured_time()` | Cancels all workers at the configured local daily shutdown time. |
| `main()` | Initializes all tasks and services, runs them, and cleans up on exit. |

## Commands

Run commands from the project directory so the scraper can find `config.json`.
Use `python3` instead of `python` if that is how Python is named in your
environment.

### Start recording as soon as URLs are captured

```bash
python fmscraper.py
```

This is the normal mode. The scraper starts URL capture immediately, then
starts each stream's FFmpeg recording as soon as that stream's URL is captured.
Keep the process running to continue scheduled URL refreshes and recording.

### Use the `--capture-now` compatibility option

```bash
python fmscraper.py --capture-now
```

This legacy option is retained for compatibility. It has the same behavior as
running `python fmscraper.py` with no arguments: URL capture starts immediately.
It cannot be combined with `--start-at`.

### Schedule the first recording with `--start-at`

```bash
python fmscraper.py --start-at 1500
```

Replace `1500` with the desired local time in 24-hour `HHMM` format. The
scraper captures URLs immediately but delays the first recording until the next
occurrence of that time. The requested time must align with the configured
segment interval. For example, with a 15-minute interval, use a time ending in
`00`, `15`, `30`, or `45`.

If a stream's URL is not ready by the requested time, that stream starts as
soon as its URL is captured; it does not wait for the next interval boundary.
Do not use this option together with `--capture-now`.

### Display command help

```bash
python fmscraper.py --help
```

Prints the available command-line options and exits without starting captures
or FFmpeg.

At startup, the scraper exits if it detects **any** running process named
`ffmpeg`, not just one started for a configured stream. Stop existing FFmpeg
processes before starting the scraper.

## Configuration reference

The values below describe the settings in `config.example.json`. The values in
your local `config.json` take effect at startup.

| Setting | Description |
| --- | --- |
| `cdp_url` | Chromium CDP endpoint used for page capture. |
| `output_dir` | Base recording directory. Relative paths are resolved from the working directory. |
| `segment_time_seconds` | FFmpeg segment duration in seconds. Must equal `capture_interval_minutes` × 60. |
| `capture_interval_minutes` | Wall-clock segment interval in minutes. Must be a positive divisor of 60. |
| `status_refresh_seconds` | Time between console status table updates. The example uses 300 seconds (5 minutes); must be a positive integer. |
| `url_refresh_interval_hours` | Time between successful URL captures for each stream. The example uses 3 hours. |
| `url_capture_gap_seconds` | Minimum delay from the end of one URL capture to the start of the next capture across all streams. The example uses 120 seconds. |
| `capture_retries` | Retry-count threshold for logging that capture retries will continue. This does not cap or disable retries. |
| `capture_retry_delay_seconds` | Minimum delay before retrying a failed URL capture. The shared URL-capture gap may make the actual delay longer. |
| `page_navigation_timeout_ms` | Maximum page navigation wait in milliseconds. |
| `play_button_timeout_ms` | Maximum wait for the player button to become visible, in milliseconds. |
| `capture_timeout` | Maximum time, in seconds, to wait for an `.m3u8` request after starting playback. |
| `audio_bitrate` | MP3 audio bitrate passed to FFmpeg. |
| `loglevel` | FFmpeg log level. |
| `daily_shutdown_enabled` | Whether to stop all workers at `daily_shutdown_time`. |
| `daily_shutdown_time` | Local daily shutdown time in 24-hour `HH:MM` format. |
| `streams` | Stream definitions. Each entry requires `name` and `page_url`; `pause_time` is optional. |

`capture_interval_minutes` must divide 60, and `segment_time_seconds` must be
exactly that interval in seconds. For example, 15 minutes requires
`segment_time_seconds: 900`.

Each stream's `pause_time` is a list of `HHMM:HHMM` intervals in local time.
Intervals can cross midnight; for example, `2315:0550` pauses from 23:15 until
05:50. Use an empty list when a stream has no pause windows.

## Recording and recovery behavior

Recordings are stored under:

```text
<output_dir>/<DDMMYY>/<stream_name>/<HHMM>_<DDMMYY>.mp3
```

For example, `./recordings/251126/Example_Station/1439_251126.mp3`.
Filenames do not include a per-run session ID. If the file for the current
minute already exists, the worker waits until the next minute boundary and
checks the candidate filename again. Otherwise it starts recording without
waiting for a minute or segment boundary.

URL captures run one at a time across streams. The configured capture gap is
measured from the completion of one capture to the start of the next. A
successful capture schedules the next refresh for that stream relative to the
success time.

The full captured URL is compared exactly, including its query string. A
matching URL leaves a healthy FFmpeg process untouched. A changed URL stops
the current process and switches to the new URL immediately. A failed refresh
does not stop an otherwise healthy recording; the worker retries the capture.
If FFmpeg exits unexpectedly, the worker requests a fresh URL and attempts to
restart recording as soon as the shared capture scheduler allows.

During a configured pause, any running FFmpeg process is stopped and pending
URL capture operations are suspended or cancelled. When the pause ends, the
worker captures a fresh URL before restarting FFmpeg.

## Console status and logs

The status table prints once at startup and then every `status_refresh_seconds`
(300 seconds with the example configuration). It includes each stream's
captured-URL state, whether FFmpeg is active, its PID when active, the next
scheduled action and time, and the reason recording is stopped when
applicable.

Lifecycle log events include URL capture started/succeeded/failed, recording
started/stopped, delayed recording start due to a filename collision, and
worker errors. Captured `.m3u8` URLs are not written to the console logs.

## Enhancement todo list

The items below are proposed improvements based on the current implementation.
They are not currently implemented.

### Reliability and recovery

- [ ] Add per-stream health checks that distinguish browser capture failures,
  FFmpeg failures, and stalled network input.
- [ ] Add bounded exponential-backoff limits with jitter for URL retries.
- [ ] Preserve a known-good URL for a longer fallback period and record which
  URL is currently serving.
- [ ] Detect stalled FFmpeg processes that remain alive but produce no growing
  output file.
- [ ] Add FFmpeg output validation, including minimum file size and MP3
  integrity checks.
- [ ] Detect stale or orphaned browser tabs and close capture contexts safely.
- [ ] Add retry and timeout coverage for CDP connection, browser navigation,
  player-button waits, and network observation.
- [ ] Support direct stream URLs as a fallback when browser capture fails.
- [ ] Detect and report overlapping instances before any FFmpeg process starts.
- [ ] Add graceful recovery after a Chromium or FFmpeg crash.

### Recording quality and media management

- [ ] Add configurable output formats and codecs in addition to segmented MP3.
- [ ] Support lossless or copy-stream recording modes where the source permits.
- [ ] Add optional ID3 metadata such as station name, recording time, title,
  and artist.
- [ ] Add post-recording media normalization, silence detection, and volume
  analysis.
- [ ] Add optional FFmpeg post-processing hooks for trimming, tagging, and
  transcoding.
- [ ] Add configurable naming templates instead of the fixed timestamp filename.
- [ ] Support time-zone-aware scheduling and DST-safe local-time calculations.
- [ ] Add recording retention policies by age, size, stream, or disk usage.
- [ ] Add disk-space monitoring and pause recording before storage is exhausted.
- [ ] Support automatic file concatenation or on-demand archive generation.

### URL discovery and stream configuration

- [ ] Move the fixed `#play_pause_button` selector into per-stream configuration.
- [ ] Support CSS and XPath selectors for player controls.
- [ ] Support HLS playlists, DASH manifests, direct audio, or embedded iframe
  players.
- [ ] Support fallback selectors and several candidate page URLs per stream.
- [ ] Add cookie, header, authorization, and browser-profile configuration.
- [ ] Add stream-specific navigation waits and custom JavaScript hooks.
- [ ] Add URL allowlists or host validation to reject unexpected capture targets.
- [ ] Support scheduled URL-capture windows in addition to pause windows.
- [ ] Validate and log configuration changes from the loaded JSON file.
- [ ] Support environment-variable and CLI overrides for deployment settings.

### Scheduling and pause behavior

- [ ] Support named schedule profiles that can span multiple streams.
- [ ] Support weekdays, date ranges, recurring holidays, and overlapping pause
  windows.
- [ ] Add recurring start and stop schedules rather than one daily shutdown.
- [ ] Add pre-pause and post-pause buffers for clean recording boundaries.
- [ ] Support pause reason priorities and manual pause/resume controls.
- [ ] Add timezone offsets for remote or cross-region stations.
- [ ] Publish the next capture and recording action in machine-readable status.

### Operations and observability

- [ ] Add structured JSON logs with timestamps, stream IDs, event types, PIDs,
  and retry counts.
- [ ] Rotate, compress, and retain application and FFmpeg logs.
- [ ] Add optional Prometheus metrics and a health endpoint.
- [ ] Add a local web dashboard for live status, pause state, logs, and controls.
- [ ] Add a REST API for status, stream controls, configuration, and archives.
- [ ] Add notifications for repeated capture failures, FFmpeg exits, disk
  exhaustion, and daily shutdown.
- [ ] Support providers such as email, webhook, MQTT, Discord, or ntfy.
- [ ] Add run statistics for captures, restarts, uptime, bytes, and segment
  counts.
- [ ] Add operator commands for pause, resume, restart, and one-time capture.
- [ ] Provide a foreground `--dry-run` configuration and dependency validator.

### Configuration and deployment

- [ ] Split configuration loading and validation into a dedicated module.
- [ ] Add JSON Schema validation with clear field-level error messages.
- [ ] Support hot reload for streams and pause schedules without restarting
  FFmpeg unnecessarily.
- [ ] Support `.yaml` and `.toml` configuration as optional formats.
- [ ] Add Docker and Compose support with Chromium CDP and FFmpeg preinstalled.
- [ ] Add systemd service and timer examples for startup and daily shutdown.
- [ ] Add Windows and macOS process handling outside Linux `pgrep`.
- [ ] Provide resource limits and concurrency tuning for large stream lists.
- [ ] Support centralized configuration and secrets for managed installations.

### Archive, playback, and integrations

- [ ] Add a searchable archive index for stream, date, time, duration, and file
  size.
- [ ] Build a web player with timeline navigation and download support.
- [ ] Generate optional HLS or on-demand audio previews for the archive.
- [ ] Upload completed segments to S3-compatible storage or another destination.
- [ ] Publish completed segments through SMB, NFS, FTP, or an RSS/podcast feed.
- [ ] Integrate station metadata APIs or an electronic program guide.
- [ ] Add per-stream tagging and station grouping for the archive.

### Security and privacy

- [ ] Restrict dashboard and API access with authentication and role checks.
- [ ] Keep secrets out of logs and redact headers and URL credentials.
- [ ] Validate CDP endpoint hostnames and block unapproved browser navigation.
- [ ] Run browser and FFmpeg workers under least-privilege OS accounts.
- [ ] Add optional encryption for uploaded archives and credentials.
- [ ] Document copyright, privacy, and retention responsibilities for audio.

### Testing and maintainability

- [ ] Add unit tests for pause parsing, midnight intervals, scheduling, status,
  retries, and filename collisions.
- [ ] Add mocked CDP and Playwright integration tests for URL discovery.
- [ ] Add fake FFmpeg process tests for startup, crashes, forced termination,
  and stderr logging.
- [ ] Add an end-to-end sample using a local mock station and browser.
- [ ] Add CI checks for syntax, tests, lint, formatting, and config examples.
- [ ] Separate orchestration, browser capture, FFmpeg control, storage, and
  configuration into importable modules.
- [ ] Add a plugin system for capture strategies and post-processing backends.

## Shutdown and scheduling

Press Ctrl+C to stop the application cleanly. Avoid Ctrl+Z: on Unix-like
systems it suspends the process rather than shutting it down, so stream workers
and FFmpeg may not be cleaned up until the process is resumed and stopped.
FFmpeg is started with terminal input disabled. If `daily_shutdown_enabled` is
true, workers are also stopped at `daily_shutdown_time` using the machine's
local clock. An external system scheduler (such as cron or systemd) can be
used to start the scraper; startup scheduling is not managed by the
application.
