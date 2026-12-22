# =============================================================================
# core/shape.py: first guesses for the widths, from the average whale
# =============================================================================
# average_shape.json holds, for calves and for everyone else, the average of
# (width / total length) at 5-95% of the body, and how widths vary together
# (a whale that is wide at 45% is usually wide at 50% too). It comes from the
# 1,459 whales measured in 2026.
#
# guess() places every handle. Handles you have placed count as known, and the
# others are moved to the most likely place given those. In statistics terms:
# handles follow a multivariate normal distribution, and this is its mean,
# conditional on the handles you placed.
#
# The two sides may differ a little (line not quite in the middle), so moving
# a handle on one side moves its own side more than the other.
#
# LEARNING: when you save, a whale you corrected (at least MIN_PLACED handles
# placed by hand) joins the average on this computer. Whales where you
# accepted nearly every guess are left out, so the app does not teach itself
# its own guesses.
# =============================================================================

import json
import os

import numpy as np

from . import species

MIN_PLACED = 6
OFF_CENTER = 0.004       # how far the line is typically off center (share of length)
CLICK_NOISE = 0.0008     # how exact a placed handle is (share of length)
# Widths past species.tail() cross the fluke, which says nothing about the
# body: these handles never affect the others, or follow them.

_here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
with open(os.path.join(_here, "resources", "average_shape.json"), encoding="utf-8") as f:
    _REF = json.load(f)
GRID = np.array(_REF["percent"]) / 100


class ShapeModel:
    """The average whale, plus the whales learned on this computer."""

    def __init__(self, learned_file=None):
        self.open(learned_file)

    def open(self, learned_file):
        """The shapes of the species in use, plus those learned for it."""
        self.file = learned_file
        self.learned = {}
        if learned_file and os.path.isfile(learned_file):
            try:
                with open(learned_file, encoding="utf-8") as f:
                    self.learned = json.load(f)
            except (OSError, ValueError):
                self.learned = {}            # unreadable: start from the average whale
        self._work_out()

    def _work_out(self):
        self.stats = {}
        for g in species.now["groups"]:
            group, start = g["id"], _REF.get(g.get("shape"), _REF["adult"])
            n = min(start["n"], species.now.get("shape_counts_as") or start["n"])
            mean, cov = np.array(start["mean"]), np.array(start["cov"])
            new = np.array([w["ratios"] for w in self.learned.values() if w["group"] == group])
            if len(new):                     # combine the two sets of whales
                m, total = len(new), n + len(new)
                gap = new.mean(0) - mean
                spread = (new - new.mean(0)).T @ (new - new.mean(0))
                cov = (cov * (n - 1) + spread + np.outer(gap, gap) * n * m / total) / (total - 1)
                mean = mean + gap * m / total
            self.stats[group] = (mean, cov)

    def count(self):
        return len(self.learned)

    def learn(self, key, group, ratios):
        """Adds (or updates) one whale. key = the image's path."""
        ratios = [float(r) for r in ratios]
        if len(ratios) != len(GRID) or not all(0 < r < 0.6 for r in ratios):
            return False
        self.learned[key] = {"group": group, "ratios": ratios}
        self._work_out()
        self._store()
        return True

    def forget(self):
        self.learned = {}
        self._work_out()
        self._store()

    def _store(self):
        if self.file:
            os.makedirs(os.path.dirname(self.file), exist_ok=True)
            with open(self.file + ".tmp", "w", encoding="utf-8") as f:
                json.dump(self.learned, f)
            os.replace(self.file + ".tmp", self.file)

    def guess(self, fractions, group="adult", known=None):
        """Distance from the line to the body edge on each side, as a share of
        total length: an array of shape (2, number of widths).
        known: same shape, with nan for handles you have not placed."""
        x = np.asarray(fractions, float)
        mean, cov = self.stats.get(group) or self.stats[species.group_ids()[0]]
        # Widths at other percentages are read between the 5% steps (0 at the tips)
        ends = np.r_[0, GRID, 1]
        to = np.array([np.interp(x, ends, np.r_[0, row, 0]) for row in np.eye(len(GRID))]).T
        half, spread = to @ mean / 2, to @ cov @ to.T / 4
        shift = OFF_CENTER ** 2 * np.exp(-0.5 * ((x[:, None] - x[None]) / 0.2) ** 2)
        mu = np.r_[half, half]
        if known is None:
            return mu.reshape(2, -1)
        known = np.asarray(known, float).ravel()
        average = mu.copy()
        fluke = np.r_[x, x] > species.tail()
        have = ~np.isnan(known) & ~fluke
        if have.any():
            sigma = np.block([[spread + shift, spread - shift], [spread - shift, spread + shift]])
            inner = sigma[np.ix_(have, have)] + np.eye(have.sum()) * CLICK_NOISE ** 2
            mu = mu + sigma[:, have] @ np.linalg.solve(inner, known[have] - mu[have])
        mu[fluke] = average[fluke]
        mu = np.where(np.isnan(known), mu, known)       # your handles stay exactly where you put them
        return np.maximum(mu, 0.002).reshape(2, -1)
