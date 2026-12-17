import os
from pathlib import Path

# Allow Windows to find libmpv-2.dll placed in the project root folder
os.environ["PATH"] = str(Path.cwd()) + os.pathsep + os.environ.get("PATH", "")

try:
    import mpv
    MPV_AVAILABLE = True
except OSError:
    MPV_AVAILABLE = False


class AudioEngine:
    """Wrapper around python-mpv with automatic Mock Mode fallback."""

    def __init__(self):
        self.is_mock = not MPV_AVAILABLE
        self.player = None

        if MPV_AVAILABLE:
            # video=False disables video decoding to save RAM on Raspberry Pi Zero 2 W
            self.player = mpv.MPV(video=False)
            print("[AudioEngine] Running with real libmpv backend.")
        else:
            print("[AudioEngine] libmpv-2.dll not found. Running in Mock Mode.")

    def play_file(self, file_path: str):
        if self.is_mock or not file_path:
            print(f"[AudioEngine - Mock] Playing: {file_path}")
            return
        self.player.play(file_path)
        self.player.pause = False

    def set_paused(self, paused: bool):
        if self.is_mock:
            print(f"[AudioEngine - Mock] Paused: {paused}")
            return
        self.player.pause = paused

    def get_progress_percent(self) -> int:
        """Return playback progress as an integer from 0 to 100."""
        if self.is_mock or self.player is None:
            return 0
        percent = self.player.percent_pos
        return int(percent) if percent is not None else 0

    def stop(self):
        if not self.is_mock and self.player is not None:
            self.player.stop()

    def get_time_pos(self) -> float:
        """Return elapsed playback time in seconds (0.0 if unavailable or mock)."""
        if self.is_mock or self.player is None:
            return 0.0
        pos = self.player.time_pos
        return float(pos) if pos is not None else 0.0

    def restart_track(self):
        """Jump back to the beginning of the current track without reloading it."""
        if self.is_mock or self.player is None:
            print("[AudioEngine - Mock] Restarting current track.")
            return
        self.player.seek(0, reference="absolute")