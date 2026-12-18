import json
import os
import urllib.error
import urllib.request
import time
from pathlib import Path

# Register project root so Windows (Python 3.8+) can load discid.dll
PROJECT_ROOT = Path(__file__).resolve().parent.parent
os.environ["PATH"] = str(PROJECT_ROOT) + os.pathsep + os.environ.get("PATH", "")
if hasattr(os, "add_dll_directory"):
    os.add_dll_directory(str(PROJECT_ROOT))

try:
    import discid
    DISCID_AVAILABLE = True
except (ImportError, OSError) as exc:
    print(f"[CDReader] Failed to load discid: {exc}")
    DISCID_AVAILABLE = False

MUSICBRAINZ_DISCID_URL = "https://musicbrainz.org/ws/2/discid/{disc_id}?inc=recordings+artist-credits&fmt=json"
REQUEST_HEADERS = {"User-Agent": "CDoodleCyberdeck/1.0 (https://github.com/cdoodle)"}
TIMEOUT_SEC = 6
REQUEST_HEADERS = {
    "User-Agent": "CDoodleCyberdeck/1.0 ( cdoodle-app@example.com )",
    "Accept": "application/json",
}


class CDReader:
    """Reads physical Audio CD TOC via libdiscid and fetches metadata from MusicBrainz."""

    @staticmethod
    def is_available() -> bool:
        return DISCID_AVAILABLE

    @staticmethod
    @staticmethod
    def read_cd(device: str = None, db_manager=None) -> tuple:
        """
        Read an inserted Audio CD and return (tracks_list, warning_message).
        warning_message is empty when metadata is loaded from cache or MusicBrainz.
        """
        if not DISCID_AVAILABLE:
            print("[CDReader] libdiscid not found. CD reading disabled.")
            return [], ""

        try:
            target_device = device or discid.get_default_device()
            disc = discid.read(target_device)
            print(
            f"[CDReader] TOC: first={disc.first_track_num}, "
            f"last={disc.last_track_num}, count={len(disc.tracks)}"
            )
        except Exception as exc:
            print(f"[CDReader] No audio CD detected: {exc}")
            return [], ""

        disc_id = disc.id
        album_title = f"Audio CD ({disc_id[:8]})"
        artist_name = "Unknown Artist"
        track_titles = {}
        warning_msg = ""

        # Check SQLite cache first; query MusicBrainz only if not cached
        mb_data = db_manager.get_cached_album_metadata(disc_id) if db_manager else None
        if not mb_data:
            mb_data, warning_msg = CDReader._fetch_musicbrainz(disc_id)
        if mb_data:
            album_title, artist_name, track_titles = mb_data

        tracks = []
        for track in disc.tracks:
            num = track.number
            tracks.append(
                {
                    "source": "cd",
                    "path": "cdda://",
                    "device": target_device,
                    "disc_id": disc_id,
                    "track_num": num,
                    "duration_sec": float(track.seconds),
                    "title": track_titles.get(num, f"Track {num:02d}"),
                    "album": album_title,
                    "artist": artist_name,
                }
            )
        return tracks, warning_msg

    @staticmethod
    def _fetch_musicbrainz(disc_id: str):
        """Query MusicBrainz JSON API with a single retry on HTTP 503 rate limits."""
        url = MUSICBRAINZ_DISCID_URL.format(disc_id=disc_id)
        req = urllib.request.Request(url, headers=REQUEST_HEADERS)

        data = None
        for attempt in range(2):
            try:
                with urllib.request.urlopen(req, timeout=TIMEOUT_SEC) as response:
                    data = json.loads(response.read().decode("utf-8"))
                break
            except urllib.error.HTTPError as err:
                if err.code == 503 and attempt == 0:
                    time.sleep(1.5)
                    continue
                print(f"[CDReader] MusicBrainz HTTP error {err.code}: {err.reason}")
                return None, (
                    f"MusicBrainz is temporarily unavailable (HTTP {err.code}).\n"
                    "Generic track names were loaded. Try reloading in a moment."
                )
            except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
                print(f"[CDReader] MusicBrainz lookup skipped/offline: {exc}")
                return None, (
                    "Could not reach MusicBrainz (offline or timeout).\n"
                    "Generic track names were loaded."
                )

        if not data:
            return None, "No metadata returned by MusicBrainz. Generic track names were loaded."

        releases = data.get("releases") or []
        if not releases:
            return None, "This CD was not found in MusicBrainz. Generic track names were loaded."

        best_album = "Audio CD"
        best_artist = "Unknown Artist"
        best_tracks = {}

        for release in releases:
            album_title = release.get("title", "Audio CD")
            credits_list = release.get("artist-credit") or []
            artist_name = (
                "".join(c.get("name", "") + c.get("joinphrase", "") for c in credits_list).strip()
                or "Unknown Artist"
            )

            track_titles = {}
            for medium in release.get("media") or []:
                disc_ids = [d.get("id") for d in (medium.get("discs") or [])]
                if disc_id in disc_ids:
                    for idx, tr in enumerate(medium.get("tracks") or [], start=1):
                        pos = tr.get("position") or idx
                        title = tr.get("title") or (tr.get("recording") or {}).get("title")
                        if title:
                            track_titles[int(pos)] = title
                    if track_titles:
                        print(f"[CDReader] MusicBrainz matched: {album_title} ({len(track_titles)} tracks)")
                        return (album_title, artist_name, track_titles), ""

            # Keep first release metadata as fallback if no release had track titles
            if best_album == "Audio CD":
                best_album, best_artist, best_tracks = album_title, artist_name, track_titles

        print(f"[CDReader] MusicBrainz matched: {best_album} ({len(best_tracks)} tracks)")
        return (best_album, best_artist, best_tracks), ""