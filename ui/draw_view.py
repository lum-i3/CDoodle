from pathlib import Path
from PyQt5.QtCore import QObject, QPoint, Qt, QTimer, pyqtSignal
from PyQt5.QtGui import QColor, QPainter, QPen, QPixmap
from PyQt5.QtWidgets import (
    QLabel,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QWidget,
)
from core.theme_manager import ThemedView
from ui.player_view import SpinningCD

DRAWINGS_DIR = Path("data") / "drawings"
CANVAS_W = 740
CANVAS_H = 320
MAX_UNDO = 5
BRUSH_SIZES = [2, 4, 6, 8]

# Compact palette (6 colors matching Pantalla 3 in Penpot)
COMPACT_COLORS = [
    "#5D2A42",  # Dark plum
    "#DF6D36",  # Orange
    "#DE6C9B",  # Pink
    "#B8C759",  # Lime green
    "#89A7E0",  # Periwinkle blue
    "#FFFFFF",  # White
]

# Expanded palette (14 colors: 2 rows of 7 matching Pantalla 3.1 in Penpot)
EXPANDED_COLORS_TOP = [
    "#6B4226",  # Brown
    "#D9383A",  # Red
    "#DF6D36",  # Orange
    "#F2C92E",  # Yellow
    "#B8C759",  # Lime green
    "#6ED3CF",  # Aqua
    "#89A7E0",  # Periwinkle blue
]
EXPANDED_COLORS_BOTTOM = [
    "#2B2B2B",  # Black
    "#A0A0A0",  # Grey
    "#FFFFFF",  # White
    "#5D2A42",  # Dark plum
    "#DE6C9B",  # Pink
    "#B657D4",  # Purple
    "#4E5CE6",  # Royal blue
]


class DrawingModel(QObject):
    """Shared canvas model synchronized between Screen 3 (compact) and Screen 3.1 (expanded)."""

    canvas_updated = pyqtSignal()
    tool_updated = pyqtSignal()

    def __init__(self, state_manager, parent=None):
        super().__init__(parent)
        self.state = state_manager
        DRAWINGS_DIR.mkdir(parents=True, exist_ok=True)

        self.pixmap = QPixmap(CANVAS_W, CANVAS_H)
        self.pixmap.fill(Qt.transparent)
        self.undo_stack = []

        self.pen_color = QColor("#5D2A42")
        self.pen_width = 4
        self.is_eraser = False

        self.state.track_changed.connect(self._on_track_changed)
        self.load_for_current_track()

    def _drawing_path(self, track_id: int) -> Path:
        return DRAWINGS_DIR / f"track_{track_id}.png"

    def _on_track_changed(self, _title: str, _album: str):
        self.load_for_current_track()

    def load_for_current_track(self):
        self.undo_stack.clear()
        self.pixmap.fill(Qt.transparent)

        track_id = self.state.current_track_id()
        saved_path_str = self.state.db.get_drawing_path(track_id)
        if saved_path_str:
            saved_path = Path(saved_path_str)
            if saved_path.exists():
                loaded = QPixmap(str(saved_path))
                if not loaded.isNull():
                    self.pixmap = loaded.scaled(
                        CANVAS_W, CANVAS_H, Qt.IgnoreAspectRatio, Qt.SmoothTransformation
                    )
        self.canvas_updated.emit()

    def save_for_current_track(self):
        track_id = self.state.current_track_id()
        file_path = self._drawing_path(track_id)
        self.pixmap.save(str(file_path), "PNG")
        self.state.db.save_drawing_path(track_id, str(file_path))

    def push_undo(self):
        self.undo_stack.append(self.pixmap.copy())
        if len(self.undo_stack) > MAX_UNDO:
            self.undo_stack.pop(0)

    def undo(self):
        if self.undo_stack:
            self.pixmap = self.undo_stack.pop()
            self.canvas_updated.emit()

    def clear(self):
        self.push_undo()
        self.pixmap.fill(Qt.transparent)
        self.canvas_updated.emit()

    def set_color(self, hex_color: str):
        self.pen_color = QColor(hex_color)
        self.is_eraser = False
        self.tool_updated.emit()

    def set_eraser(self):
        self.is_eraser = True
        self.tool_updated.emit()

    def cycle_width(self) -> int:
        next_idx = (BRUSH_SIZES.index(self.pen_width) + 1) % len(BRUSH_SIZES)
        self.pen_width = BRUSH_SIZES[next_idx]
        self.tool_updated.emit()
        return self.pen_width

    def draw_segment(self, start: QPoint, end: QPoint):
        painter = QPainter(self.pixmap)
        painter.setRenderHint(QPainter.Antialiasing)
        if self.is_eraser:
            # Clear only the transparent stroke layer; Penpot notebook texture stays intact
            painter.setCompositionMode(QPainter.CompositionMode_Clear)
            pen = QPen(Qt.transparent, self.pen_width * 3, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
        else:
            pen = QPen(self.pen_color, self.pen_width, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)

        painter.setPen(pen)
        painter.drawLine(start, end)
        painter.end()
        self.canvas_updated.emit()


class DrawingCanvas(QWidget):
    """Transparent drawing surface overlaid directly on the Penpot notebook paper."""

    def __init__(self, model: DrawingModel, parent=None):
        super().__init__(parent)
        self.model = model
        self.last_point = None
        self.setStyleSheet("background-color: transparent;")
        self.model.canvas_updated.connect(self.update)

    def _map_to_model(self, widget_pos: QPoint) -> QPoint:
        scale_x = self.model.pixmap.width() / max(1, self.width())
        scale_y = self.model.pixmap.height() / max(1, self.height())
        return QPoint(int(widget_pos.x() * scale_x), int(widget_pos.y() * scale_y))

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.model.push_undo()
            pt = self._map_to_model(event.pos())
            self.last_point = pt
            self.model.draw_segment(pt, pt)

    def mouseMoveEvent(self, event):
        if (event.buttons() & Qt.LeftButton) and self.last_point is not None:
            current = self._map_to_model(event.pos())
            self.model.draw_segment(self.last_point, current)
            self.last_point = current

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.last_point = None

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.SmoothPixmapTransform)
        painter.drawPixmap(self.rect(), self.model.pixmap)
        painter.end()


