# =============================================================================
# read_morphometrix.py: gets the points back from a MorphoMetriX measurement
# =============================================================================
# MorphoMetriX saves sizes (.m.csv) and a picture (.m-measurements.png), but
# not where the points were. This reads them off the picture:
#   1. lines the picture up with the original photo and subtracts the photo,
#      so only what MorphoMetriX drew is left
#   2. finds the 38 red circles (the two sides of each width)
#   3. pairs them, using the widths in the .csv
#   4. follows the black body line through the pairs, to both ends
# A whale only passes if its points give the same length and widths as the
# .csv. All points are in pixels of the original photo.
#
# The points clicked in between (blowhole, dorsal fin) are not drawn in the
# picture, so they can't be read. The ends and the body line can.
# =============================================================================

import csv
import json
import os

import cv2
import numpy as np

PERCENT = np.arange(5, 100, 5)
MAX_WIDTH_ERROR = 1.5        # picture pixels: how far a width may be from the .csv
MAX_LENGTH_ERROR = 1.0       # %


class Problem(Exception):
    """Why a whale is left out."""


READER = 3                         # goes up when points are read better: whales read before are then read again


def open_image(path):
    """Like cv2.imread, but also for folders with accents in their names."""
    try:
        return cv2.imdecode(np.fromfile(str(path), np.uint8), cv2.IMREAD_COLOR)
    except (OSError, cv2.error):
        return None


def read_csv(path):
    """Length and widths in pixels, and the details, from a .m.csv."""
    details, pixels = {}, {}
    with open(path, encoding="utf-8-sig", errors="replace", newline="") as f:
        for row in csv.reader(f):
            if len(row) >= 3:
                (details if row[2] == "Metadata" else pixels if row[2] == "Pixels" else {})[row[0]] = row[1]
    if "TL" not in pixels and "" in pixels:                # the length was never given a name: the only one is TL
        pixels = {"TL" + k if k == "" or k.startswith("_w") else k: v for k, v in pixels.items()}
    try:
        length, widths = float(pixels["TL"]), np.array([float(pixels[f"TL_w{p}.0"]) for p in PERCENT])
    except (KeyError, ValueError):
        raise Problem("the .csv has no TL with 19 widths in pixels") from None
    if length <= 0 or (widths <= 0).any():
        raise Problem("the .csv has a length or width of 0")
    return length, widths, details


def tail_first(length, widths):
    """Was it measured from the fluke notch to the rostrum? Then its widths look
    more like the average whale the other way around."""
    path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "whale_morphology", "resources", "average_shape.json")
    with open(path, encoding="utf-8") as f:
        usual = np.array(json.load(f)["adult"]["mean"])
    mine = np.asarray(widths) / length
    return np.abs(mine[::-1] - usual).mean() < np.abs(mine - usual).mean()


def _photo_in_window(picture):
    """Where the photo is inside the white MorphoMetriX window: x, y, w, h."""
    shown = (picture.min(2) < 245).astype(np.uint8)
    shown = cv2.morphologyEx(shown, cv2.MORPH_OPEN, np.ones((25, 25), np.uint8))
    n, _, stats, _ = cv2.connectedComponentsWithStats(shown)
    if n < 2:
        raise Problem("no photo found in the picture")
    return stats[1 + np.argmax(stats[1:, 4])][:4]


def _drawing(picture, photo):
    """What was drawn: red and black, 0-255 each. And how to get from there to
    photo pixels (a 2x2 matrix and a shift)."""
    H, W = photo.shape[:2]
    x, y, w, h = map(int, _photo_in_window(picture))
    if abs(w / h - W / H) > 0.03 * W / H:
        raise Problem("the picture does not show the whole photo, or it is another photo")
    seen, small = picture[y:y + h, x:x + w], cv2.resize(photo, (w, h), interpolation=cv2.INTER_AREA)
    gray = [cv2.cvtColor(i, cv2.COLOR_BGR2GRAY) for i in (seen, small)]
    try:
        match, M = cv2.findTransformECC(*gray, np.eye(2, 3, dtype=np.float32), cv2.MOTION_AFFINE, (3, 100, 1e-7), None, 5)
    except cv2.error:
        raise Problem("the picture does not match the photo") from None
    if match < 0.8:
        raise Problem(f"the picture does not match the photo ({match:.2f})")
    small = cv2.warpAffine(small, M, (w, h), flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP,
                           borderMode=cv2.BORDER_REPLICATE).astype(float)
    seen = seen.astype(float)
    covered = np.clip(((small - seen)[..., 0] / (small[..., 0] + 15) + (small - seen)[..., 1] / (small[..., 1] + 15)) / 2, 0, 1)
    red = np.clip(seen[..., 2] - small[..., 2] * (1 - covered) - 8, 0, 120)
    black = np.clip((small - seen)[..., :2].mean(2) - red / 3, 0, 40)
    # cv2 counts from the middle of the first pixel; the app counts from its corner
    to = np.diag([W / w, H / h]) @ M[:, :2]
    shift = np.diag([W / w, H / h]) @ (M[:, 2] + 0.5)
    return red, black, (to, shift)


