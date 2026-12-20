# =============================================================================
# add_to_training.py: puts measured whales into the training folder
# =============================================================================
# Run this file. It asks for a folder, looks through it and everything inside
# it, and adds every measured whale it finds:
#   - measured in this app:     photo + NAME.whale_morphology
#   - measured in MorphoMetriX: photo + NAME.m.csv + NAME.m-measurements.png
# The files only need the same NAME. They can be in different folders of the
# folder you choose (such as measurement_files and measurement).
#
# Photos are copied. Nothing in the folder you choose is changed or moved.
# Running it again is safe: whales that are already there are skipped. A whale
# measured in both programs is added once, with the points from this app.
#
# In the training folder it makes, for each species:
#   2_train          whales to learn from: the photo, and its points (.json)
#   3_test           the same, for the days in TEST_DAYS. Never trained on
#   4_left_out       left_out.csv: whales that failed a check, and why
#   check_pictures   a small picture of each whale with its points, to look at
#   whale_list.csv   every whale, and where it came from
# =============================================================================

import csv
import hashlib
import json
import os
import re
import shutil
import sys
import time

import cv2
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(HERE)]

import read_morphometrix as mm
from whale_morphology.core import flight, species

TRAINING = r"D:\whale_morphology\training_data"
SPECIES = "humpback"              # for MorphoMetriX files, which don't say
TEST_DAYS = ["20260128"]          # whole days kept apart, to test each new version on

PHOTO = (".png", ".jpg", ".jpeg", ".tif", ".tiff")
LIST = ["name", "day", "use", "group", "role", "measured_in", "length_pixels", "enlarged", "quality_done", "photo_from",
        "points_from", "fingerprint", "added"]


def find_files(folder, skip=""):
    """Every photo and every measurement in a folder, by NAME. skip: the
    training folder itself."""
    photos, app, morpho = {}, {}, {}
    for here, inside, names in os.walk(folder):
        inside[:] = [d for d in inside if os.path.join(here, d) != skip and not re.fullmatch(r"aerial.?id|replaced_measurements|\..*", d, re.I)]
        mine = {n[:-len(".whale_morphology")] for n in names if n.endswith(".whale_morphology")}
        for n in names:
            path, (stem, kind) = os.path.join(here, n), os.path.splitext(n)
            if n.endswith(".whale_morphology"):
                app.setdefault(stem, path)
            elif n.lower().endswith(".m.csv"):
                picture = path[:-4] + "-measurements.png"
                if n[:-6] not in mine and os.path.isfile(picture):        # this app makes files with the same names
                    morpho.setdefault(n[:-6], (path, picture))
            elif kind.lower() in PHOTO and not re.search(r"-measure(d|ments)(_\d+)?$|_distorted$|_aerial_ID$", stem, re.I):
                photos.setdefault(stem, []).append(path)
    return photos, app, morpho


def nearest(photos, to):
    """The photo in the same folder, else in measurement_files, else the first."""
    here = os.path.dirname(to)
    return min(photos, key=lambda p: (os.path.dirname(p) != here, os.path.basename(os.path.dirname(p)) != "measurement_files", p))


def from_app(path, photo):
    """The points of a whale measured in this app."""
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    lengths = [m for m in data["measurements"] if m["kind"] == "length"]
    m = next((m for m in lengths if m["name"] == "TL"), None)
    if not m:
        raise mm.Problem("no length called TL")
    if not m.get("widths") or m["widths"]["segments"] != 20:
        raise mm.Problem("no widths at every 5%")
    state = np.array(m["widths"]["state"])
    unchecked = np.isin(state, ("guess", "model"))[:, :17]                          # the last two cross the fluke
    if unchecked.any():
        raise mm.Problem(f"{unchecked.sum()} width handles were not checked")
    image = mm.open_image(photo)
    if image is None or [image.shape[1], image.shape[0]] != list(data["image_size"]):
        raise mm.Problem("the photo is a different size than when it was measured")
    r, points = m["results"], np.array(m["points"])
    return {"line": np.vstack([points[:1], r["centers"], points[-1:]]), "side_a": np.array(r["side_a"]),
            "side_b": np.array(r["side_b"]), "length": r["size_pixels"], "widths": np.array(r["width_pixels"]),
            "image_size": data["image_size"], "points": points, "hidden": (state == "hidden").tolist(),
            "quality": data.get("quality", {}), "model": (m.get("model") or {}).get("name", ""), "group": m["widths"]["group"],
            "species": data.get("species", {}).get("id", species.HUMPBACK),
            "nares": [{"name": a["name"], "points": a["points"]} for a in data["measurements"] if a["kind"] == "area"]}


