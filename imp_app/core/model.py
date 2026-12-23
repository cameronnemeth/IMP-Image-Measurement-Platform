# =============================================================================
# core/model.py: the trained model that finds whales and places the body points
# =============================================================================
# whales() finds the whales in a photo. look() then gives the body line and both
# edges of one of them:
#   1. "find" looks at the whole photo and where you clicked, and finds the
#      rostrum and the fluke notch
#   2. "points" looks at that whale close up, and finds the body line (21
#      points) and both edges at every 5%. It looks twice, and also at the
#      photo upside down, and takes the average
#
# A model is a folder such as humpback_1, with find.onnx, points.onnx and
# model.json, made by training/train_body_condition.py. The newest one for the
# species is used. It runs on the processor: no graphics card or internet.
#
# Everything here must prepare photos exactly as the training script does.
# =============================================================================

import importlib.util
import json
import math
import os
import re

import numpy as np
from scipy.ndimage import distance_transform_edt, gaussian_filter, map_coordinates

from . import edges, lines, species
from . import measurements as ms

NOT_SURE = 0.93              # below this, the app says to check it closely
TRIES = 8                    # clicks to try in one photo
WHALE = 0.85                 # how sure it must be to count something as a whale without a click
REAL = 0.5                   # with several found, how sure the close-up must be that it is a whale (not a fluke)
MEAN, SPREAD = np.array([0.485, 0.456, 0.406], np.float32), np.array([0.229, 0.224, 0.225], np.float32)
_built_in = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "resources", "models")
_open = {}                   # the model in use, kept ready


def newest(folders, kind):
    """The newest model's folder for a species, or None."""
    best = None
    for place in folders:
        if place and os.path.isdir(place):
            for name in os.listdir(place):
                m, path = re.fullmatch(re.escape(kind) + r"_(\d+)", name), os.path.join(place, name)
                if m and all(os.path.isfile(os.path.join(path, f)) for f in ("find.onnx", "points.onnx", "model.json")):
                    best = max(best or (0, ""), (int(m[1]), path))
    return best and best[1]


def _folder(folders):
    folders = [*folders, _built_in]
    return newest(folders, species.now["id"]) or newest(folders, species.HUMPBACK)


def why_not(folders):
    """Why photos can't be measured automatically: "no model", "no library" or ""."""
    if not _folder(folders):
        return "no model"
    return "" if importlib.util.find_spec("onnxruntime") else "no library"


def load(folders):
    """The model for the species in use, else humpback's."""
    path = _folder(folders)
    if _open.get("path") != path:
        import onnxruntime                                 # here, because it is slow to start
        with open(os.path.join(path, "model.json"), encoding="utf-8") as f:
            about = json.load(f)
        how = onnxruntime.SessionOptions()
        how.add_session_config_entry("session.intra_op.allow_spinning", "0")     # leaves the window room to work
        run = [onnxruntime.InferenceSession(os.path.join(path, p + ".onnx"), how, providers=["CPUExecutionProvider"])
               for p in ("find", "points")]
        _open.clear()
        _open.update(about, path=path, run=run)
    return _open


# ---- Preparing photos, as in training ------------------------------------------
def _move(M, p):
    return np.asarray(p) @ M[:, :2].T + M[:, 2]


def _back(M):
    R = np.linalg.inv(M[:, :2])
    return np.hstack([R, (-R @ M[:, 2])[:, None]])


def _warp(photo, M, size):
    """The photo moved by M, as size (width, height)."""
    s = math.sqrt(abs(np.linalg.det(M[:, :2])))
    if s < 0.6:                                            # shrink by averaging first, so nothing is skipped
        k = min(int(1 / s), 8)
        h, w = photo.shape[0] // k, photo.shape[1] // k
        photo = photo[:h * k, :w * k].reshape(h, k, w, k, 3).mean((1, 3), dtype=np.float32)
        M = np.hstack([M[:, :2] * k, M[:, 2:]])
    B = _back(M)
    x, y = np.meshgrid(np.arange(size[0]), np.arange(size[1]))
    at = np.stack([B[1, 0] * x + B[1, 1] * y + B[1, 2], B[0, 0] * x + B[0, 1] * y + B[0, 2]])
    # Only the part that is needed, which is much faster for a large photo
    lo = np.maximum(np.floor(at.min((1, 2))).astype(int) - 2, 0)
    hi = np.minimum(np.ceil(at.max((1, 2))).astype(int) + 3, photo.shape[:2])
    if (at.min((1, 2)) >= 1).all() and (at.max((1, 2)) <= np.array(photo.shape[:2]) - 2).all():
        photo, at = photo[lo[0]:hi[0], lo[1]:hi[1]], at - lo[:, None, None]
    return np.stack([map_coordinates(photo[..., c].astype(np.float32), at, order=1, mode="mirror") for c in range(3)], -1)


