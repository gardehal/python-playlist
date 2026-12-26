import contextlib
import io
import os
import unittest
from datetime import datetime
import tempfile
from types import SimpleNamespace
from unittest.mock import patch

from application.use_cases.add_stream_to_playlist_use_case import AddStreamToPlaylistUseCase
from application.use_cases.add_stream_source_to_playlist_use_case import AddStreamSourceToPlaylistUseCase
from application.use_cases.copy_queue_stream_to_playlists_use_case import CopyQueueStreamToPlaylistsUseCase
from application.use_cases.create_queue_stream_use_case import CreateQueueStreamUseCase
from application.use_cases.create_playlist_use_case import CreatePlaylistUseCase
from application.use_cases.create_playlist_from_youtube_use_case import CreatePlaylistFromYoutubeUseCase
from application.use_cases.create_stream_source_use_case import CreateStreamSourceUseCase
from application.use_cases.delete_queue_stream_use_case import DeleteQueueStreamUseCase
from application.use_cases.delete_playlist_use_case import DeletePlaylistUseCase
from application.use_cases.delete_stream_source_use_case import DeleteStreamSourceUseCase
from application.use_cases.download_playlist_use_case import DownloadPlaylistUseCase
from application.use_cases.fetch_playlist_use_case import FetchPlaylistUseCase
from application.use_cases.fetch_playlist_from_sources_use_case import FetchPlaylistFromSourcesUseCase
from application.use_cases.get_all_playlists_use_case import GetAllPlaylistsUseCase
from application.use_cases.get_all_queue_streams_use_case import GetAllQueueStreamsUseCase
from application.use_cases.get_all_stream_sources_use_case import GetAllStreamSourcesUseCase
from application.use_cases.get_playlist_details_use_case import GetPlaylistDetailsUseCase
from application.use_cases.get_playlist_use_case import GetPlaylistUseCase
from application.use_cases.get_queue_stream_details_use_case import GetQueueStreamDetailsUseCase
from application.use_cases.get_queue_stream_playback_urls_use_case import GetQueueStreamPlaybackUrlsUseCase
from application.use_cases.get_soft_deleted_entities_use_case import GetSoftDeletedEntitiesUseCase
from application.use_cases.get_stream_source_details_use_case import GetStreamSourceDetailsUseCase
from application.use_cases.prune_watched_queue_streams_use_case import PruneWatchedQueueStreamsUseCase
from application.use_cases.purge_soft_deleted_entities_use_case import PurgeSoftDeletedEntitiesUseCase
from application.use_cases.toggle_queue_stream_watched_use_case import ToggleQueueStreamWatchedUseCase
from application.use_cases.update_playlist_use_case import UpdatePlaylistUseCase
from application.use_cases.update_queue_stream_use_case import UpdateQueueStreamUseCase
from application.use_cases.update_stream_source_use_case import UpdateStreamSourceUseCase
from exceptions.domain_exceptions import DuplicateStreamError, PlaylistNotFoundError, StreamSourceError
from model.Playlist import Playlist
from model.QueueStream import QueueStream
from model.StreamSource import StreamSource
from ports.playlist_repository import PlaylistRepository
from ports.queue_stream_repository import QueueStreamRepository
from ports.stream_source_repository import StreamSourceRepository
from ports.youtube_channel_feed_provider import YoutubeChannelFeedProvider
from ports.odysee_channel_feed_provider import OdyseeChannelFeedProvider
from ports.stream_download_provider import StreamDownloadProvider
from infrastructure.providers.fetch_playlist_from_sources_adapter import FetchPlaylistFromSourcesAdapter
from infrastructure.providers.legacy_fetch_service_adapter import LegacyFetchServiceAdapter
from infrastructure.providers.youtube_provider import YoutubeProvider
from infrastructure.providers.ytdlp_stream_download_provider import YtDlpStreamDownloadProvider
from infrastructure.repositories.base_service_playlist_repository import BaseServicePlaylistRepository
from infrastructure.repositories.base_service_queue_stream_repository import BaseServiceQueueStreamRepository
from infrastructure.repositories.base_service_stream_source_repository import BaseServiceStreamSourceRepository
from composition_root import CompositionRoot
from enums.CommandHitValues import CommandHitValues
from enums.StreamSourceType import StreamSourceType
from Main import MainRefactor

# Tests import server, which configures logging from the environment: no log file, errors only.
os.environ["LOG_DIR_PATH"] = ""
os.environ["LOG_LEVEL"] = "ERROR"


class QueueStreamRepositoryStub(QueueStreamRepository):
    def __init__(self):
        self.queue_streams = {}
        self.saved = []
        self.deleted = []

    def get_by_id(self, queue_stream_id):
        return self.queue_streams.get(queue_stream_id)

    def save(self, queue_stream):
        if queue_stream.id is None:
            queue_stream.id = f"queue-stream-{len(self.saved) + 1}"
        self.queue_streams[queue_stream.id] = queue_stream
        self.saved.append(queue_stream)

    def delete(self, queue_stream_id):
        self.deleted.append(queue_stream_id)
        self.queue_streams.pop(queue_stream_id, None)

    def remove(self, queue_stream_id, include_deleted=False):
        self.queue_streams.pop(queue_stream_id, None)

    def get_all(self, include_deleted=False):
        return list(self.queue_streams.values())


class StreamSourceRepositoryStub(StreamSourceRepository):
    def __init__(self):
        self.stream_sources = {}
        self.saved = []
        self.deleted = []

    def get_by_id(self, stream_source_id):
        return self.stream_sources.get(stream_source_id)

    def save(self, stream_source):
        self.saved.append(stream_source)

    def delete(self, stream_source_id):
        self.deleted.append(stream_source_id)
        self.stream_sources.pop(stream_source_id, None)

    def remove(self, stream_source_id, include_deleted=False):
        self.stream_sources.pop(stream_source_id, None)

    def get_all(self, include_deleted=False):
        return list(self.stream_sources.values())


class PlaylistRepositoryStub(PlaylistRepository):
    def __init__(self):
        self.playlists = {}

    def get_by_id(self, playlist_id):
        return self.playlists.get(playlist_id)

    def save(self, playlist):
        if playlist.id is None:
            playlist.id = f"playlist-{len(self.playlists) + 1}"
        self.playlists[playlist.id] = playlist

    def delete(self, playlist_id):
        self.playlists.pop(playlist_id, None)

    def remove(self, playlist_id, include_deleted=False):
        self.playlists.pop(playlist_id, None)

    def get_all(self, include_deleted=False):
        return list(self.playlists.values())


class QueueStreamUseCaseTests(unittest.TestCase):
    def setUp(self):
        self.repository = QueueStreamRepositoryStub()

    def test_refactored_home_uses_playlist_repository_for_default_validation(self):
        import server as server_refactor

        server_refactor.app.config.update(TESTING=True)
        playlist = Playlist(name="Home playlist", id="home-playlist")
        repository = PlaylistRepositoryStub()
        repository.playlists[playlist.id] = playlist
        server_refactor.getPlaylistUseCase = GetPlaylistUseCase(repository)

        with patch.object(server_refactor.settings, "defaultPlaylistId", "home-playlist"):
            with server_refactor.app.test_client() as client:
                valid_response = client.get("/")
        self.assertIn(b"Default playlist: home-playlist", valid_response.data)

        with patch.object(server_refactor.settings, "defaultPlaylistId", "missing-playlist"):
            with server_refactor.app.test_client() as client:
                missing_response = client.get("/")
        self.assertIn(b"No default playlist", missing_response.data)

    def test_create_saves_queue_stream_through_repository(self):
        use_case = CreateQueueStreamUseCase(self.repository)

        queue_stream = use_case.execute(
            name="Video",
            uri="https://example.com/video",
            is_web=True,
            stream_source_id="source-1",
            stream_source_name="Source",
        )

        self.assertIs(self.repository.saved[0], queue_stream)
        self.assertEqual(queue_stream.name, "Video")
        self.assertEqual(queue_stream.streamSourceId, "source-1")

    def test_create_preserves_optional_queue_stream_fields(self):
        use_case = CreateQueueStreamUseCase(self.repository)
        watched = datetime(2026, 1, 1)

        queue_stream = use_case.execute(
            name="Video",
            uri="https://youtube.com/watch?v=video123",
            is_web=True,
            watched=watched,
            background_content=True,
            playtime_seconds=240,
            remote_id="video123",
        )

        self.assertIs(queue_stream.watched, watched)
        self.assertTrue(queue_stream.backgroundContent)
        self.assertEqual(queue_stream.playtimeSeconds, 240)
        self.assertEqual(queue_stream.remoteId, "video123")
        self.assertTrue(queue_stream.thumbnailUrl.endswith("/video123/hqdefault.jpg"))

    def test_playback_urls_map_youtube_and_odysee_and_leave_local_paths_unmapped(self):
        use_case = GetQueueStreamPlaybackUrlsUseCase()

        youtube_urls = use_case.execute(QueueStream(
            name="YouTube",
            uri="https://youtu.be/video123",
            isWeb=True,
        ))
        odysee_urls = use_case.execute(QueueStream(
            name="Odysee",
            uri="https://odysee.com/@channel/video:1",
            isWeb=True,
        ))
        local_urls = use_case.execute(QueueStream(
            name="Local",
            uri="C:/media/video.mp4",
            isWeb=False,
        ))

        self.assertEqual(youtube_urls.embedded_url, "https://www.youtube.com/embed/video123")
        self.assertEqual(youtube_urls.circumvent_url, "https://www.nsfwyoutube.com/watch?v=video123")
        self.assertEqual(odysee_urls.embedded_url, "https://odysee.com/$/embed/@channel/video:1")
        self.assertIsNone(odysee_urls.circumvent_url)
        self.assertIsNone(local_urls.embedded_url)
        self.assertIsNone(local_urls.circumvent_url)

    def test_refactored_play_route_uses_playback_url_use_case(self):
        import server as server_refactor

        server_refactor.app.config.update(TESTING=True)
        queue_stream = QueueStream(
            name="Video",
            uri="https://youtube.com/watch?v=play123",
            isWeb=True,
        )
        playlist = Playlist(
            name="Playlist",
            streamIds=["stream-1"],
            playWatchedStreams=True,
            id="playlist-play",
        )
        details = SimpleNamespace(playlist=playlist, queue_streams=[queue_stream])
        server_refactor.getPlaylistDetailsUseCase = SimpleNamespace(execute=lambda playlist_id: details)
        server_refactor.getAllPlaylistsUseCase = SimpleNamespace(execute=lambda: [playlist])
        server_refactor.getQueueStreamPlaybackUrlsUseCase = GetQueueStreamPlaybackUrlsUseCase()

        with server_refactor.app.test_client() as client:
            response = client.get("/play/playlist-play")

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"https://www.youtube.com/embed/play123", response.data)
        self.assertIn(b"https://www.nsfwyoutube.com/watch?v=play123", response.data)

    def test_play_with_deleted_watched_or_unwatched_stream_redirects_to_playlist(self):
        import server

        repository = QueueStreamRepositoryStub()
        use_case = ToggleQueueStreamWatchedUseCase(repository)
        with patch.object(server, "toggleWatchedUseCase", use_case):
            with server.app.test_client() as client:
                for parameter in ("watchedId", "unwatchId"):
                    with self.subTest(parameter=parameter):
                        response = client.get(
                            "/play/playlist-play",
                            query_string={"index": 42, parameter: "deleted-stream"},
                        )
                        self.assertEqual(response.status_code, 302)
                        self.assertEqual(response.headers["Location"], "/playlists/playlist-play")

    def test_play_with_existing_watched_stream_still_toggles_it(self):
        import server

        repository = QueueStreamRepositoryStub()
        stream = QueueStream(name="Video", uri="https://youtube.com/watch?v=play123", id="stream-live")
        repository.queue_streams[stream.id] = stream
        playlist = Playlist(name="Playlist", streamIds=[stream.id], playWatchedStreams=True, id="playlist-play")
        details = SimpleNamespace(playlist=playlist, queue_streams=[stream])
        with patch.object(server, "toggleWatchedUseCase", ToggleQueueStreamWatchedUseCase(repository)), \
             patch.object(server, "getPlaylistDetailsUseCase", SimpleNamespace(execute=lambda playlist_id: details)), \
             patch.object(server, "getAllPlaylistsUseCase", SimpleNamespace(execute=lambda: [playlist])), \
             patch.object(server, "getQueueStreamPlaybackUrlsUseCase", GetQueueStreamPlaybackUrlsUseCase()):
            with server.app.test_client() as client:
                response = client.get("/play/playlist-play", query_string={"watchedId": stream.id})

        self.assertEqual(response.status_code, 200)
        self.assertIsNotNone(stream.watched)

    def test_play_back_flag_stops_watched_stream_from_skipping_forward(self):
        import server

        stream = QueueStream(name="Video", uri="https://youtube.com/watch?v=back123", id="stream-back")
        stream.watched = datetime(2026, 1, 1)
        playlist = Playlist(name="Playlist", streamIds=[stream.id], playWatchedStreams=False, id="playlist-back")
        details = SimpleNamespace(playlist=playlist, queue_streams=[stream])
        with patch.object(server, "getPlaylistDetailsUseCase", SimpleNamespace(execute=lambda playlist_id: details)), \
             patch.object(server, "getAllPlaylistsUseCase", SimpleNamespace(execute=lambda: [playlist])), \
             patch.object(server, "getQueueStreamPlaybackUrlsUseCase", GetQueueStreamPlaybackUrlsUseCase()):
            with server.app.test_client() as client:
                skipped = client.get("/play/playlist-back", query_string={"index": 0})
                back = client.get("/play/playlist-back", query_string={"index": 0, "back": "True"})

        self.assertEqual(skipped.status_code, 302)
        self.assertEqual(back.status_code, 200)

    def test_copy_creates_a_distinct_stream_for_each_playlist(self):
        source = QueueStream(name="Video", uri="https://example.com/video", id="source-1")
        self.repository.queue_streams[source.id] = source
        playlist_repository = PlaylistRepositoryStub()
        first = Playlist(name="First", streamIds=[], id="playlist-1")
        second = Playlist(name="Second", streamIds=[], id="playlist-2")
        playlist_repository.playlists[first.id] = first
        playlist_repository.playlists[second.id] = second
        use_case = CopyQueueStreamToPlaylistsUseCase(playlist_repository, self.repository)

        added_playlists = use_case.execute(source.id, [first.id, second.id])

        self.assertEqual(added_playlists, [first, second])
        self.assertEqual(len(self.repository.saved), 2)
        self.assertNotEqual(first.streamIds[0], second.streamIds[0])
        self.assertNotIn(source.id, first.streamIds + second.streamIds)
        self.assertEqual(self.repository.saved[0].uri, source.uri)
        self.assertEqual(self.repository.saved[1].name, source.name)

    def test_copy_skips_duplicate_uri_or_name_when_playlist_disallows_duplicates(self):
        source = QueueStream(name="Video", uri="https://example.com/video", id="source-1")
        existing = QueueStream(name="Video", uri="https://example.com/video", id="existing-1")
        self.repository.queue_streams[source.id] = source
        self.repository.queue_streams[existing.id] = existing
        playlist_repository = PlaylistRepositoryStub()
        playlist = Playlist(
            name="No duplicates",
            streamIds=[existing.id],
            allowDuplicates=False,
            id="playlist-1",
        )
        playlist_repository.playlists[playlist.id] = playlist
        use_case = CopyQueueStreamToPlaylistsUseCase(playlist_repository, self.repository)

        result = use_case.execute(source.id, [playlist.id])

        self.assertEqual(result, [])
        self.assertEqual(playlist.streamIds, [existing.id])
        self.assertEqual(self.repository.saved, [])

    def test_refactored_web_create_uses_case_and_links_saved_stream(self):
        import server as server_refactor

        server_refactor.app.config.update(TESTING=True, WTF_CSRF_ENABLED=False)
        playlist = Playlist(name="Web playlist", streamIds=[], id="playlist-web")
        playlist_repository = PlaylistRepositoryStub()
        playlist_repository.playlists[playlist.id] = playlist
        queue_stream_repository = QueueStreamRepositoryStub()
        server_refactor.getPlaylistUseCase = GetPlaylistUseCase(playlist_repository)
        server_refactor.queueStreamRepository = queue_stream_repository
        server_refactor.createQueueStreamUseCase = CreateQueueStreamUseCase(queue_stream_repository)
        server_refactor.addStreamToPlaylistUseCase = AddStreamToPlaylistUseCase(playlist_repository, queue_stream_repository)

        with server_refactor.app.test_client() as client:
            response = client.post("/queueStreams/create/playlist-web", data={
                "name": "Video",
                "uri": "https://www.youtube.com/watch?v=web123",
                "isWeb": "y",
                "watched": "y",
                "backgroundContent": "y",
                "playtimeSeconds": "320",
            })

        self.assertEqual(response.status_code, 303)
        self.assertEqual(len(queue_stream_repository.saved), 1)
        queue_stream = queue_stream_repository.saved[0]
        self.assertEqual(response.headers["Location"], "/playlists/playlist-web")
        self.assertTrue(queue_stream.isWeb)
        self.assertTrue(queue_stream.backgroundContent)
        self.assertEqual(queue_stream.playtimeSeconds, 320)
        self.assertEqual(queue_stream.remoteId, "web123")
        self.assertTrue(queue_stream.thumbnailUrl.endswith("/web123/hqdefault.jpg"))
        self.assertEqual(playlist.streamIds, [queue_stream.id])

    def test_refactored_web_edit_updates_queue_stream_through_case(self):
        import server as server_refactor

        server_refactor.app.config.update(TESTING=True, WTF_CSRF_ENABLED=False)
        queue_stream = QueueStream(
            name="Before",
            uri="https://example.com/before",
            streamSourceId="source-before",
            streamSourceName="Source before",
            id="queue-stream-edit",
        )
        repository = QueueStreamRepositoryStub()
        repository.queue_streams[queue_stream.id] = queue_stream
        server_refactor.getQueueStreamDetailsUseCase = GetQueueStreamDetailsUseCase(repository)
        server_refactor.updateQueueStreamUseCase = UpdateQueueStreamUseCase(repository)

        with server_refactor.app.test_client() as client:
            response = client.post("/queueStreams/edit/queue-stream-edit", data={
                "name": "After",
                "uri": "https://youtube.com/watch?v=edit123",
                "isWeb": "y",
                "streamSourceId": "source-after",
                "streamSourceName": "Source after",
                "watched": "y",
                "backgroundContent": "y",
                "playtimeSeconds": "410",
                "remoteId": "edit123",
            })

        self.assertEqual(response.status_code, 303)
        self.assertEqual(response.headers["Location"], "/queueStreams/queue-stream-edit")
        self.assertEqual(queue_stream.name, "After")
        self.assertEqual(queue_stream.uri, "https://youtube.com/watch?v=edit123")
        self.assertTrue(queue_stream.isWeb)
        self.assertEqual(queue_stream.streamSourceId, "source-after")
        self.assertEqual(queue_stream.streamSourceName, "Source after")
        self.assertTrue(queue_stream.watched)
        self.assertTrue(queue_stream.backgroundContent)
        self.assertEqual(queue_stream.playtimeSeconds, 410)
        self.assertEqual(queue_stream.remoteId, "edit123")
        self.assertIs(repository.saved[-1], queue_stream)

    def test_refactored_batch_copy_uses_copy_use_case(self):
        import server as server_refactor

        server_refactor.app.config.update(TESTING=True, WTF_CSRF_ENABLED=False)
        source = QueueStream(name="Video", uri="https://example.com/video", id="source-video")
        queue_repository = QueueStreamRepositoryStub()
        queue_repository.queue_streams[source.id] = source
        playlist_repository = PlaylistRepositoryStub()
        first = Playlist(name="First", streamIds=[], id="playlist-first")
        second = Playlist(name="Second", streamIds=[], id="playlist-second")
        playlist_repository.playlists[first.id] = first
        playlist_repository.playlists[second.id] = second
        server_refactor.copyQueueStreamToPlaylistsUseCase = CopyQueueStreamToPlaylistsUseCase(
            playlist_repository,
            queue_repository,
        )

        with server_refactor.app.test_client() as client:
            response = client.post("/addToPlaylist", json={
                "queueStreamId": source.id,
                "playlistIds": [first.id, second.id],
            })

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["addedCount"], 2)
        self.assertTrue(response.get_json()["result"])
        self.assertEqual(len(queue_repository.saved), 2)
        self.assertNotEqual(first.streamIds[0], second.streamIds[0])

    def test_update_changes_requested_fields_and_saves(self):
        existing = QueueStream(name="Before", uri="https://example.com/video", id="qs-1")
        self.repository.queue_streams["qs-1"] = existing
        use_case = UpdateQueueStreamUseCase(self.repository)

        result = use_case.execute("qs-1", name="After", is_web=True)

        self.assertIs(result, existing)
        self.assertEqual(existing.name, "After")
        self.assertEqual(existing.uri, "https://example.com/video")
        self.assertTrue(existing.isWeb)
        self.assertIs(self.repository.saved[-1], existing)

    def test_update_missing_queue_stream_raises_value_error(self):
        use_case = UpdateQueueStreamUseCase(self.repository)

        with self.assertRaisesRegex(ValueError, "qs-missing"):
            use_case.execute("qs-missing", name="After")

    def test_delete_delegates_to_repository(self):
        use_case = DeleteQueueStreamUseCase(self.repository)

        use_case.execute("qs-1")

        self.assertEqual(self.repository.deleted, ["qs-1"])


