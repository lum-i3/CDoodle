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
                """
            )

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
        """Return the track ID if already stored; otherwise insert it and return its new ID."""
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT id FROM tracks
                WHERE album_id = ? AND titulo = ?
                """,
                (album_id, title),
            ).fetchone()

            if row:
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