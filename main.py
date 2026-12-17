import sys
from PyQt5.QtWidgets import QApplication
from ui.main_window import MainWindow
from ui.skins_view import SkinsView
from ui.player_view import PlayerView


def main():
    # 1. QApplication handles system events (clicks, touch, keyboard)
    app = QApplication(sys.argv)

    # 2. Instantiate and display our fixed 800x480 main window
    window = MainWindow()
    window.show()

    # 3. app.exec_() starts the event loop until the window is closed
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()