class ReadUseCaseTests(unittest.TestCase):
    def test_get_all_playlists_sorts_by_favorite_sort_order_and_name(self):
        repository = PlaylistRepositoryStub()
        playlists = [
            Playlist(name="Regular", favorite=False, sortOrder=1, id="regular"),
            Playlist(name="Favorite later", favorite=True, sortOrder=2, id="favorite-later"),
            Playlist(name="Favorite first", favorite=True, sortOrder=1, id="favorite-first"),
        ]
        for playlist in playlists:
            repository.playlists[playlist.id] = playlist

        result = GetAllPlaylistsUseCase(repository).execute()

        self.assertEqual([playlist.id for playlist in result], ["favorite-first", "favorite-later", "regular"])

    def test_get_all_queue_streams_returns_repository_values(self):
        repository = QueueStreamRepositoryStub()
        queue_stream = QueueStream(name="Video", id="qs-1")
        repository.queue_streams[queue_stream.id] = queue_stream

        self.assertEqual(GetAllQueueStreamsUseCase(repository).execute(), [queue_stream])

    def test_get_all_stream_sources_returns_repository_values(self):
        repository = StreamSourceRepositoryStub()
        stream_source = StreamSource(name="Channel", id="ss-1")
        repository.stream_sources[stream_source.id] = stream_source

        self.assertEqual(GetAllStreamSourcesUseCase(repository).execute(), [stream_source])

    def test_get_queue_stream_details_returns_entity_or_none(self):
        repository = QueueStreamRepositoryStub()
        queue_stream = QueueStream(name="Video", id="qs-1")
        repository.queue_streams[queue_stream.id] = queue_stream
        use_case = GetQueueStreamDetailsUseCase(repository)

        self.assertIs(use_case.execute("qs-1"), queue_stream)
        self.assertIsNone(use_case.execute("missing"))

    def test_get_stream_source_details_returns_entity_or_none(self):
        repository = StreamSourceRepositoryStub()
        stream_source = StreamSource(name="Channel", id="ss-1")
        repository.stream_sources[stream_source.id] = stream_source
        use_case = GetStreamSourceDetailsUseCase(repository)

        self.assertIs(use_case.execute("ss-1"), stream_source)
        self.assertIsNone(use_case.execute("missing"))


class StreamSourceUseCaseTests(unittest.TestCase):
    def setUp(self):
        self.repository = StreamSourceRepositoryStub()

    def test_refactored_stream_source_create_page_loads_type_choices(self):
        import server as server_refactor

        server_refactor.app.config.update(TESTING=True)
        playlist = Playlist(name="Playlist", streamSourceIds=[], id="playlist-source")
        playlist_repository = PlaylistRepositoryStub()
        playlist_repository.playlists[playlist.id] = playlist
        server_refactor.getPlaylistUseCase = GetPlaylistUseCase(playlist_repository)

        with server_refactor.app.test_client() as client:
            response = client.get(f"/streamSources/create/{playlist.id}")

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Type", response.data)

    def test_create_saves_stream_source_through_repository(self):
        use_case = CreateStreamSourceUseCase(self.repository)

        source = use_case.execute(
            name="Channel",
            uri="https://example.com/channel",
            is_web=True,
            stream_source_type_id=2,
            enable_fetch=True,
            background_content=True,
            always_download=True,
        )

        self.assertIs(self.repository.saved[0], source)
        self.assertEqual(source.name, "Channel")
        self.assertEqual(source.streamSourceTypeId, 2)
        self.assertTrue(source.enableFetch)
        self.assertTrue(source.backgroundContent)
        self.assertTrue(source.alwaysDownload)

    def test_create_normalizes_name_and_string_type_id_and_accepts_empty_uri(self):
        source = CreateStreamSourceUseCase(self.repository).execute(
            name="  Channel  ",
            uri="  ",
            is_web=False,
            stream_source_type_id="2",
        )

        self.assertEqual(source.name, "Channel")
        self.assertEqual(source.uri, "")
        self.assertEqual(source.streamSourceTypeId, 2)

    def test_create_rejects_missing_or_oversized_name(self):
        use_case = CreateStreamSourceUseCase(self.repository)

        for name in (None, "   ", "n" * 201):
            with self.subTest(name=name):
                with self.assertRaises(StreamSourceError):
                    use_case.execute(name, "", False)

        self.assertEqual(self.repository.saved, [])

    def test_create_rejects_oversized_uri_and_unknown_type_id(self):
        use_case = CreateStreamSourceUseCase(self.repository)

        with self.assertRaisesRegex(StreamSourceError, "URI cannot exceed"):
            use_case.execute("Channel", "u" * 201, False)
        with self.assertRaisesRegex(StreamSourceError, "not supported"):
            use_case.execute("Channel", "", False, stream_source_type_id=999)
        with self.assertRaisesRegex(StreamSourceError, "valid type number"):
            use_case.execute("Channel", "", False, stream_source_type_id="unknown")

        self.assertEqual(self.repository.saved, [])

    def test_update_changes_requested_fields_and_saves(self):
        existing = StreamSource(name="Before", uri="https://example.com/channel", id="ss-1")
        self.repository.stream_sources["ss-1"] = existing
        use_case = UpdateStreamSourceUseCase(self.repository)

        result = use_case.execute("ss-1", name="After", enable_fetch=False)

        self.assertIs(result, existing)
        self.assertEqual(existing.name, "After")
        self.assertEqual(existing.uri, "https://example.com/channel")
        self.assertFalse(existing.enableFetch)
        self.assertIs(self.repository.saved[-1], existing)

    def test_update_normalizes_type_id_and_persists_background_flags(self):
        existing = StreamSource(name="Before", id="ss-flags")
        self.repository.stream_sources[existing.id] = existing
        use_case = UpdateStreamSourceUseCase(self.repository)

        result = use_case.execute(
            existing.id,
            stream_source_type_id="2",
            background_content=True,
            always_download=True,
        )

        self.assertIs(result, existing)
        self.assertEqual(existing.streamSourceTypeId, 2)
        self.assertTrue(existing.backgroundContent)
        self.assertTrue(existing.alwaysDownload)
        self.assertIs(self.repository.saved[-1], existing)

    def test_update_rejects_invalid_type_id_without_mutating_source(self):
        existing = StreamSource(name="Before", streamSourceTypeId=2, id="ss-invalid-type")
        self.repository.stream_sources[existing.id] = existing

        with self.assertRaisesRegex(StreamSourceError, "not supported"):
            UpdateStreamSourceUseCase(self.repository).execute(
                existing.id,
                name="After",
                stream_source_type_id="999",
            )

        self.assertEqual(existing.name, "Before")
        self.assertEqual(existing.streamSourceTypeId, 2)
        self.assertEqual(self.repository.saved, [])

    def test_update_missing_stream_source_raises_domain_error(self):
        use_case = UpdateStreamSourceUseCase(self.repository)

        with self.assertRaisesRegex(StreamSourceError, "ss-missing"):
            use_case.execute("ss-missing", name="After")

    def test_delete_existing_stream_source_delegates_to_repository(self):
        self.repository.stream_sources["ss-1"] = StreamSource(id="ss-1")
        use_case = DeleteStreamSourceUseCase(self.repository)

        use_case.execute("ss-1")

        self.assertEqual(self.repository.deleted, ["ss-1"])

    def test_delete_missing_stream_source_raises_domain_error(self):
        use_case = DeleteStreamSourceUseCase(self.repository)

        with self.assertRaisesRegex(StreamSourceError, "ss-missing"):
            use_case.execute("ss-missing")


class PlaylistDetailsUseCaseTests(unittest.TestCase):
    def test_details_resolve_playlist_ids_in_order_and_skip_missing_entities(self):
        playlist_repository = PlaylistRepositoryStub()
        queue_stream_repository = QueueStreamRepositoryStub()
        stream_source_repository = StreamSourceRepositoryStub()
        playlist = Playlist(
            name="Test playlist",
            streamIds=["qs-2", "qs-1", "qs-missing"],
            streamSourceIds=["ss-1", "ss-missing"],
            id="playlist-1",
        )
        playlist_repository.playlists[playlist.id] = playlist
        queue_stream_repository.queue_streams["qs-1"] = QueueStream(name="First", id="qs-1")
        queue_stream_repository.queue_streams["qs-2"] = QueueStream(name="Second", id="qs-2")
        stream_source_repository.stream_sources["ss-1"] = StreamSource(name="Source", id="ss-1")
        use_case = GetPlaylistDetailsUseCase(
            playlist_repository,
            queue_stream_repository,
            stream_source_repository,
        )

        result = use_case.execute("playlist-1")

        self.assertIs(result.playlist, playlist)
        self.assertEqual([stream.id for stream in result.queue_streams], ["qs-2", "qs-1"])
        self.assertEqual([source.id for source in result.stream_sources], ["ss-1"])

    def test_missing_playlist_returns_none(self):
        use_case = GetPlaylistDetailsUseCase(
            PlaylistRepositoryStub(),
            QueueStreamRepositoryStub(),
            StreamSourceRepositoryStub(),
        )

        self.assertIsNone(use_case.execute("playlist-missing"))


