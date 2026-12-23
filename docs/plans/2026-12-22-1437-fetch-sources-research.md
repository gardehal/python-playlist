# Fetch sources: research and guide for the provider setup

This is a research note, not a plan. No code has been changed. It covers what each new fetch source needs in the hexagonal path, what blocks it, and what is still unverified. A plan file should be written only after the user chooses the order.

Priority order from the user: Rumble, Twitter/X, Instagram, local directory (check and verify), Facebook last. Twitch and Kick (VODs, clips) are deferred.

## Current state

- The new path (`application/use_cases/fetch_playlist_from_sources_use_case.py`) supports only YouTube and Odysee. `SUPPORTED_WEB_SOURCE_TYPES` is at line 20. Any other source is logged and skipped at line 62-63, with no cursor change.
- A source is "web" when `isWeb` is true. Non-web sources (directories) are also skipped by the new path.
- Adding a source today means: a port in `ports/`, a provider in `infrastructure/providers/`, a constructor argument on the use case, composition-root wiring in `composition_root.py`, a branch in `execute`, and tests.
- Duplicate checking (`application/use_cases/playlist_duplicate_checker.py:26-32`) matches on `remoteId` first, then URI. Any new source must therefore produce a stable `remoteId`.
- Download is generic: `infrastructure/providers/ytdlp_stream_download_provider.py` passes any URI to yt-dlp. Only YouTube gets the node.js JS-runtime options. So download of an already-known URL is probably fine for every source, but this is untested.
- Legacy (`services/FetchService.py`): `fetch` dispatches YouTube and Odysee, Rumble (lines 86-87, `fetchRumble` at 429-500), and otherwise prints "not implemented". Non-web sources go to `fetchDirectory` (line 146).
- The web UI (`server.py:407`) lets the user pick any source type and set `isWeb` freely. A Rumble or Twitter source can therefore exist in the database today, and the new path silently skips it.

## Conflicting decisions in existing docs

These must be superseded once the user approves a plan. Until then, treat them as stale.

- `docs/plans/2026-08-22-transition-to-hexagonal-architecture.md:39` and `:111` say Rumble and directory sources "were never working in legacy" and are "out of scope / unported by decision". The user has now reversed this for Rumble and directories.
- `docs/plans/2026-11-07-0637-play-upcoming-video-thumbnails.md:23` and `:60` describe Rumble's fetch as "incomplete". Still true per the code, but the scope has changed.
- `tests/test_use_case_ports.py:2034-2044` (`test_unsupported_source_types_are_skipped_without_cursor_change`) pins the current skip behaviour. It will need to change once any new type is added.
- `README.md:3` lists Rumble as supported, and `README.md:128` lists Twitter, Facebook, and Instagram as TODO.

## Cutover parity gap

At cutover, the new path becomes the default. Any Rumble, Twitter, Instagram, Facebook, or directory source that is currently fetched by legacy code will then be skipped silently, with only a warning log. Before the hard cutover, one of these must happen for each such source: it is ported, it is explicitly disabled with a message to the user, or the cutover is blocked. This is the most important finding in this document.

## yt-dlp capability (pinned `yt_dlp==2026.7.4`, installed 2026.07.04)

Checked against the installed yt-dlp extractor list and a live probe with `extract_flat`, `playlistend=3`.

| Source | Single URL download | Channel / profile listing | Live result | Notes |
|---|---|---|---|---|
| Rumble | Yes (`RumbleIE`, `RumbleEmbedIE`) | Extractor exists (`RumbleChannelIE`) | `https://rumble.com/c/Rumble` returned HTTP 403, and yt-dlp marked Rumble as "broken" | 403 is not the user agent; see the Rumble 403 findings below |
| Twitter/X | Tweets, spaces, broadcasts | No user timeline extractor | `x.com/NASA` reported unsupported | Listing needs a different source (API or scrape) |
| Instagram | Yes (posts and reels) | `InstagramUserIE`, `InstagramTagIE` exist | `instagram.com/instagram/` failed with "Unable to extract data" | Likely needs cookies or login. Unverified. |
| Facebook | Yes (single video and reel) | No page or video-list extractor | `facebook.com/.../videos/` unsupported | Listing needs a different source |
| Local directory | Not applicable | Not applicable | Not applicable | Handled by the filesystem, not yt-dlp |
| Twitch | Yes (VOD, clip) | `TwitchVideosIE` (channel VODs), `TwitchClipsIE` | Not probed | Deferred |
| Kick | Yes (VOD, clip) | `KickVODIE`, `KickClipIE`, no channel listing | Not probed | Deferred |

### Rumble 403 findings (2026-12-22)

Read-only checks, no login, no cookies, no code or dependency changes.

- Plain curl to `https://rumble.com/c/Rumble` returns HTTP 200, with or without a browser user agent.
- yt-dlp (2026.07.04) and Python `urllib` return HTTP 403, even when yt-dlp's own Chrome user agent is sent. So the block is on the HTTP client (TLS/HTTP fingerprint), not the user agent.
- `curl_cffi` 0.17.1 (already installed) with `impersonate="chrome"` returns HTTP 200 and about 400 KB of HTML. This needs no account and no cookies.
- yt-dlp reports its impersonate targets as "unavailable" in this environment, even with `curl_cffi` installed. Not diagnosed.
- yt-dlp is over 90 days old. Upgrading may fix impersonation. Not tested.
- Legacy selectors are partly stale: `video-listing-entry` occurs 0 times in the server HTML, while `video-item` occurs 20 times. Video link hrefs did not match the pattern tried (`/v...-....html`), so the link format is still unknown.
- Adding `curl_cffi` is a dependency change and needs approval. Status: deferred, no path chosen.

