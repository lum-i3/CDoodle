from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtWidgets import QGridLayout, QLabel, QPushButton, QVBoxLayout, QWidget


class SkinsView(QWidget):
    """Screen 4 (Start): displays available skins and emits a signal on selection."""

    # Custom signal emitted when the user selects a skin
    skin_selected = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setStyleSheet("background-color: #C5CAE9;")

        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(40, 30, 40, 30)
        main_layout.setSpacing(20)

        title = QLabel("Select Your Skin")
        title.setAlignment(Qt.AlignCenter)
        title.setStyleSheet("font-size: 24px; font-weight: bold; color: #880E4F;")
        main_layout.addWidget(title)

        # Grid ready for future skins; only 1 active skin is rendered for now
        grid = QGridLayout()
        grid.setAlignment(Qt.AlignCenter)

        skin_btn = QPushButton("Theme 1\nPastel Notebook")
        skin_btn.setFixedSize(260, 150)
        skin_btn.setStyleSheet(
            "QPushButton { background-color: #F8BBD0; color: #880E4F; font-size: 18px;"
            " font-weight: bold; border: 3px solid #AD1457; border-radius: 16px; }"
            "QPushButton:pressed { background-color: #F48FB1; }"
        )
        skin_btn.clicked.connect(lambda: self.skin_selected.emit("pastel_notebook"))

        grid.addWidget(skin_btn, 0, 0)
        main_layout.addLayout(grid)
        main_layout.addStretch()