class PlaylistLifecycleUseCaseTests(unittest.TestCase):
    def setUp(self):
        self.repository = PlaylistRepositoryStub()
        self.queue_stream_repository = QueueStreamRepositoryStub()

    def test_create_saves_playlist_with_requested_settings(self):
        use_case = CreatePlaylistUseCase(self.repository)

        playlist = use_case.execute(
            name="Favorites",
            description="Saved videos",
            play_watched_streams=False,
            allow_duplicates=False,
            favorite=True,
            sort_order=3,
        )

        self.assertIs(self.repository.playlists[playlist.id], playlist)
        self.assertEqual(playlist.name, "Favorites")
        self.assertEqual(playlist.streamIds, [])
        self.assertEqual(playlist.streamSourceIds, [])

    def test_create_from_youtube_persists_playlist_and_video_streams(self):
        playlist_repository = PlaylistRepositoryStub()
        queue_stream_repository = QueueStreamRepositoryStub()
        provider = YoutubePlaylistProviderStub({
            "title": "Channel playlist",
            "thumbnail": "https://thumbs.example/playlist.jpg",
            "entries": [
                {"id": "video-1", "title": "First video", "thumbnail": "https://thumbs.example/1.jpg"},
                {"id": "video-2", "title": "Second video"},
                {"title": "Entry without ID"},
            ],
        })
        use_case = CreatePlaylistFromYoutubeUseCase(
            playlist_repository,
            queue_stream_repository,
            provider,
        )

        playlist = use_case.execute("https://youtube.com/playlist?list=test")

        self.assertEqual(playlist.name, "Channel playlist")
        self.assertEqual(playlist.thumbnailUrl, "https://thumbs.example/playlist.jpg")
        self.assertEqual(playlist.streamIds, ["queue-stream-1", "queue-stream-2"])
        self.assertEqual(len(queue_stream_repository.saved), 2)
        self.assertEqual(queue_stream_repository.saved[0].remoteId, "video-1")
        self.assertEqual(queue_stream_repository.saved[0].thumbnailUrl, "https://thumbs.example/1.jpg")
        self.assertEqual(queue_stream_repository.saved[1].thumbnailUrl, "https://i.ytimg.com/vi/video-2/hqdefault.jpg")

    def test_create_from_youtube_empty_playlist_saves_no_streams(self):
        playlist_repository = PlaylistRepositoryStub()
        queue_stream_repository = QueueStreamRepositoryStub()
        provider = YoutubePlaylistProviderStub({"title": "Empty playlist", "entries": []})
        use_case = CreatePlaylistFromYoutubeUseCase(
            playlist_repository,
            queue_stream_repository,
            provider,
        )

        playlist = use_case.execute("https://youtube.com/playlist?list=empty")

        self.assertEqual(playlist.name, "Empty playlist")
        self.assertEqual(playlist.streamIds, [])
        self.assertEqual(queue_stream_repository.saved, [])
        self.assertIs(playlist_repository.get_by_id(playlist.id), playlist)

    def test_create_from_youtube_provider_error_saves_nothing(self):
        class FailingProvider:
            def fetch_playlist(self, uri):
                raise RuntimeError("provider failed")

        playlist_repository = PlaylistRepositoryStub()
        queue_stream_repository = QueueStreamRepositoryStub()
        use_case = CreatePlaylistFromYoutubeUseCase(
            playlist_repository,
            queue_stream_repository,
            FailingProvider(),
        )

        with self.assertRaisesRegex(RuntimeError, "provider failed"):
            use_case.execute("https://youtube.com/playlist?list=failed")

        self.assertEqual(playlist_repository.get_all(), [])
        self.assertEqual(queue_stream_repository.saved, [])

    def test_update_changes_playlist_and_saves(self):
        existing = Playlist(name="Before", id="playlist-1")
        self.repository.playlists[existing.id] = existing
        use_case = UpdatePlaylistUseCase(self.repository)

        result = use_case.execute(
            "playlist-1",
            name="After",
            description="Updated",
            play_watched_streams=False,
            allow_duplicates=False,
            favorite=True,
            sort_order=4,
        )

        self.assertIs(result, existing)
        self.assertEqual(existing.name, "After")
        self.assertEqual(existing.description, "Updated")
        self.assertFalse(existing.playWatchedStreams)
        self.assertFalse(existing.allowDuplicates)
        self.assertTrue(existing.favorite)
        self.assertEqual(existing.sortOrder, 4)

    def test_update_missing_playlist_raises_domain_error(self):
        use_case = UpdatePlaylistUseCase(self.repository)

        with self.assertRaisesRegex(PlaylistNotFoundError, "playlist-missing"):
            use_case.execute("playlist-missing", name="After")

    def test_delete_existing_playlist_delegates_to_repository(self):
        playlist = Playlist(name="To delete", id="playlist-1")
        self.repository.playlists[playlist.id] = playlist
        use_case = DeletePlaylistUseCase(self.repository)

        use_case.execute("playlist-1")

        self.assertNotIn("playlist-1", self.repository.playlists)

    def test_delete_missing_playlist_raises_domain_error(self):
        use_case = DeletePlaylistUseCase(self.repository)

        with self.assertRaisesRegex(PlaylistNotFoundError, "playlist-missing"):
            use_case.execute("playlist-missing")

    def test_add_stream_to_playlist_appends_and_saves(self):
        playlist = Playlist(name="Favorites", streamIds=[], id="playlist-1")
        self.repository.playlists[playlist.id] = playlist
        use_case = AddStreamToPlaylistUseCase(self.repository, self.queue_stream_repository)

        result = use_case.execute("playlist-1", "qs-1")

        self.assertIs(result, playlist)
        self.assertEqual(playlist.streamIds, ["qs-1"])

    def test_add_duplicate_stream_raises_domain_error(self):
        playlist = Playlist(name="Favorites", streamIds=["qs-1"], id="playlist-1")
        self.repository.playlists[playlist.id] = playlist
        use_case = AddStreamToPlaylistUseCase(self.repository, self.queue_stream_repository)

        with self.assertRaisesRegex(DuplicateStreamError, "already in playlist"):
            use_case.execute("playlist-1", "qs-1")

    def test_add_stream_with_same_content_id_is_rejected_when_duplicates_disallowed(self):
        existing = QueueStream(name="Video", uri="https://example.test/a", remoteId="abc", id="qs-existing")
        candidate = QueueStream(name="Other title", uri="https://example.test/b", remoteId="abc", id="qs-candidate")
        self.queue_stream_repository.queue_streams[existing.id] = existing
        self.queue_stream_repository.queue_streams[candidate.id] = candidate
        playlist = Playlist(name="Favorites", streamIds=["qs-existing"], id="playlist-1", allowDuplicates=False)
        self.repository.playlists[playlist.id] = playlist
        use_case = AddStreamToPlaylistUseCase(self.repository, self.queue_stream_repository)

        with self.assertRaisesRegex(DuplicateStreamError, "Other title"):
            use_case.execute("playlist-1", "qs-candidate")
        self.assertEqual(playlist.streamIds, ["qs-existing"])

    def test_add_stream_with_same_title_but_different_content_is_allowed_when_duplicates_disallowed(self):
        existing = QueueStream(name="Video", uri="https://example.test/a", remoteId="abc", id="qs-existing")
        candidate = QueueStream(name="Video", uri="https://example.test/b", remoteId="xyz", id="qs-candidate")
        self.queue_stream_repository.queue_streams[existing.id] = existing
        self.queue_stream_repository.queue_streams[candidate.id] = candidate
        playlist = Playlist(name="Favorites", streamIds=["qs-existing"], id="playlist-1", allowDuplicates=False)
        self.repository.playlists[playlist.id] = playlist
        use_case = AddStreamToPlaylistUseCase(self.repository, self.queue_stream_repository)

        use_case.execute("playlist-1", "qs-candidate")

        self.assertEqual(playlist.streamIds, ["qs-existing", "qs-candidate"])

    def test_add_stream_matching_uri_is_allowed_when_duplicates_allowed(self):
        existing = QueueStream(name="Video", uri="https://example.test/a", id="qs-existing")
        candidate = QueueStream(name="Video", uri="https://example.test/a", id="qs-candidate")
        self.queue_stream_repository.queue_streams[existing.id] = existing
        self.queue_stream_repository.queue_streams[candidate.id] = candidate
        playlist = Playlist(name="Favorites", streamIds=["qs-existing"], id="playlist-1", allowDuplicates=True)
        self.repository.playlists[playlist.id] = playlist
        use_case = AddStreamToPlaylistUseCase(self.repository, self.queue_stream_repository)

        use_case.execute("playlist-1", "qs-candidate")

        self.assertEqual(playlist.streamIds, ["qs-existing", "qs-candidate"])

    def test_add_stream_to_missing_playlist_raises_domain_error(self):
        use_case = AddStreamToPlaylistUseCase(self.repository, self.queue_stream_repository)

        with self.assertRaisesRegex(PlaylistNotFoundError, "playlist-missing"):
            use_case.execute("playlist-missing", "qs-1")


class YoutubeProviderTests(unittest.TestCase):
    def test_fetch_channel_extracts_entries_without_mutating_sources(self):
        requests = []

        class FakeYoutubeDL:
            def __init__(self, options):
                requests.append({"options": options})

            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc_value, traceback):
                return False

            def extract_info(self, uri, download=False):
                requests[-1].update({"uri": uri, "download": download})
                return {
                    "channel_id": "channel-1",
                    "entries": [
                        {"id": "new-1", "title": "Newest", "thumbnail": "https://example.com/image.jpg"},
                        None,
                        {"id": "nested", "title": "Nested", "_type": "playlist"},
                        {"id": "missing-title"},
                        {"title": "Missing ID"},
                        {"id": "old-1", "title": "Older", "is_members_only": True},
                    ],
                }

        with patch("infrastructure.providers.youtube_provider.yt_dlp.YoutubeDL", FakeYoutubeDL):
            result = YoutubeProvider().fetch_channel("https://youtube.com/@channel/videos", 12)

        self.assertEqual(result["channel_id"], "channel-1")
        self.assertEqual(result["entries"], [
            {"id": "new-1", "title": "Newest", "thumbnail": "https://example.com/image.jpg", "is_members_only": False},
            {"id": "old-1", "title": "Older", "thumbnail": "https://i.ytimg.com/vi/old-1/hqdefault.jpg", "is_members_only": True},
        ])
        self.assertEqual(requests[0]["uri"], "https://youtube.com/@channel/videos")
        self.assertFalse(requests[0]["download"])
        self.assertTrue(requests[0]["options"]["extract_flat"])
        self.assertFalse(requests[0]["options"]["playlistreverse"])
        self.assertEqual(requests[0]["options"]["playlistend"], 12)
        self.assertTrue(callable(requests[0]["options"]["match_filter"]))

    def test_fetch_channel_rejects_invalid_batch_size(self):
        with self.assertRaisesRegex(ValueError, "Batch size"):
            YoutubeProvider().fetch_channel("https://youtube.com/@channel/videos", 0)

    def test_fetch_channel_refetches_videos_tab_when_handle_lists_tabs(self):
        requests = []

        class FakeYoutubeDL:
            def __init__(self, options):
                pass

            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc_value, traceback):
                return False

            def extract_info(self, uri, download=False):
                requests.append(uri)
                if uri.endswith("/videos"):
                    return {"channel_id": "channel-1", "entries": [{"id": "v1", "title": "Video"}]}
                return {"channel_id": "channel-1", "entries": [
                    {"id": "channel-1", "title": "Channel - Videos", "_type": "playlist"},
                    {"id": "channel-1", "title": "Channel - Shorts", "_type": "playlist"},
                ]}

        with patch("infrastructure.providers.youtube_provider.yt_dlp.YoutubeDL", FakeYoutubeDL):
            result = YoutubeProvider().fetch_channel("https://www.youtube.com/user/channel", 5)

        self.assertEqual(requests, [
            "https://www.youtube.com/user/channel",
            "https://www.youtube.com/channel/channel-1/videos",
        ])
        self.assertEqual([entry["id"] for entry in result["entries"]], ["v1"])

    def test_fetch_channel_handles_empty_results_and_propagates_extraction_errors(self):
        class FakeYoutubeDL:
            result = None
            error = None

            def __init__(self, options):
                pass

            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc_value, traceback):
                return False

            def extract_info(self, uri, download=False):
                if self.error:
                    raise self.error
                return self.result

        provider = YoutubeProvider()
        self.assertIsInstance(provider, YoutubeChannelFeedProvider)
        with patch("infrastructure.providers.youtube_provider.yt_dlp.YoutubeDL", FakeYoutubeDL):
            FakeYoutubeDL.result = {"channel_id": "channel-1", "entries": []}
            self.assertEqual(provider.fetch_channel("https://youtube.com/@channel/videos", 5), {
                "channel_id": "channel-1", "entries": []
            })
            FakeYoutubeDL.result = None
            with self.assertRaisesRegex(ValueError, "Could not retrieve"):
                provider.fetch_channel("https://youtube.com/@channel/videos", 5)
            FakeYoutubeDL.error = RuntimeError("extractor failed")
            with self.assertRaisesRegex(RuntimeError, "extractor failed"):
                provider.fetch_channel("https://youtube.com/@channel/videos", 5)

    def test_fetch_playlist_normalizes_flat_entries_without_download(self):
        class FakeYoutubeDL:
            def __init__(self, options):
                self.options = options
                self.options_seen = options

            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc_value, traceback):
                return False

            def extract_info(self, uri, download=False):
                self.uri = uri
                self.download = download
                return {
                    "title": "Playlist title",
                    "thumbnails": [
                        {"url": "https://thumbs.example/playlist-1600.jpg", "width": 1600, "height": 900},
                        {"url": "https://thumbs.example/playlist-1280.jpg", "width": 1280, "height": 720},
                    ],
                    "entries": [
                        {"id": "video-1", "title": "Video", "thumbnails": [
                            {"url": "https://thumbs.example/video-320.jpg", "width": 320, "height": 180},
                            {"url": "https://thumbs.example/video-1280.jpg", "width": 1280, "height": 720},
                            {"url": "https://thumbs.example/video-1920.jpg", "width": 1920, "height": 1080},
                        ]},
                        None,
                        {"title": "Missing ID"},
                    ],
                }

        with patch("infrastructure.providers.youtube_provider.yt_dlp.YoutubeDL", FakeYoutubeDL):
            playlist = YoutubeProvider().fetch_playlist("https://youtube.com/playlist?list=test")

        self.assertEqual(playlist["title"], "Playlist title")
        self.assertEqual(playlist["thumbnail"], "https://thumbs.example/playlist-1280.jpg")
        self.assertEqual(playlist["entries"], [
            {"id": "video-1", "title": "Video", "thumbnail": "https://thumbs.example/video-1280.jpg"}
        ])


class YoutubePlaylistProviderStub:
    def __init__(self, playlist_metadata):
        self.playlist_metadata = playlist_metadata
        self.requested_url = None

    def fetch_playlist(self, uri):
        self.requested_url = uri
        return self.playlist_metadata


class CompositionRootTests(unittest.TestCase):
    def test_injected_ports_and_provider_reach_playlist_import_use_case(self):
        playlist_repository = PlaylistRepositoryStub()
        queue_stream_repository = QueueStreamRepositoryStub()
        stream_source_repository = StreamSourceRepositoryStub()
        provider = YoutubePlaylistProviderStub({
            "title": "Composed playlist",
            "entries": [{"id": "video-1", "title": "Video"}],
        })
        composition_root = CompositionRoot(
            playlist_repository=playlist_repository,
            queue_stream_repository=queue_stream_repository,
            stream_source_repository=stream_source_repository,
            external_stream_provider=provider,
        )

        playlist = composition_root.create_playlist_from_youtube.execute("https://example.com/playlist")

        self.assertIs(composition_root.playlist_repository, playlist_repository)
        self.assertIs(composition_root.queue_stream_repository, queue_stream_repository)
        self.assertIs(composition_root.stream_source_repository, stream_source_repository)
        self.assertIs(composition_root.external_stream_provider, provider)
        self.assertEqual(playlist.name, "Composed playlist")
        self.assertEqual(len(playlist.streamIds), 1)
        self.assertIsInstance(composition_root.stream_download_provider, YtDlpStreamDownloadProvider)
        self.assertIsInstance(composition_root.playlist_fetch_provider, LegacyFetchServiceAdapter)

    def test_fetch_playlist_uses_new_sources_path_by_default(self):
        composition_root = CompositionRoot(
            playlist_repository=PlaylistRepositoryStub(),
            queue_stream_repository=QueueStreamRepositoryStub(),
            stream_source_repository=StreamSourceRepositoryStub(),
            external_stream_provider=YoutubePlaylistProviderStub({"entries": []}),
        )

        self.assertIsInstance(composition_root.fetch_playlist._playlist_fetch_provider, FetchPlaylistFromSourcesAdapter)