Conclusion: yt-dlp covers single-URL download for all of these. For listing, only Rumble (blocked at the moment) and Instagram (login-dependent) have an extractor at all. Twitter/X and Facebook need a different listing approach, or the user has to accept single-URL-only sources.

## Per-source notes

### 1. Rumble (first priority)

- Legacy: `fetchRumble` (`services/FetchService.py:429-500`) scrapes HTML with mechanize and BeautifulSoup, using `.video-listing-entry`, `.video-item--a`, `.video-item--title`, `.video-item--duration`. It uses bare `except` blocks. The `remoteId` is a relative href, which is stable enough.
- The yt-dlp route (`RumbleChannelIE`) is the natural port, because it matches the existing `YoutubeProvider.fetch_channel` pattern (`infrastructure/providers/youtube_provider.py:82-115`, `extract_flat`, `playlistend`). Blocked by the 403 for now.
- Unverified: whether `rumble.com` serves `.video-listing-entry` in its initial HTML. A `web_fetch` returned a JavaScript-rendered page, so the legacy scrape may already be broken.
- Needed in the new setup: a `RumbleChannelFeedProvider` port and adapter (`ports/`, `infrastructure/providers/`), `RUMBLE` added to `SUPPORTED_WEB_SOURCE_TYPES`, a dispatch branch, and an update to the skip test.
- Blocker: the 403. Deferred. The likely fix is browser TLS impersonation (`curl_cffi`, or a yt-dlp upgrade), not cookies or login. The app is accountless, so cookie or login fixes are out of scope. See the Rumble 403 findings above.

### 2. Twitter/X

- Legacy: none (prints "not implemented").
- Single URL download works through yt-dlp. Listing does not.
- Needed: a listing provider backed by a source yt-dlp doesn't offer. Options are the official API (paid, with rate limits), a third-party frontend, or user-supplied URLs only. Unverified: current API access terms.
- Dedup: the tweet ID is a stable `remoteId`.
- Recommendation: start with single-URL support (the user adds each tweet or space as a source), and defer listing until the access method is chosen.

### 3. Instagram

- Legacy: none.
- Listing via `InstagramUserIE` exists but failed in the probe. It likely needs cookies. Cookie handling does not exist anywhere in the new path. The only cookie-related code is the Google/YouTube warning at `services/FetchService.py:279`.
- Needed: a decision on where cookies come from (a config key, a cookies file path). The `.env` pattern would be the natural place, but no existing key covers it. Unverified.
- Dedup: the shortcode is a stable `remoteId`.
- Blocker: cookies or login. Not ready for a plan yet.

### 4. Local directory (check and verify)

- Legacy: `fetchDirectory` (`services/FetchService.py:146`) walks `Path(uri).rglob("*")`. It sets `remoteId=None` (line 157, marked TODO), does no take-new filtering, and stores an absolute path as `uri` (line 150).
- In the new path, directories are skipped because `isWeb` is false (`fetch_playlist_from_sources_use_case.py:62`).
- Needed:
  - A non-web branch in the use case that does not call a feed provider, with a directory scanner port.
  - A stable `remoteId`: the path relative to the source root, not the absolute path, so moving the root does not duplicate entries.
  - A "check and verify" step: confirm each file still exists, and handle files that were removed. This is a new behaviour and needs a decision.
  - A decision on whether to filter to media extensions. Legacy did not.
- Unverified: whether the legacy directory fetch was used in practice.

### 5. Facebook (last)

- Legacy: none.
- Single URL download works through yt-dlp. No page or video listing extractor.
- Listing would need a non-yt-dlp source. Facebook likely restricts scraping (unverified). Recommendation: single-URL only, or defer.

### Deferred: Twitch and Kick

- Both have yt-dlp channel listing for VODs (Twitch `TwitchVideosIE`). Kick has no listing. Not investigated further, per the user's request.

## Suggested order and dependencies

1. Decide the Rumble approach (yt-dlp fix or legacy scrape). This is the first blocker.
2. Decide the cutover policy for unported types: port, disable with a visible message, or block cutover. This is needed before cutover regardless of which sources come next.
3. Local directory: the new branch and stable relative ID. No external dependency.
4. Twitter/X and Instagram: depend on access decisions (API, cookies). Ask the user before planning.
5. Facebook: last, and probably single-URL only.

The provider pattern is the same for each: port, adapter, constructor argument, composition-root wiring, dispatch branch, test. Each source should be its own slice.

## Open questions for the user

- Rumble: fix the yt-dlp 403 (for example, with a browser user agent or cookies), or use the legacy HTML scrape?
- Are cookie-based sources (Instagram) acceptable? If so, where should the cookies file path be configured?
- Twitter/X and Facebook: single-URL sources only, or do you need listing (and so an API or third-party access)?
- Cutover: for unported types, should the new path fail loudly, skip with a visible UI warning, or block cutover?
- Should the hexagonal plan's "unported by decision" lines (`:39`, `:111`) be superseded now, or in the Rumble plan?

## Unverified items

- Rumble 403: the TLS-fingerprint cause is found, but the yt-dlp impersonation fix is not tested (see Rumble 403 findings).
- Whether `.video-listing-entry` is in Rumble's server HTML.
- Instagram: whether listing works with cookies.
- Twitter/X API access, cost, and terms.
- Whether the legacy directory fetch is used in practice.
- Download of Rumble, Twitter, Instagram, and Facebook URLs through the generic yt-dlp download provider.
