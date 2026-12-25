from urllib.parse import urlparse

from ports.stream_download_provider import StreamDownloadProvider


class ProbeStreamUrlUseCase:
    """
    Use Case to look up metadata for a YouTube URL without downloading it.
    """

    def __init__(self, stream_download_provider: StreamDownloadProvider) -> None:
        self._stream_download_provider = stream_download_provider

    def execute(self, uri: str) -> dict:
        """
        Executes the logic to probe a YouTube URL.

        Returns:
            dict: The metadata reported by the provider (id, title, uploader, duration).

        Raises:
            ValueError: If the URL is not a YouTube URL.
        """
        host = (urlparse(uri).hostname or "").lower()
        if not (host == "youtube.com" or host.endswith(".youtube.com") or host == "youtu.be"):
            raise ValueError("The probe accepts YouTube URLs only.")
        return self._stream_download_provider.probe_metadata(uri)
