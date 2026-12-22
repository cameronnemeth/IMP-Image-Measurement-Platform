# Uses the real window with a pretend mouse and keyboard.
import json
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np
import pytest
from PySide6.QtCore import QEvent, QPointF, QSettings, Qt, QTimer
from PySide6.QtGui import QColor, QImage, QMouseEvent, QPainter
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMessageBox

from imp_app import main_window, theme
from imp_app.core import files
from imp_app.core import measurements as ms


@pytest.fixture
def win(tmp_path, monkeypatch):
    QSettings.setPath(QSettings.IniFormat, QSettings.UserScope, str(tmp_path / "settings"))
    app = QApplication.instance() or QApplication([])
    theme.apply(app, "light")
    photos = tmp_path / "photos"
    photos.mkdir()
    for name in ("whale_1.png", "whale_2_Calf.png"):
        image = QImage(1600, 900, QImage.Format_RGB32)
        image.fill(QColor(70, 100, 150))
        p = QPainter(image)
        p.setRenderHint(QPainter.Antialiasing)
        p.setBrush(QColor(110, 110, 115))
        p.setPen(Qt.NoPen)
        p.drawEllipse(300, 380, 1000, 180)
        p.setBrush(QColor(10, 10, 12))
        p.drawEllipse(500, 455, 40, 16)
        p.end()
        image.save(str(photos / name))
    w = main_window.MainWindow()
    w.resize(1440, 860)
    w.show()
    w.load_folder(str(photos))
    QTest.qWait(30)
    # Any unexpected question fails the test instead of waiting forever
    for kind in ("question", "warning", "information"):
        monkeypatch.setattr(QMessageBox, kind, lambda *a, k=kind: pytest.fail(f"{k}: {a[1:3]}"))
    w._ask_guesses = lambda n, total: "guesses"
    w._ask_quality = lambda n: "save"
    w._ask_settings = lambda sheet: pytest.fail("asked about the camera settings")
    yield w
    w.saved = w._state()
    w.canvas.drawing = None
    w.close()


def send(w, kind, at, button=Qt.LeftButton, held=None, keys=Qt.NoModifier):
    at = QPointF(*w.canvas.to_screen(at))
    held = button if held is None else held
    QApplication.sendEvent(w.canvas, QMouseEvent(kind, at, w.canvas.mapToGlobal(at), button, held, keys))


def click(w, at, button=Qt.LeftButton):
    send(w, QEvent.MouseButtonPress, at, button)
    send(w, QEvent.MouseButtonRelease, at, button, Qt.NoButton)


def double(w, at):
    click(w, at)
    send(w, QEvent.MouseButtonDblClick, at)
    send(w, QEvent.MouseButtonRelease, at, held=Qt.NoButton)


def drag(w, a, b, keys=Qt.NoModifier):
    send(w, QEvent.MouseButtonPress, a, keys=keys)
    for t in (0.5, 1):
        send(w, QEvent.MouseMove, np.array(a) + t * (np.array(b) - a), Qt.NoButton, Qt.LeftButton, keys)
    send(w, QEvent.MouseButtonRelease, b, held=Qt.NoButton, keys=keys)


def measure(w):
    w.choose_tool("body")
    click(w, (300, 470))
    click(w, (800, 470))
    double(w, (1300, 470))


def test_body_condition_from_start_to_reopened(win):
    measure(win)
    m = win.canvas.current()
    assert len(m["points"]) == 3 and m["name"] == "TL" and win.canvas.tool == "body" and win.canvas.resting
    assert ms.value(m) == pytest.approx(1000, abs=2)
    a = ms.handles(m)[1][9]
    drag(win, a, (a[0], a[1] + 40))
    assert m["widths"]["state"][0][9] == "placed"
    moved = ms.widths(m)
    assert win.save() and not win.unsaved()
    folder = os.path.dirname(win.image_path)
    assert {"whale_1.m.csv", "whale_1.m-measurements.png", "whale_1.imp"} <= set(os.listdir(folder))
    assert QImage(os.path.join(folder, "whale_1.m-measurements.png")).width() == 1600
    win.step(1)
    assert win.image_path.endswith("Calf.png") and win.canvas.options["group"] == "calf"
    win.step(-1)
    m = win.canvas.current()
    assert np.allclose(ms.widths(m), moved) and not win.unsaved()
    assert win.measure.list.count() == 1 and win.measure.name.text() == "TL"
    assert win.list.count() == 2                       # the saved picture is not listed as a photo


def test_undo_redo(win):
    measure(win)
    win.canvas.undo()
    assert win.canvas.items == [] and not win.unsaved()
    win.canvas.redo()
    b = ms.handles(win.canvas.current())[2][5]
    old = ms.widths(win.canvas.current())
    drag(win, b, (b[0], b[1] - 30))
    win.canvas.undo()
    assert np.allclose(ms.widths(win.canvas.current()), old)


def test_live_line_and_cancel(win):
    win.choose_tool("length")
    click(win, (300, 470))
    send(win, QEvent.MouseMove, (900, 470), Qt.NoButton, Qt.NoButton)
    assert ms.value(win.canvas.preview()) == pytest.approx(600, abs=2)
    QTest.keyClick(win.canvas, Qt.Key_Escape)
    assert win.canvas.drawing is None and win.canvas.items == []


def test_points_can_be_added_moved_and_removed(win):
    measure(win)
    double(win, (550, 470))
    assert len(win.canvas.current()["points"]) == 4
    drag(win, win.canvas.current()["points"][1], (560, 500))
    assert win.canvas.current()["points"][1][1] == pytest.approx(500, abs=2)
    click(win, (560, 500), Qt.RightButton)
    assert len(win.canvas.current()["points"]) == 3


def test_hidden_handles(win):
    measure(win)
    m = win.canvas.current()
    _, a, _ = ms.handles(m)
    drag(win, (a[9] + a[8]) / 2 + [0, -30], (a[12] + a[11]) / 2 + [20, 30], Qt.ControlModifier)
    hidden = [k for k, s in enumerate(win.canvas.current()["widths"]["state"][1]) if s == "hidden"] + \
             [k for k, s in enumerate(win.canvas.current()["widths"]["state"][0]) if s == "hidden"]
    assert len(hidden) >= 2
    assert win.save()
    with open(files.stem(win.image_path) + files.ENDING) as f:
        assert "hidden" in f.read()


def test_blowhole(win):
    win.choose_tool("fill")
    click(win, (520, 463))
    m = win.canvas.current()
    assert m["name"] == "Left" and ms.value(m) == pytest.approx(np.pi * 160, rel=0.05)
    assert win.name.currentText() == "Right"
    win.measure.level.setValue(30)
    tight = ms.value(win.canvas.current())
    win.measure.level.setValue(70)
    assert ms.value(win.canvas.current()) > tight
    assert win.save()


