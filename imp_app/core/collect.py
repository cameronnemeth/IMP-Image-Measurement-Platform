# =============================================================================
# core/collect.py: finds measured whales in folders, and gathers them to send
# =============================================================================
# Everything that belongs to one whale starts with the same NAME, wherever it
# is in the folder you choose:
#   NAME.png (or jpg, tif)                    the photo
#   NAME.imp (or .whale_morphology)           measured in this app
#   NAME.m.csv + NAME.m-measurements.png      measured in MorphoMetriX
#
# "Export for training" copies them into one folder, with a folder inside for
# each species. "Add to training" (training/add_to_training.py) uses the same
# search. Nothing in the folder you choose is changed.
# =============================================================================

import csv
import json
import os
import re
import shutil
import time
from itertools import product

import numpy as np

from . import files, species

PHOTO = (".png", ".jpg", ".jpeg", ".tif", ".tiff")
EXTRA = r"( ?\(\d+\))?"                                   # "name (1).csv", from downloading twice
ABOUT = "export.json"                                     # marks a folder made by "Export for training"


def _ours(name):
    """The ending if this is one of this app's points files (.imp, or
    .whale_morphology from before 0.13), else ''."""
    return next((e for e in (files.ENDING, ".whale_morphology") if name.lower().endswith(e)), "")


def find_files(folder, skip=""):
    """Every photo and every measurement in a folder, by NAME. skip: the
    training folder itself."""
    photos, app, tables, pictures = {}, {}, {}, {}
    for here, inside, names in os.walk(folder):
        inside[:] = [d for d in inside if os.path.join(here, d) != skip and not re.fullmatch(r"aerial.?id|replaced_measurements|\..*", d, re.I)]
        mine = {n[:-len(_ours(n))] for n in names if _ours(n)}
        for n in names:
            path, (stem, kind) = os.path.join(here, n), os.path.splitext(n)
            if ending := _ours(n):
                app.setdefault(n[:-len(ending)], path)
            elif found := re.fullmatch(rf"(.+?)(\.m)?{EXTRA}\.csv", n, re.I):
                if found[1] not in mine:                                  # this app makes files with the same names
                    tables.setdefault(found[1], []).append(path)
            elif found := re.fullmatch(rf"(.+?)(\.m)?{EXTRA}-measurements{EXTRA}\.png", n, re.I):
                pictures.setdefault(found[1], []).append(path)
            elif kind.lower() in PHOTO and not re.search(r"-measure(d|ments)(_\d+)?$|_distorted$|_aerial_ID$", stem, re.I):
                photos.setdefault(stem, []).append(path)
    # Which picture goes with which .csv is checked later, from what is in them
    morpho = {n: sorted(product(tables[n], pictures[n]), key=lambda p: (len(p[0]) + len(p[1]), p)) for n in tables if n in pictures}
    return photos, app, morpho


def nearest(photos, to):
    """The photo in the same folder, else in measurement_files, else the first."""
    here = os.path.dirname(to)
    return min(photos, key=lambda p: (os.path.dirname(p) != here, os.path.basename(os.path.dirname(p)) != "measurement_files", p))


def all_files(folder, photos_in="", skip=""):
    """find_files(), with the photos from a second folder if they are elsewhere."""
    photos, app, morpho = find_files(folder, skip)
    if photos_in:
        for name, paths in find_files(photos_in, skip)[0].items():
            photos.setdefault(name, paths)
    return photos, app, morpho


def unfinished(data):
    """Why a whale measured in this app can't be used for training, or ""."""
    m = next((m for m in data["measurements"] if m["kind"] == "length" and m["name"] == "TL"), None)
    if not m:
        return "no length called TL"
    if not m.get("widths") or m["widths"]["segments"] != 20:
        return "no widths at every 5%"
    unchecked = np.isin(m["widths"]["state"], ("guess", "model"))[:, :17].sum()       # the last two cross the fluke
    return f"{unchecked} width handles were not checked" if unchecked else ""


