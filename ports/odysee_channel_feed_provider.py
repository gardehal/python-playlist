from abc import ABC, abstractmethod
from typing import Any, Dict, List


class OdyseeChannelFeedProvider(ABC):
    @abstractmethod
    def fetch_channel(self, uri: str) -> List[Dict[str, Any]]:
        """Return feed items containing id, title, link and thumbnail in feed order (newest first)."""
        pass
