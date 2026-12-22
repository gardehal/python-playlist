import logging
from typing import Any, Dict, List
from xml.dom.minidom import parseString

import requests

from ports.odysee_channel_feed_provider import OdyseeChannelFeedProvider

logger = logging.getLogger(__name__)

ITUNES_NAMESPACE = "http://www.itunes.com/dtds/podcast-1.0.dtd"


class OdyseeRssFeedProvider(OdyseeChannelFeedProvider):
    """Reads an Odysee channel through its public RSS feed, as the legacy FetchService.fetchOdysee does."""

    def fetch_channel(self, uri: str) -> List[Dict[str, Any]]:
        channel_name = "".join(["@", uri.split("@")[-1]])
        response = requests.get(f"https://odysee.com/$/rss/{channel_name}")
        if response.status_code != 200:
            logger.warning("Odysee channel %s could not be fetched, status %s.", uri, response.status_code)
            return []

        try:
            document = parseString(response.content)
        except Exception:
            logger.warning("Odysee channel %s could not be found or is not valid.", uri)
            return []

        entries: List[Dict[str, Any]] = []
        for item in document.getElementsByTagName("item"):
            link = item.getElementsByTagName("link")[0].firstChild.nodeValue
            thumbnail_nodes = item.getElementsByTagNameNS(ITUNES_NAMESPACE, "image")
            entries.append({
                "id": link.split(":")[-1],
                "title": item.getElementsByTagName("title")[0].firstChild.nodeValue,
                "link": link,
                "thumbnail": thumbnail_nodes[0].getAttribute("href") if thumbnail_nodes else None,
            })
        return entries