def test_existing_csv_is_never_replaced_without_asking(win):
    path = files.stem(win.image_path) + ".m.csv"
    with open(path, "w") as f:
        f.write("from MorphoMetriX")
    measure(win)
    win._ask_replace = lambda found: "cancel"
    assert not win.save() and open(path).read() == "from MorphoMetriX"
    win._ask_replace = lambda found: "copy"
    assert win.save() and open(path).read() == "from MorphoMetriX"
    assert os.path.exists(files.stem(win.image_path) + "_2.m.csv")
    win._load(win.image_path)                                      # the copy is what opens again, and is saved to
    assert win.canvas.items and win.base.endswith("_2")
    win.saved = None
    win._ask_replace = lambda found: "replace"
    assert win.save() and open(path).read() == "from MorphoMetriX"
    for ending in (".m.csv", ".m-measurements.png", files.ENDING):
        os.remove(win.base + ending)
    win._load(win.image_path)
    measure(win)
    win._ask_replace = lambda found: "replace"
    assert win.save() and "TL" in open(path).read()
    old = os.path.join(os.path.dirname(path), files.OLD_FOLDER, os.path.basename(path))
    assert open(old).read() == "from MorphoMetriX"


def test_damaged_points_file_is_not_lost(win, monkeypatch):
    path = files.stem(win.image_path) + files.ENDING
    with open(path, "w") as f:
        f.write("{broken")
    monkeypatch.setattr(QMessageBox, "warning", lambda *a: None)
    win._load(win.image_path)
    assert win.canvas.items == [] and open(path).read() == "{broken"


def test_line_type_can_be_switched(win):
    win.choose_tool("length")
    for at in ((300, 470), (700, 380), (1000, 420)):
        click(win, at)
    double(win, (1300, 600))
    smooth = ms.value(win.canvas.current())
    win.measure.lines["morphometrix"][0].click()
    assert ms.value(win.canvas.current()) < smooth
    win.canvas.undo()
    assert ms.value(win.canvas.current()) == pytest.approx(smooth)


def test_zoom_keeps_the_spot_under_the_mouse(win):
    at = np.array([400.0, 300.0])
    before = win.canvas.to_image(at)
    win.canvas.zoom(4, at)
    QTest.qWait(500)
    assert np.allclose(win.canvas.to_image(at), before, atol=0.5)
    assert win.canvas.scale > 1


def test_shift_drag_only_moves_the_photo(win):
    win.canvas.zoom(4)
    QTest.qWait(500)
    win.choose_tool("length")
    middle = win.canvas.to_image([win.canvas.width() / 2, win.canvas.height() / 2])
    click(win, middle)
    point, shift = list(win.canvas.drawing[0]), win.canvas.shift.copy()
    for keys in (Qt.ShiftModifier, Qt.NoModifier):            # starting right on the point, then beside it
        a = middle if keys else middle + 60
        drag(win, a, a + 20, keys)
        assert win.canvas.drawing == [point] and np.all(win.canvas.shift > shift + 10)
        shift = win.canvas.shift.copy()


def test_clicking_a_placed_handle_guesses_it_again(win):
    measure(win)
    m = win.canvas.current()
    guess = m["widths"]["out"][0][9]
    a = ms.handles(m)[1]
    drag(win, a[9], a[9] + [0, 60])
    b = ms.handles(m)[1]
    drag(win, b[7], b[7] + [0, -40])
    wrong = m["widths"]["out"][0][9]
    click(win, ms.handles(m)[1][9])
    m = win.canvas.current()
    assert m["widths"]["state"][0][9] == "guess" and m["widths"]["state"][0][7] == "placed"
    assert abs(m["widths"]["out"][0][9] - wrong) > 20
    spot = ms.handles(m)[1][9]
    click(win, spot)                                               # and back: locked in without moving
    m = win.canvas.current()
    assert m["widths"]["state"][0][9] == "placed" and np.allclose(ms.handles(m)[1][9], spot)
    win.canvas.undo()
    win.canvas.undo()
    assert win.canvas.current()["widths"]["state"][0][9] == "placed"


def test_fluke_handles_affect_nothing(win):
    measure(win)
    m = win.canvas.current()
    before = np.array(m["widths"]["out"])
    a = ms.handles(m)[1][18]
    drag(win, a, a + [0, 50])
    after = np.array(win.canvas.current()["widths"]["out"])
    assert abs(after[0][18] - before[0][18]) > 40
    assert np.allclose(np.delete(after[0], 18), np.delete(before[0], 18)) and np.allclose(after[1], before[1])


def test_new_point_can_be_dragged_out_of_the_line(win):
    measure(win)
    size = ms.value(win.canvas.current())
    send(win, QEvent.MouseMove, (550, 470), Qt.NoButton, Qt.NoButton)
    assert win.canvas.ghost
    drag(win, (550, 470), (550, 520))
    m = win.canvas.current()
    assert len(m["points"]) == 4 and m["points"][1] == pytest.approx([550, 520], abs=3) and ms.value(m) > size
    send(win, QEvent.MouseMove, m["points"][1], Qt.NoButton, Qt.NoButton)
    QTest.keyClick(win.canvas, Qt.Key_Delete)
    assert len(win.canvas.items) == 1 and len(win.canvas.current()["points"]) == 3
    win.canvas.undo()
    win.canvas.undo()
    assert ms.value(win.canvas.current()) == pytest.approx(size)


def test_photo_is_never_changed_or_stretched(win):
    photo = open(win.image_path, "rb").read()
    original = QImage(win.image_path)
    measure(win)
    assert win.save() and open(win.image_path, "rb").read() == photo
    picture = QImage(files.stem(win.image_path) + ".m-measurements.png")
    assert picture.size() == original.size()
    for x, y in ((5, 5), (1590, 890), (100, 700), (1400, 100)):      # away from the lines: identical
        assert picture.pixel(x, y) == original.pixel(x, y)
    for zoom in (1, 3, 7):                                           # the same scale both ways
        win.canvas.zoom(zoom)
        QTest.qWait(300)
        a, b = win.canvas.to_screen([0, 0]), win.canvas.to_screen([100, 100])
        assert (b - a)[0] == pytest.approx((b - a)[1])


