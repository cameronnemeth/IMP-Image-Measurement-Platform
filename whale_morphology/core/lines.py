# =============================================================================
# core/lines.py: the line down the whale, its length, and where widths cross it
# =============================================================================
# Three ways to join the same clicks:
#   smooth         a curve that passes THROUGH every click (the default)
#   morphometrix   called Bezier in the app: MorphoMetriX's curve. It passes through the first and last
#                  click but only NEAR the middle ones, so on a bent whale it
#                  cuts the corner and comes out slightly short.
#   straight       straight pieces from click to click
#
# All positions are in image pixels: (0, 0) is the top left corner of the
# image and the middle of the first pixel is (0.5, 0.5), as in MorphoMetriX.
# =============================================================================

from math import comb

import numpy as np
from scipy.interpolate import CubicSpline

LINE_TYPES = {
    "smooth": "Smooth (through points)",
    "morphometrix": "Bezier (near points)",
    "straight": "Straight pieces",
}
STEPS = 2000          # how finely a curve is worked out


def clean(points):
    """The clicks as an array, without repeats (a double-click can add one)."""
    kept = []
    for p in points:
        p = np.asarray(p, float)
        if not kept or np.hypot(*(p - kept[-1])) > 1e-6:
            kept.append(p)
    return np.array(kept).reshape(-1, 2)


def trace(points, kind="smooth"):
    """The line as many closely spaced positions (an N x 2 array)."""
    p = clean(points)
    if len(p) < 2:
        return p
    t = np.linspace(0, 1, STEPS + 1)
    if len(p) == 2:
        return p[0] + t[:, None] * (p[1] - p[0])
    if kind == "morphometrix":                     # a Bezier curve: clicks are "control points"
        n = len(p) - 1
        return sum(comb(n, i) * ((1 - t) ** (n - i) * t ** i)[:, None] * p[i] for i in range(n + 1))
    along = np.r_[0, np.cumsum(np.hypot(*np.diff(p, axis=0).T))]
    if kind == "straight":
        at = np.union1d(t * along[-1], along)      # keep every corner
        return np.c_[np.interp(at, along, p[:, 0]), np.interp(at, along, p[:, 1])]
    return CubicSpline(along, p)(t * along[-1])


def distance_along(line):
    return np.r_[0, np.cumsum(np.hypot(*np.diff(line, axis=0).T))]


def length(points, kind="smooth"):
    """Length in pixels."""
    line = trace(points, kind)
    return float(distance_along(line)[-1]) if len(line) > 1 else 0.0


def all_lengths(points):
    """The length by each line type, from the same clicks."""
    return {kind: length(points, kind) for kind in LINE_TYPES}


def stations(points, fractions, kind="smooth"):
    """Where widths cross the line: equally spaced by distance ALONG it.
    Returns (centers, sideways), where sideways is a 1-pixel step at a right
    angle to the body at each one."""
    line = trace(points, kind)
    s = distance_along(line)
    at = np.asarray(fractions, float) * s[-1]
    pos = lambda d: np.c_[np.interp(d, s, line[:, 0]), np.interp(d, s, line[:, 1])]
    # Direction of the body. Straight pieces have corners, so there it is taken
    # over a longer stretch (5% of the body); otherwise over a tiny one.
    reach = s[-1] * (0.025 if kind == "straight" else 0.001)
    step = pos(np.minimum(at + reach, s[-1])) - pos(np.maximum(at - reach, 0))
    step /= np.maximum(np.hypot(*step.T), 1e-12)[:, None]
    return pos(at), np.c_[-step[:, 1], step[:, 0]]
