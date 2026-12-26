import json
import os
import threading
import time
import uuid
from collections import deque
from datetime import date

from flask import Flask, render_template, request, redirect, url_for, flash, jsonify, abort
from flask_wtf import CSRFProtect
from flask_wtf.csrf import generate_csrf
from flask_bootstrap import Bootstrap5

from forms.PlaylistForm import *
from forms.QueueStreamForm import *
from forms.StreamSourceForm import *
from forms.YoutubePlaylistForm import *

from Settings import *
from composition_root import CompositionRoot
from infrastructure.logging_setup import setupLogging
from exceptions.domain_exceptions import StreamSourceError
from enums.StreamSourceType import StreamSourceType

app = Flask(__name__)
csrf = CSRFProtect(app) 
app.secret_key = "foo"# TODO, add to settings
bootstrap = Bootstrap5(app)
settings = Settings()
setupLogging(settings.logLevel, settings.logDirPath, settings.invalidLogLevel)

@app.context_processor
def injectDebugTools():
    return {"debugTools": settings.debugTools}

application = CompositionRoot()

getAllPlaylistsUseCase = application.get_all_playlists
getAllQueueStreamsUseCase = application.get_all_queue_streams
getAllStreamSourcesUseCase = application.get_all_stream_sources
createPlaylistUseCase = application.create_playlist
createPlaylistFromYoutubeUseCase = application.create_playlist_from_youtube
getPlaylistDetailsUseCase = application.get_playlist_details
getPlaylistUseCase = application.get_playlist
getQueueStreamDetailsUseCase = application.get_queue_stream_details
getQueueStreamPlaybackUrlsUseCase = application.get_queue_stream_playback_urls
fetchPlaylistUseCase = application.fetch_playlist
downloadPlaylistUseCase = application.download_playlist
updatePlaylistUseCase = application.update_playlist
updateQueueStreamUseCase = application.update_queue_stream
deletePlaylistUseCase = application.delete_playlist
deleteQueueStreamUseCase = application.delete_queue_stream
createQueueStreamUseCase = application.create_queue_stream
createStreamSourceUseCase = application.create_stream_source
updateStreamSourceUseCase = application.update_stream_source
deleteStreamSourceUseCase = application.delete_stream_source
toggleWatchedUseCase = application.toggle_queue_stream_watched
addStreamToPlaylistUseCase = application.add_stream_to_playlist
addStreamSourceToPlaylistUseCase = application.add_stream_source_to_playlist
copyQueueStreamToPlaylistsUseCase = application.copy_queue_stream_to_playlists
getStreamSourceDetailsUseCase = application.get_stream_source_details
resetStreamSourceFetchUseCase = application.reset_stream_source_fetch
dryRunStreamSourceFetchUseCase = application.dry_run_stream_source_fetch
probeStreamUrlUseCase = application.probe_stream_url
getSoftDeletedEntitiesUseCase = application.get_soft_deleted_entities
pruneWatchedQueueStreamsUseCase = application.prune_watched_queue_streams
purgeSoftDeletedEntitiesUseCase = application.purge_soft_deleted_entities

print("Initializing ServerRefactor")

fetchTasks = {}
activeFetchTasks = {}
downloadTasks = {}
activeDownloadTasks = {}
downloadTasksLock = threading.Lock()
fetchTasksLock = threading.Lock()
fetchTaskRetentionSeconds = 300
downloadTaskRetentionSeconds = 300


def cleanupFetchTasks(now=None):
    now = now or time.time()
    expiredTaskIds = [
        taskId
        for taskId, task in fetchTasks.items()
        if task["status"] in {"completed", "failed"}
        and now - task["finishedAt"] >= fetchTaskRetentionSeconds
    ]
    for taskId in expiredTaskIds:
        task = fetchTasks.pop(taskId)
        if activeFetchTasks.get(task["playlistId"]) == taskId:
            activeFetchTasks.pop(task["playlistId"], None)


def cleanupDownloadTasks(now=None):
    now = now or time.time()
    expiredTaskIds = [
        taskId
        for taskId, task in downloadTasks.items()
        if task["status"] in {"completed", "failed"}
        and now - task["finishedAt"] >= downloadTaskRetentionSeconds
    ]
    for taskId in expiredTaskIds:
        task = downloadTasks.pop(taskId)
        if activeDownloadTasks.get(task["playlistId"]) == taskId:
            activeDownloadTasks.pop(task["playlistId"], None)
              
