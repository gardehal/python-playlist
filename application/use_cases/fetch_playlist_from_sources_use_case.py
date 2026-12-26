import logging
from typing import List

from application.use_cases.playlist_duplicate_checker import PlaylistDuplicateChecker
from enums.StreamSourceType import StreamSourceType
from exceptions.domain_exceptions import PlaylistNotFoundError
from grdUtil.DateTimeUtil import getDateTime
from grdUtil.InputUtil import sanitize
from model.QueueStream import QueueStream
from model.StreamSource import StreamSource
from ports.playlist_repository import PlaylistRepository
from ports.queue_stream_repository import QueueStreamRepository
from ports.stream_download_provider import StreamDownloadProvider
from ports.stream_source_repository import StreamSourceRepository
from ports.odysee_channel_feed_provider import OdyseeChannelFeedProvider
from ports.youtube_channel_feed_provider import YoutubeChannelFeedProvider

logger = logging.getLogger(__name__)

SUPPORTED_WEB_SOURCE_TYPES = (StreamSourceType.YOUTUBE.value, StreamSourceType.ODYSEE.value)


class FetchPlaylistFromSourcesUseCase:
    """
    Fetches new streams for every enabled StreamSource of a Playlist and adds them to the Playlist.

    Mirrors the legacy FetchService.fetch flow for YouTube and Odysee web sources. Other source types are skipped.
    """

    def __init__(
        self,
        playlist_repository: PlaylistRepository,
        queue_stream_repository: QueueStreamRepository,
        stream_source_repository: StreamSourceRepository,
        youtube_channel_feed_provider: YoutubeChannelFeedProvider,
        odysee_channel_feed_provider: OdyseeChannelFeedProvider,
        stream_download_provider: StreamDownloadProvider,
    ) -> None:
        self._playlist_repository = playlist_repository
        self._queue_stream_repository = queue_stream_repository
        self._stream_source_repository = stream_source_repository
        self._youtube_channel_feed_provider = youtube_channel_feed_provider
        self._odysee_channel_feed_provider = odysee_channel_feed_provider
        self._stream_download_provider = stream_download_provider

    def execute(self, playlist_id: str, batch_size: int, take_new_only: bool = True) -> List[QueueStream]:
        if batch_size < 1:
            raise ValueError("batch_size must be at least 1.")

        playlist = self._playlist_repository.get_by_id(playlist_id)
        if playlist is None:
            raise PlaylistNotFoundError(f"Playlist with ID {playlist_id} not found.")

        new_streams: List[QueueStream] = []
        for source_id in list(playlist.streamSourceIds):
            source = self._stream_source_repository.get_by_id(source_id)
            if source is None:
                logger.warning("StreamSource with ID %s could not be found, skipping.", source_id)
                continue
            if not source.enableFetch:
                continue
            if not source.isWeb or source.streamSourceTypeId not in SUPPORTED_WEB_SOURCE_TYPES:
                logger.warning("StreamSource \"%s\" is not supported by the orchestrated fetch, skipping.", source.name)
                continue

            try:
                fetched = self.fetch_candidates(source, batch_size, take_new_only)
            except Exception as e:
                logger.error("Fetching from %s failed: %s", source.name, e)
                continue

            self._update_cursor(source, fetched, batch_size)
            self._stream_source_repository.save(source)

            added = self._add_streams(playlist, fetched)
            logger.info("Fetched %s: %d new, %d added to playlist %s.", source.name, len(fetched), len(added), playlist.name)
            if added:
                playlist.updated = getDateTime()
                self._playlist_repository.save(playlist)
                new_streams += added

            if source.alwaysDownload:
                self._download_all(source, added)

        return new_streams

    def fetch_candidates(self, source: StreamSource, batch_size: int, take_new_only: bool) -> List[QueueStream]:
        """Returns the new QueueStreams for one web source without saving anything."""
        if source.streamSourceTypeId == StreamSourceType.YOUTUBE.value:
            return self._fetch_youtube(source, batch_size, take_new_only)
        if source.streamSourceTypeId == StreamSourceType.ODYSEE.value:
            return self._fetch_odysee(source, batch_size, take_new_only)
        raise ValueError(f"StreamSource \"{source.name}\" has no web fetch for type {source.streamSourceTypeId}.")

    def _fetch_youtube(self, source: StreamSource, batch_size: int, take_new_only: bool) -> List[QueueStream]:
        result = self._youtube_channel_feed_provider.fetch_channel(source.uri, batch_size)

        if not result.get("entries"):
            logger.warning("%s returned no videos.", source.name)

        channel_id = result.get("channel_id")
        if not source.remoteId and channel_id:
            source.remoteId = channel_id
            source.uri = f"https://www.youtube.com/channel/{channel_id}/videos"

        fetched: List[QueueStream] = []
        for entry in result.get("entries") or []:
            remote_id = entry.get("id")
            title = entry.get("title")
            if not remote_id or not title:
                continue

            sanitized_title = sanitize(title)
            if not source.premiumSubscriber and entry.get("is_members_only") is True:
                logger.warning("%s is members only, %s premiumSubscriber is false, skipped.", sanitized_title, source.name)
                continue

            if take_new_only and remote_id in source.lastFetchedIds:
                break

            fetched.append(QueueStream(
                name=sanitized_title,
                uri=f"https://www.youtube.com/watch?v={remote_id}",
                isWeb=True,
                streamSourceId=source.id,
                streamSourceName=source.name,
                watched=None,
                backgroundContent=source.backgroundContent,
                added=getDateTime(),
                remoteId=remote_id,
                thumbnailUrl=entry.get("thumbnail") or f"https://i.ytimg.com/vi/{remote_id}/hqdefault.jpg",
            ))

        fetched.reverse()
        return fetched

    def _fetch_odysee(self, source: StreamSource, batch_size: int, take_new_only: bool) -> List[QueueStream]:
        entries = self._odysee_channel_feed_provider.fetch_channel(source.uri)

        fetched: List[QueueStream] = []
        for index, entry in enumerate(entries):
            remote_id = entry.get("id")
            title = entry.get("title")
            if not remote_id or not title:
                continue

            # Same order as legacy fetchOdysee: known IDs stop the feed first, then the batch limit applies.
            if take_new_only and remote_id in source.lastFetchedIds:
                break
            if index > batch_size:
                break

            fetched.append(QueueStream(
                name=sanitize(title),
                uri=entry["link"],
                isWeb=True,
                streamSourceId=source.id,
                streamSourceName=source.name,
                watched=None,
                thumbnailUrl=entry.get("thumbnail"),
                backgroundContent=source.backgroundContent,
                added=getDateTime(),
                remoteId=remote_id,
            ))

        fetched.reverse()
        return fetched

    def _update_cursor(self, source: StreamSource, fetched: List[QueueStream], batch_size: int) -> None:
        now = getDateTime()
        if fetched:
            source.lastSuccessfulFetched = now

        # Matches legacy trimming: the length is taken before appending, so the list keeps batch_size + len(fetched).
        previous_length = len(source.lastFetchedIds)
        source.lastFetchedIds = list(source.lastFetchedIds) + [stream.remoteId for stream in fetched]
        if previous_length > batch_size:
            source.lastFetchedIds = source.lastFetchedIds[previous_length - batch_size:]

        source.lastFetched = now

    def _add_streams(self, playlist, fetched: List[QueueStream]) -> List[QueueStream]:
        checker = None if playlist.allowDuplicates else PlaylistDuplicateChecker(playlist, self._queue_stream_repository)

        added: List[QueueStream] = []
        for stream in fetched:
            if checker is not None:
                if checker.is_duplicate(stream):
                    logger.info("%s is already in playlist %s, skipped.", stream.name, playlist.name)
                    continue
                checker.register(stream)

            self._queue_stream_repository.save(stream)
            playlist.streamIds.append(stream.id)
            added.append(stream)
        return added

    def _download_all(self, source: StreamSource, fetched: List[QueueStream]) -> None:
        for stream in fetched:
            try:
                path = self._stream_download_provider.download_stream(stream.uri, source.name)
            except Exception as e:
                logger.error("Download of %s failed: %s", stream.uri, e)
                continue
            if path is None:
                logger.error("Download of %s failed.", stream.uri)