def _closeup(nose, notch, size, ends):
    (w, h), d = size, np.subtract(notch, nose)
    far = max(np.hypot(*d), 1e-6)
    s, (c, n) = (ends[1] - ends[0]) * w / far, d / far
    R = s * np.array([[c, n], [-n, c]])
    return np.hstack([R, (np.array([ends[0] * w, h / 2]) - R @ nose)[:, None]])


def _input(x):
    return ((x / 255 - MEAN) / SPREAD).transpose(2, 0, 1).astype(np.float32)


def _smooth(line):
    """Without small wobbles. The ends stay where they are."""
    t, w = np.linspace(-1, 1, 21), np.ones(21)
    w[[0, -1]] = 50
    return np.stack([np.polyval(np.polyfit(t, line[:, k], 5, w=w), t) for k in (0, 1)], 1)


def _small(photo, model):
    """The whole photo as "find" sees it, and how it was moved."""
    size = model["find"]
    h, w = photo.shape[:2]
    s = min(size[0] / w, size[1] / h)
    M = np.array([[s, 0, (size[0] - w * s) / 2], [0, s, (size[1] - h * s) / 2]])
    return _input(_warp(photo, M, size)), M


def _ends(small, M, click, model):
    """Rostrum and notch of the whale at a click, and how sure (0 to 1)."""
    size, c = model["find"], _move(M, click)
    spot = np.exp(-((np.arange(size[0]) - c[0])[None] ** 2 + (np.arange(size[1]) - c[1])[:, None] ** 2) / 128)
    x = np.concatenate([small, spot[None].astype(np.float32) * 4 - 0.5])
    found = model["run"][0].run(None, {"image": x[None]})[0][0]
    return _move(_back(M), found[:, :2]), float(found[:, 2].min())


def _same(p, q):
    return np.hypot(*(p - q).T).max() < 0.25 * min(np.hypot(*(p[1] - p[0])), np.hypot(*(q[1] - q[0])))


def _stands_out(small):
    """Where something is not water (True), in the photo as "find" sees it."""
    x = gaussian_filter(small, (0, 3, 3))
    x = x - np.median(x, (1, 2), keepdims=True)
    far = np.sqrt((x ** 2).sum(0))
    return far > max(0.2, 2.5 * np.median(far))


def whales(photo, model, stop=lambda: False, calf=False):
    """The whales in the photo, found without a click: a list of (rostrum,
    notch). It clicks on whatever stands out from the water, one thing after
    the other. A whale counts only if a click on its own middle finds it again.
    calf: the sheet says calf or mother, so it also looks just beside each
    whale, where a calf would be."""
    small, M = _small(photo, model)
    left, found = _stands_out(small), []
    y, x = np.mgrid[:left.shape[0], :left.shape[1]]
    for _ in range(TRIES):
        deep = distance_transform_edt(np.pad(left, 1))[1:-1, 1:-1]
        at = np.unravel_index(deep.argmax(), deep.shape)
        if deep[at] < 5 or stop():
            break
        ends, sure = _ends(small, M, _move(_back(M), (at[1], at[0])), model)
        if sure > WHALE and np.hypot(*(ends[1] - ends[0])) > 20:
            again, middle = ends, ends.mean(0)
            if np.hypot(*(_move(M, middle) - (at[1], at[0]))) > 0.12 * np.hypot(*(_move(M, ends)[1] - _move(M, ends)[0])):
                again, sure = _ends(small, M, middle, model)
            if sure > WHALE and _same(ends, again) and not any(_same(again, q) for q in found):
                found.append(again)
                a, b = _move(M, again)                     # this whale is done: look at the rest
                d = b - a
                t = np.clip(((x - a[0]) * d[0] + (y - a[1]) * d[1]) / (d @ d), 0, 1)
                left &= np.hypot(x - a[0] - t * d[0], y - a[1] - t * d[1]) > 0.11 * np.hypot(*d)
        left &= np.hypot(x - at[1], y - at[0]) > max(1.5 * deep[at], 12)
    if calf:
        found += _beside(small, M, model, found, _stands_out(small), stop)
    # A fluke can look like a small whale: leave out short ones that start at the end of a longer one
    size = [np.hypot(*(q[1] - q[0])) for q in found]
    found = [p for p, n in zip(found, size) if not any(
        n < 0.5 * m and np.hypot(*(p[:, None] - q[None, 1:]).reshape(-1, 2).T).min() < 0.12 * m for q, m in zip(found, size))]
    # A tail fluke whose whale is underwater can still look like a small whale. With more than one, keep only
    # those the close-up network also takes for a whale (real whales score about 0.94-0.98, flukes under 0.25)
    if len(found) > 1 and not stop():
        real = [p for p in found if (seen := look(photo, p.mean(0), model)) is not None and seen["sure"] > REAL]
        found = real or found
    return found


