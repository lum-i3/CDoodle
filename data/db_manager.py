import sqlite3
from pathlib import Path

DB_PATH = Path("data") / "cdoodle.db"


class DatabaseManager:
    """Manages local SQLite persistence for albums, tracks, lyrics, and drawings."""

    def __init__(self, db_path: Path = DB_PATH):
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        """Open a SQLite connection with foreign keys enabled and dict-like rows."""
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        return conn

    def _init_schema(self):
        """Create tables defined in the DFR if they do not exist yet."""
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS albums (
                    id TEXT PRIMARY KEY,
                    titulo TEXT NOT NULL,
                    artista TEXT,
                    ruta_portada TEXT,
                    nota_album TEXT,
                    ruta_dibujo_album TEXT
                );

                CREATE TABLE IF NOT EXISTS tracks (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    album_id TEXT NOT NULL,
                    numero_pista INTEGER NOT NULL,
                    titulo TEXT NOT NULL,
                    lyrics_lrc TEXT,
                    FOREIGN KEY (album_id) REFERENCES albums(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS track_notes (
                    track_id INTEGER PRIMARY KEY,
                    nota_texto TEXT,
                    ruta_dibujo TEXT,
                    FOREIGN KEY (track_id) REFERENCES tracks(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS artists (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    nombre TEXT UNIQUE NOT NULL
                );
                """
            )

            # Inside _init_schema(self), after CREATE TABLE statements:
            cols = [row["name"] for row in conn.execute("PRAGMA table_info(albums)").fetchall()]
            if "cover_path" not in cols:
                conn.execute("ALTER TABLE albums ADD COLUMN cover_path TEXT DEFAULT ''")
            # Safe migration: add file_path column to tracks if it does not exist yet
            try:
                conn.execute("ALTER TABLE tracks ADD COLUMN file_path TEXT")
            except sqlite3.OperationalError:
                pass

    def upsert_album(self, album_id: str, title: str, artist: str = "Unknown Artist"):
        """Insert a new album or update its title/artist if it already exists."""
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO albums (id, titulo, artista)
                VALUES (?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    titulo = excluded.titulo,
                    artista = excluded.artista
                """,
                (album_id, title, artist),
            )

    def get_or_create_track(self, album_id: str, track_num: int, title: str) -> int:
        """Return track ID by (album_id, track_num); update title if real metadata arrives."""
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT id, titulo FROM tracks
                WHERE album_id = ? AND numero_pista = ?
                """,
                (album_id, track_num),
            ).fetchone()

            if row:
                # If a real title arrives later (e.g. after offline load), update it in place
                if row["titulo"] != title and not title.startswith("Track "):
                    conn.execute(
                        "UPDATE tracks SET titulo = ? WHERE id = ?",
                        (title, row["id"]),
                    )
                return row["id"]

            cursor = conn.execute(
                """
                INSERT INTO tracks (album_id, numero_pista, titulo, lyrics_lrc)
                VALUES (?, ?, ?, '')
                """,
                (album_id, track_num, title),
            )
            return cursor.lastrowid

    # --- Lyrics persistence (stored in tracks.lyrics_lrc) ---

    def save_lyrics(self, track_id: int, lyrics_text: str):
        with self._connect() as conn:
            conn.execute(
                "UPDATE tracks SET lyrics_lrc = ? WHERE id = ?",
                (lyrics_text, track_id),
            )

    def get_lyrics(self, track_id: int) -> str:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT lyrics_lrc FROM tracks WHERE id = ?",
                (track_id,),
            ).fetchone()
            return row["lyrics_lrc"] if (row and row["lyrics_lrc"]) else ""

    # --- Drawing path persistence (stored in track_notes.ruta_dibujo) ---

    def save_drawing_path(self, track_id: int, drawing_path: str):
        """Insert or update the drawing PNG path linked to a specific track."""
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO track_notes (track_id, nota_texto, ruta_dibujo)
                VALUES (?, '', ?)
                ON CONFLICT(track_id) DO UPDATE SET
                    ruta_dibujo = excluded.ruta_dibujo
                """,
                (track_id, drawing_path),
            )

    def get_drawing_path(self, track_id: int) -> str:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT ruta_dibujo FROM track_notes WHERE track_id = ?",
                (track_id,),
            ).fetchone()
            return row["ruta_dibujo"] if (row and row["ruta_dibujo"]) else ""

    def get_cached_album_metadata(self, album_id: str):
        """Return (album_title, artist, {track_num: title}) only if real track titles are cached."""
        with self._connect() as conn:
            album = conn.execute(
                "SELECT titulo, artista FROM albums WHERE id = ?",
                (album_id,),
            ).fetchone()
            if not album or album["titulo"].startswith("Audio CD ("):
                return None

            rows = conn.execute(
                "SELECT numero_pista, titulo FROM tracks WHERE album_id = ? ORDER BY numero_pista",
                (album_id,),
            ).fetchall()
            track_titles = {row["numero_pista"]: row["titulo"] for row in rows}

            # If tracks are missing or still generic ("Track 01"), force a fresh lookup
            if not track_titles or all(t.startswith("Track ") for t in track_titles.values()):
                return None

            return album["titulo"], album["artista"] or "Unknown Artist", track_titles

    def update_track_metadata(self, track_id: int, new_title: str, new_album: str, new_artist: str):
        """Manually update a track title and its parent album/artist metadata in SQLite."""
        with self._connect() as conn:
            row = conn.execute(
                "SELECT album_id FROM tracks WHERE id = ?",
                (track_id,),
            ).fetchone()
            if not row:
                return

            album_id = row["album_id"]
            conn.execute(
                "UPDATE tracks SET titulo = ? WHERE id = ?",
                (new_title, track_id),
            )
            conn.execute(
                "UPDATE albums SET titulo = ?, artista = ? WHERE id = ?",
                (new_album, new_artist, album_id),
            )

    def get_saved_track_metadata(self, album_id: str, track_num: int):
        """Return (track_id, title, album, artist) if this track already exists in SQLite."""
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT t.id, t.titulo AS track_title,
                       a.titulo AS album_title, a.artista AS artist_name
                FROM tracks t
                JOIN albums a ON a.id = t.album_id
                WHERE t.album_id = ? AND t.numero_pista = ?
                """,
                (album_id, track_num),
            ).fetchone()
            if not row:
                return None
            return (
                row["id"],
                row["track_title"],
                row["album_title"],
                row["artist_name"] or "Unknown Artist",
            )
    
    @staticmethod
    def build_local_album_id(album_title: str, artist_name: str) -> str:
        """Build a stable album_id for local MP3s based on artist and album name."""
        return f"local::{artist_name.strip().lower()}::{album_title.strip().lower()}"

    def upsert_artist(self, artist_name: str):
        """Insert an artist into the catalog if it does not exist yet."""
        clean = artist_name.strip()
        if not clean:
            return
        with self._connect() as conn:
            conn.execute(
                "INSERT OR IGNORE INTO artists (nombre) VALUES (?)",
                (clean,),
            )

    def get_all_artists(self) -> list:
        """Return sorted unique artist names from the catalog and albums table."""
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT nombre AS name FROM artists
                UNION
                SELECT DISTINCT artista AS name FROM albums
                WHERE artista IS NOT NULL AND TRIM(artista) != ''
                ORDER BY name COLLATE NOCASE
                """
            ).fetchall()
            return [row["name"] for row in rows]

    def get_all_albums(self) -> list:
        """Return sorted unique album titles (excluding generic Audio CD placeholders)."""
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT DISTINCT titulo FROM albums
                WHERE titulo IS NOT NULL
                  AND TRIM(titulo) != ''
                  AND titulo NOT LIKE 'Audio CD (%'
                ORDER BY titulo COLLATE NOCASE
                """
            ).fetchall()
            return [row["titulo"] for row in rows]

    def get_saved_local_track(self, file_path: str):
        """Return (track_id, title, album, artist) for a local MP3 matched by file_path."""
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT t.id, t.titulo AS track_title,
                       a.titulo AS album_title, a.artista AS artist_name
                FROM tracks t
                JOIN albums a ON a.id = t.album_id
                WHERE t.file_path = ?
                """,
                (file_path,),
            ).fetchone()
            if not row:
                return None
            return (
                row["id"],
                row["track_title"],
                row["album_title"],
                row["artist_name"] or "Unknown Artist",
            )

    def register_local_track(self, file_path: str, track_num: int, title: str, album: str, artist: str) -> int:
        """Create a new local MP3 track linked to its own (artist, album) record."""
        self.upsert_artist(artist)
        album_id = self.build_local_album_id(album, artist)
        self.upsert_album(album_id, album, artist)
        with self._connect() as conn:
            cursor = conn.execute(
                """
                INSERT INTO tracks (album_id, numero_pista, titulo, lyrics_lrc, file_path)
                VALUES (?, ?, ?, '', ?)
                """,
                (album_id, track_num, title, file_path),
            )
            return cursor.lastrowid

    def update_local_track_metadata(self, track_id: int, new_title: str, new_album: str, new_artist: str):
        """Reassign only this single MP3 track to an existing or newly created album/artist."""
        self.upsert_artist(new_artist)
        new_album_id = self.build_local_album_id(new_album, new_artist)
        self.upsert_album(new_album_id, new_album, new_artist)
        with self._connect() as conn:
            conn.execute(
                "UPDATE tracks SET titulo = ?, album_id = ? WHERE id = ?",
                (new_title, new_album_id, track_id),
            )

    def get_album_cover(self, album_id: str) -> str:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT cover_path FROM albums WHERE id = ?",
                (album_id,),
            ).fetchone()
            return (row["cover_path"] or "") if row else ""

    def save_album_cover(self, album_id: str, cover_path: str):
        with self._connect() as conn:
            conn.execute(
                "UPDATE albums SET cover_path = ? WHERE id = ?",
                (cover_path, album_id),
            )