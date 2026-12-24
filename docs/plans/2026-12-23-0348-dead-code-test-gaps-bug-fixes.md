# Remove dead code, close test gaps, fix review bugs

## Problem

The hexagonal cutover is live and manually verified (166 tests passing). Earlier review notes list items that are still in the repo:

- Dead code: `templates/fetch.html` (unused), `reloadPage()` in `server.py:94`, `data-current-playlist-id` in `templates/play.html:12`, a duplicate modal include in `templates/playlists/details.html:4` (already included by `templates/layout.html:50`), debug prints in `services/DownloadService.py:122-123`.
- Bugs: `eval` on env vars in `Settings.py:30-35` and on a request arg in `server.py:496`; `publishedAt` annotated `int` but holds a `datetime` (`model/QueueStream.py:19,31`); `timestampToSeconds` (`services/FetchService.py:601`) docstring says it returns None, but code raises on `""`.
- Maintenance: bare `except:` at `services/FetchService.py:273,296,371,455`, `services/LegacyService.py:127,154,165,175`, `services/SharedService.py:57`, `services/PlaybackService.py:97`, `controllers/PlaylistCliController.py:253,372`. Unescaped `\s` SyntaxWarnings at `services/LegacyService.py:28-30`. Hardcoded `app.secret_key = "foo"` at `server.py:21`.
- Test gaps: `PlaylistService.moveStream` (`services/PlaylistService.py:168`), `SharedService` prune and purge (`services/SharedService.py:63-209`), `PlaybackService.getYouTubeId` and `mapUrlToEmbeddedUrl` (`services/PlaybackService.py:389,411`), `PlaylistService` delete and restore.

The legacy CLI (`controllers/`), `Main-old.py`, `Main_old2.py`, and `server_old.py` are still present. The rollback path (`composition_root.py` → `LegacyFetchServiceAdapter` → `services/FetchService.py`) depends on `FetchService`, so it stays.

## Scope

### Success criteria

- AC1: No dead template, route helper, or DOM hook remains that nothing references.
- AC2: No `eval` remains on environment or request input.
- AC3: No bare `except:`, SyntaxWarning, or debug print remains in the files listed above.
- AC4: `timestampToSeconds` behaves as its docstring says.
- AC5: Tests cover `moveStream`, prune/purge, `getYouTubeId`, `mapUrlToEmbeddedUrl`, `PlaylistService` delete/restore, and `timestampToSeconds`.
- AC6: The test suite passes, with no new warnings compared with the baseline.
- AC7: The `publishedAt` annotation matches the `datetime` it stores.
- AC8: Each `PlaylistDetailed` and `Playlist` instance gets its own lists, so a prune does not carry state from an earlier call.

### Non-goals

- NG1: No new end-to-end tests (separate plan, README TODO). Narrow Flask test-client route tests are allowed (Re-plan 1).
- NG2: No fix to the legacy `FetchService` `/user/` URL bug or the members-only logic. The production path is already fixed.
- NG3: No change to the "Not Implemented" placeholder buttons (user to decide).
- NG4: No uniform-UI work.
- NG5: No change to `moveStream` index semantics (the TODO at `services/PlaylistService.py:189`). Tests lock in current behaviour only.
- NG6: No commit, push, or PR steps.

## Decisions

- D1: Delete dead code outright; no deprecation shim. Rollback is served by git history and the legacy adapter, not by kept dead code.
- D2: Replace `eval` on env and request values with an inline comparison to the literals `"True"` and `"False"`, with no new helper. Any other value is treated as false. Confirmed with user.
- D3: `timestampToSeconds` returns None for empty, missing, or more than three parts, matching its docstring. Chosen by user over fixing the docstring or catching at the call site. Simplest alternative (A3, catch at the Rumble call site) rejected because the docstring would stay wrong.
- D4: `tests/debug_youtube_download.py` is kept as a manual debug probe. It gets a comment saying so and a `docs/memory.md` entry. Confirmed with user.
- D5: Deferred. `app.secret_key` stays as is. Moving it to a config key needs approval under rule 2.
- D6: CLI sunsetting is out of scope for this plan. It is tracked in `docs/memory.md`.
- D7: New file `tests/test_legacy_services.py` holds the `PlaylistService`, `SharedService` and `PlaybackService` tests, because no existing test file covers them. The simplest alternative, appending to `tests/test_use_case_ports.py` (about 2,400 lines, use-case focused), was rejected.