def test_photo_cannot_get_stuck(win):
    c = win.canvas
    for at in ((5, 5), (c.width() - 5, c.height() - 5)):
        c.zoom(8, at)
        QTest.qWait(400)
        drag(win, c.to_image([300, 300]), c.to_image([300, 300]) + 5000, Qt.ShiftModifier)
        assert 0 < c.to_screen([0, 0])[0] < c.width() / 2            # still covers the middle
        c.zoom(0.0001, at)
        QTest.qWait(700)
        both = c.to_screen([0, 0]) + c.to_screen(c._size())
        assert np.allclose(both, [c.width(), c.height()], atol=1) and c.scale == c._fit_scale()


def test_points_file_has_what_is_needed_later(win):
    measure(win)
    assert win.save()
    with open(files.stem(win.image_path) + files.ENDING) as f:
        m = json.load(f)["measurements"][0]
    assert set(m["results"]["length_by_line_type"]) == {"smooth", "morphometrix", "straight"}
    assert len(m["results"]["side_a"]) == 19 and m["widths"]["first"]


def test_hiding(win):
    measure(win)
    before = win.canvas.picture()
    QTest.keyClick(win, Qt.Key_H)
    assert win.canvas.hidden and win.measure.hide_button.isChecked()
    m = win.canvas.current()
    a = ms.handles(m)[1][9]
    old = ms.widths(m)
    drag(win, a, a + [0, 60])                                     # hidden handles can't be moved
    assert np.allclose(ms.widths(win.canvas.current()), old)
    assert win.canvas.picture() == before                         # the saved picture still shows everything
    win.measure.hide_button.click()
    assert not win.canvas.hidden
    win.measure.shows["points"].click()
    assert win.canvas.show_ == {"lines": True, "points": False, "shading": True}


def test_preferences_agree_in_both_tabs(win):
    from PySide6.QtWidgets import QSpinBox
    measure(win)
    spin = win.measure.looks.findChildren(QSpinBox)[0]             # size of the line's points
    spin.setValue(21)
    assert win.canvas.style_["line"]["size"] == 21
    win.tabs.setCurrentWidget(win.looks_panel)
    assert 21 in [s.value() for s in win.looks_panel.findChildren(QSpinBox)]
    next(s for s in win.looks_panel.findChildren(QSpinBox) if s.value() == 21).setValue(17)
    win.tabs.setCurrentIndex(0)
    QTest.qWait(20)
    assert 17 in [s.value() for s in win.measure.looks.findChildren(QSpinBox)]


def test_comparison_shows_up(win):
    measure(win)
    m = win.canvas.current()
    path = files.stem(win.image_path) + ".m.csv"
    with open(path, "w") as f:
        f.write(f"Object,Value,Value_unit\nTL,{ms.value(m) / 1.01:.2f},Pixels\n")
    win._ask_replace = lambda found: "copy"
    assert win.save() and os.path.exists(path)
    win._load(win.image_path)
    assert win.measure.compare_box.isVisibleTo(win.measure) and not win.measure.compare_on.isChecked()
    win.measure.compare_on.click()
    assert "1.00%" in win.measure.compare_text.text()
    seen = []

    def look():
        from PySide6.QtWidgets import QLabel, QTableWidget
        box = QApplication.activeModalWidget()
        seen.extend([box.findChild(QLabel).text(), box.findChild(QTableWidget).item(0, 5).text()])
        box.close()
    QTimer.singleShot(300, look)
    win.compare_folder()
    assert "TL (length)</b>: 1.00%" in seen[0] and seen[1] == "1.00"


def test_editing_a_filled_blowhole(win):
    win.canvas.zoom(8, win.canvas.to_screen([520, 463]))
    QTest.qWait(500)
    win.choose_tool("fill")
    click(win, (520, 463))
    click(win, (510, 461))                                         # inside it again: no second area
    assert [m["name"] for m in win.canvas.items] == ["Left"]
    pts = np.array(win.canvas.current()["points"])
    gaps = np.hypot(*(np.roll(pts, -1, axis=0) - pts).T)
    k = int(np.argmax(gaps))
    middle = (pts[k] + pts[(k + 1) % len(pts)]) / 2
    win.canvas.zoom(4, win.canvas.to_screen(middle))
    QTest.qWait(500)
    click(win, middle)                                             # on the outline: a new point
    assert len(win.canvas.items) == 1 and len(win.canvas.current()["points"]) == len(pts) + 1
    click(win, middle, Qt.RightButton)
    assert len(win.canvas.current()["points"]) == len(pts)
    win.canvas.items.append(dict(win.canvas.items[0], name="Right", points=[[0, 0], [1, 0], [1, 1]]))
    win._changed()
    assert win.name.currentText() == ""
    win.canvas.items[0]["points"] = [[0, 0], [1, 0], [1, 1]]
    click(win, (520, 463))                                         # both done: nothing new
    assert len(win.canvas.items) == 2


def test_next_point_follows_the_mouse(win):
    c = win.canvas
    move = lambda at: send(win, QEvent.MouseMove, at, Qt.NoButton, Qt.NoButton)

    def ink(at):                                                   # red or white near this spot on screen
        x, y = (int(v) for v in c.to_screen(at))
        shot = QImage(c.size(), QImage.Format_RGB32)               # (c.grab is the app's own, not Qt's)
        c.render(shot)
        r = [shot.pixelColor(x + i, y + j) for i in range(-9, 10) for j in range(-9, 10)]
        return sum(q.red() > 190 for q in r)

    for tool in ("length", "body", "area", "fill"):
        win.choose_tool(tool)
        move((800, 200))
        assert c.cursor().shape() == Qt.BlankCursor and ink((800, 200)) > 20
    win.choose_tool("body")
    move((800, 200))
    click(win, (400, 470))
    move((900, 470))
    assert c.cursor().shape() == Qt.BlankCursor and ink((900, 470)) > 20
    c.cancel()
    win.choose_tool("body", True)
    move((800, 200))
    assert c.cursor().shape() == Qt.ArrowCursor and ink((800, 200)) == 0
    win.choose_tool("body")
    c.style_["line"]["shape"] = "None"                             # nothing to show: keep a crosshair
    move((801, 200))
    assert c.cursor().shape() == Qt.CrossCursor


