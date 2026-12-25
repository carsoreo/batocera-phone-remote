"""What the card with the code takes from batocera-forest (its modules process, qt, x11 and look), for a box that does
not have it."""
import os
import signal
import sys
import threading
import time

import accent

HERE = os.path.dirname(os.path.abspath(__file__))
CREAM, DIM, LINE, PANEL = "#F3F1EA", "#B9B7AF", "#2A2D2B", "#171918"
SCREEN_KEY = "/var/lib/.Xauthority"              # from Batocera 44 on the screen is only for who has this
GREEN = accent.palette(accent.now())["area"]


class process:
    @staticmethod
    def leave(): os._exit(0)

    @staticmethod
    def time_limit(seconds):
        """the card never stays, whatever Qt is doing: a timer, and a second later the kernel"""
        timer = threading.Timer(seconds, process.leave); timer.daemon = True; timer.start()
        signal.signal(signal.SIGALRM, signal.SIG_DFL); signal.alarm(seconds + 1)
        sys.excepthook = lambda *_: process.leave()


class x11:
    @staticmethod
    def wait():
        path = "/tmp/.X11-unix/X" + os.environ.get("DISPLAY", ":0").lstrip(":").split(".")[0]
        while not os.path.exists(path): time.sleep(.5)


class qt:
    families = {}

    @staticmethod
    def screen():
        os.environ.setdefault("DISPLAY", ":0")
        if os.path.exists(SCREEN_KEY): os.environ.setdefault("XAUTHORITY", SCREEN_KEY)
        os.environ.update(QT_QPA_PLATFORM="xcb", QT_XCB_GL_INTEGRATION="none", QT_AUTO_SCREEN_SCALE_FACTOR="0")

    @staticmethod
    def font(px, bold=False):
        """the page's own"""
        from PyQt5 import QtGui
        if bold not in qt.families:
            names = QtGui.QFontDatabase.applicationFontFamilies(
                QtGui.QFontDatabase.addApplicationFont(
                    os.path.join(HERE, "page", "bold.ttf" if bold else "regular.ttf")
                )
            )
            qt.families[bold] = names[0] if names else "sans-serif"
        f = QtGui.QFont(qt.families[bold]); f.setPixelSize(px); f.setBold(bold); return f

    @staticmethod
    def window(click_through=True):
        """over all others, and never in focus: the game would lose its controller"""
        from PyQt5 import QtWidgets
        from PyQt5.QtCore import Qt
        class Window(QtWidgets.QWidget):
            def __init__(self):
                super().__init__(
                    None,
                    Qt.FramelessWindowHint
                    | Qt.WindowStaysOnTopHint
                    | Qt.BypassWindowManagerHint
                    | Qt.WindowDoesNotAcceptFocus
                    | Qt.WindowTransparentForInput,
                )
                for a in (Qt.WA_OpaquePaintEvent, Qt.WA_ShowWithoutActivating, Qt.WA_NoSystemBackground):
                    self.setAttribute(a)
                self.setFocusPolicy(Qt.NoFocus)
        return Window
