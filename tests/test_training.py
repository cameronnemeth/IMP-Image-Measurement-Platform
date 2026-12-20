import json
import os
import sys

import numpy as np
import pytest

cv2 = pytest.importorskip("cv2")
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "training"))
import add_to_training as add
import read_morphometrix as mm
from whale_morphology.core import collect


with open(os.path.join(os.path.dirname(mm.__file__), "..", "whale_morphology", "resources", "average_shape.json")) as f:
    USUAL = np.array(json.load(f)["adult"]["mean"])


def picture_and_csv(folder, name, seed=1):
    """A pretend photo, and what MorphoMetriX would make from it."""
    rng = np.random.default_rng(seed)
    photo = cv2.GaussianBlur(rng.integers(60, 200, (900, 1600, 3), np.uint8), (0, 0), 6)
    photo = cv2.normalize(photo, None, 40, 200, cv2.NORM_MINMAX)
    line = np.stack([np.linspace(300, 1300, 21), np.full(21, 450.0)], 1)
    half = 500 * USUAL
    a, b = line[1:-1] - np.stack([half * 0, half], 1), line[1:-1] + np.stack([half * 0, half], 1)
    cv2.imwrite(str(folder / f"{name}.png"), photo)
    seen = cv2.resize(photo, (1200, 675), interpolation=cv2.INTER_AREA)
    at = lambda p: tuple(int(round(v * 0.75 - 0.5)) for v in p)
    cv2.line(seen, at(line[0]), at(line[-1]), (0, 0, 0), 1)
    for p in np.vstack([a, b]):
        cv2.circle(seen, at(p), 6, (0, 0, 255), 1)
        x, y = at(p)
        cv2.line(seen, (x - 6, y), (x + 6, y), (0, 0, 255), 1)
        cv2.line(seen, (x, y - 6), (x, y + 6), (0, 0, 255), 1)
    window = np.full((800, 1204, 3), 255, np.uint8)
    window[60:735, 2:1202] = seen
    cv2.imwrite(str(folder / f"{name}.m-measurements.png"), window)
    rows = [("TL", 1000.0)] + [(f"TL_w{p}.0", 2 * h) for p, h in zip(mm.PERCENT, half)]
    (folder / f"{name}.m.csv").write_text("Object,Value,Value_unit\nMirror Side,None,Metadata\n" +
                                          "".join(f"{n},{v:.2f},Pixels\n" for n, v in rows))
    return line, a, b


def test_points_come_back(tmp_path):
    line, a, b = picture_and_csv(tmp_path, "w")
    got = mm.read(tmp_path / "w.m-measurements.png", tmp_path / "w.png", tmp_path / "w.m.csv")
    if abs(got["side_a"] - a).max() > 50:
        a, b = b, a
    assert max(abs(got["line"] - line).max(), abs(got["side_a"] - a).max(), abs(got["side_b"] - b).max()) < 4
    text = (tmp_path / "w.m.csv").read_text()
    (tmp_path / "w.m.csv").write_text(text.replace("TL_w50.0,", "TL_w50.0,1"))         # the picture of another whale
    with pytest.raises(mm.Problem):
        mm.read(tmp_path / "w.m-measurements.png", tmp_path / "w.png", tmp_path / "w.m.csv")
    (tmp_path / "w.m.csv").write_text(text.replace("Mirror Side,None", "Mirror Side,Side A"))
    with pytest.raises(mm.Problem, match="one side"):
        mm.read(tmp_path / "w.m-measurements.png", tmp_path / "w.png", tmp_path / "w.m.csv")


