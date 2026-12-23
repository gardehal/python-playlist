# Background playback, stream length and upload time

## Problem

Three README TODOs depend on the same data: what each hosting service returns per stream.
- Background playback does nothing today. `backgroundContent` is stored on `StreamSource` (`model/StreamSource.py:34`) and `QueueStream` (`model/QueueStream.py:29`), but the web play route never reads it. `server.py:489` (`play`) renders `play.html` with only an index, and the CLI `PlaybackService.play` (`services/PlaybackService.py:56`) ignores it.
- Length: `QueueStream.playtimeSeconds` exists (`model/QueueStream.py:30`). It is set only by the HTML scrape path (`services/FetchService.py:486-504`) and `CreateQueueStreamUseCase` (`application/use_cases/create_queue_stream_use_case.py:57`). Both `playtimeSeconds` lines in the feed paths are commented out (`services/FetchService.py:227`, `:326`). The yt-dlp provider returns `duration_seconds` (`infrastructure/providers/youtube_provider.py:29`) but nothing stores it on fetch.
- Upload time: `QueueStream.publishedAt` exists (`model/QueueStream.py:31`) but is typed `int` while defaulting to `datetime`. Nothing in the repo assigns it. `services/FetchService.py:246` notes the HTML path has no real publish date. The RSS path parses `pubDate` with time (`services/FetchService.py:391-392`) but uses it only to filter.

## Scope

### Success criteria
- AC1: Stream length is stored on fetch when the provider returns it, in both the legacy and new fetch paths, and shown in the web playlist details.
- AC2: Upload time is stored as a full timezone-aware datetime (not date only) when the provider returns it, and survives a save and load cycle. It is `None` otherwise.
- AC3: In web playback, when the current QueueStream has `backgroundContent` set, the player advances to the next stream when the current one ends, with no user input.
- AC4: Playback of streams without `backgroundContent` is unchanged.

### Non-goals
- NG1: No backfill of existing stored records. Old records keep `None`.
- NG2: No new hosting services or fetch sources.
- NG3: No CLI playback change (CLI comes later).
- NG4: Length is not used to time playback. Advancing depends on the player's end event, not on a timer.

## Decisions
- D1: Store `publishedAt` as a UTC-aware `datetime` and fix the type hint from `int`. Simplest alternative: unix `int`. Rejected because a datetime keeps the time-of-day readable and matches the existing default.
- D2: Reuse `playtimeSeconds` as the length field. No new field. Rejected alternative: a `durationSeconds` field, which would duplicate it.
- D3: Background playback advances to the next QueueStream on the player's end event. Rejected alternative: a timer from length, which breaks with ads, pauses, or a wrong length.

## Assumptions
- A1: Each provider returns length and time only sometimes. Each field is set only when the provider gives it, and otherwise stays `None`. Verified per provider in Slice 1, not assumed.
- A2: Records written without these fields load with `None`. Pattern: `services/LegacyService.py:171`. Checked in Slice 1.

## Approach
1. Slice 1 audits each provider path in code and records what it returns for length and time.
2. Populate the fields in both fetch paths and fix the `publishedAt` type.
3. Slice 2 passes `backgroundContent` into `play.html` and adds the advance behaviour, leaving the CLI as is.

## Todos

### Slice 1: Length and upload time (AC1, AC2, A1, A2, D1, D2, NG1)
- [ ] Audit what each path returns for length and time, and record it in Results: `services/FetchService.py`, `infrastructure/providers/youtube_provider.py`, `application/use_cases/fetch_playlist_from_sources_use_case.py`, `ports/external_stream_provider.py` (A1)
- [ ] Fix `publishedAt` type hint to `datetime` in `model/QueueStream.py` (D1)
- [ ] Set `playtimeSeconds` and `publishedAt` from provider data in `application/use_cases/fetch_playlist_from_sources_use_case.py` and `services/FetchService.py` (AC1, AC2)
- [ ] Confirm the queue stream repository round-trips a datetime in `infrastructure/repositories/base_service_queue_stream_repository.py` (AC2, A2)
- [ ] Show length in the playlist details template `templates/playlists/details.html` when present (AC1)

### Slice 2: Background playback (AC3, AC4, D3, NG3, NG4)
- [ ] Pass `backgroundContent` and the next index to the template from `server.py` (`play`) (AC3)
- [ ] Advance on the player's end event in `templates/play.html` only when `backgroundContent` is set (AC3, AC4, D3)

## Notes / considerations
- Deferred: the HTML scrape path has no real publish date. Dates for those streams stay `None`.
- Deferred: the RSS `pubDate` filter in `FetchService` is untouched.
- Parity rule: keep the legacy and new fetch paths in step (see `docs/memory.md`, Source Metadata).

## Validation
- Planned: `python -m unittest discover -s tests -p "test*.py"` passes, with no new failures vs the baseline of 142.
- Planned: new unit tests for length and time set from provider data, datetime round-trip, and `None` when absent.
- Planned: a web test that the play page includes the advance behaviour only for background streams.
- Planned: manual check of playback in the browser (needs a human).

## Results
_Not started._
