# Transition to Hexagonal Architecture

## Problem

Business logic, Flask routes, CLI controllers, and data access began in a tightly coupled layered structure. This plan tracks only the Hexagonal Ports-and-Adapters transition: separating Domain, Application, Infrastructure, and driving-adapter responsibilities so business logic can be tested independently and infrastructure can change with less coupling.

## Decisions

- D1: Use a small-to-large strategy, tackling one entity at a time.
- D2: Keep Domain objects simple; the goal is restructuring, not deep object-logic refactoring.
- D3: Define Ports before implementing adapters.
- D4: Use one file per Port to follow SRP and keep dependencies clean.
- D5: Do not add stub implementations during the Port-definition phase.
- D6: Wrap the existing JSON repository behavior inside Infrastructure adapters.
- D7: Refactor entities in this order: `StreamSource`, `QueueStream`, then `Playlist`.
- D8: The user switched the refactored entrypoints into `server.py` and `Main.py` and retained the old versions. Complete the remaining parity and verification work after the swap.
- D9: Develop the replacement fetch path alongside the legacy adapter without changing active wiring; perform a hard cutover only after parity is established and explicitly requested.

## Approach

1. **Domain and Ports:** Keep `Playlist`, `QueueStream`, and `StreamSource` free of Flask/database-specific logic. Define repository/provider ABCs in individual files and map infrastructure errors to Domain exceptions.
2. **Application:** Refactor services into use cases that depend on Ports; test use-case logic with Port mocks/stubs.
3. **Infrastructure:** Implement repository adapters around existing `BaseService` logic and isolate external integrations behind provider adapters.
4. **Presentation:** Refactor Flask routes and CLI controllers as driving adapters that handle input/output and invoke Application use cases.
5. **Application wiring:** Add a Composition Root to inject adapters into use cases.

## Todos

- [x] Add Port-stub unit tests for QueueStream and StreamSource lifecycle use cases.
- [x] Add Port-stub tests for all current use cases, including Playlist lifecycle/read paths, missing records, add-stream rules, watched toggling, and provider-backed import.
- [x] Implement YouTube playlist extraction behind `ExternalStreamProvider` and persist fetched entries in `CreatePlaylistFromYoutubeUseCase`.
- [x] Add provider-backed playlist import tests for empty entries and provider errors.
- [x] Verify and document how repository `save()` assigns IDs; playlist import reads each saved `QueueStream.id` to link it to the playlist.
- [x] Replace abstract repository construction and fix use-case constructor arities in `server.py`'s module-level wiring (then `server_refactor.py`).
- [x] Migrate `server.py` routes (then `server_refactor.py`) to application use cases and Ports; no direct repository or legacy-service references remain in the routes.
- [x] Resolve the `CreateStreamSourceUseCase` validation contract using the form's name/URI length limits, optional URI behavior, and supported source type IDs.
- [x] Stage a YouTube channel-feed port and yt-dlp extractor without changing active fetch wiring.
- [x] Characterize legacy fetch ordering, `takeNewOnly`, disabled/missing sources, per-source failures, source cursor updates, duplicate name/URI filtering, and the `alwaysDownload` path with isolated fakes.
- [x] Implement playlist-level fetch orchestration and persistence behind the existing fetch contract; cover the characterized ordering, duplicate policy, source state, failures and supported source types before a hard cutover. Added `FetchPlaylistFromSourcesUseCase` as `composition_root.fetch_playlist_from_sources` for YouTube web sources only; Odysee is now ported (see Validation); Rumble and directory sources were never working in legacy and are out of scope for now; the legacy default remains.
- [x] Replace the transitional fetch service adapter only after parity validation and an explicit cutover decision. Flipped on 2026-12-23 at the user's explicit "when": `composition_root.py` now wires `fetch_playlist` to `FetchPlaylistFromSourcesAdapter`, and `CompositionRootTests` asserts it. Rollback is reverting the `fetch_playlist` wiring in `composition_root.py` to `self.playlist_fetch_provider`, which stays injected.
- [x] Replace the transitional download service adapter with `YtDlpStreamDownloadProvider` and preserve playlist output directories plus audio/video format selection.
- [ ] Deferred (2026-12-23, user): CLI command parity in `Main.py` (search, restore, playlist purge/reset/export, playback, stream/source deletion, data-refactor). The CLI is secondary and is sunsetting; only play and list-items are kept. Other commands stay unsupported.
- [ ] Deferred (2026-12-23, user): remaining CLI options (fetch date ranges, custom download options, prune flags, background-content sources), delete-confirmation parity, and parser-level tests against the old entrypoint. Follows the CLI decision above.
- [x] Verify active QueueStream create/edit and playlist linking route through use cases; route regression tests cover these paths.
- [x] Verify StreamSource type choices and numeric-string type normalization in the active create path.
- [x] Restore StreamSource `backgroundContent` and `alwaysDownload` persistence through active create/edit use cases and routes.
- [x] Normalize and validate StreamSource type IDs on edit before mutating the entity.
- [x] Manually smoke-test the swapped web app: user reports common Playlist, QueueStream, and StreamSource create/edit/delete actions, playlist import/download, and repeated pulls/fetches work.
- [ ] Deferred (2026-12-23, user): end-to-end CLI/web workflow tests against temporary JSON storage. Moved to its own plan (README Needs Plans > Testing).
- [ ] Deferred (2026-12-23, user): fetch/source and download edge cases not yet exercised by hand (duplicates, Rumble/directory skip, broken source). Code-level parity is covered by tests. Live YouTube (`/user/` and `/channel/` URLs) and Odysee fetches were confirmed manually on 2026-12-23.
- [x] Finish the active Flask route matrix for missing records, validation, async failures, and templates. `WebMissingRecordRouteTests` covers missing records across playlists, queue streams, stream sources, toggle, play, prune, download, task status, addToPlaylist, purge and soft-deleted pages. `/streamSources/<id>` with a missing record now flashes "was not found" and returns the index (200), matching `playlistsDetails`.
- [x] Deferred (2026-12-23, user), done (2026-12-26, user confirmed): case-sensitive launch check and rollback rehearsal. The rollback path is documented in `composition_root.py` and in the Results below.
- [x] Switch the refactored entrypoints into `server.py` and `Main.py`; the user retained the old versions.
- [x] Run the available test suite and compile the active server plus changed tests; the latest recorded run passed 112 tests.
- [x] Deferred (2026-12-23, user), done (2026-12-26, user confirmed): post-swap CLI verification against temporary storage and launch/rollback readiness. Follows the CLI and rollback items above.
- [x] Implement `CompositionRoot` and use it to wire repositories, `YoutubeProvider`, and use cases in `server.py` (then `server_refactor.py`).

