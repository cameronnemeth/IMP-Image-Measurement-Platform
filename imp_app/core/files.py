# =============================================================================
# core/files.py: what is read and written next to each image
# =============================================================================
# For an image called NAME.png, saving makes three files in the same folder:
#   NAME.m.csv                the measurements, named and laid out exactly like
#                             the lab's MorphoMetriX ones, so existing scripts
#                             can read them
#   NAME.m-measurements.png   the full-size image with the lines drawn on it
#   NAME.imp                  every point, so it can be reopened and changed
#                             (NAME.whale_morphology before version 0.13):
#                             double-click it. (A text file in JSON format,
#                             and what a trained AI would learn from later)
#
# Versions before 0.5 named them NAME.csv, NAME-measurements.png and
# NAME-points.json. Those still open.
#
# Nothing is ever replaced without asking (main_window.py asks). When a file
# from MorphoMetriX is replaced, the old one is moved to a subfolder called
# replaced_measurements, because its picture is the only record of where the
# points were.
# =============================================================================

import csv
import io
import json
import os
import re
import shutil
import time

from .. import APP_NAME

IMAGE_TYPES = (".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp")
OLD_FOLDER = "replaced_measurements"
ENDING = "." + APP_NAME.lower()    # of the points file: .imp
LEGACY = ".whale_morphology"       # this app's points files before 0.13: replaced by .imp when saved again
OLD_ENDINGS = (LEGACY, "-points.json")    # of points files from earlier versions: they still open


def stem(image):
    """The image's path without .png (dots inside the name are kept)."""
    return os.path.splitext(image)[0]


def output_paths(base):
    return {"csv": base + ".m.csv", "picture": base + ".m-measurements.png", "points": base + ENDING}


def old_paths(base):
    """The names used before 0.5, and by MorphoMetriX without the .m"""
    return [base + ".csv", base + "-measurements.png", base + "-points.json"]


def own_files(base):
    """This app's files of an image, with the points file under its old name."""
    return [*output_paths(base).values(), base + LEGACY]


def natural(name):
    """Sorts image 2 before image 10."""
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", name)]


def is_distorted(image):
    """Mavic images that still need undistorting in AragoJ."""
    return re.search(r"_distorted(_u)?$", stem(image), re.I) is not None


def list_images(folder):
    """The images in a folder that can be measured: not the pictures made by
    measuring, and not distorted Mavic images."""
    found = [f for f in os.listdir(folder) if f.lower().endswith(IMAGE_TYPES)
             and not f.startswith(".")
             and not re.search(r"-measure(d|ments)(_\d+)?$", stem(f), re.I)]
    return [os.path.join(folder, f) for f in sorted(found, key=natural) if not is_distorted(f)]


def find_points(image):
    """The saved points of an image, or None. If only copies were saved
    (Keep both), the newest copy."""
    base = stem(image)
    for ending in (ENDING, *OLD_ENDINGS):
        if os.path.isfile(base + ending):
            return base + ending
    copies, n = [], 2
    while existing(f"{base}_{n}") and not _is_image(f"{base}_{n}"):
        if os.path.isfile(f"{base}_{n}{ENDING}"):
            copies.append(f"{base}_{n}{ENDING}")
        n += 1
    return copies[-1] if copies else None


def points_base(path):
    """Where the files saved with a points file are: its path without the ending."""
    return next(path[:-len(e)] for e in (ENDING, *OLD_ENDINGS) if path.lower().endswith(e))


def image_of(points):
    """The photo a points file belongs to (in the same folder), or None."""
    try:
        name = os.path.basename(read_points(points)["image"])
    except (ValueError, KeyError, TypeError, OSError):
        name = ""
    path = os.path.join(os.path.dirname(points), name)
    if name and os.path.isfile(path):
        return path
    return next((points_base(points) + t for t in IMAGE_TYPES if os.path.isfile(points_base(points) + t)), None)


def _is_image(base):
    return any(os.path.exists(base + t) for t in IMAGE_TYPES)


