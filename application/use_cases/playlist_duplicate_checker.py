from typing import Set

from model.Playlist import Playlist
from model.QueueStream import QueueStream
from ports.queue_stream_repository import QueueStreamRepository


class PlaylistDuplicateChecker:
    """
    Tracks a Playlist's streams by content ID (remoteId) and URI.

    A stream with a content ID is a duplicate when that ID is already in the playlist. A stream without one is a
    duplicate when its URI is already in the playlist. Call register() for every accepted stream, so later streams in
    the same batch are checked against it.
    """

    def __init__(self, playlist: Playlist, queue_stream_repository: QueueStreamRepository) -> None:
        self._remote_ids: Set[str] = set()
        self._uris: Set[str] = set()
        for stream_id in playlist.streamIds:
            stream = queue_stream_repository.get_by_id(stream_id)
            if stream is not None:
                self.register(stream)

    def is_duplicate(self, stream: QueueStream) -> bool:
        if stream.remoteId:
            return stream.remoteId in self._remote_ids
        return stream.uri in self._uris

    def register(self, stream: QueueStream) -> None:
        if stream.remoteId:
            self._remote_ids.add(stream.remoteId)
        self._uris.add(stream.uri)