## Legacy Todos

Original file checklist retained as an historical snapshot; current status is tracked above and in Results.

- `model/` (Refactor entities to be pure Domain objects)
- `services/` (Convert into Application Use Case layer)
- `server.py` & `controllers/` (Convert into Driving Adapters for Web)
- `controllers/` (Convert existing CLI controllers into Driving Adapters for CLI)
- New `ports/` directory (Define individual Abstract Base Classes per Port file)
- New `infrastructure/repositories/` directory (Implement concrete data access adapters)
- New `infrastructure/providers/` directory (Implement concrete external service adapters)

## Notes / considerations

- The completed Ports, repository adapters, Domain exceptions, and use cases are recorded under Results.
- Broader README refactoring todos remain separate tasks and are not tracked in this Hexagonal plan.
- JSON files remain the data store behind repository adapters.
- `GetPlaylistDetailsUseCase` previously called `get_by_playlist_id`, which the declared Ports and adapters do not provide. It now resolves the IDs held by `Playlist` using `get_by_id`, preserving playlist order and skipping missing related records.
- `GetAllPlaylistsUseCase` previously called `getAllSorted()`, which is not part of `PlaylistRepository`; it now sorts `get_all()` results using the legacy favorite/sortOrder/name rule.
- `GetAllStreamSourcesUseCase` previously imported its repository type through the Infrastructure adapter module; it now imports the Port directly.
- Repository adapter integration tests verified that `BaseService.add()` assigns IDs, repeat `save()` updates existing records, and `delete()` soft-deletes them. The Ports document the ID assignment contract.
- `ports/playlist_repository.py` previously imported `model.playlist`; the actual module is `model.Playlist`. This prevented importing use cases on the current environment and is now corrected.
- `server.py` (then `server_refactor.py`) previously wired abstract Port types as repositories and passed mismatched constructor arguments; module-level repository/use-case construction is now corrected.
- The refactored routes are now active in `server.py` and use CompositionRoot use cases; fetch temporarily uses a lazy Infrastructure adapter around the existing service.
- The staged `YoutubeChannelFeedProvider` port and `YoutubeProvider.fetch_channel()` only extract YouTube channel entries; they do not persist or link streams and are not used by the active fetch path. The default `CompositionRoot` remains on `LegacyFetchServiceAdapter`.
- Duplicate checks are now shared: `PlaylistDuplicateChecker` matches on content ID (`remoteId`) when present and on URI otherwise, when duplicates are disallowed, and is used by fetch, copy and manual add. Name matching was removed as too fragile. Fetch registers each accepted stream, so duplicates inside one batch are dropped, and only accepted streams are downloaded for `alwaysDownload`. Still to verify: source cursor/timestamps, multi-source behavior, Odysee and other existing source paths, and `alwaysDownload` before cutover.
- Legacy `FetchService.fetch()` has an `alwaysDownload` defect: it loops over `fetchedStreams[0]` rather than `fetchedStreams`, raising `TypeError` for a normal `QueueStream`. The replacement should fix this, not preserve it.
- The refactored CLI is now active in `Main.py`. It handles commands with existing use cases and explicitly reports unmigrated legacy-only commands; CLI parity is still incomplete.
- Existing route tests cover selected flows with stubs; passing tests or compiling does not establish web or CLI feature parity. The swap occurred before all verification gates were complete.
- Active StreamSource create/update routes pass `backgroundContent` and `alwaysDownload` through the use cases. Both create and update normalize/validate type IDs before persistence; update rejects invalid IDs without partially mutating the entity.
- `Main.py` currently reports search, restore, playlist purge/reset/export, playback, and stream/source deletion as unmigrated. It explicitly rejects fetch date ranges, custom download options, prune flags, and background-content sources. Playlist ID/index resolution and prune/purge confirmations are implemented for supported paths; playlist delete does not prompt for confirmation.
- The audio-only plan's decision to drop custom naming/output-directory options applies to that workflow; whether the legacy video CLI should regain those options remains undecided.
- The local-filesystem provider adapter is deferred at the user's request because the original implementation did not work; it is excluded from active Todos.
- `CreateStreamSourceUseCase` trims and requires a name, enforces the form's 200-character name/URI limits, permits an empty optional URI, normalizes numeric-string type IDs, and accepts only type ID `0` or declared `StreamSourceType` values.
- `CreatePlaylistFromYoutubeUseCase` relies on `QueueStreamRepository.save()` assigning an ID to the entity; this behavior is now verified against the real JSON adapter.
- Empty provider results create an empty playlist; provider errors propagate before any playlist or stream persistence.

