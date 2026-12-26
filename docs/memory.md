# Memory - durable findings

This file is reserved for conventions, gotchas, and non-obvious facts.
It should not be used as a log of every session or minor change. Entries should be short and prefixed with the date added/edited.

## Product

- [2026-12-23] Purpose: an accountless single stop for following creators across multiple platforms. Users do not log in or create accounts, so fixes that need credentials or cookies are out of scope.
- [2026-12-23] The CLI is sunsetting. Strip it over time to bare bones: list items (playlists, queue streams) and play videos from the CLI. Adding, removing and other edits are removed. Prioritize the web app.
- [2026-12-23] `tests/debug_youtube_download.py` is a manual debug probe, not a unit test. It hits YouTube over the network and is not collected by `unittest discover`. Use it to reproduce yt-dlp download failures.

## Naming Conventions

### Domain Entities
- Avoid ambiguous names like `Stream`. Use specific entity names such as `StreamSource` or `QueueStream` to maintain clarity across the codebase. (2026-10-07)


## Backend
### Routing
- [2026-12-06] Fetch starts request a fresh Flask-WTF CSRF token because the token rendered with a long-lived playlist page can expire; CSRF failures may return HTML rather than JSON.

### Framework
- [2026-12-22] Decision: stay on Flask; do not migrate to FastAPI. The app is a local single-user UI with no API consumers, so FastAPI's async and OpenAPI gains do not apply. Long work already runs on threads (`server.py` fetch and download starts).
- [2026-12-22] A migration would overlap the hexagonal cutover and rewrite every route and the web tests that prove parity. Flask features have no drop-in replacement: about 40 `flash()` calls feeding toasts, Flask-WTF forms, `CSRFProtect`, and Bootstrap-Flask.
- [2026-12-22] Size of the web layer if revisited: 33 `@app.route` routes, about 17 templates using `url_for` and `get_flashed_messages`, and about 78 test matches on the Flask test client. Effort was estimated by reading, not by a spike. If typing is needed, add Pydantic models at the use-case boundary instead.

### Legacy Service
- [2026-12-24] `services/LegacyService.py` stays for now. It is a manual run-once tool to repair data the author broke earlier in the repo, not a live code path. Its `refactor*` functions and the `print(line)` dump are kept on purpose; do not delete them as dead code.

### Layout
- [2026-12-24] Bootstrap's `.row` has a -0.75rem side margin and gives direct children `width: 100%`. This app uses `.row` without a `.container`, so content rows shift left and wrapped buttons stack. Flex items ignore `display: inline`, so style their children directly. `static/css/style.css` sets `.row` to `margin: 0` and keeps `#navbar` at the old offset.

### Source Metadata
- [2026-11-07] Odysee RSS exposes per-video thumbnails via `itunes:image[href]`; store the URL at fetch time.
- [2026-11-07] CLI `-add` omits `isWeb` and `remoteId`; infer both from YouTube URIs so manual
	QueueStreams receive thumbnail URLs too.
- [2026-11-14] When a web QueueStream name is blank, `CreateQueueStreamUseCase` obtains it via
	`ExternalStreamProvider.fetch_metadata`; missing/failed titles must not be persisted as empty names.
- [2026-11-14] YouTube playlist imports retain the playlist thumbnail on `Playlist.thumbnailUrl`; audio downloads save it and the first video thumbnail beside MP3s.
- [2026-12-22] Fetch, copy, and manual add share `PlaylistDuplicateChecker`: when duplicates are disallowed, a stream is a duplicate if its `remoteId` matches, or if it has no `remoteId` and its URI matches. Name matching is not used because names are fragile.
- [2026-12-22] Legacy `FetchService` skipped members-only YouTube streams when `premiumSubscriber` was True (inverted). The fixed rule skips them only when `premiumSubscriber` is False; keep this in both paths.
- [2026-12-22] `alwaysDownload` in the new fetch path downloads only accepted streams. Legacy indexes `fetchedStreams[0]`, which fails on a non-empty list, so it is not a parity target.
- [2026-12-07] Forced YouTube client overrides in `YtDlpStreamDownloadProvider` reproduced unavailable-format errors for single-video audio downloads. Removing named clients and using `bestaudio[ext=m4a]/bestaudio[ext=webm]/bestaudio/best` resolved format 140 for De3DpI7YNUs, rGEcqt4SDm4, and SQIwCSveo40 in metadata-only checks.
- [2026-12-12] Browser-cookie support was tried for YouTube 403 recovery and reverted. It is not required for accountless operation, and no cookie setting or cookiefile option should remain active in the provider.
- [2026-12-12] Download routes create JSON task state and redirect to the playlist details with a task ID. The shared layout polls these tasks and shows persistent downloaded/skipped/failed result toasts.

### Filename Sanitization
- [2026-11-07] `grdUtil.sanitize(..., mode=1)` removes punctuation, periods, and underscores.
- Sanitize filename stems only; restore extensions and generated separators afterward.
- [2026-11-14] Downloads need a timestamped, sanitized title stem; retrieve metadata before setting
	`yt-dlp`'s output template and preserve the extension selected by the downloader.

### Playback After Prune
- [2026-11-14] Prune removes watched stream IDs from the playlist and soft-deletes those streams.
	A stale playback URL may still carry `watchedId` for a deleted stream; return prune to playlist
	details and handle missing toggle targets without a 500.

## Testing
- [2026-12-22] Run the suite with `python -m unittest discover -s tests -p "test*.py"`. `python -m unittest tests.test_use_case_ports` fails with ModuleNotFoundError. In PowerShell the exit code is 1 from a grdUtil `utcnow` DeprecationWarning on stderr; the `OK` line is the real result.

## Logging
- [2026-12-25] Application logging uses stdlib `logging` set up in `infrastructure/logging_setup.py` (`setupLogging`), called from `server.py` and `Main.py`. Level comes from `LOG_LEVEL` via `Settings.logLevel`. `DEBUG` is a separate boolean: it gates `BaseService`, `getIdsFromInput` and grdUtil stack traces, not the logging level.
- [2026-12-25] `printS` stays for CLI result messages in `Main.py` and `controllers/`. `printD` is removed; its calls are `logger.debug`. `grdUtil` stays as a dependency for its other utilities.
- [2026-12-25] Tests that import `server.py` must set `LOG_DIR_PATH=""` and `LOG_LEVEL=ERROR` first, or they write `<date>.log` into the repo and print to stderr.
- [2026-12-26] Logger calls pass values as `%s` arguments, not f-strings (`services/PlaylistService.py`). The file log is named by `logFileName()` (monthly `<YYYY-MM>.log`), the single source for the name.
- [2026-12-26] The watched-history log (`LOG_WATCHED`, `WATCHED_LOG_FILEPATH`) is not application logging and is currently broken (README Bugs). Do not route it through `setupLogging`.
- [2026-12-26] grdutil 1.9.2 and 1.9.3 PyPI wheels contain only `dist-info` (no `grdUtil` package). Cause: `py-modules = []` in `python-packages/pyproject.toml` disabled setuptools package discovery. Use grdutil 1.9.4 or later.

## Frontend
### Colors & Design System
- [2026-10-04] CSS variables with semantic color names: Onyx (#070D0B), Silver (#B5B5B5), Evergreen (#013D33), Jungle Teal (#02866F), Gold (#D4AF37), and Platinum (#EBEBEB).

### Form UX
- [2026-10-04] WTForms labels should not include "(optional)"; use `render_kw={'placeholder': '...'}` to provide default value hints instead.
