# =============================================================================
# core/species.py: the species profile in use
# =============================================================================
# A profile is one file with everything that depends on the species:
#   landmarks         what to click along the body, first to last (the ends
#                     are where the length starts and stops)
#   tail_from         past this % of the body, widths cross the tail fin and
#                     say nothing about the body (100 = no such part)
#   groups            such as calf and adult. The first is the usual one.
#                     "words": the words for it in file names and in the day's
#                     sheet. "shape": the humpback shape its guesses start from
#   shape_counts_as   how many animals that humpback shape counts as. Low, so
#                     a new species' own animals soon outweigh it
#   quality           the quality check: names in the .csv, wording, and example
#                     pictures (in resources, or next to your own profile)
#   quality_source    where the wording and pictures are from
#
# Humpback (resources/species_humpback.json) comes with the app. Others are
# made in the app (top of the left panel) and kept in a folder called species,
# next to your preferences. To share one, send its file.
# =============================================================================

import copy
import json
import os
import re

HUMPBACK = "humpback"
NEW_COUNTS_AS = 10
_DRAFT = ["sharp", "slightly blurry", "too blurry to see the edges"]     # first wording, before Table S1 was used
_built_in = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "resources",
                         "species_humpback.json")
folder = None                # where your own profiles are (set when the app starts)
now = None                   # the profile in use


def _read(path):
    with open(path, encoding="utf-8") as f:
        d = json.load(f)
    for key in ("id", "name", "landmarks", "groups", "quality"):
        if not d[key]:
            raise ValueError(f"{key} is missing")
    if len(d["landmarks"]) < 2:
        raise ValueError("a length needs two landmarks")
    for g in d["groups"]:
        g["id"], g["name"], g["words"]
    float(d.get("tail_from", 100))
    for q in d["quality"]:
        if len(q["scores"]) != 3:
            raise ValueError("a quality check needs wording for 1, 2 and 3")
        q["name"], q["title"]
    return d


def every():
    """All profiles: {id: profile}, humpback first. Unreadable files are skipped."""
    found = {HUMPBACK: _read(_built_in)}
    if folder and os.path.isdir(folder):
        for name in sorted(os.listdir(folder)):
            if name.lower().endswith(".json"):
                try:
                    d = _read(os.path.join(folder, name))
                    if d["quality"][0]["scores"] == _DRAFT:            # made before 0.8.0
                        d["quality"] = copy.deepcopy(found[HUMPBACK]["quality"])
                        d["quality_source"] = found[HUMPBACK]["quality_source"]
                    found.setdefault(d["id"], d)
                except (OSError, ValueError, KeyError, TypeError, AttributeError):
                    pass
    return found


def use(species_id):
    """Switches to a profile. False (and no change) if it isn't there."""
    global now
    d = every().get(species_id)
    if d:
        now = d
    return bool(d)


def new_id(name):
    """A short name for files, such as right_whale, not used yet."""
    base = re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_") or "species"
    taken, result, n = every(), base, 2
    while result in taken:
        result, n = f"{base}_{n}", n + 1
    return result


def blank(name):
    """A new profile: a copy of humpback, to change where needed."""
    d = copy.deepcopy(every()[HUMPBACK])
    d.update(id=new_id(name), name=name, shape_counts_as=NEW_COUNTS_AS)
    return d


def make_groups(names, before=()):
    """Groups from typed names. Ones that keep their name keep their settings."""
    known, groups = {g["name"].lower(): g for g in before}, []
    for name in dict.fromkeys(n.strip() for n in names if n.strip()):
        short = re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_") or f"group_{len(groups) + 1}"
        groups.append(known.get(name.lower()) or {
            "id": short, "name": name, "words": [name.lower()], "shape": "calf" if "calf" in short else "adult"})
    return groups or [{"id": "all", "name": "All animals", "words": [], "shape": "adult"}]


def save(d):
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, d["id"] + ".json")
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        json.dump(d, f, indent=2, ensure_ascii=False)
    _read(path + ".tmp")                 # never keeps one that can't be read back
    os.replace(path + ".tmp", path)


def tail():
    """Where the tail fin starts, as a share of the length."""
    return float(now.get("tail_from", 100)) / 100


def group_ids():
    return [g["id"] for g in now["groups"]]


def group_for(text):
    """The group a file name or a role in the day's sheet points to, or None."""
    for g in reversed(now["groups"]):
        for word in g["words"]:
            if re.search(rf"(?<![a-z]){re.escape(word)}(?![a-z])", text.lower()):
                return g["id"]
    return None


def picture(name):
    """Where an example picture is, or None."""
    for place in (folder, os.path.dirname(_built_in)):
        path = os.path.join(place, name) if place and name else ""
        if os.path.isfile(path):
            return path
    return None


def how_to_click():
    *first, last = now["landmarks"]
    return f"Click the {', '.join(first)}{',' if len(first) > 1 else ''} and double-click the {last}."


use(HUMPBACK)
