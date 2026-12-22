from typing import List

from application.use_cases.fetch_playlist_from_sources_use_case import FetchPlaylistFromSourcesUseCase
from model.QueueStream import QueueStream
from ports.playlist_fetch_provider import PlaylistFetchProvider


class FetchPlaylistFromSourcesAdapter(PlaylistFetchProvider):
    """Exposes the hexagonal fetch use case through the PlaylistFetchProvider port for cutover."""

    def __init__(self, use_case: FetchPlaylistFromSourcesUseCase) -> None:
        self._use_case = use_case

    def fetch_playlist(
        self,
        playlist_id: str,
        batch_size: int,
        take_new_only: bool,
    ) -> List[QueueStream]:
        return self._use_case.execute(playlist_id, batch_size, take_new_only=take_new_only)
