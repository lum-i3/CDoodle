import ctypes
import os
from pathlib import Path

os.environ["PATH"] = str(Path.cwd()) + os.pathsep + os.environ.get("PATH", "")

try:
    import mpv
    MPV_AVAILABLE = True
except OSError:
    MPV_AVAILABLE = False


class _WindowsCDPlayer:
    """Built-in Windows MCI Audio CD player (fallback when libmpv-2.dll lacks cdda)."""

    def __init__(self):
        self._mci = ctypes.windll.winmm.mciSendStringW
        self.is_open = False
        self.current_track = 1
        self.track_duration_sec = 0.0

    def _send(self, command: str) -> str:
        buf = ctypes.create_unicode_buffer(256)
        self._mci(command, buf, 255, 0)
        return buf.value

    def play_track(self, track_num: int, device: str = None):
        if not self.is_open:
            drive = (device or "E:").rstrip("\\/")
            self._send(f"open {drive} type cdaudio alias cdplayer shareable")
            self._send("set cdplayer time format tmsf")
            self.is_open = True

        self.current_track = track_num
        total_str = self._send("status cdplayer number of tracks")
        total_tracks = int(total_str) if total_str.isdigit() else 0

        # Read track length in milliseconds
        self._send("set cdplayer time format milliseconds")
        ms_str = self._send(f"status cdplayer length track {track_num}")
        self.track_duration_sec = int(ms_str) / 1000.0 if ms_str.isdigit() else 0.0

        # Switch back to track:min:sec:frame format to play the exact track
        self._send("set cdplayer time format tmsf")
        if total_tracks and track_num >= total_tracks:
            # Last track on disc: play until the end without an out-of-bounds 'to' track
            self._send(f"play cdplayer from {track_num}")
        else:
            self._send(f"play cdplayer from {track_num} to {track_num + 1}")

    def set_paused(self, paused: bool):
        if not self.is_open:
            return
        self._send("pause cdplayer" if paused else "resume cdplayer")

    def get_time_pos(self) -> float:
        if not self.is_open:
            return 0.0
        self._send("set cdplayer time format tmsf")
        pos = self._send("status cdplayer position")
        # Format is TT:MM:SS:FF
        parts = pos.split(":")
        if len(parts) >= 3 and parts[1].isdigit() and parts[2].isdigit():
            return float(int(parts[1]) * 60 + int(parts[2]))
        return 0.0

    def get_progress_percent(self) -> int:
        if self.track_duration_sec <= 0:
            return 0
        return min(100, int((self.get_time_pos() / self.track_duration_sec) * 100))

    def restart_track(self):
        if self.is_open:
            self.play_track(self.current_track)

    def stop(self):
        if self.is_open:
            self._send("stop cdplayer")
            self._send("close cdplayer")
            self.is_open = False

    def seek_to_percent(self, percent: float):
        """Jump to a percentage (0-100) within the current CD track using TMSF."""
        if not self.current_track:
            return
        length_str = self._send(f"status cdplayer length track {self.current_track}")
        parts = length_str.split(":")
        if len(parts) < 2:
            return
        try:
            mins = int(parts[0])
            secs = int(parts[1])
            frames = int(parts[2]) if len(parts) >= 3 else 0
        except ValueError:
            return

        total_frames = (mins * 60 + secs) * 75 + frames
        if total_frames <= 0:
            return

        clamped = max(0.0, min(99.5, percent))
        target_frames = int(total_frames * (clamped / 100.0))
        t_frames = target_frames % 75
        total_secs = target_frames // 75
        t_mins = total_secs // 60
        t_secs = total_secs % 60

        from_pos = f"{self.current_track:02d}:{t_mins:02d}:{t_secs:02d}:{t_frames:02d}"
        total_str = self._send("status cdplayer number of tracks")
        total_tracks = int(total_str) if total_str.isdigit() else 0

        was_paused = self._send("status cdplayer mode") == "paused"
        if total_tracks and self.current_track >= total_tracks:
            self._send(f"play cdplayer from {from_pos}")
        else:
            self._send(f"play cdplayer from {from_pos} to {self.current_track + 1:02d}:00:00:00")

        if was_paused:
            self._send("pause cdplayer")


