# =============================================================================
# updates.py: "Check for updates" (the version button in the top bar)
# =============================================================================
# Asks GitHub for IMP's newest published release and compares its version
# with this one (the same as BEAT). Then one popup:
#   - up to date;
#   - a newer version: "Open download page" opens that release's page in your
#     web browser;
#   - GitHub could not be reached (e.g. no internet in the field), or it can't
#     see IMP's releases (the repository is private, or nothing is released yet).
# IMP only goes online when the button is clicked, sends nothing about you or
# your data, and never downloads or installs anything itself.
# =============================================================================

import json
import re

from PySide6.QtCore import QObject, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest
from PySide6.QtWidgets import QMessageBox

from . import APP_NAME, __version__

REPO = "cameronnemeth/IMP-Image-Measurement-Platform"
LATEST_URL = f"https://api.github.com/repos/{REPO}/releases/latest"    # answers in JSON
RELEASES_PAGE = f"https://github.com/{REPO}/releases"                  # for people
TIMEOUT_MS = 10000           # give up after 10 s without an answer


def version_numbers(text):
    """'v0.15.0' or '0.15.0' -> (0, 15, 0), so 0.10.0 counts as newer than
    0.9.0. None if it does not look like a version."""
    m = re.fullmatch(r"v?(\d+)\.(\d+)(?:\.(\d+))?", str(text).strip())
    return tuple(int(n or 0) for n in m.groups()) if m else None


def read_release(answer):
    """GitHub's answer (JSON) -> (tag, e.g. 'v0.15.0'; the release's page).
    Raises ValueError if it is not a release."""
    release = json.loads(bytes(answer).decode("utf-8"))
    tag = release.get("tag_name") if isinstance(release, dict) else None
    if version_numbers(tag) is None:
        raise ValueError("no version in the answer")
    return tag, release.get("html_url") or RELEASES_PAGE


class UpdateChecker(QObject):
    """Does one check at a time, in the background (the window never freezes)."""
    finished = Signal()                     # the answer is in (or it failed)

    def __init__(self, window):
        super().__init__(window)
        self.window = window
        self.net = QNetworkAccessManager(self)
        self.reply = None

    def check(self):
        if self.reply is not None:          # already checking
            return
        request = QNetworkRequest(QUrl(LATEST_URL))
        request.setRawHeader(b"User-Agent", APP_NAME.encode())     # GitHub requires a name
        request.setRawHeader(b"Accept", b"application/vnd.github+json")
        request.setTransferTimeout(TIMEOUT_MS)
        self.reply = self.net.get(request)
        self.reply.finished.connect(self._answered)

    def _answered(self):
        reply, self.reply = self.reply, None
        status = reply.attribute(QNetworkRequest.Attribute.HttpStatusCodeAttribute)
        ok = reply.error() == QNetworkReply.NetworkError.NoError
        answer = reply.readAll().data()
        reply.deleteLater()
        self.finished.emit()
        if status == 404:
            # GitHub answers 404 for a private repository, or one with no release yet
            self._popup("No release to compare with",
                        f"{APP_NAME} could not see any published release on GitHub: the repository is "
                        f"private, or no release has been published yet.\n\nYou have version {__version__}. "
                        "If you have access, the releases page opens in your web browser.",
                        "Open releases page", RELEASES_PAGE)
            return
        try:
            if not ok:
                raise ValueError("no answer")
            tag, page = read_release(answer)
        except ValueError:                  # (also: an answer that is not JSON)
            self._popup("Could not check for updates",
                        f"{APP_NAME} could not reach GitHub. Check your internet connection and try "
                        f"again.\n\nYou have version {__version__}. {APP_NAME} works normally offline.",
                        "Open releases page", RELEASES_PAGE)
            return
        if version_numbers(tag) <= version_numbers(__version__):
            self._popup(f"{APP_NAME} is up to date", f"You have the newest version ({__version__}).")
            return
        self._popup("A new version is available",
                    f"{APP_NAME} {tag.lstrip('v')} is available. You have version {__version__}.\n\n"
                    "The release page opens in your web browser. Save your work and close "
                    f"{APP_NAME} before updating. Your measurements and preferences are not touched "
                    "by an update.", "Open download page", page)

    def _popup(self, title, text, button=None, url=None):
        box = QMessageBox(QMessageBox.Information, title, text, parent=self.window)
        go = box.addButton(button, QMessageBox.AcceptRole) if button else None
        box.addButton(QMessageBox.Close)
        box.exec()
        if go is not None and box.clickedButton() is go:
            QDesktopServices.openUrl(QUrl(url))
