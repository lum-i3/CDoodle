from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

# Screen resolution constants (5-inch Steren ARD-510 display)
SCREEN_W = 800
SCREEN_H = 480

# View index constants to avoid magic numbers
VIEW_SKINS = 0          # Screen 4: Skins (home / start)
VIEW_PLAYER = 1         # Screen 1: Main player (star)
VIEW_LYRICS = 2         # Screen 2: Editable lyrics
VIEW_DRAW = 3           # Screen 3: Drawing canvas (compact)
VIEW_DRAW_EXPANDED = 4  # Screen 3.1: Drawing canvas (expanded)


class MainWindow(QMainWindow):
    """Fixed 800x480 main window managing all application screens."""

    def __init__(self):
        super().__init__()
        self.setWindowTitle("Cyberdeck Music Player - 800x480")
        self.setFixedSize(SCREEN_W, SCREEN_H)

        # QStackedWidget works like a deck of cards:
        # it keeps all views in memory and displays only the active one.
        self.stack = QStackedWidget()
        self.setCentralWidget(self.stack)

        # Temporary placeholder views (each will move to its own module later)
        self.skins_view = self._build_skins_placeholder()
        self.player_view = self._build_screen_placeholder(
            "Screen 1: Main Player (Spinning CD)", "#FCE4EC", VIEW_PLAYER
        )
        self.lyrics_view = self._build_screen_placeholder(
            "Screen 2: Editable Lyrics", "#F3E5F5", VIEW_LYRICS
        )
        self.draw_view = self._build_screen_placeholder(
            "Screen 3: Drawing Canvas (Compact)", "#FFF9C4", VIEW_DRAW, show_expand=True
        )
        self.draw_expanded_view = self._build_screen_placeholder(
            "Screen 3.1: Drawing Canvas (Expanded)", "#FFF59D", VIEW_DRAW_EXPANDED, show_collapse=True
        )

        # Register views in the exact order of the constants
        self.stack.addWidget(self.skins_view)          # 0
        self.stack.addWidget(self.player_view)         # 1
        self.stack.addWidget(self.lyrics_view)         # 2
        self.stack.addWidget(self.draw_view)           # 3
        self.stack.addWidget(self.draw_expanded_view)  # 4

        # Always start on Screen 4: Skins (home icon)
        self.go_to(VIEW_SKINS)

    def go_to(self, view_index: int):
        """Switch the visible screen inside QStackedWidget."""
        self.stack.setCurrentIndex(view_index)

    def _build_skins_placeholder(self) -> QWidget:
        """Screen 4 (Start): displays only the single active skin."""
        page = QWidget()
        page.setStyleSheet("background-color: #C5CAE9;")
        layout = QVBoxLayout(page)
        layout.setAlignment(Qt.AlignCenter)

        title = QLabel("Screen 4: Select Your Skin")
        title.setAlignment(Qt.AlignCenter)
        title.setStyleSheet("font-size: 22px; font-weight: bold; color: #880E4F;")

        # Only 1 active skin card (no empty placeholder boxes)
        skin_btn = QPushButton("Skin 1: Main Theme\n(Click to open Player)")
        skin_btn.setFixedSize(280, 140)
        skin_btn.setStyleSheet(
            "QPushButton { background-color: #F8BBD0; color: #880E4F; font-size: 16px;"
            " font-weight: bold; border: 3px solid #AD1457; border-radius: 14px; }"
            "QPushButton:pressed { background-color: #F48FB1; }"
        )
        # Selecting the skin navigates directly to Screen 1 (Main Player)
        skin_btn.clicked.connect(lambda: self.go_to(VIEW_PLAYER))

        layout.addWidget(title)
        layout.addSpacing(20)
        layout.addWidget(skin_btn, alignment=Qt.AlignCenter)
        return page

    def _build_screen_placeholder(
        self,
        title_text: str,
        bg_color: str,
        current_view: int,
        show_expand: bool = False,
        show_collapse: bool = False,
    ) -> QWidget:
        """Build a base screen with the bottom navigation bar."""
        page = QWidget()
        page.setStyleSheet(f"background-color: {bg_color};")
        layout = QVBoxLayout(page)

        title = QLabel(title_text)
        title.setAlignment(Qt.AlignCenter)
        title.setStyleSheet("font-size: 22px; font-weight: bold; color: #2B2B2B;")
        layout.addStretch()
        layout.addWidget(title)

        # Toggle button between Screen 3 and Screen 3.1
        if show_expand:
            expand_btn = QPushButton("Expand Canvas (Go to 3.1)")
            expand_btn.setFixedSize(220, 44)
            expand_btn.clicked.connect(lambda: self.go_to(VIEW_DRAW_EXPANDED))
            layout.addWidget(expand_btn, alignment=Qt.AlignCenter)
        elif show_collapse:
            collapse_btn = QPushButton("Back to Compact View (Go to 3)")
            collapse_btn.setFixedSize(240, 44)
            collapse_btn.clicked.connect(lambda: self.go_to(VIEW_DRAW))
            layout.addWidget(collapse_btn, alignment=Qt.AlignCenter)

        layout.addStretch()

        # Green navigation bar (text placeholders for now)
        nav_bar = QHBoxLayout()
        nav_bar.setSpacing(12)

        buttons = [
            ("Home (Skins)", VIEW_SKINS),
            ("Star (Player)", VIEW_PLAYER),
            ("Notes (Lyrics)", VIEW_LYRICS),
            ("Pencil (Draw)", VIEW_DRAW),
        ]

        for label, target_idx in buttons:
            btn = QPushButton(label)
            btn.setFixedHeight(46)
            # Highlight the active screen button
            active = target_idx == current_view
            bg = "#AED581" if active else "#DCEDC8"
            btn.setStyleSheet(
                f"QPushButton {{ background-color: {bg}; color: #33691E;"
                f" font-weight: bold; border: 2px solid #7CB342; border-radius: 10px; }}"
            )
            btn.clicked.connect(lambda _, idx=target_idx: self.go_to(idx))
            nav_bar.addWidget(btn)

        layout.addLayout(nav_bar)
        return page