class AudioEngine:
    """Wrapper around python-mpv (files + Linux CDs) with Windows MCI fallback for CDs."""

    def __init__(self):
        self.is_mock = not MPV_AVAILABLE
        self.player = None
        self.is_cd_mode = False
        self.cd_loaded = False
        self.current_cd_chapter = 0
        self.win_cd = _WindowsCDPlayer() if os.name == "nt" else None

        if MPV_AVAILABLE:
            self.player = mpv.MPV(
                video=False,
                log_handler=lambda level, prefix, text: (
                    print(f"[mpv {level}] {prefix}: {text.strip()}")
                    if level in ("error", "warn", "fatal")
                    else None
                ),
            )
            print("[AudioEngine] Running with real libmpv backend.")
        else:
            print("[AudioEngine] libmpv-2.dll not found. Running in Mock Mode.")

    def _use_win_cd(self) -> bool:
        return self.is_cd_mode and self.win_cd is not None

    def play_file(self, file_path: str):
        if self.win_cd is not None:
            self.win_cd.stop()
        self.is_cd_mode = False
        self.cd_loaded = False
        if self.is_mock or not file_path:
            print(f"[AudioEngine - Mock] Playing file: {file_path}")
            return
        self.player.play(file_path)
        self.player.pause = False

    def play_cd_track(self, track_num: int, device: str = None):
        """Play a physical Audio CD track (1-based)."""
        self.is_cd_mode = True
        chapter_idx = max(0, track_num - 1)
        self.current_cd_chapter = chapter_idx

        # On Windows, use built-in MCI since shinchiro libmpv-2.dll lacks cdda support
        if self.win_cd is not None:
            if not self.is_mock and self.player is not None:
                self.player.stop()
            self.win_cd.play_track(track_num, device)
            return

        if self.is_mock:
            print(f"[AudioEngine - Mock] Playing CD track #{track_num}")
            return

        if device:
            try:
                self.player["cdrom-device"] = device
            except AttributeError:
                pass

        if not self.cd_loaded:
            self.player.play("cdda://")
            self.cd_loaded = True
            if chapter_idx > 0:
                self.player.wait_until_playing()
                self.player.chapter = chapter_idx
        else:
            self.player.chapter = chapter_idx

        self.player.pause = False

    def set_paused(self, paused: bool):
        if self._use_win_cd():
            self.win_cd.set_paused(paused)
            return
        if self.is_mock:
            print(f"[AudioEngine - Mock] Paused: {paused}")
            return
        self.player.pause = paused

    def _get_chapter_bounds(self) -> tuple:
        chapters = self.player.chapter_list or []
        idx = self.current_cd_chapter
        if not chapters or idx >= len(chapters):
            return 0.0, 0.0
        start = float(chapters[idx].get("time", 0.0))
        if idx + 1 < len(chapters):
            end = float(chapters[idx + 1].get("time", start))
        else:
            end = float(self.player.duration or start)
        return start, max(0.0, end - start)

    def get_time_pos(self) -> float:
        if self._use_win_cd():
            return self.win_cd.get_time_pos()
        if self.is_mock or self.player is None:
            return 0.0
        pos = self.player.time_pos
        if pos is None:
            return 0.0
        if self.is_cd_mode:
            start, _dur = self._get_chapter_bounds()
            return max(0.0, float(pos) - start)
        return float(pos)

    def get_progress_percent(self) -> int:
        if self._use_win_cd():
            return self.win_cd.get_progress_percent()
        if self.is_mock or self.player is None:
            return 0
        if self.is_cd_mode:
            _start, dur = self._get_chapter_bounds()
            if dur <= 0:
                return 0
            return min(100, int((self.get_time_pos() / dur) * 100))
        percent = self.player.percent_pos
        return int(percent) if percent is not None else 0

    def restart_track(self):
        if self._use_win_cd():
            self.win_cd.restart_track()
            return
        if self.is_mock or self.player is None:
            print("[AudioEngine - Mock] Restarting current track.")
            return
        if self.is_cd_mode:
            start, _dur = self._get_chapter_bounds()
            self.player.seek(start, reference="absolute")
        else:
            self.player.seek(0, reference="absolute")

    def stop(self):
        if self.win_cd is not None:
            self.win_cd.stop()
        self.cd_loaded = False
        if not self.is_mock and self.player is not None:
            self.player.stop()

    def seek_to_percent(self, percent: float):
        """Seek playback to a percentage between 0 and 100."""
        clamped = max(0.0, min(100.0, float(percent)))

        if self.win_cd is not None and getattr(self, "using_win_cd", False):
            self.win_cd.seek_to_percent(clamped)
            return

        if self.is_mock or self.player is None:
            return

        try:
            # Handle Linux physical CD chapter bounds if active
            if hasattr(self, "_get_chapter_bounds") and getattr(self, "using_cdda", False):
                start, end = self._get_chapter_bounds()
                if end > start:
                    target = start + (end - start) * (clamped / 100.0)
                    self.player.seek(target, reference="absolute")
                    return

            duration = self.player.duration
            if duration and duration > 0:
                self.player.seek(duration * (clamped / 100.0), reference="absolute")
        except Exception as err:
            print(f"[AudioEngine] Seek failed: {err}")