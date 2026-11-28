# Enhancement roadmap

This document lists proposed enhancements; none of these items are implemented
yet. Each item includes a brief implementation direction based on the current
design: JSON configuration, one asynchronous worker per stream, Playwright/CDP
URL capture, FFmpeg subprocess recording, and date/stream-based output folders.

Difficulty estimates assume one experienced developer and include integration
with the current code, but not extended production operation or support:

- **Easy:** a contained change, generally a few days.
- **Medium:** several days to roughly two weeks, including tests.
- **Hard:** multiple components or significant operational work, typically
  several weeks.
- **Very hard:** substantial research, data, or model evaluation in addition
  to engineering.

Google Colab is useful for short-lived experiments on uploaded or sample audio,
especially signal analysis, classification, transcription, and boundary
detection. It is not a suitable runtime for this always-on scraper, browser/CDP
service, persistent recording, secret-bearing production workloads, or
continuous archive processing. Colab-marked items below are candidates for
prototyping there; their production implementation still belongs in the
application or a separate service.

<details>
<summary><strong>Easy</strong> (21 ideas)</summary>

<details>
<summary>Reliability and recovery (4)</summary>

#### [ ] Exponential-backoff retries with jitter

**Approach:** Replace the fixed retry delay with a capped backoff calculation
in the worker and keep the shared URL-capture coordinator as the final gate.

#### [ ] Clean up stale browser contexts

**Approach:** Keep capture cleanup in `finally` blocks, add bounded close
timeouts, and record cleanup failures without masking the original capture
error.

#### [ ] Direct stream URL fallback

**Approach:** Add an optional direct URL to stream configuration and try it
through the same FFmpeg start/recovery code after configured browser capture
fails.

#### [ ] Prevent overlapping scraper instances

**Approach:** Acquire a process lock before starting workers; report the
existing instance clearly and release the lock during normal shutdown.

</details>

<details>
<summary>Recording quality and media management (1)</summary>

#### [ ] Configurable filename templates

**Approach:** Replace the fixed `strftime` output pattern with a validated
template, while retaining collision checks before FFmpeg starts.

</details>

<details>
<summary>URL discovery and stream configuration (3)</summary>

#### [ ] Configure the player selector per stream

**Approach:** Add a selector field to each `streams` entry and pass it to
`capture_m3u8_for_stream()` instead of hard-coding `#play_pause_button`.

#### [ ] Support CSS and XPath player selectors

**Approach:** Add a selector type alongside the configured selector and use the
appropriate Playwright locator method during capture.

#### [ ] Validate captured URL hosts

**Approach:** Parse each captured URL and compare its scheme and hostname
against per-stream allowlists before returning it to FFmpeg.

</details>

<details>
<summary>Scheduling and pause behavior (2)</summary>

#### [ ] Pre-pause and post-pause buffers

**Approach:** Add configurable offsets around pause boundaries and expose the
effective stop/resume times in the status table.

#### [ ] Machine-readable status

**Approach:** Serialize existing `STREAM_STATUS` fields to JSON on request or
through a local status endpoint, keeping console output as-is.

</details>

<details>
<summary>Operations and observability (1)</summary>

#### [ ] Log rotation and retention

**Approach:** Configure Python logging handlers for application logs and
separately rotate FFmpeg stderr output by file size or date.

</details>

<details>
<summary>Configuration and deployment (2)</summary>

#### [ ] YAML and TOML configuration

**Approach:** Add optional parsers that normalize into the same validated
settings structure as JSON.

#### [ ] systemd service and timer examples

**Approach:** Provide unit files that run the existing CLI with a working
directory, restart policy, and optional systemd timer for scheduled starts.

</details>

<details>
<summary>Archive, playback, and integrations (1)</summary>

#### [ ] Stream tags and station groups

**Approach:** Add optional tags and group fields to stream config and persist
them with each archive index entry.

</details>

<details>
<summary>Content intelligence and program-aware archiving (3)</summary>

#### [ ] Configure useful-content thresholds

**Google Colab:** Good for tuning candidate thresholds against labeled sample recordings.

**Approach:** Store per-stream thresholds in config and evaluate classifier
results to produce a review flag, not an irreversible deletion decision.

#### [ ] Quarantine low-quality recordings safely

**Approach:** Move flagged files to a quarantine directory after analysis,
retain originals for a configurable period, and never auto-delete by default.

#### [ ] Configure analysis privacy and retention

**Approach:** Make analysis opt-in, prefer local processing, and configure
separate retention policies for audio, transcripts, and derived metadata.

</details>

<details>
<summary>Security and privacy (3)</summary>

#### [ ] Redact secrets from logs

**Approach:** Centralize URL and header sanitization in logging helpers and
avoid logging raw config, authorization headers, or signed query strings.

#### [ ] Run with least OS privileges

