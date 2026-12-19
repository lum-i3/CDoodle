from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtGui import QIcon
from PyQt5.QtWidgets import QGridLayout, QLabel, QPushButton, QVBoxLayout
from core.theme_manager import ThemedView

class SkinsView(ThemedView):
    """Screen 4 (Start): displays available skins and emits a signal on selection."""

    # Custom signal emitted when the user selects a skin
    skin_selected = pyqtSignal(str)

    def __init__(self, theme_manager, parent=None):
        super().__init__(theme_manager, "Pantalla_menu.png", fallback_color="#C5CAE9", parent=parent)

        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(40, 30, 40, 30)
        main_layout.setSpacing(20)

        title = QLabel("Select Your Skin")
        title.setAlignment(Qt.AlignCenter)
        title.setStyleSheet(
            "font-size: 24px; font-weight: bold; color: #880E4F; background: transparent;"
        )
        main_layout.addWidget(title)

        # Grid ready for future skins; only 1 active skin is rendered for now
        grid = QGridLayout()
        grid.setAlignment(Qt.AlignCenter)

        skin_btn = QPushButton("Theme 1\nBedroom")
        skin_btn.setFixedSize(260, 150)
        skin_btn.setStyleSheet(
            "QPushButton { background-color: #F8BBD0; color: #880E4F; font-size: 18px;"
            " font-weight: bold; border: 3px solid #AD1457; border-radius: 16px; }"
            "QPushButton:pressed { background-color: #F48FB1; }"
        )
        skin_btn.clicked.connect(lambda: self.skin_selected.emit("bedroom"))

        grid.addWidget(skin_btn, 0, 0)
        main_layout.addLayout(grid)
        main_layout.addStretch()

        preview = self.theme.get_pixmap("preview_bedroom.png")
        if not preview.isNull():
            skin_btn.setText("")
            skin_btn.setIcon(QIcon(preview))
            skin_btn.setIconSize(skin_btn.size())
            skin_btn.setStyleSheet("QPushButton { background-color: transparent; border: none; }")