class MainRefactorTests(unittest.TestCase):
    def test_add_playlist_dispatch_uses_injected_composition_root(self):
        playlist_repository = PlaylistRepositoryStub()
        composition_root = CompositionRoot(
            playlist_repository=playlist_repository,
            queue_stream_repository=QueueStreamRepositoryStub(),
            stream_source_repository=StreamSourceRepositoryStub(),
            external_stream_provider=YoutubePlaylistProviderStub({"entries": []}),
        )
        settings = SimpleNamespace(watchedLogFilepath=None, debug=False, logDirPath=None, logLevel="ERROR", invalidLogLevel=None)
        main = MainRefactor(composition_root, settings)
        result = SimpleNamespace(
            commandHitValue=CommandHitValues.ADD_PLAYLIST,
            commandName="AddPlaylist",
            arguments={
                main.commands.entityNameArgumentName: "Hexagonal playlist",
                main.commands.playWatchedStreamsFlagName: False,
                main.commands.allowDuplicatesFlagName: False,
                main.commands.streamSourceIdsArgumentName: [],
            },
        )

        with patch("Main.printS"):
            main._dispatch(result, argumentor=None)

        playlists = playlist_repository.get_all()
        self.assertEqual(len(playlists), 1)
        self.assertEqual(playlists[0].name, "Hexagonal playlist")
        self.assertFalse(playlists[0].playWatchedStreams)
        self.assertFalse(playlists[0].allowDuplicates)

    def test_audio_only_download_flag_reaches_download_use_case(self):
        playlist_repository = PlaylistRepositoryStub()
        playlist = Playlist(name="Playlist", streamIds=[], id="playlist-audio")
        playlist_repository.playlists[playlist.id] = playlist
        composition_root = CompositionRoot(
            playlist_repository=playlist_repository,
            queue_stream_repository=QueueStreamRepositoryStub(),
            stream_source_repository=StreamSourceRepositoryStub(),
            external_stream_provider=YoutubePlaylistProviderStub({"entries": []}),
        )
        requests = []
        composition_root.download_playlist = SimpleNamespace(
            execute=lambda *args, **kwargs: (
                requests.append((args, kwargs))
                or SimpleNamespace(downloaded_count=0, skipped_count=0, failed_count=0)
            )
        )
        main = MainRefactor(composition_root, SimpleNamespace(watchedLogFilepath=None, debug=False, logDirPath=None, logLevel="ERROR", invalidLogLevel=None))
        arguments = {
            main.commands.playlistIdsArgumentName: [playlist.id],
            main.commands.directoryNameArgumentName: None,
            main.commands.startIndexArgumentName: 0,
            main.commands.endIndexArgumentName: None,
            main.commands.streamNameRegexArgumentName: None,
            main.commands.useIndexFlagName: False,
            main.commands.audioOnlyFlagName: True,
        }
        result = SimpleNamespace(
            commandHitValue=CommandHitValues.DOWNLOAD_PLAYLIST,
            commandName="DownloadPlaylist",
            arguments=arguments,
        )

        with patch("Main.printS"):
            main._dispatch(result, argumentor=None)

        self.assertEqual(requests, [((playlist.id,), {"audio_only": True})])


class YtDlpStreamDownloadProviderTests(unittest.TestCase):
    def test_downloads_to_playlist_directory_with_audio_or_video_format(self):
        class FakeYoutubeDL:
            calls = []

            def __init__(self, options):
                self.options = dict(options)

            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc_value, traceback):
                return False

            def extract_info(self, uri, download):
                self.calls.append((self.options, uri, download))
                if not download:
                    return {"title": "Video"}
                extension = "mp3" if self.options.get("postprocessors") else "mp4"
                return {
                    "filepath": self.options["outtmpl"].replace("%(ext)s", extension)
                }

        with tempfile.TemporaryDirectory(dir="tests") as storage_path:
            with patch(
                "infrastructure.providers.ytdlp_stream_download_provider.yt_dlp.YoutubeDL",
                FakeYoutubeDL,
            ), patch("infrastructure.providers.ytdlp_stream_download_provider.getDateTimeAsNumber", return_value=20261111123456):
                provider = YtDlpStreamDownloadProvider(storage_path)
                video_path = provider.download_stream(
                    "https://youtube.com/watch?v=video-1",
                    "My playlist",
                )
                audio_path = provider.download_stream(
                    "https://youtube.com/watch?v=video-2",
                    "My playlist",
                    audio_only=True,
                )

        video_options, video_uri, video_download = FakeYoutubeDL.calls[1]
        audio_options, audio_uri, audio_download = FakeYoutubeDL.calls[3]
        expected_directory = os.path.join(storage_path, "video", "My_playlist")
        self.assertEqual(video_path, os.path.join(expected_directory, "20261111123456_video.mp4"))
        self.assertEqual(audio_path, os.path.join(expected_directory, "20261111123456_Video.mp3"))
        self.assertEqual(video_uri, "https://youtube.com/watch?v=video-1")
        self.assertEqual(audio_uri, "https://youtube.com/watch?v=video-2")
        self.assertTrue(video_download)
        self.assertTrue(audio_download)
        self.assertEqual(video_options["format"], "bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best")
        self.assertEqual(audio_options["format"], "bestaudio[ext=m4a]/bestaudio[ext=webm]/bestaudio/best")
        self.assertNotIn("extractor_args", audio_options)
        self.assertEqual(video_options["noplaylist"], True)
        self.assertNotIn("postprocessors", video_options)
        self.assertEqual(audio_options["postprocessors"], [{
            "key": "FFmpegExtractAudio",
            "preferredcodec": "mp3",
            "preferredquality": "192",
        }])
        self.assertTrue(video_options["outtmpl"].startswith(expected_directory))

    def test_audio_only_preflight_requires_ffmpeg(self):
        provider = YtDlpStreamDownloadProvider(storage_path="tests")

        with patch("infrastructure.providers.ytdlp_stream_download_provider.shutil.which", return_value=None):
            with self.assertRaisesRegex(RuntimeError, "require FFmpeg"):
                provider.validate_options(audio_only=True)
            provider.validate_options(audio_only=False)


class BaseServiceRepositoryAdapterTests(unittest.TestCase):
    def test_youtube_playlist_import_links_streams_saved_by_json_repositories(self):
        provider = YoutubePlaylistProviderStub({
            "title": "Persisted playlist",
            "entries": [
                {"id": "video-one", "title": "One"},
                {"id": "video-two", "title": "Two"},
            ],
        })

        with tempfile.TemporaryDirectory(dir="tests") as storage_path:
            with patch("infrastructure.repositories.base_service_playlist_repository.Settings") as playlist_settings, \
                 patch("infrastructure.repositories.base_service_queue_stream_repository.Settings") as stream_settings:
                for settings in (playlist_settings, stream_settings):
                    settings.return_value.localStoragePath = storage_path
                    settings.return_value.debug = False
                playlist_repository = BaseServicePlaylistRepository()
                queue_stream_repository = BaseServiceQueueStreamRepository()

            use_case = CreatePlaylistFromYoutubeUseCase(
                playlist_repository,
                queue_stream_repository,
                provider,
            )
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                playlist = use_case.execute("https://youtube.com/playlist?list=integration")
                stored_playlist = playlist_repository.get_by_id(playlist.id)
                stored_streams = [
                    queue_stream_repository.get_by_id(stream_id)
                    for stream_id in stored_playlist.streamIds
                ]

        self.assertIsNotNone(playlist.id)
        self.assertEqual(len(stored_streams), 2)
        self.assertEqual([stream.remoteId for stream in stored_streams], ["video-one", "video-two"])

    def test_entity_repositories_support_create_read_update_and_soft_delete(self):
        repository_specs = [
            (
                "infrastructure.repositories.base_service_playlist_repository.Settings",
                BaseServicePlaylistRepository,
                Playlist(name="Playlist"),
                "Playlist",
            ),
            (
                "infrastructure.repositories.base_service_queue_stream_repository.Settings",
                BaseServiceQueueStreamRepository,
                QueueStream(name="Stream", uri="https://example.com/stream"),
                "Stream",
            ),
            (
                "infrastructure.repositories.base_service_stream_source_repository.Settings",
                BaseServiceStreamSourceRepository,
                StreamSource(
                    name="Source",
                    uri="https://example.com/source",
                    streamSourceTypeId=2,
                    backgroundContent=True,
                    alwaysDownload=True,
                ),
                "Source",
            ),
        ]

        with tempfile.TemporaryDirectory(dir="tests") as storage_path:
            for settings_path, repository_type, entity, initial_name in repository_specs:
                with self.subTest(entity=type(entity).__name__):
                    with patch(settings_path) as settings_class:
                        settings_class.return_value.localStoragePath = storage_path
                        settings_class.return_value.debug = False
                        repository = repository_type()

                    repository.save(entity)
                    self.assertTrue(entity.id)
                    self.assertEqual(repository.get_by_id(entity.id).name, initial_name)

                    entity.name = "Updated"
                    repository.save(entity)
                    self.assertEqual(repository.get_by_id(entity.id).name, "Updated")
                    all_entities = repository.get_all()
                    self.assertEqual(len(all_entities), 1)
                    self.assertEqual(all_entities[0].id, entity.id)
                    self.assertEqual(all_entities[0].name, "Updated")
                    if isinstance(entity, StreamSource):
                        self.assertEqual(all_entities[0].streamSourceTypeId, 2)
                        self.assertTrue(all_entities[0].backgroundContent)
                        self.assertTrue(all_entities[0].alwaysDownload)

                    repository.delete(entity.id)
                    self.assertIsNone(repository.get_by_id(entity.id))
                    self.assertEqual(repository.get_all(), [])
                    deleted_entities = repository.get_all(include_deleted=True)
                    self.assertEqual([deleted.id for deleted in deleted_entities], [entity.id])
                    repository.remove(entity.id, include_deleted=True)
                    self.assertEqual(repository.get_all(include_deleted=True), [])


class PlaylistLinkUseCaseTests(unittest.TestCase):
    def test_get_playlist_returns_entity_or_none(self):
        repository = PlaylistRepositoryStub()
        playlist = Playlist(name="Playlist", id="playlist-1")
        repository.playlists[playlist.id] = playlist
        use_case = GetPlaylistUseCase(repository)

        self.assertIs(use_case.execute(playlist.id), playlist)
        self.assertIsNone(use_case.execute("playlist-missing"))

    def test_add_stream_source_to_playlist_persists_source_id(self):
        repository = PlaylistRepositoryStub()
        playlist = Playlist(name="Playlist", streamSourceIds=[], id="playlist-1")
        repository.playlists[playlist.id] = playlist
        use_case = AddStreamSourceToPlaylistUseCase(repository)

        result = use_case.execute(playlist.id, "source-1")

        self.assertIs(result, playlist)
        self.assertEqual(playlist.streamSourceIds, ["source-1"])

    def test_add_stream_source_to_missing_playlist_raises_domain_error(self):
        use_case = AddStreamSourceToPlaylistUseCase(PlaylistRepositoryStub())

        with self.assertRaisesRegex(PlaylistNotFoundError, "playlist-missing"):
            use_case.execute("playlist-missing", "source-1")


