import importlib.util
import sys
import types
import unittest
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from model.Playlist import Playlist
from model.QueueStream import QueueStream
from model.StreamSource import StreamSource


REPOSITORY_ROOT = Path(__file__).resolve().parents[1]


def _module_stub(name, **attributes):
    module = types.ModuleType(name)
    for attribute, value in attributes.items():
        setattr(module, attribute, value)
    return module


def _load_legacy_fetch_service():
    fake_settings = lambda: SimpleNamespace(localStoragePath=None, debug=False)
    modules = {
        "services.DownloadService": _module_stub(
            "services.DownloadService", DownloadService=lambda: SimpleNamespace()
        ),
        "services.PlaylistService": _module_stub(
            "services.PlaylistService", PlaylistService=lambda: SimpleNamespace()
        ),
        "services.QueueStreamService": _module_stub(
            "services.QueueStreamService", QueueStreamService=lambda: SimpleNamespace()
        ),
        "services.StreamSourceService": _module_stub(
            "services.StreamSourceService", StreamSourceService=lambda: SimpleNamespace()
        ),
        "Settings": _module_stub("Settings", Settings=fake_settings),
    }
    spec = importlib.util.spec_from_file_location(
        "legacy_fetch_service_characterization",
        REPOSITORY_ROOT / "services" / "FetchService.py",
    )
    module = importlib.util.module_from_spec(spec)
    with patch.dict(sys.modules, modules):
        spec.loader.exec_module(module)
    return module


def _load_legacy_playlist_service():
    fake_settings = lambda: SimpleNamespace(
        localStoragePath=None,
        debug=False,
        logDirPath=None,
    )
    modules = {
        "services.QueueStreamService": _module_stub(
            "services.QueueStreamService", QueueStreamService=lambda: SimpleNamespace()
        ),
        "services.StreamSourceService": _module_stub(
            "services.StreamSourceService", StreamSourceService=lambda: SimpleNamespace()
        ),
        "Settings": _module_stub("Settings", Settings=fake_settings),
    }
    spec = importlib.util.spec_from_file_location(
        "legacy_playlist_service_characterization",
        REPOSITORY_ROOT / "services" / "PlaylistService.py",
    )
    module = importlib.util.module_from_spec(spec)
    with patch.dict(sys.modules, modules):
        spec.loader.exec_module(module)
    return module


