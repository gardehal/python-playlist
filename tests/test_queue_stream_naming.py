import unittest
import io
import os
import shutil
import subprocess
import tempfile
from types import SimpleNamespace
from unittest.mock import Mock, patch

from mutagen.id3 import ID3

from application.use_cases.create_queue_stream_use_case import CreateQueueStreamUseCase
from model.Playlist import Playlist
from model.QueueStream import QueueStream
from ports.stream_download_provider import AudioDownloadMetadata
from infrastructure.providers.youtube_provider import YoutubeProvider
from infrastructure.providers.ytdlp_stream_download_provider import YtDlpStreamDownloadProvider

# Tests import server, which configures logging from the environment: no log file, errors only.
os.environ["LOG_DIR_PATH"] = ""
os.environ["LOG_LEVEL"] = "ERROR"


class QueueStreamNamingTests(unittest.TestCase):
    def test_blank_web_name_uses_provider_metadata(self):
        saved = []
        requested = []
        repository = SimpleNamespace(save=saved.append)
        provider = SimpleNamespace(fetch_metadata=lambda uri: requested.append(uri) or {"name": " Video title "})
        use_case = CreateQueueStreamUseCase(repository, provider)

        stream = use_case.execute(" ", "https://example.com/video", False)

        self.assertEqual(stream.name, "Video title")
        self.assertEqual(requested, ["https://example.com/video"])
        self.assertEqual(saved, [stream])

    def test_manual_name_does_not_fetch_metadata(self):
        repository = SimpleNamespace(save=lambda stream: None)
        provider = SimpleNamespace(fetch_metadata=lambda uri: self.fail("Unexpected metadata lookup"))
        stream = CreateQueueStreamUseCase(repository, provider).execute(
            " Manual name ", "https://example.com/video", True
        )
        self.assertEqual(stream.name, "Manual name")

    def test_missing_metadata_does_not_save(self):
        saved = []
        repository = SimpleNamespace(save=saved.append)
        provider = SimpleNamespace(fetch_metadata=lambda uri: {})
        with self.assertRaises(ValueError):
            CreateQueueStreamUseCase(repository, provider).execute("", "https://example.com/video", True)
        self.assertEqual(saved, [])

    def test_youtube_metadata_title_is_used_and_missing_title_is_rejected(self):
        class FakeYoutubeDL:
            title = "YouTube video"

            def __init__(self, options):
                pass

            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc_value, traceback):
                return False

            def extract_info(self, uri, download):
                if self.title is None:
                    return {}
                return {"title": self.title}

        saved = []
        use_case = CreateQueueStreamUseCase(SimpleNamespace(save=saved.append), YoutubeProvider())
        with patch("infrastructure.providers.youtube_provider.yt_dlp.YoutubeDL", FakeYoutubeDL):
            stream = use_case.execute("", "https://youtube.com/watch?v=video123", True)
            self.assertEqual(stream.name, "YouTube video")
            FakeYoutubeDL.title = None
            with self.assertRaises(ValueError):
                use_case.execute("", "https://youtube.com/watch?v=video456", True)

        self.assertEqual(saved, [stream])

    def test_metadata_extraction_failure_does_not_save(self):
        saved = []

        def fail(uri):
            raise RuntimeError("Network failure")

        use_case = CreateQueueStreamUseCase(
            SimpleNamespace(save=saved.append), SimpleNamespace(fetch_metadata=fail)
        )
        with self.assertRaisesRegex(ValueError, "Could not determine"):
            use_case.execute("", "https://youtube.com/watch?v=video123", True)
        self.assertEqual(saved, [])

    def test_local_path_uses_basename(self):
        repository = SimpleNamespace(save=lambda stream: None)
        stream = CreateQueueStreamUseCase(repository).execute("", r"C:\media\video.mp4", False)
        self.assertEqual(stream.name, "video.mp4")

    def test_web_create_displays_name_lookup_error(self):
        import server

        server.app.config.update(TESTING=True, WTF_CSRF_ENABLED=False)
        playlist = SimpleNamespace(id="playlist-naming")
        repository = SimpleNamespace(save=lambda stream: self.fail("Unexpected save"))
        provider = SimpleNamespace(fetch_metadata=lambda uri: {})
        use_case = CreateQueueStreamUseCase(repository, provider)
        with patch.object(server, "getPlaylistUseCase", SimpleNamespace(execute=lambda playlist_id: playlist)), \
             patch.object(server, "createQueueStreamUseCase", use_case):
            with server.app.test_client() as client:
                response = client.post("/queueStreams/create/playlist-naming", data={
                    "name": "", "uri": "https://example.com/video", "isWeb": "y"
                })

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"detectable title", response.data)

    def test_web_create_fetches_title_and_links_the_saved_stream(self):
        import server

        server.app.config.update(TESTING=True, WTF_CSRF_ENABLED=False)
        playlist = SimpleNamespace(id="playlist-naming")
        saved = []
        linked = []

        def save(stream):
            stream.id = "stream-naming"
            saved.append(stream)

        use_case = CreateQueueStreamUseCase(
            SimpleNamespace(save=save),
            SimpleNamespace(fetch_metadata=lambda uri: {"name": "Fetched video"}),
        )
        with patch.object(server, "getPlaylistUseCase", SimpleNamespace(execute=lambda playlist_id: playlist)), \
             patch.object(server, "createQueueStreamUseCase", use_case), \
               patch.object(server, "addStreamToPlaylistUseCase", SimpleNamespace(execute=lambda *args: linked.append(args))):
            with server.app.test_client() as client:
                response = client.post("/queueStreams/create/playlist-naming", data={
                    "name": "", "uri": "https://youtube.com/watch?v=video123", "isWeb": "y"
                })

        self.assertEqual(response.status_code, 303)
        self.assertEqual(response.headers["Location"], "/playlists/playlist-naming")
        self.assertEqual(saved[0].name, "Fetched video")
        self.assertEqual(linked, [("playlist-naming", "stream-naming")])

    def test_playlist_create_import_and_edit_redirect_to_saved_details(self):
        import server

        server.app.config.update(TESTING=True, WTF_CSRF_ENABLED=False)
        playlist = Playlist(name="Saved playlist", streamIds=[], streamSourceIds=[], id="playlist-saved")
        details = SimpleNamespace(playlist=playlist, queue_streams=[], stream_sources=[])
        saved = SimpleNamespace(execute=Mock(return_value=playlist))
        lookup = SimpleNamespace(execute=lambda playlist_id: playlist)
        details_lookup = SimpleNamespace(execute=lambda playlist_id: details)
        with patch.object(server, "createPlaylistUseCase", saved), \
             patch.object(server, "createPlaylistFromYoutubeUseCase", saved), \
             patch.object(server, "updatePlaylistUseCase", saved), \
             patch.object(server, "getPlaylistUseCase", lookup), \
             patch.object(server, "getPlaylistDetailsUseCase", details_lookup):
            with server.app.test_client() as client:
                for index, (path, data) in enumerate([
                    ("/playlists/create", {"name": "Saved playlist", "sortOrder": "1"}),
                    ("/playlists/from-youtube", {"url": "https://youtube.com/playlist?list=test", "sortOrder": "1"}),
                    ("/playlists/edit/playlist-saved", {"name": "Saved playlist", "sortOrder": "1"}),
                ], start=1):
                    with self.subTest(path=path):
                        response = client.post(path, data=data)
                        self.assertEqual(response.status_code, 303)
                        self.assertEqual(response.headers["Location"], "/playlists/playlist-saved")
                        details_response = client.get(response.headers["Location"])
                        self.assertEqual(details_response.status_code, 200)
                        self.assertIn(b"Saved playlist", details_response.data)
                        self.assertEqual(client.get(response.headers["Location"]).status_code, 200)
                        self.assertEqual(saved.execute.call_count, index)

    def test_stream_source_create_returns_to_playlist_and_edit_to_source(self):
        import server

        server.app.config.update(TESTING=True, WTF_CSRF_ENABLED=False)
        playlist = Playlist(name="Playlist", streamIds=[], streamSourceIds=[], id="playlist-saved")
        playlist_details = SimpleNamespace(playlist=playlist, queue_streams=[], stream_sources=[])
        stream_source = SimpleNamespace(id="source-saved", name="Saved source")
        linked = Mock()
        create_source = Mock(return_value=stream_source)
        update_source = Mock(return_value=stream_source)
        with patch.object(server, "getPlaylistUseCase", SimpleNamespace(execute=lambda playlist_id: playlist)), \
               patch.object(server, "getPlaylistDetailsUseCase", SimpleNamespace(execute=lambda playlist_id: playlist_details)), \
             patch.object(server, "getStreamSourceDetailsUseCase", SimpleNamespace(execute=lambda source_id: stream_source)), \
             patch.object(server, "createStreamSourceUseCase", SimpleNamespace(execute=create_source)), \
             patch.object(server, "updateStreamSourceUseCase", SimpleNamespace(execute=update_source)), \
             patch.object(server, "addStreamSourceToPlaylistUseCase", SimpleNamespace(execute=linked)):
            with server.app.test_client() as client:
                for path, expected in (
                    ("/streamSources/create/playlist-saved", "/playlists/playlist-saved"),
                    ("/streamSources/edit/source-saved", "/streamSources/source-saved"),
                ):
                    with self.subTest(path=path):
                        response = client.post(path, data={
                            "name": "Saved source",
                            "uri": "https://youtube.com/@channel",
                            "isWeb": "y",
                            "streamSourceTypeId": "2",
                            "enableFetch": "y",
                            "backgroundContent": "y",
                            "alwaysDownload": "y",
                        })
                        self.assertEqual(response.status_code, 303)
                        self.assertEqual(response.headers["Location"], expected)
                        self.assertEqual(client.get(response.headers["Location"]).status_code, 200)

        for use_case in (create_source, update_source):
            self.assertTrue(use_case.call_args.kwargs["background_content"])
            self.assertTrue(use_case.call_args.kwargs["always_download"])
            self.assertEqual(use_case.call_args.kwargs["stream_source_type_id"], "2")
        linked.assert_called_once_with("playlist-saved", "source-saved")

    def test_invalid_playlist_form_does_not_redirect_or_save(self):
        import server

        server.app.config.update(TESTING=True, WTF_CSRF_ENABLED=False)
        save = Mock()
        with patch.object(server, "createPlaylistUseCase", SimpleNamespace(execute=save)):
            with server.app.test_client() as client:
                response = client.post("/playlists/create", data={"name": "", "sortOrder": "1"})

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Create new Playlist", response.data)
        save.assert_not_called()

    def test_delete_confirmations_cancel_to_details_and_post_to_indexes(self):
        import server

        server.app.config.update(TESTING=True, WTF_CSRF_ENABLED=False)
        record = SimpleNamespace(id="record-1", name="Saved record")
        lookup = SimpleNamespace(execute=lambda record_id: record)
        delete = Mock()
        with patch.multiple(
            server,
            getPlaylistUseCase=lookup,
            getQueueStreamDetailsUseCase=lookup,
            getStreamSourceDetailsUseCase=lookup,
            deletePlaylistUseCase=SimpleNamespace(execute=delete),
            deleteQueueStreamUseCase=SimpleNamespace(execute=delete),
            deleteStreamSourceUseCase=SimpleNamespace(execute=delete),
        ):
            with server.app.test_client() as client:
                for prefix in ("playlists", "queueStreams", "streamSources"):
                    with self.subTest(prefix=prefix):
                        path = f"/{prefix}/delete/record-1"
                        confirmation = client.get(path, headers={"Referer": "https://example.com/unsafe"})
                        self.assertIn(f'href="/{prefix}/record-1" class="btn">Cancel'.encode(), confirmation.data)
                        self.assertNotIn(b"example.com/unsafe", confirmation.data)
                        response = client.post(path)
                        self.assertEqual(response.status_code, 303)
                        self.assertEqual(response.headers["Location"], f"/{prefix}")
                        with client.session_transaction() as session:
                            self.assertEqual(session.get("_flashes"), [("success", "Deleted 'Saved record' successfully.")])

        self.assertEqual(delete.call_count, 3)

    def test_purge_cancel_returns_to_home(self):
        import server

        server.app.config.update(TESTING=True)
        with server.app.test_client() as client:
            response = client.get("/purge", headers={"Referer": "https://example.com/unsafe"})

        self.assertIn(b'href="/index" class="btn">Cancel', response.data)
        self.assertNotIn(b"example.com/unsafe", response.data)

    def test_playlist_details_renders_audio_metadata_modal(self):
        import server

        server.app.config.update(TESTING=True)
        playlist = Playlist(
            name="Playlist Album",
            streamIds=["stream-1"],
            streamSourceIds=[],
            id="playlist-audio",
        )
        stream = QueueStream(
            name="Song",
            uri="https://youtube.com/watch?v=song123",
            streamSourceName="Source Artist",
            isWeb=True,
            id="stream-1",
        )
        details = SimpleNamespace(playlist=playlist, queue_streams=[stream], stream_sources=[])
        with patch.object(server, "getPlaylistDetailsUseCase", SimpleNamespace(execute=lambda playlist_id: details)):
            with server.app.test_client() as client:
                response = client.get(f"/playlists/{playlist.id}")

        self.assertEqual(response.status_code, 200)
        self.assertIn(b'id="fetch-playlist"', response.data)
        self.assertIn(b'data-playlist-id="playlist-audio"', response.data)
        self.assertIn(b'id="fetch-playlist"', response.data)
        self.assertIn(b'id="queue-stream-count">1</span>', response.data)
        self.assertIn(b'data-refresh-url="/playlists/playlist-audio/queue-streams"', response.data)
        self.assertIn(b'data-stream-id="stream-1"', response.data)
        self.assertIn(b"queueStreamsSection.addEventListener('click'", response.data)
        self.assertIn(b"playlist-fetch-completed", response.data)
        self.assertIn(b'class="toast-container position-fixed top-0 end-0 p-3"', response.data)
        self.assertIn(b"sessionStorage.setItem(fetchTaskStorageKey", response.data)
        self.assertIn(b"resumeActiveFetches", response.data)
        self.assertIn(b"pollDownloadTask(taskId)", response.data)
        self.assertIn(b"resumeActiveDownloads", response.data)
        self.assertIn(b"Download finished:", response.data)
        self.assertIn(b"pollDownloadTask(taskId)", response.data)
        self.assertIn(b"resumeActiveDownloads", response.data)
        self.assertIn(b"pollFetchTask(taskId, taskInfo, matchingButton)", response.data)
        self.assertIn(b"networkFailures >= 5 ? 5000 : 3000", response.data)
        self.assertNotIn(b"A fetch is already running for this playlist.", response.data)
        self.assertIn(b"Playlist fetch started.", response.data)
        self.assertIn(b"spinner-border spinner-border-sm", response.data)
        self.assertIn(b"autohide: false", response.data)
        self.assertIn(b"Fetch completed: ${count} new ${label}.", response.data)
        result_toast = response.data.split(b"function showToast(message, category)", 1)[1].split(b"function createFetchToast", 1)[0]
        self.assertIn(b"bootstrap.Toast.getOrCreateInstance(toast, { autohide: false })", result_toast)
        self.assertIn(b"closeButton.dataset.bsDismiss = 'toast'", result_toast)
        self.assertIn(b"Download audio (MP3)", response.data)
        self.assertIn(b'class="btn content-sized-button audio-download-trigger"', response.data)
        self.assertIn(b"audio-download-trigger", response.data)
        self.assertIn(b"audio-download-modal-content", response.data)
        self.assertIn(b'name="album" type="text" value="Playlist Album"', response.data)
        self.assertIn(b'name="artist" type="text" value="Source Artist"', response.data)
        self.assertIn(b'name="year" type="number"', response.data)
        self.assertIn(b'name="genre" type="text"', response.data)

    def test_playlist_queue_streams_returns_fresh_rows_and_count(self):
        import server

        server.app.config.update(TESTING=True)
        playlist = Playlist(name="Playlist", streamIds=["stream-1", "stream-2"], id="playlist-refresh")
        streams = [
            QueueStream(name="First", id="stream-1"),
            QueueStream(name="Second <track>", id="stream-2"),
        ]
        details = SimpleNamespace(playlist=playlist, queue_streams=streams, stream_sources=[])
        with patch.object(server, "getPlaylistDetailsUseCase", SimpleNamespace(execute=lambda playlist_id: details)):
            with server.app.test_client() as client:
                response = client.get("/playlists/playlist-refresh/queue-streams")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json["count"], 2)
        self.assertIn("Second &lt;track&gt;", response.json["html"])
        self.assertIn('/play/playlist-refresh?index=1', response.json["html"])
        self.assertIn('data-stream-id="stream-2"', response.json["html"])

    @unittest.skipUnless(shutil.which("node"), "Node.js is required to exercise the page JavaScript")
    def test_playlist_refresh_javascript_updates_rows_and_delegated_toggle(self):
        import server

        server.app.config.update(TESTING=True)
        playlist = Playlist(name="Playlist", streamIds=[], streamSourceIds=[], id="playlist-refresh")
        details = SimpleNamespace(playlist=playlist, queue_streams=[], stream_sources=[])
        with patch.object(server, "getPlaylistDetailsUseCase", SimpleNamespace(execute=lambda playlist_id: details)):
            with server.app.test_client() as client:
                page = client.get("/playlists/playlist-refresh").get_data(as_text=True)

        script = "const queueStreamsSection =" + page.split("const queueStreamsSection =", 1)[1].split("</script>", 1)[0]
        harness = r"""
const assert = require('node:assert/strict');
const listeners = {};
const warnings = [];
const calls = [];
const countElement = { textContent: '0' };
const section = {
    dataset: { playlistId: 'playlist-refresh', refreshUrl: '/rows' },
    innerHTML: 'old rows',
    addEventListener(name, callback) { listeners[name] = callback; },
    contains(button) { return button === toggleButton; }
};
const watchedCell = { textContent: '' };
const row = { querySelector() { return watchedCell; } };
const toggleButton = {
    dataset: { playlistId: 'playlist-refresh', streamId: 'stream-2' },
    textContent: '',
    closest(selector) { return selector === 'tr' ? row : this; }
};
global.document = {
    getElementById(id) { return id === 'queue-streams-section' ? section : countElement; },
    addEventListener(name, callback) { listeners[name] = callback; }
};
global.showToast = (message, category) => warnings.push({ message, category });
global.alert = message => { throw new Error(message); };
let response = { ok: true, json: async () => ({ html: 'new rows', count: 2 }) };
global.fetch = async (url, options) => { calls.push({ url, options }); return response; };
"""
        checks = r"""
(async () => {
    await listeners['playlist-fetch-completed']({ detail: { playlistId: 'another-playlist' } });
    assert.equal(calls.length, 0);
    await listeners['playlist-fetch-completed']({ detail: { playlistId: 'playlist-refresh' } });
    assert.equal(section.innerHTML, 'new rows');
    assert.equal(countElement.textContent, 2);
    assert.equal(calls[0].url, '/rows');
    response = { ok: false };
    await listeners['playlist-fetch-completed']({ detail: { playlistId: 'playlist-refresh' } });
    assert.equal(section.innerHTML, 'new rows');
    assert.equal(warnings[0].category, 'warning');
    response = { ok: true, json: async () => ({ success: true, watched: true }) };
    let prevented = false;
    await listeners.click({ target: toggleButton, preventDefault() { prevented = true; } });
    assert.equal(prevented, true);
    assert.equal(watchedCell.textContent, 'Yes');
    assert.equal(calls[2].url, '/playlist/playlist-refresh/toggle_watched/stream-2');
    assert.equal(calls[2].options.method, 'POST');
    response = { ok: true, json: async () => ({ success: true, watched: false }) };
    await listeners.click({ target: toggleButton, preventDefault() {} });
    assert.equal(watchedCell.textContent, '');
})().catch(error => { console.error(error); process.exitCode = 1; });
"""
        result = subprocess.run(
            [shutil.which("node"), "-"], input=harness + script + checks,
            capture_output=True, text=True, encoding="utf-8", check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)

    @unittest.skipUnless(shutil.which("node"), "Node.js is required to exercise the page JavaScript")
    def test_fetch_polling_recovers_from_transient_network_failure(self):
        import server

        server.app.config.update(TESTING=True)
        playlist = Playlist(name="Playlist", streamIds=[], streamSourceIds=[], id="playlist-poll")
        details = SimpleNamespace(playlist=playlist, queue_streams=[], stream_sources=[])
        with patch.object(server, "getPlaylistDetailsUseCase", SimpleNamespace(execute=lambda playlist_id: details)):
            with server.app.test_client() as client:
                page = client.get("/playlists/playlist-poll").get_data(as_text=True)

        script = "const fetchTaskStorageKey" + page.split("const fetchTaskStorageKey", 1)[1].split("</script>", 1)[0]
        harness = r"""
const assert = require('node:assert/strict');
const listeners = {};
const delays = [];
const removedTasks = [];
const shownToasts = [];
let requests = 0;
global.document = {
    readyState: 'loading',
    addEventListener(name, callback) { listeners[name] = callback; },
    dispatchEvent() { return true; },
    getElementById() { return null; }
};
global.sessionStorage = { getItem() { return '{}'; }, setItem() {}, removeItem() {} };
global.window = { setTimeout(callback, delay) { delays.push(delay); callback(); } };
global.CustomEvent = class CustomEvent { constructor(name, options) { this.name = name; this.detail = options.detail; } };
global.fetch = async () => {
    requests += 1;
    if (requests === 1) throw new TypeError('temporary network failure');
    return { status: 200, ok: true, json: async () => ({ status: 'completed', resultCount: 2 }) };
};
"""
        checks = r"""
showToast = (message, category) => shownToasts.push({ message, category });
removeStoredFetchTask = taskId => removedTasks.push(taskId);
(async () => {
    await pollFetchTask('task-recovery', { playlistId: 'playlist-poll' }, null);
    assert.equal(requests, 2);
    assert.deepEqual(delays, [3000, 3000]);
    assert.deepEqual(removedTasks, ['task-recovery']);
    assert.deepEqual(shownToasts, [{ message: 'Fetch completed: 2 new QueueStreams.', category: 'success' }]);
    assert.equal(activeFetchPolls.has('task-recovery'), false);
})().catch(error => { console.error(error); process.exitCode = 1; });
"""
        result = subprocess.run(
            [shutil.which("node"), "-"], input=harness + script + checks,
            capture_output=True, text=True, encoding="utf-8", check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)

    @unittest.skipUnless(shutil.which("node"), "Node.js is required to exercise the page JavaScript")
    def test_fetch_start_refreshes_csrf_and_handles_html_errors(self):
        import server

        server.app.config.update(TESTING=True)
        playlist = Playlist(name="Playlist", streamIds=[], streamSourceIds=[], id="playlist-start")
        details = SimpleNamespace(playlist=playlist, queue_streams=[], stream_sources=[])
        with patch.object(server, "getPlaylistDetailsUseCase", SimpleNamespace(execute=lambda playlist_id: details)):
            with server.app.test_client() as client:
                page = client.get("/playlists/playlist-start").get_data(as_text=True)

        script = "const fetchTaskStorageKey" + page.split("const fetchTaskStorageKey", 1)[1].split("</script>", 1)[0]
        harness = r"""
const assert = require('node:assert/strict');
const requests = [];
const outcomes = [];
let failStart = false;
global.document = {
    readyState: 'loading',
    addEventListener() {},
    getElementById() { return null; }
};
global.fetch = async (url, options) => {
    requests.push({ url, options });
    if (url === '/fetch/csrf-token') {
        return { status: 200, ok: true, json: async () => ({ csrfToken: 'fresh-token' }) };
    }
    if (failStart) {
        return { status: 400, ok: false, json: async () => { throw new SyntaxError("Unexpected token '<'"); } };
    }
    return { status: 202, ok: true, json: async () => ({ taskId: 'task-1' }) };
};
"""
        checks = r"""
createFetchToast = () => ({ messageText: {} });
storeFetchTask = () => true;
pollFetchTask = async (taskId, taskInfo, button) => { button.disabled = false; };
finishFetchTask = async (taskId, toast, message, category) => outcomes.push({ message, category });
(async () => {
    const button = { dataset: { startUrl: '/fetch/playlist-start', csrfToken: 'expired-token', playlistId: 'playlist-start' } };
    await startPlaylistFetch(button);
    assert.equal(requests[0].url, '/fetch/csrf-token');
    assert.equal(requests[0].options.cache, 'no-store');
    assert.equal(requests[1].options.headers['X-CSRFToken'], 'fresh-token');
    assert.equal(button.disabled, false);
    failStart = true;
    await startPlaylistFetch(button);
    assert.deepEqual(outcomes, [{ message: 'Could not start playlist fetch (HTTP 400). Reload the page and try again.', category: 'danger' }]);
    assert.equal(button.disabled, false);
})().catch(error => { console.error(error); process.exitCode = 1; });
"""
        result = subprocess.run(
            [shutil.which("node"), "-"], input=harness + script + checks,
            capture_output=True, text=True, encoding="utf-8", check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_playlist_queue_streams_empty_response_preserves_flashes(self):
        import server

        server.app.config.update(TESTING=True)
        playlist = Playlist(name="Empty", streamIds=[], id="playlist-empty")
        details = SimpleNamespace(playlist=playlist, queue_streams=[], stream_sources=[])
        with patch.object(server, "getPlaylistDetailsUseCase", SimpleNamespace(execute=lambda playlist_id: details)):
            with server.app.test_client() as client:
                with client.session_transaction() as session:
                    session["_flashes"] = [("success", "Saved")]
                response = client.get("/playlists/playlist-empty/queue-streams")
                with client.session_transaction() as session:
                    self.assertEqual(session.get("_flashes"), [("success", "Saved")])

        self.assertEqual(response.json["count"], 0)
        self.assertIn("No QueueStreams", response.json["html"])

    def test_playlist_queue_streams_missing_playlist_returns_404(self):
        import server

        server.app.config.update(TESTING=True)
        with patch.object(server, "getPlaylistDetailsUseCase", SimpleNamespace(execute=lambda playlist_id: None)):
            with server.app.test_client() as client:
                response = client.get("/playlists/missing/queue-streams")

        self.assertEqual(response.status_code, 404)

    def test_toggle_watched_returns_updated_boolean(self):
        import server

        server.app.config.update(TESTING=True, WTF_CSRF_ENABLED=False)
        watched_states = iter([True, None])
        with patch.object(server, "toggleWatchedUseCase", SimpleNamespace(execute=lambda stream_id: SimpleNamespace(watched=next(watched_states)))):
            with server.app.test_client() as client:
                watched_response = client.post("/playlist/playlist-refresh/toggle_watched/stream-1")
                unwatched_response = client.post("/playlist/playlist-refresh/toggle_watched/stream-1")

        self.assertEqual(watched_response.json, {"success": True, "watched": True})
        self.assertEqual(unwatched_response.json, {"success": True, "watched": False})


class DownloadNamingTests(unittest.TestCase):
    def test_thumbnail_saves_once_with_stable_cover_name(self):
        with tempfile.TemporaryDirectory(dir="tests") as output_directory:
            with patch(
                "infrastructure.providers.ytdlp_stream_download_provider.urlopen",
                return_value=io.BytesIO(b"image-data"),
            ) as urlopen_mock:
                first_path = YtDlpStreamDownloadProvider._save_thumbnail(
                    "https://i.ytimg.com/playlist.jpg", output_directory, "cover-playlist"
                )
                second_path = YtDlpStreamDownloadProvider._save_thumbnail(
                    "https://i.ytimg.com/other.jpg", output_directory, "cover-playlist"
                )

            with open(first_path, "rb") as image_file:
                image_data = image_file.read()

        self.assertEqual(os.path.basename(first_path), "cover-playlist.jpg")
        self.assertEqual(second_path, first_path)
        self.assertEqual(image_data, b"image-data")
        urlopen_mock.assert_called_once()

    def test_thumbnail_download_rejects_non_youtube_and_non_https_urls(self):
        with tempfile.TemporaryDirectory(dir="tests") as output_directory:
            with patch("infrastructure.providers.ytdlp_stream_download_provider.urlopen") as urlopen_mock:
                http_path = YtDlpStreamDownloadProvider._save_thumbnail(
                    "http://i.ytimg.com/playlist.jpg", output_directory, "cover-playlist"
                )
                external_path = YtDlpStreamDownloadProvider._save_thumbnail(
                    "https://example.com/playlist.jpg", output_directory, "cover-playlist"
                )
                malformed_path = YtDlpStreamDownloadProvider._save_thumbnail(
                    "https://i.ytimg.com:invalid/playlist.jpg", output_directory, "cover-playlist"
                )

        self.assertIsNone(http_path)
        self.assertIsNone(external_path)
        self.assertIsNone(malformed_path)
        urlopen_mock.assert_not_called()

    def test_audio_download_writes_user_metadata_and_track_number_to_id3(self):
        class FakeYoutubeDL:
            def __init__(self, options):
                self.options = dict(options)

            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc_value, traceback):
                return False

            def extract_info(self, uri, download):
                if not download:
                    return {"title": "Extractor title"}

                path = self.options["outtmpl"].replace("%(ext)s", "mp3")
                os.makedirs(os.path.dirname(path), exist_ok=True)
                with open(path, "wb"):
                    pass
                return {"filepath": path}

        metadata = AudioDownloadMetadata(
            title="A Song: Original Title",
            album="Album Name",
            artist="Artist Name",
            year="2022",
            genre="Jazz",
            track_number=2,
            track_total=8,
        )
        with tempfile.TemporaryDirectory(dir="tests") as storage_path:
            with patch("infrastructure.providers.ytdlp_stream_download_provider.yt_dlp.YoutubeDL", FakeYoutubeDL), \
                 patch("infrastructure.providers.ytdlp_stream_download_provider.getDateTimeAsNumber", return_value=20261111123456):
                path = YtDlpStreamDownloadProvider(storage_path).download_stream(
                    "https://example.com/song",
                    "Playlist",
                    audio_only=True,
                    metadata=metadata,
                )

            tags = ID3(path)

        self.assertIn("Album_Name", path)
        self.assertEqual(tags["TIT2"].text[0], metadata.title)
        self.assertEqual(tags["TALB"].text[0], metadata.album)
        self.assertEqual(tags["TPE1"].text[0], metadata.artist)
        self.assertEqual(str(tags["TDRC"].text[0]), metadata.year)
        self.assertEqual(tags["TCON"].text[0], metadata.genre)
        self.assertEqual(tags["TRCK"].text[0], "2/8")

    def test_audio_http_403_retries_with_combined_format_and_succeeds(self):
        formats = []

        class RecoveryYoutubeDL:
            def __init__(self, options):
                self.options = dict(options)
                formats.append(self.options["format"])

            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc_value, traceback):
                return False

            def extract_info(self, uri, download):
                if not download:
                    return {"title": "Recovered video"}
                if self.options["format"] == "bestaudio[ext=m4a]/bestaudio[ext=webm]/bestaudio/best":
                    raise __import__("yt_dlp").utils.DownloadError("HTTP Error 403: Forbidden")
                path = self.options["outtmpl"].replace("%(ext)s", "mp3")
                os.makedirs(os.path.dirname(path), exist_ok=True)
                with open(path, "wb"):
                    pass
                return {"filepath": path}

        metadata = AudioDownloadMetadata(
            title="Recovered video",
            album="Album",
            artist=None,
            year=None,
            genre=None,
            track_number=1,
            track_total=1,
        )
        with tempfile.TemporaryDirectory(dir="tests") as storage_path:
            with patch("infrastructure.providers.ytdlp_stream_download_provider.yt_dlp.YoutubeDL", RecoveryYoutubeDL):
                path = YtDlpStreamDownloadProvider(storage_path).download_stream(
                    "https://youtube.com/watch?v=recovery",
                    "Playlist",
                    audio_only=True,
                    metadata=metadata,
                )

        self.assertTrue(path.endswith(".mp3"))
        self.assertEqual(formats[1], "bestaudio[ext=m4a]/bestaudio[ext=webm]/bestaudio/best")
        self.assertEqual(formats[2], "18/bestaudio[ext=m4a]/bestaudio[ext=webm]/bestaudio/best")

    def test_audio_http_403_retries_with_combined_format_before_error(self):
        formats = []

        class ForbiddenOnceYoutubeDL:
            def __init__(self, options):
                self.options = dict(options)
                formats.append(self.options["format"])

            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc_value, traceback):
                return False

            def extract_info(self, uri, download):
                if download:
                    raise __import__("yt_dlp").utils.DownloadError("HTTP Error 403: Forbidden")
                return {"title": "Restricted video"}

        metadata = AudioDownloadMetadata(
            title="Restricted video",
            album="Album",
            artist=None,
            year=None,
            genre=None,
            track_number=1,
            track_total=1,
        )
        with tempfile.TemporaryDirectory(dir="tests") as storage_path:
            with patch("infrastructure.providers.ytdlp_stream_download_provider.yt_dlp.YoutubeDL", ForbiddenOnceYoutubeDL):
                with self.assertRaisesRegex(RuntimeError, "No usable format succeeded"):
                    YtDlpStreamDownloadProvider(storage_path).download_stream(
                        "https://youtube.com/watch?v=restricted",
                        "Playlist",
                        audio_only=True,
                        metadata=metadata,
                    )

        self.assertEqual(len(formats), 3)
        self.assertEqual(formats[0], "bestaudio[ext=m4a]/bestaudio[ext=webm]/bestaudio/best")
        self.assertEqual(formats[1], "bestaudio[ext=m4a]/bestaudio[ext=webm]/bestaudio/best")
        self.assertEqual(formats[2], "18/bestaudio[ext=m4a]/bestaudio[ext=webm]/bestaudio/best")

    def test_audio_http_403_raises_actionable_download_error(self):
        class ForbiddenYoutubeDL:
            def __init__(self, options):
                self.options = dict(options)

            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc_value, traceback):
                return False

            def extract_info(self, uri, download):
                if download:
                    raise __import__("yt_dlp").utils.DownloadError("HTTP Error 403: Forbidden")
                return {"title": "Restricted video"}

        metadata = AudioDownloadMetadata(
            title="Restricted video",
            album="Album",
            artist=None,
            year=None,
            genre=None,
            track_number=1,
            track_total=1,
        )
        with tempfile.TemporaryDirectory(dir="tests") as storage_path:
            with patch("infrastructure.providers.ytdlp_stream_download_provider.yt_dlp.YoutubeDL", ForbiddenYoutubeDL):
                with self.assertRaisesRegex(RuntimeError, "HTTP 403 Forbidden"):
                    YtDlpStreamDownloadProvider(storage_path).download_stream(
                        "https://youtube.com/watch?v=restricted",
                        "Playlist",
                        audio_only=True,
                        metadata=metadata,
                    )

    def test_video_and_audio_filenames_include_timestamp_and_sanitized_title(self):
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
                    return {"title": "My Video: Episode 1"}
                extension = "mp3" if self.options.get("postprocessors") else "mp4"
                return {"filepath": self.options["outtmpl"].replace("%(ext)s", extension)}

        with tempfile.TemporaryDirectory(dir="tests") as storage_path:
            provider = YtDlpStreamDownloadProvider(storage_path)
            with patch("infrastructure.providers.ytdlp_stream_download_provider.yt_dlp.YoutubeDL", FakeYoutubeDL), \
                 patch("infrastructure.providers.ytdlp_stream_download_provider.getDateTimeAsNumber", return_value=20261111123456):
                video_path = provider.download_stream("https://example.com/video", "Playlist")
                audio_path = provider.download_stream("https://example.com/video", "Playlist", audio_only=True)

        video_name = os.path.basename(video_path)
        self.assertTrue(video_name.startswith("20261111123456_"))
        self.assertEqual(video_name, video_name.lower())
        self.assertNotIn(" ", video_name)
        self.assertNotIn(":", video_name)
        self.assertTrue(video_name.endswith(".mp4"))
        self.assertTrue(audio_path.endswith(".mp3"))
        self.assertEqual([call[2] for call in FakeYoutubeDL.calls], [False, True, False, True])