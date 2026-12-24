from PyQt5.QtCore import Qt, QTimer, pyqtSignal
from PyQt5.QtGui import QColor, QFont, QIcon
from PyQt5.QtWidgets import (
    QAbstractItemView,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QStackedWidget,
    QTextEdit,
)
from core.lyrics_fetcher import LyricsFetchWorker, get_active_line_index, parse_lrc
from core.skin_config import SKIN_CUSTOM_TEXTS
from core.theme_manager import ThemedView, ClickableProgressBar
from ui.player_view import SpinningCD


class LyricsView(ThemedView):
    """Screen 2: Synced karaoke view and plain-text lyrics editor styled with Penpot assets."""

    navigate_requested = pyqtSignal(int)

    def __init__(self, state_manager, theme_manager, parent=None):
        super().__init__(theme_manager, "Pantalla_2_Lyrics.png", fallback_color="#C5CAE9", parent=parent)
        self.state = state_manager
        self.fetch_worker = None
        self.parsed_lyrics = []
        self.current_lyric_idx = -1

        # 1. Spinning CD in the exact same position as PlayerView
        self.cd_widget = SpinningCD(size=316, theme_manager=self.theme, parent=self)
        self.cd_widget.move(-71, 67)
        self.state.cover_changed.connect(self.cd_widget.set_cover)
        self.cd_widget.set_cover(self.state.current_cover_path())

        # 2. Top pink card: track title, album, playback controls, and progress bar
        self.song_label = QLabel(self)
        self.song_label.setGeometry(320, 42, 265, 30)
        self.song_label.setStyleSheet(
            "background-color: transparent; font-size: 20px; font-weight: bold; color: #5D2A42;"
        )

        self.album_label = QLabel(self)
        self.album_label.setGeometry(320, 72, 265, 20)
        self.album_label.setStyleSheet(
            "background-color: transparent; font-size: 12px; color: #8E4A65;"
        )

        self.cd_btn = QPushButton(self)
        self.cd_btn.setGeometry(596, 45, 36, 36)
        self.cd_btn.clicked.connect(self._on_load_cd)
        self.theme.apply_button_icon(self.cd_btn, "cd.png", "CD", icon_size=(32, 32))

        prev_btn = QPushButton(self)
        prev_btn.setGeometry(638, 45, 36, 36)
        prev_btn.clicked.connect(self.state.prev_track)
        self.theme.apply_button_icon(prev_btn, "anterior.png", "<<", icon_size=(32, 32))

        self.play_btn = QPushButton(self)
        self.play_btn.setGeometry(680, 45, 36, 36)
        self.play_btn.clicked.connect(self.state.toggle_play)
        self.theme.apply_button_icon(self.play_btn, "pausa.png", "||", icon_size=(32, 32))

        next_btn = QPushButton(self)
        next_btn.setGeometry(722, 45, 36, 36)
        next_btn.clicked.connect(self.state.next_track)
        self.theme.apply_button_icon(next_btn, "siguiente.png", ">>", icon_size=(32, 32))

        self.progress = ClickableProgressBar(self)
        self.progress.seek_requested.connect(self.state.seek_to_percent)
        self.progress.setGeometry(314, 102, 438, 10)
        self.progress.setRange(0, 100)
        self.progress.setTextVisible(False)
        self.progress.setStyleSheet(
            "QProgressBar { background-color: #FFFFFF; border-radius: 4px; border: none; }"
            "QProgressBar::chunk { background-color: #E07A9F; border-radius: 4px; }"
        )

        # 3. Yellow lyrics card: action buttons (Edit/Sync, Fetch .lrc, Save)
        self.mode_btn = QPushButton(self)
        self.mode_btn.setGeometry(666, 168, 28, 28)
        self.mode_btn.setToolTip("Toggle Edit / Sync")
        self.mode_btn.clicked.connect(self._toggle_mode)
        self.theme.apply_button_icon(self.mode_btn, "editar.png", "Edit", icon_size=(22, 22))

        self.fetch_btn = QPushButton(self)
        self.fetch_btn.setGeometry(698, 168, 28, 28)
        self.fetch_btn.setToolTip("Fetch .lrc from LRCLIB")
        self.fetch_btn.clicked.connect(lambda: self.state.auto_fetch_lyrics_for_current(force=True))
        self.theme.apply_button_icon(self.fetch_btn, "descarga_lyrics.png", "Get", icon_size=(22, 22))

        self.save_btn = QPushButton(self)
        self.save_btn.setGeometry(730, 168, 28, 28)
        self.save_btn.setToolTip("Save Lyrics")
        self.save_btn.clicked.connect(self._save_lyrics)
        self.theme.apply_button_icon(self.save_btn, "guardar_lyrics.png", "Save", icon_size=(22, 22))

        # Header label inside the yellow lyrics card
        self.header_label = QLabel("Lyrics", self)
        self.header_label.setGeometry(320, 166, 75, 28)
        self.header_label.setStyleSheet(
            "background-color: transparent; color: #C96F28; font-size: 16px; font-weight: bold;"
        )

        # Status feedback label next to the "Lyrics" header
        self.status_label = QLabel("", self)
        self.status_label.setGeometry(400, 170, 250, 22)
        self.status_label.setStyleSheet(
            "background-color: transparent; color: #C25E28; font-size: 11px; font-weight: bold;"
        )

        # 4. Synced karaoke list (0) + plain-text editor (1) inside the yellow card
        self.lyrics_stack = QStackedWidget(self)
        self.lyrics_stack.setGeometry(316, 198, 444, 156)
        self.lyrics_stack.setStyleSheet("background-color: transparent;")

        scrollbar_qss = (
            "QScrollBar:vertical { background: #FFFDF7; width: 8px; border-radius: 4px; }"
            "QScrollBar::handle:vertical { background: #F4A236; border-radius: 4px; min-height: 24px; }"
            "QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0px; }"
        )

        self.synced_list = QListWidget()
        self.synced_list.setWordWrap(True)
        self.synced_list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.synced_list.setSelectionMode(QAbstractItemView.NoSelection)
        self.synced_list.setFocusPolicy(Qt.NoFocus)
        self.synced_list.setStyleSheet(
            "QListWidget { background-color: transparent; border: none; color: #5D4037; font-size: 18px; }"
            "QListWidget::item { padding: 5px 8px; }"
            + scrollbar_qss
        )

        self.lyrics_editor = QTextEdit()
        self.lyrics_editor.setAcceptRichText(False)
        self.lyrics_editor.setPlaceholderText("Write or fetch .lrc lyrics for this track...")
        self.lyrics_editor.setStyleSheet(
            "QTextEdit { background-color: rgba(255, 255, 255, 110); border: 1px solid #F4C46B;"
            " border-radius: 8px; color: #5D4037; font-size: 18px; padding: 6px; }"
            + scrollbar_qss
        )

        self.lyrics_stack.addWidget(self.synced_list)   # 0: Synced karaoke view
        self.lyrics_stack.addWidget(self.lyrics_editor)  # 1: Plain-text editor

        # 5. Editable note text on the bottom-left white card (change in core/skin_config.py)
        self.note_label = QLabel(SKIN_CUSTOM_TEXTS["lyrics_note"], self)
        self.note_label.setGeometry(316, 384, 150, 68)
        self.note_label.setAlignment(Qt.AlignCenter)
        self.note_label.setStyleSheet(
            "background-color: transparent; color: #5D4037; font-size: 18px; font-weight: bold;"
        )

        self.state.lyrics_updated.connect(self._on_auto_lyrics_updated)
        self.state.lyrics_status.connect(self._on_lyrics_status)

        # 6. Green navigation bar (Home / Skins, Draw, Player / Star)
        nav_items = [
            (572, "botoncasa.png", "Home", 0),
            (634, "botoncrayon.png", "Draw", 3),
            (696, "botonestrella.png", "Player", 1),
        ]
        for x_pos, icon_file, fallback, target_idx in nav_items:
            btn = QPushButton(self)
            btn.setGeometry(x_pos, 386, 60, 60)
            btn.clicked.connect(lambda _, idx=target_idx: self.navigate_requested.emit(idx))
            self.theme.apply_button_icon(btn, icon_file, fallback, icon_size=(54, 54))

        # 7. Top overlay with flowers/stars (never blocks mouse clicks)
        self.stickers_overlay = QLabel(self)
        self.stickers_overlay.setGeometry(0, 0, 800, 480)
        self.stickers_overlay.setStyleSheet("background-color: transparent;")
        self.stickers_overlay.setAttribute(Qt.WA_TransparentForMouseEvents)
        overlay_pix = self.theme.get_pixmap("overlays/Pantalla 2_OverlayLyrics.png")
        if not overlay_pix.isNull():
            self.stickers_overlay.setPixmap(overlay_pix)
            self.stickers_overlay.setScaledContents(True)

        # Subscribe to shared state signals
        self.state.track_changed.connect(self._on_track_changed)
        self.state.playback_changed.connect(self._on_playback_changed)
        self.state.progress_changed.connect(self.progress.setValue)
        self.state.time_changed.connect(self._on_time_changed)

        title, album = self.state.current_track()
        self._on_track_changed(title, album)
        self._on_playback_changed(self.state.is_playing)

    def _show_status(self, message: str, duration_ms: int = 1800):
        self.status_label.setText(message)
        if duration_ms > 0:
            QTimer.singleShot(duration_ms, lambda: self.status_label.setText(""))

    def _on_track_changed(self, title: str, album: str):
        self.song_label.setText(title)
        self.album_label.setText(album)
        icon_name = "usb.png" if self.state.is_cd_mode() else "cd.png"
        self.theme.apply_button_icon(self.cd_btn, icon_name, "CD", icon_size=(32, 32))
        self._load_lyrics()

    def _on_playback_changed(self, is_playing: bool):
        self.cd_widget.set_playing(is_playing)
        icon_name = "pausa.png" if is_playing else "play.png"
        fallback = "||" if is_playing else ">"
        self.theme.apply_button_icon(self.play_btn, icon_name, fallback, icon_size=(32, 32))

    def _on_load_cd(self):
        if self.state.is_cd_mode():
            self.state.load_local_files()
            self.theme.apply_button_icon(self.cd_btn, "cd.png", "CD", icon_size=(32, 32))
            return

        loaded, warning_msg = self.state.load_cd()
        if loaded:
            self.theme.apply_button_icon(self.cd_btn, "usb.png", "Local", icon_size=(32, 32))
            if warning_msg:
                QMessageBox.warning(self, "CD Metadata Unavailable", warning_msg)
        else:
            self._show_status("No CD detected")

    def _load_lyrics(self):
        track_id = self.state.current_track_id()
        raw_text = self.state.db.get_lyrics(track_id)
        self.lyrics_editor.setPlainText(raw_text)
        self._rebuild_synced_view(raw_text)

    def _rebuild_synced_view(self, raw_text: str):
        self.synced_list.clear()
        self.parsed_lyrics = parse_lrc(raw_text)
        self.current_lyric_idx = -1

        if self.parsed_lyrics:
            for _, line in self.parsed_lyrics:
                item = QListWidgetItem(line)
                item.setTextAlignment(Qt.AlignCenter)
                self.synced_list.addItem(item)
            self.lyrics_stack.setCurrentIndex(0)
        elif raw_text.strip():
            for line in raw_text.splitlines():
                item = QListWidgetItem(line)
                item.setTextAlignment(Qt.AlignCenter)
                self.synced_list.addItem(item)
            self.lyrics_stack.setCurrentIndex(0)
        else:
            self.lyrics_stack.setCurrentIndex(1)

    def _toggle_mode(self):
        if self.lyrics_stack.currentIndex() == 0:
            self.lyrics_stack.setCurrentIndex(1)
            self._show_status("Edit mode")
        else:
            self._rebuild_synced_view(self.lyrics_editor.toPlainText())
            self._show_status("Sync mode")

    def _save_lyrics(self):
        track_id = self.state.current_track_id()
        raw_text = self.lyrics_editor.toPlainText()
        self.state.db.save_lyrics(track_id, raw_text)
        self._rebuild_synced_view(raw_text)
        self._show_status("Saved!")

    def _fetch_lyrics(self):
        if self.fetch_worker and self.fetch_worker.isRunning():
            return
        track = self.state.current_track_info()
        self.fetch_btn.setEnabled(False)
        self._show_status("Fetching .lrc...", duration_ms=0)

        self.fetch_worker = LyricsFetchWorker(
            track_id=track["db_id"],
            title=track["title"],
            artist=track.get("artist", ""),
            album=track.get("album", ""),
        )
        self.fetch_worker.finished_fetch.connect(self._on_lyrics_fetched)
        self.fetch_worker.start()

    def _on_lyrics_fetched(self, lyrics_text: str, status: str):
        self.fetch_btn.setEnabled(True)
        if lyrics_text and self.fetch_worker.track_id == self.state.current_track_id():
            self.lyrics_editor.setPlainText(lyrics_text)
            self.state.db.save_lyrics(self.fetch_worker.track_id, lyrics_text)
            self._rebuild_synced_view(lyrics_text)
        self._show_status(status)

    def _on_time_changed(self, current_time: float):
        if not self.parsed_lyrics or self.lyrics_stack.currentIndex() != 0:
            return

        active_idx = get_active_line_index(self.parsed_lyrics, current_time)
        if active_idx == self.current_lyric_idx or active_idx < 0:
            return

        # Reset previous highlighted line
        if 0 <= self.current_lyric_idx < self.synced_list.count():
            prev_item = self.synced_list.item(self.current_lyric_idx)
            prev_item.setForeground(QColor("#5D4037"))
            font = prev_item.font()
            font.setBold(False)
            prev_item.setFont(font)

        # Highlight active line and center it smoothly
        active_item = self.synced_list.item(active_idx)
        active_item.setForeground(QColor("#AD1457"))
        font = active_item.font()
        font.setBold(True)
        active_item.setFont(font)

        self.synced_list.scrollToItem(active_item, QAbstractItemView.PositionAtCenter)
        self.current_lyric_idx = active_idx

    def _on_auto_lyrics_updated(self, track_id: int, lyrics_text: str):
        if track_id != self.state.current_track_id():
            return
        self.lyrics_editor.setPlainText(lyrics_text)
        self._rebuild_synced_view(lyrics_text)

    def _on_lyrics_status(self, track_id: int, message: str):
        if track_id != self.state.current_track_id():
            return
        # Show status notice only if there are no saved lyrics yet
        if not self.lyrics_editor.toPlainText().strip():
            self.synced_list.clear()
            item = QListWidgetItem(message)
            item.setTextAlignment(Qt.AlignCenter)
            self.synced_list.addItem(item)