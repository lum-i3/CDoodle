from pathlib import Path
from PyQt5.QtCore import QRectF, Qt, pyqtSignal
from PyQt5.QtGui import QColor, QPainter, QPainterPath, QPixmap
from PyQt5.QtWidgets import QPushButton
from core.theme_manager import ThemedView

OVERLAY_CANDIDATES = [
    Path("assets") / "rosa.png",
    Path("assets") / "skins" / "bedroom" / "overlays" / "rosa.png",
]


def _load_overlay() -> QPixmap:
    for path in OVERLAY_CANDIDATES:
        if path.exists():
            pix = QPixmap(str(path))
            if not pix.isNull():
                return pix
    return QPixmap()


class SkinPreviewButton(QPushButton):
    """Clickable skin preview card with rounded clipping and glossy pink overlay."""

    def __init__(self, preview_pix: QPixmap, overlay_pix: QPixmap, radius: int = 14, parent=None):
        super().__init__(parent)
        self.preview_pix = preview_pix
        self.overlay_pix = overlay_pix
        self.radius = radius
        self.setCursor(Qt.PointingHandCursor)
        self.setStyleSheet("QPushButton { background-color: transparent; border: none; }")

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setRenderHint(QPainter.SmoothPixmapTransform)

        rect = self.rect()
        if self.isDown():
            # Subtle press feedback
            painter.translate(0, 2)

        # 1. Draw the skin preview clipped to rounded corners
        inner = rect.adjusted(3, 3, -3, -3)
        clip_path = QPainterPath()
        clip_path.addRoundedRect(QRectF(inner), self.radius, self.radius)
        painter.save()
        painter.setClipPath(clip_path)

        if not self.preview_pix.isNull():
            scaled = self.preview_pix.scaled(
                inner.size(),
                Qt.KeepAspectRatioByExpanding,
                Qt.SmoothTransformation,
            )
            crop_x = (scaled.width() - inner.width()) // 2
            crop_y = (scaled.height() - inner.height()) // 2
            painter.drawPixmap(
                inner,
                scaled,
                scaled.rect().adjusted(crop_x, crop_y, -crop_x, -crop_y),
            )
        else:
            painter.fillRect(inner, QColor("#F8BBD0"))

        painter.restore()

        # 2. Draw rosa.png overlay on top of the preview
        if not self.overlay_pix.isNull():
            painter.drawPixmap(rect, self.overlay_pix)

        painter.end()


class SkinsView(ThemedView):
    """Screen 4: Active skin selector using Penpot menu assets."""

    skin_selected = pyqtSignal(str)

    def __init__(self, theme_manager, parent=None):
        super().__init__(theme_manager, "Pantalla_menu.png", fallback_color="#FFF0F5", parent=parent)

        preview_pix = self.theme.get_pixmap("preview_bedroom.png")
        overlay_pix = _load_overlay()

        # Single active skin card centered on screen
        self.skin_btn = SkinPreviewButton(preview_pix, overlay_pix, radius=14, parent=self)
        self.skin_btn.setGeometry(238, 116, 324, 196)
        self.skin_btn.clicked.connect(lambda: self.skin_selected.emit("bedroom"))