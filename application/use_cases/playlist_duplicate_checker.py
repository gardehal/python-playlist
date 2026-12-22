from typing import Set

from model.Playlist import Playlist
from model.QueueStream import QueueStream
from ports.queue_stream_repository import QueueStreamRepository


class PlaylistDuplicateChecker:
    """
    Tracks the URIs and names of a Playlist's streams, so a stream matching either one counts as a duplicate.

    Call register() for every stream that is accepted, so later streams in the same batch are checked against it.
    """

    def __init__(self, playlist: Playlist, queue_stream_repository: QueueStreamRepository) -> None:
        self._uris: Set[str] = set()
        self._names: Set[str] = set()
        for stream_id in playlist.streamIds:
            stream = queue_stream_repository.get_by_id(stream_id)
            if stream is not None:
                self.register(stream)

    def is_duplicate(self, stream: QueueStream) -> bool:
        return stream.uri in self._uris or stream.name in self._names

    def register(self, stream: QueueStream) -> None:
        self._uris.add(stream.uri)
        self._names.add(stream.name)