class MediaUseCaseTests(unittest.TestCase):
    def test_fetch_playlist_forwards_requested_fetch_options(self):
        class FetchProviderStub:
            def __init__(self):
                self.request = None

            def fetch_playlist(self, playlist_id, batch_size, take_new_only):
                self.request = (playlist_id, batch_size, take_new_only)
                return []

        playlist_repository = PlaylistRepositoryStub()
        playlist = Playlist(name="Playlist", id="playlist-1")
        playlist_repository.playlists[playlist.id] = playlist
        provider = FetchProviderStub()
        use_case = FetchPlaylistUseCase(playlist_repository, provider)

        result = use_case.execute(playlist.id, batch_size=25, take_new_only=False)

        self.assertEqual(result, [])
        self.assertEqual(provider.request, (playlist.id, 25, False))

    def test_fetch_playlist_rejects_missing_playlist(self):
        use_case = FetchPlaylistUseCase(PlaylistRepositoryStub(), object())

        with self.assertRaisesRegex(PlaylistNotFoundError, "playlist-missing"):
            use_case.execute("playlist-missing", batch_size=10)

    def test_download_playlist_counts_successes_skips_and_failures(self):
        class DownloadProviderStub:
            def __init__(self):
                self.requests = []

            def download_stream(self, uri, playlist_name, audio_only, metadata=None):
                self.requests.append((uri, playlist_name, audio_only, metadata))
                if uri.endswith("fail"):
                    raise RuntimeError("download failed")
                return "downloaded.mp4"

            def validate_options(self, audio_only=False):
                return None

        playlist_repository = PlaylistRepositoryStub()
        queue_stream_repository = QueueStreamRepositoryStub()
        playlist = Playlist(
            name="Playlist",
            thumbnailUrl="https://thumbs.example/playlist.jpg",
            streamIds=["web-1", "local", "missing", "web-fail"],
            id="playlist-1",
        )
        playlist_repository.playlists[playlist.id] = playlist
        queue_stream_repository.queue_streams["web-1"] = QueueStream(
            name="Web", uri="https://youtube.com/watch?v=web", isWeb=True,
            thumbnailUrl="https://thumbs.example/video.jpg", id="web-1"
        )
        queue_stream_repository.queue_streams["local"] = QueueStream(
            name="Local", uri="C:/media/local.mp4", isWeb=False, id="local"
        )
        queue_stream_repository.queue_streams["web-fail"] = QueueStream(
            name="Failed", uri="https://youtu.be/fail", isWeb=True, id="web-fail"
        )
        provider = DownloadProviderStub()
        use_case = DownloadPlaylistUseCase(playlist_repository, queue_stream_repository, provider)

        result = use_case.execute(
            playlist.id,
            audio_only=True,
            album="Custom album",
            artist="Artist",
            year="2024",
            genre="Jazz",
        )

        self.assertEqual(result.downloaded_count, 1)
        self.assertEqual(result.skipped_count, 2)
        self.assertEqual(result.failed_count, 1)
        first_metadata = provider.requests[0][3]
        failed_metadata = provider.requests[1][3]
        self.assertEqual(provider.requests[0][:3], ("https://youtube.com/watch?v=web", "Playlist", True))
        self.assertEqual(provider.requests[1][:3], ("https://youtu.be/fail", "Playlist", True))
        self.assertEqual(
            (first_metadata.title, first_metadata.album, first_metadata.artist,
             first_metadata.year, first_metadata.genre, first_metadata.track_number,
             first_metadata.track_total),
            ("Web", "Custom album", "Artist", "2024", "Jazz", 1, 4),
        )
        self.assertEqual(failed_metadata.track_number, 4)
        self.assertEqual(result.failed_streams[0]["streamId"], "web-fail")
        self.assertEqual(result.failed_streams[0]["name"], "Failed")
        self.assertEqual(result.failed_streams[0]["reason"], "download failed")
        self.assertEqual(first_metadata.playlist_thumbnail_url, "https://thumbs.example/playlist.jpg")
        self.assertEqual(first_metadata.video_thumbnail_url, "https://thumbs.example/video.jpg")

    def test_download_playlist_continues_after_track_failure_and_reports_details(self):
        class DownloadProviderStub:
            def __init__(self):
                self.requests = []

            def download_stream(self, uri, playlist_name, audio_only, metadata=None):
                self.requests.append((uri, metadata))
                if uri.endswith("fail"):
                    raise RuntimeError("HTTP 403 Forbidden")
                return "downloaded.mp3"

            def validate_options(self, audio_only=False):
                return None

        playlist_repository = PlaylistRepositoryStub()
        queue_stream_repository = QueueStreamRepositoryStub()
        playlist = Playlist(name="Continuation", streamIds=["first", "fail", "later"], id="playlist-continuation")
        playlist_repository.playlists[playlist.id] = playlist
        queue_stream_repository.queue_streams["first"] = QueueStream(name="First", uri="https://youtube.com/watch?v=first", isWeb=True, id="first")
        queue_stream_repository.queue_streams["fail"] = QueueStream(name="Restricted", uri="https://youtube.com/watch?v=fail", isWeb=True, id="fail")
        queue_stream_repository.queue_streams["later"] = QueueStream(name="Later", uri="https://youtube.com/watch?v=later", isWeb=True, id="later")

        use_case = DownloadPlaylistUseCase(
            playlist_repository,
            queue_stream_repository,
            DownloadProviderStub(),
        )
        result = use_case.execute(playlist.id, audio_only=True)

        self.assertEqual(result.downloaded_count, 2)
        self.assertEqual(result.failed_count, 1)
        self.assertEqual(result.failed_streams[0]["streamId"], "fail")
        self.assertEqual(result.failed_streams[0]["name"], "Restricted")
        self.assertEqual(result.failed_streams[0]["reason"], "HTTP 403 Forbidden")

    def test_audio_only_rejects_non_youtube_web_stream_before_any_download(self):
        class DownloadProviderStub:
            def __init__(self):
                self.requests = []

            def validate_options(self, audio_only=False):
                return None

            def download_stream(self, *args, **kwargs):
                self.requests.append((args, kwargs))
                return "downloaded.mp3"

        playlist_repository = PlaylistRepositoryStub()
        queue_stream_repository = QueueStreamRepositoryStub()
        playlist = Playlist(name="Mixed", streamIds=["youtube", "odysee"], id="playlist-mixed")
        playlist_repository.playlists[playlist.id] = playlist
        queue_stream_repository.queue_streams["youtube"] = QueueStream(
            name="YouTube", uri="https://youtube.com/watch?v=video", isWeb=True, id="youtube"
        )
        queue_stream_repository.queue_streams["odysee"] = QueueStream(
            name="Odysee", uri="https://odysee.com/@channel/video", isWeb=True, id="odysee"
        )
        provider = DownloadProviderStub()
        use_case = DownloadPlaylistUseCase(playlist_repository, queue_stream_repository, provider)

        with self.assertRaisesRegex(ValueError, "YouTube QueueStreams only"):
            use_case.execute(playlist.id, audio_only=True)

        self.assertEqual(provider.requests, [])

    def test_refactored_fetch_route_dispatches_fetch_use_case(self):
        import server as server_refactor

        class ImmediateThread:
            def __init__(self, target, daemon):
                self.target = target

            def start(self):
                self.target()

        playlist = Playlist(name="Fetch", id="playlist-fetch")
        repository = PlaylistRepositoryStub()
        repository.playlists[playlist.id] = playlist
        requests = []
        server_refactor.getPlaylistUseCase = GetPlaylistUseCase(repository)
        server_refactor.fetchPlaylistUseCase = SimpleNamespace(
            execute=lambda *args, **kwargs: requests.append((args, kwargs)) or [QueueStream(), QueueStream()]
        )
        server_refactor.app.config.update(TESTING=True, WTF_CSRF_ENABLED=False)

        with patch.object(server_refactor.threading, "Thread", ImmediateThread):
            with patch.object(server_refactor.settings, "fetchLimitSingleSource", 19):
                with server_refactor.app.test_client() as client:
                    response = client.post(f"/fetch/{playlist.id}")
                    task_id = response.json["taskId"]
                    status_response = client.get(f"/fetch/tasks/{task_id}")

        self.assertEqual(response.status_code, 202)
        self.assertFalse(response.json["alreadyRunning"])
        self.assertEqual(status_response.json["status"], "completed")
        self.assertEqual(status_response.json["resultCount"], 2)
        self.assertEqual(requests, [((playlist.id, 19), {"take_new_only": True})])

    def test_fetch_can_start_with_fresh_csrf_token_after_page_token_expires(self):
        import server

        class ImmediateThread:
            def __init__(self, target, daemon):
                self.target = target

            def start(self):
                self.target()

        playlist = Playlist(name="Fetch", streamIds=[], streamSourceIds=[], id="playlist-csrf")
        details = SimpleNamespace(playlist=playlist, queue_streams=[], stream_sources=[])
        with patch.dict(server.app.config, {"TESTING": True, "WTF_CSRF_ENABLED": True}), \
             patch.object(server, "getPlaylistUseCase", SimpleNamespace(execute=lambda playlist_id: playlist)), \
             patch.object(server, "getPlaylistDetailsUseCase", SimpleNamespace(execute=lambda playlist_id: details)), \
             patch.object(server, "fetchPlaylistUseCase", SimpleNamespace(execute=lambda *args, **kwargs: [])), \
             patch.object(server, "fetchTasks", {}), \
             patch.object(server, "activeFetchTasks", {}), \
             patch.object(server.threading, "Thread", ImmediateThread):
            with server.app.test_client() as client:
                page = client.get(f"/playlists/{playlist.id}").get_data(as_text=True)
                page_token = page.split('data-csrf-token="', 1)[1].split('"', 1)[0]
                with patch.dict(server.app.config, {"WTF_CSRF_TIME_LIMIT": -1}):
                    expired_response = client.post(f"/fetch/{playlist.id}", headers={"X-CSRFToken": page_token})

                self.assertEqual(expired_response.status_code, 400)
                token_response = client.get("/fetch/csrf-token")
                self.assertEqual(token_response.status_code, 200)
                self.assertEqual(token_response.headers["Cache-Control"], "no-store")
                fresh_response = client.post(
                    f"/fetch/{playlist.id}",
                    headers={"X-CSRFToken": token_response.json["csrfToken"]},
                )
                second_token_response = client.get("/fetch/csrf-token")
                second_response = client.post(
                    f"/fetch/{playlist.id}",
                    headers={"X-CSRFToken": second_token_response.json["csrfToken"]},
                )

        self.assertEqual(fresh_response.status_code, 202)
        self.assertIn("taskId", fresh_response.json)
        self.assertEqual(second_response.status_code, 202)
        self.assertNotEqual(second_response.json["taskId"], fresh_response.json["taskId"])

    def test_refactored_fetch_route_reports_pending_and_prevents_duplicate_starts(self):
        import server as server_refactor

        class DeferredThread:
            started = []

            def __init__(self, target, daemon):
                self.target = target

            def start(self):
                self.started.append(self.target)

        playlist = Playlist(name="Pending fetch", id="playlist-fetch-pending")
        repository = PlaylistRepositoryStub()
        repository.playlists[playlist.id] = playlist
        server_refactor.getPlaylistUseCase = GetPlaylistUseCase(repository)
        server_refactor.fetchPlaylistUseCase = SimpleNamespace(execute=lambda *args, **kwargs: [])
        server_refactor.app.config.update(TESTING=True, WTF_CSRF_ENABLED=False)

        with patch.object(server_refactor, "fetchTasks", {}), \
             patch.object(server_refactor, "activeFetchTasks", {}), \
             patch.object(server_refactor, "fetchTasksLock", server_refactor.threading.Lock()), \
             patch.object(server_refactor.threading, "Thread", DeferredThread):
            with server_refactor.app.test_client() as client:
                first_response = client.post(f"/fetch/{playlist.id}")
                task_id = first_response.json["taskId"]
                duplicate_response = client.post(f"/fetch/{playlist.id}")
                status_response = client.get(f"/fetch/tasks/{task_id}")

        self.assertEqual(first_response.status_code, 202)
        self.assertTrue(duplicate_response.json["alreadyRunning"])
        self.assertEqual(duplicate_response.json["taskId"], task_id)
        self.assertEqual(status_response.json["status"], "pending")
        self.assertEqual(len(DeferredThread.started), 1)

    def test_refactored_fetch_route_captures_worker_failure(self):
        import server as server_refactor

        class ImmediateThread:
            def __init__(self, target, daemon):
                self.target = target

            def start(self):
                self.target()

        playlist = Playlist(name="Failed fetch", id="playlist-fetch-failed")
        repository = PlaylistRepositoryStub()
        repository.playlists[playlist.id] = playlist
        server_refactor.getPlaylistUseCase = GetPlaylistUseCase(repository)
        server_refactor.fetchPlaylistUseCase = SimpleNamespace(
            execute=lambda *args, **kwargs: (_ for _ in ()).throw(RuntimeError("provider unavailable"))
        )
        server_refactor.app.config.update(TESTING=True, WTF_CSRF_ENABLED=False)

        with patch.object(server_refactor, "fetchTasks", {}), \
             patch.object(server_refactor, "activeFetchTasks", {}), \
             patch.object(server_refactor, "fetchTasksLock", server_refactor.threading.Lock()), \
             patch.object(server_refactor.threading, "Thread", ImmediateThread), \
             patch.object(server_refactor.app.logger, "exception") as log_exception:
            with server_refactor.app.test_client() as client:
                response = client.post(f"/fetch/{playlist.id}")
                status_response = client.get(f"/fetch/tasks/{response.json['taskId']}")

        self.assertEqual(response.status_code, 202)
        self.assertEqual(status_response.json["status"], "failed")
        self.assertEqual(status_response.json["error"], "provider unavailable")
        log_exception.assert_called_once_with("Background playlist fetch failed")

    def test_refactored_fetch_status_expires_finished_tasks_and_keeps_running_tasks(self):
        import server as server_refactor

        finished_tasks = {
            "expired-task": {
                "playlistId": "playlist-expired",
                "status": "completed",
                "resultCount": 3,
                "error": None,
                "finishedAt": 100,
            },
            "running-task": {
                "playlistId": "playlist-running",
                "status": "running",
                "resultCount": None,
                "error": None,
                "finishedAt": None,
            },
        }
        active_tasks = {
            "playlist-expired": "expired-task",
            "playlist-running": "running-task",
        }
        server_refactor.app.config.update(TESTING=True)

        with patch.object(server_refactor, "fetchTasks", finished_tasks), \
             patch.object(server_refactor, "activeFetchTasks", active_tasks), \
             patch.object(server_refactor, "fetchTasksLock", server_refactor.threading.Lock()), \
             patch.object(server_refactor, "fetchTaskRetentionSeconds", 5), \
             patch.object(server_refactor.time, "time", return_value=106):
            with server_refactor.app.test_client() as client:
                expired_response = client.get("/fetch/tasks/expired-task")
                running_response = client.get("/fetch/tasks/running-task")

        self.assertEqual(expired_response.status_code, 404)
        self.assertEqual(running_response.status_code, 200)
        self.assertEqual(running_response.json["status"], "running")
        self.assertNotIn("expired-task", finished_tasks)
        self.assertNotIn("playlist-expired", active_tasks)
        self.assertIn("running-task", finished_tasks)
        self.assertEqual(active_tasks["playlist-running"], "running-task")

    def test_refactored_download_route_dispatches_audio_only_option(self):
        import server as server_refactor

        class ImmediateThread:
            def __init__(self, target, daemon):
                self.target = target

            def start(self):
                self.target()

        playlist = Playlist(name="Download", id="playlist-download")
        repository = PlaylistRepositoryStub()
        repository.playlists[playlist.id] = playlist
        requests = []
        server_refactor.getPlaylistUseCase = GetPlaylistUseCase(repository)
        server_refactor.downloadPlaylistUseCase = SimpleNamespace(
            validate_playlist_options=lambda playlist_id, audio_only=False: None,
            execute=lambda *args, **kwargs: (requests.append((args, kwargs)) or SimpleNamespace(
                downloaded_count=1,
                skipped_count=0,
                failed_count=0,
                failed_streams=(),
            ))
        )
        server_refactor.app.config.update(TESTING=True, WTF_CSRF_ENABLED=False)

        with patch.object(server_refactor, "downloadTasks", {}), \
             patch.object(server_refactor, "activeDownloadTasks", {}), \
             patch.object(server_refactor.threading, "Thread", ImmediateThread):
            with server_refactor.app.test_client() as client:
                response = client.get(f"/download/{playlist.id}", query_string={
                    "audioOnly": "true",
                    "album": "Selected album",
                    "artist": "Selected artist",
                    "year": "2020",
                    "genre": "Jazz",
                }, headers={"Referer": "/playlists/create"})
                task_id = response.headers["Location"].split("downloadTask=", 1)[1]
                status_response = client.get(f"/download/tasks/{task_id}")

        self.assertEqual(response.status_code, 303)
        self.assertTrue(response.headers["Location"].startswith(f"/playlists/{playlist.id}?downloadTask="))
        self.assertEqual(status_response.status_code, 200)
        self.assertEqual(status_response.json["status"], "completed")
        self.assertEqual(requests, [((playlist.id,), {
            "audio_only": True,
            "album": "Selected album",
            "artist": "Selected artist",
            "year": "2020",
            "genre": "Jazz",
        })])

    def test_refactored_download_route_warns_before_starting_thread_without_ffmpeg(self):
        import server as server_refactor

        playlist = Playlist(name="Download", id="playlist-no-ffmpeg")
        repository = PlaylistRepositoryStub()
        repository.playlists[playlist.id] = playlist
        server_refactor.getPlaylistUseCase = GetPlaylistUseCase(repository)

        def reject_audio_only(audio_only=False):
            if audio_only:
                raise RuntimeError("Audio-only MP3 downloads require FFmpeg.")

        server_refactor.downloadPlaylistUseCase = SimpleNamespace(
            validate_playlist_options=lambda playlist_id, audio_only=False: reject_audio_only(audio_only),
            execute=lambda *args, **kwargs: self.fail("Download must not start"),
        )
        server_refactor.app.config.update(TESTING=True)

        with patch.object(
            server_refactor.threading,
            "Thread",
            side_effect=AssertionError("Background thread must not start"),
        ):
            with server_refactor.app.test_client() as client:
                response = client.get(
                    f"/download/{playlist.id}?audioOnly=true",
                    headers={"Referer": "/playlists/create"},
                )
                with client.session_transaction() as session:
                    messages = session.get("_flashes", [])

        self.assertEqual(response.status_code, 303)
        self.assertEqual(response.headers["Location"], f"/playlists/{playlist.id}")
        self.assertTrue(any("require FFmpeg" in message for category, message in messages))

    def test_refactored_download_route_blocks_non_youtube_audio_before_thread(self):
        import server

        playlist_repository = PlaylistRepositoryStub()
        queue_stream_repository = QueueStreamRepositoryStub()
        playlist = Playlist(
            name="Mixed playlist",
            streamIds=["youtube", "odysee"],
            id="playlist-mixed-download",
        )
        playlist_repository.playlists[playlist.id] = playlist
        queue_stream_repository.queue_streams["youtube"] = QueueStream(
            name="YouTube",
            uri="https://youtube.com/watch?v=video123",
            isWeb=True,
            id="youtube",
        )
        queue_stream_repository.queue_streams["odysee"] = QueueStream(
            name="Odysee",
            uri="https://odysee.com/@channel/video",
            isWeb=True,
            id="odysee",
        )
        server.getPlaylistUseCase = GetPlaylistUseCase(playlist_repository)
        server.downloadPlaylistUseCase = DownloadPlaylistUseCase(
            playlist_repository,
            queue_stream_repository,
            SimpleNamespace(validate_options=lambda audio_only=False: None),
        )
        server.app.config.update(TESTING=True)

        with patch.object(
            server.threading,
            "Thread",
            side_effect=AssertionError("Background thread must not start"),
        ):
            with server.app.test_client() as client:
                response = client.get(
                    f"/download/{playlist.id}?audioOnly=true",
                    headers={"Referer": "/playlists/create"},
                )
                with client.session_transaction() as session:
                    messages = session.get("_flashes", [])

        self.assertEqual(response.status_code, 303)
        self.assertEqual(response.headers["Location"], f"/playlists/{playlist.id}")
        self.assertTrue(any("YouTube QueueStreams only" in message for category, message in messages))


class ChannelFeedStub(YoutubeChannelFeedProvider):
    def __init__(self):
        self.results = {}

    def fetch_channel(self, uri, batch_size):
        result = self.results[uri]
        if isinstance(result, Exception):
            raise result
        return result


class OdyseeFeedStub(OdyseeChannelFeedProvider):
    def __init__(self):
        self.results = {}
        self.calls = []

    def fetch_channel(self, uri):
        self.calls.append(uri)
        result = self.results[uri]
        if isinstance(result, Exception):
            raise result
        return result


class StreamDownloadStub(StreamDownloadProvider):
    def __init__(self):
        self.uris = []

    def validate_options(self, audio_only=False):
        pass

    def download_stream(self, uri, playlist_name, audio_only=False, metadata=None):
        self.uris.append(uri)
        return f"/downloads/{uri}"


def feed_entry(remote_id, members_only=False):
    return {"id": remote_id, "title": f"Title {remote_id}", "thumbnail": None, "is_members_only": members_only}


