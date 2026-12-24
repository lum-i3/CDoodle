import time
from core.lyrics_fetcher import LyricsFetchWorker
from pathlib import Path
from PyQt5.QtCore import QObject, QTimer, pyqtSignal
from core.audio_engine import AudioEngine
from core.media_scanner import MediaScanner
from data.db_manager import DatabaseManager
from core.cd_reader import CDReader
from core.cover_manager import extract_embedded_cover, save_manual_cover
from core.cover_manager import CoverFetchWorker, extract_embedded_cover, save_manual_cover

MUSIC_DIR = Path("data") / "music"
RESTART_THRESHOLD_SEC = 3.0

class StateManager(QObject):
    """Single source of truth for playback state, audio engine, and SQLite IDs."""

    track_changed = pyqtSignal(str, str)  # (song_title, album_name)
    playback_changed = pyqtSignal(bool)   # (is_playing)
    progress_changed = pyqtSignal(int)    # (0 to 100)
    time_changed = pyqtSignal(float)      # Current playback time in seconds
    cover_changed = pyqtSignal(str)  # Path to album cover image, or "" for default disc
    lyrics_updated = pyqtSignal(int, str)  # (track_id, lyrics_text)
    lyrics_status = pyqtSignal(int, str)   # (track_id, status_message)

    def __init__(self, db_manager: DatabaseManager, parent=None):
        super().__init__(parent)
        self.db = db_manager
        self.audio = AudioEngine()
        self._last_poll_ts = time.time()
        self._lyrics_worker = None
        self._attempted_lyrics_ids = set()

        scanned = MediaScanner.scan_folder(MUSIC_DIR)
        if scanned:
            self.tracks = scanned
        else:
            self.tracks = [
                {"path": "", "title": "Time to Dance", "album": "A Fever You Can't Sweat Out", "artist": "Panic! At The Disco"},
                {"path": "", "title": "cardigan", "album": "folklore", "artist": "Taylor Swift"},
                {"path": "", "title": "Welcome to the Black Parade", "album": "The Black Parade", "artist": "My Chemical Romance"},
            ]

        # Sync scanned tracks into SQLite so every track has a real database ID
        self._register_tracks_in_db()

        self.current_idx = 0
        self.is_playing = False

        self.progress_timer = QTimer(self)
        self.progress_timer.timeout.connect(self._poll_progress)
        self.progress_timer.start(250)

        self._cover_worker = None
        self._attempted_cover_ids = set()

    def _register_tracks_in_db(self):
        for idx, track in enumerate(self.tracks, start=1):
            album_name = track["album"]
            artist_name = track.get("artist", "Unknown Artist")

            if track.get("source") == "cd":
                album_id = track["disc_id"]
                track_num = track["track_num"]
                self.db.upsert_artist(artist_name)
                self.db.upsert_album(album_id, album_name, artist_name)
                track["db_id"] = self.db.get_or_create_track(album_id, track_num, track["title"])
            else:
                file_path = track.get("path") or f"mock::{track['title'].lower()}"
                saved = self.db.get_saved_local_track(file_path)
                if saved:
                    track["db_id"], track["title"], track["album"], track["artist"] = saved
                else:
                    track["db_id"] = self.db.register_local_track(
                        file_path, idx, track["title"], album_name, artist_name
                    )
            
    def current_track(self) -> tuple:
        track = self.tracks[self.current_idx]
        return track["title"], track["album"]

    def current_track_id(self) -> int:
        return self.tracks[self.current_idx]["db_id"]

    def current_track_info(self) -> dict:
        """Return the full dictionary (db_id, title, album, artist, path) of the active track."""
        return self.tracks[self.current_idx]

    def start_playback(self):
        """Play the current track (local file or physical Audio CD track)."""
        track = self.tracks[self.current_idx]
        if track.get("source") == "cd":
            self.audio.play_cd_track(track["track_num"], track.get("device"))
        else:
            self.audio.play_file(track["path"])
        self.is_playing = True
        self.playback_changed.emit(self.is_playing)

    def load_cd(self, device: str = None) -> tuple:
        """Scan an inserted Audio CD, sync it into SQLite, and return (loaded, warning_msg)."""
        cd_tracks, warning_msg = CDReader.read_cd(device, db_manager=self.db)
        if not cd_tracks:
            return False, ""

        self.audio.stop()
        self.tracks = cd_tracks
        self._register_tracks_in_db()
        self.current_idx = 0
        self._load_and_play_current()
        return True, warning_msg

    def toggle_play(self):
        if not self.is_playing and self.audio.get_progress_percent() == 0:
            self.start_playback()
            return
        self.is_playing = not self.is_playing
        self.audio.set_paused(not self.is_playing)
        self.playback_changed.emit(self.is_playing)

    def next_track(self):
        self.current_idx = (self.current_idx + 1) % len(self.tracks)
        self._load_and_play_current()

    def prev_track(self):
        # If more than 3 seconds have passed, restart the current track first
        if self.audio.get_time_pos() > RESTART_THRESHOLD_SEC:
            self.audio.restart_track()
            self.progress_changed.emit(0)
            self.time_changed.emit(0.0)
            return

        # Otherwise (within the first 3 seconds), skip to the previous track
        self.current_idx = (self.current_idx - 1) % len(self.tracks)
        self._load_and_play_current()

    def _load_and_play_current(self):
        title, album = self.current_track()
        self.track_changed.emit(title, album)
        self.cover_changed.emit(self.current_cover_path())
        self.start_playback()
        self.auto_fetch_lyrics_for_current()

    def _poll_progress(self):
        now = time.time()
        elapsed = now - self._last_poll_ts
        self._last_poll_ts = now

        # Detect laptop sleep/wake gap (> 5s between 250ms ticks)
        if elapsed > 5.0:
            if self.is_cd_mode():
                print("[StateManager] Wake from sleep detected. Recovering CD playback...")
                self.audio.recover_cd_after_sleep(resume_playback=self.is_playing)
            return

        if not self.is_playing:
            return

        if self.audio.is_track_finished():
            self.next_track()
            return

        self.progress_changed.emit(self.audio.get_progress_percent())
        self.time_changed.emit(self.audio.get_time_pos())

    def is_cd_mode(self) -> bool:
        """Return True if the active playlist comes from a physical Audio CD."""
        return bool(self.tracks) and self.tracks[0].get("source") == "cd"

    def load_local_files(self) -> bool:
        """Stop CD playback and reload local audio files from data/music/."""
        self.audio.stop()
        scanned = MediaScanner.scan_folder(MUSIC_DIR)
        if scanned:
            self.tracks = scanned
        else:
            self.tracks = [
                {"path": "", "title": "Time to Dance", "album": "A Fever You Can't Sweat Out", "artist": "Panic! At The Disco"},
                {"path": "", "title": "cardigan", "album": "folklore", "artist": "Taylor Swift"},
                {"path": "", "title": "Welcome to the Black Parade", "album": "The Black Parade", "artist": "My Chemical Romance"},
            ]

        self._register_tracks_in_db()
        self.current_idx = 0
        self._load_and_play_current()
        return True

    def update_current_track_metadata(self, new_title: str, new_album: str, new_artist: str):
        """Update metadata in SQLite and memory (whole disc for CDs, single track for MP3s)."""
        track = self.tracks[self.current_idx]
        clean_title = new_title.strip() or track["title"]
        clean_album = new_album.strip() or track["album"]
        clean_artist = new_artist.strip() or track.get("artist", "Unknown Artist")

        if track.get("source") == "cd":
            self.db.upsert_artist(clean_artist)
            self.db.update_track_metadata(track["db_id"], clean_title, clean_album, clean_artist)
            current_disc_id = track.get("disc_id")
            for item in self.tracks:
                if item.get("disc_id") == current_disc_id:
                    item["album"] = clean_album
                    item["artist"] = clean_artist
        else:
            self.db.update_local_track_metadata(track["db_id"], clean_title, clean_album, clean_artist)
            track["album"] = clean_album
            track["artist"] = clean_artist

        track["title"] = clean_title
        self.track_changed.emit(clean_title, clean_album)
        
        # Retry cover art fetch with the updated metadata
        self._attempted_cover_ids.discard(self.current_album_id())
        self.cover_changed.emit(self.current_cover_path())

        # Retry lyrics fetch with the updated metadata
        self._attempted_lyrics_ids.discard(self.current_track_id())
        self.auto_fetch_lyrics_for_current()

    def seek_to_percent(self, percent: int):
        """Seek the current track and immediately sync progress bars and karaoke lyrics."""
        self.audio.seek_to_percent(percent)
        self.progress_changed.emit(percent)
        self.time_changed.emit(self.audio.get_time_pos())

    def current_album_id(self) -> str:
        track = self.current_track_info()
        if track.get("source") == "cd":
            return track.get("disc_id") or track["album"].lower()
        return self.db.build_local_album_id(
            track["album"], track.get("artist", "Unknown Artist")
        )

    def current_cover_path(self) -> str:
        """Resolve cover path from SQLite cache, embedded tags, or background web fetch."""
        album_id = self.current_album_id()
        cached = self.db.get_album_cover(album_id)
        if cached and Path(cached).exists():
            return cached

        track = self.current_track_info()
        if track.get("path"):
            extracted = extract_embedded_cover(track["path"], album_id)
            if extracted:
                self.db.save_album_cover(album_id, extracted)
                return extracted

        # Show temporary disc immediately while fetching cover in the background
        self._fetch_cover_online_async(album_id, track)
        return ""

    def set_current_album_cover(self, source_image_path: str):
        """Save a user-selected cover image for the current album and notify all views."""
        album_id = self.current_album_id()
        saved_path = save_manual_cover(source_image_path, album_id)
        if saved_path:
            self.db.save_album_cover(album_id, saved_path)
            self.cover_changed.emit(saved_path)

    def _fetch_cover_online_async(self, album_id: str, track: dict):
        """Launch a background thread to fetch album cover art if not already attempted."""
        if album_id in self._attempted_cover_ids:
            return
        if self._cover_worker is not None and self._cover_worker.isRunning():
            return

        self._attempted_cover_ids.add(album_id)
        self._cover_worker = CoverFetchWorker(
            album_id=album_id,
            album=track.get("album", ""),
            artist=track.get("artist", ""),
            title=track.get("title", ""),
            parent=self,
        )
        self._cover_worker.cover_fetched.connect(self._on_cover_fetched)
        self._cover_worker.start()

    def _on_cover_fetched(self, album_id: str, saved_path: str):
        """Cache downloaded cover in SQLite and refresh views if still on the same album."""
        self.db.save_album_cover(album_id, saved_path)
        if album_id == self.current_album_id():
            self.cover_changed.emit(saved_path)

    def auto_fetch_lyrics_for_current(self, force: bool = False):
        """Fetch lyrics in the background if not cached in SQLite."""
        track_id = self.current_track_id()
        existing = self.db.get_lyrics(track_id)
        if existing and not force:
            return

        if not force and track_id in self._attempted_lyrics_ids:
            self.lyrics_status.emit(track_id, "Lyrics not found for this track.")
            return

        track = self.current_track_info()
        title = (track.get("title") or "").strip()
        album = (track.get("album") or "").strip()
        artist = (track.get("artist") or "").strip()

        # Skip generic placeholder tracks from unrecognized CDs
        if not title or title.startswith("Track ") or album.startswith("Audio CD ("):
            self.lyrics_status.emit(track_id, "Edit track metadata to search lyrics.")
            return

        if self._lyrics_worker is not None and self._lyrics_worker.isRunning():
            return

        self._attempted_lyrics_ids.add(track_id)
        self.lyrics_status.emit(track_id, "Searching lyrics...")

        self._lyrics_worker = LyricsFetchWorker(
            track_id=track_id,
            title=title,
            artist=artist,
            album=album,
            parent=self,
        )
        self._lyrics_worker.finished_fetch.connect(self._on_auto_lyrics_fetched)
        self._lyrics_worker.start()

    def _on_auto_lyrics_fetched(self, lyrics_text: str, status: str):
        track_id = getattr(self._lyrics_worker, "track_id", -1)
        if lyrics_text:
            self.db.save_lyrics(track_id, lyrics_text)
            if track_id == self.current_track_id():
                self.lyrics_updated.emit(track_id, lyrics_text)
        else:
            if track_id == self.current_track_id():
                self.lyrics_status.emit(
                    track_id,
                    "Lyrics not found for this track. Tap Edit to add them manually.",
                )