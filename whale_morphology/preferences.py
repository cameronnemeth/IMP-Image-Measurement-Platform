# =============================================================================
# preferences.py: what the app remembers on your computer (not your data)
# =============================================================================
# Kept in a small text file that you never need to open:
#   Windows: C:\Users\<you>\AppData\Roaming\whale_morphology\whale_morphology.ini
#   Mac:     ~/.config/whale_morphology/whale_morphology.ini
# learned_shapes.json, in the same folder, holds the body shapes learned from
# whales you have corrected (see core/shape.py).
# =============================================================================

import copy
import json
import os

from PySide6.QtCore import QSettings

from . import APP_NAME

# How things are drawn on the image. Change any of it in the Preferences tab.
# White handles are guesses and red ones you placed. Teal (dashed) is for
# hidden edges, which are usually under white foam.
STYLE = {
    "line": {"color": "#FFFFFF", "thickness": 2.0, "opacity": 100,
             "shape": "Open circle", "center": "None", "size": 7, "points": "#FFFFFF"},
    "widths": {"shape": "Open circle", "center": "None", "size": 8, "thickness": 2.0, "opacity": 100,
               "guess": "#FFFFFF", "placed": "#D01317", "hidden": "#009782",
               "cross": True, "cross_color": "#FFFFFF", "cross_opacity": 45, "contour": False},
    "area": {"color": "#D01317", "thickness": 1.5, "opacity": 100, "shape": "Dot", "size": 3,
             "shade": "#D01317", "shade_opacity": 25},
    "all": {"outline": True, "labels": True, "label_size": 13},
}
# Used when an image's own camera settings can't be found: the Astro, the most
# common drone, with APS-C on (with it off, the pixel size is 0.00878)
ASTRO = {"focal": 24.0, "pixel": 0.00575}
DETAILS = {"id": "0000", **ASTRO, "altitude": 0.0, "notes": ""}


def _store():
    return QSettings(QSettings.IniFormat, QSettings.UserScope, APP_NAME, APP_NAME)


def learned_file():
    return os.path.join(os.path.dirname(_store().fileName()), "learned_shapes.json")


def get(name, default=None):
    """A saved value, read back as the same kind of thing as default."""
    text = _store().value(name, None)
    if text is None:
        return default
    try:
        value = json.loads(text)
    except (TypeError, ValueError):
        return default
    return value if default is None or isinstance(value, type(default)) else default


def put(name, value):
    _store().setValue(name, json.dumps(value))


def style():
    """The default style with your saved changes on top."""
    result, saved = copy.deepcopy(STYLE), get("style", {})
    if saved and "center" not in saved.get("widths", {}):        # saved by 0.1.0: handles now start open
        saved.get("widths", {}).pop("shape", None)
    if get("colors", 0) < 2:                                     # 0.6.0: no more yellow, unless you pick it again
        for values in saved.values():
            for key in [k for k, v in values.items() if str(v).upper() == "#FFEE46"]:
                values.pop(key)
        if str(saved.get("widths", {}).get("hidden")).upper() in ("#FF9D5C", "#D01317"):     # red now means placed
            saved["widths"].pop("hidden")
        if saved:
            put("style", saved)
        put("colors", 2)
    for part, values in result.items():
        for key in values:
            new = saved.get(part, {}).get(key)
            if new is not None:
                values[key] = new
    return result


def window_geometry():
    return _store().value("window_geometry")


def set_window_geometry(geometry):
    _store().setValue("window_geometry", geometry)
