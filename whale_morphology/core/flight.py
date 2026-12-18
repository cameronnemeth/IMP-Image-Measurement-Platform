# =============================================================================
# core/flight.py: finds an image's camera settings in the lab's own files
# =============================================================================
# The focal length and pixel size depend on the drone and its settings, so
# they are looked up for each image, in this order:
#   1. a ..._photogrammetry_sheet.csv (made by the Astro photogrammetry
#      script): the row whose filename is this image. It also says which whale
#      to measure, and whether it is a calf.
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


def find(image):
    """A dictionary with focal, pixel, camera and source (and role and which,
    if known), or None."""
    name = _bare(os.path.basename(image))
    video = re.match(r"\d{8}_\d+_\d+", name)
    folder, places = os.path.dirname(os.path.abspath(image)), []
    for _ in range(LEVELS):
        places.append(folder)
        if os.path.dirname(folder) == folder:
            break
        folder = os.path.dirname(folder)
    for place in places:
        for path in sorted(glob.glob(os.path.join(glob.escape(place), "*photogrammetry_sheet*.csv"))):
            try:
                row = next((r for r in _rows(path) if _bare(r.get("filename")) == name), None)
            except (OSError, csv.Error):
                continue
            found = row and _settings(row, path)
            if found:
                return {**found, "role": _text(row, "role").lower(), "which": _text(row, "which_whale_measure")}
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