@app.route("/")
@app.route("/index")
def index():
    default_id = settings.defaultPlaylistId
    is_default_valid = bool(default_id and getPlaylistUseCase.execute(default_id))
    return render_template("index.html", defaultPlaylistId=settings.defaultPlaylistId, isDefaultValid=is_default_valid)

DEBUG_RECORD_FOLDERS = {"playlist": "Playlist", "queueStream": "QueueStream", "streamSource": "StreamSource"}

def _debugRecordPath(kind: str, id: str) -> str:
    folder = DEBUG_RECORD_FOLDERS.get(kind)
    if not settings.debugTools or folder is None or os.path.basename(id) != id:
        abort(404)
    filepath = os.path.join(settings.localStoragePath, folder, f"{id}.json")
    if not os.path.isfile(filepath):
        abort(404)
    return filepath

@app.route("/debug/record/<kind>/<id>")
def debugRecord(kind: str, id: str):
    filepath = _debugRecordPath(kind, id)
    with open(filepath, encoding="utf-8") as file:
        content = json.dumps(json.load(file), indent=2, ensure_ascii=False)
    return render_template("debug/record.html", kind=kind, id=id, content=content)

@app.route("/debug/record/<kind>/<id>/open", methods=["POST"])
def debugOpenRecord(kind: str, id: str):
    filepath = _debugRecordPath(kind, id)
    if not hasattr(os, "startfile"):
        flash("Opening files is only supported on Windows.", "error")
    else:
        try:
            os.startfile(filepath)
        except OSError as e:
            flash(f"Could not open the file: {e}", "error")
    return redirect(url_for("debugRecord", kind=kind, id=id), code=303)

@app.route("/debug/streamSources/<id>/reset", methods=["POST"])
def debugResetStreamSource(id: str):
    if not settings.debugTools:
        abort(404)
    try:
        streamSource = resetStreamSourceFetchUseCase.execute(id)
    except StreamSourceError:
        abort(404)
    flash(f"Reset fetched IDs for '{streamSource.name}'.", "success")
    return redirect(url_for("streamSourcesDetails", id=id), code=303)

@app.route("/debug/streamSources/<id>/dry-run", methods=["POST"])
def debugDryRunStreamSource(id: str):
    if not settings.debugTools:
        abort(404)
    try:
        candidates = dryRunStreamSourceFetchUseCase.execute(id, settings.fetchLimitSingleSource)
    except StreamSourceError as e:
        flash(str(e), "error")
        return redirect(url_for("streamSourcesDetails", id=id), code=303)
    except Exception as e:
        flash(f"Dry run failed: {e}", "error")
        return redirect(url_for("streamSourcesDetails", id=id), code=303)
    return render_template("debug/dry_run.html", streamSourceId=id, candidates=candidates)

@app.route("/debug/probe")
def debugProbe():
    if not settings.debugTools:
        abort(404)
    url = request.args.get("url", "").strip()
    metadata = None
    if url:
        try:
            metadata = probeStreamUrlUseCase.execute(url)
        except ValueError as e:
            flash(str(e), "error")
        except Exception as e:
            flash(f"Probe failed: {e}", "error")
    return render_template("debug/probe.html", url=url, metadata=metadata)

@app.route("/debug/tasks")
def debugTasks():
    if not settings.debugTools:
        abort(404)
    tasks = []
    with fetchTasksLock:
        for taskId, task in fetchTasks.items():
            tasks.append({"kind": "fetch", "taskId": taskId, **_copyTaskFields(task)})
    with downloadTasksLock:
        for taskId, task in downloadTasks.items():
            tasks.append({"kind": "download", "taskId": taskId, **_copyTaskFields(task)})
    return render_template("debug/tasks.html", tasks=tasks)

def _copyTaskFields(task: dict) -> dict:
    return {key: list(value) if isinstance(value, list) else value for key, value in task.items()}

DEBUG_LOG_TAIL_LINES = 200

@app.route("/debug/logs")
def debugLogs():
    if not settings.debugTools:
        abort(404)
    # Today's log is written by setupLogging to <logDirPath>/<YYYY-MM-DD>.log.
    filename = date.today().isoformat() + ".log"
    content = None
    if settings.logDirPath:
        filepath = os.path.join(settings.logDirPath, filename)
        if os.path.isfile(filepath):
            with open(filepath, encoding="utf-8", errors="replace") as file:
                content = "".join(deque(file, maxlen=DEBUG_LOG_TAIL_LINES))
    return render_template("debug/logs.html", filename=filename, content=content, lineCount=DEBUG_LOG_TAIL_LINES)


@app.route("/help")
@app.route("/docs")
def help():
    return render_template("help.html")

