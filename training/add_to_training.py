# =============================================================================
# add_to_training.py: puts measured whales into the training folder
# =============================================================================
# Run this file. It asks for a folder, looks through it and everything inside
# it, and adds every measured whale it finds:
#   - measured in this app:     photo + NAME.imp (.whale_morphology before 0.13)
#   - measured in MorphoMetriX: photo + NAME.m.csv + NAME.m-measurements.png
# The files only need the same NAME. They can be in different folders of the
# folder you choose (such as measurement_files and measurement).
#
# Photos are copied. Nothing in the folder you choose is changed or moved.
# Running it again is safe: whales that are already there are skipped. A whale
# measured in both programs is added once, with the points from this app. The
# photos themselves are compared too: a copy with another name, another size or
# another file type is left out if the same whale was measured in it.
#
# In the training folder it makes, for each species:
#   2_train          whales to learn from: the photo, and its points (.json)
#   3_test           the same, for TEST_DAYS and TEST_FLIGHTS. Never trained on
#   4_left_out       left_out.csv: whales that failed a check, and why
#   check_pictures   a small picture of each whale with its points, to look at
#   whale_list.csv   every whale, and where it came from
#
# Photos that are in model_performance are never added (held.py).
# =============================================================================

import argparse
import glob
import hashlib
import json
import os
import re
import shutil
import sys
import time
from concurrent.futures import ThreadPoolExecutor

import cv2
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(HERE)]

import read_morphometrix as mm
from held import OTHER_PHOTO, SAME_PHOTO, Held, flight_of, seen_as
from imp_app.core import collect, flight, species
from imp_app.core.collect import nearest, read_table, sheet_roles, write_table

TRAINING = r"D:\whale_morphology\training_data"
SPECIES = "humpback"              # for MorphoMetriX files, which don't say
TEST_DAYS = ["20260119", "20260128"]    # whole days kept apart, to test each new version on
# Whole flights kept apart too, picked at random from each day (Dec 19, 2026). Never
# single photos: the same whales can be in several photos of a flight.
TEST_FLIGHTS = ["2026.01.08.07", "2026.01.09.02", "2026.01.09.03", "2026.01.09.06", "2026.01.09.12", "2026.01.10.09",
                "2026.01.10.14", "2026.01.11.05", "2026.01.17.05", "2026.01.17.08", "2026.01.18.01", "2026.01.18.04",
                "2026.01.18.12", "2026.01.20.05", "2026.01.20.06", "2026.01.20.13", "2026.01.20.14"]

LIST = ["name", "day", "use", "group", "role", "measured_in", "length_pixels", "enlarged", "quality_done", "photo_from",
        "points_from", "picture_from", "fingerprint", "added"]


def from_app(path, photo):
    """The points of a whale measured in this app."""
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    if why := collect.unfinished(data):
        raise mm.Problem(why)
    m = next(m for m in data["measurements"] if m["kind"] == "length" and m["name"] == "TL")
    state = np.array(m["widths"]["state"])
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


def looks_of(home, listed):
    """The tiny copy of every photo already there, and where its whale is. Made
    once, then kept in looks.npz."""
    path = os.path.join(home, "looks.npz")
    if home not in _looks:
        _looks[home] = {k: v for k, v in np.load(path).items()} if os.path.isfile(path) else {}
    looks, new = _looks[home], False
    for r in listed:
        if r["name"] not in looks:
            place = os.path.join(home, "2_train" if r["use"] == "train" else "3_test")
            with open(os.path.join(place, r["name"] + ".json"), encoding="utf-8") as f:
                d = json.load(f)
            looks[r["name"]] = np.r_[seen_as(mm.open_image(os.path.join(place, d["photo"]))).ravel(), _place(d)]
            new = True
    if new:
        np.savez_compressed(path, **looks)
    return {r["name"]: looks[r["name"]] for r in listed}


_looks = {}


def _place(whale):
    """Rostrum and notch, as a share of the photo's width."""
    return np.array(whale["line"], float)[[0, -1]].ravel() / whale["image_size"][0]


