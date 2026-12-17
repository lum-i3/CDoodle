from pathlib import Path
from PyQt5.QtCore import QObject, QTimer, pyqtSignal
from core.audio_engine import AudioEngine
from core.media_scanner import MediaScanner

MUSIC_DIR = Path("data") / "music"


class StateManager(QObject):
    """Single source of truth for playback state, audio engine, and track list."""

    track_changed = pyqtSignal(str, str)  # (song_title, album_name)
    playback_changed = pyqtSignal(bool)   # (is_playing)
    progress_changed = pyqtSignal(int)    # (0 to 100)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.audio = AudioEngine()

        # Load real audio files from data/music/; fallback to sample list if empty
        scanned = MediaScanner.scan_folder(MUSIC_DIR)
        if scanned:
            self.tracks = scanned
        else:
            self.tracks = [
                {"path": "", "title": "Time to Dance", "album": "A Fever You Can't Sweat Out"},
                {"path": "", "title": "cardigan", "album": "folklore"},
                {"path": "", "title": "Welcome to the Black Parade", "album": "The Black Parade"},
            ]

        self.current_idx = 0
        self.is_playing = False

        # Poll playback progress every 500 ms to update UI progress bars
        self.progress_timer = QTimer(self)
        self.progress_timer.timeout.connect(self._poll_progress)
        self.progress_timer.start(500)

    def current_track(self) -> tuple:
        track = self.tracks[self.current_idx]
        return track["title"], track["album"]

    def start_playback(self):
        """Play the current track from the beginning."""
        track = self.tracks[self.current_idx]
        self.audio.play_file(track["path"])
        self.is_playing = True
        self.playback_changed.emit(self.is_playing)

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
        self.current_idx = (self.current_idx - 1) % len(self.tracks)
        self._load_and_play_current()

    def _load_and_play_current(self):
        title, album = self.current_track()
        self.track_changed.emit(title, album)
        self.start_playback()

    def _poll_progress(self):
        if self.is_playing:
            self.progress_changed.emit(self.audio.get_progress_percent())