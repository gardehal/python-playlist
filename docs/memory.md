# Memory - durable findings

This file is reserved for conventions, gotchas, and non-obvious facts.
It should not be used as a log of every session or minor change. Entries should be short and prefixed with the date added/edited.

## Naming Conventions

### Domain Entities
- Avoid ambiguous names like `Stream`. Use specific entity names such as `StreamSource` or `QueueStream` to maintain clarity across the codebase. (2026-10-07)


## Backend
### Routing
- [2026-12-06] Fetch starts request a fresh Flask-WTF CSRF token because the token rendered with a long-lived playlist page can expire; CSRF failures may return HTML rather than JSON.

### Source Metadata
- [2026-11-07] Odysee RSS exposes per-video thumbnails via `itunes:image[href]`; store the URL at fetch time.
- [2026-11-07] CLI `-add` omits `isWeb` and `remoteId`; infer both from YouTube URIs so manual
	QueueStreams receive thumbnail URLs too.
- [2026-11-14] When a web QueueStream name is blank, `CreateQueueStreamUseCase` obtains it via
	`ExternalStreamProvider.fetch_metadata`; missing/failed titles must not be persisted as empty names.
- [2026-11-14] YouTube playlist imports retain the playlist thumbnail on `Playlist.thumbnailUrl`; audio downloads save it and the first video thumbnail beside MP3s.
- [2026-12-06] Legacy playlist fetching filters existing stream names and URIs when duplicates are disallowed; `AddStreamToPlaylistUseCase` only rejects duplicate IDs. Preserve or explicitly resolve this before fetch cutover.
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

## Frontend
### Colors & Design System
- [2026-10-04] CSS variables with semantic color names: Onyx (#070D0B), Silver (#B5B5B5), Evergreen (#013D33), Jungle Teal (#02866F), Gold (#D4AF37), and Platinum (#EBEBEB).

### Form UX
- [2026-10-04] WTForms labels should not include "(optional)"; use `render_kw={'placeholder': '...'}` to provide default value hints instead.
