#!/usr/bin/env python3
"""The code for a new phone, on the TV over whatever is on: code_card.py <seconds>, on its input the code and what to
write above it. It goes by itself, or as soon as the code is used or replaced. The windows and the look are those of the
games menu's other cards (/userdata/system/forest), or without those the few things in plain.py."""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path += [os.path.dirname(HERE), HERE]
try:
    from forest import process, qt, x11
    from forest.look import CREAM, DIM, GREEN, LINE, PANEL
except ImportError: from plain import CREAM, DIM, GREEN, LINE, PANEL, process, qt, x11

CODE_FILE = "/var/run/batocera-phone.code"
WIDE, HIGH, ROUND = 620, 250, 18                # px at 1080p


def picture(QtCore, QtGui, code, unit, title="Phone remote"):
    """the card, and its shape"""
    Qt = QtCore.Qt
    wide, high = round(WIDE * unit), round(HIGH * unit)
    box, r = QtCore.QRectF(0, 0, wide, high), ROUND * unit
    shape = QtGui.QBitmap(wide, high)
    shape.fill(Qt.color0)
    p = QtGui.QPainter(shape)
    p.setBrush(Qt.color1)
    p.setPen(Qt.NoPen)
    p.drawRoundedRect(box, r, r)
    p.end()
    card = QtGui.QPixmap(wide, high); card.fill(QtGui.QColor(LINE)); p = QtGui.QPainter(card)
    p.setRenderHints(QtGui.QPainter.Antialiasing | QtGui.QPainter.TextAntialiasing)
    p.setPen(Qt.NoPen)
    e = max(1.5 * unit, 1)
    p.setBrush(QtGui.QColor(PANEL)); p.drawRoundedRect(box.adjusted(e, e, -e, -e), r - e, r - e)
    p.setBrush(QtGui.QColor(GREEN))
    p.drawRoundedRect(QtCore.QRectF(wide / 2 - 28 * unit, 34 * unit, 56 * unit, 5 * unit), 2.5 * unit, 2.5 * unit)
    p.setPen(QtGui.QColor(DIM))
    p.setFont(qt.font(round(28 * unit)))
    p.drawText(QtCore.QRectF(0, 56 * unit, wide, 44 * unit), Qt.AlignCenter, title)
    big = qt.font(round(92 * unit), bold=True); big.setLetterSpacing(QtGui.QFont.AbsoluteSpacing, 8 * unit)
    p.setPen(QtGui.QColor(CREAM))
    p.setFont(big)
    p.drawText(
        QtCore.QRectF(4 * unit, 104 * unit, wide, 116 * unit),
        Qt.AlignCenter,
        code[: len(code) // 2] + " " + code[len(code) // 2 :],
    )
    p.end(); return card, shape


def place(code):
    """which place on the TV the card has, from the top; None when it has to go: its code was typed or has ended, or a
    newer card needs the place"""
    try:
        with open(CODE_FILE, encoding="utf-8") as f: codes = [c for c in json.load(f).values() if "card" in c]
        mine = next(c for c in codes if c["code"] == code)
        return None if any(c["card"] == mine["card"] and c["until"] > mine["until"] for c in codes) else mine["card"]
    except (OSError, ValueError, KeyError, TypeError, AttributeError, StopIteration): return None


def main(seconds):
    code, title = (sys.stdin.buffer.readline().decode("utf-8", "replace").strip() for _ in range(2))
    process.time_limit(seconds)
    qt.screen(); x11.wait()
    from PyQt5 import QtCore, QtGui, QtWidgets
    app = QtWidgets.QApplication(sys.argv[:1]); screen = app.primaryScreen().geometry(); unit = screen.height() / 1080
    card, shape = picture(QtCore, QtGui, code, unit, title)

    class Window(qt.window(click_through=True)):
        def paintEvent(self, _): QtGui.QPainter(self).drawPixmap(0, 0, card)
    window = Window(); window.setMask(shape)
    window.setGeometry(
        screen.x() + (screen.width() - card.width()) // 2,
        screen.y() + round((120 + (place(code) or 0) * (HIGH + 16)) * unit),
        card.width(),
        card.height(),
    )
    window.show()
    window.raise_()

    def up():
        try: print("up", flush=True)            # the phone waits for this line before it asks for the code
        except OSError: sys.stdout = None
    QtCore.QTimer.singleShot(100, up)
    clock = QtCore.QTimer()
    clock.timeout.connect(lambda: window.raise_() if place(code) is not None else process.leave())
    clock.start(500)
    app.exec_()


if __name__ == "__main__": main(int(sys.argv[1]))
