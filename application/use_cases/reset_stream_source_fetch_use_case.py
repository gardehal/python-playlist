from ports.stream_source_repository import StreamSourceRepository
from model.StreamSource import StreamSource
from exceptions.domain_exceptions import StreamSourceError

class ResetStreamSourceFetchUseCase:
    """
    Use Case to clear the fetched stream IDs of one stream source, so the next fetch treats all of its streams as new.
    """

    def __init__(self, stream_source_repository: StreamSourceRepository) -> None:
        self._stream_source_repository = stream_source_repository

    def execute(self, stream_source_id: str) -> StreamSource:
        """
        Executes the logic to clear the fetched stream IDs of a stream source.

        Returns:
            StreamSource: The updated stream source object.

        Raises:
            StreamSourceError: If the source is not found.
        """
        source = self._stream_source_repository.get_by_id(stream_source_id)
        if not source:
            raise StreamSourceError(f"StreamSource with ID {stream_source_id} not found.")

        source.lastFetchedIds = []
        self._stream_source_repository.save(source)
        return source
