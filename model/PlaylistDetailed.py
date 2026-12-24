from typing import List

from model.Playlist import Playlist
from model.QueueStream import QueueStream
from model.StreamSource import StreamSource


class PlaylistDetailed():
    def __init__(self,
                 playlists: List[Playlist] = None,
                 queueStreams: List[QueueStream] = None,
                 streamSources: List[StreamSource] = None,):
        self.playlists: List[Playlist] = playlists if playlists is not None else []
        self.queueStreams: List[QueueStream] = queueStreams if queueStreams is not None else []
        self.streamSources: List[StreamSource] = streamSources if streamSources is not None else []
