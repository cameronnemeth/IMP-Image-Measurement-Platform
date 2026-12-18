# =============================================================================
# core/quality.py: the quality check
# =============================================================================
# Six things are scored for each photo: 1 (good), 2 (medium) or 3 (poor), as
# in Christiansen et al. (2018) and van Aswegen et al. (2024, 2025). Only the
# raw scores are saved. Which images to leave out is decided later, in the
# analysis scripts.
#
# The names below are the ones in the .csv. Don't change them: scripts look
# for them. The wording can be changed freely.
# DRAFT WORDING: to be replaced by the lab's own instructions.
# =============================================================================

CHECKS = [
    # name in the .csv, title, what to look at, (what 1, 2 and 3 mean)
    ("quality_focus", "Focus", "How sharp is the whale?",
     ("sharp", "slightly blurry", "too blurry to see the edges")),
    ("quality_roll", "Roll", "Is the whale turned onto its side?",
     ("flat, back facing straight up", "slightly rolled", "clearly rolled")),
    ("quality_pitch", "Pitch", "Is the head or tail tipped up or down?",
     ("level", "slightly tipped", "clearly tipped, such as diving")),
    ("quality_arch", "Arch", "Is the back bent up or down?",
     ("straight", "slightly arched", "clearly arched")),
    ("quality_length", "Length measurability", "Can you see the rostrum tip and the fluke notch?",
     ("both clear", "one is hard to see", "one can't be placed")),
    ("quality_width", "Width measurability", "Can you see both edges of the body?",
     ("clear all the way along", "partly hidden", "mostly hidden")),
]
NAMES = [c[0] for c in CHECKS]


def clean(scores):
    """Every score by name: 1, 2, 3, or None if it was not scored."""
    scores = scores if isinstance(scores, dict) else {}
    return {name: scores.get(name) if scores.get(name) in (1, 2, 3) else None for name in NAMES}


def scored(scores):
    return sum(scores[name] is not None for name in NAMES)


def rows(scores):
    """The lines for the .csv: always all six, NA if not scored."""
    return [[name, "NA" if scores[name] is None else scores[name], "Score"] for name in NAMES]
