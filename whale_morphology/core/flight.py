# =============================================================================
# core/flight.py: finds an image's camera settings in the lab's own files
# =============================================================================
# The focal length and pixel size depend on the drone and its settings, so
# they are looked up for each image, in this order:
#   1. a ..._photogrammetry_sheet.csv (made by the Astro photogrammetry
#      script): the row whose filename is this image, or whose video_time_code
#      is, for photos not renamed yet. It also says which whale to measure,
#      and whether it is a calf.
#   2. video_metadata_<date>.csv (made by the Astro post-processing script):
#      the row of the video this image came from.
#   3. <video>_video_log.xlsx: only the Mavic workflow makes one, so the fixed
#      Mavic values below are used (the same as in NaresPhotogrammetry.R).
# It looks in the image's folder, then in the folders above it, and in any
# FlightFiles folder beside them. Nothing is ever guessed: if none of these
# fit, the app says so.
#
# Pixel size is written exactly as the sheet has it. A photo that was enlarged
# when it was extracted still needs the usual correction afterwards.
# =============================================================================

import csv
import glob
import os
import re

MAVIC = {"camera": "Mavic, 3x camera", "focal": 19.35, "pixel": 0.0023}
LEVELS = 5                  # how many folders up to look
_cache = {}


def _rows(path):
    """A .csv as a list of dictionaries (read again only if it changed)."""
    key = (path, os.path.getmtime(path))
    if key not in _cache:
        with open(path, encoding="utf-8-sig", errors="replace", newline="") as f:
            _cache[key] = list(csv.DictReader(f))
    return _cache[key]


def _number(text):
    try:
        value = float(text)
    except (TypeError, ValueError):
        return None
    return value if 0 < value < 10000 else None


def _text(row, name):
    value = (row.get(name) or "").strip()
    return "" if value.upper() == "NA" else value


def _bare(name):
    """A name without its file ending, for comparing."""
    return re.sub(r"\.(png|jpe?g|tiff?|bmp|mp4|mov)$", "", (name or "").strip(), flags=re.I).lower()


def _settings(row, path):
    focal, pixel = _number(row.get("native_focal_length_mm")), _number(row.get("pixel_dimension"))
    if focal is None or pixel is None:
        return None
    return {"focal": focal, "pixel": pixel, "source": os.path.basename(path),
            "camera": ", ".join(filter(None, (_text(row, "camera"), _text(row, "format_setting"))))}


def _time_code(name):
    """20260113_01_01_00_34 from 20260113_01_01_00_34_00001, or from the name
    VLC gives it (20260113_01_01.mp4_00_00_34_00001). '' for other names."""
    m = re.match(r"(\d{8}_\d+_\d+)(?:\.(?:mp4|mov)_\d\d)?_(\d\d_\d\d)(?:_\d{5})?$", name)
    return f"{m[1]}_{m[2]}" if m else ""


def _places(image):
    """The image's folder and the ones above it, nearest first."""
    folder, places = os.path.dirname(os.path.abspath(image)), []
    for _ in range(LEVELS):
        places.append(folder)
        if os.path.dirname(folder) == folder:
            break
        folder = os.path.dirname(folder)
    return places


def _sheets(image):
    return [path for place in _places(image)
            for path in sorted(glob.glob(os.path.join(glob.escape(place), "*photogrammetry_sheet*.csv")))]


def sheet(image):
    """The name of the nearest photogrammetry sheet, or ''."""
    return next((os.path.basename(path) for path in _sheets(image)), "")


def is_aerial_id(image):
    """A headshot from the aerial_ID folder. These have the same names as the
    photos to measure. Only where there is a sheet."""
    folder = os.path.basename(os.path.dirname(os.path.abspath(image)))
    return (re.sub(r"[^a-z]", "", folder.lower()) == "aerialid" or _bare(os.path.basename(image)).endswith("_aerial_id")) \
        and bool(_sheets(image))


def find(image):
    """A dictionary with focal, pixel, camera and source (and role and which,
    if known), or None."""
    name = _bare(os.path.basename(image))
    video, code, places = re.match(r"\d{8}_\d+_\d+", name), _time_code(name), _places(image)
    for path in _sheets(image):
        try:
            rows = [r for r in _rows(path) if _bare(r.get("filename")) == name] or \
                   [r for r in _rows(path) if code and _bare(r.get("video_time_code")) == code]
        except (OSError, csv.Error):
            continue
        found = rows and _settings(rows[0], path)
        if found and all(_settings(r, path) == found for r in rows):
            one = len(rows) == 1                         # two whales in the same second: can't tell which
            return {**found, "role": _text(rows[0], "role").lower() if one else "",
                    "which": _text(rows[0], "which_whale_measure") if one else ""}
    if video:
        for place in places:
            for here in (place, os.path.join(place, "FlightFiles")):
                for path in sorted(glob.glob(os.path.join(glob.escape(here), "video_metadata*.csv"))):
                    try:
                        row = next((r for r in _rows(path) if _bare(r.get("video_name")) == video[0]), None)
                    except (OSError, csv.Error):
                        continue
                    found = row and _settings(row, path)
                    if found:
                        return found
                log = os.path.join(here, video[0] + "_video_log.xlsx")
                if os.path.isfile(log):
                    return {**MAVIC, "source": os.path.basename(log)}
    return None