def test_each_tool_has_its_own_panel(win):
    c, panel = win.canvas, win.measure
    boxes = lambda: [n for n in ("line_box", "width_box", "fill_box") if getattr(panel, n).isVisibleTo(panel)]
    for tool, expected in (("length", ["line_box"]), ("body", ["line_box", "width_box"]), ("area", []),
                           ("fill", ["fill_box"])):
        win.choose_tool(tool)
        assert boxes() == expected                                 # before anything is measured
    assert panel.bridge.isChecked()
    win.choose_tool("body")
    click(win, (300, 470))
    click(win, (800, 470))
    double(win, (1300, 470))
    assert c.tool == "body" and c.resting and boxes() == ["line_box", "width_box"]
    win.choose_tool("fill")
    assert c.current() is None and boxes() == ["fill_box"] and panel.list.currentRow() == -1
    panel.level.setValue(40)                                       # settings for the next one
    assert c.options["level"] == 40 and panel.level_text.text() == "40%"
    click(win, (520, 463))
    assert c.current()["name"] == "Left" and c.current()["fill"]["bridge"] and c.current()["fill"]["level"] == 40
    for tool, expected, name in (("length", ["line_box"], "TL"), ("body", ["line_box", "width_box"], "TL"),
                                 ("area", [], "Left"), ("fill", ["fill_box"], "Left")):
        win.choose_tool(tool)
        assert boxes() == expected and c.current()["name"] == name and panel.list.count() == 2
    spot = c.to_screen([800, 470])
    assert c._find(spot) is None                                   # the length's points stay put
    panel.list.setCurrentRow(0)                                    # picked in the list: Edit shows its settings
    assert c.tool == "body" and c.resting and c.current()["name"] == "TL" and boxes() == ["line_box", "width_box"]
    assert c._find(spot) is not None
    win.choose_tool("fill")
    c.remove(1)
    assert c.current() is None and boxes() == ["fill_box"]
    c.undo()
    assert c.current()["name"] == "Left"


def test_hiding_one_at_a_time(win):
    c = win.canvas

    def tint(at):
        shot = QImage(c.size(), QImage.Format_RGB32)
        c.render(shot)
        q = shot.pixelColor(*(int(v) for v in c.to_screen(at)))
        return q.red() - q.blue()

    left, right = (230, 420), (830, 420)
    bare = {at: tint(at) for at in (left, right)}
    shaded = lambda at: tint(at) > bare[at] + 25                   # is the shading drawn here?
    c.items += [ms.new_area(n, [[x, 400], [x + 60, 400], [x + 60, 440], [x, 440]], {
        "click": [x + 30, 420], "level": 50, "bridge": True, "smooth": 0}) for n, x in (("Left", 200), ("Right", 800))]
    win.choose_tool("fill")
    assert c.current()["name"] == "Right" and shaded(left) and shaded(right)
    QTest.keyClick(win, Qt.Key_H)
    assert win.measure.hide_button.text() == "Show markings (H)" and shaded(left) and not shaded(right)
    click(win, right)                                              # nothing happens to the hidden one
    assert len(c.items) == 2 and c.hidden
    click(win, left)                                               # working on the other: both show
    assert c.current()["name"] == "Left" and shaded(left) and shaded(right)
    assert win.measure.hide_button.text() == "Hide markings (H)"
    QTest.keyClick(win, Qt.Key_H)
    assert not shaded(left) and shaded(right)
    QTest.keyClick(win, Qt.Key_H)
    QTest.keyClick(win, Qt.Key_H, Qt.ShiftModifier)
    assert not shaded(left) and not shaded(right)
    QTest.keyClick(win, Qt.Key_H)
    assert shaded(left) and shaded(right) and not c.hidden


def test_asks_about_guesses(win):
    measure(win)
    drag(win, ms.handles(win.canvas.current())[1][9], (800, 350))
    asked = []
    win._ask_guesses = lambda n, total: asked.append((n, total)) or "back"
    assert not win.save() and asked == [(18, 18)]                  # the other side of that one is a guess too
    assert not os.path.exists(files.stem(win.image_path) + ".m.csv")
    before = ms.widths(win.canvas.current())
    win._ask_guesses = lambda n, total: "checked"
    assert win.save() and not win.unsaved()
    m = win.canvas.current()
    assert ms.guessed([m]) == (0, 18) and np.allclose(ms.widths(m), before)
    win._ask_guesses = lambda n, total: pytest.fail("nothing left to ask about")
    win.saved, win._ask_replace = None, lambda found: "replace"
    assert win.save()


def test_opening_a_saved_file(win):
    measure(win)
    drag(win, ms.handles(win.canvas.current())[1][9], (800, 350))
    assert win.save()
    saved, kept = win.base + files.ENDING, json.dumps(win.canvas.items)
    win.step(1)
    assert win.image_path.endswith("Calf.png")
    win.open_path(saved)
    assert win.image_path.endswith("whale_1.png") and json.dumps(win.canvas.items) == kept and not win.unsaved()
    fresh = main_window.MainWindow()                               # as when the app was closed
    fresh.open_path(saved)
    assert json.dumps(fresh.canvas.items) == kept and fresh.list.count() == 2
    fresh.close()


def test_files_from_earlier_versions(win):
    measure(win)
    assert win.save()
    base, kept = win.base, json.dumps(win.canvas.items)
    for new, old in ((".m.csv", ".csv"), (".m-measurements.png", "-measurements.png"), (files.ENDING, "-points.json")):
        os.rename(base + new, base + old)
    win._load(win.image_path)
    assert json.dumps(win.canvas.items) == kept and files.status(win.image_path) == "app"
    win._ask_replace = lambda found: "replace"
    assert win.save() and os.path.exists(base + files.ENDING) and not os.path.exists(base + ".csv")


def test_handing_a_file_to_the_open_window(win):
    from imp_app import open_files
    measure(win)
    assert win.save()
    saved = win.base + files.ENDING
    win.step(1)
    assert not open_files.send(saved, "whale-test-nobody")
    server = open_files.listen(win, "whale-test")
    assert open_files.send(saved, "whale-test")
    QTest.qWait(200)
    assert win.image_path.endswith("whale_1.png")
    server.close()


def test_windows_learns_the_file_type():
    from imp_app import open_files

    class Registry:
        HKEY_CURRENT_USER, REG_SZ, values = 1, 1, {}

        def QueryValue(self, key, place):
            if place not in self.values:
                raise OSError
            return self.values[place]

        def SetValue(self, key, place, kind, text):
            self.values[place] = text
    r = Registry()
    assert open_files.register(r) and not open_files.register(r)   # the second time there is nothing to do
    kind = r.values["Software\\Classes\\.imp"]
    run = r.values[f"Software\\Classes\\{kind}\\shell\\open\\command"]
    assert run.endswith('main.py" "%1"') and os.path.isfile(run.split('"')[3])
    assert os.path.isfile(r.values[f"Software\\Classes\\{kind}\\DefaultIcon"])