**Approach:** Document a dedicated service account and configure deployments so
recordings, browser access, and process control use only required permissions.

#### [ ] Document content rights and retention

**Approach:** Add deployment guidance covering authorization, local laws,
privacy, access control, and retention obligations for captured audio.

</details>

<details>
<summary>Testing and maintainability (1)</summary>

#### [ ] Continuous integration checks

**Approach:** Add CI jobs for compilation, unit tests, lint/format checks, and
validation of `config.example.json`.

</details>

</details>

<details>
<summary><strong>Medium</strong> (42 ideas)</summary>

<details>
<summary>Reliability and recovery (5)</summary>

#### [ ] Per-stream health checks

**Approach:** Extend `record_stream_worker()` to track capture, FFmpeg, and
output-file activity separately, then expose each health state in
`STREAM_STATUS`.

#### [ ] Known-good URL fallback

**Approach:** Track the last successful URL and its age per worker; only retry
it under an explicit expiry policy, and report fallback use in lifecycle logs.

#### [ ] Stalled FFmpeg detection

**Approach:** Track the active segment's size and modification time; if it stops
growing past a configured timeout, restart FFmpeg through the existing recovery
path.

#### [ ] Validate completed audio segments

**Approach:** Add a post-segment check for minimum size and use FFprobe or a
short FFmpeg validation pass before marking a file complete.

#### [ ] Expand browser-operation retries and timeouts

**Approach:** Centralize CDP, navigation, player wait, and request-capture
timeouts in config, then route retries through a shared capture policy.

</details>

<details>
<summary>Recording quality and media management (7)</summary>

#### [ ] Configurable output formats and codecs

**Approach:** Move the fixed MP3 codec and extension from
`start_ffmpeg_recording()` into validated global or per-stream settings.

#### [ ] Lossless or source-copy recording

**Approach:** Add a recording mode that selects FFmpeg codec-copy or lossless
arguments only when the captured source supports them.

#### [ ] ID3 metadata

**Approach:** Pass station and timestamp metadata to FFmpeg where supported, or
write tags in a post-processing step once each segment closes.

#### [ ] Audio normalization, silence, and volume analysis

**Google Colab:** Good for experimenting with audio features and thresholds on sample clips.

**Approach:** Run optional FFmpeg filters or an analysis pass after segment
completion and save the measured levels alongside the file.

#### [ ] Recording retention policies

**Approach:** Add a separate scheduled cleanup task that applies configured
age, size, or per-stream limits only to recognized completed recordings.

#### [ ] Disk-space monitoring

**Approach:** Check free space before and during recording; set a visible
low-space state and pause or stop workers according to an explicit threshold.

#### [ ] Concatenate segments or create archives

**Approach:** Add an on-demand or scheduled archive command using FFmpeg
concat-demuxer inputs, leaving original segments unchanged.

</details>

<details>
<summary>URL discovery and stream configuration (4)</summary>

#### [ ] Fallback selectors and page URLs

**Approach:** Allow ordered selector and URL lists in stream configuration and
try each with the existing timeouts before reporting capture failure.

#### [ ] Capture availability windows

**Approach:** Extend pause-window parsing with allowed windows and make the
worker wait for a valid window before requesting a URL.

#### [ ] Validate and report configuration changes

**Approach:** Validate each stream into a normalized internal structure at
startup and log which supported settings are active without exposing secrets.

#### [ ] Environment and CLI configuration overrides

**Approach:** Define one precedence order—defaults, JSON, environment, CLI—and
resolve it before creating worker tasks.

</details>

<details>
<summary>Scheduling and pause behavior (1)</summary>

#### [ ] Named schedule profiles

**Approach:** Define reusable schedule objects in JSON and let streams refer to
profile names, merging stream overrides during configuration validation.

</details>

<details>
<summary>Operations and observability (6)</summary>

#### [ ] Structured JSON logs

**Approach:** Replace the formatted lifecycle string with a logging formatter
that emits timestamp, stream, event, and fields as JSON records.

#### [ ] Prometheus metrics and health endpoint

**Approach:** Export worker states and counters from the existing lifecycle
events through a small optional local metrics server.

#### [ ] Operational notifications

**Approach:** Emit notifications from existing failure and lifecycle events,
with rate limiting to avoid repeated alerts during retry loops.

#### [ ] Multiple notification providers

**Approach:** Define a small notifier interface and configure email or webhook
implementations separately from stream-worker logic.

#### [ ] Run statistics

**Approach:** Count capture results and recording transitions at existing
lifecycle event sites, and periodically persist summarized totals.

#### [ ] Dry-run and dependency validation

**Approach:** Add a CLI mode that loads and validates configuration, checks
required executables and CDP reachability, then exits without launching FFmpeg.

</details>

