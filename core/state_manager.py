from PyQt5.QtCore import QObject, pyqtSignal


class StateManager(QObject):
    """Single source of truth for playback state shared across all views."""

    # Signals emitted whenever track or playback status changes
    track_changed = pyqtSignal(str, str)  # (song_title, album_name)
    playback_changed = pyqtSignal(bool)   # (is_playing)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.tracks = [
            ("Time to Dance", "A Fever You Can't Sweat Out"),
            ("cardigan", "folklore"),
            ("Welcome to the Black Parade", "The Black Parade"),
        ]
        self.current_idx = 0
        self.is_playing = True

    def current_track(self) -> tuple:
        return self.tracks[self.current_idx]

    def toggle_play(self):
        self.is_playing = not self.is_playing
        self.playback_changed.emit(self.is_playing)

    def next_track(self):
        self.current_idx = (self.current_idx + 1) % len(self.tracks)
        title, album = self.current_track()
        self.track_changed.emit(title, album)

    def prev_track(self):
        self.current_idx = (self.current_idx - 1) % len(self.tracks)
        title, album = self.current_track()
        self.track_changed.emit(title, album)