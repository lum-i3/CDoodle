from PyQt5.QtWidgets import QMainWindow, QStackedWidget
from core.state_manager import StateManager
from ui.skins_view import SkinsView
from ui.player_view import PlayerView
from ui.lyrics_view import LyricsView
from ui.draw_view import DrawingModel, DrawView, DrawExpandedView
from data.db_manager import DatabaseManager
from core.theme_manager import ThemeManager
from ui.welcome_view import WelcomeView

SCREEN_W = 800
SCREEN_H = 480

# View index constants to avoid magic numbers
VIEW_SKINS = 0          # Screen 4: Skins (home / start)
VIEW_PLAYER = 1         # Screen 1: Main player (star)
VIEW_LYRICS = 2         # Screen 2: Editable lyrics
VIEW_DRAW = 3           # Screen 3: Drawing canvas (compact)
VIEW_DRAW_EXPANDED = 4  # Screen 3.1: Drawing canvas (expanded)
VIEW_WELCOME = 5        # Startup screen (shown only once on launch)


class MainWindow(QMainWindow):
    """Fixed 800x480 main window managing all application screens."""

    def __init__(self):
        super().__init__()
        self.setWindowTitle("CDoodle")
        self.setFixedSize(SCREEN_W, SCREEN_H)

        # QStackedWidget works like a deck of cards:
        # it keeps all views in memory and displays only the active one.
        self.stack = QStackedWidget()
        self.setCentralWidget(self.stack)

        # Shared state models
        self.db_manager = DatabaseManager()
        self.state_manager = StateManager(self.db_manager)
        self.theme_manager = ThemeManager("bedroom")
        self.drawing_model = DrawingModel(self.state_manager)

        # All 5 modular views
        self.skins_view = SkinsView(self.theme_manager)
        self.skins_view.skin_selected.connect(self._on_skin_selected)

        self.player_view = PlayerView(self.state_manager, self.theme_manager)
        self.player_view.navigate_requested.connect(self.go_to)

        self.lyrics_view = LyricsView(self.state_manager, self.theme_manager)
        self.lyrics_view.navigate_requested.connect(self.go_to)

        self.draw_view = DrawView(self.state_manager, self.drawing_model, self.theme_manager)
        self.draw_view.navigate_requested.connect(self.go_to)

        self.draw_expanded_view = DrawExpandedView(
            self.state_manager, self.drawing_model, self.theme_manager
        )
        self.draw_expanded_view.navigate_requested.connect(self.go_to)

        self.welcome_view = WelcomeView()
        self.welcome_view.start_requested.connect(lambda: self.go_to(VIEW_SKINS))

        # Register views in the exact order of the constants
        self.stack.addWidget(self.skins_view)          # 0
        self.stack.addWidget(self.player_view)         # 1
        self.stack.addWidget(self.lyrics_view)         # 2
        self.stack.addWidget(self.draw_view)           # 3
        self.stack.addWidget(self.draw_expanded_view)  # 4
        self.stack.addWidget(self.welcome_view)        # 5

        # Show Welcome screen once on startup
        self.go_to(VIEW_WELCOME)

    def go_to(self, view_index: int):
        """Switch the visible screen inside QStackedWidget."""
        self.stack.setCurrentIndex(view_index)
    
    def closeEvent(self, event):
        self.state_manager.audio.stop()
        super().closeEvent(event)

    def _on_skin_selected(self, skin_name: str):
        self.theme_manager.set_skin(skin_name)
        self.go_to(VIEW_PLAYER)