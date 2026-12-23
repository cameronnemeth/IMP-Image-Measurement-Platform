# =============================================================================
# batch.py: "Measure a whole folder"
# =============================================================================
# The model measures every photo in a folder that is not measured yet, and saves
# the same four files as Save does. Nothing measured before is changed.
#
# Which whale? See core/choose.py: one whale found is always measured; with two
# or more, the day's photogrammetry sheet decides when it is clear (calf =
# the smallest, mother = the whale closest to the calf, left/right = the
# whales' own sides). Otherwise the photo is left for you: it opens with the
# whales marked and the sheet's role above it, and you click.
#
# Everything the model measures is marked "not checked" in the list of photos
# (a ring with a red dot) until a person opens it, checks it and saves it. Only
# checked whales can be used for training.
#
# measure() works without the window, so the scripts that check the model can
# use exactly the same steps.
# =============================================================================

import json
import os
import shutil
import time
from concurrent.futures import ThreadPoolExecutor

import numpy as np
from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtGui import QImage, QImageReader, QPainter
from PySide6.QtWidgets import QMessageBox, QProgressDialog

from . import APP_NAME, __version__, drawing, preferences
from .core import files, flight, model, quality, species
from .core.choose import choose, wants_calf  # noqa: F401  (choose is used by the report scripts too)
from .core import measurements as ms



# ---- Which whale -------------------------------------------------------------------
# ---- Measuring one photo -----------------------------------------------------------
def colors(image):
    """A QImage as numbers: height x width x (red, green, blue)."""
    g = image.convertToFormat(QImage.Format_RGB888)
    flat = np.frombuffer(g.constBits(), np.uint8, g.bytesPerLine() * g.height())
    return flat.reshape(g.height(), g.bytesPerLine())[:, :g.width() * 3].reshape(g.height(), g.width(), 3).copy()


def read_image(path):
    reader = QImageReader(path)
    reader.setAllocationLimit(2048)
    image = reader.read()
    if image.isNull():
        raise OSError(f"{os.path.basename(path)} can't be opened ({reader.errorString()})")
    return image


def measure(path, about, click=None, base=None, style=None):
    """Measures one photo and saves its four files. click: where the whale is,
    if already known (then no choice is needed). base: where to save, without
    the ending (usually beside the photo). Gives a dictionary: status
    "measured", "ask" (which whale is not clear) or "none", why, and the model's
    points (seen) and the measurement (m) when measured."""
    image = read_image(path)
    photo = colors(image)
    camera = flight.find(path)
    role = (camera or {}).get("role", "")
    which_text = (camera or {}).get("which", "")
    found = model.whales(photo, about, calf=wants_calf(role, which_text)) if click is None else []
    if click is None:
        which, why = choose(found, role, which_text)
        if which is None:
            return {"status": "ask" if found else "none", "why": why, "found": found, "role": role}
        click = np.mean(found[which], 0)
    else:
        which, why = None, "where it was clicked"
    seen = model.look(photo, click, about)
    if seen is None:
        return {"status": "none", "why": "no whale was found there", "found": found, "role": role}
    group = species.group_for(os.path.basename(path)) or species.group_for(role) or species.group_ids()[0]
    m = model.measurement(seen, "TL", 20, group, about, line=preferences.get("line", "smooth"))
    details = preferences.details()
    if camera:
        details.update(focal=camera["focal"], pixel=camera["pixel"])
    base = base or files.stem(path)
    save(path, image, base, [m], details, camera["source"] if camera else "assumed (not looked up)", style)
    return {"status": "measured", "why": why, "found": found, "which": which, "role": role, "seen": seen, "m": m}


def save(path, image, base, items, details, settings_from, style=None):
    """Writes the .csv, the picture and the points file, as Save does."""
    paths = files.output_paths(base)
    scores = {name: None for name in quality.names()}
    who = preferences.get("name", "")
    by = f"{who} (measured by the model, not checked yet)" if who else "the model, not checked yet"
    files.write_text(paths["csv"], files.csv_text(path, dict(details, processed_by=by), ms.results(items), quality.rows(scores)))
    files.write_text(paths["points"], json.dumps({
        "app": APP_NAME, "version": __version__, "saved": time.strftime("%Y-%m-%d %H:%M:%S"),
        "image": os.path.basename(path), "image_size": [image.width(), image.height()],
        "details": details, "camera_settings_from": settings_from, "quality": scores,
        "species": {"id": species.now["id"], "name": species.now["name"]},
        "measured_by": "model, not checked", "measurements": [ms.full(m) for m in items]}, indent=1))
    picture = image.convertToFormat(QImage.Format_RGB32)
    p = QPainter(picture)
    p.setRenderHint(QPainter.Antialiasing)
    k = (picture.width() * picture.height()) ** 0.5 / 1500
    drawing.draw(p, items, style or preferences.style(), lambda q: np.asarray(q, float), k=max(0.5, k), fine=True)
    p.end()
    if not picture.save(paths["picture"] + ".tmp", "PNG", 80):
        raise OSError("The picture could not be written. Is the drive full or read-only?")
    os.replace(paths["picture"] + ".tmp", paths["picture"])


