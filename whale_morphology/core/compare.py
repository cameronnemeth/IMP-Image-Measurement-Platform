# =============================================================================
# core/compare.py: this app's measurements against the old MorphoMetriX ones
# =============================================================================
# Only pixels are compared, so camera settings make no difference.
# =============================================================================

import csv
import os

import numpy as np

from . import files
from . import measurements as ms
from .shape import FLUKE


def read_csv(path):
    """The pixel values of a measurement .csv: {name in lower case: value}."""
    values = {}
    with open(path, encoding="utf-8-sig", errors="replace", newline="") as f:
        for row in csv.reader(f):
            if len(row) >= 3 and row[-1].strip().lower() == "pixels":
                try:
                    values[row[0].strip().lower()] = float(row[1])
                except ValueError:
                    pass
    return values


def old_file(image):
    """The MorphoMetriX .csv of an image, or None. Also looks where replaced
    files are kept. A .csv made by this app does not count."""
    base = files.stem(image)
    kept = os.path.join(os.path.dirname(base), files.OLD_FOLDER, os.path.basename(base))
    places = [base + ".m.csv", base + ".csv", kept + ".m.csv", kept + ".csv"]
    return next((p for p in places if os.path.isfile(p) and not files.is_ours(p)), None)


def old_files_in(folder, not_in):
    """Every MorphoMetriX .csv in a folder and the folders inside it, except
    the folder not_in: {image name without its ending, in lower case: path}."""
    found, skip = {}, os.path.normcase(os.path.abspath(not_in))
    for place, _, names in os.walk(folder):
        if os.path.normcase(os.path.abspath(place)) == skip:
            continue
        for name in names:
            path, lower = os.path.join(place, name), name.lower()
            if not lower.endswith(".csv") or files.is_ours(path):
                continue
            if lower.endswith(".m.csv"):
                found[lower[:-6]] = path
            else:
                found.setdefault(lower[:-4], path)
    return found


def compare(m, old):
    """How one measurement differs from the old one with the same name, in
    percent (+ = larger here), or None if there is no match."""
    before, now = old.get(m["name"].strip().lower()), ms.value(m)
    if not before or now <= 0:
        return None
    result = {"name": m["name"], "kind": m["kind"], "old": before, "new": now, "diff": 100 * (now / before - 1),
              "widths": []}
    if m.get("widths"):
        for f, w in zip(ms.fractions(m), ms.widths(m)):
            was = old.get(files.percent_name(m["name"], f).strip().lower())
            if was and f <= FLUKE:                     # the fluke says nothing about the body
                result["widths"].append((f, was, float(w), 100 * (w / was - 1)))
    return result


def folder(images, other=None):
    """Every image measured both ways: a list of (image name, comparison).
    other: a different folder that holds the MorphoMetriX files."""
    rows = []
    elsewhere = old_files_in(other, os.path.dirname(images[0])) if other and images else {}
    for image in images:
        old = elsewhere.get(os.path.basename(files.stem(image)).lower()) if other else old_file(image)
        points = files.find_points(image)
        if not old or not points:
            continue
        try:
            data, before = files.read_points(points), read_csv(old)
            for m in data["measurements"]:
                result = compare(m, before)
                if result:
                    rows.append((os.path.basename(image), result))
        except Exception:                              # a damaged file: skip that image
            continue
    return rows


def apart(old, new):
    """How far apart two measurements are, whichever is larger: (pixels, % of
    the MorphoMetriX one)."""
    return abs(new - old), 100 * abs(new - old) / old


def widths_apart(result):
    """The average of that over every width: (pixels, %), or None without widths."""
    if not result["widths"]:
        return None
    return tuple(float(v) for v in np.mean([apart(old, new) for _, old, new, _ in result["widths"]], axis=0))


def every_measurement(rows):
    """One line for each length, width and area, for the saved .csv."""
    table = [["Image", "Measurement", "MorphoMetriX_px", "This_app_px", "Absolute_difference_px",
              "Absolute_difference_percent"]]
    for image, r in rows:
        for name, old, new in [(r["name"], r["old"], r["new"])] + [
                (files.percent_name(r["name"], f), old, new) for f, old, new, _ in r["widths"]]:
            px, percent = apart(old, new)
            table.append([image, name, f"{old:.2f}", f"{new:.2f}", f"{px:.2f}", f"{percent:.2f}"])
    return table