def differs(path, whale):
    """Were the points changed since they were added?"""
    with open(path, encoding="utf-8") as f:
        old = json.load(f)
    return any(np.shape(old[k]) != np.shape(whale[k]) or np.abs(np.array(old[k]) - whale[k]).max() > 0.02
               for k in ("line", "side_a", "side_b")) or old.get("group") != whale.get("group")


def same_whale(looks, look, whale):
    """The name of the same whale in the same photo, or None. Another whale in
    the same photo is not a repeat."""
    for name, old in looks.items():
        if np.abs(old[:-4] - look.ravel().astype(float)).mean() < SAME_PHOTO and np.abs(old[-4:] - _place(whale)).max() < 0.02:
            return name
    return None


def save(home, use, whale, about):
    """Writes a whale's points, and its check picture. The photo is there already."""
    place = os.path.join(home, "2_train" if use == "train" else "3_test")
    points = {**about, **{k: (v.round(2).tolist() if isinstance(v, np.ndarray) else v) for k, v in whale.items()
                          if k in ("image_size", "length", "widths", "line", "side_a", "side_b", "points", "hidden", "quality",
                                   "nares", "model", "turned")}}
    if about["measured_in"] == "MorphoMetriX":
        points["reader"] = mm.READER
    with open(os.path.join(place, about["name"] + ".json"), "w", encoding="utf-8") as f:
        json.dump(points, f)
    check_picture(os.path.join(place, about["photo"]), whale, os.path.join(home, "check_pictures", about["name"] + ".jpg"))


def read_again(training=TRAINING, say=print):
    """Reads MorphoMetriX whales again that were added before the reader got
    better. They stay where they are (train or test). How many, and which moved."""
    again, moved, missing, turned = [], [], [], []
    for path in glob.glob(os.path.join(glob.escape(training), "*", "whale_list.csv")):
        home = os.path.dirname(path)
        for r in read_table(path):
            place = os.path.join(home, "2_train" if r["use"] == "train" else "3_test", r["name"] + ".json")
            if r["measured_in"] == "MorphoMetriX" and os.path.isfile(place):
                with open(place, encoding="utf-8") as f:
                    old = json.load(f)
                if old.get("reader", 1) < mm.READER:
                    again.append((home, r, old))

    def one(job):
        home, r, old = job
        photo = os.path.join(home, "2_train" if r["use"] == "train" else "3_test", old["photo"])
        picture = r.get("picture_from") or r["points_from"][:-4] + "-measurements.png"
        try:
            whale = mm.read(picture, photo, r["points_from"])
        except (mm.Problem, OSError, ValueError, cv2.error) as problem:
            return missing.append(f"{r['name']} ({problem})")
        save(home, r["use"], whale, {k: old[k] for k in ("name", "photo", "species", "group", "measured_in")})
        if whale["turned"] and not old.get("turned"):
            return turned.append(r["name"])
        far = np.hypot(*(whale["line"] - np.array(old["line"])).T)[[0, -1]].max() / old["length"] * 100
        if far > 0.5:
            moved.append(f"{r['name']} ({far:.1f}% of its length)")

    if again:
        say(f"Reading {len(again)} MorphoMetriX whales again, because the reader got better. This takes a few minutes...")
        with ThreadPoolExecutor(6) as workers:
            list(workers.map(one, again))
        say(f"Done. Rostrum or notch moved in {len(moved)}: {', '.join(sorted(moved)) or 'none'}")
        if turned:
            say(f"Measured from tail to head, now turned around: {', '.join(sorted(turned))}")
        if missing:
            say(f"Kept as they were, because they couldn't be read again: {', '.join(sorted(missing))}")
    return {"again": len(again), "moved": len(moved), "kept": len(missing)}