- Cutover closed on 2026-12-23 at the user's direction. Deferred, not blocking: CLI parity and the CLI decision (play and list-items only), end-to-end tests (own plan), edge-case manual checks, case-sensitive launch, rollback rehearsal, deletion of the old entrypoints, and the commit (done separately).
- Legacy `FetchService` still has the `/user/` URL skip and the members-only inversion. Both are reachable only through the rollback path; the members-only bug is tracked in the README with no plan.
## Validation

- Previously verified: `StreamSource` and `QueueStream` lifecycle use cases work.
- Previously verified: Domain exceptions are raised and handled in use cases.
- Before the swap, the focused suite passed 63 tests, the refactored entrypoints compiled, and the refactored CLI help command exited successfully.
- Initial post-swap snapshot: `python -m unittest discover -s tests -p "test*.py" -q` passed 74 tests, including QueueStream title lookup, timestamped/sanitized download filenames, stale playback IDs after prune, and route tests against the active entrypoints. Later runs supersede this count.
- `python -m compileall -q server.py` passed after the prune/playback fix; `git diff --check` passed.
- User reports that common web CRUD, playlist import/download, and repeated pulls/fetches work manually. Fetch still delegates through the transitional legacy-service adapter; automated provider failure/edge cases and full CLI/web parity remain unverified.
- Code-level fetch parity review against `services/FetchService.py`: matches on the YouTube `playlistend`/shorts filter and members-only rule, Odysee known-ID-before-batch order, `lastFetchedIds` trim, `lastSuccessfulFetched`/`lastFetched` updates, per-source failure handling, and web route `take_new_only=True`. Intentional differences: `alwaysDownload` downloads only accepted streams (legacy indexes `fetchedStreams[0]`, which fails on a non-empty list); a missing playlist raises `PlaylistNotFoundError` instead of returning 0; the use-case default `take_new_only` is True while legacy defaults to False (the web route passes it explicitly). Added seven parity tests; the suite passes 134 tests. Added `WebMissingRecordRouteTests` (8 cases for missing records, blank-name create, and delete confirmation); the suite passes 142 tests.
- On 2026-12-03, the full suite passed 97 tests and the active server plus changed test modules compiled. User-confirmed GUI coverage includes playlist-scoped create destinations, create/edit post/redirect/get, delete/cancel flows, flash messages, dynamic fetch rows, and watched toggles. This does not complete the CLI, full-route, temporary-storage, or rollback checks above.
- On 2026-12-06, the full suite passed 99 tests after the fetch CSRF-token fix; compilation and `git diff --check` passed. The Hexagonal remaining items were rechecked against the active code and existing tests; no new tests were run for this plan review.
- The staged YouTube feed port/extractor passed fake-yt-dlp tests for metadata, ordering, invalid entries, batch validation and extraction errors; a composition test confirms the legacy fetch adapter remains the default. The full suite passed 108 tests; no live fetch or cutover was performed.
- Step 1 characterization tests cover legacy fetch orchestration, YouTube `takeNewOnly` ordering, duplicate name/URI filtering, source cursor updates and per-source failure continuation, and reveal the `alwaysDownload` defect. The full suite passed 110 tests; active wiring remains on the legacy adapter.
- Fetch orchestration: `FetchPlaylistFromSourcesUseCase` covers source ordering, `takeNewOnly`, disabled/missing/failing sources, cursor updates, duplicate policy, premium filtering and `alwaysDownload` over all fetched streams. Five focused tests added; the full suite passed 117 tests. Legacy `fetch_playlist` wiring is unchanged. Open: the legacy `lastFetchedIds` trim quirk is preserved and not yet decided.
- Step 2 now persists StreamSource `backgroundContent` and `alwaysDownload` on create/edit and normalizes type IDs on both paths. Tests cover route propagation, invalid-ID atomicity and real JSON save/reload. The full suite passed 112 tests; fetch wiring is unchanged.
- Odysee port: `FetchPlaylistFromSourcesUseCase` now handles Odysee web sources through `OdyseeChannelFeedProvider` (`OdyseeRssFeedProvider` reads `https://odysee.com/$/rss/@channel`). It mirrors legacy `fetchOdysee`: known-ID stop, then `index > batch_size` stop, so up to `batch_size + 1` items are kept (off-by-one carried over, undecided). Failed or empty feeds leave `lastSuccessfulFetched` unchanged. Tests cover ordering, known-ID stop, batch bound, failure/empty feeds and skipped entries; the full suite passed 122 tests. Live Odysee feed not yet checked. Rumble and directory sources remain unported by decision.
- Members-only fix (new path): members-only entries are now skipped when `premiumSubscriber` is **False**. Legacy `FetchService.py:217` still skips them when the flag is True, so the cutover changes this behavior. Tests cover both cases; the full suite passed 123 tests.
- Flask route matrix: `WebMissingRecordRouteTests` grew from 8 to 29 cases. The full suite passed 164 tests. `streamSourcesDetails` now handles a missing record (flash, then index), which also covers the `streamSourcesDelete` fallback. Purge failure redirects to `/index` because `url_for("index")` resolves there; the test asserts that.
- Cutover close-out (2026-12-23): the full suite passed 166 tests (`python -m unittest discover -s tests -p "test*.py" -q`, `OK`). Manual checks by the user: YouTube fetch, including members-only content, from a `/user/` URL after the fix that re-fetches the `/videos` tab, plus `/channel/` URLs; Odysee fetch; watched and prune; refetch does not re-add pruned videos. Not checked: duplicates, Rumble/directory skip, broken source (deferred above).

