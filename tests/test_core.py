# Checks of the maths and files. Run all tests with:  python -m pytest
import csv
import io
import os

import numpy as np
import pytest

from imp_app.core import areas, files, lines, shape
from imp_app.core import measurements as ms

ARC = [[1000 * np.sin(t), 1000 * (1 - np.cos(t))] for t in np.radians([0, 9, 27, 45])]   # a 45-degree bend
TRUE_ARC = 1000 * np.radians(45)


def test_straight_whale_is_the_same_by_every_line_type():
    pts = [[100, 200], [700, 300], [1300, 400]]
    for size in lines.all_lengths(pts).values():
        assert size == pytest.approx(np.hypot(1200, 200), rel=1e-6)


def test_bent_whale():
    size = lines.all_lengths(ARC)
    assert size["smooth"] == pytest.approx(TRUE_ARC, rel=0.0005)
    assert -0.017 < size["morphometrix"] / TRUE_ARC - 1 < -0.014       # known to come out short


def test_smooth_line_passes_through_every_click():
    line = lines.trace(ARC, "smooth")
    for p in ARC:
        assert np.hypot(*(line - p).T).min() < 0.5


@pytest.mark.parametrize("kind", ["smooth", "morphometrix"])
def test_widths_are_equally_spaced_and_square_to_the_body(kind):
    f = np.arange(1, 20) / 20
    centers, sideways = lines.stations(ARC, f, kind)
    line = lines.trace(ARC, kind)
    s = lines.distance_along(line)
    at = [s[np.argmin(np.hypot(*(line - c).T))] for c in centers]
    assert np.allclose(np.diff(at), s[-1] / 20, atol=1.0)
    for c, n in zip(centers, sideways):
        i = np.argmin(np.hypot(*(line - c).T))
        d = line[min(i + 3, len(line) - 1)] - line[max(i - 3, 0)]
        assert abs(np.dot(d / np.hypot(*d), n)) < 0.01


def whale(points=((0, 500), (1000, 500), (2000, 500)), **k):
    m = ms.new_length("TL", points)
    ms.add_widths(m, shape.ShapeModel(), **k)
    return m


def test_handles_you_place_never_move():
    model, m = shape.ShapeModel(), whale()
    start = ms.widths(m).copy()
    m["widths"]["out"][0][8], m["widths"]["state"][0][8] = 260.0, "placed"
    ms.reguess(m, model)
    assert m["widths"]["out"][0][8] == 260.0
    assert m["widths"]["out"][0][9] > start[9] / 2 and m["widths"]["out"][1][9] > start[9] / 2   # others follow
    before = ms.handles(m)
    m["points"] = [[0, 490], [1000, 490], [2000, 490]]                   # line moves 10 px; edge must not
    ms.line_changed(m, before, model)
    assert np.allclose(ms.handles(m)[1][8], before[1][8], atol=1e-6)


def test_learning(tmp_path):
    path = str(tmp_path / "learned.json")
    model, f = shape.ShapeModel(path), np.arange(1, 20) / 20
    first = model.guess(f).sum(0)
    for i in range(200):
        assert model.learn(str(i), "adult", first * 1.2)
    again = shape.ShapeModel(path)
    assert again.count() == 200 and np.all(again.guess(f).sum(0) > first)
    assert np.allclose(again.guess(f, "calf"), shape.ShapeModel().guess(f, "calf"))
    again.forget()
    assert np.allclose(shape.ShapeModel(path).guess(f).sum(0), first)
    assert not model.learn("bad", "adult", [0.1] * 18)


def test_area():
    assert areas.area([[0, 0], [10, 0], [10, 5], [0, 5]]) == 50
    assert areas.inside([[0, 0], [10, 0], [10, 5], [0, 5]], (5, 2))
    assert not areas.inside([[0, 0], [10, 0], [10, 5], [0, 5]], (15, 2))


def blowhole(a=20, b=8, size=200):
    """A dark ellipse on gray skin, drawn finely and then shrunk like a camera would."""
    n = size * 8
    y, x = (np.mgrid[:n, :n] + 0.5) / 8 - size / 2
    return np.where((x / a) ** 2 + (y / b) ** 2 < 1, 20.0, 130.0).reshape(size, 8, size, 8).mean((1, 3))


def test_fill_finds_the_true_area_wherever_you_click():
    g = blowhole()
    for at in ((100, 100), (110, 98), (90, 103)):
        assert areas.area(areas.fill(g, at)) == pytest.approx(np.pi * 160, rel=0.02)
    assert areas.fill(np.full((200, 200), 90.0), (100, 100)) is None


