from pathlib import Path
from PyQt5.QtCore import QSize, Qt, QTimer, pyqtSignal
from PyQt5.QtGui import QColor, QIcon, QPainter, QPixmap
from PyQt5.QtWidgets import QLabel, QPushButton, QWidget

WELCOME_BG_CANDIDATES = [
    Path("assets") / "Pantalla_bienvenida.png",
    Path("assets") / "Pantalla bienvenida.png",
    Path("assets") / "skins" / "bedroom" / "backgrounds" / "Pantalla_bienvenida.png",
]

WELCOME_OVERLAY_CANDIDATES = [
    Path("assets") / "Pantalla_bienvenida_overlay.png",
    Path("assets") / "skins" / "bedroom" / "overlays" / "Pantalla_bienvenida_overlay.png",
]

LOGO_CD_CANDIDATES = [
    Path("assets") / "discologo.png",
    Path("assets") / "skins" / "bedroom" / "discologo.png",
]

START_BTN_CANDIDATES = [
    Path("assets") / "entrar.png",
    Path("assets") / "skins" / "bedroom" / "buttons" / "entrar.png",
]


def _load_first_existing(candidates: list) -> QPixmap:
    for path in candidates:
        if path.exists():
            pix = QPixmap(str(path))
            if not pix.isNull():
                return pix
    return QPixmap()


class SpinningLogoCD(QWidget):
    """Lightweight spinning mini CD rendered behind the CDoodle title overlay."""

    def __init__(self, size: int = 112, parent=None):
        super().__init__(parent)
        self.setFixedSize(size, size)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.angle = 0.0

        raw_pix = _load_first_existing(LOGO_CD_CANDIDATES)
        self.cd_pixmap = (
            raw_pix.scaled(size, size, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            if not raw_pix.isNull()
            else QPixmap()
        )

        self.timer = QTimer(self)
        self.timer.timeout.connect(self._rotate_step)
        self.timer.start(40)

    def _rotate_step(self):
        self.angle = (self.angle + 1.5) % 360
        self.update()

    def stop(self):
        self.timer.stop()

    def paintEvent(self, event):
        if self.cd_pixmap.isNull():
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setRenderHint(QPainter.SmoothPixmapTransform)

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


class WelcomeView(QWidget):
    """One-time startup welcome screen shown only when launching CDoodle."""

    start_requested = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.bg_pixmap = _load_first_existing(WELCOME_BG_CANDIDATES)

        # 1. Spinning mini CD behind the "CDoodle" overlay
        self.logo_cd = SpinningLogoCD(size=112, parent=self)
        self.logo_cd.move(252, 42)

        # 2. "CDoodle" text overlay rendered on top of the mini CD
        self.title_overlay = QLabel(self)
        self.title_overlay.setGeometry(0, 0, 800, 480)
        self.title_overlay.setStyleSheet("background-color: transparent;")
        self.title_overlay.setAttribute(Qt.WA_TransparentForMouseEvents)
        overlay_pix = _load_first_existing(WELCOME_OVERLAY_CANDIDATES)
        if not overlay_pix.isNull():
            self.title_overlay.setPixmap(overlay_pix)
            self.title_overlay.setScaledContents(True)

        # 3. Start button using entrar.png asset
        self.start_btn = QPushButton(self)
        self.start_btn.setGeometry(374, 134, 176, 68)
        self.start_btn.setCursor(Qt.PointingHandCursor)
        self.start_btn.clicked.connect(self._on_start)

        btn_pix = _load_first_existing(START_BTN_CANDIDATES)
        if not btn_pix.isNull():
            scaled_btn = btn_pix.scaled(176, 68, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            self.start_btn.setIcon(QIcon(scaled_btn))
            self.start_btn.setIconSize(QSize(176, 68))

        self.start_btn.setStyleSheet(
            "QPushButton { background-color: transparent; border: none; }"
            "QPushButton:pressed { padding-top: 2px; }"
        )

    def _on_start(self):
        self.logo_cd.stop()
        self.start_requested.emit()

    def paintEvent(self, event):
        painter = QPainter(self)
        if not self.bg_pixmap.isNull():
            painter.drawPixmap(self.rect(), self.bg_pixmap)
        else:
            painter.fillRect(self.rect(), QColor("#E0F7FA"))
        painter.end()