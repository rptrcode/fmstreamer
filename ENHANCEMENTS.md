# Enhancement roadmap

This roadmap lists possible improvements. Nothing here is implemented yet.
Start with the recommendations below; the expandable lists contain the full
backlog, grouped by difficulty and topic.
Some items below cite yt-dlp's options as design references. They are
inspiration for comparable workflows, not a dependency or a recommendation to
copy options that do not fit continuous radio recording.

## Recommended starting points

1. **Make recording more reliable.** Add focused tests, retry handling, and
   detection for recordings that stop unexpectedly.
2. **Make problems easier to spot.** Improve status, logs, and alerts before
   adding a dashboard or remote controls.
3. **Protect recordings.** Monitor disk space and validate completed audio;
   quarantine questionable files instead of deleting them automatically.
4. **Build a searchable archive.** Save basic station, time, and file details
   before adding a web player or cloud uploads.
5. **Experiment with audio analysis.** Use Google Colab and sample recordings
   to test silence, noise, and content labels before integrating a model.
6. **Add program schedules in stages.** First import schedules and label
   recordings; split audio only after boundaries and overruns are handled.
7. **Keep original recordings.** Treat automatic quality checks and tags as
   suggestions until they have been reviewed.

These are suggested starting points, not a required order. Difficulty is an
estimate: Easy, Medium, Hard, or Very hard. Colab notes identify ideas that can
be prototyped on sample audio; Colab is not intended to run the always-on
scraper or handle production recordings.

<details>
<summary><strong>Easy</strong> (21 ideas)</summary>

<details>
<summary>Reliability and recovery (4)</summary>

#### [ ] Space out repeated retries

**Implementation approach:** In `record_stream_worker()`, replace the fixed retry delay
  with capped exponential backoff and random jitter. Reset
  the retry counter after a successful URL capture, and show
  the next retry time in stream status. Keep retries responsive
  to pause windows and service shutdown, and distinguish URL
  capture retries from FFmpeg reconnect behavior.

