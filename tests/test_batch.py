# Measure a whole folder: which whale it takes, and what it saves.
import numpy as np

from imp_app import batch
from imp_app.core import species

species.use(species.HUMPBACK)


def whale(x, y, length):
    return np.array([[x, y], [x + length, y]], float)


def test_choosing_the_whale():
    mother, calf, escort = whale(0, 0, 1000), whale(100, 300, 450), whale(3000, 0, 1050)
    assert batch.choose([], "calf")[0] is None
    assert batch.choose([mother], "adult")[0] == 0
    assert batch.choose([mother], "calf")[0] == 0                            # the only whale found
    assert batch.choose([mother, calf], "calf")[0] == 1
    assert batch.choose([mother, calf, escort], "Calf")[0] == 1
    assert batch.choose([escort, calf, mother], "mother")[0] == 2             # the large whale nearest the calf
    assert batch.choose([mother, escort], "mother")[0] is None               # no calf: can't tell
    assert batch.choose([mother, escort], "calf")[0] is None
    assert batch.choose([mother, calf, escort], "escort")[0] is None
    assert batch.choose([mother, calf], "")[0] is None


def test_choosing_by_the_sheet():
    # Two adults facing left (rostrum first): their own right is the top of the screen
    upper, lower = whale(0, 100, 1000), whale(100, 900, 1000)
    assert batch.choose([lower, upper], "adult", "right")[0] == 1
    assert batch.choose([lower, upper], "adult", "left")[0] == 0
    assert batch.choose([lower, upper], "adult", "bottom")[0] == 0
    # Two adults heading up the screen: their own left is the left of the screen
    up = lambda x, y: np.array([[x, y], [x, y + 1000]], float)
    assert batch.choose([up(1400, 0), up(500, 100)], "adult", "left (dark pecs)")[0] == 1
    assert batch.choose([up(1400, 0), up(500, 100)], "adult", "Right (White pecs)")[0] == 0
    # Facing opposite ways: left and right can't be told
    assert batch.choose([upper, whale(1000, 900, -1000)], "adult", "right")[0] is None
    assert batch.choose([lower, upper], "adult", "white pecs")[0] is None
    # A calf at 80% of its mother's length (late in the season) is still the smallest
    mother, calf = whale(0, 0, 1000), whale(100, 300, 800)
    assert batch.choose([mother, calf], "calf")[0] == 1
    assert batch.choose([mother, calf], "mother")[0] == 0
    assert batch.choose([mother, calf], "adult", "mom")[0] == 0
    # The mother is the whale closest to the calf, even beside an escort of the same size
    assert batch.choose([whale(3000, 0, 1000), mother, whale(100, 300, 450)], "mother")[0] == 1


def test_measuring_a_folder_in_the_window(tmp_path, monkeypatch):
    import json
    import os

    import pytest
    from PySide6.QtWidgets import QMessageBox

    import test_window
    from imp_app import main_window
    from imp_app.core import files, model
    from imp_app.core import measurements as ms
    win = next(test_window.win.__wrapped__(tmp_path, monkeypatch))
    photos = sorted(files.list_images(str(tmp_path / "photos")))
    monkeypatch.setattr(model, "why_not", lambda folders: "")
    monkeypatch.setattr(model, "load", lambda folders: {"name": "humpback_9", "species": "humpback"})
    shown = []
    monkeypatch.setattr(QMessageBox, "exec", lambda self: shown.append(self.text()) or 0)
    monkeypatch.setattr(QMessageBox, "clickedButton", lambda self: self.buttons()[0])
    monkeypatch.setattr(QMessageBox, "information", lambda *a: shown.append(a[2]))

    def pretend(path, about, **k):                       # the model's points, as the model would give them
        if path.endswith("Calf.png"):
            return {"status": "ask", "why": "the sheet says calf, but only one whale was found, probably the mother"}
        m = ms.new_length("TL", [[300, 470], [700, 470], [1300, 470]])
        ms.add_widths(m, win.shape, 20, "adult")
        m["widths"]["state"] = [["model"] * 19, ["model"] * 19]
        batch.save(path, batch.read_image(path), files.stem(path), [m], {"id": "0000", "focal": 24, "pixel": 0.005,
                   "altitude": 0, "notes": ""}, "test")
        return {"status": "measured", "why": "the only whale"}
    monkeypatch.setattr(batch, "measure", pretend)
    results = win.measure_folder(str(tmp_path / "photos"))
    assert [r["status"] for r in results.values()] == ["measured", "ask"]
    assert "1 of 2" in shown[-1] and "probably the mother" in shown[-1]
    assert files.status(photos[0]) == "unchecked" and win.only.isChecked() and "1 not checked" in win.progress.text()
    with open(files.stem(photos[0]) + ".imp") as f:
        assert json.load(f)["measured_by"] == "model, not checked"
    # Checked and saved by a person: now done
    win._load(photos[0])
    win._ask_guesses = lambda n, total: "checked"
    win.canvas.items[0]["name"] += ""
    win.canvas.items[0]["widths"]["state"][0][3] = "placed"
    assert win.save() and files.status(photos[0]) == "app" and "not checked" not in win.progress.text()
    assert batch.to_measure(str(tmp_path / "photos")) == [os.path.abspath(photos[1])] or batch.to_measure(str(tmp_path / "photos")) == [photos[1]]
    win.close()
    pytest.importorskip("PySide6")
    assert main_window