def test_fill_bridges_glare():
    g = blowhole()
    g[92:97, 98:103] = 150
    assert areas.area(areas.fill(g, (112, 100), bridge=True)) > areas.area(areas.fill(g, (112, 100)))


def test_csv_matches_morphometrix(tmp_path):
    """Same rows, names, number format and line ends as a real MorphoMetriX 2 file."""
    details = {"id": "0000", "focal": 25.0, "altitude": 0.0, "pixel": 0.0045, "notes": ""}
    m = whale()
    text = files.csv_text("C:\\Photos\\a.b.png", details, ms.results([m]))
    assert text.startswith("Object,Value,Value_unit\r\nProcessed by,,Metadata\r\nImage ID,0000,Metadata\r\nImage Path,C:/Photos/a.b.png,Metadata"
                           "\r\nFocal Length,25.0,Metadata\r\nAltitude,0.0,Metadata\r\nPixel Dimension,0.0045,Metadata"
                           "\r\nMirror Side,None,Metadata\r\nNotes,,Metadata\r\nTL,0.00,Meters\r\nTL_w5.0,0.00,Meters")
    rows = list(csv.reader(io.StringIO(text)))
    assert len(rows) == 9 + 40
    assert rows[29] == ["TL", "2000.00", "Pixels"]
    assert [r[0] for r in rows[29:]] == ["TL"] + [f"TL_w{p}.0" for p in range(5, 100, 5)]


def test_csv_converts_when_altitude_is_given():
    details = {"id": "1", "focal": 24, "altitude": 30, "pixel": 0.00575, "notes": ""}
    rows = list(csv.reader(io.StringIO(files.csv_text("a.png", dict(details, processed_by="Cam"),
                                                      [("TL", 1700, "length"), ("Left", 300, "area")]))))
    assert rows[1] == ["Processed by", "Cam", "Metadata"]
    gsd = 0.00575 * 30 / 24
    assert rows[9] == ["TL", f"{1700 * gsd:.2f}", "Meters"]
    assert rows[10] == ["Left", f"{300 * gsd ** 2:.2f}", "Square Meters"]


def test_image_list_and_status(tmp_path):
    for name in ("2026.01.08.01.10.png", "2026.01.08.01.2.png", "x-measurements.png", "x_distorted.png",
                 "x_distorted_u.png", "x.csv", "x.JPG"):
        (tmp_path / name).write_bytes(b"")
    assert [os.path.basename(f) for f in files.list_images(tmp_path)] == \
        ["2026.01.08.01.2.png", "2026.01.08.01.10.png", "x.JPG"]
    assert files.stem("2026.01.08.01.2.png") == "2026.01.08.01.2"
    assert files.status(str(tmp_path / "x.JPG")) == "csv"


def test_old_files_are_kept(tmp_path):
    base = str(tmp_path / "a")
    for p in (base + ".csv", base + "-measurements.png"):
        open(p, "w").close()
    assert files.free_base(base) == base + "_2"
    assert len(files.set_aside(base)) == 2
    assert not files.existing(base) and len(os.listdir(tmp_path / files.OLD_FOLDER)) == 2


def test_problems_are_caught():
    a = ms.new_area("Left", [[0, 0], [9, 0], [9, 9]])
    assert ms.problem([]) and ms.problem([a, dict(a, name="left")]) and ms.problem([dict(a, name=" ")])
    assert ms.problem([a, dict(a, name="Right")]) == ""


def test_camera_settings_are_found(tmp_path):
    from imp_app.core import flight
    day = tmp_path / "20260130"
    shots = day / "screenshots"
    shots.mkdir(parents=True)
    (shots / "20260130_photogrammetry_sheet.csv").write_text(
        "filename,pixel_dimension,native_focal_length_mm,camera,format_setting,role,which_whale_measure\n"
        "2026.01.30.01.01,0.00575,24,Astro,SI-APSC-ON,calf,left\n2026.01.30.01.02,NA,NA,Astro,NA,mother,NA\n")
    got = flight.find(str(shots / "2026.01.30.01.01.png"))
    assert (got["focal"], got["pixel"], got["role"], got["which"]) == (24, 0.00575, "calf", "left")
    assert flight.find(str(day / "measurement_files" / "2026.01.30.01.01.png")) is None
    assert flight.find(str(shots / "2026.01.30.01.02.png")) is None                 # blank: not guessed
    assert flight.find(str(shots / "2026.01.30.01.09.png")) is None
    for video, name, text in (("20260123_03_01", "video_metadata_20260123.csv",
                               "video_name,pixel_dimension,native_focal_length_mm,camera,format_setting\n"
                               "20260123_03_01.MP4,0.00878,24,Astro,S-APSC-OFF\n"),
                              ("20261113_01_01", "20261113_01_01_video_log.xlsx", "")):
        (tmp_path / video / "FlightFiles").mkdir(parents=True)
        (tmp_path / video / "FlightFiles" / name).write_text(text)
    deep = lambda v: str(tmp_path / v / "Mother" / "Breath_01" / "Inhalation" / f"{v}_Mother_Breath01_insp_f1_005pct.png")
    assert flight.find(deep("20260123_03_01"))["pixel"] == 0.00878
    assert (flight.find(deep("20261113_01_01"))["focal"], flight.find(deep("20261113_01_01"))["pixel"]) == (19.35, 0.0023)