def test_camera_settings_are_always_in_view(win):
    bar = win.details
    assert win.tabs.count() == 3 and bar.isVisible()
    assert (bar.focal.value(), bar.pixel.value()) == (24, 0.00575)
    assert bar.source.property("role") == "warning" and "Astro" in bar.source.text() and bar.use.isHidden()
    assert bar.drones.text() == "Astro (APS-C on)"
    measure(win)
    bar.focal.setValue(25)
    assert "Typed in" in bar.source.text() and bar.drones.text() == "Other"
    assert win.save()
    win.step(1)
    assert bar.focal.value() == 24                                 # not carried over to the next photo
    win.step(-1)
    assert bar.focal.value() == 25 and not win.unsaved()
    bar._choose(24, 0.00575)
    assert bar.focal.value() == 24 and win.unsaved() and "chosen by you" in bar.source.text()
    win._ask_replace = lambda found: "replace"
    with open(os.path.join(os.path.dirname(win.image_path), "day_photogrammetry_sheet.csv"), "w") as f:
        f.write("filename,pixel_dimension,native_focal_length_mm,camera,format_setting,role,which_whale_measure\n"
                "whale_1,0.00878,24,Astro,SI-APSC-OFF,mother,NA\n")
    win._ask_settings = lambda sheet: "save"                       # the sheet turned up while it was open
    assert win.save()
    win._load(win.image_path)
    assert bar.use.text() == "Use 24 and 0.00878"                  # the sheet turned up later
    bar.use.click()
    assert bar.source.property("role") == "good" and win.save()
    with open(win.base + files.ENDING) as f:
        assert json.load(f)["camera_settings_from"] == "day_photogrammetry_sheet.csv"


def test_quality_check(win):
    from PySide6.QtWidgets import QPushButton
    import csv as csv_module

    def scores():
        with open(win.base + ".m.csv", newline="") as f:
            return [r for r in csv_module.reader(f) if r[0].startswith("quality_")]
    names = ["quality_" + n for n in ("focus", "straightness", "roll", "arch", "pitch", "length", "width")]
    q = win.quality
    measure(win)
    QTest.keyClick(win, Qt.Key_3)                                  # only counts with the tab open
    assert not any(q.scores.values())
    asked = []
    win._ask_quality = lambda n: asked.append(n) or "check"
    assert not win.save() and asked == [0] and win.tabs.currentWidget() is q
    for key in (Qt.Key_1, Qt.Key_2, Qt.Key_3):
        QTest.keyClick(win, key)
    assert [q.scores[n] for n in names] == [1, 2, 3, None, None, None, None]
    win._ask_quality = lambda n: asked.append(n) or "save"
    assert win.save() and asked == [0, 3]
    assert scores() == [[n, v, "Score"] for n, v in zip(names, ["1", "2", "3", "NA", "NA", "NA", "NA"])]
    with open(win.base + ".m.csv") as f:
        assert f.read().rstrip().splitlines()[-8].endswith("Pixels")          # under all the measurements
    win._ask_replace = lambda found: "replace"
    for n in names[3:]:
        q.buttons[n, 1].click()
    q.buttons["quality_roll", 3].click()                           # again: clears it
    assert q.scores["quality_roll"] is None and not q.done() and win.unsaved()
    q.buttons["quality_roll", 1].click()
    win._ask_quality = lambda n: pytest.fail("it is done")
    assert win.save() and "\u2713" in win.tabs.tabText(1)
    win.step(1)
    assert not any(q.scores.values())                              # not carried over
    win.step(-1)
    assert [q.scores[n] for n in names] == [1, 2, 1, 1, 1, 1, 1] and not win.unsaved()


def test_old_yellow_is_replaced(win):
    from imp_app import preferences
    old = preferences.style()
    old["widths"].update(placed="#FFEE46", hidden="#D01317", size=11)
    old["line"]["points"] = "#003C33"
    preferences.put("style", old)
    preferences.put("colors", 0)
    new = preferences.style()
    assert new["widths"]["placed"] == theme.RED and new["widths"]["hidden"] == theme.TEAL
    assert new["widths"]["size"] == 11 and new["line"]["points"] == "#003C33"          # your own choices stay


def test_whale_is_not_carried_over(win):
    win.go_to([p for p in win._paths(False) if "Calf" in p][0])
    assert win.canvas.options["group"] == "calf" and win.age.now() == "calf"
    win.go_to([p for p in win._paths(False) if "Calf" not in p][0])
    assert win.canvas.options["group"] == "adult" and win.age.now() == "adult"


def test_new_species(win):
    from imp_app.core import species
    from imp_app.species_dialog import SpeciesDialog
    measure(win)
    assert win.save()                                              # a humpback
    box = SpeciesDialog(win)
    assert not box.ok.isEnabled()                                  # needs a name
    box.name.setText("Spinner dolphin")
    box.landmarks.setText("beak tip, dorsal fin, fluke notch")
    box.groups.setText("")
    assert box.ok.isEnabled()
    species.save(box.profile())
    win.step(1)
    win.set_species("spinner_dolphin")
    assert not win.unsaved()                                       # nothing measured in this photo yet
    assert win.species.text() == "Spinner dolphin"
    win.choose_tool("body")
    assert win.hint.text().startswith("Click the beak tip, dorsal fin, and double-click the fluke notch.")
    measure(win)
    assert win.age.isHidden() and win.canvas.current()["widths"]["group"] == "all"
    assert win.save()
    with open(win.base + files.ENDING) as f:
        assert json.load(f)["species"] == {"id": "spinner_dolphin", "name": "Spinner dolphin"}
    win.step(-1)                                                   # its file says humpback
    assert species.now["id"] == "humpback" and win.details.focal.value() == 24 and not win.unsaved()
    assert not win.age.isHidden() and "switched" in win.hint.text()
    win.set_species("spinner_dolphin")                             # measured as the wrong species: can be changed
    assert win.unsaved() and win.canvas.current()["widths"]["group"] == "all"
    os.remove(os.path.join(species.folder, "spinner_dolphin.json"))
    win.set_species("humpback")
    win.saved = win._state()
    win.step(1)
    assert species.now["id"] == "humpback" and "not set up on this computer" in win.hint.text()
    assert len(win.canvas.items) == 1


def test_changing_a_species_keeps_its_groups(win):
    from imp_app.core import species
    from imp_app.species_dialog import SpeciesDialog
    d = species.blank("Minke whale")
    box = SpeciesDialog(win, d)
    box.groups.setText("Calf, Adult")
    new = box.profile()
    assert new["id"] == "minke_whale" and [g["id"] for g in new["groups"]] == ["calf", "adult"]
    assert new["groups"][0]["shape"] == "calf" and len(new["quality"]) == 7