def status(image):
    """'' (not measured), 'app' (measured here: can be reopened), 'unchecked'
    (measured by the model, or saved with guesses, and nobody checked it yet)
    or 'csv' (a .csv from MorphoMetriX or elsewhere)."""
    base, points = stem(image), find_points(image)
    if points:
        kept = points_base(points)
        if os.path.isfile(kept + ".m.csv") or os.path.isfile(kept + ".csv"):
            from . import measurements
            try:
                return "unchecked" if measurements.unchecked(read_points(points)) else "app"
            except (OSError, ValueError, KeyError, TypeError, IndexError):
                return "app"
    return "csv" if os.path.isfile(base + ".m.csv") or os.path.isfile(base + ".csv") else ""


def existing(base):
    """Measurement files that already exist, including ones with older names."""
    return [p for p in [*output_paths(base).values(), *old_paths(base), base + LEGACY] if os.path.exists(p)]


def is_ours(csv_path):
    """Was this .csv saved by this app? Then its points are next to it."""
    if csv_path.lower().endswith(".m.csv"):
        return os.path.exists(csv_path[:-6] + ENDING) or os.path.exists(csv_path[:-6] + LEGACY)
    return any(os.path.exists(csv_path[:-4] + e) for e in OLD_ENDINGS)


def free_base(base):
    """Where a copy can go: NAME_2, NAME_3..., the first one not used yet."""
    n = 2
    while existing(f"{base}_{n}") or _is_image(f"{base}_{n}"):
        n += 1
    return f"{base}_{n}"


def percent_name(name, fraction):
    return f"{name}_w{fraction * 100:.1f}"           # e.g. TL_w5.0


def csv_text(image, details, results, extra=()):
    """The .csv's contents. results: a list of (name, pixels, 'length' or
    'area'), in order. Layout: who processed it, details, then every result
    in meters, then every result in pixels, then extra rows (the quality
    scores)."""
    focal, altitude = float(details["focal"]), float(details["altitude"])
    pixel = float(details["pixel"])
    m = pixel * altitude / focal if focal else 0.0   # meters per pixel (0 when altitude is 0)
    out = io.StringIO()
    w = csv.writer(out)                              # Windows line ends, as MorphoMetriX writes
    w.writerows([
        ["Object", "Value", "Value_unit"],
        ["Processed by", details.get("processed_by", ""), "Metadata"],
        ["Image ID", details["id"], "Metadata"],
        ["Image Path", image.replace("\\", "/"), "Metadata"],
        ["Focal Length", focal, "Metadata"],
        ["Altitude", altitude, "Metadata"],
        ["Pixel Dimension", pixel, "Metadata"],
        ["Mirror Side", "None", "Metadata"],
        ["Notes", details["notes"], "Metadata"]])
    for name, value, kind in results:
        if kind == "area":
            w.writerow([name, f"{value * m ** 2:.2f}", "Square Meters"])
        else:
            w.writerow([name, f"{value * m:.2f}", "Meters"])
    for name, value, _ in results:
        w.writerow([name, f"{value:.2f}", "Pixels"])
    w.writerows(extra)
    return out.getvalue()


def write_text(path, text):
    """Writes to a temporary file first, so a failed save never leaves half a
    file behind."""
    temporary = path + ".tmp"
    try:
        with open(temporary, "w", encoding="utf-8", newline="") as f:
            f.write(text)
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.remove(temporary)


def set_aside(base):
    """Moves files this save would replace or leave out of date to
    replaced_measurements: MorphoMetriX's, and any with older names. Files
    this app saved under the same names are simply replaced."""
    paths, old = output_paths(base), old_paths(base)
    if os.path.exists(base + LEGACY):                     # saved before 0.13: the same app's file, now .imp
        os.remove(base + LEGACY)
    elif not os.path.exists(paths["points"]):
        old += [paths["csv"], paths["picture"]]
    moved = []
    for path in old:
        if os.path.exists(path):
            folder = os.path.join(os.path.dirname(base), OLD_FOLDER)
            os.makedirs(folder, exist_ok=True)
            name, kind = os.path.splitext(os.path.basename(path))
            new = os.path.join(folder, name + kind)
            if os.path.exists(new):
                new = os.path.join(folder, f"{name}_{time.strftime('%Y%m%d_%H%M%S')}{kind}")
            shutil.move(path, new)
            moved.append(new)
    return moved


def read_points(path):
    """A points file's contents. Raises ValueError if it is damaged."""
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data, dict) or "measurements" not in data:
        raise ValueError("not a points file")
    return data