@app.route("/error")
def error():
    errorMessage = request.args.get("errorMessage", "An unspecified error has occurred! Please check the logs for details.")
    return renderError(errorMessage)

def renderError(errorMessage: str):
    return render_template("error.html", errorMessage= errorMessage)

@app.route("/playlists/from-youtube", methods=["GET", "POST"])
def playlistsFromYoutube():
    errorMessage = None
    form = YoutubePlaylistForm()
    if request.method == "POST" and form.validate_on_submit():
        try:
            playlistId = createPlaylistFromYoutubeUseCase.execute(
                url=form.url.data,
                name=form.name.data or None,
                description=form.description.data or None,
                play_watched_streams=form.playWatchedStreams.data,
                allow_duplicates=form.allowDuplicates.data,
                favorite=form.favorite.data,
                sort_order=form.sortOrder.data
            ).id # Assuming the use case returns the playlist with its new ID
            
            flash(f"Created playlist from YouTube URL", "success")

            return redirect(url_for("playlistsDetails", id=playlistId), code=303)
        except Exception as e:
            flash(f"Error creating playlist: {str(e)}", "error")
    
    return render_template("form.html", title="Create new Playlist from YouTube", form=form, errorMessage=errorMessage)

@app.route("/playlists")
def playlistsIndex():
    playlists = getAllPlaylistsUseCase.execute()
    return render_template("playlists/index.html", playlists= playlists)

@app.route("/playlists/<id>")
def playlistsDetails(id: str):
    detailsDto = getPlaylistDetailsUseCase.execute(id)
    if not detailsDto:
        flash(f"Playlist {id} was not found.", "error")
        return playlistsIndex()
    
    playlist = detailsDto.playlist
    queueStreams = detailsDto.queue_streams
    streamSources = detailsDto.stream_sources
    sourceNames = {stream.streamSourceName for stream in queueStreams if stream.streamSourceName}
    audioArtist = next(iter(sourceNames)) if len(sourceNames) == 1 else ""
    enumerateQueueStreams = enumerate(queueStreams) if queueStreams else None
    return render_template(
        "playlists/details.html",
        playlist=playlist,
        enumerateQueueStreams=enumerateQueueStreams,
        streamSources=streamSources,
        audioArtist=audioArtist,
    )

@app.route("/playlists/<id>/queue-streams")
def playlistQueueStreams(id: str):
    detailsDto = getPlaylistDetailsUseCase.execute(id)
    if not detailsDto:
        return jsonify({"error": "Playlist not found."}), 404

    queueStreams = detailsDto.queue_streams
    return jsonify({
        "count": len(detailsDto.playlist.streamIds),
        "html": render_template(
            "playlists/_queue_streams.html",
            playlist=detailsDto.playlist,
            enumerateQueueStreams=enumerate(queueStreams) if queueStreams else None,
        ),
    })

@app.route("/playlist/<playlistId>/toggle_watched/<streamId>", methods=["POST"])
def toggleWatched(playlistId: str, streamId: str):
    try:
        queueStream = toggleWatchedUseCase.execute(streamId)
        return jsonify({"success": True, "watched": bool(queueStream.watched)})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500
    
@app.route("/playlists/create", methods=["GET", "POST"])
def playlistsCreate():
    errorMessage = None
    form = PlaylistForm()
    
    if request.method == "POST" and form.validate_on_submit():
        try:
            playlist = createPlaylistUseCase.execute(
                name=form.name.data,
                description=form.description.data or None,
                play_watched_streams=form.playWatchedStreams.data,
                allow_duplicates=form.allowDuplicates.data,
                favorite=form.favorite.data,
                sort_order=form.sortOrder.data
            )
            flash(f"Created playlist: {playlist.name}", "success")
            return redirect(url_for("playlistsDetails", id=playlist.id), code=303)
        except Exception as e:
            flash(f"Error creating playlist: {str(e)}", "error")
    
    return render_template("form.html", title="Create new Playlist", form=form, errorMessage=errorMessage)