def test_drone_menu(win):
    from imp_app import preferences
    bar = win.details
    menu = lambda: (bar._drone_menu(), [a.text() for a in bar.drones.menu().actions() if a.text()])[1]

    def click_item(start):
        bar._drone_menu()
        next(a for a in bar.drones.menu().actions() if a.text().startswith(start)).trigger()
    assert "assumed" in bar.source.text()
    click_item("Astro (APS-C on)")                                 # right as it was: confirmed
    assert "chosen by you" in bar.source.text() and bar.source.property("role") == "good"
    click_item("Mavic")
    assert (bar.focal.value(), bar.pixel.value()) == (19.35, 0.0023) and bar.drones.text().startswith("Mavic")
    measure(win)
    assert win.save()
    with open(win.base + files.ENDING) as f:
        assert json.load(f)["camera_settings_from"] == "chosen: Mavic (3x camera)"
    win.step(1)
    assert bar.drones.text() == "Astro (APS-C on)" and "assumed" in bar.source.text()      # not carried over
    win.step(-1)
    assert "chosen by you" in bar.source.text() and not win.unsaved()
    bar.focal.setValue(8.8)
    bar.pixel.setValue(0.0024)
    assert bar.drones.text() == "Other" and any(t.startswith("Save these") for t in menu())
    bar.add_drone("Phantom 4")
    assert bar.drones.text() == "Phantom 4"
    click_item("Make Phantom 4 the usual")
    assert preferences.details()["focal"] == 8.8
    win.saved = win._state()
    win.step(1)
    assert bar.drones.text() == "Phantom 4" and "assumed" in bar.source.text()
    click_item("Remove Phantom 4")
    assert [d[0] for d in preferences.drones()] == [d[0] for d in preferences.DRONES]


def test_quality_definitions_and_photos(win):
    from PySide6.QtGui import QPixmap
    from imp_app.core import quality, species
    q = win.quality
    for c in quality.checks():
        assert not QPixmap(species.picture(c["picture"])).isNull()
    shown = lambda: [name for name, body in q.bodies.items() if not body.isHidden()]
    assert shown() == ["quality_focus"]
    q.score_now(1)
    assert shown() == ["quality_straightness"]
    q.open("quality_focus")                                        # back to one that is done
    q.score_now(2)
    assert q.scores["quality_focus"] == 2 and shown() == ["quality_straightness"]
    assert "&lt;1/3 of the eye width" in q.guide_html()            # not read as a web tag
    q.set({"quality_focus": 1, "quality_roll": 1, "quality_arch": 1, "quality_pitch": 1, "quality_length": 1,
           "quality_width": 1})                                    # saved before there were seven
    assert shown() == ["quality_straightness"] and not q.done()


SHEET = "filename,video_time_code,camera,format_setting,native_focal_length_mm,pixel_dimension,role,which_whale_measure\n"


def test_settings_are_checked_against_the_sheet(win, tmp_path):
    asked = []

    def answer(with_):
        win._ask_settings = lambda sheet: asked.append(sheet) or with_
    (tmp_path / "20260113_photogrammetry_sheet.csv").write_text(
        SHEET + "whale_1,20260113_01_01_00_34,Astro,SI-APSC-OFF,24,0.00878,mother,mother\n")      # in the day folder
    bar = win.details
    win._load(win.image_path)
    assert (bar.focal.value(), bar.pixel.value()) == (24, 0.00878)
    measure(win)
    assert win.save()                                              # right: nothing is asked
    bar._choose(24, 0.00575)
    answer("back")
    assert not win.save() and asked == ["20260113_photogrammetry_sheet.csv"]
    win._ask_replace = lambda found: "replace"
    answer("use")
    win.details.notes.setText("x")
    assert win.save() and bar.pixel.value() == 0.00878
    with open(win.base + ".m.csv") as f:
        assert "Pixel Dimension,0.00878" in f.read()
    win.step(1)                                                    # a photo that is not in the sheet
    measure(win)
    answer("back")
    assert not win.save() and len(asked) == 3
    answer("save")
    assert win.save()


def test_aerial_id_folder(win, tmp_path):
    import shutil
    shutil.copytree(tmp_path / "photos", tmp_path / "aerial_ID")
    win._ask_aerial_id = lambda measure: pytest.fail("no sheet, so nothing to warn about")
    win.load_folder(str(tmp_path / "aerial_ID"))
    (tmp_path / "20260113_photogrammetry_sheet.csv").write_text(SHEET)
    os.rename(tmp_path / "photos", tmp_path / "measurement_files")
    win.saved = win._state()
    for answer, where in (("cancel", "aerial_ID"), ("measure", "measurement_files"), ("open", "aerial_ID")):
        win._ask_aerial_id = lambda measure: answer
        win.load_folder(str(tmp_path / "aerial_ID"))
        assert os.path.basename(os.path.dirname(win.image_path)) == where


def test_the_new_questions(win):
    """The real boxes: each button gives its own answer."""
    from PySide6.QtWidgets import QPushButton

    def press(start, ask):
        def now():
            box = QApplication.activeModalWidget()
            next(b for b in box.findChildren(QPushButton) if b.text().replace("&", "").startswith(start)).click()
        QTimer.singleShot(50, now)
        return ask()
    settings = lambda: main_window.MainWindow._ask_settings(win, "day_sheet.csv")
    assert press("Save with 24", settings) == "save" and press("Cancel", settings) == "back"
    win.details.camera = {"focal": 24.0, "pixel": 0.00878, "source": "day_sheet.csv", "camera": "Astro"}
    assert press("Use 24 and 0.00878", settings) == "use" and press("Save with", settings) == "save"
    folder = lambda: win._ask_aerial_id("/day/measurement_files")
    assert press("Open measurement_files", folder) == "measure" and press("Open these", folder) == "open"
    assert press("Cancel", lambda: win._ask_aerial_id(None)) == "cancel"


class PretendModel:
    """Knows the drawn whales: ellipses 0.18 as wide as long, rostrum on the left."""
    whales = [((300, 470), (1300, 470)), ((200, 750), (600, 750))]

    def __init__(self, part):
        self.part = part

    def run(self, _, inputs):
        n, _, h, w = inputs["image"].shape
        if self.part == "find":
            s = min(w / 1600, h / 900)
            spot = inputs["image"][0, 3]
            y, x = np.unravel_index(spot.argmax(), spot.shape)
            ends = [np.array(q) * s + [(w - 1600 * s) / 2, (h - 900 * s) / 2] for q in self.whales]
            near = min(ends, key=lambda e: np.hypot(*(e.mean(0) - (x, y))))
            return [np.c_[near, [1, 1]][None].astype(np.float32)]
        t, s = np.arange(1, 20) / 20, 0.8 * w
        out = 0.09 * np.sqrt(1 - (2 * t - 1) ** 2) * s
        x = lambda t: (0.1 + 0.8 * t) * w
        line = np.c_[x(np.linspace(0, 1, 21)), np.full(21, h / 2)]
        up, down = np.c_[x(t), h / 2 - out], np.c_[x(t), h / 2 + out]
        up[8] = [x(0.2), h / 2 - 10]                          # one stray
        one = np.c_[np.vstack([line, up, down]), np.full(59, 0.97)]
        two = one.copy()
        two[:, 1] = h - 1 - two[:, 1]
        two = two[np.r_[0:21, 40:59, 21:40]]
        return [np.stack([one, two]).astype(np.float32)]


