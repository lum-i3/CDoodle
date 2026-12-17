from pathlib import Path
from mutagen import File as MutagenFile

SUPPORTED_EXTS = {".mp3", ".flac", ".wav"}


class MediaScanner:
    """Scans a local directory (or USB mount) and extracts audio metadata."""

    @staticmethod
    def scan_folder(folder_path: Path) -> list:
        tracks = []
        if not folder_path.exists():
            folder_path.mkdir(parents=True, exist_ok=True)
            return tracks

        for file_path in sorted(folder_path.rglob("*")):
            if file_path.suffix.lower() in SUPPORTED_EXTS:
                tracks.append(MediaScanner._read_metadata(file_path))
        return tracks

    @staticmethod
    def _read_metadata(file_path: Path) -> dict:
        # Default fallback values if the audio file has no ID3 tags
        title = file_path.stem
        album = file_path.parent.name or "Unknown Album"
        artist = "Unknown Artist"

        try:
            audio = MutagenFile(str(file_path), easy=True)
            if audio:
                title = audio.get("title", [title])[0]
                album = audio.get("album", [album])[0]
                artist = audio.get("artist", [artist])[0]
        except Exception as exc:
            print(f"[MediaScanner] Could not read tags for {file_path.name}: {exc}")

        return {
            "path": str(file_path),
            "title": title,
            "album": album,
            "artist": artist,
        }