def test_protocol_names_are_protected(tmp_path):
    base = str(tmp_path / "2026.01.30.01.01")
    open(base + ".m.csv", "w").close()
    assert files.existing(base) == [base + ".m.csv"] and files.free_base(base) == base + "_2"
    assert len(files.set_aside(base)) == 1 and not files.existing(base)


def test_compare_with_morphometrix(tmp_path):
    from imp_app.core import compare
    image, m = str(tmp_path / "a.png"), whale()
    rows = [(n, v / 1.02 if "_w" in n else v, k) for n, v, k in ms.results([m])]
    details = {"id": "", "focal": 24, "altitude": 0, "pixel": 0.00575, "notes": ""}
    (tmp_path / "a.m.csv").write_text(files.csv_text(image, details, rows), newline="")
    r = compare.compare(m, compare.read_csv(compare.old_file(image)))
    assert r["diff"] == pytest.approx(0, abs=0.01) and len(r["widths"]) == 18
    assert compare.widths_apart(r)[1] == pytest.approx(2, abs=0.05)
    mixed = dict(r, widths=[(0.1, 100, 105, 5), (0.2, 100, 95, -5)])
    assert compare.widths_apart(mixed) == (5, 5)                  # + and - do not cancel out
    table = compare.every_measurement([("a.png", r)])
    assert len(table) == 1 + 1 + 18 and table[2][1] == "TL_w5.0" and table[2][5] == "2.00"
    (tmp_path / "a.m.csv").unlink()
    (tmp_path / "a.csv").write_text("x")
    assert compare.old_file(image)
    (tmp_path / "a-points.json").write_text("{}")
    assert compare.old_file(image) is None                       # that .csv is this app's own


def test_smoothing_keeps_the_area():
    g = blowhole() + np.random.default_rng(1).normal(0, 9, (200, 200))
    rough, smooth = areas.fill(g, (100, 100)), areas.fill(g, (100, 100), smooth=4)
    assert areas.area(smooth) == pytest.approx(areas.area(rough), rel=0.001)
    around = lambda p: np.hypot(*(np.roll(p, -1, axis=0) - p).T).sum()
    assert around(smooth) < around(rough)


def test_fill_does_not_spill_through_a_gap_in_the_rim():
    """Two openings with bright rims on darker skin. Each rim has a gap that
    is darker than halfway, as at the inner tip of a real blowhole."""
    y, x = np.mgrid[0:200, 0:200] + 0.5
    g = np.full((200, 200), 85.0)
    for cy in (80, 120):
        r = np.hypot((x - 100) / 2, y - cy)                       # an ellipse 2 x as long as high
        g[r < 13] = 220
        g[(r < 13) & (x > 100) & (abs(y - cy) < 2)] = 105         # the gap
        g[r < 8] = 20
    for cy in (80, 120):
        for level in (30, 50, 70):
            edge = areas.fill(g, (100, cy), level)
            assert edge is not None and areas.area(edge) == pytest.approx(np.pi * 8 * 16, rel=0.12)
            assert abs(edge[:, 1].mean() - cy) < 3


def test_compare_with_another_folder(tmp_path):
    import json
    from imp_app.core import compare
    m = whale()
    details = {"id": "", "focal": 24, "altitude": 0, "pixel": 0.00575, "notes": ""}
    here, there = tmp_path / "copy", tmp_path / "originals" / "20260126" / "screenshots"
    here.mkdir()
    there.mkdir(parents=True)
    image = str(here / "2026.01.26.02.01.png")
    (there / "2026.01.26.02.01.m.csv").write_text(
        files.csv_text(image, details, [(n, v / 1.03, k) for n, v, k in ms.results([m])]), newline="")
    (here / "2026.01.26.02.01.m.csv").write_text(files.csv_text(image, details, ms.results([m])), newline="")
    (here / ("2026.01.26.02.01" + files.ENDING)).write_text(json.dumps({"measurements": [m]}))
    assert compare.folder([image]) == []                            # its own .csv is not compared with itself
    (name, r), = compare.folder([image], str(tmp_path))
    assert r["diff"] == pytest.approx(3, abs=0.01) and len(r["widths"]) == 18