def check_picture(photo, whale, path):
    """A small picture of the whale with its points."""
    every = np.vstack([whale["line"], whale["side_a"], whale["side_b"]])
    room = 0.08 * whale["length"]
    x0, y0 = np.maximum(every.min(0) - room, 0).astype(int)
    x1, y1 = (every.max(0) + room).astype(int)
    crop = mm.open_image(photo)[y0:y1, x0:x1]
    f = 1000 / max(crop.shape[:2])
    crop = cv2.resize(crop, None, fx=f, fy=f, interpolation=cv2.INTER_AREA if f < 1 else cv2.INTER_LINEAR)
    at = lambda p: tuple(int(round(v)) for v in (p - [x0, y0]) * f)
    for p, q in zip(whale["line"][:-1], whale["line"][1:]):
        cv2.line(crop, at(p), at(q), (255, 255, 255), 1, cv2.LINE_AA)
    for p in np.vstack([whale["side_a"], whale["side_b"]]):
        cv2.circle(crop, at(p), 4, (29, 1, 208), -1, cv2.LINE_AA)
    for p, color, name in ((whale["line"][0], (130, 151, 0), "rostrum"), (whale["line"][-1], (130, 151, 0), "notch")):
        cv2.circle(crop, at(p), 8, color, 3, cv2.LINE_AA)
        cv2.putText(crop, name, (at(p)[0] + 12, at(p)[1] - 8), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2, cv2.LINE_AA)
    cv2.imencode(".jpg", crop, [cv2.IMWRITE_JPEG_QUALITY, 85])[1].tofile(path)