<details>
<summary>Configuration and deployment (3)</summary>

#### [ ] Separate configuration module

**Approach:** Move config loading and validation out of module import time into
a dedicated module that returns a typed settings object.

#### [ ] JSON Schema validation

**Approach:** Define a schema for global settings and stream entries, validate
before startup, and report field paths with errors.

#### [ ] Docker and Compose deployment

**Approach:** Package Python, Playwright, Chromium connectivity, and FFmpeg in
a container image, with config and recordings mounted as volumes.

</details>

<details>
<summary>Archive, playback, and integrations (4)</summary>

#### [ ] Searchable archive index

**Approach:** Record a metadata row when each segment completes, using SQLite
initially to index stream, timestamps, duration, and path.

#### [ ] HLS previews

**Approach:** Generate HLS playlists and preview chunks from completed segments
as an optional post-processing job.

#### [ ] Remote object-storage upload

**Approach:** Add an upload queue triggered by completed-segment events, with
retry state and configurable S3-compatible destinations.

#### [ ] Network shares and podcast feeds

**Approach:** Add destination adapters for file shares and generate an RSS feed
from indexed recordings with stable item identifiers.

</details>

<details>
<summary>Content intelligence and program-aware archiving (6)</summary>

#### [ ] Measure signal quality

**Google Colab:** Good for plotting levels, silence, clipping, and dropout metrics from sample audio.

**Approach:** Analyze loudness, clipping, silence, and dropout indicators after
recording, then attach quality measurements to the segment's metadata.

#### [ ] Confidence scores and human review

**Google Colab:** Good for comparing model confidence and calibration on a small labeled dataset.

**Approach:** Persist model confidence and review status with each segment, then
provide a simple CLI or dashboard queue for accept, reject, or correct actions.

#### [ ] Categorize content with multiple tags

**Google Colab:** Good for prototyping multi-label classifiers and evaluating tag quality.

**Approach:** Store normalized tags in archive metadata and support categories
such as health, music, news, sports, talk, and education.

#### [ ] Import broadcast schedules

**Approach:** Implement schedule-provider adapters for EPG feeds and manual
JSON schedules, normalized to timezone-aware program start and end times.

#### [ ] Search at program level

**Google Colab:** Useful for experimenting with transcript embeddings or semantic search on sample data.

**Approach:** Extend the archive index with program, tag, transcript, and source
segment relationships so results can link back to original recordings.

#### [ ] Correct program metadata and boundaries

**Approach:** Add editable metadata and clip-boundary records while keeping the
original recording immutable for reproducibility.

</details>

<details>
<summary>Security and privacy (3)</summary>

#### [ ] Authenticate dashboard and API access

**Approach:** Put authentication middleware in front of optional control
services and separate read-only status access from control permissions.

#### [ ] Restrict CDP and navigation targets

**Approach:** Validate the CDP endpoint at startup and enforce per-stream
hostname allowlists for both page navigation and captured media URLs.

#### [ ] Encrypt remote archives and credentials

**Approach:** Use destination-provider encryption and OS-managed secret storage;
do not implement custom cryptography in the scraper.

</details>

<details>
<summary>Testing and maintainability (3)</summary>

#### [ ] Unit tests for scheduling and worker helpers

**Approach:** Extract pure pause, timing, retry, and filename decisions from the
worker loop and test them with fixed datetimes and temporary directories.

#### [ ] Mocked browser-capture tests

**Approach:** Inject or mock Playwright/CDP interactions to test navigation,
button clicks, URL request detection, pauses, and cleanup without a live station.

#### [ ] FFmpeg process lifecycle tests

**Approach:** Use a fake executable or mocked subprocess to exercise startup,
stderr draining, normal termination, crashes, and forced kills.

</details>

</details>

<details>
<summary><strong>Hard</strong> (25 ideas)</summary>

<details>
<summary>Reliability and recovery (1)</summary>

#### [ ] Recover after browser or FFmpeg crashes

**Approach:** Add explicit process/browser health states and bounded reconnect
loops, reusing current worker cancellation and FFmpeg restart cleanup.

</details>

<details>
<summary>Recording quality and media management (2)</summary>

#### [ ] Post-recording processing hooks

**Approach:** Add a bounded post-processing queue that consumes completed
segments and runs configured trim, tag, or transcode steps outside the stream
worker.

#### [ ] Timezone-aware scheduling

**Approach:** Add an IANA timezone per stream and use timezone-aware datetimes
for pause windows, start times, shutdown, and segment-boundary calculations.

</details>

<details>
<summary>URL discovery and stream configuration (3)</summary>

#### [ ] Support HLS, DASH, direct audio, and iframe players

**Approach:** Introduce capture strategies selected per stream; keep the current
M3U8 network-request listener as the default strategy.

#### [ ] Cookies, headers, authorization, and browser profiles

