# =============================================================================
# open_files.py: opening a saved measurement by double-clicking its file
# =============================================================================
# Saving an image makes a small file ending in .imp next to it.
#   register()     tells Windows to show those files with the app's icon and to
#                  open them with this app. Done at every start, for your
#                  account only, so it keeps working if the app is moved.
#   send(path)     if the app is already open, hands the file to that window
#   listen(window) the open window waits for files handed over like that
# =============================================================================

import getpass
import os
import sys

from PySide6.QtCore import QTimer
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication

from . import APP_NAME
from .core.files import ENDING, LEGACY

HERE = os.path.dirname(os.path.abspath(__file__))


def command():
    """What Windows runs on a double-click. "%1" becomes the file's path."""
    if getattr(sys, "frozen", False):                     # the packaged app
        return f'"{sys.executable}" "%1"'
    python = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")      # no black window
    if not os.path.isfile(python):
        python = sys.executable
    return f'"{python}" "{os.path.join(HERE, "main.py")}" "%1"'


def register(winreg=None):
    """True if something had to be changed."""
    if winreg is None:
        if sys.platform != "win32":
            return False
        import winreg
    kind, changed = APP_NAME + ".file", False
    for place, text in ((ENDING, kind), (LEGACY, kind), (kind, APP_NAME + " measurement"),
                        (kind + r"\DefaultIcon", os.path.join(HERE, "resources", "icon.ico")),
                        (kind + r"\shell\open\command", command())):
        place = "Software\\Classes\\" + place
        try:
            before = winreg.QueryValue(winreg.HKEY_CURRENT_USER, place)
        except OSError:
            before = None
        if before != text:
            winreg.SetValue(winreg.HKEY_CURRENT_USER, place, winreg.REG_SZ, text)
            changed = True
    return changed


def refresh_icons():
    import ctypes
    ctypes.windll.shell32.SHChangeNotify(0x08000000, 0, None, None)       # "file types changed"


def _name():
    return f"{APP_NAME}-{getpass.getuser()}"


def send(path, name=None):
    """Hands a path ('' = just come to the front) to the window that is
    already open. False if there is none."""
    socket = QLocalSocket()
    socket.connectToServer(name or _name())
    if not socket.waitForConnected(500):
        return False
    if sys.platform == "win32":                           # lets the open window come to the front
        import ctypes
        ctypes.windll.user32.AllowSetForegroundWindow(-1)
    socket.write((path + "\n").encode("utf-8"))
    sent = socket.waitForBytesWritten(2000)
    socket.disconnectFromServer()
    return sent


def listen(window, name=None):
    name = name or _name()
    server = QLocalServer(window)
    server.setSocketOptions(QLocalServer.UserAccessOption)
    if not server.listen(name):                           # left behind by a crash
        QLocalServer.removeServer(name)
        server.listen(name)

    def arrived():
        socket = server.nextPendingConnection()

        def read():
            while socket.canReadLine():
                show(window, bytes(socket.readLine()).decode("utf-8").rstrip("\n"))
        socket.readyRead.connect(read)
        socket.disconnected.connect(socket.deleteLater)
        read()                                            # it may have come in already
    server.newConnection.connect(arrived)
    return server


def show(window, path):
    """Brings the window to the front and opens path."""
    if window.isMinimized():
        window.showNormal()
    window.raise_()
    window.activateWindow()
    if path:
        _open(window, path)


def _open(window, path):
    if QApplication.activeModalWidget() is not None:      # a question is open: wait for its answer
        QTimer.singleShot(400, window, lambda: _open(window, path))
    else:
        window.open_path(path)
