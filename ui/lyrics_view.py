from pathlib import Path
from PyQt5.QtCore import Qt, QTimer, pyqtSignal
from PyQt5.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)
from ui.player_view import SpinningCD

LYRICS_DIR = Path("data") / "lyrics"
LYRICS_DIR.mkdir(parents=True, exist_ok=True)


class LyricsView(QWidget):
    """Screen 2: Spinning CD, playback controls, and editable lyrics per track."""

    # Emits target view index (0=Skins, 1=Player, 3=Draw)
    navigate_requested = pyqtSignal(int)

    def __init__(self, state_manager, parent=None):
        super().__init__(parent)
        self.state = state_manager
        self.setStyleSheet("background-color: #C5CAE9;")

        main_layout = QHBoxLayout(self)
        main_layout.setContentsMargins(20, 20, 20, 20)
        main_layout.setSpacing(20)

        # Left panel: Reused SpinningCD inside the tray
        cd_container = QWidget()
        cd_container.setFixedWidth(280)
        cd_container.setStyleSheet(
            "background-color: #ECEFF1; border: 2px solid #CFD8DC; border-radius: 20px;"
        )
        cd_layout = QVBoxLayout(cd_container)
        cd_layout.setAlignment(Qt.AlignCenter)

        self.cd_widget = SpinningCD(size=240)
        cd_layout.addWidget(self.cd_widget)

        # Right panel: Compact playback card + Editable lyrics + Navigation bar
        right_layout = QVBoxLayout()
        right_layout.setSpacing(12)

        # 1. Compact pink playback card
        player_card = QWidget()
        player_card.setFixedHeight(96)
        player_card.setStyleSheet(
            "background-color: #FCE4EC; border: 2px solid #F48FB1; border-radius: 16px;"
        )
        card_layout = QVBoxLayout(player_card)
        card_layout.setContentsMargins(14, 10, 14, 10)
        card_layout.setSpacing(6)

        top_row = QHBoxLayout()
        info_col = QVBoxLayout()
        info_col.setSpacing(0)

        self.song_label = QLabel()
        self.song_label.setStyleSheet(
            "font-size: 16px; font-weight: bold; color: #880E4F; border: none;"
        )
        self.album_label = QLabel()
        self.album_label.setStyleSheet(
            "font-size: 11px; color: #AD1457; border: none;"
        )
        info_col.addWidget(self.song_label)
        info_col.addWidget(self.album_label)

        ctrl_style = (
            "QPushButton { background-color: #F48FB1; color: #FFFFFF; font-size: 12px;"
            " font-weight: bold; border-radius: 8px; border: none; }"
            "QPushButton:pressed { background-color: #EC407A; }"
        )
        prev_btn = QPushButton("Prev")
        self.play_btn = QPushButton("Pause")
        next_btn = QPushButton("Next")

        for btn in (prev_btn, self.play_btn, next_btn):
            btn.setFixedSize(56, 34)
            btn.setStyleSheet(ctrl_style)

        prev_btn.clicked.connect(self.state.prev_track)
        self.play_btn.clicked.connect(self.state.toggle_play)
        next_btn.clicked.connect(self.state.next_track)

        top_row.addLayout(info_col)
        top_row.addStretch()
        top_row.addWidget(prev_btn)
        top_row.addWidget(self.play_btn)
        top_row.addWidget(next_btn)

        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        self.progress.setTextVisible(False)
        self.progress.setFixedHeight(8)
        self.progress.setStyleSheet(
            "QProgressBar { background-color: #FFFFFF; border-radius: 4px; border: none; }"
            "QProgressBar::chunk { background-color: #F06292; border-radius: 4px; }"
        )

        card_layout.addLayout(top_row)
        card_layout.addWidget(self.progress)

        # 2. Editable lyrics container
        lyrics_card = QWidget()
        lyrics_card.setStyleSheet(
            "background-color: #FFF9FB; border: 2px solid #F8BBD0; border-radius: 16px;"
        )
        lyrics_layout = QVBoxLayout(lyrics_card)
        lyrics_layout.setContentsMargins(12, 10, 12, 10)
        lyrics_layout.setSpacing(6)

        header_row = QHBoxLayout()
        lyrics_title = QLabel("Lyrics (Editable)")
        lyrics_title.setStyleSheet(
            "font-size: 13px; font-weight: bold; color: #880E4F; border: none;"
        )

        self.save_btn = QPushButton("Save Lyrics")
        self.save_btn.setFixedSize(96, 28)
        self.save_btn.setStyleSheet(
            "QPushButton { background-color: #AD1457; color: #FFFFFF; font-size: 12px;"
            " font-weight: bold; border-radius: 8px; border: none; }"
            "QPushButton:pressed { background-color: #880E4F; }"
        )
        self.save_btn.clicked.connect(self._save_lyrics)

        header_row.addWidget(lyrics_title)
        header_row.addStretch()
        header_row.addWidget(self.save_btn)

        self.lyrics_editor = QTextEdit()
        self.lyrics_editor.setPlaceholderText("Write or paste song lyrics here...")
        self.lyrics_editor.setStyleSheet(
            "QTextEdit { background-color: #FFFFFF; color: #2B2B2B; font-size: 13px;"
            " border: 1px solid #F8BBD0; border-radius: 8px; padding: 6px; }"
        )

        lyrics_layout.addLayout(header_row)
        lyrics_layout.addWidget(self.lyrics_editor)

        # 3. Green navigation bar (Home / Skins, Star / Player, Pencil / Draw)
        nav_card = QWidget()
        nav_card.setFixedHeight(64)
        nav_card.setStyleSheet(
            "background-color: #DCEDC8; border: 2px solid #AED581; border-radius: 14px;"
        )
        nav_layout = QHBoxLayout(nav_card)
        nav_layout.setContentsMargins(14, 8, 14, 8)
        nav_layout.setSpacing(12)

        nav_style = (
            "QPushButton { background-color: #AED581; color: #33691E; font-size: 13px;"
            " font-weight: bold; border-radius: 10px; border: none; }"
            "QPushButton:pressed { background-color: #9CCC65; }"
        )

        for label, target_idx in [("Home (Skins)", 0), ("Star (Player)", 1), ("Draw", 3)]:
            btn = QPushButton(label)
            btn.setFixedHeight(42)
            btn.setStyleSheet(nav_style)
            btn.clicked.connect(lambda _, idx=target_idx: self.navigate_requested.emit(idx))
            nav_layout.addWidget(btn)

        right_layout.addWidget(player_card)
        right_layout.addWidget(lyrics_card, stretch=1)
        right_layout.addWidget(nav_card)

        main_layout.addWidget(cd_container)
        main_layout.addLayout(right_layout)

        # Subscribe to shared state signals
        self.state.track_changed.connect(self._on_track_changed)
        self.state.playback_changed.connect(self._on_playback_changed)
        self.state.progress_changed.connect(self.progress.setValue)

        # Initialize with current track and state
        title, album = self.state.current_track()
        self._on_track_changed(title, album)
        self._on_playback_changed(self.state.is_playing)

    def _lyrics_file_path(self, title: str) -> Path:
        safe_name = "".join(c if c.isalnum() else "_" for c in title.lower())
        return LYRICS_DIR / f"{safe_name}.txt"

    def _on_track_changed(self, title: str, album: str):
        self.song_label.setText(title)
        self.album_label.setText(album)
        file_path = self._lyrics_file_path(title)
        if file_path.exists():
            self.lyrics_editor.setPlainText(file_path.read_text(encoding="utf-8"))
        else:
            self.lyrics_editor.clear()

    def _on_playback_changed(self, is_playing: bool):
        self.cd_widget.set_playing(is_playing)
        self.play_btn.setText("Pause" if is_playing else "Play")

    def _save_lyrics(self):
        title, _ = self.state.current_track()
        file_path = self._lyrics_file_path(title)
        file_path.write_text(self.lyrics_editor.toPlainText(), encoding="utf-8")
        self.save_btn.setText("Saved!")
        QTimer.singleShot(1200, lambda: self.save_btn.setText("Save Lyrics"))