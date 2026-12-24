# General fetch sources upgrade

## Problem

- A source is created by hand: name, type, and `isWeb` are all user input ([server.py](/C:/Users/alex6/Documents/GitHub/python-playlists/server.py:410), [forms/StreamSourceForm.py](/C:/Users/alex6/Documents/GitHub/python-playlists/forms/StreamSourceForm.py:8)).
- A wrong `isWeb` or type is silent. The new fetch path skips any source it does not support, with only a warning ([fetch_playlist_from_sources_use_case.py](/C:/Users/alex6/Documents/GitHub/python-playlists/application/use_cases/fetch_playlist_from_sources_use_case.py:62)).
- Type detection already exists in the legacy `StreamSourceTypeUtil.strToStreamSourceType` ([enums/StreamSourceType.py](/C:/Users/alex6/Documents/GitHub/python-playlists/enums/StreamSourceType.py)), but the create path does not call it. It uses substring matching, so any URI containing `vk` matches VK.
- Local directories use the `DICTIONARY` type, and the legacy directory fetch sets `remoteId=None` ([services/FetchService.py](/C:/Users/alex6/Documents/GitHub/python-playlists/services/FetchService.py:157)).
- Provider research is in [fetch-sources research](../research/2026-12-22-1437-fetch-sources-research.md). It is input for this plan, not a plan.

## Scope

### Success criteria

- AC1: A source created from a URI with an `http` or `https` scheme is stored as web. A URI that is an existing local directory is stored as non-web.
- AC2: The type is detected from the URI, by parsed host, not substring. An explicit type from the form still wins when given.
- AC3: A blank name gets a default. A web source uses the title or channel name from its contents. A local source uses the directory name.
- AC4: A URI that is neither a web URL nor an existing directory is rejected with a `StreamSourceError`.
- AC5: Existing stored sources are read and fetched as before, with no migration.

### Non-goals

- NG1: No new fetch provider in the first slices. Rumble, Twitter/X, Instagram and Facebook each need their own slice and decision.
- NG2: No cookies, logins, or accounts (the app is accountless).
- NG3: No change to the members-only check or the legacy `FetchService` rollback path.
- NG4: No web UI layout changes (uniform UI stays a separate TODO).

## Decisions

- D1: One detector in the application layer, using `urllib.parse` host matching. It replaces substring matching for create. Simplest alternative: keep `strToStreamSourceType`, rejected because `vk` and `rumble` match unrelated URLs.
- D2: Web detection is by scheme. Local detection is by `os.path.isdir`. Anything else is rejected (AC4). Simplest alternative: keep the `isWeb` checkbox, rejected because the checkbox is the source of silent mismatches.
- D3: Web name default comes from the source contents, fetched at create time through the existing feed provider. If the fetch fails, fall back to host and path, so creation never fails on network errors. Open question: fetch at create time or on first fetch (see gate).
- D4: Unsupported types keep today's warning-and-skip behaviour in this plan. Making them visible in the UI is a cutover decision, not part of this plan.

## Assumptions

- A1: yt-dlp (or the existing YouTube and Odysee feed providers) returns a channel or profile title without downloading. Unverified for every site.
- A2: A local directory source uses the path relative to its root as `remoteId`, which removes the TODO at [services/FetchService.py](/C:/Users/alex6/Documents/GitHub/python-playlists/services/FetchService.py:157).

## Approach

1. Add a detector that returns `(is_web, type_id, default_name_hint)` for a URI.
2. Call it from `CreateStreamSourceUseCase` when `is_web` or the type is not given. Explicit values still win.
3. Add a name-default step: a directory uses its basename; a web URI uses the feed title, with a host-and-path fallback.
4. Add a non-web fetch branch in the use case, backed by a directory scanner port. Use the relative path for `remoteId`.
5. Keep unsupported types skipped with the existing warning.
6. Rumble, Twitter/X, Instagram and Facebook get their own plans after their blockers are decided.

## Todos

### Slice 1: URI detection on create

- [ ] Add the detector in `application/use_cases/stream_source_validation.py` (AC1, AC2, AC4, D1, D2)
- [ ] Call it from `application/use_cases/create_stream_source_use_case.py` (AC1, AC2, AC4)
- [ ] Pass optional values from `server.py` create route (around line 410) and keep the form's explicit values (AC2)
- [ ] Add cases to `tests/test_use_case_ports.py` for web URL, local directory, unknown string, and explicit override (AC1, AC2, AC4)

### Slice 2: Name defaults

- [ ] Add a title port and adapter in `ports/` and `infrastructure/providers/` (D3, A1)
- [ ] Use the directory basename or the title in `create_stream_source_use_case.py` (AC3)
- [ ] Add tests for blank name, title failure fallback, and a directory name (AC3)

### Slice 3: Local directory fetch

- [ ] Add a directory scanner port and adapter in `ports/` and `infrastructure/providers/` (A2)
- [ ] Add a non-web branch in `application/use_cases/fetch_playlist_from_sources_use_case.py` (AC5)
- [ ] Add tests for relative `remoteId` and no change to web sources (AC5, A2)

### Deferred to their own plans

- Rumble: blocked by the 403 decision in the research note.
- Twitter/X, Instagram, Facebook: blocked by access decisions (API, cookies).

## Notes / considerations

- Deferred: media-extension filtering for directories (legacy did not filter).
- Risk: the legacy detector's substring matching means existing bad rows are not corrected. Existing sources are not touched (AC5).
- Side effect: D3 makes a network call during create. A repeat create with the same URI repeats that call.

## Validation

Planned:
- Baseline: `python -m unittest discover -s tests -p "test*.py" -q` (164 tests OK before this plan).
- Each slice adds only the tests listed above, and the full suite must stay green.
- Manual check after slice 1: create one web URL, one local directory, and one unknown string in the web UI.

## Results

Not started. Waiting for approval.
