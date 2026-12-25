from typing import List

from application.use_cases.fetch_playlist_from_sources_use_case import (
    SUPPORTED_WEB_SOURCE_TYPES,
    FetchPlaylistFromSourcesUseCase,
)
from exceptions.domain_exceptions import StreamSourceError
from model.QueueStream import QueueStream
from ports.stream_source_repository import StreamSourceRepository


class DryRunStreamSourceFetchUseCase:
    """
    Use Case to list the new streams one web StreamSource would add, without saving anything.
    """

    def __init__(
        self,
        stream_source_repository: StreamSourceRepository,
        fetch_playlist_from_sources: FetchPlaylistFromSourcesUseCase,
    ) -> None:
        self._stream_source_repository = stream_source_repository
        self._fetch_playlist_from_sources = fetch_playlist_from_sources

    def execute(self, stream_source_id: str, batch_size: int) -> List[QueueStream]:
        """
        Returns the streams a fetch would add. The source, QueueStreams and Playlists are not changed.

        Raises:
            StreamSourceError: If the source is not found, or is not a fetchable web source.
        """
        source = self._stream_source_repository.get_by_id(stream_source_id)
        if not source:
            raise StreamSourceError(f"StreamSource with ID {stream_source_id} not found.")
        if not source.isWeb or source.streamSourceTypeId not in SUPPORTED_WEB_SOURCE_TYPES:
            raise StreamSourceError(f"StreamSource \"{source.name}\" is not a supported web source.")

        return self._fetch_playlist_from_sources.fetch_candidates(source, batch_size, take_new_only=True)
