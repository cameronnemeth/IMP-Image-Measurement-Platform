import json
import os
import sys

import numpy as np
import pytest

cv2 = pytest.importorskip("cv2")
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "training"))
import add_to_training as add
import read_morphometrix as mm


def picture_and_csv(folder, name):
    """A pretend photo, and what MorphoMetriX would make from it."""
    rng = np.random.default_rng(1)
    photo = cv2.GaussianBlur(rng.integers(60, 200, (900, 1600, 3), np.uint8), (0, 0), 6)
    photo = cv2.normalize(photo, None, 40, 200, cv2.NORM_MINMAX)
    line = np.stack([np.linspace(300, 1300, 21), np.full(21, 450.0)], 1)
    half = 100 * np.sin(np.linspace(0.2, 2.9, 19)) + 8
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
    assert add.add(str(day), str(training), quiet) == {"added": 1, "already there": 0, "left out": 1}
    assert add.add(str(day), str(training), quiet) == {"added": 0, "already there": 1, "left out": 1}
    with open(training / "humpback" / "2_train" / "2026.01.13.01.01.json") as f:
        assert len(json.load(f)["line"]) == 21
    listed = add.read_table(str(training / "humpback" / "whale_list.csv"))
    assert [r["group"] for r in listed] == [""]                                         # no sheet: not guessed
    assert add.find_files(str(tmp_path), str(training))[0].keys() == {"2026.01.13.01.01"}