def test_adding_a_day(tmp_path):
    day, training = tmp_path / "20260113", tmp_path / "training_data"
    (day / "aerial_ID").mkdir(parents=True)
    picture_and_csv(day, "2026.01.13.01.01")
    os.link(day / "2026.01.13.01.01.png", day / "aerial_ID" / "2026.01.13.01.02.png")
    for end in (".m.csv", ".m-measurements.png"):                                      # no photo, only a headshot
        os.link(day / f"2026.01.13.01.01{end}", day / f"2026.01.13.01.02{end}")
    quiet = lambda text: None
    assert add.add(str(day), str(training), quiet) == {"added": 1, "updated": 0, "already there": 0, "repeats": 0, "left out": 1}
    assert add.add(str(day), str(training), quiet) == {"added": 0, "updated": 0, "already there": 1, "repeats": 0, "left out": 1}
    with open(training / "humpback" / "2_train" / "2026.01.13.01.01.json") as f:
        assert len(json.load(f)["line"]) == 21
    listed = add.read_table(str(training / "humpback" / "whale_list.csv"))
    assert [r["group"] for r in listed] == [""]                                         # no sheet: not guessed
    assert collect.find_files(str(tmp_path), str(training))[0].keys() == {"2026.01.13.01.01"}


def test_odd_files_and_repeats(tmp_path):
    files, training = tmp_path / "files", tmp_path / "training_data"
    (files / "results").mkdir(parents=True)
    picture_and_csv(files, "2026.01.10.01.01")
    # No name typed for the length, and files saved under odd names
    text = (files / "2026.01.10.01.01.m.csv").read_text().replace("TL", "")
    (files / "2026.01.10.01.01.m.csv").unlink()
    (files / "results" / "2026.01.10.01.01.m (1).csv").write_text(text)
    (files / "2026.01.10.01.01.m-measurements.png").rename(files / "results" / "2026.01.10.01.01-measurements.png")
    (files / "results" / "20260110_photogrammetry_sheet.csv").write_text("filename,role\n2026.01.10.01.01,calf\n")
    # The same photo again, smaller and with another name
    picture_and_csv(files, "copy")
    small = cv2.resize(cv2.imread(str(files / "copy.png")), (1200, 675), interpolation=cv2.INTER_AREA)
    cv2.imwrite(str(files / "copy.png"), small)
    rows = (files / "copy.m.csv").read_text().splitlines()
    rows = rows[:2] + [f"{n},{float(v) * 0.75:.2f},{u}" for n, v, u in (r.split(",") for r in rows[2:])]
    (files / "copy.m.csv").write_text("\n".join(rows) + "\n")
    quiet = lambda text: None
    assert add.add(str(files), str(training), quiet) == {"added": 1, "updated": 0, "already there": 0, "repeats": 1, "left out": 0}
    assert add.read_table(str(training / "humpback" / "whale_list.csv"))[0]["group"] == "calf"


def test_reading_again(tmp_path, monkeypatch):
    picture_and_csv(tmp_path, "2026.01.13.01.01")
    training, quiet = tmp_path / "training_data", lambda text: None
    add.add(str(tmp_path), str(training), quiet)
    assert add.read_again(str(training), quiet)["again"] == 0
    path = training / "humpback" / "2_train" / "2026.01.13.01.01.json"
    good = json.loads(path.read_text())
    bad = {**good, "line": [[300, 500]] + good["line"][1:]}
    del bad["reader"]
    path.write_text(json.dumps(bad))
    assert add.read_again(str(training), quiet) == {"again": 1, "moved": 1, "kept": 0}
    assert json.loads(path.read_text()) == good


def test_tail_first(tmp_path):
    line, _, _ = picture_and_csv(tmp_path, "w")
    rows = [r.split(",") for r in (tmp_path / "w.m.csv").read_text().splitlines()]
    sizes = [r[1] for r in rows[3:]]
    for r, size in zip(rows[3:], sizes[::-1]):
        r[1] = size
    (tmp_path / "w.m.csv").write_text("\n".join(",".join(r) for r in rows) + "\n")
    got = mm.read(tmp_path / "w.m-measurements.png", tmp_path / "w.png", tmp_path / "w.m.csv")
    assert got["turned"] and abs(got["line"] - line).max() < 4 and np.allclose(got["widths"], 1000 * USUAL, atol=0.02)
