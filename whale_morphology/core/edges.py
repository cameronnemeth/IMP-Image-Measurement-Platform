# =============================================================================
# core/edges.py: from the points a model finds to widths at exact steps
# =============================================================================
# Used by the app and by training/train_body_condition.py, so that both give
# the same widths. Needs only numpy.
#
# A model finds the edge well, but a point can slide along it, and under foam
# or where a pectoral fin joins the body, one can land somewhere else. So each
# point is turned into how far along the body it is, and how far out. Points
# that are not near their own step are left out, and filled in from the rest.
# =============================================================================

import numpy as np

STEP = np.arange(5, 100, 5) / 100
FAR = 0.035                  # a point this far (of body length) from its own step is a stray
SURE = 0.5                   # and so is one the model is less sure of than this


def join(p, sure, length):
    """One answer from two looks at the same whale: p is 2 x points x 2. Their
    average, or the surer one where they disagree."""
    apart = np.hypot(*(p[0] - p[1]).T) > 0.02 * length
    best = np.where((sure[0] >= sure[1])[:, None], p[0], p[1])
    return np.where(apart[:, None], best, p.mean(0)), np.where(apart, sure.max(0) * 0.5, sure.mean(0))


def _curve(x, y, at):
    """A smooth curve through the points, read at some places."""
    slope = np.gradient(y, x)
    i = np.clip(np.searchsorted(x, at, "right") - 1, 0, len(x) - 2)
    h = x[i + 1] - x[i]
    t = np.clip((at - x[i]) / h, 0, 1)
    return ((1 + 2 * t) * (1 - t) ** 2 * y[i] + t * (1 - t) ** 2 * h * slope[i]
            + t * t * (3 - 2 * t) * y[i + 1] + t * t * (t - 1) * h * slope[i + 1])


def out_at(line, side, sure, steps=STEP):
    """How far out the edge is at each step of the body line (many points,
    rostrum to notch), and which of the model's points were left out.
    Positive is one side of the line and negative the other."""
    far = np.r_[0, np.cumsum(np.hypot(*np.diff(line, axis=0).T))]
    total, way = far[-1], np.gradient(line, axis=0)
    way /= np.maximum(np.hypot(*way.T), 1e-9)[:, None]
    away = side[:, None] - line[None]
    # The place on the line that is square to the point, near its own step
    off_step = np.abs(far[None] / total - STEP[:, None])
    square = np.abs((away * way[None]).sum(-1)) + np.where(off_step > 2 * FAR, 1e9, 0)
    k = square.argmin(1)
    d, w = away[np.arange(len(side)), k], way[k]
    along, out = far[k] / total, d[:, 0] * w[:, 1] - d[:, 1] * w[:, 0]
    which = np.sign(np.median(out)) or 1
    good = (sure >= SURE) & (np.abs(along - STEP) < FAR) & (out * which > 0) & (square[np.arange(len(side)), k] < 0.01 * total)
    if good.sum() < 5:
        good = out * which > 0
    x, y = np.r_[0, along[good]], np.r_[0, out[good]]
    order = np.argsort(x)
    x, y = x[order], y[order]
    keep = np.r_[True, np.diff(x) > 0.005]
    return _curve(x[keep], y[keep], np.asarray(steps)), ~good
