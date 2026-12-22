# =============================================================================
# training_dialogs.py: the buttons "Add to training" and "Export for training"
# =============================================================================
# Add to training      for whoever keeps the training data: copies the measured
#                      whales in a folder into it. Runs the same script as
#                      add_to_training.bat, in the background
# Export for training  for everyone else: makes one folder to send
#
# Both look through a whole folder, and match files by name (core/collect.py).
# Nothing in that folder is changed.
# =============================================================================

import os
import re
import sys

from PySide6.QtCore import QProcess, QProcessEnvironment, Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QDialog, QFileDialog, QHBoxLayout, QInputDialog, QLabel, QMessageBox, QPlainTextEdit, QProgressDialog, QPushButton, QVBoxLayout)

from . import preferences
from .core import collect, species

SCRIPT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "training", "add_to_training.py")


def keeps_training():
    """Is the training data on this computer?"""
    return os.path.isfile(SCRIPT) and os.path.isdir(preferences.training_folder()) and not getattr(sys, "frozen", False)


def choose(window, title):
    """Asks which folder, and where the photos are if they are not in it. Gives
    (folder, photos folder, what was found), or None."""
    start = preferences.get("collect_folder", "") or preferences.get("folder", "")
    folder = QFileDialog.getExistingDirectory(window, "Choose the folder with the measured whales (everything inside it is searched)", start)
    if not folder:
        return None
    folder = os.path.normpath(folder)
    preferences.put("collect_folder", folder)
    photos, app, morpho = collect.find_files(folder, os.path.normpath(preferences.training_folder()))
    names = set(app) | set(morpho)
    if not names:
        QMessageBox.information(window, title, "No measured whales were found in this folder.")
        return None
    photos_in, missing = "", len(names - set(photos))
    if missing:
        ask = QMessageBox(QMessageBox.Question, title, f"The photos of {missing} of the {len(names)} measured whales are not in this "
                          "folder. Are they somewhere else?", parent=window)
        where = ask.addButton("Choose the photo folder...", QMessageBox.AcceptRole)
        without = ask.addButton("Go on without them", QMessageBox.DestructiveRole)
        ask.addButton(QMessageBox.Cancel)
        ask.exec()
        if ask.clickedButton() is where:
            photos_in = QFileDialog.getExistingDirectory(window, "Choose the folder with the photos", os.path.dirname(folder))
            if not photos_in:
                return None
        elif ask.clickedButton() is not without:
            return None
    return folder, photos_in, (len(app), len(set(morpho) - set(app)))


def go_ahead(window, title, found, what, button):
    """Says what was found, and which species it will be."""
    app, morpho = found
    text = f"<p><b>{app + morpho} measured whales</b> were found: {app} measured in this app and {morpho} in MorphoMetriX.</p>"
    if morpho:
        text += (f"<p>MorphoMetriX files don't say the species. They will be added as <b>{species.now['name']}</b>, the species "
                 "chosen in this app now.</p>")
    ask = QMessageBox(QMessageBox.Question, title, text + f"<p>{what}</p>", parent=window)
    yes = ask.addButton(button, QMessageBox.AcceptRole)
    ask.addButton(QMessageBox.Cancel)
    ask.exec()
    return ask.clickedButton() is yes


def open_folder(path):
    QDesktopServices.openUrl(QUrl.fromLocalFile(path))


# ---- Export for training ---------------------------------------------------------
def export(window):
    title = "Export for training"
    chosen = choose(window, title)
    if not chosen:
        return None
    folder, photos_in, found = chosen
    if not go_ahead(window, title, found, "The photos and measurements are copied into one new folder that you can send. Whales with "
                    "points that were not checked are left out.", "Export"):
        return None
    person, ok = QInputDialog.getText(window, title, "Your name or lab (goes in the folder's name):", text=preferences.get("person", ""))
    if not ok:
        return None
    preferences.put("person", person.strip())
    to = QFileDialog.getExistingDirectory(window, "Where should the new folder go?", os.path.dirname(folder))
    if not to:
        return None
    progress = QProgressDialog("Copying...", "Cancel", 0, sum(found), window)
    progress.setWindowTitle(title)
    progress.setWindowModality(Qt.WindowModal)

    def say(done, of):
        progress.setValue(done)
        return not progress.wasCanceled()
    try:
        home, count, left = collect.export(folder, to, person, species.now["id"], photos_in, say)
    except OSError as error:
        QMessageBox.warning(window, title, f"The export stopped: {error}")
        return None
    finally:
        progress.close()
    if home is None:
        if left:
            QMessageBox.information(window, title, "No whale could be exported:\n\n" + "\n".join(f"{r['name']}: {r['reason']}" for r in left[:12]))
        return None
    text = f"{sum(count.values())} whales are ready to send:\n{home}"
    if len(count) > 1:
        text += "\n\n" + "\n".join(f"{kind.replace('_', ' ')}: {n}" for kind, n in count.items())
    if left:
        text += f"\n\n{len(left)} were left out. See left_out.csv in that folder."
    done = QMessageBox(QMessageBox.Information, title, text, parent=window)
    show = done.addButton("Open the folder", QMessageBox.AcceptRole)
    done.addButton(QMessageBox.Close)
    done.exec()
    if done.clickedButton() is show:
        open_folder(home)
    return home