@app.route("/playlists/edit/<id>", methods=["GET", "POST"])
def playlistsEdit(id: str):
    errorMessage = None
    form = PlaylistForm()
    
    try:
        playlist = getPlaylistUseCase.execute(id)
        if not playlist:
            flash(f"Playlist {id} was not found.", "error")
            return playlistsIndex()
        
        if request.method == "GET":
            form.name.data = playlist.name
            form.playWatchedStreams.data = playlist.playWatchedStreams
            form.allowDuplicates.data = playlist.allowDuplicates
            form.description.data = playlist.description
            form.favorite.data = playlist.favorite
            form.sortOrder.data = playlist.sortOrder
        elif request.method == "POST" and form.validate_on_submit():
            updateResult = updatePlaylistUseCase.execute(
                playlist_id=id,
                name=form.name.data,
                description=form.description.data or None,
                play_watched_streams=form.playWatchedStreams.data,
                allow_duplicates=form.allowDuplicates.data,
                favorite=form.favorite.data,
                sort_order=form.sortOrder.data
            )
            flash(f"Updated playlist: {updateResult.name}", "success")
            return redirect(url_for("playlistsDetails", id=id), code=303)
    except Exception as e:
        errorMessage = f"Error updating playlist: {str(e)}"
        flash(errorMessage, "error")
    
    return render_template("form.html", title=f"Edit {playlist.name if 'playlist' in locals() and playlist else id}", form=form, errorMessage=errorMessage)

@app.route("/playlists/delete/<id>", methods=["GET", "POST"])
def playlistsDelete(id: str):
    try:
        playlist = getPlaylistUseCase.execute(id)
        if not playlist:
            flash(f"Playlist {id} was not found.", "error")
            return playlistsDetails(id)
        
        if request.method == "POST":
            deletePlaylistUseCase.execute(id)
            flash(f"Deleted '{playlist.name}' successfully.", "success")
            return redirect(url_for("playlistsIndex"), code=303)
    except Exception as e:
        flash(f"Error deleting playlist: {str(e)}", "error")

    return render_template("confirm_action.html", 
                           title="Confirm Delete", 
                           message=f"Are you sure you want to delete '{playlist.name if 'playlist' in locals() else id}'?",
                           action_url=url_for("playlistsDelete", id=id),
                           cancel_url=url_for("playlistsDetails", id=id))

@app.route("/queueStreams")
def queueStreamsIndex():
    queueStreams = getAllQueueStreamsUseCase.execute()
    return render_template("queueStreams/index.html", queueStreams= queueStreams)

@app.route("/queueStreams/<id>")
def queueStreamsDetails(id: str):
    queueStream = getQueueStreamDetailsUseCase.execute(id)
    if not queueStream:
        flash(f"QueueStream {id} was not found.", "error")
        return queueStreamsIndex()
    playlists = getAllPlaylistsUseCase.execute()
    return render_template("queueStreams/details.html", queueStream= queueStream, playlists= playlists)

@app.route("/queueStreams/create/<playlistId>", methods=["GET", "POST"])
def queueStreamsCreate(playlistId: str):
    playlist = getPlaylistUseCase.execute(playlistId)
    if(not playlist):
        flash(f"Playlist {playlistId} was not found.", "error")
        return queueStreamsIndex()
    
    errorMessage = None
    form = QueueStreamForm()
    
    if request.method == "POST":
        if(form.validate_on_submit()):
            try:
                createResult = createQueueStreamUseCase.execute(
                    name=form.name.data,
                    uri=form.uri.data,
                    is_web=form.isWeb.data,
                    stream_source_id=form.streamSourceId.data or None,
                    stream_source_name=form.streamSourceName.data or None,
                    watched=form.watched.data,
                    background_content=form.backgroundContent.data,
                    playtime_seconds=form.playtimeSeconds.data,
                    remote_id=form.remoteId.data or None,
                )
            except ValueError as error:
                errorMessage = str(error)
                return render_template("form.html", title="Create new QueueStream", form=form, errorMessage=errorMessage)
            
            if(createResult):
                addStreamToPlaylistUseCase.execute(playlistId, createResult.id)
                return redirect(url_for("playlistsDetails", id=playlistId), code=303)
    
    return render_template("form.html", title= "Create new QueueStream", form= form, errorMessage= errorMessage)

