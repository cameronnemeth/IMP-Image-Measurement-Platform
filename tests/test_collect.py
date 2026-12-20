# Export for training, and Add to training: from the buttons to the training folder.
import json
import os
import shutil

import pytest
from PySide6.QtCore import QProcess
from PySide6.QtGui import QColor, QImage
from PySide6.QtTest import QTest

from test_window import click, double, win  # noqa: F401
from whale_morphology import preferences, training_dialogs
from whale_morphology.core import collect


def measured(win, accept=True):
    win.choose_tool("body")
    for at in ((300, 470), (500, 470), (900, 470)):
        click(win, at)
    double(win, (1300, 470))
    win._ask_guesses = lambda n, total: "checked" if accept else "guesses"
    assert win.save()


def test_export(win, tmp_path):
    measured(win)
    win.step(1)
    measured(win, accept=False)
    photos = tmp_path / "photos"
    # Photos and results in different folders, and a sheet with places in it
    (tmp_path / "day" / "results").mkdir(parents=True)
    (tmp_path / "elsewhere").mkdir()
    for f in os.listdir(photos):
        if os.path.isfile(photos / f):
            shutil.copy(photos / f, tmp_path / ("elsewhere" if f in ("whale_1.png", "whale_2_Calf.png") else "day/results") / f)
    (tmp_path / "day" / "20260101_photogrammetry_sheet.csv").write_text("filename,role,latitude\nwhale_1,mother,20.7\n")
    home, count, left = collect.export(str(tmp_path / "day"), str(tmp_path), "Cam / Maui", "humpback")
    assert home is None and len(left) == 2 and "photo" in left[0]["reason"]
    home, count, left = collect.export(str(tmp_path / "day"), str(tmp_path), "Cam / Maui", "humpback", str(tmp_path / "elsewhere"))
    assert os.path.basename(home).startswith("training_Cam_Maui_") and count == {"humpback": 1}
    assert left == [{"name": "whale_2_Calf", "reason": left[0]["reason"]}] and "not checked" in left[0]["reason"]
    assert {"whale_1.png", "whale_1.whale_morphology", "whale_1.m.csv", "whale_1.m-measurements.png"} == set(
        os.listdir(os.path.join(home, "humpback")))
    with open(os.path.join(home, "photogrammetry_sheet.csv"), encoding="utf-8-sig") as f:
        assert "mother" in (text := f.read()) and "20.7" not in text
    assert collect.export(str(tmp_path / "day"), str(tmp_path), "Cam / Maui", "humpback", str(tmp_path / "elsewhere"))[0] == home + "_2"
    assert collect.export(str(tmp_path / "day"), str(tmp_path), "stop", "humpback", "", lambda done, of: False)[0] is None
    assert not [f for f in os.listdir(tmp_path) if f.startswith("training_stop")]


def test_the_buttons(win, tmp_path, monkeypatch):
    pytest.importorskip("cv2")
    training = tmp_path / "training_data"
    assert win.training.text() == "Export for training..."
    training.mkdir()
    preferences.put("training_folder", str(training))
    assert training_dialogs.keeps_training()
    measured(win)
    monkeypatch.setattr(training_dialogs, "go_ahead", lambda *a: True)
    folders = [str(tmp_path / "photos"), str(tmp_path)]
    monkeypatch.setattr(training_dialogs.QFileDialog, "getExistingDirectory", lambda *a, **k: folders.pop(0))
    monkeypatch.setattr(training_dialogs.QInputDialog, "getText", lambda *a, **k: ("Lab B", True))
    monkeypatch.setattr(training_dialogs.QMessageBox, "exec", lambda self: 0)
    home = win.export_for_training()
    assert os.path.isfile(os.path.join(home, "humpback", "whale_1.whale_morphology"))

    def add(folder):
        folders.append(folder)
        d = win.add_to_training()
        for _ in range(1500):
            if d.run.state() == QProcess.NotRunning and d.end.text() == "Close":
                break
            QTest.qWait(20)
        return d
    d = add(home)
    assert "1 added" in d.title.text() and "humpback" in d.title.text() and d.pictures.isEnabled(), d.log.toPlainText()
    there = training / "humpback" / "2_train"
    with open(there / "whale_1.json") as f:
        first = json.load(f)
    assert len(first["side_a"]) == 19 and os.path.isfile(there / "whale_1.png")
    d.close()
    d = add(home)
    assert "0 added, 1 already there" in d.title.text()
    # Corrected in the app and added again: the points are updated
    mine = add(str(tmp_path / "photos"))
    assert "1 already there" in mine.title.text()
    with open(os.path.join(home, "humpback", "whale_1.whale_morphology"), encoding="utf-8") as f:
        data = json.load(f)
    data["measurements"][0]["results"]["side_a"][8][1] -= 12
    with open(os.path.join(home, "humpback", "whale_1.whale_morphology"), "w", encoding="utf-8") as f:
        json.dump(data, f)
    d = add(home)
    assert "1 updated" in d.title.text(), d.log.toPlainText()
    with open(there / "whale_1.json") as f:
        assert abs(json.load(f)["side_a"][8][1] - first["side_a"][8][1] + 12) < 0.1
    # Another lab's photo with the same name is kept beside it
    other = tmp_path / "other"
    shutil.copytree(os.path.join(home, "humpback"), other)
    image = QImage(str(other / "whale_1.png"))
    flat = QImage(image.size(), QImage.Format_RGB32)
    flat.fill(QColor(20, 60, 90))
    flat.save(str(other / "whale_1.png"))
    d = add(str(other))
    assert "1 added" in d.title.text() and os.path.isfile(there / "whale_1_2.json"), d.log.toPlainText()
    assert "1 already there" in add(str(other)).title.text()