def _ring(r):
    n = int(r + 3)
    yy, xx = np.mgrid[-n:n + 1, -n:n + 1]
    d = np.hypot(xx, yy)
    ring, inside = np.clip(1.2 - abs(d - r), 0, 1), (d < r - 2) & (np.minimum(abs(xx), abs(yy)) > 1)
    return ring / ring.sum() - 0.5 * inside / max(inside.sum(), 1)


def _sizes(red):
    """Every circle size, the most likely first. MorphoMetriX draws them in
    any size, but all the same in one picture."""
    every = []
    for r in np.arange(2, 22, 0.5):
        score = cv2.filter2D(red, cv2.CV_64F, _ring(r), borderType=cv2.BORDER_CONSTANT)
        peak = score * (score == cv2.dilate(score, np.ones((5, 5))))
        every.append((np.sort(peak.ravel())[-38:].mean(), r))
    return [r for _, r in sorted(every, reverse=True)]


def _circles(red, r, extra=10):
    """Middles of the circles, best first (a few more than 38)."""
    score = cv2.filter2D(red, cv2.CV_64F, _ring(r), borderType=cv2.BORDER_CONSTANT)
    peak = score * (score == cv2.dilate(score, np.ones((5, 5))))
    at = np.argwhere(peak > 0.25 * np.sort(peak.ravel())[-20])
    at = at[np.argsort(-peak[at[:, 0], at[:, 1]])]
    keep = []
    for y, x in at:
        if all(np.hypot(y - v, x - u) > 2.5 for v, u in keep) and 0 < y < red.shape[0] - 1 and 0 < x < red.shape[1] - 1:
            keep.append((y, x))
        if len(keep) == 38 + extra:
            break
    if len(keep) < 30:
        raise Problem(f"only {len(keep)} of 38 circles found")
    found = []
    for y, x in keep:                                      # to a part of a pixel
        a, b, c = score[y, x - 1:x + 2]
        d, _, e = score[y - 1:y + 2, x]
        found.append((x + 0.5 * (a - c) / min(a - 2 * b + c, -1e-9), y + 0.5 * (d - e) / min(d - 2 * b + e, -1e-9)))
    return np.array(found), np.array([score[y, x] for y, x in keep])


def _pair(spots, strength, length, widths):
    """Which two circles belong to each width, from 5% to 95%."""
    i, j = [k.ravel() for k in np.meshgrid(range(len(spots)), range(len(spots)), indexing="ij")]
    apart = np.hypot(*(spots[i] - spots[j]).T)
    ok = (i != j) & (apart < widths.max() + 4)             # (i, j): side A, side B
    i, j, apart = i[ok], j[ok], apart[ok]
    middle, across = (spots[i] + spots[j]) / 2, (spots[i] - spots[j]) / np.maximum(apart, 1e-6)[:, None]
    step, weak = length / 20, 1 - strength / strength.max()
    own = [np.minimum(((apart - w) / 1.0) ** 2, 60) + 2 * (weak[i] + weak[j]) for w in widths]
    move = middle[None] - middle[:, None]                  # from pair p to pair q
    far = np.hypot(move[..., 0], move[..., 1])
    along = move / np.maximum(far, 1e-6)[..., None]
    # The next pair is about one step further, square to the body, and side A stays on its side
    side = along[..., 0] * across[None, :, 1] - along[..., 1] * across[None, :, 0]
    before = along[..., 0] * across[:, None, 1] - along[..., 1] * across[:, None, 0]
    cost = ((far - step) / (0.12 * step + 1)) ** 2 + 12 * ((1 - side) * (apart[None] > 6) + (1 - before) * (apart[:, None] > 6))
    cost[(i[:, None] == i[None]) | (j[:, None] == j[None]) | (i[:, None] == j[None]) | (j[:, None] == i[None])] = 1e6
    total, back = own[0], []
    for k in range(1, 19):
        every = total[:, None] + cost
        back.append(every.argmin(0))
        total = every.min(0) + own[k]
    path = [int(total.argmin())]
    for b in reversed(back):
        path.append(int(b[path[-1]]))
    path = path[::-1]
    return spots[i[path]], spots[j[path]]


def _dark_between(black, p, q, skip=1.5, n=12):
    """How black it is along straight pieces from p to q."""
    d = np.maximum(np.hypot(*(q - p).T), 1e-6)
    t0 = np.minimum(skip / d, 0.4)
    t = t0[..., None] + (1 - 2 * t0)[..., None] * np.linspace(0, 1, n)
    x, y = [(p[..., k, None] + t * (q - p)[..., k, None]).astype(np.float32) for k in (0, 1)]
    shape = x.shape
    return cv2.remap(black.astype(np.float32), x.reshape(-1, n), y.reshape(-1, n), cv2.INTER_LINEAR).reshape(shape).mean(-1)


