import importlib.util
import sys
import types
import unittest
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from enums.StreamSourceType import StreamSourceType
from model.Playlist import Playlist
from model.QueueStream import QueueStream

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]


def _module_stub(name, **attributes):
    module = types.ModuleType(name)
    for attribute, value in attributes.items():
        setattr(module, attribute, value)
    return module


def _load_service_module(file_name, module_name, extra_modules=None):
    fake_settings = lambda: SimpleNamespace(localStoragePath=None, debug=False, logDirPath=None)
    modules = {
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
        **(extra_modules or {}),
    }
    spec = importlib.util.spec_from_file_location(module_name, REPOSITORY_ROOT / "services" / file_name)
    module = importlib.util.module_from_spec(spec)
    with patch.dict(sys.modules, modules):
        spec.loader.exec_module(module)
    return module


def _load_playlist_service():
    module = _load_service_module("PlaylistService.py", "legacy_playlist_service_tests")
    return module, module.PlaylistService.__new__(module.PlaylistService)


class PlaylistServiceMoveAndDeleteTests(unittest.TestCase):
    def make_service(self, streamIds):
        module, service = _load_playlist_service()
        playlist = Playlist(name="Ordered", streamIds=list(streamIds), id="playlist")
        service.get = lambda playlist_id, includeSoftDeleted=False: playlist
        service.update = Mock(side_effect=lambda updated: updated)
        service.log = SimpleNamespace(logAsText=Mock())
        return module, service, playlist

    def test_move_stream_moves_entry_to_target_index(self):
        module, service, playlist = self.make_service(["a", "b", "c"])

        with patch.object(module, "printS"):
            self.assertTrue(service.moveStream("playlist", 0, 2))

        self.assertEqual(playlist.streamIds, ["b", "c", "a"])
        service.update.assert_called_once_with(playlist)

    def test_move_stream_same_index_is_noop_success(self):
        module, service, playlist = self.make_service(["a", "b"])

        with self.assertLogs(module.logger, level="DEBUG"):
            self.assertTrue(service.moveStream("playlist", 1, 1))

        self.assertEqual(playlist.streamIds, ["a", "b"])
        service.update.assert_not_called()

    def test_move_stream_rejects_out_of_range_indexes(self):
        module, service, playlist = self.make_service(["a", "b"])

        with patch.object(module, "printS"):
            self.assertFalse(service.moveStream("playlist", 2, 0))
            self.assertFalse(service.moveStream("playlist", 0, -1))

        self.assertEqual(playlist.streamIds, ["a", "b"])
        service.update.assert_not_called()

    def test_delete_streams_soft_deletes_and_removes_id_from_playlist(self):
        module, service, playlist = self.make_service(["a", "b"])
        stream = QueueStream(name="A", uri="https://example.com/a", id="a")
        deleted = []
        service.queueStreamService = SimpleNamespace(
            get=lambda id, includeSoftDeleted=False: stream if id == "a" else None,
            delete=lambda id: deleted.append(id) or stream,
        )

        result = service.deleteStreams("playlist", ["a"])

        self.assertEqual(result, [stream])
        self.assertEqual(deleted, ["a"])
        self.assertEqual(playlist.streamIds, ["b"])

    def test_restore_streams_appends_restored_ids_to_playlist(self):
        module, service, playlist = self.make_service(["b"])
        stream = QueueStream(name="A", uri="https://example.com/a", id="a")
        service.queueStreamService = SimpleNamespace(
            get=lambda id, includeSoftDeleted=False: stream if id == "a" else None,
            restore=lambda id: stream,
        )

        result = service.restoreStreams("playlist", ["a"])

        self.assertEqual(result, [stream])
        self.assertEqual(playlist.streamIds, ["b", "a"])


class PlaybackServiceUrlTests(unittest.TestCase):
    def make_service(self):
        module = _load_service_module(
            "PlaybackService.py",
            "legacy_playback_service_tests",
            extra_modules={"Commands": _module_stub("Commands", Commands=lambda: SimpleNamespace())},
        )
        self.playbackModule = module
        return module.PlaybackService.__new__(module.PlaybackService)

    def test_get_youtube_id_reads_short_and_watch_urls_and_returns_none_otherwise(self):
        service = self.make_service()

        self.assertEqual(service.getYouTubeId("https://youtu.be/abc123"), "abc123")
        self.assertEqual(service.getYouTubeId("https://www.youtube.com/watch?v=xyz789&t=5"), "xyz789")
        self.assertIsNone(service.getYouTubeId("https://www.youtube.com/channel/UC123/videos"))

    def test_map_url_to_embedded_url_uses_remote_id_for_youtube_stream(self):
        service = self.make_service()
        service.streamSourceService = SimpleNamespace(get=lambda id: SimpleNamespace(id=id))
        stream = QueueStream(
            name="Video",
            uri="https://www.youtube.com/watch?v=abc123",
            streamSourceId="source",
            remoteId="abc123",
        )
        with patch.object(
            self.playbackModule.StreamSourceTypeUtil,
            "strToStreamSourceType",
            return_value=StreamSourceType.YOUTUBE,
        ):
            self.assertEqual(service.mapUrlToEmbeddedUrl(stream), "https://www.youtube.com/embed/abc123")