@pytest.fixture
def auto(win, monkeypatch):
    """The window with a pretend model. auto() opens a photo and waits until it is measured."""
    from imp_app.core import model
    about = {"name": "humpback_9", "species": "humpback", "find": [768, 448], "points": [1024, 448], "ends": [0.1, 0.9],
             "run": [PretendModel("find"), PretendModel("points")]}
    monkeypatch.setattr(model, "load", lambda folders: about)
    monkeypatch.setattr(model, "why_not", lambda folders: "")

    def wait(state=("", "choose")):
        for _ in range(400):
            if win.canvas.auto.state in state:
                return
            QTest.qWait(20)
        pytest.fail("the model never finished")

    def start(tool="body"):
        win.choose_tool(tool)
        wait()
    start.wait = wait
    return start


def second_whale(win):
    """Draws the smaller whale on the open photo."""
    p = QPainter(win.canvas.image)
    p.setBrush(QColor(110, 110, 115))
    p.setPen(Qt.NoPen)
    p.drawEllipse(200, 714, 400, 72)
    p.end()


REAL = 0.18 * np.sqrt(1 - (2 * np.arange(1, 20) / 20 - 1) ** 2)


def test_one_whale_is_measured_by_itself(win, auto):
    auto()
    m = win.canvas.current()
    assert m["name"] == "TL" and win.canvas.tool == "body" and win.canvas.resting and abs(ms.value(m) - 1000) < 4
    assert np.abs(ms.widths(m) / 1000 / REAL - 1)[1:18].max() < 0.02            # the stray changed nothing
    assert m["model"]["name"] == "humpback_9" and m["model"]["strays"] == 1 and "not sure" in win.hint.text()
    assert ms.guessed([m]) == (18, 18)                                        # nothing counts as checked yet
    # Dragging one moves only that one, and a click gives it back to the model
    _, a, _ = ms.handles(m)
    drag(win, a[5], a[5] - [0, 30])
    now = ms.handles(win.canvas.current())[1]
    assert np.hypot(*(np.delete(now, 5, 0) - np.delete(a, 5, 0)).T).max() < 0.01 and now[5][1] < a[5][1] - 25
    assert "placed" in sum(win.canvas.current()["widths"]["state"], [])
    # Changed by hand, so a stray click can't replace it any more
    click(win, (1000, 800))
    assert win.canvas.auto.state == ""
    click(win, now[5])
    assert np.allclose(ms.handles(win.canvas.current())[1][5], a[5], atol=0.01)
    # Saved as checked, and the next photo is measured as soon as it opens
    win._ask_guesses = lambda n, total: "checked"
    assert win.save()
    win.step(1)
    assert win.canvas.auto.state == "looking" and "Looking" in win.hint.text()
    auto.wait()
    assert len(win.canvas.items) == 1
    win.saved = win._state()
    win.step(-1)
    QTest.qWait(400)
    assert len(win.canvas.items) == 1 and ms.guessed(win.canvas.items)[0] == 0   # a saved one is left alone
    assert win.canvas.items[0]["model"]["name"] == "humpback_9"


def test_two_whales_asks_which(win, auto):
    second_whale(win)
    auto()
    assert win.canvas.auto.state == "choose" and len(win.canvas.marks) == 2 and not win.canvas.items
    assert "2 whales" in win.hint.text()
    win.grab()
    click(win, (400, 750))
    auto.wait()
    assert abs(ms.value(win.canvas.current()) - 400) < 3 and not win.canvas.marks
    # The wrong one: click the other. The same one again changes nothing. Undo brings the first back
    click(win, (800, 500))
    auto.wait()
    assert len(win.canvas.items) == 1 and abs(ms.value(win.canvas.current()) - 1000) < 4
    before = len(win.canvas.done)
    click(win, (900, 505))
    auto.wait()
    assert "already measured" in win.hint.text() and before == len(win.canvas.done)
    win.canvas.undo()
    assert abs(ms.value(win.canvas.items[0]) - 400) < 3
    # Deleted: choosing the tool again asks again, and Esc lets you draw
    win.canvas.remove(0)
    win.choose_tool("body")
    assert win.canvas.auto.state == "choose"
    QTest.keyClick(win.canvas, Qt.Key_Escape)
    for at in ((300, 470), (800, 470)):
        click(win, at)
    double(win, (1300, 470))
    assert "model" not in win.canvas.current() and len(win.canvas.items) == 1


def test_clicking_before_it_has_looked(win, auto):
    second_whale(win)
    win.choose_tool("body")
    click(win, (400, 750))
    auto.wait()
    assert abs(ms.value(win.canvas.current()) - 400) < 3


def test_length_then_widths(win, auto):
    auto("length")
    m = win.canvas.current()
    assert not m["widths"] and m["model"]["name"] == "humpback_9"
    auto("body")
    m = win.canvas.current()
    assert len(win.canvas.items) == 1 and np.abs(ms.widths(m) / 1000 / REAL - 1)[1:18].max() < 0.02
    win.measure.segments.setValue(10)
    m = win.canvas.current()
    assert m["widths"]["segments"] == 10 and np.abs(ms.widths(m) / 1000 / REAL[1::2] - 1).max() < 0.02


def test_paging_past_photos_measures_nothing(win, auto):
    win.choose_tool("body")
    win.step(1)
    win.step(-1)
    assert not win.canvas.items and win.canvas.auto.state == "looking"
    win.choose_tool("area")
    QTest.qWait(500)
    assert not win.canvas.items and win.canvas.auto.state == ""


def test_a_failing_model_leaves_you_to_draw(win, auto, monkeypatch):
    from imp_app.core import model
    monkeypatch.setattr(model, "whales", lambda *a: 1 / 0)
    auto()
    assert "by hand" in win.hint.text()
    click(win, (300, 470))
    assert win.canvas.drawing


def test_newest_model_is_used(tmp_path):
    from imp_app.core import model
    for name in ("humpback_2", "humpback_10", "humpback_11", "practice", "pilot_whale_3"):
        (tmp_path / name).mkdir()
        for f in ("find.onnx", "points.onnx", "model.json"):
            if name != "humpback_11" or f != "points.onnx":                   # still being made: skipped
                (tmp_path / name / f).write_text("{}")
    assert model.newest(["nowhere", str(tmp_path)], "humpback").endswith("humpback_10")


