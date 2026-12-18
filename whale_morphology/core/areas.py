# =============================================================================
# core/areas.py: areas, and filling a dark blowhole from one click
# =============================================================================
# Fill: the edge is where brightness is halfway between the dark opening and
# the skin around it (the protocol's "middle of the edge, where the dark
# opening meets the body's gray"). It is found between pixels, not just along
# them, which matters because a blowhole may be only ~300 pixels in area.
#   level   50 = halfway. Lower = tighter to the dark part, higher = wider.
#   bridge  True draws the outline straight across every dent, like a rubber
#           band around it. Meant for glare or a drop covering part of the
#           edge. It can only ADD area (often 10% or more), because it also
#           fills any real inward curve.
#   smooth  rounds off a jagged edge, over about this many pixels, without
#           changing the area. 0 = off.
# =============================================================================

import heapq

import numpy as np
from contourpy import contour_generator
from scipy import ndimage
from scipy.spatial import ConvexHull


def area(points):
    """Area inside an outline in square pixels (shoelace formula)."""
    p = np.asarray(points, float)
    if len(p) < 3:
        return 0.0
    x, y = p.T
    return float(abs(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1))) / 2)


def inside(points, at):
    """True if a position is inside an outline."""
    p, (px, py) = np.asarray(points, float), at
    x, y = p.T
    x2, y2 = np.roll(x, -1), np.roll(y, -1)
    cross = (y > py) != (y2 > py)
    with np.errstate(divide="ignore", invalid="ignore"):
        return bool(np.sum(cross & (px < (x2 - x) * (py - y) / (y2 - y) + x)) % 2)


def simplify(points, tolerance):
    """Fewer points, with the outline moving by no more than about tolerance."""
    p = np.asarray(points, float)
    keep = np.zeros(len(p), bool)
    far = int(np.argmax(np.hypot(*(p - p[0]).T)))       # two opposite points to start from
    keep[[0, far]] = True
    todo = [(0, far), (far, len(p))]
    loop = np.vstack([p, p[:1]])
    while todo:
        i, j = todo.pop()
        if j - i < 2:
            continue
        a, d = loop[i], loop[j] - loop[i]
        q = loop[i + 1:j] - a
        size = np.hypot(*d)
        off = np.abs(q[:, 0] * d[1] - q[:, 1] * d[0]) / size if size else np.hypot(*q.T)
        k = int(np.argmax(off))
        if off[k] > tolerance:
            keep[i + 1 + k] = True
            todo += [(i, i + 1 + k), (i + 1 + k, j)]
    return p[keep]


def smoothed(points, size):
    """A rounder outline with the same area."""
    p = np.asarray(points, float)
    loop = np.vstack([p, p[:1]])
    along = np.r_[0, np.cumsum(np.hypot(*np.diff(loop, axis=0).T))]
    n = max(40, int(along[-1] * 4))                          # evenly spaced, 4 per pixel
    at = np.arange(n) * along[-1] / n
    even = np.c_[np.interp(at, along, loop[:, 0]), np.interp(at, along, loop[:, 1])]
    size = min(size, along[-1] / 12)                         # never rounds away the whole shape
    out = ndimage.gaussian_filter1d(even, size * n / along[-1], axis=0, mode="wrap")
    center = out.mean(0)
    return center + (out - center) * np.sqrt(area(p) / area(out))     # rounding shrinks it: put that back


def _outline(z, threshold, pixels):
    """The outline of one group of dark pixels, placed between pixels where
    the brightness crosses the threshold. Holes in it are filled."""
    whole = ndimage.binary_fill_holes(pixels)
    high = 2 * threshold - z[pixels].min()
    z = np.where(whole, np.minimum(z, threshold - 1e-3), np.where(z < threshold, high, z))
    z[~ndimage.binary_dilation(whole, np.ones((3, 3)))] = high       # only its own edge counts
    found = [line[:-1] for line in contour_generator(z=z).lines(threshold)
             if len(line) > 4 and np.allclose(line[0], line[-1])]
    return max(found, key=area, default=None)


def _piece(z, threshold, at):
    """The connected dark pixels around pixel at (row, column)."""
    pieces, _ = ndimage.label(z < threshold)
    return pieces == pieces[at] if pieces[at] else None