def _make_swatch_button(hex_color: str, size: int, parent: QWidget) -> QPushButton:
    """Create a square color swatch button with a subtle border for light colors."""
    btn = QPushButton(parent)
    btn.setFixedSize(size, size)
    border = "#D0D0D0" if hex_color.upper() == "#FFFFFF" else "transparent"
    btn.setStyleSheet(
        f"QPushButton {{ background-color: {hex_color}; border: 1px solid {border}; border-radius: 5px; }}"
        "QPushButton:pressed { border: 2px solid #5D2A42; }"
    )
    return btn


class DrawView(ThemedView):
    """Screen 3: Compact drawing view with CD, playback bar, and compact palette."""

    navigate_requested = pyqtSignal(int)

    def __init__(self, state_manager, drawing_model: DrawingModel, theme_manager, parent=None):
        super().__init__(theme_manager, "Pantalla_3.1_Dibujos.png", fallback_color="#C5CAE9", parent=parent)
        self.state = state_manager
        self.model = drawing_model
        self.swatch_buttons = {}

        # 1. Spinning CD in the exact same position as PlayerView and LyricsView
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

        self.progress = QProgressBar(self)
        self.progress.setGeometry(314, 102, 438, 8)
        self.progress.setRange(0, 100)
        self.progress.setTextVisible(False)
        self.progress.setStyleSheet(
            "QProgressBar { background-color: #FFFFFF; border-radius: 4px; border: none; }"
            "QProgressBar::chunk { background-color: #E07A9F; border-radius: 4px; }"
        )

        # 3. Transparent drawing canvas overlaid on the yellow notebook sheet
        self.canvas = DrawingCanvas(self.model, parent=self)
        self.canvas.setGeometry(306, 158, 464, 196)

        # Expand button [+] at the top-right corner of the notebook sheet
        expand_btn = QPushButton(self)
        expand_btn.setGeometry(726, 156, 34, 34)
        expand_btn.setToolTip("Expand Canvas")
        expand_btn.clicked.connect(lambda: self.navigate_requested.emit(4))
        self.theme.apply_button_icon(expand_btn, "agrandar.png", "+", icon_size=(26, 26))

        # 4. Compact white palette card (bottom middle)
        # Top row: 5 colors
        start_x = 326
        step_x = 37
        top_y = 381
        bot_y = 417
        for i, hex_color in enumerate(COMPACT_COLORS[:5]):
            btn = _make_swatch_button(hex_color, 26, self)
            btn.move(start_x + i * step_x, top_y)
            btn.clicked.connect(lambda _, c=hex_color: self.model.set_color(c))
            self.swatch_buttons[hex_color] = btn

        # Bottom row: white swatch + Eraser, Undo, Clear, Save
        white_btn = _make_swatch_button(COMPACT_COLORS[5], 26, self)
        white_btn.move(start_x, bot_y)
        white_btn.clicked.connect(lambda: self.model.set_color(COMPACT_COLORS[5]))
        self.swatch_buttons[COMPACT_COLORS[5]] = white_btn

        tool_specs = [
            (1, "borrar.png", "E", self.model.set_eraser),
            (2, "deshacer.png", "U", self.model.undo),
            (3, "limpiar.png", "C", self.model.clear),
            (4, "guardar.png", "S", self._save_drawing),
        ]
        self.eraser_btn = None
        for col, icon_file, fallback, callback in tool_specs:
            btn = QPushButton(self)
            btn.setGeometry(start_x + col * step_x, bot_y, 26, 26)
            btn.clicked.connect(callback)
            self.theme.apply_button_icon(btn, icon_file, fallback, icon_size=(24, 24))
            if icon_file == "borrar.png":
                self.eraser_btn = btn

        # Vertical brush size button on the right edge of the palette card
        self.size_btn = QPushButton(f"{self.model.pen_width}\npx", self)
        self.size_btn.setGeometry(512, 381, 26, 62)
        self.size_btn.clicked.connect(self.model.cycle_width)
        self.size_btn.setStyleSheet(
            "QPushButton { background-color: #DCDCDC; color: #4A4A4A; font-size: 10px;"
            " font-weight: bold; border-radius: 5px; border: none; }"
            "QPushButton:pressed { background-color: #C4C4C4; }"
        )

        # 5. Green navigation bar (Home / Skins, Lyrics, Player / Star)
        nav_items = [
            (572, "botoncasa.png", "Home", 0),
            (634, "botonlyrics.png", "Lyrics", 2),
            (696, "botonestrella.png", "Player", 1),
        ]
        for x_pos, icon_file, fallback, target_idx in nav_items:
            btn = QPushButton(self)
            btn.setGeometry(x_pos, 386, 60, 60)
            btn.clicked.connect(lambda _, idx=target_idx: self.navigate_requested.emit(idx))
            self.theme.apply_button_icon(btn, icon_file, fallback, icon_size=(54, 54))

        # 6. Top overlay with stars (never blocks mouse clicks)
        self.stickers_overlay = QLabel(self)
        self.stickers_overlay.setGeometry(0, 0, 800, 480)
        self.stickers_overlay.setStyleSheet("background-color: transparent;")
        self.stickers_overlay.setAttribute(Qt.WA_TransparentForMouseEvents)
        overlay_pix = self.theme.get_pixmap("overlays/Pantalla 2_OverlayDibujos.png")
        if not overlay_pix.isNull():
            self.stickers_overlay.setPixmap(overlay_pix)
            self.stickers_overlay.setScaledContents(True)

        # Subscribe to shared state and model signals
        self.state.track_changed.connect(self._on_track_changed)
        self.state.playback_changed.connect(self._on_playback_changed)
        self.state.progress_changed.connect(self.progress.setValue)
        self.model.tool_updated.connect(self._sync_tool_ui)

        title, album = self.state.current_track()
        self._on_track_changed(title, album)
        self._on_playback_changed(self.state.is_playing)
        self._sync_tool_ui()

    def _on_track_changed(self, title: str, album: str):
        self.song_label.setText(title)
        self.album_label.setText(album)
        icon_name = "usb.png" if self.state.is_cd_mode() else "cd.png"
        self.theme.apply_button_icon(self.cd_btn, icon_name, "CD", icon_size=(32, 32))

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

    def _sync_tool_ui(self):
        self.size_btn.setText(f"{self.model.pen_width}\npx")
        active_hex = self.model.pen_color.name().upper()
        for hex_color, btn in self.swatch_buttons.items():
            is_selected = (not self.model.is_eraser) and (hex_color.upper() == active_hex)
            border = "2px solid #5D2A42" if is_selected else (
                "1px solid #D0D0D0" if hex_color.upper() == "#FFFFFF" else "1px solid transparent"
            )
            btn.setStyleSheet(
                f"QPushButton {{ background-color: {hex_color}; border: {border}; border-radius: 5px; }}"
            )

    def _save_drawing(self):
        self.model.save_for_current_track()
        self.size_btn.setText("OK")
        QTimer.singleShot(900, self._sync_tool_ui)