**Approach:** Add optional per-stream browser-context settings, load secrets
from environment variables, and never print credential-bearing values.

#### [ ] Stream-specific waits and JavaScript hooks

**Approach:** Add opt-in capture settings for readiness conditions and
allowlisted page scripts, executed within the existing isolated context.

</details>

<details>
<summary>Scheduling and pause behavior (4)</summary>

#### [ ] Weekday, date-range, and holiday schedules

**Approach:** Extend pause entries with recurrence/date fields and centralize
matching in the pause-state helper, with explicit overlap semantics.

#### [ ] Recurring start and stop schedules

**Approach:** Generalize the existing daily shutdown task into schedule events
that can start, stop, or restart selected stream workers.

#### [ ] Pause priorities and manual controls

**Approach:** Represent pause reasons as typed state with priority, then add
CLI or API commands that set and clear a manual pause reason.

#### [ ] Per-stream timezone offsets

**Approach:** Use timezone-aware schedule parsing per stream and display both
the local stream time and host time in status output.

</details>

<details>
<summary>Operations and observability (3)</summary>

#### [ ] Live status dashboard

**Approach:** Build a separate UI that reads the machine-readable status API
and displays worker state, schedules, recent events, and controls.

#### [ ] REST control and archive API

**Approach:** Add an optional local service layer that communicates with worker
tasks through an asyncio command queue rather than changing worker state
directly.

#### [ ] Operator commands

**Approach:** Add a command queue for pause, resume, restart, and capture-now
requests; have each worker apply commands at safe loop boundaries.

</details>

<details>
<summary>Configuration and deployment (4)</summary>

#### [ ] Hot reload

**Approach:** Watch the config file, validate a replacement before applying it,
then update worker schedules and restart only streams whose relevant settings
changed.

#### [ ] Windows and macOS process support

**Approach:** Replace the Linux-only `pgrep` check with platform-aware process
discovery and test termination semantics on each supported OS.

#### [ ] Resource limits and concurrency tuning

**Approach:** Add configurable limits for simultaneous captures and active
recordings, building on the current serialized capture coordinator.

#### [ ] Central configuration and secrets

**Approach:** Introduce a config-provider interface and secret references;
resolve secrets at startup and redact them from logs and diagnostics.

</details>

<details>
<summary>Archive, playback, and integrations (2)</summary>

#### [ ] Web archive player

**Approach:** Serve indexed files through a read-only archive API and build a
browser UI for search, playback, and download.

#### [ ] Station metadata and program-guide integrations

**Approach:** Add schedule-provider adapters that normalize external station
data into the same internal program schedule model.

</details>

<details>
<summary>Content intelligence and program-aware archiving (3)</summary>

#### [ ] Derive tags from schedules, metadata, or audio

**Google Colab:** Good for testing audio-derived tags; schedule and metadata integration belongs in the application.

**Approach:** Add tag sources as separate metadata fields and merge them with
provenance so automatic and manual labels remain distinguishable.

#### [ ] Split or label recordings by program

**Google Colab:** Good for prototyping alignment of schedules and audio boundaries on sample recordings.

**Approach:** Preserve FFmpeg's existing short segments, then use schedule
boundaries to create program-level indexes or concatenate exact program clips
with program title, category, and actual timestamps.

#### [ ] Handle overruns and schedule changes

**Approach:** Treat schedules as estimates, reconcile them with actual segment
times, preserve adjacent-program audio, and record uncertain boundaries for
review.

</details>

<details>
<summary>Testing and maintainability (3)</summary>

#### [ ] Local end-to-end fixture

**Approach:** Provide a local mock station page and test media endpoint so a
full capture-to-segment flow can be exercised without external services.

#### [ ] Split the application into importable modules

**Approach:** Move settings, browser capture, FFmpeg process management, worker
orchestration, and archive code into modules while preserving current behavior
behind the CLI.

#### [ ] Capture and post-processing plugin interfaces

**Approach:** Define narrow strategy interfaces for URL discovery and completed
segment processing, retaining current Playwright and FFmpeg behavior as default
plugins.

</details>

</details>

<details>
<summary><strong>Very hard</strong> (2 ideas)</summary>

<details>
<summary>Content intelligence and program-aware archiving (2)</summary>

#### [ ] Classify speech, music, silence, noise, and broadcast elements

**Google Colab:** Good for evaluating pretrained models on short, representative clips.

**Approach:** Add an optional post-recording analysis queue that runs local
audio classifiers on completed segments and stores time ranges and labels.

#### [ ] Refine program boundaries using audio transitions

**Google Colab:** Good for visualizing transition features and assessing boundary suggestions.

**Approach:** Use speech/music transition detection to suggest boundary
adjustments after schedule-based segmentation, preserving the original audio.

</details>

</details>