def test_no_edit_tab_is_needed(win):
    c = win.canvas
    assert list(win.tools) == ["length", "body", "area", "fill"]
    measure(win)
    click(win, (700, 100))                                         # empty water: draws nothing
    assert len(c.items) == 1 and not c.drawing and c.tool == "body"
    win.choose_tool("body")
    click(win, (700, 100))
    assert len(c.items) == 1 and not c.drawing
    win.choose_tool("length")                                      # another line: choose Length
    click(win, (300, 100))
    double(win, (900, 100))
    assert [m["name"] for m in c.items] == ["TL", "Length"] and c.tool == "length" and c.resting
    win.measure.list.setCurrentRow(0)                              # picking the TL goes to its own tool
    assert c.tool in ("body", "length") and c.current()["name"] == "TL" and c.resting
    win.choose_tool("area")
    for at in ((200, 700), (400, 700)):
        click(win, at)
    double(win, (300, 850))
    win.choose_tool("body")
    click(win, (300, 740))                                         # clicking an area picks it
    assert c.tool == "area" and c.current()["name"] == "Left" and c.resting
    for _ in range(3):
        c.remove(0)
    win.choose_tool("body")
    click(win, (300, 470))                                         # nothing left: draws again
    assert c.drawing


def test_age_class(win):
    measure(win)
    assert win.age.now() == "adult" and "Not in a sheet" in win.age.note.text()
    win.age.buttons["calf"].click()
    assert win.canvas.current()["widths"]["group"] == "calf" and win.canvas.options["group"] == "calf"
    win.choose_tool("fill")                                        # works whatever is selected
    win.age.buttons["adult"].click()
    assert win.canvas.items[0]["widths"]["group"] == "adult"
    win.age.buttons["calf"].click()
    assert win.save()
    win.step(1)
    assert win.age.now() == "calf" and win.age.note.text() == "From the file name"
    win.step(-1)
    assert win.age.now() == "calf" and "Saved" in win.age.note.text() and not win.unsaved()


def test_photos_open_in_the_tool_you_choose(win):
    from imp_app import preferences
    assert win.canvas.tool == "body"
    measure(win)
    assert win.save()
    preferences.put("open_in", "fill")
    win.step(1)
    assert win.canvas.tool == "fill"
    win.step(-1)
    assert win.canvas.tool == "fill" and not win.canvas.resting    # blowholes of a whale measured before
    preferences.put("open_in", "body")
    win._load(win.image_path)
    assert win.canvas.tool == "body" and win.canvas.resting and win.canvas.current()["name"] == "TL"


def test_turning_the_view(win):
    """R turns the view only: clicks still land on the same spot of the photo."""
    measure(win)
    m = win.canvas.items[0]
    before = json.dumps(m)
    send_key = lambda key: QTest.keyClick(win.canvas, key)
    win.canvas.zoom(3, win.canvas.to_screen((800, 470)))
    for _ in range(60):
        win.canvas._zoom_step()
    end = np.array(m["points"][-1], float)
    send_key(Qt.Key_BracketRight)
    assert win.canvas.angle == 5
    assert np.allclose(win.canvas.to_image(win.canvas.to_screen(end)), end)
    send_key(Qt.Key_R)
    assert win.canvas.angle == 0                      # it was turned: R turns it back
    win.canvas.turn(30)
    a, b = (win.canvas.to_screen(p) for p in (m["points"][0], m["points"][-1]))
    assert abs(np.degrees(np.arctan2(*(b - a)[::-1]))) - 30 < 1
    drag(win, end, end + (0, 15))                     # dragged on the turned view, moves in the photo
    assert np.allclose(m["points"][-1], end + (0, 15), atol=1)
    assert json.dumps(m) != before and win.canvas.grow() > 1
    win.canvas.role = "Measure: calf"
    win.canvas.repaint()
    win.canvas.turn(0)
    win.canvas.fit()
    assert win.canvas.grow() == 1


def test_turning_by_itself_and_grabbing_the_edge(win):
    win.canvas.style_["all"]["turn"] = "Head right"
    measure(win)                                      # a flat whale, head on the left: turned around
    assert abs(win.canvas.angle - 180) < 1
    win.canvas.turn(0)
    assert win.save()
    win._load(win.image_path)                          # opened again: turned again, by itself
    assert abs(win.canvas.angle - 180) < 1
    win.canvas.style_["all"]["turn"] = "Off"
    win.canvas.turn(0)
    end = win.canvas.to_screen(win.canvas.items[0]["points"][-1])
    assert win.canvas._find(end + (win.canvas.style_["line"]["size"] + 3, 0))[1] == "point"     # on the circle's edge


def test_the_model_uses_your_line_type():
    from imp_app.core import model
    seen = {"line": np.stack([np.linspace(0, 1000, 21), np.full(21, 50.0)], 1), "sure": 0.99}
    assert model.measurement(seen, "TL", 20, "adult", {"name": "x"}, False, "bezier")["line"] == "bezier"


def test_turning_again_for_another_whale(win):
    win.canvas.style_["all"]["turn"] = "Head left"
    measure(win)
    assert abs(win.canvas.angle) < 1 or abs(win.canvas.angle - 360) < 1
    m = win.canvas.items[0]
    m["points"] = [[300, 200], [600, 400], [900, 600]]     # another whale clicked: a different line
    win.canvas.auto_turn()
    assert abs(((win.canvas.angle + 180) % 360) - 180 - (-33.7)) < 1
    win.canvas.turn()                                     # R: back to the photo as it is
    win.canvas.auto_turn()                                # the same whale: stays as you left it
    assert win.canvas.angle == 0


def test_files_from_before_the_new_name(win):
    """A .whale_morphology file (before IMP) opens, counts as measured, and is replaced by .imp when saved again."""
    measure(win)
    win._ask_guesses = lambda n, total: "checked"
    assert win.save()
    base = files.stem(win.image_path)
    os.rename(base + ".imp", base + ".whale_morphology")
    assert files.status(win.image_path) == "app"
    from imp_app.core import collect
    assert os.path.basename(win.image_path)[:-4] in collect.find_files(os.path.dirname(win.image_path))[1]
    win._load(win.image_path)
    assert win.canvas.items
    win.canvas.items[0]["points"][1][1] += 3
    assert win.save()
    assert os.path.isfile(base + ".imp") and not os.path.exists(base + ".whale_morphology")
    assert not os.path.isdir(os.path.join(os.path.dirname(base), files.OLD_FOLDER))
