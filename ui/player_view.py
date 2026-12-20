from pathlib import Path
from PyQt5.QtCore import Qt, QTimer, pyqtSignal
from PyQt5.QtGui import QColor, QIcon, QPainter, QPainterPath, QPixmap
from core.theme_manager import PhotoFrame, ThemedView, ClickableProgressBar
from core.skin_config import SKIN_CUSTOM_PHOTOS, SKIN_CUSTOM_TEXTS
from PyQt5.QtWidgets import (
    QComboBox,
    QCompleter,
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
    QFileDialog,
)

ASSETS_DIR = Path("assets")
DEFAULT_CD_CANDIDATES = [
    Path("assets") / "disco_logo_temporal.png",
    Path("assets") / "skins" / "bedroom" / "disco_logo_temporal.png",
    Path("assets") / "discologo.png",
]


class SpinningCD(QWidget):
    """Custom widget that rotates the album cover as a circular CD (or default disc)."""

    def __init__(self, size: int = 297, theme_manager=None, parent=None):
        super().__init__(parent)
        self.setFixedSize(size, size)
        self.cd_size = size
        self.theme = theme_manager
        self.angle = 0.0
        self.is_playing = True
        self.cover_path = ""
        self.cd_pixmap = self._build_cd_pixmap("")

        self.timer = QTimer(self)
        self.timer.timeout.connect(self._rotate_step)
        self.timer.start(40)

    def set_cover(self, cover_path: str):
        """Update the spinning disc image with a new album cover (or fallback if empty)."""
        self.cover_path = cover_path or ""
        self.cd_pixmap = self._build_cd_pixmap(self.cover_path)
        self.update()

    def _build_cd_pixmap(self, cover_path: str) -> QPixmap:
        size = self.cd_size

        # 1. If an album cover exists, crop it into a circular CD with a center hole
        if cover_path and Path(cover_path).exists():
            raw = QPixmap(cover_path)
            if not raw.isNull():
                scaled = raw.scaled(size, size, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
                crop_x = (scaled.width() - size) // 2
                crop_y = (scaled.height() - size) // 2
                square = scaled.copy(crop_x, crop_y, size, size)

                disc = QPixmap(size, size)
                disc.fill(Qt.transparent)
                painter = QPainter(disc)
                painter.setRenderHint(QPainter.Antialiasing)
                painter.setRenderHint(QPainter.SmoothPixmapTransform)

                # Circular outer mask
                outer_path = QPainterPath()
                outer_path.addEllipse(0, 0, size, size)
                painter.setClipPath(outer_path)
                painter.drawPixmap(0, 0, square)

                # Inner translucent ring + transparent center hole
                ring = int(size * 0.30)
                hole = int(size * 0.20)
                painter.setClipping(False)
                painter.setPen(Qt.NoPen)
                painter.setBrush(QColor(255, 255, 255, 130))
                painter.drawEllipse((size - ring) // 2, (size - ring) // 2, ring, ring)

                painter.setCompositionMode(QPainter.CompositionMode_Clear)
                painter.drawEllipse((size - hole) // 2, (size - hole) // 2, hole, hole)
                painter.end()
                return disc

        # 2. Fallback to disco_logo_temporal.png
        for candidate in DEFAULT_CD_CANDIDATES:
            if candidate.exists():
                fallback = QPixmap(str(candidate))
                if not fallback.isNull():
                    return fallback.scaled(size, size, Qt.KeepAspectRatio, Qt.SmoothTransformation)

        print(f"[SpinningCD] Default disc not found. Checked: {[str(p) for p in DEFAULT_CD_CANDIDATES]}")

        # 3. Last-resort painted disc
        pix = QPixmap(size, size)
        pix.fill(Qt.transparent)
        painter = QPainter(pix)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setBrush(QColor("#AD1457"))
        painter.setPen(Qt.NoPen)
        painter.drawEllipse(0, 0, size, size)
        hole = size // 4
        painter.setBrush(QColor("#FFF9FB"))
        painter.drawEllipse((size - hole) // 2, (size - hole) // 2, hole, hole)
        painter.end()
        return pix
    
    def _reload_cd(self, size: int):
        self.cd_pixmap = self._load_cd_pixmap(size)
        self.update()

    def _load_cd_pixmap(self, size: int) -> QPixmap:
        if self.theme is not None:
            skin_cd = self.theme.get_pixmap("discopanic.png")
            if not skin_cd.isNull():
                return skin_cd.scaled(size, size, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        # Fallback disc drawn with QPainter if cd_default.png is missing

        # Fallback CD drawn with QPainter so you can test right away
        pix = QPixmap(size, size)
        pix.fill(Qt.transparent)
        painter = QPainter(pix)
        painter.setRenderHint(QPainter.Antialiasing)
        
        # Outer disc
        painter.setBrush(QColor("#AD1457"))
        
        # Visual reference line so you can clearly see the rotation
        painter.setPen(Qt.NoPen)
        painter.drawEllipse(0, 0, size, size)
        
        # Center hole
        hole = size // 4
        painter.setBrush(QColor("#FFF9FB"))
        painter.drawEllipse((size - hole) // 2, (size - hole) // 2, hole, hole)
        painter.end()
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

        self.selected_cover_path = ""

        self.cover_btn = QPushButton("Choose Cover Image...")
        self.cover_btn.setFixedHeight(32)
        self.cover_btn.setStyleSheet(
            "QPushButton { background-color: #FCE4EC; color: #880E4F; font-weight: bold;"
            " border: 1px solid #F48FB1; border-radius: 6px; padding: 4px 10px; }"
            "QPushButton:pressed { background-color: #F8BBD0; }"
        )
        self.cover_btn.clicked.connect(self._pick_cover)
        form.addRow("Cover:", self.cover_btn)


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

    def _pick_cover(self):
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Select Album Cover",
            "",
            "Images (*.png *.jpg *.jpeg *.webp)",
        )
        if file_path:
            self.selected_cover_path = file_path
            self.cover_btn.setText(Path(file_path).name)

    def values(self) -> tuple:
        return (
            self.title_input.text(),
            self.album_input.currentText(),
            self.artist_input.currentText(),
            self.selected_cover_path,
        )

class PlayerView(ThemedView):
    navigate_requested = pyqtSignal(int)

    def __init__(self, state_manager, theme_manager, parent=None):
        super().__init__(theme_manager, "Pantalla_1_Player.png", fallback_color="#C5CAE9", parent=parent)
        self.state = state_manager

        # 1. Spinning CD centered inside the grey tray
        self.cd_widget = SpinningCD(size=316, theme_manager=self.theme, parent=self)
        self.cd_widget.move(-71, 67)
        self.state.cover_changed.connect(self.cd_widget.set_cover)
        self.cd_widget.set_cover(self.state.current_cover_path())

        # 2. User-replaceable photos
        self.photo_tall = PhotoFrame(self.theme, SKIN_CUSTOM_PHOTOS["tall"], border_px=0, parent=self)
        self.photo_tall.setGeometry(668, 28, 110, 182)

        self.photo_square = PhotoFrame(self.theme, SKIN_CUSTOM_PHOTOS["square"], border_px=0, parent=self)
        self.photo_square.setGeometry(330, 292, 156, 156)

        self.photo_wide = PhotoFrame(self.theme, SKIN_CUSTOM_PHOTOS["wide"], border_px=0, parent=self)
        self.photo_wide.setGeometry(558, 236, 170, 124)

        # 3. Editable note text on the yellow sticky note
        self.note_label = QLabel(SKIN_CUSTOM_TEXTS["player_note"], self)
        self.note_label.setGeometry(374, 206, 148, 86)
        self.note_label.setAlignment(Qt.AlignCenter)
        self.note_label.setStyleSheet(
            "background-color: transparent; color: #5D4037;"
            " font-size: 18px; font-weight: bold;"
        )

        # 4. Track info, edit button, and progress bar inside the pink card
        self.song_label = QLabel(self)
        self.song_label.setGeometry(320, 64, 282, 30)
        self.song_label.setStyleSheet(
            "background-color: transparent; font-size: 20px; font-weight: bold; color: #5D2A42;"
        )

        self.album_label = QLabel(self)
        self.album_label.setGeometry(320, 94, 282, 20)
        self.album_label.setStyleSheet(
            "background-color: transparent; font-size: 12px; color: #8E4A65;"
        )

        self.edit_info_btn = QPushButton(self)
        self.edit_info_btn.setGeometry(612, 64, 28, 28)
        self.edit_info_btn.clicked.connect(self._on_edit_metadata)
        self.theme.apply_button_icon(self.edit_info_btn, "editar_cancion.png", "Edit", icon_size=(22, 22))

        self.progress = ClickableProgressBar(self)
        self.progress.seek_requested.connect(self.state.seek_to_percent)
        self.progress.setGeometry(320, 122, 316, 10)
        self.progress.setRange(0, 100)
        self.progress.setTextVisible(False)
        self.progress.setStyleSheet(
            "QProgressBar { background-color: #FFFFFF; border-radius: 4px; border: none; }"
            "QProgressBar::chunk { background-color: #E07A9F; border-radius: 4px; }"
        )

        # 5. Playback controls (matched visual size across all 4 icons)
        self.cd_btn = QPushButton(self)
        self.cd_btn.setGeometry(402, 140, 36, 36)
        self.cd_btn.clicked.connect(self._on_load_cd)
        self.theme.apply_button_icon(self.cd_btn, "cd.png", "CD", icon_size=(34, 34))

        prev_btn = QPushButton(self)
        prev_btn.setGeometry(450, 140, 36, 36)
        prev_btn.clicked.connect(self.state.prev_track)
        self.theme.apply_button_icon(prev_btn, "anterior.png", "<<", icon_size=(34, 34))

        self.play_btn = QPushButton(self)
        self.play_btn.setGeometry(498, 140, 36, 36)
        self.play_btn.clicked.connect(self.state.toggle_play)
        self.theme.apply_button_icon(self.play_btn, "pausa.png", "||", icon_size=(34, 34))

        next_btn = QPushButton(self)
        next_btn.setGeometry(546, 140, 36, 36)
        next_btn.clicked.connect(self.state.next_track)
        self.theme.apply_button_icon(next_btn, "siguiente.png", ">>", icon_size=(34, 34))

        # 6. Green navigation bar (Home / Skins, Draw, Lyrics)
        nav_items = [
            (572, "botoncasa.png", "Home", 0),
            (634, "botoncrayon.png", "Draw", 3),
            (696, "botonlyrics.png", "Lyrics", 2),
        ]
        for x_pos, icon_file, fallback, target_idx in nav_items:
            btn = QPushButton(self)
            btn.setGeometry(x_pos, 386, 60, 60)
            btn.clicked.connect(lambda _, idx=target_idx: self.navigate_requested.emit(idx))
            self.theme.apply_button_icon(btn, icon_file, fallback, icon_size=(54, 54))

        # 7. Optional stickers/tape overlay rendered on top without blocking clicks
        self.stickers_overlay = QLabel(self)
        self.stickers_overlay.setGeometry(0, 0, 800, 480)
        self.stickers_overlay.setStyleSheet("background-color: transparent;")
        self.stickers_overlay.setAttribute(Qt.WA_TransparentForMouseEvents)
        overlay_pix = self.theme.get_pixmap("overlays/Pantalla_1_overlay.png")
        if not overlay_pix.isNull():
            self.stickers_overlay.setPixmap(overlay_pix)
            self.stickers_overlay.setScaledContents(True)

        # Subscribe to shared state signals
        self.state.track_changed.connect(self._on_track_changed)
        self.state.playback_changed.connect(self._on_playback_changed)
        self.state.progress_changed.connect(self.progress.setValue)

        title, album = self.state.current_track()
        self._on_track_changed(title, album)
        self._on_playback_changed(self.state.is_playing)

    def _on_track_changed(self, title: str, album: str):
        self.song_label.setText(title)
        self.album_label.setText(album)

    def _on_playback_changed(self, is_playing: bool):
        self.cd_widget.set_playing(is_playing)
        icon_name = "pausa.png" if is_playing else "play.png"
        fallback = "||" if is_playing else ">"
        self.theme.apply_button_icon(self.play_btn, icon_name, fallback, icon_size=(34, 34))

    def _on_load_cd(self):
        if self.state.is_cd_mode():
            self.state.load_local_files()
            self.theme.apply_button_icon(self.cd_btn, "cd.png", "CD", icon_size=(34, 34))
            return

        loaded, warning_msg = self.state.load_cd()
        if loaded:
            self.theme.apply_button_icon(self.cd_btn, "usb.png", "Local", icon_size=(34, 34))
            if warning_msg:
                QMessageBox.warning(self, "CD Metadata Unavailable", warning_msg)
        else:
            self.cd_btn.setIcon(QIcon())
            self.cd_btn.setText("No CD")
            QTimer.singleShot(
                1500,
                lambda: self.theme.apply_button_icon(self.cd_btn, "cd.png", "CD", icon_size=(34, 34)),
            )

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
            new_title, new_album, new_artist, new_cover = dialog.values()
            self.state.update_current_track_metadata(new_title, new_album, new_artist)
            if new_cover:
                self.state.set_current_album_cover(new_cover)