class SharedServicePruneTests(unittest.TestCase):
    def make_service(self, playlist, streams):
        module = _load_service_module("SharedService.py", "legacy_shared_service_tests")
        service = module.SharedService.__new__(module.SharedService)
        streams_by_id = {stream.id: stream for stream in streams}
        service.playlistService = SimpleNamespace(get=lambda id, includeSoftDeleted=False: playlist)
        service.queueStreamService = SimpleNamespace(
            get=lambda id, includeSoftDeleted=False: streams_by_id.get(id)
        )
        return service

    def test_prepare_prune_collects_only_watched_streams(self):
        watched = QueueStream(name="Watched", uri="https://example.com/w", id="w", watched=datetime(2026, 1, 1))
        unwatched = QueueStream(name="Unwatched", uri="https://example.com/u", id="u")
        playlist = Playlist(name="Prune", streamIds=["w", "u"], playWatchedStreams=False, id="playlist")
        service = self.make_service(playlist, [watched, unwatched])

        data = service.preparePrune("playlist")

        self.assertEqual(data.queueStreams, [watched])
        self.assertEqual(data.playlists, [playlist])

    def test_prepare_prune_skips_playlists_that_play_watched_streams(self):
        watched = QueueStream(name="Watched", uri="https://example.com/w", id="w", watched=datetime(2026, 1, 1))
        playlist = Playlist(name="Keep watched", streamIds=["w"], playWatchedStreams=True, id="playlist")
        service = self.make_service(playlist, [watched])

        data = service.preparePrune("playlist")

        self.assertEqual(data.queueStreams, [])
        self.assertEqual(data.playlists, [])

    def test_prepare_prune_does_not_share_results_between_calls(self):
        watched = QueueStream(name="Watched", uri="https://example.com/w", id="w", watched=datetime(2026, 1, 1))
        playlist = Playlist(name="Prune", streamIds=["w"], playWatchedStreams=False, id="playlist")
        service = self.make_service(playlist, [watched])

        first = service.preparePrune("playlist")
        second = service.preparePrune("playlist")

        self.assertEqual(first.queueStreams, [watched])
        self.assertEqual(second.queueStreams, [watched])
        self.assertIsNot(first.queueStreams, second.queueStreams)


class SharedServicePurgeTests(unittest.TestCase):
    def test_prepare_purge_collects_only_soft_deleted_entities_and_do_purge_removes_them(self):
        module = _load_service_module("SharedService.py", "legacy_shared_purge_tests")
        service = module.SharedService.__new__(module.SharedService)
        deletedStream = QueueStream(name="Gone", uri="https://example.com/g", id="g", deleted=datetime(2026, 1, 1))
        liveStream = QueueStream(name="Live", uri="https://example.com/l", id="l")
        deletedPlaylist = Playlist(name="Gone", streamIds=[], id="p-gone", deleted=datetime(2026, 1, 1))
        removed = []
        service.queueStreamService = SimpleNamespace(
            getAll=lambda includeSoftDeleted=False: [deletedStream, liveStream],
            remove=lambda id, includeSoftDeleted=False: removed.append(("stream", id)),
        )
        service.streamSourceService = SimpleNamespace(
            getAll=lambda includeSoftDeleted=False: [],
            remove=lambda id, includeSoftDeleted=False: removed.append(("source", id)),
        )
        service.playlistService = SimpleNamespace(
            getAllSorted=lambda includeSoftDeleted=False: [deletedPlaylist],
            remove=lambda id, includeSoftDeleted=False: removed.append(("playlist", id)),
        )

        data = service.preparePurge()
        self.assertEqual(data.queueStreams, [deletedStream])
        self.assertEqual(data.playlists, [deletedPlaylist])

        self.assertTrue(service.doPurge(data))
        self.assertEqual(removed, [("stream", "g"), ("playlist", "p-gone")])


if __name__ == "__main__":
    unittest.main()
