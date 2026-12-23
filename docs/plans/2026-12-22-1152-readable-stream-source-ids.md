# Readable stream source IDs

## Problem

- Stream source and playlist records are stored as `<localStoragePath>/<Type>/<id>.json`.
- The ID is a bare uuid4. `grdService.BaseService.add` assigns it only when `entity.id == None` (`grdService/BaseService.py:64`).
- Finding a source on disk means opening files one by one, or using the GUI.
- Stream sources are created in `application/use_cases/create_stream_source_use_case.py`. The ID is not set there, so it is left to `grdService`.
- Stream source IDs are referenced in `QueueStream.streamSourceId` and `Playlist.streamSourceIds` (`model/QueueStream.py:26`, `model/Playlist.py:28`). Changing an ID means updating those references.

## Scope

### Success criteria

- AC1: New stream sources get IDs in the form `<type>_<name>_<short-hex>`, e.g. `youtube_SmarterEveryDay_1a2b3c4d`.
- AC2: IDs are unique among stream sources.
- AC3: Renaming a stream source does not change its ID.
- AC4: After migration, existing stream sources, `QueueStream.streamSourceId`, and `Playlist.streamSourceIds` still resolve.
- AC5: Playlists and queue streams keep their current IDs.
- AC6: The test suite stays green (142 tests today).

### Non-goals

- NG1: No ID change for playlists or queue streams.
- NG2: No change to fetch, download, or playback logic.
- NG3: No CLI work (web only for now).
- NG4: No change to the `grdService` package. The ID is set before `add` is called.

## Decisions

- D1: Stream sources only, following the example in the request. Playlists and queue streams keep UUIDs (NG1). Alternative: all three types. Rejected for now because it widens the migration and the request names sources. Needs confirmation at the gate.
- D2: ID format `<type>_<sanitized name>_<8 hex chars of uuid4>`. The hex suffix guarantees uniqueness when two channels share a name. Alternative: `<type>_<name>` alone, rejected because names are not unique and can be edited.
- D3: The ID is fixed at creation and never derived from the current name on update. Renaming must not break references. Alternative: recompute the ID on rename, rejected because it would require rewriting every reference on each rename.
- D4: The migration is a one-off script, dry-run first. It is not kept in the app after it runs. Alternative: a startup auto-migration, rejected because it would change data on every launch.

## Assumptions

- A1: The stream source type name (e.g. `youtube`) can be derived from `streamSourceTypeId`, through the existing type mapping. Verify in slice 1.
- A2: Setting `id` before `save` keeps it, because `grdService` only assigns a UUID when `id` is `None`. Verified in `grdService/BaseService.py:64`.
- A3: The `_<short-hex>` suffix is enough to avoid collisions in one user's library. Not verified at scale.

## Approach

1. Add a small ID helper in `create_stream_source_use_case.py`. It builds `<type>_<sanitized name>_<8 hex>` and sets `id` before save (D2).
2. Add tests for format, uniqueness, and that a rename keeps the ID (AC1–AC3).
3. Write a one-off migration script that runs as a dry run first. It renames `StreamSource/<old>.json` files and rewrites references in `QueueStream` and `Playlist` files (D4, AC4).
4. Run the migration only after the user approves the dry-run output. This touches live data outside the repo.
5. Update `README.md` (remove the todo line) and `docs/memory.md`.

## Todos

### Slice 1: ID generation for new stream sources

- [ ] Add an ID helper in `application/use_cases/create_stream_source_use_case.py` that uses the type name and the name, sanitized, plus 8 hex chars (AC1, AC2, D2, A1).
- [ ] Set the ID before `save` in `create_stream_source_use_case.py` so `grdService` does not replace it (AC1, A2).
- [ ] Add cases to `tests/test_use_case_ports.py` for format, uniqueness with the same name, and sanitizing of spaces and symbols (AC1, AC2).
- [ ] Add a case showing that updating the name in `application/use_cases/update_stream_source_use_case.py` keeps the ID (AC3, D3).

### Slice 2: Migrate existing stream sources (needs user go)

- [ ] Write `scripts/migrate_stream_source_ids.py` with a dry-run default. It lists old to new IDs and the files to change (AC4, D4).
- [ ] Run the dry run and show the output to the user. Stop for approval (AC4).
- [ ] On approval, run it with the apply flag. Rename `StreamSource/*.json` and rewrite `QueueStream` and `Playlist` references (AC4).
- [ ] Verify with the app that stream source pages, queue stream pages, and playlist pages load (AC4).

### Slice 3: Docs

- [ ] Remove the todo line from `README.md` and note the new ID format where IDs are described (AC1).
- [ ] Record the ID format and migration in `docs/memory.md` (D2, D4).

## Notes / considerations

- Existing bookmarks or links to `/streamSources/<uuid>` break after migration. Old IDs are not kept as aliases (Deferred).
- `grdService/BaseEntity.py:12` uses `id: str = str(uuid.uuid4())` as a default argument. That value is evaluated once at import, so entities created with the default share one ID. Current code passes `None`, so it is not hit. Deferred: report it to the `grdService` package.
- Playlists and queue streams keep UUIDs (NG1). If the user wants them readable later, that is a new plan.
- Deleted or soft-deleted records keep their old IDs unless the migration includes them. Slice 2 must cover `include_deleted` records as well.

## Validation

Planned:
- `python -m unittest discover -s tests -p "test*.py"` passes, with the 142-test baseline plus the new ID tests (AC6).
- Migration dry run lists every stream source and reference change, with no file written (AC4).
- After apply: a fresh count of `StreamSource/*.json` equals the pre-migration count, and every `QueueStream.streamSourceId` and `Playlist.streamSourceIds` value matches an existing file (AC4).

## Results

_Not started. Waiting for approval._