def species_in_export(path, usual):
    """The species of a file: the folder it is in says so in an export."""
    here = os.path.dirname(path)
    return os.path.basename(here) if os.path.isfile(os.path.join(os.path.dirname(here), ABOUT)) else usual


def export(folder, to, person, kind, photos_in="", say=lambda done, of: True):
    """Copies a folder's measured whales into one new folder, to send. kind: the
    species of MorphoMetriX files, which don't say. say(done, of) returns False
    to stop. Gives the new folder, how many per species, and what was left out."""
    photos, app, morpho = all_files(folder, photos_in)
    names, roles = sorted(set(app) | set(morpho)), sheet_roles(folder)
    tidy = re.sub(r"[^\w-]+", "_", person).strip("_") or "export"
    home = base = os.path.join(to, f"training_{tidy}_{time.strftime('%Y-%m-%d')}")
    k = 1
    while os.path.exists(home):
        k += 1
        home = f"{base}_{k}"
    count, left, known = {}, [], []
    for i, name in enumerate(names):
        if not say(i, len(names)):
            shutil.rmtree(home, ignore_errors=True)        # only what was just copied
            return None, {}, []
        why, mine, files = "", kind, []
        if name not in photos:
            why = "its photo was not found"
        elif name in app:
            try:
                with open(app[name], encoding="utf-8") as f:
                    data = json.load(f)
                why, mine = unfinished(data), data.get("species", {}).get("id", species.HUMPBACK)
            except (OSError, ValueError, KeyError, TypeError) as error:
                why = f"the file can't be read ({error})"
            base_ = app[name][:-len(_ours(app[name]))]
            files = [app[name]] + [base_ + e for e in (".m.csv", ".m-measurements.png") if os.path.isfile(base_ + e)]
        if why and name in morpho and name in photos or name not in app:
            why, mine, files = ("", kind, list(morpho[name][0])) if name in photos else (why, kind, [])
        if why:
            left.append({"name": name, "reason": why})
            continue
        place = os.path.join(home, mine)
        os.makedirs(place, exist_ok=True)
        photo = nearest(photos[name], files[0])
        for path, new in [(photo, name + os.path.splitext(photo)[1])] + [(f, os.path.basename(f)) for f in files]:
            shutil.copy2(path, os.path.join(place, new))
        count[mine] = count.get(mine, 0) + 1
        known += [{"filename": name, "role": roles[name]}] if roles.get(name) else []
    if count:
        if known:                                          # only who is who: no places or dates
            write_table(os.path.join(home, "photogrammetry_sheet.csv"), ["filename", "role"], known)
        if left:
            write_table(os.path.join(home, "left_out.csv"), ["name", "reason"], left)
        with open(os.path.join(home, ABOUT), "w", encoding="utf-8") as f:
            json.dump({"person": person, "made": time.strftime("%Y-%m-%d %H:%M"), "whales": count}, f, indent=2)
    return home if count else None, count, left


def sheet_roles(folder):
    """Who is who, from every photogrammetry sheet in the folder: NAME -> role."""
    roles = {}
    for here, _, names in os.walk(folder):
        for n in names:
            if re.search(r"photogrammetry_sheet.*\.csv$", n, re.I):
                roles.update({re.sub(r"\.(png|jpe?g|tiff?)$", "", r.get("filename") or "", flags=re.I): (r.get("role") or "").strip().lower()
                              for r in read_table(os.path.join(here, n))})
    return roles


def sheet_which(folder):
    """"Which whale to measure", from every photogrammetry sheet in the folder: NAME -> text."""
    which = {}
    for here, _, names in os.walk(folder):
        for n in names:
            if re.search(r"photogrammetry_sheet.*\.csv$", n, re.I):
                which.update({re.sub(r"\.(png|jpe?g|tiff?)$", "", r.get("filename") or "", flags=re.I):
                              (r.get("which_whale_measure") or "").strip() for r in read_table(os.path.join(here, n))})
    return which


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
