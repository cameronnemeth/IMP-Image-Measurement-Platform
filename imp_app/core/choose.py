# =============================================================================
# choose.py: which whale to measure, when the model finds more than one
# =============================================================================
# Uses what the day's photogrammetry sheet says about the whale: its role and
# "which whale to measure". When it isn't clear, nothing is chosen and a
# person clicks. A wrong choice can always be put right by clicking another
# whale.
#
#   one whale found     that one, whatever the sheet says (you see it when you
#                       review it, and calves are often alone at the surface)
#   calf                the smallest whale, if it is clearly the smallest.
#                       Calves are born at about a third of their mother's length
#   mother              the whale closest to the calf (the smallest whale)
#   left / right        the whales' OWN left and right, from the way they face
#                       (not the screen's): only when they face about the same way
#   front / back        furthest ahead or behind, the way they face
#   top / bottom        the screen's top and bottom
#   middle              with three or more whales, the one in the middle
# =============================================================================

import numpy as np

from . import species

CALF = 0.85                # a calf is less than this share of the length of the next smallest whale
CLOSER = 0.75              # the mother is this much closer to the calf than any other whale
APART = 0.25               # whales must be this share of a body length apart for left/right etc.


def wants_calf(role="", which=""):
    """Does the sheet say calf or mother? Then a calf is looked for beside each whale."""
    text = f"{role or ''} {which or ''}".lower()
    return any(w in text for w in ("calf", "mother", "mom")) or species.group_for(role or "") == "calf"


def choose(found, role="", which=""):
    """found: (rostrum, notch) of each whale. role and which: from the day's
    sheet. Gives (which one, or None, and why)."""
    if not found:
        return None, "no whale was found"
    if len(found) == 1:
        return 0, "the only whale"
    found = [np.asarray(f, float) for f in found]
    words = f"{which or ''}".lower()
    role = f"{role or ''}".lower()
    size = np.array([np.hypot(*(f[0] - f[1])) for f in found])
    middle = np.array([f.mean(0) for f in found])
    order = np.argsort(size)
    calf_clear = size[order[0]] < CALF * size[order[1]]
    wants_mother = any(w in f"{role} {words}" for w in ("mother", "mom"))
    wants_calf = not wants_mother and ("calf" in words or "calf" in role or species.group_for(role) == "calf")

    if wants_calf and calf_clear:
        return int(order[0]), "the calf: the smallest whale"
    if wants_mother and calf_clear:
        calf = order[0]
        others = [i for i in range(len(found)) if i != calf]
        far = np.hypot(*(middle[others] - middle[calf]).T)
        near = np.argsort(far)
        if len(others) == 1 or far[near[0]] < CLOSER * far[near[1]]:
            return int(others[near[0]]), "the mother: the whale closest to the calf"

    pick, why = by_words(found, size, middle, words)
    if pick is not None:
        return pick, why
    if wants_calf:
        return None, "the sheet says calf, but no whale is clearly the smallest"
    if wants_mother:
        return None, "the sheet says mother, but it isn't clear which whale is beside the calf"
    if not role:
        return None, f"{len(found)} whales, and no role in a photogrammetry sheet"
    return None, f"{len(found)} whales, and the sheet says {role}" + (f" ({which})" if which else "")


def by_words(found, size, middle, words):
    """left, right, front, back, top, bottom or middle in the sheet."""
    gap = APART * np.median(size)

    def extreme(along, biggest, name):
        values = middle @ along
        order = np.argsort(values)
        best, next_one = (order[-1], order[-2]) if biggest else (order[0], order[1])
        if abs(values[best] - values[next_one]) < gap:
            return None, ""
        return int(best), name

    heading = np.array([(f[0] - f[1]) / max(np.hypot(*(f[0] - f[1])), 1e-9) for f in found])
    together = np.hypot(*heading.sum(0)) / len(found)         # 1: all face the same way, 0: all different
    ahead = heading.sum(0) / max(np.hypot(*heading.sum(0)), 1e-9)
    right_side = np.array([-ahead[1], ahead[0]])               # the whales' own right (y goes down the screen)

    has = lambda *w: any(x in words for x in w)
    if has("left") != has("right") and together > 0.7:
        if has("right"):
            return extreme(right_side, True, "the whale on the right (the whales' own right, from the sheet)")
        return extreme(right_side, False, "the whale on the left (the whales' own left, from the sheet)")
    if has("front", "ahead", "lead") != has("back", "behind", "trail") and together > 0.7:
        if has("front", "ahead", "lead"):
            return extreme(ahead, True, "the whale in front (from the sheet)")
        return extreme(ahead, False, "the whale behind (from the sheet)")
    if has("top", "upper") != has("bottom", "lower"):
        down = np.array([0.0, 1.0])
        if has("bottom", "lower"):
            return extreme(down, True, "the whale at the bottom of the photo (from the sheet)")
        return extreme(down, False, "the whale at the top of the photo (from the sheet)")
    if has("middle", "center", "centre") and len(found) >= 3:
        centre = middle.mean(0)
        spread = middle - centre
        axis = np.linalg.svd(spread, full_matrices=False)[2][0]
        values = spread @ axis
        order = np.argsort(values)
        mid = order[len(order) // 2]
        if len(found) % 2 == 1:
            return int(mid), "the whale in the middle (from the sheet)"
    return None, ""