@app.route("/queueStreams/edit/<id>", methods=["GET", "POST"])
def queueStreamsEdit(id: str):
    errorMessage = None
    form = QueueStreamForm()

    try:
        queueStream = getQueueStreamDetailsUseCase.execute(id)
        if not queueStream:
            flash(f"QueueStream with {id} was not found.", "error")
            return queueStreamsIndex()

        if request.method == "GET":
            form.name.data = queueStream.name
            form.uri.data = queueStream.uri
            form.isWeb.data = queueStream.isWeb
            form.streamSourceId.data = queueStream.streamSourceId
            form.streamSourceName.data = queueStream.streamSourceName
            form.watched.data = queueStream.watched
            form.backgroundContent.data = queueStream.backgroundContent
            form.playtimeSeconds.data = queueStream.playtimeSeconds
            form.remoteId.data = queueStream.remoteId
        elif request.method == "POST":
            if form.validate_on_submit():
                updateResult = updateQueueStreamUseCase.execute(
                    queue_stream_id=id,
                    name=form.name.data,
                    uri=form.uri.data,
                    is_web=form.isWeb.data,
                    stream_source_id=form.streamSourceId.data or None,
                    stream_source_name=form.streamSourceName.data or None,
                    watched=form.watched.data,
                    background_content=form.backgroundContent.data,
                    playtime_seconds=form.playtimeSeconds.data,
                    remote_id=form.remoteId.data or None,
                )
                if updateResult:
                    return redirect(url_for("queueStreamsDetails", id=id), code=303)
                errorMessage = f"Could not update QueueStream {id}"
            else:
                errorMessage = "Invalid form values"
    except Exception as e:
        errorMessage = f"Error updating QueueStream: {str(e)}"
        flash(errorMessage, "error")

    title = f"Edit {queueStream.name}" if 'queueStream' in locals() and queueStream else f"Edit {id}"
    return render_template("form.html", title=title, form=form, errorMessage=errorMessage)

@app.route("/queueStreams/delete/<id>", methods=["GET", "POST"])
def queueStreamsDelete(id: str):
    try:
        queueStream = getQueueStreamDetailsUseCase.execute(id)
        if not queueStream:
            flash(f"QueueStream {id} was not found!", "error")
            return queueStreamsIndex()

        if request.method == "POST":
            deleteQueueStreamUseCase.execute(id)
            flash(f"Deleted '{queueStream.name}' successfully.", "success")
            return redirect(url_for("queueStreamsIndex"), code=303)
    except Exception as e:
        flash(f"Error deleting QueueStream: {str(e)}", "error")
        return queueStreamsIndex()

    return render_template("confirm_action.html",
                           title="Confirm Delete",
                           message=f"Are you sure you want to delete '{queueStream.name}'?",
                           action_url=url_for("queueStreamsDelete", id=id),
                           cancel_url=url_for("queueStreamsDetails", id=id))

@app.route("/streamSources")
def streamSourcesIndex():
    streamSources = getAllStreamSourcesUseCase.execute()
    return render_template("streamSources/index.html", streamSources=streamSources)

@app.route("/streamSources/<id>")
def streamSourcesDetails(id: str):
    streamSource = getStreamSourceDetailsUseCase.execute(id)
    if not streamSource:
        flash(f"StreamSource {id} was not found.", "error")
        return streamSourcesIndex()
    return render_template("streamSources/details.html", streamSource=streamSource)

@app.route("/streamSources/create/<playlistId>", methods=["GET", "POST"])
def streamSourcesCreate(playlistId: str):
    playlist = getPlaylistUseCase.execute(playlistId)
    if not playlist:
        flash(f"Playlist {playlistId} was not found.", "error")
        return streamSourcesIndex()

    errorMessage = None
    form = StreamSourceForm()
    form.streamSourceTypeId.choices = [(t.value, t.name) for t in StreamSourceType]

    if request.method == "POST" and form.validate_on_submit():
        try:
            createResult = createStreamSourceUseCase.execute(
                name=form.name.data,
                uri=form.uri.data,
                is_web=form.isWeb.data,
                stream_source_type_id=form.streamSourceTypeId.data,
                enable_fetch=form.enableFetch.data,
                background_content=form.backgroundContent.data,
                always_download=form.alwaysDownload.data,
            )
            addStreamSourceToPlaylistUseCase.execute(playlistId, createResult.id)
            flash(f"Created StreamSource: {createResult.name}", "success")
            return redirect(url_for("playlistsDetails", id=playlistId), code=303)
        except Exception as e:
            errorMessage = f"Error creating StreamSource: {str(e)}"
            flash(errorMessage, "error")

    return render_template("form.html", title="Create new StreamSource", form=form, errorMessage=errorMessage)

