# =============================================================================
# preferences.py: what the app remembers on your computer (not your data)
# =============================================================================
# Kept in a small text file that you never need to open:
#   Windows: C:\Users\<you>\AppData\Roaming\IMP\IMP.ini
#   Mac:     ~/.config/IMP/IMP.ini
# (whale_morphology.ini before 0.13: copied over the first time)
# learned_shapes.json, in the same folder, held body shapes learned on this
# computer before 1.0.3. The app no longer reads it.
# =============================================================================

import copy
import json
import os

from PySide6.QtCore import QSettings

from . import APP_NAME, OLD_NAME
from .core import species

# How things are drawn on the image. Change any of it in the Preferences tab.
# White handles are guesses and red ones you placed. Teal (dashed) is for
# hidden edges, which are usually under white foam.
STYLE = {
    "line": {"color": "#FFFFFF", "thickness": 2.0, "opacity": 100,
             "shape": "Open circle", "center": "None", "center_opacity": 100, "size": 7, "points": "#FFFFFF"},
    "widths": {"shape": "Open circle", "center": "None", "center_opacity": 100, "size": 8, "thickness": 2.0, "opacity": 100,
               "guess": "#FFFFFF", "placed": "#D01317", "hidden": "#009782",
               "cross": True, "cross_color": "#FFFFFF", "cross_opacity": 45, "contour": False},
    "area": {"color": "#D01317", "thickness": 1.5, "opacity": 100, "shape": "Dot", "size": 3,
             "shade": "#D01317", "shade_opacity": 25},
    "all": {"outline": True, "labels": True, "label_size": 13, "grow": True, "turn": "Off"},
}


def _store():
    store = QSettings(QSettings.IniFormat, QSettings.UserScope, APP_NAME, APP_NAME)
    if not store.allKeys() and not _moved:                # first start as IMP: bring the settings from whale_morphology
        _moved.append(True)
        old = QSettings(QSettings.IniFormat, QSettings.UserScope, OLD_NAME, OLD_NAME)
        for key in old.allKeys():
            store.setValue(key, old.value(key))
        store.sync()
    return store


_moved = []


# Drone setups to choose from under the photo: name, focal length (mm), pixel
# size (mm). These come with the app; your own are added in the app.
DRONES = [["Astro (APS-C on)", 24.0, 0.00575], ["Astro (APS-C off)", 24.0, 0.00878], ["Mavic (3x camera)", 19.35, 0.0023]]


def drones():
    saved = [d for d in get("drones", []) if isinstance(d, list) and len(d) == 3]
    return saved or copy.deepcopy(DRONES)


def usual_drone():
    """The one used when a photo's own settings can't be found."""
    every = drones()
    return next((d for d in every if d[0] == get("usual_drone", "")), every[0])


HOME = r"D:\IMP"                      # the data folder (D:\whale_morphology before 1.0.1)


def _now_at(path):
    r"""A folder chosen before D:\whale_morphology became D:\IMP, where it is now."""
    old = r"D:\whale_morphology"
    if path and not os.path.exists(path) and path.lower().startswith(old.lower()):
        return HOME + path[len(old):]
    return path


def training_folder():
    """Where the training data is, on the computer of whoever trains the model."""
    return _now_at(get("training_folder", "")) or HOME + r"\training_data"


def open_in():
    """The tool photos open in."""
    tool = get("open_in", "body")
    return tool if tool in ("length", "body", "area", "fill") else "body"


def model_folders():
    """Where trained models may be: your own choice, and the training folder."""
    return [_now_at(get("models_folder", "")), HOME + r"\models"]


def details():
    """What the bar under a photo starts with."""
    _, focal, pixel = usual_drone()
    return {"id": "0000", "focal": focal, "pixel": pixel, "altitude": 0.0, "notes": ""}


def learned_file():
    """The body shapes learned on this computer, one file per species."""
    name = "learned_shapes" + ("" if species.now["id"] == species.HUMPBACK else "_" + species.now["id"])
    return os.path.join(os.path.dirname(_store().fileName()), name + ".json")


def species_folder():
    return os.path.join(os.path.dirname(_store().fileName()), "species")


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