**yt-dlp reference:** [Download Options](https://github.com/yt-dlp/yt-dlp#download-options)
separates retry counts and retry delays by failure type; the
same separation can guide our capture and file-operation retry
settings.

#### [ ] Close browser tabs after capture

**Implementation approach:** Keep page and context cleanup in `finally` blocks in
  `capture_m3u8_for_stream()`. Add bounded close timeouts and
  log cleanup failures separately so they do not hide the
  original capture result.

#### [ ] Allow a backup stream URL

**Implementation approach:** Add an optional direct media URL to each stream entry and
  validate it at startup. When page capture fails, try the
  configured fallback through the existing FFmpeg launch and
  restart path, while indicating which source is active.

#### [ ] Prevent multiple scraper service instances

**Implementation approach:** Ensure deployment allows only one scraper service
  instance, even if different Linux accounts try to start it.
  Prefer one fixed systemd service with its account set during
  installation, or add a host-wide guard if multiple template
  instances remain supported. Test that a second instance cannot
  record at the same time.

</details>

<details>
<summary>Recording quality and media management (1)</summary>

#### [ ] Choose recording file names

**Implementation approach:** Add a validated filename template with known fields such as
  stream name, date, and time. Use it when constructing
  FFmpeg output paths, sanitize stream-derived path
  components, and retain the existing collision check. Keep
  paths rooted under the configured output directory and test
  date changes, invalid fields, path separators, and collisions.

**yt-dlp reference:** [Filesystem Options](https://github.com/yt-dlp/yt-dlp#filesystem-options)
and [Output Template](https://github.com/yt-dlp/yt-dlp#output-template)
show configurable output paths and templates. Our template
should stay intentionally smaller and support only recorder
fields that can be validated.

</details>

<details>
<summary>URL discovery and stream configuration (3)</summary>

#### [ ] Choose the play button for each station

**Implementation approach:** Add a `play_button_selector` option to each stream
  configuration and pass it into `capture_m3u8_for_stream()`.
  Keep the current selector as the default so existing config
  files continue to work.

#### [ ] Support different ways to find player buttons

**Implementation approach:** Allow a selector strategy such as CSS or XPath alongside
  the selector value. Build the appropriate Playwright
  locator in the capture function and test invalid selectors
  and timeouts with mocked pages.

#### [ ] Check captured stream URLs are trusted

**Implementation approach:** Add per-stream allowed schemes and hostnames, then parse
  each observed request URL before accepting it. Reject
  unexpected hosts with a lifecycle event that omits signed
  query strings and credentials.

</details>

<details>
<summary>Scheduling and pause behavior (2)</summary>

#### [ ] Add a buffer around scheduled pauses

**Implementation approach:** Add configurable minutes before and after each pause
  boundary. Calculate the effective stop and resume times in
  the pause helpers, and display them in status so the buffer
  behavior is predictable.

#### [ ] Export stream status for other tools

**Implementation approach:** Serialize `STREAM_STATUS` into a stable JSON shape
  containing stream state, process PID, next action, and
  reason. Initially write it to a configurable local status
  file atomically; an HTTP endpoint can be added later
  without changing the schema.

</details>

<details>
<summary>Operations and observability (1)</summary>

#### [ ] Rotate and clean up old logs

**Implementation approach:** Replace ad-hoc file logging with Python rotating handlers
  for application logs, and direct FFmpeg output to a managed
  log sink. Configure maximum size and retained backups,
  while preserving console status output.

</details>

<details>
<summary>Configuration and deployment (2)</summary>

#### [ ] Allow YAML or TOML settings files

**Implementation approach:** Move parsing behind a config-loading function that chooses
  JSON, YAML, or TOML by extension. Normalize every format
  into the same validated settings object, and keep JSON as
  the default to avoid breaking current deployments.

#### [ ] Add Linux service and timer examples

**Implementation approach:** Provide systemd unit and timer examples that set the
  working directory, user, environment, restart policy, and
  paths to config and recordings. Document how daily shutdown
  interacts with systemd restarts.

</details>

<details>
<summary>Archive, playback, and integrations (1)</summary>

#### [ ] Group stations and add labels

**Implementation approach:** Allow optional group and tag fields in each stream entry.
  Include them in status output and later archive metadata,
  validating that labels are strings and do not affect output
  paths unless explicitly configured.

</details>

<details>
<summary>Content intelligence and program-aware archiving (3)</summary>

#### [ ] Set rules for what counts as useful audio

**Colab prototype:** Good for tuning candidate thresholds against labeled sample
  recordings.

**Implementation approach:** Add per-stream thresholds for measures such as silence
  ratio, average level, clipping, and detected speech/music.
  Apply rules only after a segment closes and mark results
  for review rather than deleting audio automatically.

#### [ ] Review or quarantine poor-quality recordings

**Implementation approach:** Create a quarantine folder and a metadata record explaining
  why a segment was flagged. Move only completed files,
  retain them for a configured period, and provide a
  restore/review command before any cleanup is allowed.

#### [ ] Control how analysis data is stored

**Implementation approach:** Add opt-in settings for local analysis, transcript storage,
  and retention periods for derived data. Keep these settings
  separate from audio retention and make the default avoid
  sending recordings to external services.

</details>

<details>
<summary>Security and privacy (3)</summary>

#### [ ] Hide passwords and private URLs in logs

**Implementation approach:** Add a shared redaction helper for URLs, query strings,
  headers, and config values, and use it in browser and
  FFmpeg lifecycle logging. Add tests with signed URLs and
  credentials to ensure sensitive values never appear.

#### [ ] Run with only the permissions needed

**Implementation approach:** Document a dedicated service account and restrict
  read/write access to the config, output, and log
  directories. Ensure deployment instructions do not require
  running the scraper as an administrator or root.

#### [ ] Document recording rights and retention

**Implementation approach:** Add a concise operations section describing permission to
  record, applicable privacy and copyright rules, access
  control, and retention choices. Make clear that operators
  are responsible for confirming rights in their
  jurisdiction.

</details>

<details>
<summary>Testing and maintainability (1)</summary>

#### [ ] Run automatic checks when code changes

**Implementation approach:** Add a CI workflow that compiles Python, runs unit tests and
  linting, and validates `config.example.json`. Keep tests
  independent of live stations, CDP endpoints, and FFmpeg
  availability where possible.

</details>

</details>

<details>
<summary><strong>Medium</strong> (43 ideas)</summary>

<details>
<summary>Reliability and recovery (5)</summary>

#### [ ] Show the health of each station

**Build it in steps:** Track URL capture, FFmpeg, and file-writing status separately. Update these values when workers start, fail, pause, or recover. Show the states and last error in the status table.


**Implementation approach:** Extend each `STREAM_STATUS` entry with separate capture,
  recorder, and output-progress states. Update them at
  existing lifecycle transitions and show the latest
  successful capture and last error in the status table.

#### [ ] Temporarily reuse the last working URL

**Build it in steps:** Save the last URL that worked and when it was captured. After a failed refresh, reuse it only if it is still within a configured age limit. Show clearly when the fallback is in use.


**Implementation approach:** Store the last successful URL and capture time in each
  worker. If a refresh fails, reuse it only when it is below
  a configurable age limit, and log/status-mark the fallback
  so operators know it may expire.

#### [ ] Detect when a recording stops growing

**Build it in steps:** Check the current output file size every few seconds. If the size does not change for a configured time, stop that FFmpeg process. Capture a fresh URL and restart, then report the restart reason.


**Implementation approach:** Track the active output file size and last-growth time for
  each FFmpeg process. If it stays unchanged beyond a
  configured threshold, stop the process using the existing
  cleanup helper and schedule a fresh capture/restart.

#### [ ] Check finished audio files

**Build it in steps:** After FFmpeg closes a segment, check that the file exists and is not empty. Use FFprobe to confirm it can be read. Mark bad files as failed and keep them for later inspection.


**Implementation approach:** After FFmpeg closes a segment, verify that it exists,
  exceeds a minimum size, and can be probed by FFprobe. Mark
  failed files as incomplete and report the result rather
  than treating every process exit as a valid recording.

#### [ ] Make browser capture more reliable

**Build it in steps:** Put browser timeouts in one place in the config. Retry only temporary failures, with a limit on attempts. Keep pause and shutdown cancellation working, and report which capture step failed.


**Implementation approach:** Centralize CDP connection, navigation, button, and M3U8
  wait timeouts, then add a small bounded retry policy for
  transient failures. Keep pause cancellation responsive and
  report each failure stage distinctly.

</details>

<details>
<summary>Recording quality and media management (7)</summary>

#### [ ] Choose the recording format and quality

**Build it in steps:** Add a small list of supported format choices to the config. Build the matching FFmpeg arguments for each choice. Reject unsupported settings at startup and test that each choice creates a playable file.


**Implementation approach:** Move the fixed codec, extension, bitrate, and container
  arguments into validated global or per-stream settings.
  Build FFmpeg arguments from supported format profiles and
  reject incompatible combinations before starting workers.
  Keep conversion choices explicit so users know when audio
  is transcoded versus copied.

**yt-dlp reference:** [Video Format Options](https://github.com/yt-dlp/yt-dlp#video-format-options)
and [Post-processing Options](https://github.com/yt-dlp/yt-dlp#post-processing-options)
show how output format and conversion are selected. Our
profiles should focus on audio codecs/containers and FFmpeg
capabilities actually supported by this recorder.

#### [ ] Keep the original audio quality when possible

**Build it in steps:** Add a mode that copies the incoming audio without converting it. Check whether the source can be saved in the selected file type. If not, report the problem or use a configured conversion mode.


**Implementation approach:** Add a source-copy mode using FFmpeg stream copy when the
  input codec and target container permit it. Probe the input
  where possible, fall back only by explicit policy, and
  document that copy mode may not produce MP3 output.

#### [ ] Add station and time details to audio files

**Build it in steps:** Choose the station name and recording time as metadata fields. Add them when FFmpeg creates each file or tag the file after it closes. Check the saved tags with FFprobe.


**Implementation approach:** Pass station and timestamp metadata to FFmpeg when writing
  a segment, or run a post-segment tagging step for fields
  FFmpeg cannot set reliably. Sanitize metadata values and
  test tags with a media probe. Preserve the original segment
  if tagging fails and report the failure separately.

**yt-dlp reference:** [Post-processing Options](https://github.com/yt-dlp/yt-dlp#post-processing-options)
includes metadata embedding and post-processing hooks. Here,
such work should run only after FFmpeg closes the segment.

#### [ ] Check volume, silence, and audio levels

**Build it in steps:** Run an analysis after each segment is complete. Save level, silence, clipping, and dropout results next to the file. Try the checks on sample recordings first, then choose thresholds for warnings.


**Colab prototype:** Good for experimenting with audio features and thresholds on sample
  clips.

**Implementation approach:** Run an optional FFmpeg analysis pass after segment
  completion to measure loudness, silence, clipping, and
  level variation. Save the measurements in sidecar metadata
  and tune thresholds with representative sample audio before
  using them to flag files.

#### [ ] Automatically manage old recordings

**Build it in steps:** Add rules for how long to keep files or how much space each station can use. First provide a report-only mode showing what would be removed. Delete only old, completed recordings after the user enables cleanup.


**Implementation approach:** Add a separate cleanup task with per-stream age and size
  limits. Only consider files matching the scraper’s known
  naming/layout and not currently being written; support
  dry-run reporting before deletion.

#### [ ] Warn when recording space is low

**Build it in steps:** Check free disk space before recording and while it runs. Show a warning at one limit and stop safely at a lower limit. Resume only after space is available and report the change.


**Implementation approach:** Check free space before launching FFmpeg and periodically
  while workers are active. Add a configurable warning/stop
  threshold, report it in status, and use a defined recovery
  rule when space becomes available.

#### [ ] Join segments or create archives

**Build it in steps:** Add a separate command that finds completed segments for a station and time range. Join them with FFmpeg into a new file. Keep the original segments and check the new file before reporting success.


**Implementation approach:** Add an offline command that reads completed segments in
  timestamp order and uses FFmpeg concat or packaging. Keep
  source segments unchanged, validate generated output, and
  write archives to a separate destination.

</details>

<details>
<summary>URL discovery and stream configuration (4)</summary>

#### [ ] Try backup page addresses and player buttons

**Build it in steps:** Allow a list of page addresses and button selectors for each station. Try them one by one using the current timeout. Stop at the first successful URL capture and summarize which attempts failed.


**Implementation approach:** Allow ordered lists of page URLs and player selectors per
  stream. Try each candidate with the configured timeout,
  stop when a valid M3U8 URL is found, and include the failed
  candidate index in logs without leaking sensitive URLs.

#### [ ] Set times when URL capture is allowed

**Build it in steps:** Add allowed time ranges to stream settings. Before browser capture, check whether the current time is inside a range. If not, wait until the next allowed time and show that time in status.


**Implementation approach:** Add allowed capture windows using the same time parsing and
  timezone rules as pause windows. Have the coordinator defer
  capture until a window opens, while workers continue
  detecting FFmpeg exits.

#### [ ] Check settings and report what is enabled

**Build it in steps:** Load and validate all settings before starting workers. Print a short summary of active options and stream names. Hide passwords and private URL parts, and explain invalid fields clearly.


**Implementation approach:** Parse configuration into a normalized structure, validate
  types and cross-field constraints, then print a redacted
  startup summary of active options. Include stream names and
  feature states, but never credentials or signed URLs. Make
  the summary explicit about effective defaults and whether
  each optional behavior is enabled.

**yt-dlp reference:** [Configuration](https://github.com/yt-dlp/yt-dlp#configuration)
documents how command-line settings and configuration files
work together; our summary should show resolved settings
without exposing private values.

#### [ ] Override settings from the command line

**Build it in steps:** Choose which settings should have command-line options. Apply values in a documented order: defaults, config file, environment, then command line. Validate the final values before startup.


**Implementation approach:** Add CLI options for commonly changed settings and define a
  clear precedence order: defaults, config file, environment,
  then CLI. Resolve and validate the final settings once
  before creating tasks. Keep service-only options out of
  scraper runtime overrides unless systemd behavior is
  intentionally changed.

**yt-dlp reference:** [Usage and Options](https://github.com/yt-dlp/yt-dlp#usage-and-options)
and [Configuration](https://github.com/yt-dlp/yt-dlp#configuration)
provide a useful model for a documented CLI/config precedence
rule. This application should expose only settings useful for
service operation, not mirror yt-dlp's large option surface.

</details>

<details>
<summary>Scheduling and pause behavior (1)</summary>

#### [ ] Reuse schedules across stations

**Build it in steps:** Create named schedule groups in the config. Let each stream use one or more groups. Check that every group name exists and define how a stream-specific schedule combines with a shared one.


**Implementation approach:** Add named schedule profiles to config and let stream
  entries reference one or more profiles. Validate references
  at startup and define whether stream-specific windows
  replace or extend profile windows.

</details>

<details>
<summary>Operations and observability (7)</summary>

#### [ ] Write logs in a format other tools can read

**Build it in steps:** Keep the existing human-readable logs and add an optional JSON format. Include time, stream, event, and process ID as separate fields. Check that private values are removed before writing logs.


**Implementation approach:** Replace string-concatenated lifecycle records with
  structured logging fields for event, stream, timestamp,
  PID, and retry. Support JSON output as an option while
  keeping human-readable console logs. Include explicit
  capture/recording transitions and error categories, not
  high-volume raw request or signed URL details.

**yt-dlp reference:** [Verbosity and Simulation Options](https://github.com/yt-dlp/yt-dlp#verbosity-and-simulation-options)
offers distinct progress, quiet, and diagnostic output modes.
For a long-running service, structured lifecycle events and
systemd journal integration are a better fit than a download
progress bar.

#### [ ] Expose health and performance information

**Build it in steps:** Count successful and failed captures, FFmpeg restarts, and completed files. Make these numbers available on a local read-only endpoint. Test that the endpoint does not expose private URLs or allow control actions.


**Implementation approach:** Count capture outcomes, worker states, FFmpeg restarts, and
  segment completions at existing event points. Expose them
  through an optional local metrics endpoint with no control
  operations.

#### [ ] Send alerts when something goes wrong

**Build it in steps:** Choose important events that need an alert, such as repeated capture failure or low disk space. Send alerts outside the stream worker so recording is not delayed. Limit repeated alerts and send a recovery notice.


**Implementation approach:** Connect notifications to high-value lifecycle events such
  as repeated capture failure, unexpected FFmpeg exit, disk
  pressure, or worker crash. Add rate limits and recovery
  notifications to avoid alert floods.

#### [ ] Choose where alerts are sent

**Build it in steps:** Define one common way for the app to send an alert. Add providers such as email or a webhook one at a time. Store provider passwords outside the config file and test delivery failures.


**Implementation approach:** Define a small notifier interface and configure one or more
  providers such as email or webhooks. Keep delivery
  asynchronous with bounded retries so a notification outage
  cannot block recording.

#### [ ] Track captures, restarts, and recording time

**Build it in steps:** Count capture attempts, failures, restarts, and recording duration for each stream. Save summaries regularly so they survive a restart. Add a command to view totals by stream and date.


**Implementation approach:** Aggregate counters and durations from capture and recording
  lifecycle events. Persist periodic summaries locally so
  totals survive restarts, and include per-stream and overall
  views.

#### [ ] Check setup without starting recordings

**Build it in steps:** Add a `--dry-run` command that reads the config and checks required programs, paths, and settings. Optionally check the browser connection. Do not click the player or start FFmpeg in this mode.


**Implementation approach:** Add a `--dry-run` mode that loads and validates config,
  checks required binaries and output permissions, and
  optionally tests CDP reachability. It must not click play
  or launch FFmpeg unless a separate explicit test flag is
  used.

#### [ ] Restart the service when the scraper hangs

**Build it in steps:** Track whether stream workers are healthy. Check that FFmpeg is still running and recordings are being written, not just that Python is alive. Send systemd a heartbeat only while the service is healthy. If the heartbeat stops, systemd should restart the scraper. Test a stuck worker and confirm a healthy service is not restarted.

</details>

<details>
<summary>Configuration and deployment (3)</summary>

#### [ ] Move settings into a separate module

**Build it in steps:** Move config reading and validation out of the main script. Return one settings object from the new module. Pass it into `main()` and workers, then test importing modules without loading a real config.


**Implementation approach:** Move config loading and validation out of module import
  time into a dedicated settings module. Return a typed
  settings object and pass it into `main()` and worker
  creation to make tests/imports safe.

#### [ ] Give clearer errors for invalid settings

**Build it in steps:** Write a schema describing allowed config fields and types. Check the file against it at startup. Show the exact field and expected value in each error, and retain checks for values that must agree.


**Implementation approach:** Define a JSON Schema for global and stream settings,
  validate before startup, and format errors with the exact
  config path and expected value. Keep cross-field checks,
  such as segment interval consistency, explicit.

#### [ ] Provide a Docker setup

**Build it in steps:** Create an image with Python and FFmpeg, and install the needed Playwright components. Mount config and recordings as folders. Document how the container reaches the existing Chromium CDP service and verify files persist after restart.


**Implementation approach:** Create a container image with the supported Python,
  Playwright libraries, and FFmpeg, while connecting to
  Chromium through a configurable CDP address. Mount config
  and recordings as volumes and document network and
  permissions.

</details>

<details>
<summary>Archive, playback, and integrations (4)</summary>

#### [ ] Index and search recordings by station and date

**Build it in steps:** Create a local SQLite index for each segment, recording its stream, start/end time, path, size, and validation status. Write an entry only after a segment is closed, and make updates idempotent so a restart cannot create duplicate records. Add a search command. On startup, reconcile indexed entries with files on disk and report missing, orphaned, or incomplete recordings without deleting anything.


**Implementation approach:** Add a SQLite archive index populated when segments close,
  storing a stable segment ID, stream, path, start/end time,
  size, and validation status. Track lifecycle states such as
  recording, complete, and failed/incomplete, then reconcile
  interrupted records with files on startup. Provide a
  read-only search/report CLI first; do not make the index a
  reason to overwrite or delete recordings.

**yt-dlp reference:** [Download Archive](https://github.com/yt-dlp/yt-dlp#video-selection)
tracks completed downloads to avoid repeating work, while
[Filesystem Options](https://github.com/yt-dlp/yt-dlp#filesystem-options)
includes sidecar metadata output. Our index should add
recorder-specific completion and recovery state rather than
relying only on a filename or archive marker.

#### [ ] Create short web-playable previews

**Build it in steps:** After a file is complete, optionally make a smaller preview copy with FFmpeg. Store it separately and link it to the original in the archive. Keep preview creation optional and check the output.


**Implementation approach:** Generate optional preview renditions from completed
  recordings using FFmpeg and store them separately from
  originals. Add duration/size limits and record the source
  file relationship in the archive index.

#### [ ] Upload recordings to cloud storage

**Build it in steps:** Add a background queue for completed recordings. Upload files to a configured cloud bucket, retry temporary failures, and compare checksums. Read credentials securely and keep them out of logs.


**Implementation approach:** Add a completed-segment upload queue with a pluggable
  S3-compatible backend, retry state, and checksum
  verification. Read credentials from environment or a secret
  provider and never include them in logs.

#### [ ] Share recordings through folders or feeds

**Build it in steps:** Copy completed, checked files to a configured network folder. Optionally create an RSS feed from the archive index. Use a stable ID for each file so restarting does not publish duplicates.


**Implementation approach:** Add destination adapters for a mounted network share and an
  RSS feed backed by the archive index. Publish only
  validated completed files and use stable item IDs to
  prevent duplicate feed entries.

</details>

<details>
<summary>Content intelligence and program-aware archiving (6)</summary>

#### [ ] Measure audio quality

**Build it in steps:** Start with simple measurements such as volume, silence, clipping, and dropouts. Save the results with each recording. Test the measurements on known good and bad samples before using them to flag files.


**Colab prototype:** Good for plotting levels, silence, clipping, and dropout metrics
  from sample audio.

**Implementation approach:** Analyze each completed segment for loudness, clipping,
  silence, and dropout indicators, then store measurements
  and quality flags in its metadata. Use Colab or local
  sample notebooks to check metrics against known examples
  first.

#### [ ] Show confidence and let people review results

**Build it in steps:** Save each automatic result with its confidence and model name. Mark new results as waiting for review. Add a simple list where a person can accept, reject, or correct each result.


**Colab prototype:** Good for comparing model confidence and calibration on a small
  labeled dataset.

**Implementation approach:** Store each detection with its confidence, model/version,
  and a pending/accepted/rejected review state. Start with a
  simple CLI report or local review page and preserve
  reviewer corrections separately from model output.

#### [ ] Add labels like health, music, or news

**Build it in steps:** First let users add labels to recordings. Store who or what added each label. Later, try an audio model on sample clips and show its suggested labels separately from confirmed labels.


**Colab prototype:** Good for prototyping multi-label classifiers and evaluating tag
  quality.

**Implementation approach:** Add a tag list to archive records and allow manual labels
  first; later add optional multi-label audio classification.
  Keep model-generated tags distinct from human tags and
  store confidence and model provenance.

#### [ ] Load station program schedules

**Build it in steps:** Start with a simple schedule file and support one known guide format. Convert entries to a common station, program, start, and end format. Keep the source and import time so updates can be checked.


**Implementation approach:** Add a schedule importer for a documented feed format plus a
  simple manual JSON format. Normalize programs to
  timezone-aware start/end times, retain the source and
  import time, and handle updates without overwriting
  recording history.

#### [ ] Search recordings by program and topic

**Build it in steps:** Link schedule entries and labels to recordings in the archive database. Add text search first. Add transcript or meaning-based search later, after privacy and transcription quality are understood.


**Colab prototype:** Useful for experimenting with transcript embeddings or semantic
  search on sample data.

**Implementation approach:** Extend the archive index with program links, tags, and
  optionally transcript text. Start with SQLite text search;
  add semantic search only after transcription quality and
  privacy choices are settled.

#### [ ] Edit program names and start/end times

**Build it in steps:** Store corrections separately from the original schedule. Add a command or page to change the title and boundaries. Rebuild any program clips from the original recordings so source audio stays unchanged.


**Implementation approach:** Store editable program metadata and boundary offsets
  separately from source audio. Provide a review command/UI
  that saves revisions and can regenerate derived clips
  without altering the original recording.

</details>

<details>
<summary>Security and privacy (3)</summary>

#### [ ] Protect the dashboard and API

**Build it in steps:** Keep the service local by default. Require sign-in before allowing remote access. Give read-only status and control actions different permissions, and check permission on every control request.


**Implementation approach:** Require authentication for remote access, separate
  read-only status from control endpoints, and bind locally
  by default. Store secrets outside the repository and add
  authorization checks for every control operation.

#### [ ] Limit which browser and stream addresses are allowed

**Build it in steps:** Add allowed web addresses to settings. Check the CDP address, station page, and captured media URL before using them. Reject addresses outside the list and explain which check failed.


**Implementation approach:** Validate CDP endpoints and station page URLs against
  configured schemes/hosts before navigation. Also validate
  captured media URLs and reject private or unexpected
  targets unless explicitly allowed.

#### [ ] Protect stored passwords and uploaded recordings

**Build it in steps:** Load passwords from the operating system or a secret manager, not from committed files. Use the cloud provider’s encryption for uploads. Document how operators protect and restore access keys.


**Implementation approach:** Use OS secret storage or a deployment secret manager for
  credentials, and use destination-provided encryption for
  remote objects. Avoid custom cryptography; document key
  handling and encrypted backup/restore.

</details>

<details>
<summary>Testing and maintainability (3)</summary>

#### [ ] Test schedules and stream behavior

**Build it in steps:** Move time calculations into small functions that can be tested without running the scraper. Test normal and overnight pauses, exact boundary times, cancellation, and duplicate file names with fixed test times.


**Implementation approach:** Extract pause parsing, schedule matching, retries, and
  filename decisions into deterministic helpers. Test
  same-day and overnight windows, boundaries, cancellation,
  and collisions using fixed times and temporary directories.

#### [ ] Test browser capture without visiting live stations

**Build it in steps:** Replace browser calls with test objects that act like a page and browser. Test navigation, button clicks, URL detection, timeout, pause, and cleanup. Run tests without a live station or CDP service.


**Implementation approach:** Mock Playwright page/context methods and request events to
  cover navigation, selector handling, M3U8 discovery,
  timeout, pause cancellation, and cleanup. Keep these tests
  independent of a real CDP browser.

#### [ ] Test recording start, stop, and failure handling

**Build it in steps:** Use a fake FFmpeg program in tests. Check the command arguments, output logs, normal stop, crash, and forced stop. Confirm the worker reports failures and cleans up without real recordings.


**Implementation approach:** Use a fake FFmpeg executable or mocked `Popen` to test
  arguments, process exit, stderr draining, graceful
  termination, forced kill, and worker recovery without
  recording a real station.

</details>

</details>

<details>
<summary><strong>Hard</strong> (25 ideas)</summary>

<details>
<summary>Reliability and recovery (1)</summary>

#### [ ] Restart after browser or recorder crashes

**Build it in steps:** Track whether the browser connection and FFmpeg process are healthy. On failure, stop related work cleanly and retry with a limit and delay. Make sure shutdown cancels retries and does not start new processes.


**Implementation approach:** Represent browser availability and FFmpeg health
  explicitly, then add bounded reconnect/restart loops with
  backoff. Reuse existing stop and cleanup functions and
  ensure cancellation/shutdown always takes precedence.

</details>

<details>
<summary>Recording quality and media management (2)</summary>

#### [ ] Run optional steps after a recording finishes

**Build it in steps:** When a segment closes, put its path in a background work queue. Run tasks such as analysis or tagging from that queue. Limit the queue size and report failed tasks without interrupting live recording.


**Implementation approach:** Emit a completed-segment event and send it to a bounded
  background queue for tagging, analysis, or transcoding.
  Track failures independently so slow post-processing cannot
  block live stream workers.

**yt-dlp reference:** [Post-processing Options](https://github.com/yt-dlp/yt-dlp#post-processing-options)
supports work after a download stage. Our equivalent should
use a bounded queue and must not run on an actively written
segment or stall live capture.

#### [ ] Use the right local time for each station

**Build it in steps:** Store each station’s timezone in config. Use timezone-aware time values for pauses and schedules. Test daylight-saving clock changes and store a UTC time as well as the station’s local time.


**Implementation approach:** Use Python `zoneinfo` and timezone-aware datetimes
  throughout pause, start, shutdown, and segment scheduling.
  Define behavior for daylight-saving gaps/repeats and store
  timestamps in UTC alongside local display time.

</details>

<details>
<summary>URL discovery and stream configuration (3)</summary>

#### [ ] Support more player and stream types

**Build it in steps:** Keep the current M3U8 capture as one option. Add one capture method at a time for direct URLs, DASH, or embedded players. Return the discovered media address in the same format to the recording worker.


**Implementation approach:** Define capture strategies for the existing M3U8 request
  method, direct URLs, DASH manifests, and iframe players.
  Select a strategy per stream and return a normalized
  media-source result to the recording worker.

#### [ ] Support stations that require sign-in

**Build it in steps:** Allow a browser context to load saved sign-in data or request headers from a protected file. Keep one isolated context per capture. Check that private values never appear in status or logs.


**Implementation approach:** Configure isolated browser contexts with optional cookies
  or storage state and headers, loaded from protected local
  files or environment-backed secrets. Validate access
  settings and redact them from diagnostics.

**yt-dlp reference:** [Authentication Options](https://github.com/yt-dlp/yt-dlp#authentication-options)
and [Network Options](https://github.com/yt-dlp/yt-dlp#network-options)
show cookie and request-header patterns. Reuse the concepts
only where a station requires them; do not put credentials in
the main config or command line.

#### [ ] Customize how each station page is opened

**Build it in steps:** Add per-station options for when navigation is ready and which embedded player to use. Allow custom page scripts only when explicitly configured. Test each option with a mock page before using it on a live station.


**Implementation approach:** Add per-stream navigation options such as readiness
  condition, iframe selector, and permitted JavaScript setup.
  Keep scripts opt-in and constrain them to the isolated page
  context. If a station needs authentication, prefer browser
  storage state or cookies with restrictive file permissions;
  pass only explicitly configured request headers to the
  browser and, where required, FFmpeg. Redact credentials,
  cookies, authorization headers, and signed URLs from logs.

**yt-dlp reference:** [Network Options](https://github.com/yt-dlp/yt-dlp#network-options)
and [Authentication Options](https://github.com/yt-dlp/yt-dlp#authentication-options)
cover custom headers, cookies, and other request context.
For this app, authentication should use the existing isolated
browser capture and protected local secrets rather than
exposing a general-purpose command-line credential interface.

</details>

<details>
<summary>Scheduling and pause behavior (4)</summary>

#### [ ] Schedule around weekdays and holidays

**Build it in steps:** Add weekdays and date exceptions to schedule entries. Put the matching rules in one testable helper. Decide and document what happens when two pause or recording periods overlap.


**Implementation approach:** Extend schedule entries with weekdays, date ranges, and
  exception dates, then centralize evaluation in a tested
  schedule helper. Define precedence for overlapping pause
  and active windows.

#### [ ] Schedule regular start and stop times

**Build it in steps:** Replace the single daily shutdown task with schedule events for starting and stopping streams. Send these events to the stream workers. Test missed events and ensure events do not create duplicate recordings.


**Implementation approach:** Replace the single-purpose daily shutdown coroutine with a
  scheduler that emits start/stop events for selected
  streams. Keep worker tasks long-lived and apply events
  through their command queues.

#### [ ] Add manual pause and resume controls

**Build it in steps:** Add a manual pause state for each stream. Let a local command or protected API set and clear it. Show whether the pause is manual or scheduled and make resume behavior explicit.


**Implementation approach:** Add a per-stream manual pause state checked by the worker
  alongside configured pauses. Expose commands through a
  local CLI or authenticated API and report who/what changed
  the state.

#### [ ] Use a separate timezone for each station

**Build it in steps:** Read a timezone name for each station and use it to calculate that station’s schedule. Show the station’s local next action in status. Test different timezones and daylight-saving changes.


**Implementation approach:** Add an IANA timezone field to stream config and calculate
  its pauses and schedules in that timezone. Show the
  stream-local next action and host-local time in status
  output.

</details>

<details>
<summary>Operations and observability (3)</summary>

#### [ ] Show live stream status in a dashboard

**Build it in steps:** First expose the existing status data through a read-only local endpoint. Build a simple page that refreshes it and shows each stream, recorder, next action, and last error. Add controls only as a separate step.


**Implementation approach:** Expose a read-only status API from the application and
  build a separate UI that polls or subscribes to it. Show
  capture state, FFmpeg PID, next action, last error, and
  recent lifecycle events.

#### [ ] Add an API for controls and recordings

**Build it in steps:** Add separate API routes for status, stream commands, and archive search. Send commands to workers through queues rather than changing them directly. Require sign-in for controls and test invalid requests.


**Implementation approach:** Add an optional local web service with separate status,
  control, and archive routes. Route commands through asyncio
  queues to workers, validate inputs, and protect control
  endpoints with authentication.

#### [ ] Control streams while the scraper is running

**Build it in steps:** Give each worker a command queue. Add pause, resume, recapture, and restart commands. Apply commands between normal worker steps and return a clear result to the caller.


**Implementation approach:** Create an asyncio command queue per worker for pause,
  resume, recapture, and restart requests. Process commands
  at safe loop boundaries and return an explicit success or
  failure response to the caller.

</details>

<details>
<summary>Configuration and deployment (4)</summary>

#### [ ] Apply settings changes without restarting

**Build it in steps:** Watch for config file changes. Validate the new file before applying it. Compare old and new settings, update only affected workers, and keep the old settings if the update fails.


**Implementation approach:** Watch the config file, parse and validate a complete
  replacement before applying it, then diff stream settings.
  Update schedules in place and restart only affected
  workers, rolling back if application fails.

#### [ ] Support running on Windows and macOS

**Build it in steps:** List the operating-system-specific process actions used by the app. Put them behind a small common interface. Test process discovery and shutdown on Linux, Windows, and macOS before claiming support.


**Implementation approach:** Replace Linux-specific `pgrep` and process assumptions with
  a small platform abstraction for process discovery and
  termination. Add CI or documented test runs on each
  supported operating system.

#### [ ] Control how much work runs at once

**Build it in steps:** Add settings for how many browser captures and recordings may run at the same time. Use async limits around those operations. Show waiting streams and test that every stream gets a turn.


**Implementation approach:** Add configurable semaphores for browser captures and active
  FFmpeg processes, building on `UrlCaptureCoordinator`. Show
  queued work in status and test fairness so one stream
  cannot starve others.

#### [ ] Manage settings and passwords centrally

**Build it in steps:** Define one interface for loading settings and passwords. Keep local files as the first provider, then add a managed provider. Load only needed secrets and hide them from logs and error messages.


**Implementation approach:** Introduce a settings-provider interface that can load
  config locally or from a managed service, with secret
  references resolved at startup. Cache only what is needed
  and redact provider responses from logs.

</details>

<details>
<summary>Archive, playback, and integrations (2)</summary>

#### [ ] Browse and play saved recordings

**Build it in steps:** Use the archive database to list and search recordings in a read-only web page. Serve files only from the recording folder. Add access checks and test that a request cannot read other files.


**Implementation approach:** Use the archive index to provide a read-only browser
  interface for filtering, playback, and download. Serve only
  files under the configured recording root and add
  pagination and access controls.

#### [ ] Connect to station guides and program listings

**Build it in steps:** Choose one guide source and convert its entries to the app’s common schedule format. Save when and where each entry came from. Let an operator choose whether manual or guide data takes priority.


**Implementation approach:** Implement schedule-provider adapters that convert external
  guide data into a common program record. Cache imports,
  track source/update time, and let manual schedules override
  imported data explicitly.

</details>

<details>
<summary>Content intelligence and program-aware archiving (3)</summary>

#### [ ] Create labels from schedules or audio

**Build it in steps:** Use schedule data for the first labels. Later, add audio model suggestions and store their confidence and source. Test models in Colab with sample clips, then run chosen models in a local background task.


**Colab prototype:** Good for testing audio-derived tags; schedule and metadata
  integration belongs in the application.

**Implementation approach:** Combine station/program metadata and optional audio-model
  predictions into tags with source and confidence fields.
  Prototype audio-derived labels in Colab, then move
  inference into a local post-processing worker.

#### [ ] Separate recordings by scheduled program

**Build it in steps:** Keep the current recordings as original source files. Match program times to those files and create a program index or a new program file. Save the exact start and end times and links to source files.


**Colab prototype:** Good for prototyping alignment of schedules and audio boundaries on
  sample recordings.

**Implementation approach:** Keep the current clock-aligned FFmpeg segments as immutable
  source files, then use schedule boundaries to index or
  assemble program clips. Record actual clip boundaries and
  link every clip to its source segments.

#### [ ] Handle programs that run early or late

**Build it in steps:** Compare actual recording times with the schedule. Mark overlaps and gaps instead of guessing. Keep audio around uncertain boundaries and let an operator correct the program split later.


**Implementation approach:** Treat guide times as estimates and compare actual
  audio/segment times against adjacent program entries.
  Preserve uncertain boundary audio, flag overlaps or gaps
  for review, and never discard source segments.

</details>

<details>
<summary>Testing and maintainability (3)</summary>

#### [ ] Test the full flow with a sample station

**Build it in steps:** Create a local test webpage and a small sample audio source. Run the scraper against them in an automated test. Check that it finds the URL, writes a segment, updates status, and cleans up.


**Implementation approach:** Create a local HTML player page and test audio endpoint
  that emit a predictable media request. Run the application
  against them in CI to verify capture, segment creation,
  status updates, and cleanup end to end.

#### [ ] Break the code into smaller modules

**Build it in steps:** Move one area at a time, starting with settings and pause helpers. Add tests before moving browser and FFmpeg code. Keep the command-line behavior the same after each move.


**Implementation approach:** Move settings, pause/scheduling helpers, browser capture,
  FFmpeg process management, archive, and orchestration into
  separate modules. Preserve the CLI and migrate one boundary
  at a time with tests to guard behavior.

#### [ ] Allow add-ons for capture and audio processing

**Build it in steps:** Define a small standard that every capture or audio add-on must follow. Keep the current capture as the default. Load only add-ons named in config and report an add-on error without stopping other streams.


**Implementation approach:** Define small typed interfaces for URL discovery and
  completed-segment processors, with the current Playwright
  and FFmpeg path as built-in implementations. Load only
  explicitly configured plugins and isolate errors per
  plugin.

</details>

</details>

<details>
<summary><strong>Very hard</strong> (2 ideas)</summary>

<details>
<summary>Content intelligence and program-aware archiving (2)</summary>

#### [ ] Recognize speech, music, silence, and noise

**Build it in steps:** Collect sample audio that is allowed for testing. Try existing models in Colab and compare their results with human labels. Choose a model, then run it after recording and save labels, time ranges, and confidence.


**Colab prototype:** Good for evaluating pretrained models on short, representative
  clips.

**Implementation approach:** Build a post-recording analysis pipeline that samples or
  segments audio and runs local pretrained classifiers,
  storing time ranges, labels, confidence, and model version.
  Compare candidate models on representative, rights-cleared
  clips in Colab before choosing a production model.

#### [ ] Improve program split points using audio changes

**Build it in steps:** Start from the station schedule to find likely split times. Analyze a short area around each time for silence or a change in content. Suggest a new boundary for review and create clips without changing original files.


**Colab prototype:** Good for visualizing transition features and assessing boundary
  suggestions.

**Implementation approach:** Use schedule times to propose initial boundaries, then
  analyze nearby audio for silence, speech/music changes, or
  transitions. Produce suggested offsets with confidence for
  human approval and generate clips without modifying source
  recordings.

</details>

</details>