## Assumptions

- A1: The earlier review notes are the source of the items above. Confirmed with user.
- A2: The earlier review findings still hold. They were measured on 2026-12-22, so each slice re-checks its target with grep before editing.
- A3: The `uuid4()` default bug from the notes is not in this repo (`BaseEntity` is absent from the `.py` files) and is dropped.

## Approach

1. Slice 1 removes dead template and JS code, with the one test edit needed for it.
2. Slice 2 removes `eval`.
3. Slice 3 fixes excepts, the SyntaxWarnings, and debug prints.
4. Slice 4 fixes the `publishedAt` annotation and `timestampToSeconds`.
5. Slice 5 adds the characterisation tests for known gaps.
6. Slice 6 fixes the shared mutable defaults in `PlaylistDetailed` and `Playlist` (Re-plan 3).
7. Slice 7 is the final validation sweep.

## Todos

### Slice 1: Remove dead UI code
- [x] Delete `templates/fetch.html` (AC1).
- [x] Delete `reloadPage()` in `server.py` after confirming no callers in `templates/` (AC1).
- [x] Remove `data-current-playlist-id` from `templates/play.html:12` (AC1).
- [x] Remove the duplicate modal include in `templates/playlists/details.html:4` (AC1).

### Slice 2: Remove eval
- [x] Replace the five `eval` calls in `Settings.py:30-35` with inline string comparison (D2) (AC2).
- [x] Replace `eval(request.args.get("back", "False"))` in `server.py:496` (D2) (AC2).
- [x] Add a test in `tests/` that asserts the `back` query value is parsed correctly (AC2).

### Slice 3: Maintenance
- [x] Replace bare `except:` with `except Exception:` at the lines listed in Problem, in the files named there (AC3).
- [x] Make the regex literals in `services/LegacyService.py:28-30` raw strings (AC3).
- [x] Remove debug prints at `services/DownloadService.py:122-123` (AC3).
- [x] Keep `tests/debug_youtube_download.py`; add a comment that it is a manual debug probe, not a unit test (D4).

### Slice 4: Bug fixes
- [x] Change `publishedAt` annotation in `model/QueueStream.py:31` to `datetime` (AC7).
- [x] Change `timestampToSeconds` in `services/FetchService.py:601` to return None for empty, missing, or more than three parts (D3) (AC4).
- [x] Add `timestampToSeconds` tests in `tests/test_legacy_fetch_characterization.py` (AC4, AC5).

### Slice 5: Test gaps
- [x] Create `tests/test_legacy_services.py` with `moveStream` characterisation tests for `PlaylistService` (NG5) (AC5, D7).
- [x] Add prune and purge tests for `SharedService` in `tests/test_legacy_services.py` (AC5, D7).
- [x] Add `getYouTubeId` and `mapUrlToEmbeddedUrl` tests for `PlaybackService` in `tests/test_legacy_services.py` (AC5, D7).
- [x] Add `PlaylistService` delete and restore tests in `tests/test_legacy_services.py` (AC5, D7).

### Slice 6: Fix shared mutable defaults
- [x] Change `PlaylistDetailed.__init__` in `model/PlaylistDetailed.py` so `playlists`, `queueStreams` and `streamSources` default to `None` and each instance gets a new list (AC8).
- [x] Change `Playlist.__init__` in `model/Playlist.py` so `streamIds` and `streamSourceIds` default to `None` and each instance gets a new list. This also fixes the `List[str]` alias default (AC8).
- [x] Add a regression test in `tests/test_legacy_services.py` that calls `preparePrune` twice on fresh `PlaylistDetailed` objects and checks the second result is empty (AC8).

### Slice 7: Validation sweep
- [x] Run the full unit suite and compare with the 166-test baseline (AC6).
- [x] Run `python -W error -m py_compile` on the touched files to check for SyntaxWarnings (AC3, AC6).
- [x] Grep for the removed names and `eval(` to confirm they are gone (AC1, AC2).

## Notes / considerations

