from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtGui import QIcon
from PyQt5.QtWidgets import QGridLayout, QLabel, QPushButton, QVBoxLayout
from core.theme_manager import ThemedView

from PyQt5.QtCore import QSize, pyqtSignal
from PyQt5.QtGui import QIcon
from PyQt5.QtWidgets import QPushButton
from core.theme_manager import ThemedView


class SkinsView(ThemedView):
    """Screen 4: Active skin selector using Penpot menu assets."""

    skin_selected = pyqtSignal(str)

    def __init__(self, theme_manager, parent=None):
        super().__init__(theme_manager, "Pantalla_menu.png", fallback_color="#FFF0F5", parent=parent)

        # Single active skin card (no grey placeholder rectangles)
        self.skin_btn = QPushButton(self)
        self.skin_btn.setGeometry(205, 132, 320, 196)
        self.skin_btn.clicked.connect(lambda: self.skin_selected.emit("bedroom"))

        preview = self.theme.get_pixmap("preview_bedroom.png")
        if not preview.isNull():
            self.skin_btn.setText("")
            self.skin_btn.setIcon(QIcon(preview))
            self.skin_btn.setIconSize(QSize(320, 196))
            self.skin_btn.setStyleSheet(
                "QPushButton { background-color: transparent; border: none; }"
                "QPushButton:pressed { background-color: rgba(255, 255, 255, 50); border-radius: 12px; }"
            )
        else:
            self.skin_btn.setText("Bedroom Skin")
            self.skin_btn.setStyleSheet(
                "QPushButton { background-color: #F8BBD0; color: #880E4F; font-size: 18px;"
                " font-weight: bold; border-radius: 16px; border: 3px solid #AD1457; }"
            )