def read_table(path):
    if not os.path.isfile(path):
        return []
    with open(path, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def write_table(path, columns, rows):
    with open(path + ".tmp", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, columns, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    os.replace(path + ".tmp", path)


def add(folder, training=TRAINING, say=print):
    """Adds a folder's whales. How many were added, skipped and left out."""
    photos, app, morpho = find_files(folder, os.path.normpath(training))
    names = sorted(set(app) | set(morpho))
    say(f"\n{folder}\n{len(names)} measured whales found ({len(app)} in this app, {len(set(morpho) - set(app))} only in MorphoMetriX)")
    count = {"added": 0, "already there": 0, "left out": 0}
    for i, name in enumerate(names, 1):
        tries = [("this app", app[name])] if name in app else []
        tries += [("MorphoMetriX", morpho[name][0])] if name in morpho else []
        whale, why = None, []
        for program, source in tries:
            try:
                if name not in photos:
                    raise mm.Problem("its photo was not found")
                photo = nearest(photos[name], source)
                whale = from_app(source, photo) if program == "this app" else mm.read(morpho[name][1], photo, source)
                break
            except mm.Problem as problem:
                why.append(f"{program}: {problem}")
            except (OSError, ValueError, KeyError, TypeError) as error:
                why.append(f"{program}: the file can't be read ({error})")
        kind = (whale or {}).get("species", SPECIES)
        home = os.path.join(training, kind)
        for part in ("1_put_new_data_here", "2_train", "3_test", "4_left_out", "check_pictures"):
            os.makedirs(os.path.join(home, part), exist_ok=True)
        list_path, left_path = os.path.join(home, "whale_list.csv"), os.path.join(home, "4_left_out", "left_out.csv")
        listed, left = read_table(list_path), [r for r in read_table(left_path) if r["name"] != name]
        if whale is None:
            if not any(r["name"] == name for r in listed):
                write_table(left_path, ["name", "reason", "from"],
                            left + [{"name": name, "reason": "; ".join(why), "from": os.path.dirname(tries[0][1])}])
                count["left out"] += 1
                say(f"{i:4} of {len(names)}  {name}  LEFT OUT  {'; '.join(why)}")
            continue
        with open(photo, "rb") as f:
            fingerprint = hashlib.sha1(f.read()).hexdigest()[:16]
        same = [r for r in listed if r["name"] == name or r["fingerprint"] == fingerprint]
        if same and not (program == "this app" and same[0]["measured_in"] != "this app"):
            count["already there"] += 1
            continue
        found = flight.find(photo) or {}
        role = found.get("role", "")
        group = whale.get("group") or species.group_for(role) or species.group_for(name) or ""     # blank: not known
        day = (re.match(r"(\d{4})\.?(\d\d)\.?(\d\d)", name) or [""])
        day = "".join(day.groups()) if day[0] else ""
        use = "test" if day in TEST_DAYS else "train"
        if same:                                             # now measured in this app: replaces MorphoMetriX's points
            name_there, use = same[0]["name"], same[0]["use"]
            listed = [r for r in listed if r["name"] != name_there]
        place = os.path.join(home, "2_train" if use == "train" else "3_test")
        ending = os.path.splitext(photo)[1].lower()
        shutil.copy2(photo, os.path.join(place, name + ending))
        points = {"name": name, "photo": name + ending, "species": kind, "group": group, "measured_in": program,
                  **{k: (v.round(2).tolist() if isinstance(v, np.ndarray) else v) for k, v in whale.items()
                     if k in ("image_size", "length", "widths", "line", "side_a", "side_b", "points", "hidden", "quality", "nares", "model")}}
        with open(os.path.join(place, name + ".json"), "w", encoding="utf-8") as f:
            json.dump(points, f)
        check_picture(photo, whale, os.path.join(home, "check_pictures", name + ".jpg"))
        listed.append({"name": name, "day": day, "use": use, "group": group, "role": role, "measured_in": program,
                       "length_pixels": round(whale["length"], 2), "enlarged": "yes" if max(whale["image_size"]) > 4000 else "",
                       "quality_done": "yes" if any(whale.get("quality", {}).values()) else "", "photo_from": photo,
                       "points_from": source, "fingerprint": fingerprint, "added": time.strftime("%Y-%m-%d")})
        write_table(list_path, LIST, sorted(listed, key=lambda r: r["name"]))
        write_table(left_path, ["name", "reason", "from"], left)
        count["added"] += 1
        say(f"{i:4} of {len(names)}  {name}  added to {use} ({group or 'group not known'}, {program})")
    say("\nDone: " + ", ".join(f"{n} {what}" for what, n in count.items()))
    return count


def main():
    from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox
    app = QApplication.instance() or QApplication([])
    training = TRAINING if os.path.isdir(TRAINING) else \
        QFileDialog.getExistingDirectory(None, "Where is the training_data folder?")
    start = os.path.dirname(os.path.dirname(training))
    while training:
        folder = QFileDialog.getExistingDirectory(None, "Choose a folder with measured whales", start)
        if not folder:
            break
        app.processEvents()
        n = add(os.path.normpath(folder), training)
        text = f"{n['added']} added\n{n['already there']} already there\n{n['left out']} left out"
        if n["left out"]:
            text += "  (see 4_left_out)"
        if QMessageBox.question(None, "Done", text + "\n\nAdd another folder?") != QMessageBox.Yes:
            break
        start = os.path.dirname(folder)


if __name__ == "__main__":
    main()