@app.route("/streamSources/edit/<id>", methods=["GET", "POST"])
def streamSourcesEdit(id: str):
    errorMessage = None
    form = StreamSourceForm()
    form.streamSourceTypeId.choices = [(t.value, t.name) for t in StreamSourceType]
    streamSource = getStreamSourceDetailsUseCase.execute(id)
    if not streamSource:
        flash(f"StreamSource {id} was not found.", "error")
        return streamSourcesIndex()

    if request.method == "GET":
        form.name.data = streamSource.name
        form.uri.data = streamSource.uri
        form.streamSourceTypeId.data = streamSource.streamSourceTypeId
        form.isWeb.data = streamSource.isWeb
        form.enableFetch.data = streamSource.enableFetch
        form.backgroundContent.data = streamSource.backgroundContent
        form.alwaysDownload.data = streamSource.alwaysDownload
    elif request.method == "POST" and form.validate_on_submit():
        try:
            updateResult = updateStreamSourceUseCase.execute(
                stream_source_id=id,
                name=form.name.data,
                uri=form.uri.data,
                is_web=form.isWeb.data,
                stream_source_type_id=form.streamSourceTypeId.data,
                enable_fetch=form.enableFetch.data,
                background_content=form.backgroundContent.data,
                always_download=form.alwaysDownload.data,
            )
            flash(f"Updated StreamSource: {updateResult.name}", "success")
            return redirect(url_for("streamSourcesDetails", id=id), code=303)
        except Exception as e:
            errorMessage = f"Error updating StreamSource: {str(e)}"
            flash(errorMessage, "error")

    return render_template("form.html", title=f"Edit {streamSource.name}", form=form, errorMessage=errorMessage)

@app.route("/streamSources/delete/<id>", methods=["GET", "POST"])
def streamSourcesDelete(id: str):
    try:
        streamSource = getStreamSourceDetailsUseCase.execute(id)
        if(not streamSource):
            flash(f"StreamSource {id} was not found.", "error")
            return streamSourcesDetails(id)
        
        if request.method == "POST":
            deleteStreamSourceUseCase.execute(id)
            flash(f"Deleted '{streamSource.name}' successfully.", "success")
            return redirect(url_for("streamSourcesIndex"), code=303)
    except Exception as e:
        flash(f"Error deleting StreamSource: {str(e)}", "error")

    return render_template("confirm_action.html", 
                           title="Confirm Delete", 
                           message=f"Are you sure you want to delete '{streamSource.name if 'streamSource' in locals() else id}'?",
                           action_url=url_for("streamSourcesDelete", id=id),
                           cancel_url=url_for("streamSourcesDetails", id=id))

@app.route("/play/<playlistId>")
def play(playlistId: str):
    playIndex = int(request.args.get("index", 0))
    watchedId = request.args.get("watchedId", None)
    unwatchId = request.args.get("unwatchId", None)
    back = request.args.get("back", "False") == "True"
    
    try:
        if(watchedId):
            toggleWatchedUseCase.execute(watchedId)

        if(unwatchId):
            toggleWatchedUseCase.execute(unwatchId)
    except ValueError:
        flash("The stream is no longer available. Return to the playlist to continue playback.", "warning")
        return redirect(url_for("playlistsDetails", id=playlistId))
        
    playlistDto = getPlaylistDetailsUseCase.execute(playlistId)
    if(not playlistDto):
        flash(f"Playlist {playlistId} was not found.", "error")
        return index()
    
    playlist = playlistDto.playlist
    queue_streams = playlistDto.queue_streams

    if(playIndex < 0 or playIndex >= len(queue_streams)):
        flash(f"Index was out of range of playlist {playlist.name}, max index: {len(queue_streams) - 1}", "error")
        return playlistsDetails(id = playlist.id)
    
    queueStream = queue_streams[playIndex]
    if(not queueStream):
        flash(f"QueueStream at number {playIndex +1} was not found.", "error")
        return playlistsDetails(id = playlist.id)
    
    if(not back and queueStream.watched and not playlist.playWatchedStreams):
        return redirect(url_for("play", playlistId= playlistId, index= playIndex+1))
    
    embeddedUrl: str = None
    circumventUrl: str = None
    fileUri: str = None
    playbackUrls = getQueueStreamPlaybackUrlsUseCase.execute(queueStream)
    if(queueStream.isWeb):
        embeddedUrl = playbackUrls.embedded_url
        circumventUrl = playbackUrls.circumvent_url
    else:
        fileUri = playbackUrls.embedded_url
    
    nextQueueStreams = []
    for next_qs in queue_streams[playIndex+1 : playIndex+17]: # Next 16, if any
        if(next_qs):
            nextQueueStreams.append(next_qs)
        
    enumeratedNextQueueStreams = enumerate(nextQueueStreams, playIndex) if nextQueueStreams else None
    return render_template("play.html", playlist= playlist, queueStream= queueStream, index= playIndex, 
        playlists = [p for p in getAllPlaylistsUseCase.execute() if p.id != playlistId],
        embeddedUrl= embeddedUrl, circumventUrl= circumventUrl, fileUri= fileUri, 
        enumeratedNextQueueStreams= enumeratedNextQueueStreams)

