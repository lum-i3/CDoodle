from pathlib import Path
from PyQt5.QtCore import QObject, QPoint, Qt, QTimer, pyqtSignal
from PyQt5.QtGui import QColor, QPainter, QPen, QPixmap
from PyQt5.QtWidgets import (
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)
from ui.player_view import SpinningCD
from core.theme_manager import ThemedView

DRAWINGS_DIR = Path("data") / "drawings"
DRAWINGS_DIR.mkdir(parents=True, exist_ok=True)

# Full internal resolution of the shared canvas (matches expanded view)
CANVAS_W = 740
CANVAS_H = 320
MAX_UNDO = 5
BRUSH_SIZES = [2, 4, 6, 8]


class DrawingModel(QObject):
    """Shared canvas data so Screen 3 and Screen 3.1 always edit the same drawing."""

    canvas_updated = pyqtSignal()
    tool_updated = pyqtSignal()

    def __init__(self, state_manager, parent=None):
        super().__init__(parent)
        self.state = state_manager

        self.pixmap = QPixmap(CANVAS_W, CANVAS_H)
        self.pixmap.fill(Qt.transparent)

        self.pen_color = QColor("#6A1B4D")
        self.pen_width = 4
        self.is_eraser = False
        self.undo_stack = []

        # Automatically load the drawing for each song when track changes
        self.state.track_changed.connect(self._on_track_changed)
        title, _ = self.state.current_track()
        self.load_for_track(title)

    def _drawing_file_path(self, title: str) -> Path:
        safe_name = "".join(c if c.isalnum() else "_" for c in title.lower())
        return DRAWINGS_DIR / f"{safe_name}.png"

    def _on_track_changed(self, title: str, _album: str):
        self.load_for_track(title)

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
        self.is_eraser = False
        self.pen_color = QColor(hex_color)
        self.tool_updated.emit()

    def set_pen(self):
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

    def draw_segment(self, start_pt: QPoint, end_pt: QPoint):
        painter = QPainter(self.pixmap)
        painter.setRenderHint(QPainter.Antialiasing, True)

        if self.is_eraser:
            # Clear only the transparent stroke layer; notebook lines stay untouched
            painter.setCompositionMode(QPainter.CompositionMode_Clear)
            pen = QPen(Qt.transparent, self.pen_width * 3, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
        else:
            pen = QPen(self.pen_color, self.pen_width, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)

        painter.setPen(pen)
        if start_pt == end_pt:
            painter.drawPoint(start_pt)
        else:
            painter.drawLine(start_pt, end_pt)
        painter.end()
        self.canvas_updated.emit()

    def save_current(self) -> bool:
        track_id = self.state.current_track_id()
        file_path = DRAWINGS_DIR / f"track_{track_id}.png"
        if self.pixmap.save(str(file_path), "PNG"):
            self.state.db.save_drawing_path(track_id, str(file_path))
            return True
        return False

    def load_for_track(self, _title: str = ""):
        self.undo_stack.clear()
        self.pixmap.fill(Qt.transparent)
        track_id = self.state.current_track_id()
        saved_path = self.state.db.get_drawing_path(track_id)
        if saved_path and Path(saved_path).exists():
            loaded = QPixmap(saved_path)
            if not loaded.isNull():
                painter = QPainter(self.pixmap)
                painter.drawPixmap(0, 0, loaded)
                painter.end()
        self.canvas_updated.emit()


class DrawingCanvas(QWidget):
    """Interactive yellow notebook sheet restricted strictly to its widget bounds."""

    toggle_expand_requested = pyqtSignal()

    def __init__(self, model: DrawingModel, is_expanded: bool = False, parent=None):
        super().__init__(parent)
        self.model = model
        self.drawing = False
        self.last_point = QPoint()

        # Overlay button in the top-right corner to expand or collapse the canvas
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        top_row = QHBoxLayout()
        top_row.addStretch()

        toggle_btn = QPushButton("[-]" if is_expanded else "[+]")
        toggle_btn.setFixedSize(34, 28)
        toggle_btn.setStyleSheet(
            "QPushButton { background-color: rgba(255, 245, 157, 200); color: #D84315;"
            " font-weight: bold; border: 2px solid #FF8A65; border-radius: 6px; }"
            "QPushButton:pressed { background-color: #FFE082; }"
        )
        toggle_btn.clicked.connect(self.toggle_expand_requested.emit)
        top_row.addWidget(toggle_btn)

        layout.addLayout(top_row)
        layout.addStretch()

        self.model.canvas_updated.connect(self.update)

    def _map_to_model(self, widget_pos: QPoint) -> QPoint:
        """Scale widget touch coordinates proportionally to the shared QPixmap."""
        scale_x = self.model.pixmap.width() / max(1, self.width())
        scale_y = self.model.pixmap.height() / max(1, self.height())
        return QPoint(int(widget_pos.x() * scale_x), int(widget_pos.y() * scale_y))

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.model.push_undo()
            self.drawing = True
            self.last_point = self._map_to_model(event.pos())
            self.model.draw_segment(self.last_point, self.last_point)

    def mouseMoveEvent(self, event):
        if (event.buttons() & Qt.LeftButton) and self.drawing:
            current_pt = self._map_to_model(event.pos())
            self.model.draw_segment(self.last_point, current_pt)
            self.last_point = current_pt

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.drawing = False

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.SmoothPixmapTransform, True)

        # 1. Yellow ruled notebook paper background
        painter.fillRect(self.rect(), QColor("#FFF5B8"))
        line_pen = QPen(QColor("#E6D68A"), 1)
        painter.setPen(line_pen)
        step = 24 if self.height() > 260 else 20
        for y in range(step, self.height(), step):
            painter.drawLine(8, y, self.width() - 8, y)

        # 2. Shared transparent drawing layer scaled cleanly to this widget
        painter.drawPixmap(self.rect(), self.model.pixmap)

        # Subtle paper border
        painter.setPen(QPen(QColor("#E0C97A"), 2))
        painter.drawRect(self.rect().adjusted(1, 1, -1, -1))
        painter.end()


