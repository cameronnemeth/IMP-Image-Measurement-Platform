import json
import os
import shutil

import pytest

cv2 = pytest.importorskip("cv2")
from test_training import add, picture_and_csv
import held
import make_checks

quiet = lambda text: None


def test_check_photos_are_never_trained_on(tmp_path):
    day = tmp_path / "day"
    day.mkdir()
    picture_and_csv(day, "2026.01.13.01.01")
    training, check = tmp_path / "training_data", tmp_path / "checks" / "model_performance" / "manual_measurements"
    check.mkdir(parents=True)
    # Another name, size and file type
    small = cv2.resize(cv2.imread(str(day / "2026.01.13.01.01.png")), (1200, 675), interpolation=cv2.INTER_AREA)
    cv2.imwrite(str(check / "2026.02.02.05.01.jpg"), small)
    said = []
    count = add.add(str(day), str(training), said.append)
    assert count["added"] == 0 and count["kept for testing"] == 1 and "never learn" in said[1]
    assert not os.listdir(training / "humpback" / "2_train")
    # Another photo of a flight that is in it: only for testing
    other = tmp_path / "other"
    other.mkdir()
    picture_and_csv(other, "2026.02.02.05.07", seed=5)
    assert add.add(str(other), str(training), quiet)["added"] == 1
    assert (training / "humpback" / "3_test" / "2026.02.02.05.07.json").is_file()
    (check / "broken.png").write_bytes(b"no photo")
    with pytest.raises(OSError, match="broken"):
        held.Held(str(training))


def test_setting_up(tmp_path):
    home, extra = tmp_path / "home", tmp_path / "home" / "extra"
    for part, names in (("a", ["2026.01.28.01.01", "2026.01.28.02.01"]), ("b", ["2026.01.08.07.02"])):
        (extra / part / "measurement_files").mkdir(parents=True)
        for n in names:
            picture_and_csv(extra / part / "measurement_files", n, seed=len(part) + int(n[8:10]) + int(n[11:13]))
    add.add(str(extra), str(home / "training_data"), quiet)
    photo = extra / "b" / "measurement_files" / "2026.01.08.07.02.png"
    (extra / "19").mkdir()
    shutil.copy(photo, extra / "19" / "2026.01.19.01.01.png")
    (extra / "20260119_photogrammetry_sheet.csv").write_text("filename,role,pixel_dimension\n2026.01.19.01.01,Calf,0.005\n")
    said = []
    rows = make_checks.make(str(home), str(extra), said.append)
    check, compare = home / "checks" / "model_performance", home / "checks" / "Morphometrix_comparison"
    names = {r["name"] for r in rows}
    assert "2026.01.19.01.01" in names and len(names) == len(os.listdir(check / "manual_measurements")) == 4
    assert len(os.listdir(compare / "Morphometrix")) == 9 and not os.listdir(compare / "IMP")
    assert next(r for r in rows if r["day"] == "20260119")["role"] == "calf"
    assert "0.005" in (check / "photogrammetry_sheet.csv").read_text(encoding="utf-8-sig")
    assert make_checks.make(str(home), str(extra), quiet) is None
    with open(home / "training_data" / "humpback" / "3_test" / "2026.01.28.01.01.json") as f:
        assert json.load(f)["measured_in"] == "MorphoMetriX"


def test_check_photos_in_the_old_place_are_kept_out_too(tmp_path):
    day = tmp_path / "day"
    day.mkdir()
    picture_and_csv(day, "2026.01.13.01.01")
    old = tmp_path / "model_performance" / "manual_measurements"       # where it was before 1.0.1
    old.mkdir(parents=True)
    shutil.copy(day / "2026.01.13.01.01.png", old / "2026.01.13.01.01.png")
    count = add.add(str(day), str(tmp_path / "training_data"), quiet)
    assert count["added"] == 0 and count["kept for testing"] == 1