def _grow(z, dark, threshold, at):
    """The opening, filled like a basin up to a brightness. Where the rim is
    darker than that (a blowhole's inner tip often is) it would spill out
    over the skin. So it is filled step by step, and at a spill the rim's
    crest there becomes the edge. Returns its pixels, or None."""
    z, last = z.copy(), None
    for t in np.linspace(min(dark + 12, threshold), threshold, 14):
        now = _piece(z, t, at)
        if now is None:
            continue
        if last is not None:
            new = now & ~ndimage.binary_dilation(last, iterations=3)
            # A spill: a lot is added at once, and it is skin rather than more of the dark opening
            if new.sum() > 0.25 * last.sum() and np.median(z[new]) > dark + 0.4 * (t - dark):
                z[_beyond(z, threshold, last, new)] = 2 * threshold - dark
                now = _piece(z, t, at)
                if now is None:
                    return None
        last = now
    return last


def _beyond(z, threshold, inside_, outside):
    """The pixels on the far side of the rim's crest: water rising from both
    sides at once reaches them from outside first."""
    owner = np.zeros(z.shape, np.int8)
    owner[inside_], owner[outside] = 1, 2
    rows, cols = z.shape
    queue = [(z[r, c], n, r, c) for n, (r, c) in enumerate(np.argwhere(owner > 0).tolist())]
    heapq.heapify(queue)
    n = len(queue)
    while queue:
        height, _, r, c = heapq.heappop(queue)
        for r2, c2 in ((r - 1, c), (r + 1, c), (r, c - 1), (r, c + 1)):
            if 0 <= r2 < rows and 0 <= c2 < cols and not owner[r2, c2] and z[r2, c2] < threshold:
                owner[r2, c2] = owner[r, c]
                heapq.heappush(queue, (max(height, z[r2, c2]), n, r2, c2))
                n += 1
    return owner == 2


def fill(gray, click, level=50, bridge=False, smooth=0):
    """The outline of the dark opening at click, or None if none was found.
    gray: the image's brightness (2-D array, 0-255)."""
    h, w = gray.shape
    cx, cy = click
    for reach in (80, 200, 500):                        # a bigger window if it doesn't fit
        x0, y0 = max(0, int(cx) - reach), max(0, int(cy) - reach)
        z = gray[y0:min(h, int(cy) + reach), x0:min(w, int(cx) + reach)].astype(float)
        if min(z.shape) < 5:
            return None
        col, row = np.clip([int(cx) - x0, int(cy) - y0], 0, np.array(z.shape[::-1]) - 1)
        r0, c0 = max(0, row - 2), max(0, col - 2)
        near = z[r0:row + 3, c0:col + 3]
        dark = float(np.percentile(near, 25))
        at = np.unravel_index(np.argmin(near), near.shape)      # start from the darkest pixel by the click
        at = (r0 + at[0], c0 + at[1])
        # Skin: the pixels just outside a first, rough outline
        threshold, found = dark + 25, None
        for _ in range(6):
            grown = _grow(z, dark, threshold, at)
            if grown is None or _touches_side(grown):
                found = None
                break
            mask = ndimage.binary_fill_holes(grown)
            ring = ndimage.binary_dilation(mask, iterations=6) & ~ndimage.binary_dilation(mask, iterations=2)
            if not ring.any():
                break
            dark, skin = float(np.median(z[mask])), float(np.median(z[ring]))
            found = (dark, skin)
            new = dark + (skin - dark) * 0.5
            if abs(new - threshold) < 0.5:
                break
            threshold = new
        if found and found[1] - found[0] > 8:
            threshold = found[0] + (found[1] - found[0]) * level / 100
            grown = _grow(z, found[0], threshold, at)
            edge = None if grown is None else _outline(z, threshold, grown)
            if edge is not None:
                if bridge:
                    edge = edge[ConvexHull(edge).vertices]
                if smooth:
                    size, edge = area(simplify(edge, 0.15)), simplify(smoothed(edge, smooth), 0.15)
                    edge = edge.mean(0) + (edge - edge.mean(0)) * np.sqrt(size / area(edge))
                else:
                    edge = simplify(edge, 0.15)
                return edge + [x0 + 0.5, y0 + 0.5]
    return None


def _touches_side(mask):
    return bool(mask[0].any() or mask[-1].any() or mask[:, 0].any() or mask[:, -1].any())
