from ports.external_stream_provider import ExternalStreamProvider
from ports.youtube_channel_feed_provider import YoutubeChannelFeedProvider
from typing import Dict, Any, Optional
import yt_dlp

class YoutubeProvider(ExternalStreamProvider, YoutubeChannelFeedProvider):
    """
    Concrete adapter that uses YouTube-</strong>specific logic to fetch metadata via yt_dlp.
    """

    def fetch_metadata(self, uri: str) -> Dict[str, Any]:
        """
        Fetches real metadata from a YouTube URL using yt_dlp.
        """
        ydl_opts = {
            'quiet': True,
            'no_warnings': True,
            'skip_download': True,
            'force_generic_extractor': False,
        }

        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(uri, download=False)
            
            return {
                "name": info.get("title"),
                "uri": uri,
                "is_web": True,
                "duration_seconds": info.get("duration", 0),
                "description": info.get("description", ""),
                "thumbnail": self._best_thumbnail_url(info)
            }

    @staticmethod
    def _best_thumbnail_url(info: Dict[str, Any]) -> Optional[str]:
        thumbnails = info.get("thumbnails") or []
        capped_thumbnails = [
            thumbnail
            for thumbnail in thumbnails
            if thumbnail.get("url")
            and thumbnail.get("width")
            and thumbnail.get("height")
            and max(thumbnail["width"], thumbnail["height"]) <= 1500
        ]
        if capped_thumbnails:
            return max(
                capped_thumbnails,
                key=lambda thumbnail: thumbnail["width"] * thumbnail["height"],
            )["url"]

        return info.get("thumbnail")

    def fetch_playlist(self, uri: str) -> Dict[str, Any]:
        """Fetch playlist metadata and flat video entries without downloading media."""
        ydl_options = {
            "extract_flat": True,
            "quiet": True,
            "no_warnings": True,
            "skip_download": True,
        }

        with yt_dlp.YoutubeDL(ydl_options) as ydl:
            info = ydl.extract_info(uri, download=False)

        entries = []
        for item in info.get("entries") or []:
            if not item or not item.get("id"):
                continue
            entries.append({
                "id": item["id"],
                "title": item.get("title") or "No title",
                "thumbnail": self._best_thumbnail_url(item),
            })

        return {
            "title": info.get("title"),
            "description": info.get("description"),
            "thumbnail": self._best_thumbnail_url(info),
            "entries": entries,
        }

    def fetch_channel(self, uri: str, batch_size: int) -> Dict[str, Any]:
        """Extract channel entries without changing stored sources or playlists."""
        if batch_size < 1:
            raise ValueError("Batch size must be at least one.")

        ydl_options = {
            "quiet": True,
            "extract_flat": True,
            "playlistreverse": False,
            "playlistend": batch_size,
            "match_filter": yt_dlp.utils.match_filter_func("duration > 60"),
        }

        with yt_dlp.YoutubeDL(ydl_options) as ydl:
            info = ydl.extract_info(uri, download=False)
            # /user and @handle URLs list tabs (Videos, Live, Shorts) as playlists, not videos.
            top_level = [item for item in info.get("entries") or [] if item] if info else []
            if info and info.get("channel_id") and top_level and all(
                item.get("_type") == "playlist" for item in top_level
            ):
                info = ydl.extract_info(f"https://www.youtube.com/channel/{info['channel_id']}/videos", download=False)
            if not info:
                raise ValueError("Could not retrieve YouTube channel metadata.")

            entries = []
            for item in info.get("entries") or []:
                if not item or item.get("_type") == "playlist":
                    continue
                video_id = item.get("id")
                title = item.get("title")
                if not video_id or not title:
                    continue
                entries.append({
                    "id": video_id,
                    "title": title,
                    "thumbnail": item.get("thumbnail") or f"https://i.ytimg.com/vi/{video_id}/hqdefault.jpg",
                    "is_members_only": item.get("is_members_only") is True,
                })

        return {"channel_id": info.get("channel_id"), "entries": entries}

    def download_stream(self, uri: str) -> bytes:
        """
        Downloads the stream content from a YouTube URL using yt_dlp.
        Note: This returns the raw audio/video bytes.
        """
        ydl_opts = {
            'quiet': True,
            'no_warnings': True,
            'format': 'bestaudio/best',
            'noplaylist': True,
            'outtmpl': '%(tempname)s.%(ext)s',
        }

        import tempfile
        import os

        with tempfile.TemporaryDirectory() as tmpdir:
            # We use a fixed template to know exactly where the file is
            # yt_dlp will use the directory and the template provided
            ydl_opts = {
                'quiet': True,
                'no_warnings': True,
                'format': 'bestaudio/best',
                'noplaylist': True,
                'outtmpl': os.path.join(tmpdir, 'stream.%(ext)s'),
                'extractor_args': {
                    'youtube': {
                        'player_client': ['web', 'android'],
                    }
                },
            }

            try:
                with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                    ydl.download([uri])
                
                # Find the file in the temp directory
                actual_file = None
                for filename in os.listdir(tmpdir):
                    if filename.startswith('stream.'):
                        actual_file = os.path.join(tmpdir, filename)
                        break
                
                if not actual_file:
                     raise Exception("yt_dlp downloaded the file but we couldn't locate it in the temp directory.")

                with open(actual_file, 'rb') as f:
                    content = f.read()
                
                return content
            except Exception as e:
                raise Exception(f"Failed to download stream from {uri}: {e}")