# ---- Add to training --------------------------------------------------------------
class AddDialog(QDialog):
    """Shows what the script says while it works. You can keep measuring."""
    def __init__(self, window, folder, photos_in, found):
        super().__init__(window)
        self.setWindowTitle("Add to training")
        self.resize(720, 460)
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.title = QLabel("Reading the whales. You can keep measuring meanwhile.", wordWrap=True)
        self.title.setProperty("role", "heading")
        self.log = QPlainTextEdit(readOnly=True)
        self.pictures = QPushButton("Look at the check pictures", enabled=False)
        self.left = QPushButton("See what was left out", enabled=False)
        self.end = QPushButton("Stop")
        self.home = os.path.join(preferences.training_folder(), species.now["id"])
        self.pictures.clicked.connect(lambda: open_folder(os.path.join(self.home, "check_pictures")))
        self.left.clicked.connect(lambda: open_folder(os.path.join(self.home, "4_left_out", "left_out.csv")))
        self.end.clicked.connect(self.close)
        row = QHBoxLayout()
        for b in (self.pictures, self.left):
            row.addWidget(b)
        row.addStretch(1)
        row.addWidget(self.end)
        lay = QVBoxLayout(self)
        lay.addWidget(self.title)
        lay.addWidget(self.log, 1)
        lay.addLayout(row)
        self.run = QProcess(self)
        env = QProcessEnvironment.systemEnvironment()
        env.insert("PYTHONIOENCODING", "utf-8")
        self.run.setProcessEnvironment(env)
        self.run.setProcessChannelMode(QProcess.MergedChannels)
        self.run.readyReadStandardOutput.connect(self._read)
        self.run.finished.connect(self._done)
        self.run.errorOccurred.connect(lambda e: self._done(1) if e == QProcess.FailedToStart else None)
        python = os.path.join(os.path.dirname(sys.executable), "python.exe")
        self.run.start(python if os.path.isfile(python) else sys.executable, [
            "-u", SCRIPT, "--folder", folder, "--photos", photos_in, "--species", species.now["id"],
            "--training", preferences.training_folder()])

    def _read(self):
        text = bytes(self.run.readAllStandardOutput()).decode("utf-8", "replace").replace("\r\n", "\n")
        bar = self.log.verticalScrollBar()
        end = bar.value() >= bar.maximum() - 4
        self.log.insertPlainText(text) if end else self.log.appendPlainText(text.rstrip("\n"))
        if end:
            bar.setValue(bar.maximum())

    def _done(self, code, *_):
        self._read()
        self.end.setText("Close")
        text = self.log.toPlainText()
        last = re.findall(r"^Done: (.+)$", text, re.M)
        if code == 0 and last:
            n = {what: int(k) for k, what in re.findall(r"(\d+) ([a-z ]+)", last[-1])}
            said = [f"{n[k]} {k}" for k in ("added", "updated", "already there", "repeats", "kept for testing", "left out") if n.get(k) or k == "added"]
            kinds = sorted(set(re.findall(r"(?:added to|updated in) (\w+), ", text)))
            if len(kinds) == 1:
                self.home = os.path.join(preferences.training_folder(), kinds[0])
            self.title.setText("Done: " + ", ".join(said) + "." + (
                f"  Species: {', '.join(k.replace('_', ' ') for k in kinds)}." if kinds else ""))
            self.pictures.setEnabled(bool(n.get("added") or n.get("updated")))
            self.left.setEnabled(bool(n.get("left out")))
        elif "No module named 'cv2'" in text:
            self.title.setText("One library is missing. Double-click add_to_training.bat once: it installs it. Then try again.")
        else:
            self.title.setText("It stopped before it was done. Whales added so far are safe, and you can run it again.")

    def closeEvent(self, event):
        if self.run.state() != QProcess.NotRunning:
            if QMessageBox.question(self, "Add to training", "Stop adding? Whales added so far stay, and you can go on "
                                    "later.") != QMessageBox.Yes:
                return event.ignore()
            self.run.blockSignals(True)
            self.run.kill()
            self.run.waitForFinished(3000)
        event.accept()


def add(window):
    title = "Add to training"
    chosen = choose(window, title)
    if not chosen:
        return None
    folder, photos_in, found = chosen
    if not go_ahead(window, title, found, "Whales that are already in training are skipped, and so are whales with points that were not "
                    "checked. Your files are only copied.", "Add"):
        return None
    dialog = AddDialog(window, folder, photos_in, found)
    dialog.show()
    return dialog