def test_groups_from_file_names_and_sheets():
    from imp_app.core import species
    for text, group in (("2026_Calf_3.png", "calf"), ("calf", "calf"), ("mother", "adult"), ("yearling", "adult"),
                        ("2026.01.26.02.01.png", None), ("Mother_Breath03", "adult")):
        assert species.group_for(text) == group
    assert species.how_to_click() == "Click the rostrum, blowhole, dorsal fin, and double-click the fluke notch."


def test_new_species_soon_outweighs_the_humpback_shape(tmp_path):
    from imp_app.core import species
    species.folder = str(tmp_path / "species")
    d = species.blank("Right whale")
    d["groups"] = species.make_groups(["Female", "Male"])
    species.save(d)
    f = np.arange(1, 19) / 20
    humpback = shape.ShapeModel().guess(f).sum(0)
    ratios = np.append(humpback, 0.1) * 1.3
    try:
        assert d["id"] == "right_whale" and species.use("right_whale") and list(species.every()) == ["humpback", "right_whale"]
        assert species.group_for("Female_2.png") == "female" and species.group_for("male.png") == "male"
        model = shape.ShapeModel()
        assert np.allclose(model.guess(f, "female").sum(0), humpback)          # nothing measured yet
        for i in range(10):
            assert model.learn(str(i), "female", ratios)
        assert np.allclose(model.guess(f, "female").sum(0), humpback * 1.15)   # 10 of its own: halfway there
        assert np.allclose(model.guess(f, "male").sum(0), humpback)
    finally:
        species.use("humpback")
    (tmp_path / "species" / "broken.json").write_text("{}")
    assert list(species.every()) == ["humpback", "right_whale"] and not species.use("broken")


def test_sheet_finds_photos_by_either_name(tmp_path):
    from imp_app.core import flight
    shots = tmp_path / "diagnostic_files" / "raw_screenshots"
    (shots / "aerial_ID").mkdir(parents=True)
    (tmp_path / "20260113_photogrammetry_sheet.csv").write_text(
        "filename,video_time_code,native_focal_length_mm,pixel_dimension,role\n"
        "2026.01.13.08.01,20260113_08_03_00_57,24,0.00878,mother\n"
        "2026.01.13.08.02,20260113_08_03_01_10,24,0.00878,mother\n"
        "2026.01.13.08.03,20260113_08_03_01_10,24,0.00878,calf\n")
    find = lambda name: flight.find(str(shots / name))
    for name in ("2026.01.13.08.01.png", "20260113_08_03_00_57_00035.png", "20260113_08_03.mp4_00_00_57_00035.png"):
        assert (find(name)["pixel"], find(name)["role"]) == (0.00878, "mother")
    assert find("20260113_08_03_01_10_00037.png")["role"] == ""                    # two whales in the same second
    assert find("20260113_08_03_02_00_00039.png") is None
    assert flight.sheet(str(shots / "x.png")) == "20260113_photogrammetry_sheet.csv"
    assert flight.is_aerial_id(str(shots / "aerial_ID" / "2026.01.13.08.01.png"))
    assert not flight.is_aerial_id(str(shots / "2026.01.13.08.01.png"))


def test_old_profiles_get_the_new_quality_check(tmp_path, monkeypatch):
    from imp_app.core import species
    monkeypatch.setattr(species, "folder", str(tmp_path))
    d = species.blank("Spinner dolphin")
    d["quality"] = [{"name": "quality_focus", "title": "Focus", "scores": ["sharp", "slightly blurry", "too blurry to see the edges"]}]
    d.pop("quality_source")
    species.save(d)
    own = species.every()["spinner_dolphin"]
    assert len(own["quality"]) == 7 and own["quality"][0]["title"] == "Camera focus" and "Christiansen" in own["quality_source"]
    d["quality"][0]["scores"] = ["own", "wording", "here"]                             # someone's own is kept
    species.save(d)
    assert species.every()["spinner_dolphin"]["quality"][0]["scores"][0] == "own"


def test_update_versions():
    from imp_app import updates
    assert updates.version_numbers("v0.15.0") == (0, 15, 0)
    assert updates.version_numbers("0.10") == (0, 10, 0)
    assert updates.version_numbers("0.10.0") > updates.version_numbers("0.9.9")
    assert updates.version_numbers("latest") is None
    tag, page = updates.read_release(b'{"tag_name": "v0.16.0", "html_url": "https://github.com/x/y/releases/tag/v0.16.0"}')
    assert tag == "v0.16.0" and page.endswith("v0.16.0")