def _body_line(black, a, b, length):
    """The 19 places where the line crosses the widths, and both ends."""
    t = np.linspace(0.1, 0.9, 65)
    places = a[:, None] + t[None, :, None] * (b - a)[:, None]
    step, big = length / 20, np.hypot(*(a - b).T)
    total, back = 0.02 * ((t - 0.5) * big[0]) ** 2 * 0, []
    for k in range(1, 19):
        p, q = np.broadcast_to(places[k - 1][:, None], (65, 65, 2)), np.broadcast_to(places[k][None], (65, 65, 2))
        slope = (t[None] - 0.5) * big[k] - (t[:, None] - 0.5) * big[k - 1]
        every = total[:, None] - _dark_between(black, p.reshape(-1, 2), q.reshape(-1, 2)).reshape(65, 65) + 0.15 * slope ** 2 / max(step / 10, 1)
        back.append(every.argmin(0))
        total = every.min(0)
    at = [int(total.argmin())]
    for m in reversed(back):
        at.append(int(m[at[-1]]))
    line = places[np.arange(19), at[::-1]]
    ends = []
    for p, before in ((line[0], line[2]), (line[-1], line[-3])):      # each end is one step further on, nearly straight ahead
        way = np.arctan2(*(p - before)[::-1])
        turn = np.radians(np.arange(-25, 25.5, 0.5))
        q = p + step * np.stack([np.cos(way + turn), np.sin(way + turn)], 1)
        dark = _dark_between(black, np.broadcast_to(p, q.shape), q, n=24) - 0.0015 * np.degrees(turn) ** 2
        ends.append(q[dark.argmax()])
    return np.vstack([ends[0], line, ends[1]])


def read(picture_path, photo_path, csv_path, humpback=True):
    """A dictionary with the points in photo pixels, or a Problem."""
    length, widths, details = read_csv(csv_path)
    if (details.get("Mirror Side") or "None") not in ("None", ""):
        raise Problem(f"measured on one side only ({details['Mirror Side']})")
    picture, photo = open_image(picture_path), open_image(photo_path)
    if picture is None or photo is None:
        raise Problem("the picture or the photo can't be opened")
    red, black, (to, shift) = _drawing(picture, photo)
    scale = np.sqrt(np.linalg.det(to))                     # photo pixels per picture pixel
    best, trouble = None, None
    for radius in _sizes(red)[:8]:
        try:
            spots, strength = _circles(red, radius)
        except Problem as problem:
            trouble = trouble or problem
            continue
        a, b = _pair(spots, strength, length / scale, widths / scale)
        off = np.hypot(*(a - b).T) - widths / scale
        if best is None or abs(off).max() < abs(best[2]).max():
            best = a, b, off, radius
        if abs(off).max() < 0.6 * MAX_WIDTH_ERROR:         # good: no need to try other sizes
            break
    if best is None:
        raise trouble
    a, b, off, radius = best
    if abs(off).max() > MAX_WIDTH_ERROR:
        k = abs(off).argmax()
        raise Problem(f"the width at {PERCENT[k]}% doesn't match the .csv ({off[k] * scale:+.0f} pixels)")
    line = _body_line(black, a, b, length / scale)
    way = line[2:] - line[:-2]
    side = np.sign([way[:, 0] * p[:, 1] - way[:, 1] * p[:, 0] for p in (a - line[1:-1], b - line[1:-1])])
    swapped = side[0] != np.sign(side[0].sum())            # the right two circles, but the wrong way around
    if swapped.sum() <= 4:
        a[swapped], b[swapped] = b[swapped], a[swapped].copy()
        side[:, swapped] = side[::-1, swapped]
    if not ((side[0] == side[0][0]) & (side[1] == -side[0][0])).all():
        raise Problem("left and right are mixed up at some widths")
    got = np.hypot(*np.diff(line, axis=0).T).sum() / (length / scale) * 100 - 100
    if abs(got) > MAX_LENGTH_ERROR:
        raise Problem(f"the length doesn't match the .csv ({got:+.1f}%)")
    photo_at = lambda p: p @ to.T + shift
    turned = bool(humpback and tail_first(length, widths))      # the average shape is a humpback's
    if turned:
        line, a, b, widths, off = line[::-1], a[::-1], b[::-1], widths[::-1], off[::-1]
    return {"turned": turned, "line": photo_at(line), "side_a": photo_at(a), "side_b": photo_at(b), "length": length, "widths": widths,
            "scale": scale, "radius": radius, "width_error": off * scale, "length_error": got,
            "image_size": [photo.shape[1], photo.shape[0]]}