def to_measure(folder):
    """The photos in a folder that have no measurements at all yet."""
    return [p for p in files.list_images(folder) if not files.status(p) and not files.existing(files.stem(p))]


def copy_photo(path, to):
    """A copy of the photo in another folder: where its files are saved then."""
    os.makedirs(to, exist_ok=True)
    there = os.path.join(to, os.path.basename(path))
    if not os.path.isfile(there):
        shutil.copy2(path, there)
    return there


# ---- In the window --------------------------------------------------------------------
class _Worker(QObject):
    one = Signal(int, str, object)                         # how many done, photo, result
    over = Signal()


def run(window, folder):
    """Measures the folder, with a bar that can be stopped. The window opens
    the folder again afterwards. Gives the results."""
    photos = to_measure(folder)
    if not photos:
        QMessageBox.information(window, "Measure a whole folder", "Every photo in this folder is measured already.")
        return None
    if model.why_not(preferences.model_folders()):
        QMessageBox.information(window, "Measure a whole folder", "This needs a trained model. See the README.")
        return None
    ask = QMessageBox(QMessageBox.Question, "Measure a whole folder",
                      f"<p>The model will measure the <b>{len(photos)} photos</b> in this folder that are not measured yet, "
                      f"as {species.now['name']}, and save the four files beside each one.</p>"
                      "<p>Where it isn't clear which whale to measure, it leaves the photo for you. Everything it measures is "
                      "marked as not checked until you open it, check it and save it.</p>", parent=window)
    yes = ask.addButton("Measure", QMessageBox.AcceptRole)
    ask.addButton(QMessageBox.Cancel)
    ask.exec()
    if ask.clickedButton() is not yes:
        return None
    bar = QProgressDialog("Loading the model...", "Stop", 0, len(photos), window)
    bar.setWindowTitle("Measure a whole folder")
    bar.setWindowModality(Qt.WindowModal)
    bar.setMinimumDuration(0)
    bar.setValue(0)
    results, worker, stop, style = {}, _Worker(), [False], preferences.style()
    folders = preferences.model_folders()

    def work():
        about = model.load(folders)
        for i, path in enumerate(photos):
            if stop[0]:
                break
            try:
                result = measure(path, about, style=style)
            except Exception as error:                     # one bad photo never stops the rest
                result = {"status": "error", "why": str(error)}
            worker.one.emit(i + 1, path, result)
        worker.over.emit()

    def one(done, path, result):
        results[path] = result
        bar.setValue(done)
        bar.setLabelText(f"Measured {done} of {len(photos)}:  {os.path.basename(path)}")
    worker.one.connect(one)
    finished = []
    worker.over.connect(lambda: finished.append(True))
    pool = ThreadPoolExecutor(1)
    pool.submit(work)
    from PySide6.QtWidgets import QApplication
    while not finished:
        QApplication.processEvents()
        if bar.wasCanceled():
            stop[0] = True
        time.sleep(0.02)
    pool.shutdown()
    bar.close()
    summary(window, results, len(photos))
    return results


def summary(window, results, total):
    count = lambda s: sum(r["status"] == s for r in results.values())
    text = f"<p><b>{count('measured')} of {total}</b> photos were measured. They are marked as not checked.</p>"
    left = [(os.path.basename(p), r["why"]) for p, r in results.items() if r["status"] != "measured"]
    if left:
        text += (f"<p><b>{len(left)}</b> are left for you (tick <b>Only what is left to do</b> to see them). Open one and "
                 "click the whale to measure:</p><p>" + "<br>".join(f"{n}: {why}" for n, why in left[:15]) +
                 (f"<br>... and {len(left) - 15} more" if len(left) > 15 else "") + "</p>")
    if len(results) < total:
        text += f"<p>Stopped: {total - len(results)} were not started.</p>"
    QMessageBox.information(window, "Measure a whole folder", text)