@app.route("/fetch/csrf-token")
def fetchCsrfToken():
    response = jsonify({"csrfToken": generate_csrf()})
    response.headers["Cache-Control"] = "no-store"
    return response

@app.route("/fetch/<playlistId>", methods=["POST"])
def fetchPlaylist(playlistId):
    playlist = getPlaylistUseCase.execute(playlistId)
    if not playlist:
        return jsonify({"error": f"Playlist {playlistId} was not found."}), 404

    with fetchTasksLock:
        cleanupFetchTasks()
        existingTaskId = activeFetchTasks.get(playlistId)
        existingTask = fetchTasks.get(existingTaskId)
        if existingTask and existingTask["status"] in {"pending", "running"}:
            return jsonify({"taskId": existingTaskId, "alreadyRunning": True}), 202

        taskId = str(uuid.uuid4())
        fetchTasks[taskId] = {
            "playlistId": playlistId,
            "status": "pending",
            "resultCount": None,
            "error": None,
            "finishedAt": None,
        }
        activeFetchTasks[playlistId] = taskId

    def runFetch():
        with fetchTasksLock:
            task = fetchTasks.get(taskId)
            if task is None:
                return
            task["status"] = "running"
        try:
            fetchedQueueStreams = fetchPlaylistUseCase.execute(
                playlist.id,
                settings.fetchLimitSingleSource,
                take_new_only=True,
            )
            with fetchTasksLock:
                task = fetchTasks.get(taskId)
                if task is not None:
                    task["status"] = "completed"
                    task["resultCount"] = len(fetchedQueueStreams or [])
                    task["finishedAt"] = time.time()
        except Exception as error:
            app.logger.exception("Background playlist fetch failed")
            with fetchTasksLock:
                task = fetchTasks.get(taskId)
                if task is not None:
                    task["status"] = "failed"
                    task["error"] = str(error) or "Playlist fetch failed."
                    task["finishedAt"] = time.time()

    try:
        threading.Thread(target=runFetch, daemon=True).start()
    except Exception as error:
        with fetchTasksLock:
            fetchTasks[taskId]["status"] = "failed"
            fetchTasks[taskId]["error"] = str(error) or "Could not start playlist fetch."
            fetchTasks[taskId]["finishedAt"] = time.time()
        return jsonify({"taskId": taskId, "error": fetchTasks[taskId]["error"]}), 500

    return jsonify({"taskId": taskId, "alreadyRunning": False}), 202


@app.route("/fetch/tasks/<taskId>")
def fetchTaskStatus(taskId):
    with fetchTasksLock:
        cleanupFetchTasks()
        task = fetchTasks.get(taskId)
        if task is None:
            return jsonify({"error": "Fetch task was not found or has expired."}), 404
        return jsonify({
            "taskId": taskId,
            "status": task["status"],
            "resultCount": task["resultCount"],
            "error": task["error"],
        })

@app.route("/download/<playlistId>")
def downloadPlaylist(playlistId):
    audioOnly = request.args.get("audioOnly", "false").lower() == "true"
    album = request.args.get("album", "").strip()
    artist = request.args.get("artist", "").strip()
    year = request.args.get("year", "").strip()
    genre = request.args.get("genre", "").strip()
    playlist = getPlaylistUseCase.execute(playlistId)
    if not playlist:
        flash(f"Playlist {playlistId} was not found.", "error")
        return redirect(url_for("playlistsIndex"), code=303)

    try:
        downloadPlaylistUseCase.validate_playlist_options(playlist.id, audio_only=audioOnly)
    except (RuntimeError, ValueError) as error:
        flash(str(error), "warning")
        return redirect(url_for("playlistsDetails", id=playlist.id), code=303)
    
    taskId = str(uuid.uuid4())
    startDownload = False
    with downloadTasksLock:
        cleanupDownloadTasks()
        existingTaskId = activeDownloadTasks.get(playlist.id)
        existingTask = downloadTasks.get(existingTaskId)
        if existingTask and existingTask["status"] in {"pending", "running"}:
            taskId = existingTaskId
        else:
            downloadTasks[taskId] = {
                "playlistId": playlist.id,
                "status": "pending",
                "downloadedCount": 0,
                "skippedCount": 0,
                "failedCount": 0,
                "failedStreams": [],
                "error": None,
                "finishedAt": None,
            }
            activeDownloadTasks[playlist.id] = taskId
            startDownload = True

    if startDownload:
        def runDownload():
                with downloadTasksLock:
                    task = downloadTasks.get(taskId)
                    if task is not None:
                        task["status"] = "running"
                try:
                    result = downloadPlaylistUseCase.execute(
                        playlist.id,
                        audio_only=audioOnly,
                        album=album,
                        artist=artist,
                        year=year,
                        genre=genre,
                    )
                    failed_streams = [dict(failure) for failure in getattr(result, "failed_streams", ())]
                    for failure in failed_streams:
                        app.logger.warning(
                            "Playlist download failed for '%s': %s",
                            failure["name"],
                            failure["reason"],
                        )
                    with downloadTasksLock:
                        task = downloadTasks.get(taskId)
                        if task is not None:
                            task["status"] = "completed"
                            task["downloadedCount"] = result.downloaded_count
                            task["skippedCount"] = result.skipped_count
                            task["failedCount"] = result.failed_count
                            task["failedStreams"] = failed_streams
                            task["finishedAt"] = time.time()
                except Exception as error:
                    app.logger.exception("Background playlist download failed")
                    with downloadTasksLock:
                        task = downloadTasks.get(taskId)
                        if task is not None:
                            task["status"] = "failed"
                            task["error"] = str(error) or "Playlist download failed."
                            task["failedCount"] = 1
                            task["finishedAt"] = time.time()

        threading.Thread(target=runDownload, daemon=True).start()

    flash(f"Download running in background...", "info")
    return redirect(
        url_for("playlistsDetails", id=playlist.id, downloadTask=taskId),
        code=303,
    )


