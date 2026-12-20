# =============================================================================
# core/measurements.py: one measurement, and the rules for changing it
# =============================================================================
# A measurement is a plain dictionary (easy to save, copy and undo):
#   kind     "length" or "area"
#   name     e.g. TL, Left, Right
#   points   the clicks, [[x, y], ...] in image pixels
#   line     (length) smooth / morphometrix / straight
#   widths   (length) None, or:
#              segments  how many equal parts the body is split into (20)
#              group     "calf" or "adult" (or another group of the species)
#              out       [side A, side B]: pixels from the line to each handle
#              state     [side A, side B]: for each handle
#                          "guess"   placed by the app, moves with the others
#                          "model"   placed by the trained model (see auto_measure.py):
#                                    stays put, but you have not checked it
#                          "placed"  you put it there: never moved by the app
#                          "hidden"  you can't see the edge (foam): estimated
#                                    from the rest, and recorded as estimated
#              first     the app's first guess, kept to check how good it was
#   model    (if it was used) which model, how sure it was, and its points
#   fill     (area) None, or the click and settings of a blowhole fill
# =============================================================================

import numpy as np

from . import areas, lines, species


FIXED = ("placed", "model")          # handles that don't move when others do


def new_length(name, points, line="smooth"):
    return {"kind": "length", "name": name, "points": [list(map(float, p)) for p in points],
            "line": line, "widths": None}


def new_area(name, points, fill=None):
    return {"kind": "area", "name": name, "points": [list(map(float, p)) for p in points],
            "fill": fill}


def value(m):
    """Length or area in pixels."""
    return areas.area(m["points"]) if m["kind"] == "area" else lines.length(m["points"], m["line"])


def fractions(m):
    n = m["widths"]["segments"]
    return np.arange(1, n) / n


def handles(m):
    """(centers on the line, side A handles, side B handles)."""
    centers, sideways = lines.stations(m["points"], fractions(m), m["line"])
    a, b = np.array(m["widths"]["out"])
    return centers, centers + sideways * a[:, None], centers - sideways * b[:, None]


def widths(m):
    return np.sum(m["widths"]["out"], axis=0)


def add_widths(m, shape, segments=20, group="adult"):
    n = int(segments) - 1
    m["widths"] = {"segments": int(segments), "group": group, "out": [[0.0] * n, [0.0] * n],
                   "state": [["guess"] * n, ["guess"] * n], "first": None}
    reguess(m, shape)
    m["widths"]["first"] = [list(side) for side in m["widths"]["out"]]


def reguess(m, shape, follow=True):
    """Moves every handle you have NOT placed to its most likely position.
    follow=False: uses the plain average, ignoring the handles you placed."""
    w, total = m["widths"], value(m)
    if total <= 0:
        return
    out = np.array(w["out"], float)
    placed = np.isin(w["state"], FIXED)
    known = np.where(placed, out / total, np.nan)
    guess = shape.guess(fractions(m), w["group"], known if follow else None) * total
    w["out"] = np.where(placed, out, guess).tolist()


def line_changed(m, before, shape, follow=True):
    """After the line moves: handles you placed stay on the body edge where
    you put them; the others are guessed again. before = handles(m) from
    before the change."""
    if not m["widths"] or value(m) <= 0:
        return
    w = m["widths"]
    centers, sideways = lines.stations(m["points"], fractions(m), m["line"])
    for side, (old, sign) in enumerate(((before[1], 1), (before[2], -1))):
        moved = np.sum((old - centers) * sideways * sign, axis=1)
        for k, state in enumerate(w["state"][side]):
            if state in FIXED:
                w["out"][side][k] = float(max(0.0, moved[k]))
    reguess(m, shape, follow)


def give_back(m, side, j):
    """A handle goes back to the app: where the model had it, if it did, else
    a guess."""
    w = m["widths"]
    if m.get("model") and len(w["first"][side]) == len(w["out"][side]):
        w["state"][side][j], w["out"][side][j] = "model", w["first"][side][j]
    else:
        w["state"][side][j] = "guess"


def placed_on_body(m):
    """How many handles you placed yourself, leaving out the fluke."""
    body = fractions(m) <= species.tail()
    return int(sum((np.array(side) == "placed")[body].sum() for side in m["widths"]["state"]))


def _body_guesses(m):
    """Body handles (not the fluke) that are still the app's own guess."""
    return np.isin(m["widths"]["state"], ("guess", "model")) & (fractions(m) <= species.tail())


def guessed(measurements):
    """(body widths with a side that is still only a guess, all body widths)."""
    n = total = 0
    for m in measurements:
        if m.get("widths"):
            n += int(_body_guesses(m).any(axis=0).sum())
            total += int((fractions(m) <= species.tail()).sum())
    return n, total


def accept(measurements):
    """You looked at the guesses and they are right: they count as placed."""
    for m in measurements:
        if m.get("widths"):
            m["widths"]["state"] = np.where(_body_guesses(m), "placed", np.array(m["widths"]["state"])).tolist()


def results(measurements):
    """(name, pixels, kind) in the order MorphoMetriX writes them."""
    from .files import percent_name
    rows = []
    for m in measurements:
        rows.append((m["name"], value(m), m["kind"]))
        if m.get("widths"):
            rows += [(percent_name(m["name"], f), float(w), "length")
                     for f, w in zip(fractions(m), widths(m))]
    return rows


def problem(measurements):
    """Why these can't be saved yet, or ''."""
    if not measurements:
        return "Nothing has been measured yet."
    names = [m["name"].strip().lower() for m in measurements]
    if "" in names:
        return "Every measurement needs a name."
    for m in measurements:
        if names.count(m["name"].strip().lower()) > 1:
            return f"Two measurements are called {m['name']}. Give each one its own name."
        if value(m) <= 0:
            return f"{m['name']} has no size. Delete it or measure it again."
    return ""


def full(m):
    """A measurement plus its results, so the saved file makes sense on its own."""
    result = {"size_pixels": value(m)}
    if m["kind"] == "length":
        result["length_by_line_type"] = lines.all_lengths(m["points"])
        if m["widths"]:
            centers, a, b = handles(m)
            result.update(width_percent=(fractions(m) * 100).round(4).tolist(),
                          width_pixels=widths(m).tolist(), centers=centers.tolist(),
                          side_a=a.tolist(), side_b=b.tolist())
    return {**m, "results": result}


def unchecked(data):
    """True if a saved file has body widths that the model placed and nobody
    has checked yet. (Guesses you chose to save as guesses don't count.)"""
    for m in data.get("measurements", []):
        w = m.get("widths")
        if w and w.get("state"):
            body = fractions(m) <= species.tail()
            if (np.array(w["state"])[:, body] == "model").any():
                return True
    return False