- Deferred: `app.secret_key` (D5), placeholder buttons (NG3), legacy `FetchService` `/user/` bug (NG2), and the members-only logic (NG2).
- CLI sunsetting (stripped to list and play) is tracked in `docs/memory.md`, not in this plan (D6).
- Re-plan rule applies: changing any item above after approval is a re-plan.
- Re-plan 2: delete the legacy files `server_old.py`, `Main_old2.py` and `Main-old.py` (user instruction, overrides the earlier "leave for later" note). No imports reference them. Confirmed with user.
- Re-plan 3: fix mutable defaults in `model/PlaylistDetailed.py` and `model/Playlist.py` (A1, user approved "a1"). Added AC8, Slice 6, and the Approach step. Cause: a shared default list is reused across calls, so `preparePrune` (which appends to `data.queueStreams`) leaks state. This made `test_prepare_prune_skips_playlists_that_play_watched_streams` fail in the full suite.
- Re-plan 1: NG1 narrowed to allow narrow Flask test-client route tests, so the `back` test (Slice 2) can be written. Chosen by user (A1). Exact `"True"` match kept with no lowercase handling (user decision on D2).

## Validation

- `python -m unittest discover -s tests -p "test*.py"`: `OK`, 179 tests. The trailing exit code 1 seen in PowerShell is the `utcnow` DeprecationWarning on stderr, not a failure.
- `python -m unittest discover -s tests -p "test_legacy_services.py"`: `OK`, 11 tests.
- `python -W error -m py_compile` on the touched code files: exit 0.
- Grep for removed names and `eval(`: no hits in code.
- Manual checks, run by the user:
  - Playlist details page loads: OK.
  - Play page loads and plays videos (tested on YouTube only): OK. Playback, skip and watched marking work.
  - `back` flag with and without: OK.
  - Settings: `True` and `"True"` enable the setting. `False` and an invalid value do not: OK.
  - Prune: no wrong behaviour seen, but the user could not confirm it. Not conclusive.
  - Fetch (YouTube and Odysee): OK.
  - Downloads: OK.

## Results

### Slice 1: Remove dead UI code
- `templates/fetch.html`: deleted (no references).
- `server.py`: `reloadPage()` removed (no callers outside `server_old.py`).
- `templates/play.html`: `data-current-playlist-id` removed.
- `templates/playlists/details.html`: duplicate modal include removed (kept in `layout.html`).
- Tests: `OK`, 166 tests.

Critique: no drift. Nothing added beyond the criteria. The `audio-download-trigger` class stays, because a test references it.

### Slice 2: Remove eval
- `Settings.py`: five `eval` calls replaced with `== "True"`.
- `server.py`: `back` arg uses `== "True"`.
- `tests/test_use_case_ports.py`: `test_play_back_flag_stops_watched_stream_from_skipping_forward` (Re-plan 1, A1). A watched stream with `back=True` renders (200), and without it the route redirects (302).
- Tests: `OK`, 167 tests. No `eval(` left in `server.py` or `Settings.py`.

Critique: drift. A missing env var used to crash (`eval(None)`). It now reads as `False`, as D2 allows. A lowercase `true` also reads as `False` (user confirmed exact match, no extra logic). The new test covers the `back` behaviour, not the parse itself, so it would not catch a return to `eval`. The grep in Slice 6 covers that. Nothing else added.

### Slice 3: Maintenance
- `services/FetchService.py`: bare excepts at the channel fetch (about line 273) and `fetchRumble` (about line 455) changed to `except Exception:`. The Odysee `parseString` and `json.loads` blocks were already `except Exception:`.
- `services/LegacyService.py`: bare excepts at lines 127, 154, 165, 175 changed to `except Exception:`. Regexes at lines 28-30 are raw strings with the same pattern.
- `services/SharedService.py:57`, `services/PlaybackService.py:97`, `controllers/PlaylistCliController.py:253,372`: changed to `except Exception:`.
- `services/DownloadService.py`: the two debug prints removed. `node_path = shutil.which("node")` kept.
- `tests/debug_youtube_download.py`: header comment marks it as a manual debug probe (D4). `docs/memory.md` already has the entry.
- Verification: `python -W error -m py_compile` on the six touched service and controller files passes. `grep` finds no bare `except:` and no debug print in `services/` or `controllers/`. Tests: `OK`, 167 tests.