class DrawView(ThemedView):
    """Screen 3: Compact drawing view with spinning CD and playback controls."""

    navigate_requested = pyqtSignal(int)

    def __init__(self, state_manager, drawing_model: DrawingModel, theme_manager, parent=None):
        super().__init__(theme_manager, "draw_bg.png", fallback_color="#C5CAE9", parent=parent)
        self.state = state_manager
        self.model = drawing_model

        main_layout = QHBoxLayout(self)
        main_layout.setContentsMargins(20, 18, 20, 18)
        main_layout.setSpacing(18)

        # Left panel: Reused SpinningCD
        cd_container = QWidget()
        cd_container.setFixedWidth(250)
        cd_container.setStyleSheet(
            "background-color: #ECEFF1; border: 2px solid #CFD8DC; border-radius: 20px;"
        )
        cd_layout = QVBoxLayout(cd_container)
        cd_layout.setAlignment(Qt.AlignCenter)
        self.cd_widget = SpinningCD(size=220, theme_manager=self.theme)
        cd_layout.addWidget(self.cd_widget)

        # Right panel: Pink playback card + Yellow canvas + Tools & Nav
        right_layout = QVBoxLayout()
        right_layout.setSpacing(10)

        # 1. Pink playback card
        player_card = QWidget()
        player_card.setFixedHeight(88)
        player_card.setStyleSheet(
            "background-color: #FCE4EC; border: 2px solid #F48FB1; border-radius: 16px;"
        )
        card_layout = QVBoxLayout(player_card)
        card_layout.setContentsMargins(14, 8, 14, 8)
        card_layout.setSpacing(4)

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
            btn.setFixedSize(54, 32)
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
        self.progress.setFixedHeight(7)
        self.progress.setStyleSheet(
            "QProgressBar { background-color: #FFFFFF; border-radius: 3px; border: none; }"
            "QProgressBar::chunk { background-color: #F06292; border-radius: 3px; }"
        )
        card_layout.addLayout(top_row)
        card_layout.addWidget(self.progress)

        # 2. Yellow canvas (compact)
        self.canvas = DrawingCanvas(self.model, is_expanded=False)
        self.canvas.toggle_expand_requested.connect(lambda: self.navigate_requested.emit(4))

        # 3. Bottom row: Compact tool palette + Green navigation bar
        bottom_row = QHBoxLayout()
        bottom_row.setSpacing(10)

        tools_card = QWidget()
        tools_card.setFixedHeight(96)
        tools_card.setStyleSheet(
            "background-color: #F5F5F5; border: 2px solid #CFD8DC; border-radius: 14px;"
        )
        tools_grid = QGridLayout(tools_card)
        tools_grid.setContentsMargins(8, 8, 8, 8)
        tools_grid.setSpacing(6)

        # Compact palette (6 colors)
        compact_colors = ["#6A1B4D", "#E65100", "#F06292", "#9CCC65", "#64B5F6", "#FFFFFF"]
        for col_idx, hex_color in enumerate(compact_colors):
            c_btn = QPushButton()
            c_btn.setFixedSize(30, 30)
            c_btn.setStyleSheet(
                f"background-color: {hex_color}; border: 2px solid #BDBDBD; border-radius: 6px;"
            )
            c_btn.clicked.connect(lambda _, c=hex_color: self.model.set_color(c))
            tools_grid.addWidget(c_btn, 0, col_idx)

        tool_style = (
            "QPushButton { background-color: #E0E0E0; color: #37474F; font-size: 10px;"
            " font-weight: bold; border-radius: 6px; border: none; }"
            "QPushButton:pressed { background-color: #BDBDBD; }"
        )

        pen_btn = QPushButton("Pen")
        eraser_btn = QPushButton("Eras")
        undo_btn = QPushButton("Undo")
        clear_btn = QPushButton("Clr")
        self.save_btn = QPushButton("Save")
        self.size_btn = QPushButton(f"{self.model.pen_width}px")

        for col_idx, btn in enumerate((pen_btn, eraser_btn, undo_btn, clear_btn, self.save_btn)):
            btn.setFixedSize(36, 30)
            btn.setStyleSheet(tool_style)
            tools_grid.addWidget(btn, 1, col_idx)

        self.size_btn.setFixedSize(38, 66)
        self.size_btn.setStyleSheet(
            "QPushButton { background-color: #ECEFF1; color: #263238; font-size: 11px;"
            " font-weight: bold; border: 1px solid #B0BEC5; border-radius: 6px; }"
        )
        tools_grid.addWidget(self.size_btn, 0, 6, 2, 1)

        pen_btn.clicked.connect(self.model.set_pen)
        eraser_btn.clicked.connect(self.model.set_eraser)
        undo_btn.clicked.connect(self.model.undo)
        clear_btn.clicked.connect(self.model.clear)
        self.save_btn.clicked.connect(self._on_save)
        self.size_btn.clicked.connect(self.model.cycle_width)

        # Green navigation bar
        nav_card = QWidget()
        nav_card.setFixedHeight(96)
        nav_card.setStyleSheet(
            "background-color: #DCEDC8; border: 2px solid #AED581; border-radius: 14px;"
        )
        nav_layout = QHBoxLayout(nav_card)
        nav_layout.setContentsMargins(8, 8, 8, 8)
        nav_layout.setSpacing(6)
        nav_style = (
            "QPushButton { background-color: #AED581; color: #33691E; font-size: 11px;"
            " font-weight: bold; border-radius: 8px; border: none; }"
            "QPushButton:pressed { background-color: #9CCC65; }"
        )
        for label, target_idx in [("Home", 0), ("Lyrics", 2), ("Star", 1)]:
            btn = QPushButton(label)
            btn.setFixedSize(52, 48)
            btn.setStyleSheet(nav_style)
            btn.clicked.connect(lambda _, idx=target_idx: self.navigate_requested.emit(idx))
            nav_layout.addWidget(btn)

        bottom_row.addWidget(tools_card, stretch=1)
        bottom_row.addWidget(nav_card)

        right_layout.addWidget(player_card)
        right_layout.addWidget(self.canvas, stretch=1)
        right_layout.addLayout(bottom_row)

        main_layout.addWidget(cd_container)
        main_layout.addLayout(right_layout)

        # Subscribe to shared state and tool updates
        self.state.track_changed.connect(self._on_track_changed)
        self.state.playback_changed.connect(self._on_playback_changed)
        self.state.progress_changed.connect(self.progress.setValue)
        self.model.tool_updated.connect(self._sync_tool_ui)

        title, album = self.state.current_track()
        self._on_track_changed(title, album)
        self._on_playback_changed(self.state.is_playing)

    def _on_track_changed(self, title: str, album: str):
        self.song_label.setText(title)
        self.album_label.setText(album)

    def _on_playback_changed(self, is_playing: bool):
        self.cd_widget.set_playing(is_playing)
        self.play_btn.setText("Pause" if is_playing else "Play")

    def _sync_tool_ui(self):
        self.size_btn.setText(f"{self.model.pen_width}px")

    def _on_save(self):
        if self.model.save_current():
            self.save_btn.setText("OK")
            QTimer.singleShot(1200, lambda: self.save_btn.setText("Save"))


