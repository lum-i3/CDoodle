from pathlib import Path
from PyQt5.QtCore import Qt, QTimer, pyqtSignal
from PyQt5.QtGui import QColor, QPainter, QPen, QPixmap
from PyQt5.QtWidgets import (
    QComboBox,
    QCompleter,
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

ASSETS_DIR = Path("assets")
DEFAULT_CD_IMG = ASSETS_DIR / "cd_default.png"


class SpinningCD(QWidget):
    """Custom widget that rotates a CD image smoothly around its center."""

    def __init__(self, size: int = 260, parent=None):
        super().__init__(parent)
        self.cd_size = size
        self.setFixedSize(size, size)

        self.angle = 0.0
        self.is_playing = True
        self.cd_pixmap = self._load_cd_pixmap()

        # QTimer triggers _rotate_step every 40 ms (~25 FPS, light on Raspberry Pi CPU)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._rotate_step)
        self.timer.start(40)

    def _load_cd_pixmap(self) -> QPixmap:
        """Load assets/cd_default.png or draw a fallback CD if not found yet."""
        if DEFAULT_CD_IMG.exists():
            pix = QPixmap(str(DEFAULT_CD_IMG))
            if not pix.isNull():
                return pix.scaled(
                    self.cd_size, self.cd_size, Qt.KeepAspectRatio, Qt.SmoothTransformation
                )

        # Fallback CD drawn with QPainter so you can test right away
        pix = QPixmap(self.cd_size, self.cd_size)
        pix.fill(Qt.transparent)
        p = QPainter(pix)
        p.setRenderHint(QPainter.Antialiasing)

        # Outer disc
        p.setBrush(QColor("#AD1457"))
        p.setPen(QPen(QColor("#880E4F"), 4))
        p.drawEllipse(6, 6, self.cd_size - 12, self.cd_size - 12)

        # Visual reference line so you can clearly see the rotation
        p.setPen(QPen(QColor("#F8BBD0"), 5))
        p.drawLine(self.cd_size // 2, 16, self.cd_size // 2, self.cd_size // 2 - 35)

        # Center hole
        hole = 60
        offset = (self.cd_size - hole) // 2
        p.setBrush(QColor("#ECEFF1"))
        p.setPen(QPen(QColor("#B0BEC5"), 4))
        p.drawEllipse(offset, offset, hole, hole)
        p.end()
        return pix

    def _rotate_step(self):
        if self.is_playing:
            # Slow rotation (1.5 degrees per tick) so album art stays readable
            self.angle = (self.angle + 1.5) % 360
            self.update()

    def set_playing(self, playing: bool):
        self.is_playing = playing

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setRenderHint(QPainter.SmoothPixmapTransform)

        # Move origin to the center, rotate, and draw centered to prevent wobbling
        cx = self.width() / 2
        cy = self.height() / 2
        painter.translate(cx, cy)
        painter.rotate(self.angle)
        painter.drawPixmap(
            int(-self.cd_pixmap.width() / 2),
            int(-self.cd_pixmap.height() / 2),
            self.cd_pixmap,
        )
        painter.end()

class EditMetadataDialog(QDialog):
    """Compact dialog to edit track info with searchable album/artist dropdowns."""

    def __init__(self, title: str, album: str, artist: str, albums: list, artists: list, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Edit Track Info")
        self.setFixedWidth(380)
        self.setStyleSheet(
            "QDialog { background-color: #FFF9FB; }"
            "QLabel { color: #880E4F; font-size: 13px; font-weight: bold; }"
            "QLineEdit, QComboBox { background-color: #FFFFFF; color: #2B2B2B; font-size: 13px;"
            " border: 1px solid #F48FB1; border-radius: 6px; padding: 5px; }"
        )

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(12)

        form = QFormLayout()
        form.setSpacing(10)

        self.title_input = QLineEdit(title)
        self.album_input = self._make_searchable_combo(albums, album)
        self.artist_input = self._make_searchable_combo(artists, artist)

        form.addRow("Track:", self.title_input)
        form.addRow("Album:", self.album_input)
        form.addRow("Artist:", self.artist_input)

        btn_row = QHBoxLayout()
        btn_row.addStretch()

        cancel_btn = QPushButton("Cancel")
        cancel_btn.setFixedSize(84, 34)
        cancel_btn.setStyleSheet(
            "QPushButton { background-color: #F8BBD0; color: #880E4F; font-weight: bold;"
            " border-radius: 8px; border: none; }"
            "QPushButton:pressed { background-color: #F48FB1; }"
        )
        cancel_btn.clicked.connect(self.reject)

        save_btn = QPushButton("Save")
        save_btn.setFixedSize(84, 34)
        save_btn.setStyleSheet(
            "QPushButton { background-color: #AD1457; color: #FFFFFF; font-weight: bold;"
            " border-radius: 8px; border: none; }"
            "QPushButton:pressed { background-color: #880E4F; }"
        )
        save_btn.clicked.connect(self.accept)

        btn_row.addWidget(cancel_btn)
        btn_row.addWidget(save_btn)

        layout.addLayout(form)
        layout.addLayout(btn_row)

    @staticmethod
    def _make_searchable_combo(items: list, current_value: str) -> QComboBox:
        """Create an editable QComboBox that filters existing entries as you type."""
        combo = QComboBox()
        combo.setEditable(True)
        combo.setInsertPolicy(QComboBox.NoInsert)
        combo.addItems(items)
        combo.setEditText(current_value)

        completer = QCompleter(items, combo)
        completer.setCaseSensitivity(Qt.CaseInsensitive)
        completer.setFilterMode(Qt.MatchContains)
        combo.setCompleter(completer)
        return combo

    def values(self) -> tuple:
        return (
            self.title_input.text(),
            self.album_input.currentText(),
            self.artist_input.currentText(),
        )

class PlayerView(QWidget):
    """Screen 1 (Star): Main CD player with playback controls and navigation."""

    # Emits target view index (0=Skins, 2=Lyrics, 3=Draw)
    navigate_requested = pyqtSignal(int)

    def __init__(self, state_manager, parent=None):
        super().__init__(parent)
        self.state = state_manager
        self.setStyleSheet("background-color: #C5CAE9;")

        main_layout = QHBoxLayout(self)
        main_layout.setContentsMargins(24, 24, 24, 24)
        main_layout.setSpacing(24)

        # Left panel: CD tray container
        cd_container = QWidget()
        cd_container.setFixedWidth(300)
        cd_container.setStyleSheet(
            "background-color: #ECEFF1; border: 2px solid #CFD8DC; border-radius: 20px;"
        )
        cd_layout = QVBoxLayout(cd_container)
        cd_layout.setAlignment(Qt.AlignCenter)

        self.cd_widget = SpinningCD(size=250)
        cd_layout.addWidget(self.cd_widget)

        # Right panel: Pink playback card + Green navigation bar
        right_layout = QVBoxLayout()
        right_layout.setSpacing(20)

        # Pink playback card
        player_card = QWidget()
        player_card.setStyleSheet(
            "background-color: #FCE4EC; border: 2px solid #F48FB1; border-radius: 18px;"
        )
        card_layout = QVBoxLayout(player_card)
        card_layout.setContentsMargins(20, 20, 20, 20)
        card_layout.setSpacing(12)

        self.song_label = QLabel()
        self.song_label.setStyleSheet(
            "font-size: 22px; font-weight: bold; color: #880E4F; border: none;"
        )
        self.album_label = QLabel()
        self.album_label.setStyleSheet(
            "font-size: 14px; color: #AD1457; border: none;"
        )
        
        title_row = QHBoxLayout()
        title_row.setSpacing(8)
        title_row.addWidget(self.song_label, stretch=1)

        self.edit_info_btn = QPushButton("Edit")
        self.edit_info_btn.setFixedSize(52, 26)
        self.edit_info_btn.setStyleSheet(
            "QPushButton { background-color: #F8BBD0; color: #880E4F; font-size: 11px;"
            " font-weight: bold; border-radius: 6px; border: none; }"
            "QPushButton:pressed { background-color: #F48FB1; }"
        )
        self.edit_info_btn.clicked.connect(self._on_edit_metadata)
        title_row.addWidget(self.edit_info_btn)

        # Visual progress bar (mocked at 35% until audio engine is connected)
        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        self.progress.setTextVisible(False)
        self.progress.setFixedHeight(10)
        self.progress.setStyleSheet(
            "QProgressBar { background-color: #FFFFFF; border-radius: 5px; border: none; }"
            "QProgressBar::chunk { background-color: #F06292; border-radius: 5px; }"
        )
        self.state.progress_changed.connect(self.progress.setValue)



        # Playback buttons (Prev, Play/Pause, Next)
        ctrl_layout = QHBoxLayout()
        ctrl_layout.setSpacing(14)

        ctrl_style = (
            "QPushButton { background-color: #F48FB1; color: #FFFFFF; font-size: 16px;"
            " font-weight: bold; border-radius: 10px; border: none; }"
            "QPushButton:pressed { background-color: #EC407A; }"
        )

        prev_btn = QPushButton("Prev")
        self.play_btn = QPushButton("Pause")
        next_btn = QPushButton("Next")

        self.cd_btn = QPushButton("Load CD")
        self.cd_btn.setFixedSize(82, 44)
        self.cd_btn.setStyleSheet(
            "QPushButton { background-color: #AD1457; color: #FFFFFF; font-size: 13px;"
            " font-weight: bold; border-radius: 10px; border: none; }"
            "QPushButton:pressed { background-color: #880E4F; }"
        )
        self.cd_btn.clicked.connect(self._on_load_cd)
        ctrl_layout.addWidget(self.cd_btn)

        for btn in (prev_btn, self.play_btn, next_btn):
            btn.setFixedSize(90, 44)
            btn.setStyleSheet(ctrl_style)

        # Connected to shared StateManager
        prev_btn.clicked.connect(self.state.prev_track)
        self.play_btn.clicked.connect(self.state.toggle_play)
        next_btn.clicked.connect(self.state.next_track)

        ctrl_layout.addStretch()
        ctrl_layout.addWidget(prev_btn)
        ctrl_layout.addWidget(self.play_btn)
        ctrl_layout.addWidget(next_btn)
        ctrl_layout.addStretch()

        card_layout.addLayout(title_row)
        card_layout.addWidget(self.album_label)
        card_layout.addSpacing(8)
        card_layout.addWidget(self.progress)
        card_layout.addSpacing(12)
        card_layout.addLayout(ctrl_layout)

        # Green navigation bar (Home / Skins, Notes / Lyrics, Pencil / Draw)
        nav_card = QWidget()
        nav_card.setFixedHeight(74)
        nav_card.setStyleSheet(
            "background-color: #DCEDC8; border: 2px solid #AED581; border-radius: 16px;"
        )
        nav_layout = QHBoxLayout(nav_card)
        nav_layout.setContentsMargins(16, 10, 16, 10)
        nav_layout.setSpacing(14)

        nav_style = (
            "QPushButton { background-color: #AED581; color: #33691E; font-size: 14px;"
            " font-weight: bold; border-radius: 10px; border: none; }"
            "QPushButton:pressed { background-color: #9CCC65; }"
        )

        nav_items = [("Home (Skins)", 0), ("Lyrics", 2), ("Draw", 3)]
        for label, target_idx in nav_items:
            btn = QPushButton(label)
            btn.setFixedHeight(46)
            btn.setStyleSheet(nav_style)
            btn.clicked.connect(lambda _, idx=target_idx: self.navigate_requested.emit(idx))
            nav_layout.addWidget(btn)

        right_layout.addStretch()
        right_layout.addWidget(player_card)
        right_layout.addStretch()
        right_layout.addWidget(nav_card)

        main_layout.addWidget(cd_container)
        main_layout.addLayout(right_layout)

        # Subscribe to shared state signals
        self.state.track_changed.connect(self._on_track_changed)
        self.state.playback_changed.connect(self._on_playback_changed)

        # Initialize UI with current state
        title, album = self.state.current_track()
        self._on_track_changed(title, album)
        self._on_playback_changed(self.state.is_playing)

    def _on_track_changed(self, title: str, album: str):
        self.song_label.setText(title)
        self.album_label.setText(album)

    def _on_playback_changed(self, is_playing: bool):
        self.cd_widget.set_playing(is_playing)
        self.play_btn.setText("Pause" if is_playing else "Play")

    def _on_load_cd(self):
        if self.state.is_cd_mode():
            self.state.load_local_files()
            self.cd_btn.setText("Load CD")
            return

        loaded, warning_msg = self.state.load_cd()
        if loaded:
            self.cd_btn.setText("Local")
            if warning_msg:
                QMessageBox.warning(self, "CD Metadata Unavailable", warning_msg)
        else:
            self.cd_btn.setText("No CD")
            QTimer.singleShot(1500, lambda: self.cd_btn.setText("Load CD"))

    def _on_edit_metadata(self):
        track = self.state.current_track_info()
        dialog = EditMetadataDialog(
            title=track["title"],
            album=track["album"],
            artist=track.get("artist", "Unknown Artist"),
            albums=self.state.db.get_all_albums(),
            artists=self.state.db.get_all_artists(),
            parent=self,
        )
        if dialog.exec_() == QDialog.Accepted:
            new_title, new_album, new_artist = dialog.values()
            self.state.update_current_track_metadata(new_title, new_album, new_artist)