def _beside(small, M, model, found, out, stop):
    """A calf right beside its mother is easy to miss: the search above
    clears the area around each whale it finds. So it also clicks just beside
    each whale's body, where something stands out from the water, and keeps
    any new whale it finds there (a click on its own middle must find it again)."""
    more = []
    for whale in list(found):
        a, b = _move(M, whale)
        d = b - a
        length = np.hypot(*d)
        if length < 20:
            continue
        across = np.array([-d[1], d[0]]) / length
        for t in (0.25, 0.45, 0.65):
            for off in (0.17, 0.27):
                for sign in (1, -1):
                    if stop():
                        return more
                    at = a + t * d + sign * off * length * across
                    x, y = int(round(at[0])), int(round(at[1]))
                    if not (0 <= y < out.shape[0] and 0 <= x < out.shape[1]) or not out[y, x]:
                        continue
                    ends, sure = _ends(small, M, _move(_back(M), at), model)
                    size = np.hypot(*(ends[1] - ends[0]))
                    if sure <= WHALE or size < 20 or any(_same(ends, q) for q in found + more):
                        continue
                    again, sure = _ends(small, M, ends.mean(0), model)
                    if sure > WHALE and _same(ends, again) and not any(_same(again, q) for q in found + more):
                        more.append(again)
    return more


def look(photo, click, model):
    """photo: red, green, blue (height x width x 3). Returns the line (21
    points), both edges (19 points each) and how sure it is (0 to 1)."""
    close, points = model["points"], model["run"][1]
    (nose, notch), _ = _ends(*_small(photo, model), click, model)
    if np.hypot(*(notch - nose)) < 20:
        return None
    flip = np.r_[0:21, 40:59, 21:40]                       # upside down, the two edges change places
    for _ in range(2):
        M = _closeup(nose, notch, close, model["ends"])
        x = _input(_warp(photo, M, close))
        p = points.run(None, {"image": np.stack([x, x[:, ::-1]])})[0]
        p[1, :, 1] = close[1] - 1 - p[1, :, 1]
        p[1] = p[1][flip]
        q, sure = edges.join(p[..., :2], p[..., 2], (model["ends"][1] - model["ends"][0]) * close[0])
        q = _move(_back(M), q)
        nose, notch = q[0], q[20]
    return {"line": _smooth(q[:21]), "a": q[21:40], "b": q[40:], "sure": float(p[..., 2].mean()),
            "sure_a": sure[21:40], "sure_b": sure[40:]}


# ---- Turning that into a measurement ---------------------------------------------
def _few_points(line):
    """As few points as the curve needs: more on a bent whale."""
    dense = lines.trace(line.tolist())
    total = lines.distance_along(dense)[-1]
    use = [0, 4, 13, 20]                                   # near the blowhole and the dorsal fin
    while len(use) < 10:
        curve = lines.trace(line[use].tolist())
        off = np.array([np.hypot(*(curve - p).T).min() for p in line])
        if off.max() < 0.0015 * total:
            break
        use = sorted({*use, int(off.argmax())})
    return line[use]


def same_whale(seen, other):
    return _same(seen["line"][[0, -1]], other["line"][[0, -1]])


def fits(m, seen):
    """Is this length along the whale that look() found?"""
    ends = np.array([m["points"][0], m["points"][-1]])
    return np.hypot(*(ends - seen["line"][[0, -1]]).T).max() < 0.1 * ms.value(m)


def measurement(seen, name, segments, group, about, with_widths=True, line="smooth"):
    """A length, as if drawn by hand, from what look() found. line: the line
    type you use (smooth, bezier or straight)."""
    m = ms.new_length(name, _few_points(seen["line"]), line)
    m["model"] = {"name": about["name"], "sure": round(seen["sure"], 3), "strays": 0, "points": [list(p) for p in m["points"]]}
    if with_widths:
        add_widths(m, seen, segments, group, about)
    return m


def add_widths(m, seen, segments, group, about):
    """Widths on a length (the model's or your own), from the edges look() found."""
    n = int(segments) - 1
    m["widths"] = {"segments": int(segments), "group": group, "out": None, "state": [["model"] * n, ["model"] * n], "first": None}
    _, sideways = lines.stations(m["points"], ms.fractions(m), m["line"])
    line = lines.trace(m["points"], m["line"])
    (a, strays_a), (b, strays_b) = (edges.out_at(line, seen[k], seen["sure_" + k], ms.fractions(m)) for k in "ab")
    way = np.gradient(line, axis=0)[len(line) // 2]
    if sideways[n // 2] @ (way[1], -way[0]) < 0:           # which way "sideways" points, in the app
        a, b = -a, -b
    if np.median(a) < np.median(b):
        a, b = b, a
    m["widths"]["out"] = [np.maximum(a, 0).tolist(), np.maximum(-b, 0).tolist()]
    m["widths"]["first"] = [list(v) for v in m["widths"]["out"]]
    m["model"] = {"points": [list(p) for p in _few_points(seen["line"])], **m.get("model", {}), "name": about["name"],
                  "sure": round(seen["sure"], 3), "strays": int((strays_a | strays_b)[:17].sum())}