## Results

- Kept `Playlist`, `QueueStream`, and `StreamSource` free of Flask and `BaseService` imports.
- Defined repository Ports for `Playlist`, `StreamSource`, and `QueueStream`.
- Created the Domain Exception hierarchy.
- Implemented `BaseService` repository adapters for `Playlist`, `StreamSource`, and `QueueStream`.
- Implemented `StreamSource` lifecycle use cases (`Create`, `Update`, `Delete`).
- Added `StreamSourceError` validation to `CreateStreamSourceUseCase` and tests for blank/oversized names, optional URI, URI length, and source type normalization/rejection.
- Implemented `QueueStream` lifecycle use cases (`Create`, `Update`, `Delete`).
- Implemented `ToggleQueueStreamWatchedUseCase`.
- Implemented the five read-use-case tests; fixed `GetAllPlaylistsUseCase` to use/sort the declared `get_all` Port method and corrected `GetAllStreamSourcesUseCase` to depend on its Port.
- Repaired all three BaseService repository adapters to use supported public methods, upsert existing entities, and apply soft-delete filtering.
- Added temporary-storage integration tests for repository ID assignment, create/read/update/list, and soft delete behavior.
- Implemented YouTube flat-playlist extraction in `YoutubeProvider.fetch_playlist` and verified `CreatePlaylistFromYoutubeUseCase` links IDs that reload through the real JSON adapters.
- Tested empty YouTube playlist results and provider failures; failures do not persist partial playlist data.
- Added `composition_root.py` to centralize repository, provider, and use-case construction; `server.py` now consumes it.
- Corrected `server.py` (then `server_refactor.py`) to construct concrete repository adapters and match use-case constructor signatures.
- Wired QueueStream web edit to `UpdateQueueStreamUseCase` for source metadata, watched/background flags, playtime, and remote ID; added a route regression test alongside create coverage.
- Imported `StreamSourceType` explicitly in `server.py` (then `server_refactor.py`) and added a Flask test for loading the StreamSource create form; both StreamSource handlers depend on those enum choices.
- Migrated the home route to the injected playlist repository and initialized `Settings` in `server.py` (then `server_refactor.py`).
- Added playlist lookup and StreamSource-to-playlist link use cases; removed direct repository access from `server.py` (then `server_refactor.py`) routes.
- Added `CopyQueueStreamToPlaylistsUseCase` to preserve the legacy per-playlist QueueStream clone behavior and URI/name duplicate filtering; wired the copy endpoint through CompositionRoot.
- Extended repository Ports with deleted-record listing and permanent removal; migrated prune, purge, and soft-deleted listing to application use cases.
- Added a pure playback URL use case and migrated `/play` away from `PlaybackService`.
- Added fetch/download Ports, use cases, and lazy Infrastructure adapters; migrated the corresponding async routes off direct legacy service globals.
- Replaced the legacy download adapter with `YtDlpStreamDownloadProvider`, which selects audio/video formats and saves under a sanitized playlist directory; verified its yt-dlp options and output path with a fake client.
- Added `Main_refactor.py`, which parses the existing CLI commands and dispatches supported operations through an injected `CompositionRoot`; unmigrated commands are reported rather than delegated to legacy controllers.
- The user switched the refactored web and CLI entrypoints into `server.py` and `Main.py`, retaining the old versions; post-swap testing remains in progress.
- Restored blank QueueStream name lookup through the metadata provider and datetime-prefixed, sanitized download filenames; added focused regression tests and updated test imports for the active entrypoints.
- Changed prune to return to playlist details and made playback tolerate stale `watchedId`/`unwatchId` values for soft-deleted streams; added route regressions for prune and playback.
- Added `tests/test_use_case_ports.py` with Port-stub tests across QueueStream, StreamSource, Playlist, and YouTube playlist import use cases.
- Added `PlaylistDuplicateChecker` and used it in fetch, copy and manual add. Within-batch duplicates are dropped before save and download, and manual add rejects a duplicate when duplicates are disallowed. Matching is by content ID, or by URI when there is no content ID; name matching was removed. Premium decision: members-only streams are skipped only when `premiumSubscriber` is False, in both the new path and legacy `FetchService.py`. The Odysee `batch_size + 1` behavior is kept. The suite passed 127 tests.
- Cutover close-out (step 7, 2026-12-23): the plan's open Todos are marked Deferred with reasons. The YouTube `/user/` fix adds a re-fetch of the `/videos` tab when a URL lists only tabs, plus a warning when a source returns no videos. The suite passed 166 tests. Trace: cutover to the new fetch path with the legacy adapter as rollback; the CLI is secondary and deferred; the remaining items are testing, launch and rollback checks, and the commit.