Critique: drift in the plan text. The Problem list named `FetchService.py` lines 296 and 371 as bare excepts, but both were already `except Exception:`. The real bare excepts were at 273 and 455. The work is the same, so this is not a re-plan. Nothing added beyond the criteria. Not touched: `server_old.py` and `Main-old.py` still have `eval(` and `reloadPage`. They are legacy files outside the Slice 1/2 scope, so they are left for a later decision.

### Slice 4: Bug fixes
- `model/QueueStream.py:31`: `publishedAt` annotation changed from `int` to `datetime`.
- `services/FetchService.py` `timestampToSeconds`: returns None for an empty string, an empty part (`1:`, `:30`, `1::2`), or more than three parts. Return annotation is `int | None`. Valid input behaves as before. The docstring already said this, so it was not changed.
- `tests/test_legacy_fetch_characterization.py`: `test_timestamp_to_seconds_parses_valid_formats_and_returns_none_otherwise`. It checks `41`, `2:30`, `03:01:57`, and five invalid inputs. Old code raises `ValueError` on `""`, so the test fails without the change.
- Tests: fetch characterization file `OK`, 5 tests. The full suite runs in Slice 6.

Critique: no drift. The caller at `services/FetchService.py:486` (Rumble) can now store `None` in `playtimeSeconds`. `QueueStream` already defaults that field to `None`, so this is valid. Rumble still fails with a 403 before this line runs, so this path is not reached in practice yet. Nothing added beyond the criteria. The `int | None` annotation needs Python 3.10 or later, and the project runs on 3.14.

### Slice 5: Test gaps
- `tests/test_legacy_services.py` (new): 10 tests.
  - `PlaylistService`: `moveStream` (real move, same-index no-op, out-of-range rejected), `deleteStreams` (soft delete removes the ID from the playlist), `restoreStreams` (restored ID appended).
  - `PlaybackService`: `getYouTubeId` (`youtu.be`, `watch?v=`, channel URL returns None), `mapUrlToEmbeddedUrl` (YouTube embed uses `remoteId`).
  - `SharedService`: `preparePrune` (watched only; skipped when `playWatchedStreams`), `preparePurge` and `doPurge` (soft-deleted only, then removed).
- Tests: `OK`, 10 tests.

Critique: no drift. Nothing added beyond the criteria. The Todo said "prune and purge", so I covered `preparePurge` and `doPurge` too. The shared `_load_service_module` helper is used by all four classes, which avoids four copies of the stub setup. Tests load services by file path with `Settings` and the service classes stubbed, the same way `tests/test_legacy_fetch_characterization.py` does. No real storage is touched. `doPrune` itself is not directly tested. The prepare step covers the watched-only rule and the `playWatchedStreams` skip, which are the risky parts.

### Slice 6: Fix shared mutable defaults
- `model/PlaylistDetailed.py`: `playlists`, `queueStreams` and `streamSources` default to `None`, and each instance gets a fresh list.
- `model/Playlist.py`: `streamIds` and `streamSourceIds` default to `None` (the old default was the `List[str]` typing alias), and each instance gets a fresh list.
- `tests/test_legacy_services.py`: `test_prepare_prune_does_not_share_results_between_calls`. It calls `preparePrune` twice and checks the two `queueStreams` lists are separate objects. Without the fix, both calls return the same list object, so the test fails.
- Tests: `test_legacy_services.py` `OK`, 11 tests. Full suite `OK`, 179 tests (it was 1 failure before).

Critique: drift. The Todo said "the defaults", but I also changed `streamSourceIds`, which the same bug covers. It is in the same class and the Re-plan names `Playlist.streamIds`, so I'm noting it here, not treating it as a new change. Nothing added beyond AC8. Call sites: I grepped `Playlist(` and `PlaylistDetailed(` across the repo but did not read each one. The full suite passes, and every call I checked passes lists explicitly or uses the default.

### Slice 7: Validation sweep
- Full suite: `OK`, 179 tests. The Slice 6 baseline of 166 was from before Slices 2-5 added tests. The count is above it.
- `python -W error -m py_compile` on the 11 touched code files: exit 0.
- Grep for `eval(`, `reloadPage`, `data-current-playlist-id`, `fetch.html`, and `except:` across the repo, excluding `*_old*.py`: no hits in code. The only hits are in this plan's text.

Critique: nothing left to delete. The `_old` files are gone (Re-plan 2). AC1 through AC8 are covered. `app.secret_key` (D5) and the placeholder buttons (NG3) are deferred as planned.