def add(folder, training=TRAINING, say=print, photos_in="", usual=SPECIES):
    """Adds a folder's whales. How many were added, skipped and left out.
    photos_in: where the photos are, if not in the folder. usual: the species of
    MorphoMetriX files, which don't say."""
    photos, app, morpho = collect.all_files(folder, photos_in, os.path.normpath(training))
    names = sorted(set(app) | set(morpho))
    say(f"\n{folder}\n{len(names)} measured whales found ({len(app)} in this app, {len(set(morpho) - set(app))} only in MorphoMetriX)")
    count, roles = {"added": 0, "updated": 0, "already there": 0, "repeats": 0, "left out": 0}, sheet_roles(folder)
    held = Held(training)
    for i, name in enumerate(names, 1):
        tries = [("this app", app[name])] if name in app else []
        tries += [("MorphoMetriX", pair) for pair in morpho.get(name, [])]
        whale, why, picture = None, [], ""
        usual_here = collect.species_in_export(app.get(name) or morpho[name][0][0], usual)
        if name not in app and any(r["name"] == name and r["points_from"] in [c for c, _ in morpho[name]]
                                   for r in read_table(os.path.join(training, usual_here, "whale_list.csv"))):
            count["already there"] += 1                      # the very same file: no need to read it again
            continue
        for program, source in tries:
            try:
                if name not in photos:
                    raise mm.Problem("its photo was not found")
                if program == "this app":
                    photo = nearest(photos[name], source)
                    whale = from_app(source, photo)
                else:
                    source, picture = source
                    photo = nearest(photos[name], source)
                    whale = mm.read(picture, photo, source, usual_here == species.HUMPBACK)
                break
            except mm.Problem as problem:
                why += [f"{program}: {problem}"] * (f"{program}: {problem}" not in why)
            except (OSError, ValueError, KeyError, TypeError) as error:
                why.append(f"{program}: the file can't be read ({error})")
        kind = (whale or {}).get("species", usual_here)
        home = os.path.join(training, kind)
        for part in ("1_put_new_data_here", "2_train", "3_test", "4_left_out", "check_pictures"):
            os.makedirs(os.path.join(home, part), exist_ok=True)
        list_path, left_path = os.path.join(home, "whale_list.csv"), os.path.join(home, "4_left_out", "left_out.csv")
        listed, left = read_table(list_path), [r for r in read_table(left_path) if r["name"] != name]
        if whale is None:
            if not any(r["name"] == name for r in listed):
                write_table(left_path, ["name", "reason", "from"],
                            left + [{"name": name, "reason": "; ".join(why), "from": os.path.dirname(app.get(name) or morpho[name][0][0])}])
                count["left out"] += 1
                say(f"{i:4} of {len(names)}  {name}  LEFT OUT  {'; '.join(why)}")
            continue
        with open(photo, "rb") as f:
            fingerprint = hashlib.sha1(f.read()).hexdigest()[:16]
        there = {r["name"] for r in listed if r["fingerprint"] == fingerprint}
        look = seen_as(mm.open_image(photo))
        if (name, look) in held:
            count["kept for testing"] = count.get("kept for testing", 0) + 1
            say(f"{i:4} of {len(names)}  {name}  NOT ADDED: it is in model_performance, so the model must never learn from it")
            continue
        looks = looks_of(home, listed)
        there = {n for n in there if np.abs(looks[n][-4:] - _place(whale)).max() < 0.02}         # another whale in it is not a repeat
        same = [r for r in listed if r["name"] == name] or [r for r in listed if r["name"] in there]
        first = name
        if same and same[0]["fingerprint"] != fingerprint and \
                np.abs(looks[same[0]["name"]][:-4] - look.ravel().astype(float)).mean() > OTHER_PHOTO:
            # Another photo that happens to have the same name, such as from another lab
            same = [r for r in listed if r["name"] in there]
            k = 2
            while not same and any(r["name"] == f"{name}_{k}" for r in listed):
                k += 1
            first = same[0]["name"] if same else f"{name}_{k}"
        if same:
            mine, before = program == "this app", same[0]["measured_in"] == "this app"
            changed = mine and before and os.path.normcase(same[0]["points_from"]) == os.path.normcase(source) and \
                differs(os.path.join(home, "2_train" if same[0]["use"] == "train" else "3_test", same[0]["name"] + ".json"), whale)
            if not (mine and not before or changed):
                count["already there"] += 1
                continue
        twin = same_whale(looks, look, whale)
        if twin and not same:
            count["repeats"] += 1
            say(f"{i:4} of {len(names)}  {name}  REPEAT of {twin}")
            continue
        role = (flight.find(photo) or {}).get("role", "") or roles.get(name, "")
        group = whale.get("group") or species.group_for(role) or species.group_for(name) or ""     # blank: not known
        day = (re.match(r"(\d{4})\.?(\d\d)\.?(\d\d)", name) or [""])
        day = "".join(day.groups()) if day[0] else ""
        use = "test" if day in TEST_DAYS or name.rsplit(".", 1)[0] in TEST_FLIGHTS or flight_of(name) in held.flights else "train"
        if same:                                             # measured again in this app: replaces the points there
            first, use = same[0]["name"], same[0]["use"]
            listed = [r for r in listed if r["name"] != first]
        _looks[home][first] = np.r_[look.ravel(), _place(whale)]
        name = first
        place = os.path.join(home, "2_train" if use == "train" else "3_test")
        ending = os.path.splitext(photo)[1].lower()
        shutil.copy2(photo, os.path.join(place, name + ending))
        save(home, use, whale, {"name": name, "photo": name + ending, "species": kind, "group": group, "measured_in": program})
        listed.append({"name": name, "day": day, "use": use, "group": group, "role": role, "measured_in": program,
                       "length_pixels": round(whale["length"], 2), "enlarged": "yes" if max(whale["image_size"]) > 4000 else "",
                       "quality_done": "yes" if any(whale.get("quality", {}).values()) else "", "photo_from": photo,
                       "points_from": source, "picture_from": picture, "fingerprint": fingerprint, "added": time.strftime("%Y-%m-%d")})
        write_table(list_path, LIST, sorted(listed, key=lambda r: r["name"]))
        write_table(left_path, ["name", "reason", "from"], left)
        count["updated" if same else "added"] += 1
        say(f"{i:4} of {len(names)}  {name}  {'updated in' if same else 'added to'} {kind}, {use} ({group or 'group not known'}, {program})"
            + ("  MEASURED FROM TAIL TO HEAD: turned around" if whale.get("turned") else ""))
    for home, looks in _looks.items():
        np.savez_compressed(os.path.join(home, "looks.npz"), **looks)
    say("\nDone: " + ", ".join(f"{n} {what}" for what, n in count.items()))
    return count