class FetchPlaylistFromSourcesUseCaseTests(unittest.TestCase):
    def setUp(self):
        self.playlists = PlaylistRepositoryStub()
        self.queue_streams = QueueStreamRepositoryStub()
        self.sources = StreamSourceRepositoryStub()
        self.feed = ChannelFeedStub()
        self.odysee_feed = OdyseeFeedStub()
        self.downloads = StreamDownloadStub()

    def build(self):
        return FetchPlaylistFromSourcesUseCase(
            self.playlists, self.queue_streams, self.sources, self.feed, self.odysee_feed, self.downloads,
        )

    def add_odysee_source(self, source_id, uri="https://odysee.com/@channel:1", **overrides):
        return self.add_source(source_id, uri=uri, streamSourceTypeId=StreamSourceType.ODYSEE.value, **overrides)

    def odysee_entry(self, remote_id, title=None):
        return {
            "id": remote_id,
            "title": title or f"Title {remote_id}",
            "link": f"https://odysee.com/@channel:1/{remote_id}",
            "thumbnail": f"https://thumbs/{remote_id}.jpg",
        }

    def add_source(self, source_id, uri="https://www.youtube.com/@channel", **overrides):
        options = {
            "name": f"Source {source_id}",
            "uri": uri,
            "isWeb": True,
            "streamSourceTypeId": StreamSourceType.YOUTUBE.value,
            "enableFetch": True,
            "id": source_id,
        }
        options.update(overrides)
        source = StreamSource(**options)
        self.sources.stream_sources[source_id] = source
        return source

    def add_playlist(self, source_ids, allow_duplicates=True):
        playlist = Playlist(name="Fetch", streamIds=[], streamSourceIds=list(source_ids),
                            allowDuplicates=allow_duplicates, id="playlist-fetch")
        self.playlists.playlists[playlist.id] = playlist
        return playlist

    def test_adds_new_streams_oldest_first_and_stops_at_known_id(self):
        source = self.add_source("source-1", lastFetchedIds=["v1"])
        self.feed.results[source.uri] = {"channel_id": "UC1", "entries": [feed_entry("v3"), feed_entry("v2"), feed_entry("v1")]}
        playlist = self.add_playlist([source.id])

        result = self.build().execute(playlist.id, batch_size=10, take_new_only=True)

        self.assertEqual([stream.remoteId for stream in result], ["v2", "v3"])
        self.assertEqual(playlist.streamIds, [stream.id for stream in result])
        self.assertEqual(source.remoteId, "UC1")
        self.assertEqual(source.uri, "https://www.youtube.com/channel/UC1/videos")
        self.assertEqual(source.lastFetchedIds, ["v1", "v2", "v3"])
        self.assertIsNotNone(source.lastSuccessfulFetched)

    def test_logs_warning_when_source_returns_no_videos(self):
        source = self.add_source("source-1")
        self.feed.results[source.uri] = {"channel_id": "UC1", "entries": []}
        playlist = self.add_playlist([source.id])

        with self.assertLogs(level="WARNING") as logs:
            result = self.build().execute(playlist.id, batch_size=10, take_new_only=True)

        self.assertEqual(result, [])
        self.assertTrue(any("returned no videos" in line for line in logs.output))

    def test_skips_missing_disabled_and_failing_sources_without_cursor_change(self):
        disabled = self.add_source("disabled", enableFetch=False)
        failing = self.add_source("failing", uri="https://www.youtube.com/@failing", lastFetchedIds=["old"])
        healthy = self.add_source("healthy", uri="https://www.youtube.com/@healthy")
        self.feed.results[failing.uri] = RuntimeError("network down")
        self.feed.results[healthy.uri] = {"channel_id": "UC2", "entries": [feed_entry("h1")]}
        playlist = self.add_playlist(["missing", disabled.id, failing.id, healthy.id])

        result = self.build().execute(playlist.id, batch_size=10, take_new_only=False)

        self.assertEqual([stream.remoteId for stream in result], ["h1"])
        self.assertEqual(failing.lastFetchedIds, ["old"])
        self.assertIsNone(failing.lastFetched)
        self.assertIsNotNone(healthy.lastFetched)

    def test_applies_duplicate_policy_and_members_only_filter(self):
        existing = QueueStream(name="Title v1", uri="https://www.youtube.com/watch?v=v1", isWeb=True, id="queue-existing")
        self.queue_streams.queue_streams[existing.id] = existing
        source = self.add_source("source-1")
        self.feed.results[source.uri] = {
            "channel_id": None,
            "entries": [feed_entry("v2"), feed_entry("v1"), feed_entry("m1", members_only=True)],
        }
        playlist = self.add_playlist([source.id], allow_duplicates=False)
        playlist.streamIds = [existing.id]

        result = self.build().execute(playlist.id, batch_size=10, take_new_only=False)

        self.assertEqual([stream.remoteId for stream in result], ["v2"])
        self.assertEqual(playlist.streamIds, [existing.id, result[0].id])

    def test_premium_subscriber_source_keeps_members_only_streams(self):
        source = self.add_source("source-1", premiumSubscriber=True)
        self.feed.results[source.uri] = {"channel_id": None, "entries": [feed_entry("m1", members_only=True)]}
        playlist = self.add_playlist([source.id])

        result = self.build().execute(playlist.id, batch_size=10, take_new_only=False)

        self.assertEqual([stream.remoteId for stream in result], ["m1"])

    def test_downloads_every_fetched_stream_for_always_download_sources(self):
        source = self.add_source("source-1", alwaysDownload=True)
        self.feed.results[source.uri] = {"channel_id": "UC3", "entries": [feed_entry("a2"), feed_entry("a1")]}
        playlist = self.add_playlist([source.id])

        result = self.build().execute(playlist.id, batch_size=10, take_new_only=False)

        self.assertEqual(len(result), 2)
        self.assertEqual(self.downloads.uris, [stream.uri for stream in result])

    def test_duplicates_within_one_batch_are_dropped_and_not_downloaded(self):
        source = self.add_source("source-1", alwaysDownload=True)
        self.feed.results[source.uri] = {
            "channel_id": "UC4",
            "entries": [feed_entry("b2"), feed_entry("b1"), feed_entry("b2")],
        }
        playlist = self.add_playlist([source.id], allow_duplicates=False)

        result = self.build().execute(playlist.id, batch_size=10, take_new_only=False)

        self.assertEqual([stream.remoteId for stream in result], ["b2", "b1"])
        self.assertEqual(playlist.streamIds, [stream.id for stream in result])
        self.assertEqual(self.downloads.uris, [stream.uri for stream in result])

    def test_rejects_invalid_batch_size_and_missing_playlist(self):
        playlist = self.add_playlist([])

        with self.assertRaises(ValueError):
            self.build().execute(playlist.id, batch_size=0)
        with self.assertRaisesRegex(PlaylistNotFoundError, "playlist-missing"):
            self.build().execute("playlist-missing", batch_size=10)

    def test_odysee_adds_new_streams_oldest_first_and_stops_at_known_id(self):
        source = self.add_odysee_source("odysee-1", lastFetchedIds=["o1"])
        self.odysee_feed.results[source.uri] = [
            self.odysee_entry("o3"), self.odysee_entry("o2"), self.odysee_entry("o1"),
        ]
        playlist = self.add_playlist([source.id])

        result = self.build().execute(playlist.id, batch_size=10, take_new_only=True)

        self.assertEqual([stream.remoteId for stream in result], ["o2", "o3"])
        self.assertEqual([stream.uri for stream in result],
                         ["https://odysee.com/@channel:1/o2", "https://odysee.com/@channel:1/o3"])
        self.assertTrue(all(stream.isWeb and stream.streamSourceId == source.id for stream in result))
        self.assertEqual(self.odysee_feed.calls, [source.uri])
        self.assertEqual(source.lastFetchedIds, ["o1", "o2", "o3"])
        self.assertIsNotNone(source.lastSuccessfulFetched)

    def test_odysee_batch_limit_mirrors_legacy_inclusive_bound(self):
        source = self.add_odysee_source("odysee-1")
        self.odysee_feed.results[source.uri] = [self.odysee_entry(f"o{i}") for i in range(5, 0, -1)]
        playlist = self.add_playlist([source.id])

        result = self.build().execute(playlist.id, batch_size=2, take_new_only=False)

        self.assertEqual([stream.remoteId for stream in result], ["o3", "o4", "o5"])

    def test_odysee_failed_or_empty_feed_leaves_last_successful_fetch_unchanged(self):
        failing = self.add_odysee_source("odysee-failing", uri="https://odysee.com/@failing:1")
        empty = self.add_odysee_source("odysee-empty", uri="https://odysee.com/@empty:1")
        self.odysee_feed.results[failing.uri] = []
        self.odysee_feed.results[empty.uri] = []
        playlist = self.add_playlist([failing.id, empty.id])

        result = self.build().execute(playlist.id, batch_size=10, take_new_only=True)

        self.assertEqual(result, [])
        for source in (failing, empty):
            self.assertIsNone(source.lastSuccessfulFetched)
            self.assertIsNotNone(source.lastFetched)

    def test_odysee_skips_entries_without_id_or_title(self):
        source = self.add_odysee_source("odysee-1")
        self.odysee_feed.results[source.uri] = [
            self.odysee_entry("o2"),
            {"id": "", "title": "No id", "link": "x", "thumbnail": None},
            {"id": "o3", "title": "", "link": "y", "thumbnail": None},
            self.odysee_entry("o1"),
        ]
        playlist = self.add_playlist([source.id])

        result = self.build().execute(playlist.id, batch_size=10, take_new_only=False)

        self.assertEqual([stream.remoteId for stream in result], ["o1", "o2"])

    def test_cursor_trim_matches_legacy_length_before_append(self):
        source = self.add_source("source-1", lastFetchedIds=[f"x{i}" for i in range(12)])
        self.feed.results[source.uri] = {"channel_id": None, "entries": [feed_entry("n2"), feed_entry("n1")]}
        playlist = self.add_playlist([source.id])

        self.build().execute(playlist.id, batch_size=10, take_new_only=False)

        # Legacy keeps lastFetchedIds[previous_length - batch_size:], so 12 + 2 IDs trim to 12 entries.
        self.assertEqual(source.lastFetchedIds, [f"x{i}" for i in range(2, 12)] + ["n1", "n2"])

    def test_channel_id_does_not_rewrite_existing_source_uri(self):
        source = self.add_source("source-1", uri="https://www.youtube.com/@custom", remoteId="UCkeep")
        self.feed.results[source.uri] = {"channel_id": "UC9", "entries": [feed_entry("c1")]}
        playlist = self.add_playlist([source.id])

        self.build().execute(playlist.id, batch_size=10, take_new_only=False)

        self.assertEqual(source.remoteId, "UCkeep")
        self.assertEqual(source.uri, "https://www.youtube.com/@custom")

    def test_youtube_entries_without_id_or_title_are_skipped(self):
        source = self.add_source("source-1")
        self.feed.results[source.uri] = {
            "channel_id": None,
            "entries": [
                feed_entry("y2"),
                {"id": "", "title": "No id", "thumbnail": None, "is_members_only": False},
                {"id": "y3", "title": "", "thumbnail": None, "is_members_only": False},
                feed_entry("y1"),
            ],
        }
        playlist = self.add_playlist([source.id])

        result = self.build().execute(playlist.id, batch_size=10, take_new_only=False)

        self.assertEqual([stream.remoteId for stream in result], ["y1", "y2"])

    def test_unsupported_source_types_are_skipped_without_cursor_change(self):
        rumble = self.add_source("rumble-1", uri="https://rumble.com/c/test",
                                 streamSourceTypeId=StreamSourceType.RUMBLE.value, lastFetchedIds=["r0"])
        self.feed.results[rumble.uri] = {"channel_id": None, "entries": [feed_entry("r1")]}
        playlist = self.add_playlist([rumble.id])

        result = self.build().execute(playlist.id, batch_size=10, take_new_only=False)

        self.assertEqual(result, [])
        self.assertEqual(rumble.lastFetchedIds, ["r0"])
        self.assertIsNone(rumble.lastFetched)

    def test_same_video_from_two_sources_is_dropped_when_duplicates_disallowed(self):
        first = self.add_source("source-1", uri="https://www.youtube.com/@first")
        second = self.add_source("source-2", uri="https://www.youtube.com/@second")
        self.feed.results[first.uri] = {"channel_id": None, "entries": [feed_entry("s1")]}
        self.feed.results[second.uri] = {"channel_id": None, "entries": [feed_entry("s1")]}
        playlist = self.add_playlist([first.id, second.id], allow_duplicates=False)

        result = self.build().execute(playlist.id, batch_size=10, take_new_only=False)

        self.assertEqual([stream.remoteId for stream in result], ["s1"])
        self.assertEqual(len(playlist.streamIds), 1)
        self.assertIsNotNone(second.lastFetched)

    def test_same_video_from_two_sources_is_kept_when_duplicates_allowed(self):
        first = self.add_source("source-1", uri="https://www.youtube.com/@first")
        second = self.add_source("source-2", uri="https://www.youtube.com/@second")
        self.feed.results[first.uri] = {"channel_id": None, "entries": [feed_entry("s1")]}
        self.feed.results[second.uri] = {"channel_id": None, "entries": [feed_entry("s1")]}
        playlist = self.add_playlist([first.id, second.id], allow_duplicates=True)

        result = self.build().execute(playlist.id, batch_size=10, take_new_only=False)

        self.assertEqual([stream.remoteId for stream in result], ["s1", "s1"])
        self.assertEqual(len(playlist.streamIds), 2)

    def test_always_download_continues_after_a_failed_download(self):
        class FirstDownloadFailsStub(StreamDownloadStub):
            def download_stream(self, uri, playlist_name, audio_only=False, metadata=None):
                self.uris.append(uri)
                if len(self.uris) == 1:
                    raise RuntimeError("download failed")
                return f"/downloads/{uri}"

        self.downloads = FirstDownloadFailsStub()
        source = self.add_source("source-1", alwaysDownload=True)
        self.feed.results[source.uri] = {"channel_id": None, "entries": [feed_entry("d2"), feed_entry("d1")]}
        playlist = self.add_playlist([source.id])

        result = self.build().execute(playlist.id, batch_size=10, take_new_only=False)

        self.assertEqual(len(result), 2)
        self.assertEqual(self.downloads.uris, [stream.uri for stream in result])


class FetchPlaylistFromSourcesAdapterTests(unittest.TestCase):
    def test_forwards_arguments_and_returns_use_case_result(self):
        calls = []
        expected = [QueueStream(id="qs-1", remoteId="v1")]

        class RecordingUseCase:
            def execute(self, playlist_id, batch_size, take_new_only=True):
                calls.append((playlist_id, batch_size, take_new_only))
                return expected

        result = FetchPlaylistFromSourcesAdapter(RecordingUseCase()).fetch_playlist(
            "playlist-1", 5, take_new_only=False,
        )

        self.assertEqual(calls, [("playlist-1", 5, False)])
        self.assertIs(result, expected)


