from abc import ABC, abstractmethod
from typing import Any, Dict


class YoutubeChannelFeedProvider(ABC):
    @abstractmethod
    def fetch_channel(self, uri: str, batch_size: int) -> Dict[str, Any]:
        """Return channel_id and entries containing id, title, thumbnail and is_members_only in provider order."""
        pass