def main():
    ask = argparse.ArgumentParser()
    ask.add_argument("--folder", help="add this folder, without asking anything (the button in the app)")
    ask.add_argument("--photos", default="", help="where the photos are, if not in the folder")
    ask.add_argument("--species", default=SPECIES, help="for MorphoMetriX files")
    ask.add_argument("--training", default=TRAINING)
    a = ask.parse_args()
    if a.folder:
        say = lambda text: print(text, flush=True)
        read_again(a.training, say)
        add(os.path.normpath(a.folder), a.training, say, a.photos, a.species)
        return
    from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox
    app = QApplication.instance() or QApplication([])
    training = TRAINING if os.path.isdir(TRAINING) else \
        QFileDialog.getExistingDirectory(None, "Where is the training_data folder?")
    if training:
        read_again(training)
    start = os.path.dirname(os.path.dirname(training))
    while training:
        folder = QFileDialog.getExistingDirectory(None, "Choose a folder with measured whales", start)
        if not folder:
            break
        app.processEvents()
        n = add(os.path.normpath(folder), training)
        text = f"{n['added']} added\n{n['updated']} updated\n{n['already there']} already there\n{n['repeats']} repeats\n{n['left out']} left out"
        if n["left out"]:
            text += "  (see 4_left_out)"
        if QMessageBox.question(None, "Done", text + "\n\nAdd another folder?") != QMessageBox.Yes:
            break
        start = os.path.dirname(folder)


if __name__ == "__main__":
    main()
