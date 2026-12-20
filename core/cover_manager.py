import hashlib
import json
import shutil
import urllib.parse
import urllib.request
from pathlib import Path
from mutagen import File as MutagenFile
from PyQt5.QtCore import QThread, pyqtSignal

COVERS_DIR = Path("data") / "covers"


def _cover_filename(album_id: str, ext: str = ".jpg") -> Path:
    COVERS_DIR.mkdir(parents=True, exist_ok=True)
    digest = hashlib.md5(album_id.encode("utf-8")).hexdigest()[:12]
    return COVERS_DIR / f"album_{digest}{ext}"


def extract_embedded_cover(audio_path: str, album_id: str) -> str:
    """Extract embedded cover art from MP3/FLAC files and cache it in data/covers/."""
    if not audio_path or not Path(audio_path).exists():
        return ""

    try:
        audio = MutagenFile(audio_path)
        if audio is None:
            return ""

        img_data = None
        ext = ".jpg"

        # MP3 (ID3 APIC frames)
        if hasattr(audio, "tags") and audio.tags is not None:
            for key, tag in audio.tags.items():
                if key.startswith("APIC"):
                    img_data = tag.data
                    if "png" in (tag.mime or "").lower():
                        ext = ".png"
                    break

        # FLAC pictures
        if img_data is None and hasattr(audio, "pictures") and audio.pictures:
            pic = audio.pictures[0]
            img_data = pic.data
            if "png" in (pic.mime or "").lower():
                ext = ".png"

        if img_data:
            dest = _cover_filename(album_id, ext)
            dest.write_bytes(img_data)
            return str(dest)
    except Exception as err:
        print(f"[CoverManager] Could not extract cover: {err}")

    return ""


def save_manual_cover(source_path: str, album_id: str) -> str:
    """Copy a user-selected image into data/covers/ and return its cached path."""
    src = Path(source_path)
    if not src.exists():
        return ""
    ext = src.suffix.lower() if src.suffix else ".png"
    dest = _cover_filename(album_id, ext)
    shutil.copy2(src, dest)
    return str(dest)


ITUNES_SEARCH_URL = "https://itunes.apple.com/search"
USER_AGENT = "CDoodlePlayer/1.0"
TIMEOUT_SEC = 8

class CoverFetchWorker(QThread):
    """Downloads album cover art in the background from the iTunes Search API."""

    # Emits (album_id, saved_file_path) when a cover is downloaded
    cover_fetched = pyqtSignal(str, str)

    def __init__(self, album_id: str, album: str, artist: str, title: str = "", parent=None):
        super().__init__(parent)
        self.album_id = album_id
        self.album = (album or "").strip()
        self.artist = (artist or "").strip()
        self.title = (title or "").strip()

    def _query_itunes(self, term: str, entity: str) -> str:
        params = urllib.parse.urlencode({"term": term, "entity": entity, "limit": 5})
        req = urllib.request.Request(
            f"{ITUNES_SEARCH_URL}?{params}",
            headers={"User-Agent": USER_AGENT},
        )
        try:
            with urllib.request.urlopen(req, timeout=TIMEOUT_SEC) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except Exception as err:
            print(f"[CoverManager] iTunes request failed: {err}")
            return ""

        for item in data.get("results", []):
            art_url = item.get("artworkUrl100") or item.get("artworkUrl60")
            if art_url:
                # Upgrade thumbnail to 500x500 for sharp circular CD rendering
                return art_url.replace("100x100bb", "500x500bb").replace("60x60bb", "500x500bb")
        return ""

    def run(self):
        # Skip generic placeholder metadata
        if not self.album or self.album.startswith("Audio CD (") or self.album.lower() == "unknown album":
            return

        artist_part = "" if self.artist.lower() == "unknown artist" else self.artist
        album_term = f"{artist_part} {self.album}".strip()

        # 1. Try searching by artist + album
        image_url = self._query_itunes(album_term, entity="album")

        # 2. Fallback to artist + track title if album search found nothing
        if not image_url and self.title:
            song_term = f"{artist_part} {self.title}".strip()
            image_url = self._query_itunes(song_term, entity="song")

        if not image_url:
            return

        try:
            req = urllib.request.Request(image_url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=TIMEOUT_SEC) as resp:
                img_bytes = resp.read()
            if img_bytes:
                dest = _cover_filename(self.album_id, ".jpg")
                dest.write_bytes(img_bytes)
                self.cover_fetched.emit(self.album_id, str(dest))
        except Exception as err:
            print(f"[CoverManager] Could not download cover image: {err}")