class RepositoryMaintenanceUseCaseTests(unittest.TestCase):
    def test_prune_soft_deletes_watched_streams_and_unlinks_them(self):
        playlist_repository = PlaylistRepositoryStub()
        queue_stream_repository = QueueStreamRepositoryStub()
        watched_stream = QueueStream(name="Watched", watched=datetime(2026, 1, 1), id="watched")
        unwatched_stream = QueueStream(name="Unwatched", id="unwatched")
        playlist = Playlist(
            name="Playlist",
            streamIds=[watched_stream.id, unwatched_stream.id],
            playWatchedStreams=False,
            id="playlist-1",
        )
        playlist_repository.playlists[playlist.id] = playlist
        queue_stream_repository.queue_streams[watched_stream.id] = watched_stream
        queue_stream_repository.queue_streams[unwatched_stream.id] = unwatched_stream
        use_case = PruneWatchedQueueStreamsUseCase(playlist_repository, queue_stream_repository)

        result = use_case.execute(playlist.id)

        self.assertEqual(result, [watched_stream])
        self.assertEqual(queue_stream_repository.deleted, [watched_stream.id])
        self.assertEqual(playlist.streamIds, [unwatched_stream.id])
        self.assertIs(playlist_repository.get_by_id(playlist.id), playlist)

    def test_get_soft_deleted_entities_filters_active_records(self):
        playlist_repository = PlaylistRepositoryStub()
        queue_stream_repository = QueueStreamRepositoryStub()
        stream_source_repository = StreamSourceRepositoryStub()
        deleted_playlist = Playlist(name="Deleted", id="deleted-playlist", deleted=datetime(2026, 1, 1))
        active_playlist = Playlist(name="Active", id="active-playlist")
        deleted_stream = QueueStream(name="Deleted", id="deleted-stream", deleted=datetime(2026, 1, 1))
        deleted_source = StreamSource(name="Deleted", id="deleted-source", deleted=datetime(2026, 1, 1))
        playlist_repository.playlists = {deleted_playlist.id: deleted_playlist, active_playlist.id: active_playlist}
        queue_stream_repository.queue_streams[deleted_stream.id] = deleted_stream
        stream_source_repository.stream_sources[deleted_source.id] = deleted_source
        use_case = GetSoftDeletedEntitiesUseCase(
            playlist_repository,
            queue_stream_repository,
            stream_source_repository,
        )

        result = use_case.execute()

        self.assertEqual(result.playlists, [deleted_playlist])
        self.assertEqual(result.queueStreams, [deleted_stream])
        self.assertEqual(result.streamSources, [deleted_source])

    def test_purge_permanently_removes_only_soft_deleted_entities(self):
        playlist_repository = PlaylistRepositoryStub()
        queue_stream_repository = QueueStreamRepositoryStub()
        stream_source_repository = StreamSourceRepositoryStub()
        deleted_playlist = Playlist(name="Deleted", id="deleted-playlist", deleted=datetime(2026, 1, 1))
        active_playlist = Playlist(name="Active", id="active-playlist")
        deleted_stream = QueueStream(name="Deleted", id="deleted-stream", deleted=datetime(2026, 1, 1))
        deleted_source = StreamSource(name="Deleted", id="deleted-source", deleted=datetime(2026, 1, 1))
        playlist_repository.playlists = {deleted_playlist.id: deleted_playlist, active_playlist.id: active_playlist}
        queue_stream_repository.queue_streams[deleted_stream.id] = deleted_stream
        stream_source_repository.stream_sources[deleted_source.id] = deleted_source
        use_case = PurgeSoftDeletedEntitiesUseCase(
            playlist_repository,
            queue_stream_repository,
            stream_source_repository,
        )

        self.assertTrue(use_case.execute())

        self.assertEqual(playlist_repository.get_all(), [active_playlist])
        self.assertEqual(queue_stream_repository.get_all(), [])
        self.assertEqual(stream_source_repository.get_all(), [])

    def test_refactored_prune_route_uses_prune_use_case(self):
        import server as server_refactor

        playlist_repository = PlaylistRepositoryStub()
        queue_stream_repository = QueueStreamRepositoryStub()
        watched_stream = QueueStream(name="Watched", watched=datetime(2026, 1, 1), id="watched")
        playlist = Playlist(
            name="Playlist",
            streamIds=[watched_stream.id],
            playWatchedStreams=False,
            id="playlist-1",
        )
        playlist_repository.playlists[playlist.id] = playlist
        queue_stream_repository.queue_streams[watched_stream.id] = watched_stream
        server_refactor.pruneWatchedQueueStreamsUseCase = PruneWatchedQueueStreamsUseCase(
            playlist_repository,
            queue_stream_repository,
        )
        with server_refactor.app.test_client() as client:
            response = client.get(
                f"/prune/{playlist.id}",
                headers={"Referer": f"http://localhost/play/{playlist.id}?index=42&watchedId={watched_stream.id}"},
            )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.headers["Location"], f"/playlists/{playlist.id}")
        self.assertEqual(queue_stream_repository.deleted, [watched_stream.id])
        self.assertEqual(playlist.streamIds, [])

    def test_refactored_soft_deleted_route_uses_get_use_case(self):
        import server as server_refactor

        playlist_repository = PlaylistRepositoryStub()
        queue_stream_repository = QueueStreamRepositoryStub()
        stream_source_repository = StreamSourceRepositoryStub()
        deleted_playlist = Playlist(name="Deleted playlist", id="deleted", deleted=datetime(2026, 1, 1))
        playlist_repository.playlists[deleted_playlist.id] = deleted_playlist
        server_refactor.getSoftDeletedEntitiesUseCase = GetSoftDeletedEntitiesUseCase(
            playlist_repository,
            queue_stream_repository,
            stream_source_repository,
        )

        with server_refactor.app.test_client() as client:
            response = client.get("/softDeleted")

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Deleted playlist", response.data)

    def test_refactored_purge_route_uses_purge_use_case(self):
        import server as server_refactor

        server_refactor.app.config.update(TESTING=True, WTF_CSRF_ENABLED=False)
        playlist_repository = PlaylistRepositoryStub()
        queue_stream_repository = QueueStreamRepositoryStub()
        stream_source_repository = StreamSourceRepositoryStub()
        deleted_playlist = Playlist(name="Deleted", id="deleted", deleted=datetime(2026, 1, 1))
        playlist_repository.playlists[deleted_playlist.id] = deleted_playlist
        server_refactor.purgeSoftDeletedEntitiesUseCase = PurgeSoftDeletedEntitiesUseCase(
            playlist_repository,
            queue_stream_repository,
            stream_source_repository,
        )
        with server_refactor.app.test_client() as client:
            response = client.post("/purge")

        self.assertEqual(response.status_code, 303)
        self.assertEqual(response.headers["Location"], "/index")
        self.assertEqual(playlist_repository.get_all(), [])


class ToggleQueueStreamWatchedUseCaseTests(unittest.TestCase):
    def setUp(self):
        self.repository = QueueStreamRepositoryStub()
        self.queue_stream = QueueStream(name="Video", id="qs-1")
        self.repository.queue_streams[self.queue_stream.id] = self.queue_stream
        self.use_case = ToggleQueueStreamWatchedUseCase(self.repository)

    def test_toggle_sets_watched_timestamp_and_saves(self):
        result = self.use_case.execute("qs-1")

        self.assertIs(result, self.queue_stream)
        self.assertIsInstance(result.watched, datetime)
        self.assertIs(self.repository.saved[-1], result)

    def test_toggle_clears_existing_watched_timestamp(self):
        self.queue_stream.watched = datetime(2026, 1, 1)

        result = self.use_case.execute("qs-1")

        self.assertIsNone(result.watched)

    def test_toggle_missing_queue_stream_raises_value_error(self):
        with self.assertRaisesRegex(ValueError, "qs-missing"):
            self.use_case.execute("qs-missing")


class WebMissingRecordRouteTests(unittest.TestCase):
    def setUp(self):
        import server as server_refactor

        self.playlists = PlaylistRepositoryStub()
        self.queue_streams = QueueStreamRepositoryStub()
        self.stream_sources = StreamSourceRepositoryStub()
        server_refactor.app.config.update(TESTING=True)
        self.create_queue_stream = unittest.mock.MagicMock(name="createQueueStream")
        self.update_queue_stream = unittest.mock.MagicMock(name="updateQueueStream")
        self.prune = unittest.mock.MagicMock(name="prune", execute=unittest.mock.MagicMock(return_value=[]))
        self.purge = unittest.mock.MagicMock(name="purge", execute=unittest.mock.MagicMock(return_value=True))
        self.copy_to_playlists = unittest.mock.MagicMock(name="copy", execute=unittest.mock.MagicMock(return_value=[]))
        patcher = patch.multiple(
            server_refactor,
            getPlaylistUseCase=GetPlaylistUseCase(self.playlists),
            getAllPlaylistsUseCase=GetAllPlaylistsUseCase(self.playlists),
            getPlaylistDetailsUseCase=unittest.mock.MagicMock(execute=unittest.mock.MagicMock(return_value=None)),
            createPlaylistUseCase=CreatePlaylistUseCase(self.playlists),
            updatePlaylistUseCase=UpdatePlaylistUseCase(self.playlists),
            deletePlaylistUseCase=DeletePlaylistUseCase(self.playlists),
            getQueueStreamDetailsUseCase=GetQueueStreamDetailsUseCase(self.queue_streams),
            getAllQueueStreamsUseCase=GetAllQueueStreamsUseCase(self.queue_streams),
            deleteQueueStreamUseCase=DeleteQueueStreamUseCase(self.queue_streams),
            createQueueStreamUseCase=self.create_queue_stream,
            updateQueueStreamUseCase=self.update_queue_stream,
            toggleWatchedUseCase=ToggleQueueStreamWatchedUseCase(self.queue_streams),
            addStreamToPlaylistUseCase=AddStreamToPlaylistUseCase(self.playlists, self.queue_streams),
            getStreamSourceDetailsUseCase=GetStreamSourceDetailsUseCase(self.stream_sources),
            getAllStreamSourcesUseCase=GetAllStreamSourcesUseCase(self.stream_sources),
            createStreamSourceUseCase=CreateStreamSourceUseCase(self.stream_sources),
            updateStreamSourceUseCase=UpdateStreamSourceUseCase(self.stream_sources),
            deleteStreamSourceUseCase=DeleteStreamSourceUseCase(self.stream_sources),
            addStreamSourceToPlaylistUseCase=AddStreamSourceToPlaylistUseCase(self.playlists),
            pruneWatchedQueueStreamsUseCase=self.prune,
            purgeSoftDeletedEntitiesUseCase=self.purge,
            copyQueueStreamToPlaylistsUseCase=self.copy_to_playlists,
            getSoftDeletedEntitiesUseCase=unittest.mock.MagicMock(
                execute=unittest.mock.MagicMock(return_value=SimpleNamespace(playlists=[], queueStreams=[], streamSources=[]))
            ),
            getQueueStreamPlaybackUrlsUseCase=unittest.mock.MagicMock(),
            downloadPlaylistUseCase=unittest.mock.MagicMock(),
            fetchPlaylistUseCase=unittest.mock.MagicMock(),
        )
        patcher.start()
        self.addCleanup(patcher.stop)
        self.server = server_refactor
        csrf_patcher = patch.dict(server_refactor.app.config, {"WTF_CSRF_ENABLED": False})
        csrf_patcher.start()
        self.addCleanup(csrf_patcher.stop)

    def test_playlist_details_for_missing_playlist_falls_back_to_index(self):
        with self.server.app.test_client() as client:
            response = client.get("/playlists/missing")

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Playlists", response.data)

    def test_playlist_edit_for_missing_playlist_falls_back_to_index(self):
        with self.server.app.test_client() as client:
            response = client.get("/playlists/edit/missing")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.playlists.get_all(), [])

    def test_playlist_delete_get_for_missing_playlist_does_not_confirm(self):
        with self.server.app.test_client() as client:
            response = client.get("/playlists/delete/missing")

        self.assertEqual(response.status_code, 200)
        self.assertNotIn(b"Are you sure you want to delete", response.data)

    def test_playlist_delete_post_removes_playlist_and_redirects(self):
        playlist = Playlist(name="Doomed", id="doomed")
        self.playlists.playlists[playlist.id] = playlist

        with self.server.app.test_client() as client:
            response = client.post("/playlists/delete/doomed")

        self.assertEqual(response.status_code, 303)
        self.assertEqual(response.headers["Location"], "/playlists")
        self.assertEqual(self.playlists.get_all(), [])

    def test_playlist_create_with_blank_name_is_not_saved(self):
        with self.server.app.test_client() as client:
            response = client.post("/playlists/create", data={"name": "", "sortOrder": "1"})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.playlists.get_all(), [])

    def test_queue_stream_details_for_missing_record_falls_back_to_index(self):
        with self.server.app.test_client() as client:
            response = client.get("/queueStreams/missing")

        self.assertEqual(response.status_code, 200)

    def test_queue_stream_delete_for_missing_record_does_not_delete(self):
        with patch.object(self.queue_streams, "delete") as delete:
            with self.server.app.test_client() as client:
                response = client.post("/queueStreams/delete/missing")

        self.assertEqual(response.status_code, 200)
        delete.assert_not_called()

    def test_fetch_for_missing_playlist_returns_json_404(self):
        with self.server.app.test_client() as client:
            response = client.post("/fetch/missing")

        self.assertEqual(response.status_code, 404)
        self.assertIn("missing", response.json["error"])

    def test_playlist_queue_streams_json_for_missing_playlist_returns_404(self):
        with self.server.app.test_client() as client:
            response = client.get("/playlists/missing/queue-streams")

        self.assertEqual(response.status_code, 404)
        self.assertIn("not found", response.json["error"])

    def test_playlist_edit_post_with_blank_name_keeps_existing_name(self):
        self.playlists.playlists["keep"] = Playlist(name="Keep", id="keep")

        with self.server.app.test_client() as client:
            response = client.post("/playlists/edit/keep", data={"name": "", "sortOrder": "1"})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.playlists.get_by_id("keep").name, "Keep")

    def test_stream_source_details_for_missing_record_falls_back_to_index(self):
        with self.server.app.test_client() as client:
            response = client.get("/streamSources/missing")

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"was not found", response.data)

    def test_stream_source_edit_for_missing_record_does_not_save(self):
        with self.server.app.test_client() as client:
            response = client.post("/streamSources/edit/missing", data={"name": "New", "uri": "https://x.test"})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.stream_sources.saved, [])

    def test_stream_source_delete_get_for_missing_record_does_not_confirm(self):
        with self.server.app.test_client() as client:
            response = client.get("/streamSources/delete/missing")

        self.assertEqual(response.status_code, 200)
        self.assertNotIn(b"Are you sure you want to delete", response.data)

    def test_stream_source_delete_post_for_missing_record_does_not_delete(self):
        with self.server.app.test_client() as client:
            response = client.post("/streamSources/delete/missing")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.stream_sources.deleted, [])

    def test_stream_source_delete_post_removes_record_and_redirects(self):
        self.stream_sources.stream_sources["src"] = StreamSource(name="Src", uri="https://x.test", id="src")

        with self.server.app.test_client() as client:
            response = client.post("/streamSources/delete/src")

        self.assertEqual(response.status_code, 303)
        self.assertEqual(response.headers["Location"], "/streamSources")
        self.assertEqual(self.stream_sources.deleted, ["src"])

    def test_stream_source_create_for_missing_playlist_does_not_save(self):
        with self.server.app.test_client() as client:
            response = client.post(
                "/streamSources/create/missing",
                data={"name": "Src", "uri": "https://x.test", "streamSourceTypeId": str(StreamSourceType.YOUTUBE.value)},
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.stream_sources.saved, [])

    def test_stream_source_create_with_blank_name_is_not_saved(self):
        self.playlists.playlists["p1"] = Playlist(name="P", id="p1")

        with self.server.app.test_client() as client:
            response = client.post(
                "/streamSources/create/p1",
                data={"name": "", "uri": "https://x.test", "streamSourceTypeId": str(StreamSourceType.YOUTUBE.value)},
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.stream_sources.saved, [])

    def test_queue_stream_edit_for_missing_record_does_not_update(self):
        with self.server.app.test_client() as client:
            response = client.post("/queueStreams/edit/missing", data={"name": "New", "uri": "https://x.test"})

        self.assertEqual(response.status_code, 200)
        self.update_queue_stream.execute.assert_not_called()

    def test_queue_stream_create_for_missing_playlist_does_not_create(self):
        with self.server.app.test_client() as client:
            response = client.post("/queueStreams/create/missing", data={"name": "Q", "uri": "https://x.test"})

        self.assertEqual(response.status_code, 200)
        self.create_queue_stream.execute.assert_not_called()

    def test_toggle_watched_for_missing_record_returns_json_error(self):
        with self.server.app.test_client() as client:
            response = client.post("/playlist/p1/toggle_watched/missing")

        self.assertEqual(response.status_code, 500)
        self.assertFalse(response.json["success"])

    def test_play_for_missing_playlist_falls_back_to_index(self):
        with self.server.app.test_client() as client:
            response = client.get("/play/missing")

        self.assertEqual(response.status_code, 200)

    def test_prune_for_missing_playlist_redirects_to_details(self):
        with self.server.app.test_client() as client:
            response = client.get("/prune/missing")

        self.assertEqual(response.status_code, 302)
        self.assertTrue(response.headers["Location"].endswith("/playlists/missing"))

    def test_download_for_missing_playlist_redirects_to_index(self):
        with self.server.app.test_client() as client:
            response = client.get("/download/missing")

        self.assertEqual(response.status_code, 303)
        self.assertEqual(response.headers["Location"], "/playlists")

    def test_fetch_and_download_task_status_for_unknown_task_returns_404(self):
        with self.server.app.test_client() as client:
            fetch_response = client.get("/fetch/tasks/unknown")
            download_response = client.get("/download/tasks/unknown")

        self.assertEqual(fetch_response.status_code, 404)
        self.assertEqual(download_response.status_code, 404)

    def test_add_to_playlist_without_ids_returns_400(self):
        with self.server.app.test_client() as client:
            response = client.post("/addToPlaylist", json={"queueStreamId": "q1"})

        self.assertEqual(response.status_code, 400)
        self.copy_to_playlists.execute.assert_not_called()

    def test_add_to_playlist_maps_value_error_to_404(self):
        self.copy_to_playlists.execute.side_effect = ValueError("QueueStream q1 was not found.")

        with self.server.app.test_client() as client:
            response = client.post("/addToPlaylist", json={"queueStreamId": "q1", "playlistIds": ["p1"]})

        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.json["error"], "QueueStream q1 was not found.")

    def test_purge_get_renders_confirmation(self):
        with self.server.app.test_client() as client:
            response = client.get("/purge")

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Are you sure you want to purge everything", response.data)
        self.purge.execute.assert_not_called()

    def test_purge_failure_flashes_error_and_redirects_to_index(self):
        self.purge.execute.return_value = False

        with self.server.app.test_client() as client:
            response = client.post("/purge")

        self.assertEqual(response.status_code, 303)
        self.assertEqual(response.headers["Location"], "/index")

    def test_soft_deleted_index_renders_when_nothing_is_deleted(self):
        with self.server.app.test_client() as client:
            response = client.get("/softDeleted")

        self.assertEqual(response.status_code, 200)


