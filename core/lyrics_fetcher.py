import json
import urllib.error
import urllib.parse
import urllib.request
from PyQt5.QtCore import QThread, pyqtSignal

LRCLIB_GET_URL = "https://lrclib.net/api/get"
LRCLIB_SEARCH_URL = "https://lrclib.net/api/search"
REQUEST_HEADERS = {"User-Agent": "CDoodleCyberdeck/1.0"}
TIMEOUT_SEC = 6


class LyricsFetchWorker(QThread):
    """Background worker thread that fetches .lrc or plain lyrics from LRCLIB."""

    # Emits (lyrics_text, status_message) when finished
    finished_fetch = pyqtSignal(str, str)

    def __init__(self, track_id: int, title: str, artist: str, album: str, parent=None):
        super().__init__(parent)
        self.track_id = track_id
        self.title = title
        self.artist = artist
        self.album = album

    def run(self):
        try:
            lyrics = self._fetch_exact()
            if not lyrics:
                lyrics = self._fetch_search_fallback()

            if lyrics:
                self.finished_fetch.emit(lyrics, "Fetched!")
            else:
                self.finished_fetch.emit("", "Not Found")
        except (urllib.error.URLError, TimeoutError):
            self.finished_fetch.emit("", "Offline")
        except Exception as exc:
            print(f"[LyricsFetcher] Unexpected error: {exc}")
            self.finished_fetch.emit("", "Error")

    def _http_get_json(self, base_url: str, params: dict):
        query_str = urllib.parse.urlencode(params)
        req = urllib.request.Request(f"{base_url}?{query_str}", headers=REQUEST_HEADERS)
        with urllib.request.urlopen(req, timeout=TIMEOUT_SEC) as response:
            return json.loads(response.read().decode("utf-8"))

    def _extract_best_lyrics(self, item: dict) -> str:
        """Prefer synced .lrc lyrics; fall back to plain lyrics if unavailable."""
        synced = (item.get("syncedLyrics") or "").strip()
        if synced:
            return synced
        return (item.get("plainLyrics") or "").strip()

    def _fetch_exact(self) -> str:
        if not self.artist or self.artist == "Unknown Artist":
            return ""
        params = {
            "track_name": self.title,
            "artist_name": self.artist,
            "album_name": self.album,
        }
        try:
            data = self._http_get_json(LRCLIB_GET_URL, params)
            return self._extract_best_lyrics(data)
        except urllib.error.HTTPError as err:
            if err.code == 404:
                return ""
            raise

    def _fetch_search_fallback(self) -> str:
        """Broad search if album or artist tags do not match LRCLIB exactly."""
        query = self.title if self.artist == "Unknown Artist" else f"{self.title} {self.artist}"
        results = self._http_get_json(LRCLIB_SEARCH_URL, {"q": query})
        if isinstance(results, list):
            for item in results:
                lyrics = self._extract_best_lyrics(item)
                if lyrics:
                    return lyrics
        return ""