@app.route("/download/tasks/<taskId>")
def downloadTaskStatus(taskId):
    with downloadTasksLock:
        cleanupDownloadTasks()
        task = downloadTasks.get(taskId)
        if task is None:
            return jsonify({"error": "Download task was not found or has expired."}), 404
        return jsonify({
            "taskId": taskId,
            "status": task["status"],
            "downloadedCount": task["downloadedCount"],
            "skippedCount": task["skippedCount"],
            "failedCount": task["failedCount"],
            "failedStreams": task["failedStreams"],
            "error": task["error"],
        })

@app.route("/prune/<playlistId>")
def prunePlaylist(playlistId):
    prunedStreams = pruneWatchedQueueStreamsUseCase.execute(playlistId)
    if prunedStreams:
        flash(f"Pruned {len(prunedStreams)} QueueStreams from Playlist {playlistId}", "success")
    
    return redirect(url_for("playlistsDetails", id=playlistId))

@app.route("/purge", methods=["GET", "POST"])
def purgeAll():
    if request.method == "POST":
        result = purgeSoftDeletedEntitiesUseCase.execute()
        if result:
            flash("Purge completed successfully.", "success")
        else:
            flash("Purge failed.", "error")
        return redirect(url_for("index"), code=303)

    return render_template("confirm_action.html", 
                           title="Confirm Purge All", 
                           message="Are you sure you want to purge everything? This cannot be undone.",
                           action_url=url_for("purgeAll"),
                           cancel_url=url_for("index"))

@app.route("/softDeleted")
def softDeletedIndex():
    deletedEntities = getSoftDeletedEntitiesUseCase.execute()
    return render_template(
        "softDeleted.html",
        playlists=deletedEntities.playlists,
        queueStreams=deletedEntities.queueStreams,
        streamSources=deletedEntities.streamSources,
    )

@csrf.exempt
@app.route("/addToPlaylist", methods=["POST"])
def addPlaybackStreamsToPlaylists():
    inputData = request.get_json(silent=True)
    if not isinstance(inputData, dict):
        inputData = {}
    queueStreamId = inputData.get("queueStreamId")
    playlistIds = inputData.get("playlistIds")

    if not queueStreamId or not isinstance(playlistIds, list) or not playlistIds:
        flash(f"Failed to copy QueueStream, queueStreamId or playlistIds missing.", "error")
        return jsonify({"result": False, "error": "Missing IDs"}), 400

    try:
        result = copyQueueStreamToPlaylistsUseCase.execute(queueStreamId, playlistIds)
    except ValueError as e:
        flash(f"Failed to copy QueueStream: {str(e)}", "error")
        return jsonify({"result": False, "error": str(e)}), 404

    successCount = len(result)
    flash(f"Copied QueueStream to {successCount} Playlists.", "success")
    
    return jsonify({
        "result": successCount > 0,
        "addedCount": successCount,
        "totalRequested": len(playlistIds)
    })

if __name__ == "__main__":
    # print("Routes:")
    # for rule in app.url_map.iter_rules():
    #     print(f"{rule.rule} - {rule.methods} - {rule.endpoint}")
    
    app.run(host= "0.0.0.0", port= 8888)