class DrawExpandedView(ThemedView):
    """Screen 3.1: Expanded full-width drawing canvas with 14 colors and mini playback."""

    navigate_requested = pyqtSignal(int)

    def __init__(self, state_manager, drawing_model: DrawingModel, theme_manager, parent=None):
        super().__init__(
            theme_manager, "Pantalla_3.1_DibujosGrande.png", fallback_color="#C5CAE9", parent=parent
        )
        self.state = state_manager
        self.model = drawing_model
        self.swatch_buttons = {}

        # 1. Full-width transparent canvas on top of the crinkled yellow notebook paper
        self.canvas = DrawingCanvas(self.model, parent=self)
        self.canvas.setGeometry(26, 42, 748, 316)

        # Collapse button [-] at the top-right corner of the notebook paper
        collapse_btn = QPushButton(self)
        collapse_btn.setGeometry(714, 43, 38, 38)
        collapse_btn.setToolTip("Collapse Canvas")
        collapse_btn.clicked.connect(lambda: self.navigate_requested.emit(3))
        self.theme.apply_button_icon(collapse_btn, "achicar.png", "-", icon_size=(40, 40))

        # 2. Bottom-left pink playback controls (Prev, Play/Pause, Next)
        prev_btn = QPushButton(self)
        prev_btn.setGeometry(35, 388, 52, 52)
        prev_btn.clicked.connect(self.state.prev_track)
        self.theme.apply_button_icon(prev_btn, "anterior.png", "<<", icon_size=(48, 48))

        self.play_btn = QPushButton(self)
        self.play_btn.setGeometry(91, 388, 52, 52)
        self.play_btn.clicked.connect(self.state.toggle_play)
        self.theme.apply_button_icon(self.play_btn, "pausa.png", "||", icon_size=(48, 48))

        next_btn = QPushButton(self)
        next_btn.setGeometry(147, 388, 52, 52)
        next_btn.clicked.connect(self.state.next_track)
        self.theme.apply_button_icon(next_btn, "siguiente.png", ">>", icon_size=(48, 48))

        # 3. Expanded white palette card (bottom center): 14 colors + 4 tools + brush size
        start_x = 244
        step_x = 35
        row1_y = 356
        row2_y = 390

        for i, hex_color in enumerate(EXPANDED_COLORS_TOP):
            btn = _make_swatch_button(hex_color, 25, self)
            btn.move(start_x + i * step_x, row1_y)
            btn.clicked.connect(lambda _, c=hex_color: self.model.set_color(c))
            self.swatch_buttons[hex_color] = btn

        for i, hex_color in enumerate(EXPANDED_COLORS_BOTTOM):
            btn = _make_swatch_button(hex_color, 25, self)
            btn.move(start_x + i * step_x, row2_y)
            btn.clicked.connect(lambda _, c=hex_color: self.model.set_color(c))
            self.swatch_buttons[hex_color] = btn

        # 4 tool icons in columns 7 and 8
        tool_grid = [
            (7, row1_y, "borrar.png", "E", self.model.set_eraser),
            (8, row1_y, "deshacer.png", "U", self.model.undo),
            (7, row2_y, "limpiar.png", "C", self.model.clear),
            (8, row2_y, "guardar.png", "S", self._save_drawing),
        ]
        for col, y_pos, icon_file, fallback, callback in tool_grid:
            btn = QPushButton(self)
            btn.setGeometry(start_x + col * step_x, y_pos, 25, 25)
            btn.clicked.connect(callback)
            self.theme.apply_button_icon(btn, icon_file, fallback, icon_size=(23, 23))

        # Horizontal brush size button under Clear/Save
        self.size_btn = QPushButton(f"{self.model.pen_width} px", self)
        self.size_btn.setGeometry(start_x + 7 * step_x, 424, 60, 24)
        self.size_btn.clicked.connect(self.model.cycle_width)
        self.size_btn.setStyleSheet(
            "QPushButton { background-color: #DCDCDC; color: #4A4A4A; font-size: 11px;"
            " font-weight: bold; border-radius: 5px; border: none; }"
            "QPushButton:pressed { background-color: #C4C4C4; }"
        )

        # 4. Bottom-right green navigation bar (Home / Skins, Lyrics, Player / Star)
        nav_items = [
            (602, "botoncasa.png", "Home", 0),
            (658, "botonlyrics.png", "Lyrics", 2),
            (714, "botonestrella.png", "Player", 1),
        ]
        for x_pos, icon_file, fallback, target_idx in nav_items:
            btn = QPushButton(self)
            btn.setGeometry(x_pos, 390, 52, 52)
            btn.clicked.connect(lambda _, idx=target_idx: self.navigate_requested.emit(idx))
            self.theme.apply_button_icon(btn, icon_file, fallback, icon_size=(48, 48))

        # 5. Optional top overlay (never blocks mouse clicks)
        self.stickers_overlay = QLabel(self)
        self.stickers_overlay.setGeometry(0, 0, 800, 480)
        self.stickers_overlay.setStyleSheet("background-color: transparent;")
        self.stickers_overlay.setAttribute(Qt.WA_TransparentForMouseEvents)
        overlay_pix = self.theme.get_pixmap("overlays/Pantalla 3.1_Dibujos_overlay.png")
        if not overlay_pix.isNull():
            self.stickers_overlay.setPixmap(overlay_pix)
            self.stickers_overlay.setScaledContents(True)

        # 6. Optional  overlay rendered on top without blocking clicks
        self.stickers_overlay = QLabel(self)
        self.stickers_overlay.setGeometry(0, 0, 800, 480)
        self.stickers_overlay.setStyleSheet("background-color: transparent;")
        self.stickers_overlay.setAttribute(Qt.WA_TransparentForMouseEvents)
        overlay_pix = self.theme.get_pixmap("overlays/Pantalla 3.1_Dibujos_overlay.png")
        if not overlay_pix.isNull():
            self.stickers_overlay.setPixmap(overlay_pix)
            self.stickers_overlay.setScaledContents(True)
        
        # Subscribe to shared state and model signals
        self.state.playback_changed.connect(self._on_playback_changed)
        self.model.tool_updated.connect(self._sync_tool_ui)

        self._on_playback_changed(self.state.is_playing)
        self._sync_tool_ui()

    def _on_playback_changed(self, is_playing: bool):
        icon_name = "pausa.png" if is_playing else "play.png"
        fallback = "||" if is_playing else ">"
        self.theme.apply_button_icon(self.play_btn, icon_name, fallback, icon_size=(48, 48))

    def _sync_tool_ui(self):
        self.size_btn.setText(f"{self.model.pen_width} px")
        active_hex = self.model.pen_color.name().upper()
        for hex_color, btn in self.swatch_buttons.items():
            is_selected = (not self.model.is_eraser) and (hex_color.upper() == active_hex)
            border = "2px solid #5D2A42" if is_selected else (
                "1px solid #D0D0D0" if hex_color.upper() == "#FFFFFF" else "1px solid transparent"
            )
            btn.setStyleSheet(
                f"QPushButton {{ background-color: {hex_color}; border: {border}; border-radius: 5px; }}"
            )

    def _save_drawing(self):
        self.model.save_for_current_track()
        self.size_btn.setText("Saved!")
        QTimer.singleShot(900, self._sync_tool_ui)