class DrawExpandedView(ThemedView):
    """Screen 3.1: Large drawing canvas with extended palette and background controls."""

    navigate_requested = pyqtSignal(int)

    def __init__(self, state_manager, drawing_model: DrawingModel, theme_manager, parent=None):
        super().__init__(theme_manager, "draw_expanded_bg.png", fallback_color="#C5CAE9", parent=parent)
        self.state = state_manager
        self.model = drawing_model

        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(18, 16, 18, 14)
        main_layout.setSpacing(10)

        # 1. Expanded yellow canvas
        self.canvas = DrawingCanvas(self.model, is_expanded=True)
        self.canvas.toggle_expand_requested.connect(lambda: self.navigate_requested.emit(3))

        # 2. Bottom bar: Mini playback controls + Extended palette + Green nav
        bottom_row = QHBoxLayout()
        bottom_row.setSpacing(10)

        # Mini pink playback controls (background playback)
        mini_player = QWidget()
        mini_player.setFixedHeight(96)
        mini_player.setStyleSheet(
            "background-color: #FCE4EC; border: 2px solid #F48FB1; border-radius: 14px;"
        )
        mp_layout = QHBoxLayout(mini_player)
        mp_layout.setContentsMargins(8, 8, 8, 8)
        mp_layout.setSpacing(6)

        ctrl_style = (
            "QPushButton { background-color: #F48FB1; color: #FFFFFF; font-size: 11px;"
            " font-weight: bold; border-radius: 8px; border: none; }"
            "QPushButton:pressed { background-color: #EC407A; }"
        )
        prev_btn = QPushButton("Prev")
        self.play_btn = QPushButton("Pause")
        next_btn = QPushButton("Next")
        for btn in (prev_btn, self.play_btn, next_btn):
            btn.setFixedSize(44, 44)
            btn.setStyleSheet(ctrl_style)

        prev_btn.clicked.connect(self.state.prev_track)
        self.play_btn.clicked.connect(self.state.toggle_play)
        next_btn.clicked.connect(self.state.next_track)
        mp_layout.addWidget(prev_btn)
        mp_layout.addWidget(self.play_btn)
        mp_layout.addWidget(next_btn)

        # Extended palette + tools card
        tools_card = QWidget()
        tools_card.setFixedHeight(96)
        tools_card.setStyleSheet(
            "background-color: #F5F5F5; border: 2px solid #CFD8DC; border-radius: 14px;"
        )
        tools_grid = QGridLayout(tools_card)
        tools_grid.setContentsMargins(10, 8, 10, 8)
        tools_grid.setSpacing(6)

        row1_colors = ["#5D4037", "#D32F2F", "#E65100", "#FBC02D", "#9CCC65", "#4DD0E1", "#64B5F6"]
        row2_colors = ["#212121", "#9E9E9E", "#FFFFFF", "#6A1B4D", "#F06292", "#BA68C8", "#5C6BC0"]

        for col_idx, hex_color in enumerate(row1_colors):
            btn = QPushButton()
            btn.setFixedSize(28, 28)
            btn.setStyleSheet(
                f"background-color: {hex_color}; border: 2px solid #BDBDBD; border-radius: 6px;"
            )
            btn.clicked.connect(lambda _, c=hex_color: self.model.set_color(c))
            tools_grid.addWidget(btn, 0, col_idx)

        for col_idx, hex_color in enumerate(row2_colors):
            btn = QPushButton()
            btn.setFixedSize(28, 28)
            btn.setStyleSheet(
                f"background-color: {hex_color}; border: 2px solid #BDBDBD; border-radius: 6px;"
            )
            btn.clicked.connect(lambda _, c=hex_color: self.model.set_color(c))
            tools_grid.addWidget(btn, 1, col_idx)

        tool_style = (
            "QPushButton { background-color: #E0E0E0; color: #37474F; font-size: 10px;"
            " font-weight: bold; border-radius: 6px; border: none; }"
            "QPushButton:pressed { background-color: #BDBDBD; }"
        )
        pen_btn = QPushButton("Pen")
        eraser_btn = QPushButton("Eras")
        undo_btn = QPushButton("Undo")
        clear_btn = QPushButton("Clr")
        self.save_btn = QPushButton("Save")
        self.size_btn = QPushButton(f"{self.model.pen_width}px")

        for btn in (pen_btn, eraser_btn, undo_btn, clear_btn, self.save_btn):
            btn.setFixedSize(38, 28)
            btn.setStyleSheet(tool_style)

        self.size_btn.setFixedSize(46, 28)
        self.size_btn.setStyleSheet(
            "QPushButton { background-color: #ECEFF1; color: #263238; font-size: 11px;"
            " font-weight: bold; border: 1px solid #B0BEC5; border-radius: 6px; }"
        )

        tools_grid.addWidget(pen_btn, 0, 7)
        tools_grid.addWidget(eraser_btn, 0, 8)
        tools_grid.addWidget(undo_btn, 0, 9)
        tools_grid.addWidget(clear_btn, 1, 7)
        tools_grid.addWidget(self.save_btn, 1, 8)
        tools_grid.addWidget(self.size_btn, 1, 9)

        pen_btn.clicked.connect(self.model.set_pen)
        eraser_btn.clicked.connect(self.model.set_eraser)
        undo_btn.clicked.connect(self.model.undo)
        clear_btn.clicked.connect(self.model.clear)
        self.save_btn.clicked.connect(self._on_save)
        self.size_btn.clicked.connect(self.model.cycle_width)

        # Green navigation bar
        nav_card = QWidget()
        nav_card.setFixedHeight(96)
        nav_card.setStyleSheet(
            "background-color: #DCEDC8; border: 2px solid #AED581; border-radius: 14px;"
        )
        nav_layout = QHBoxLayout(nav_card)
        nav_layout.setContentsMargins(8, 8, 8, 8)
        nav_layout.setSpacing(6)
        nav_style = (
            "QPushButton { background-color: #AED581; color: #33691E; font-size: 11px;"
            " font-weight: bold; border-radius: 8px; border: none; }"
            "QPushButton:pressed { background-color: #9CCC65; }"
        )
        for label, target_idx in [("Home", 0), ("Lyrics", 2), ("Star", 1)]:
            btn = QPushButton(label)
            btn.setFixedSize(48, 44)
            btn.setStyleSheet(nav_style)
            btn.clicked.connect(lambda _, idx=target_idx: self.navigate_requested.emit(idx))
            nav_layout.addWidget(btn)

        bottom_row.addWidget(mini_player)
        bottom_row.addWidget(tools_card, stretch=1)
        bottom_row.addWidget(nav_card)

        main_layout.addWidget(self.canvas, stretch=1)
        main_layout.addLayout(bottom_row)

        self.state.playback_changed.connect(self._on_playback_changed)
        self.model.tool_updated.connect(self._sync_tool_ui)
        self._on_playback_changed(self.state.is_playing)

    def _on_playback_changed(self, is_playing: bool):
        self.play_btn.setText("Pause" if is_playing else "Play")

    def _sync_tool_ui(self):
        self.size_btn.setText(f"{self.model.pen_width}px")

    def _on_save(self):
        if self.model.save_current():
            self.save_btn.setText("OK")
            QTimer.singleShot(1200, lambda: self.save_btn.setText("Save"))