class LegacyFetchCharacterizationTests(unittest.TestCase):
    def test_timestamp_to_seconds_parses_valid_formats_and_returns_none_otherwise(self):
        module = _load_legacy_fetch_service()
        service = module.FetchService.__new__(module.FetchService)

        self.assertEqual(service.timestampToSeconds("41"), 41)
        self.assertEqual(service.timestampToSeconds("2:30"), 150)
        self.assertEqual(service.timestampToSeconds("03:01:57"), 10917)
        for invalid in ["", "1:", ":30", "1::2", "1:2:3:4"]:
            with self.subTest(timestamp=invalid):
                self.assertIsNone(service.timestampToSeconds(invalid))

    def make_fetch_service(self, playlist, sources):
        module = _load_legacy_fetch_service()
        service = module.FetchService.__new__(module.FetchService)
        source_map = {source.id: source for source in sources}
        updated_sources = []
        added_streams = []

        class PlaylistServiceStub:
            def get(self, playlist_id):
                return playlist if playlist_id == playlist.id else None

            def addStreams(self, playlist_id, streams):
                added_streams.extend(streams)
                playlist.streamIds.extend(stream.id for stream in streams)
                return streams

        class StreamSourceServiceStub:
            def get(self, stream_source_id):
                return source_map.get(stream_source_id)

            def update(self, stream_source):
                updated_sources.append(stream_source)
                return stream_source

        service.playlistService = PlaylistServiceStub()
        service.streamSourceService = StreamSourceServiceStub()
        service.downloadService = SimpleNamespace(download=Mock(return_value="downloaded.mp4"))
        service.settings = SimpleNamespace(debug=False)
        return module, service, updated_sources, added_streams

    def test_fetch_skips_missing_and_disabled_sources_continues_after_failure_and_updates_cursor(self):
        previous_fetch = datetime(2026, 1, 1)
        missing_playlist_source = "missing"
        disabled = SimpleNamespace(id="disabled", name="Disabled", enableFetch=False)
        failed = SimpleNamespace(
            id="failed", name="Failed", enableFetch=True, isWeb=False, alwaysDownload=False,
            lastSuccessfulFetched=None, lastFetchedIds=[],
        )
        active = SimpleNamespace(
            id="active", name="Active", enableFetch=True, isWeb=False, alwaysDownload=False,
            lastSuccessfulFetched=previous_fetch, lastFetchedIds=["seen"],
        )
        playlist = Playlist(
            name="Legacy fetch",
            streamIds=[],
            streamSourceIds=[missing_playlist_source, disabled.id, failed.id, active.id],
            id="playlist-legacy-fetch",
        )
        module, service, updated_sources, added_streams = self.make_fetch_service(
            playlist, [disabled, failed, active]
        )
        calls = []
        first_stream = QueueStream(name="Older new", remoteId="new-1", id="new-1")
        second_stream = QueueStream(name="Newest", remoteId="new-2", id="new-2")

        def fetch_directory(source, batch_size, take_after, take_before, take_new_only):
            calls.append((source.id, batch_size, take_after, take_before, take_new_only))
            if source.id == failed.id:
                raise RuntimeError("source unavailable")
            return [first_stream, second_stream]

        service.fetchDirectory = fetch_directory
        fetch_time = datetime(2026, 12, 1)
        with patch.object(module, "getDateTime", return_value=fetch_time), \
             patch.object(module, "printS"), \
             patch.object(module, "printD"):
            result = service.fetch(playlist.id, batchSize=10, takeNewOnly=True)

        self.assertEqual(result, [first_stream, second_stream])
        self.assertEqual(calls, [
            (failed.id, 10, None, None, True),
            (active.id, 10, previous_fetch, None, True),
        ])
        self.assertEqual(updated_sources, [active])
        self.assertEqual(active.lastFetchedIds, ["seen", "new-1", "new-2"])
        self.assertEqual(active.lastFetched, fetch_time)
        self.assertEqual(active.lastSuccessfulFetched, fetch_time)
        self.assertEqual(added_streams, [first_stream, second_stream])
        self.assertEqual(playlist.streamIds, ["new-1", "new-2"])

    def test_youtube_take_new_only_stops_at_seen_id_and_reverses_new_entries(self):
        module, service, _, _ = self.make_fetch_service(Playlist(name="Unused"), [])
        source = StreamSource(
            name="Channel",
            uri="https://youtube.com/@channel/videos",
            isWeb=True,
            streamSourceTypeId=2,
            lastFetchedIds=["already-seen"],
            remoteId="channel-id",
            backgroundContent=True,
            id="source-channel",
        )
        service.settings = SimpleNamespace(debug=False)
        info = {
            "channel_id": "channel-id",
            "entries": [
                {"id": "newest", "title": "Newest"},
                {"id": "newer", "title": "Newer"},
                {"id": "already-seen", "title": "Seen"},
                {"id": "older", "title": "Older"},
            ],
        }
        calls = []

        class FakeYoutubeDL:
            def __init__(self, options):
                calls.append(options)

            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc_value, traceback):
                return False

            def extract_info(self, uri, download=False):
                self.uri = uri
                self.download = download
                return info

        with patch.object(module.yt_dlp, "YoutubeDL", FakeYoutubeDL), \
             patch.object(module, "printS"), \
             patch.object(module, "printD"):
            streams = service.fetchYoutubeYdl(source, batchSize=4, takeNewOnly=True)

        self.assertEqual([stream.remoteId for stream in streams], ["newer", "newest"])
        self.assertEqual([stream.name for stream in streams], ["Newer", "Newest"])
        self.assertTrue(all(stream.backgroundContent for stream in streams))
        self.assertTrue(all(stream.thumbnailUrl.endswith("/hqdefault.jpg") for stream in streams))
        self.assertEqual(calls[0]["playlistend"], 4)
        self.assertTrue(calls[0]["extract_flat"])
        self.assertTrue(callable(calls[0]["match_filter"]))

    def test_playlist_add_streams_skips_existing_uri_or_name_duplicates(self):
        module = _load_legacy_playlist_service()
        service = module.PlaylistService.__new__(module.PlaylistService)
        playlist = Playlist(
            name="No duplicates",
            streamIds=["existing"],
            allowDuplicates=False,
            id="playlist-no-duplicates",
        )
        existing = QueueStream(name="Existing title", uri="https://example.com/existing", id="existing")
        duplicate_uri = QueueStream(name="Different title", uri=existing.uri, id="duplicate-uri")
        duplicate_name = QueueStream(name=existing.name, uri="https://example.com/other", id="duplicate-name")
        unique = QueueStream(name="Unique", uri="https://example.com/unique", id="unique")
        persisted = []
        service.get = lambda playlist_id: playlist
        service.getStreamsByPlaylistId = lambda playlist_id: [existing]
        service.queueStreamService = SimpleNamespace(add=lambda stream: persisted.append(stream) or stream)
        service.update = lambda updated_playlist: updated_playlist
        service.log = SimpleNamespace(logAsText=Mock())

        with patch.object(module, "getDateTime", return_value=datetime(2026, 12, 2)), \
             patch.object(module, "printS"):
            result = service.addStreams(
                playlist.id,
                [duplicate_uri, duplicate_name, unique],
            )

        self.assertEqual(result, [unique])
        self.assertEqual(persisted, [unique])
        self.assertEqual(playlist.streamIds, ["existing", "unique"])

    def test_legacy_always_download_with_one_stream_raises_type_error(self):
        source = SimpleNamespace(
            id="always-download", enableFetch=True, isWeb=False, alwaysDownload=True,
            lastSuccessfulFetched=None, lastFetchedIds=[],
        )
        playlist = Playlist(
            name="Always download",
            streamIds=[],
            streamSourceIds=[source.id],
            id="playlist-always-download",
        )
        module, service, _, _ = self.make_fetch_service(playlist, [source])
        service.fetchDirectory = lambda stream_source, *args: [
            QueueStream(name="Fetched", uri="C:/media/fetched.mp4", id="fetched")
        ]
        with patch.object(module, "printS"), patch.object(module, "printD"):
            with self.assertRaises(TypeError):
                service.fetch(playlist.id, batchSize=1, takeNewOnly=True)


if __name__ == "__main__":
    unittest.main()
