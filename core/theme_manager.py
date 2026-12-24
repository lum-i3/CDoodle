from pathlib import Path
from PyQt5.QtCore import QObject, QSize, pyqtSignal
from PyQt5.QtWidgets import QPushButton, QWidget, QProgressBar
from PyQt5.QtCore import Qt
from PyQt5.QtGui import QColor, QFontDatabase, QIcon, QPainter, QPixmap
from core.skin_config import SKIN_FONTS

ASSETS_DIR = Path("assets")
SKINS_DIR = ASSETS_DIR / "skins"
SKINS_DIR = Path("assets") / "skins"
# Scale down tightly cropped icons so they match the visual size of padded icons
ICON_SCALE_OVERRIDES = {
    "cd.png": 0.82,
    "usb.png": 0.82,
    "pausa.png": 0.82,
}

class ThemeManager(QObject):
    """Loads Penpot PNG assets for the active skin with safe fallbacks."""
    skin_changed = pyqtSignal(str)

    def __init__(self, initial_skin: str = "bedroom", parent=None):
        super().__init__(parent)
        self.active_skin = initial_skin

    @property
    def skin_path(self) -> Path:
        return SKINS_DIR / self.active_skin

    def set_skin(self, skin_name: str):
        self.active_skin = skin_name
        self.skin_changed.emit(skin_name)

    def asset_path(self, relative_path: str) -> Path:
        return self.skin_path / relative_path

    def get_pixmap(self, relative_path: str) -> QPixmap:
        """Return a QPixmap if the file exists; otherwise return a null QPixmap."""
        full_path = self.asset_path(relative_path)
        if full_path.exists():
            return QPixmap(str(full_path))
        return QPixmap()

    def apply_button_icon(
        self,
        button: QPushButton,
        icon_name: str,
        fallback_text: str,
        icon_size: tuple = (36, 36),
        transparent_bg: bool = True,
    ) -> bool:
        """Apply a PNG icon from buttons/ if available; fall back to text otherwise."""
        full_path = self.asset_path(f"buttons/{icon_name}")
        if full_path.exists():
            scale = ICON_SCALE_OVERRIDES.get(icon_name, 1.0)
            target_w = max(1, int(icon_size[0] * scale))
            target_h = max(1, int(icon_size[1] * scale))

            scaled_pix = QPixmap(str(full_path)).scaled(
                target_w,
                target_h,
                Qt.KeepAspectRatio,
                Qt.SmoothTransformation,
            )
            button.setText("")
            button.setIcon(QIcon(scaled_pix))
            button.setIconSize(QSize(target_w, target_h))
            if transparent_bg:
                button.setStyleSheet(
                    "QPushButton { background-color: transparent; border: none; }"
                    "QPushButton:pressed { background-color: rgba(255, 255, 255, 60); border-radius: 8px; }"
                )
            return True

        button.setIcon(QIcon())
        button.setText(fallback_text)
        return False

    def get_font_family(self) -> str:
        """Load bundled skin fonts (if present) and return the active skin font family."""
        fonts_dir = self.skin_path / "fonts"
        if fonts_dir.exists():
            for font_file in fonts_dir.glob("*.ttf"):
                QFontDatabase.addApplicationFont(str(font_file))
            for font_file in fonts_dir.glob("*.otf"):
                QFontDatabase.addApplicationFont(str(font_file))

        return SKIN_FONTS.get(self.active_skin, "Segoe UI")


class ThemedView(QWidget):
    """Base QWidget that paints a 800x480 skin background behind child layouts."""

    def __init__(
        self,
        theme_manager: ThemeManager,
        bg_filename: str,
        fallback_color: str = "#C5CAE9",
        parent=None,
    ):
        super().__init__(parent)
        self.theme = theme_manager
        self.bg_filename = bg_filename
        self.fallback_color = fallback_color
        self.bg_pixmap = QPixmap()

        self.theme.skin_changed.connect(self._reload_background)
        self._reload_background()
        self._apply_skin_font()

    def _reload_background(self):
        # 1. Try skin-specific background (assets/skins/<skin>/backgrounds/)
        self.bg_pixmap = self.theme.get_pixmap(f"backgrounds/{self.bg_filename}")

        # 2. Fallback to global background in assets/ (e.g., Pantalla_menu.png)
        if self.bg_pixmap.isNull():
            global_path = ASSETS_DIR / self.bg_filename
            if global_path.exists():
                self.bg_pixmap = QPixmap(str(global_path))

        self._apply_skin_font()
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        if not self.bg_pixmap.isNull():
            painter.drawPixmap(self.rect(), self.bg_pixmap)
        else:
            painter.fillRect(self.rect(), QColor(self.fallback_color))
        painter.end()

    def _apply_skin_font(self):
        # Skip global screens like Pantalla_menu.png so the font only applies to the skin views
        if self.bg_filename == "Pantalla_menu.png":
            return
        font_family = self.theme.get_font_family()
        self.setStyleSheet(
            f'QWidget {{ font-family: "{font_family}", "Comic Neue", cursive, sans-serif; }}'
        )

class PhotoFrame(QWidget):
    """Displays a user-replaceable photo scaled and center-cropped to fill its frame."""

    def __init__(self, theme_manager: ThemeManager, relative_path: str, border_px: int = 4, parent=None):
        super().__init__(parent)
        self.theme = theme_manager
        self.relative_path = relative_path
        self.border_px = border_px
        self.pixmap = QPixmap()

        self.theme.skin_changed.connect(self.reload)
        self.reload()

    def reload(self):
        self.pixmap = self.theme.get_pixmap(self.relative_path)
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.SmoothPixmapTransform)

        # White polaroid-style border behind the image
        if self.border_px > 0:
            painter.fillRect(self.rect(), Qt.white)

        inner = self.rect().adjusted(
            self.border_px, self.border_px, -self.border_px, -self.border_px
        )

        if not self.pixmap.isNull():
            scaled = self.pixmap.scaled(
                inner.size(),
                Qt.KeepAspectRatioByExpanding,
                Qt.SmoothTransformation,
            )
            crop_x = (scaled.width() - inner.width()) // 2
            crop_y = (scaled.height() - inner.height()) // 2
            painter.drawPixmap(inner, scaled, scaled.rect().adjusted(crop_x, crop_y, -crop_x, -crop_y))
        painter.end()

class ClickableProgressBar(QProgressBar):
    """Progress bar that supports click and drag seeking while keeping QProgressBar styling."""

    seek_requested = pyqtSignal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setCursor(Qt.PointingHandCursor)

    def _emit_seek(self, x_pos: int):
        ratio = max(0.0, min(1.0, x_pos / max(1, self.width())))
        percent = int(ratio * 100)
        self.setValue(percent)
        self.seek_requested.emit(percent)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._emit_seek(event.x())
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if event.buttons() & Qt.LeftButton:
            self._emit_seek(event.x())
        super().mouseMoveEvent(event)