class DebugRecordRouteTests(unittest.TestCase):
    def setUp(self):
        import server as server_refactor

        self.server = server_refactor
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        os.makedirs(os.path.join(self.temp.name, "Playlist"))
        with open(os.path.join(self.temp.name, "Playlist", "pl-1.json"), "w", encoding="utf-8") as file:
            file.write('{"id": "pl-1", "name": "Mine"}')
        self.settings_patch = patch.multiple(server_refactor.settings, localStoragePath=self.temp.name, debugTools=True)
        self.settings_patch.start()
        self.addCleanup(self.settings_patch.stop)

    def test_record_route_returns_json_when_debug_tools_enabled(self):
        with self.server.app.test_client() as client:
            response = client.get("/debug/record/playlist/pl-1")

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Mine", response.data)

    def test_record_route_is_hidden_when_debug_tools_disabled(self):
        self.settings_patch.stop()
        with patch.multiple(self.server.settings, localStoragePath=self.temp.name, debugTools=False):
            with self.server.app.test_client() as client:
                response = client.get("/debug/record/playlist/pl-1")

        self.assertEqual(response.status_code, 404)

    def test_record_route_rejects_path_traversal_and_missing_records(self):
        with self.server.app.test_client() as client:
            traversal = client.get("/debug/record/playlist/..%2F..%2Fsecret")
            missing = client.get("/debug/record/playlist/pl-missing")
            unknown_kind = client.get("/debug/record/unknown/pl-1")

        self.assertEqual(traversal.status_code, 404)
        self.assertEqual(missing.status_code, 404)
        self.assertEqual(unknown_kind.status_code, 404)

    def test_open_route_starts_record_file_when_debug_tools_enabled(self):
        with patch.dict(self.server.app.config, {"WTF_CSRF_ENABLED": False}), \
                patch.object(os, "startfile", create=True) as startfile:
            with self.server.app.test_client() as client:
                response = client.post("/debug/record/playlist/pl-1/open")

        self.assertEqual(response.status_code, 303)
        startfile.assert_called_once_with(os.path.join(self.temp.name, "Playlist", "pl-1.json"))

    def test_open_route_is_hidden_when_debug_tools_disabled(self):
        self.settings_patch.stop()
        with patch.dict(self.server.app.config, {"WTF_CSRF_ENABLED": False}), \
                patch.object(os, "startfile", create=True) as startfile, \
                patch.multiple(self.server.settings, localStoragePath=self.temp.name, debugTools=False):
            with self.server.app.test_client() as client:
                response = client.post("/debug/record/playlist/pl-1/open")

        self.assertEqual(response.status_code, 404)
        startfile.assert_not_called()

    def test_open_route_rejects_path_traversal_when_debug_tools_enabled(self):
        with patch.dict(self.server.app.config, {"WTF_CSRF_ENABLED": False}), \
                patch.object(os, "startfile", create=True) as startfile:
            with self.server.app.test_client() as client:
                response = client.post("/debug/record/playlist/..%2F..%2Fsecret/open")

        self.assertEqual(response.status_code, 404)
        startfile.assert_not_called()


class DebugLogRouteTests(unittest.TestCase):
    def setUp(self):
        import server as server_refactor
        from datetime import date

        self.server = server_refactor
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.logFile = os.path.join(self.temp.name, date.today().isoformat() + ".log")
        self.settings_patch = patch.multiple(server_refactor.settings, logDirPath=self.temp.name, debugTools=True)
        self.settings_patch.start()
        self.addCleanup(self.settings_patch.stop)

    def test_log_route_shows_only_the_last_lines(self):
        with open(self.logFile, "w", encoding="utf-8") as file:
            file.writelines(f"entry-{i:03d}\n" for i in range(250))

        with self.server.app.test_client() as client:
            response = client.get("/debug/logs")

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"entry-249", response.data)
        self.assertIn(b"entry-050", response.data)
        self.assertNotIn(b"entry-049", response.data)

    def test_log_route_reports_missing_log_file(self):
        with self.server.app.test_client() as client:
            response = client.get("/debug/logs")

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"No log file for today", response.data)

    def test_log_route_is_hidden_when_debug_tools_disabled(self):
        self.settings_patch.stop()
        with patch.multiple(self.server.settings, logDirPath=self.temp.name, debugTools=False):
            with self.server.app.test_client() as client:
                response = client.get("/debug/logs")

        self.assertEqual(response.status_code, 404)


class ResetStreamSourceFetchTests(unittest.TestCase):
    def setUp(self):
        import server as server_refactor
        from application.use_cases.reset_stream_source_fetch_use_case import ResetStreamSourceFetchUseCase

        self.server = server_refactor
        self.stream_sources = StreamSourceRepositoryStub()
        source = StreamSource(name="Channel", id="ss-1")
        source.lastFetchedIds = ["v1", "v2"]
        source.lastFetched = datetime(2026, 1, 1)
        self.stream_sources.stream_sources["ss-1"] = source
        self.source = source
        self.use_case = ResetStreamSourceFetchUseCase(self.stream_sources)
        patcher = patch.multiple(
            server_refactor,
            getStreamSourceDetailsUseCase=GetStreamSourceDetailsUseCase(self.stream_sources),
            resetStreamSourceFetchUseCase=self.use_case,
        )
        patcher.start()
        self.addCleanup(patcher.stop)
        settings_patcher = patch.object(server_refactor.settings, "debugTools", True)
        settings_patcher.start()
        self.addCleanup(settings_patcher.stop)
        csrf_patcher = patch.dict(server_refactor.app.config, {"WTF_CSRF_ENABLED": False})
        csrf_patcher.start()
        self.addCleanup(csrf_patcher.stop)

    def test_use_case_clears_only_fetched_ids(self):
        result = self.use_case.execute("ss-1")

        self.assertEqual(result.lastFetchedIds, [])
        self.assertEqual(result.lastFetched, datetime(2026, 1, 1))
        self.assertIs(self.stream_sources.saved[-1], result)

    def test_use_case_missing_source_raises(self):
        with self.assertRaisesRegex(StreamSourceError, "ss-missing"):
            self.use_case.execute("ss-missing")

    def test_reset_route_clears_ids_and_redirects_to_details(self):
        with self.server.app.test_client() as client:
            response = client.post("/debug/streamSources/ss-1/reset")

        self.assertEqual(response.status_code, 303)
        self.assertTrue(response.headers["Location"].endswith("/streamSources/ss-1"))
        self.assertEqual(self.source.lastFetchedIds, [])

    def test_reset_route_is_hidden_when_debug_tools_disabled(self):
        with patch.object(self.server.settings, "debugTools", False):
            with self.server.app.test_client() as client:
                response = client.post("/debug/streamSources/ss-1/reset")

        self.assertEqual(response.status_code, 404)
        self.assertEqual(self.source.lastFetchedIds, ["v1", "v2"])

    def test_reset_route_missing_source_returns_404(self):
        with self.server.app.test_client() as client:
            response = client.post("/debug/streamSources/ss-missing/reset")

        self.assertEqual(response.status_code, 404)


class DryRunStreamSourceFetchTests(unittest.TestCase):
    def setUp(self):
        self.playlists = PlaylistRepositoryStub()
        self.queue_streams = QueueStreamRepositoryStub()
        self.sources = StreamSourceRepositoryStub()
        self.feed = ChannelFeedStub()
        self.odysee_feed = OdyseeFeedStub()
        self.downloads = StreamDownloadStub()

    def build_dry_run(self):
        from application.use_cases.dry_run_stream_source_fetch_use_case import DryRunStreamSourceFetchUseCase

        fetch = FetchPlaylistFromSourcesUseCase(
            self.playlists, self.queue_streams, self.sources, self.feed, self.odysee_feed, self.downloads,
        )
        return DryRunStreamSourceFetchUseCase(self.sources, fetch)

    def add_source(self, source_id, uri="https://www.youtube.com/@channel", **overrides):
        options = {
            "name": f"Source {source_id}",
            "uri": uri,
            "isWeb": True,
            "streamSourceTypeId": StreamSourceType.YOUTUBE.value,
            "enableFetch": True,
            "id": source_id,
        }
        options.update(overrides)
        source = StreamSource(**options)
        self.sources.stream_sources[source_id] = source
        return source

    def add_playlist(self, source_ids):
        playlist = Playlist(name="Dry", streamIds=[], streamSourceIds=list(source_ids), id="playlist-dry")
        self.playlists.playlists[playlist.id] = playlist
        return playlist

    def test_lists_new_streams_and_saves_nothing(self):
        source = self.add_source("source-1", lastFetchedIds=["v1"])
        self.feed.results[source.uri] = {"channel_id": "UC1", "entries": [feed_entry("v3"), feed_entry("v2"), feed_entry("v1")]}
        playlist = self.add_playlist([source.id])

        result = self.build_dry_run().execute(source.id, batch_size=10)

        self.assertEqual([stream.remoteId for stream in result], ["v2", "v3"])
        self.assertEqual(source.lastFetchedIds, ["v1"])
        self.assertEqual(self.sources.saved, [])
        self.assertEqual(self.queue_streams.saved, [])
        self.assertEqual(playlist.streamIds, [])

    def test_rejects_missing_and_non_web_sources(self):
        local = self.add_source("local", isWeb=False)

        with self.assertRaisesRegex(StreamSourceError, "missing"):
            self.build_dry_run().execute("missing", batch_size=10)
        with self.assertRaisesRegex(StreamSourceError, "not a supported web source"):
            self.build_dry_run().execute(local.id, batch_size=10)

    def test_route_renders_candidates_without_saving_and_is_hidden_when_disabled(self):
        import server as server_refactor

        source = self.add_source("source-1")
        self.feed.results[source.uri] = {"channel_id": "UC1", "entries": [feed_entry("v1")]}
        patcher = patch.multiple(server_refactor, dryRunStreamSourceFetchUseCase=self.build_dry_run())
        patcher.start()
        self.addCleanup(patcher.stop)
        csrf_patcher = patch.dict(server_refactor.app.config, {"WTF_CSRF_ENABLED": False})
        csrf_patcher.start()
        self.addCleanup(csrf_patcher.stop)

        with patch.object(server_refactor.settings, "debugTools", True):
            with server_refactor.app.test_client() as client:
                response = client.post(f"/debug/streamSources/{source.id}/dry-run")
        with patch.object(server_refactor.settings, "debugTools", False):
            with server_refactor.app.test_client() as client:
                hidden = client.post(f"/debug/streamSources/{source.id}/dry-run")

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Title v1", response.data)
        self.assertEqual(self.sources.saved, [])
        self.assertEqual(hidden.status_code, 404)


class ProbeStreamUrlUseCaseTests(unittest.TestCase):
    def test_probes_youtube_urls_and_rejects_other_hosts_without_calling_provider(self):
        from application.use_cases.probe_stream_url_use_case import ProbeStreamUrlUseCase

        class ProbeProviderStub(StreamDownloadProvider):
            def __init__(self):
                self.probed = []

            def validate_options(self, audio_only: bool = False) -> None:
                pass

            def download_stream(self, uri, playlist_name, audio_only=False, metadata=None):
                raise AssertionError("probe must not download")

            def probe_metadata(self, uri):
                self.probed.append(uri)
                return {"id": "abc", "title": "Video"}

        provider = ProbeProviderStub()
        use_case = ProbeStreamUrlUseCase(provider)

        self.assertEqual(use_case.execute("https://youtu.be/abc")["title"], "Video")
        self.assertEqual(use_case.execute("https://www.youtube.com/watch?v=abc")["id"], "abc")
        with self.assertRaises(ValueError):
            use_case.execute("https://rumble.com/v123-video.html")
        with self.assertRaises(ValueError):
            use_case.execute("https://youtube.com.evil.example/watch?v=abc")

        self.assertEqual(provider.probed, ["https://youtu.be/abc", "https://www.youtube.com/watch?v=abc"])


class YtDlpProbeMetadataTests(unittest.TestCase):
    def test_probe_skips_download_and_returns_summary_fields(self):
        class FakeYoutubeDL:
            options = None

            def __init__(self, options):
                FakeYoutubeDL.options = dict(options)

            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc_value, traceback):
                return False

            def extract_info(self, uri, download):
                self.download = download
                return {"id": "vid-1", "title": "Video", "channel": "Chan", "duration": 61, "formats": []}

        with patch("infrastructure.providers.ytdlp_stream_download_provider.yt_dlp.YoutubeDL", FakeYoutubeDL):
            result = YtDlpStreamDownloadProvider().probe_metadata("https://youtube.com/watch?v=vid-1")

        self.assertTrue(FakeYoutubeDL.options["skip_download"])
        self.assertEqual(result, {"id": "vid-1", "title": "Video", "uploader": "Chan", "duration": 61})


class DebugProbeRouteTests(unittest.TestCase):
    def setUp(self):
        import server as server_refactor

        self.server = server_refactor
        settings_patch = patch.object(server_refactor.settings, "debugTools", True)
        settings_patch.start()
        self.addCleanup(settings_patch.stop)

    def test_probe_route_is_hidden_when_debug_tools_disabled(self):
        with patch.object(self.server.settings, "debugTools", False):
            with self.server.app.test_client() as client:
                response = client.get("/debug/probe?url=https://youtu.be/abc")

        self.assertEqual(response.status_code, 404)

    def test_probe_route_flashes_error_for_non_youtube_url_without_probing(self):
        from application.use_cases.probe_stream_url_use_case import ProbeStreamUrlUseCase

        class NoProbeProvider(StreamDownloadProvider):
            def validate_options(self, audio_only: bool = False) -> None:
                pass

            def download_stream(self, uri, playlist_name, audio_only=False, metadata=None):
                raise AssertionError("download must not run")

            def probe_metadata(self, uri):
                raise AssertionError("non-YouTube URLs must be rejected before probing")

        use_case = ProbeStreamUrlUseCase(NoProbeProvider())
        with patch.multiple(self.server, probeStreamUrlUseCase=use_case):
            with self.server.app.test_client() as client:
                response = client.get("/debug/probe?url=https://rumble.com/v1.html")

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"The probe accepts YouTube URLs only.", response.data)


class DebugTasksRouteTests(unittest.TestCase):
    def setUp(self):
        import server as server_refactor

        self.server = server_refactor
        settings_patch = patch.object(server_refactor.settings, "debugTools", True)
        settings_patch.start()
        self.addCleanup(settings_patch.stop)

    def test_tasks_route_is_hidden_when_debug_tools_disabled(self):
        with patch.object(self.server.settings, "debugTools", False):
            with self.server.app.test_client() as client:
                response = client.get("/debug/tasks")

        self.assertEqual(response.status_code, 404)

    def test_tasks_route_lists_in_memory_tasks(self):
        taskId = "debug-task-test"
        with self.server.fetchTasksLock:
            self.server.fetchTasks[taskId] = {
                "playlistId": "pl-1",
                "status": "running",
                "resultCount": None,
                "error": None,
                "finishedAt": None,
            }
        self.addCleanup(lambda: self.server.fetchTasks.pop(taskId, None))

        with self.server.app.test_client() as client:
            response = client.get("/debug/tasks")

        self.assertEqual(response.status_code, 200)
        self.assertIn(taskId.encode(), response.data)
        self.assertIn(b"running", response.data)


if __name__ == "__main__":
    unittest.main()
