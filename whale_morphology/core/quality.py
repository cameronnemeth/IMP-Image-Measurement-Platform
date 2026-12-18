# =============================================================================
# core/quality.py: the quality check
# =============================================================================
# Six things are scored for each photo: 1 (good), 2 (medium) or 3 (poor), as
# in Christiansen et al. (2018) and van Aswegen et al. (2024, 2025). Only the
# raw scores are saved. Which images to leave out is decided later, in the
# analysis scripts.
#
# The checks, their names in the .csv and their wording are in the species
# profile (core/species.py).
# =============================================================================

from . import species


def checks():
    return species.now["quality"]


def names():
    return [c["name"] for c in checks()]


def clean(scores):
    """Every score by name: 1, 2, 3, or None if it was not scored."""
    scores = scores if isinstance(scores, dict) else {}
    return {name: scores.get(name) if scores.get(name) in (1, 2, 3) else None for name in names()}


def scored(scores):
    return sum(scores[name] is not None for name in names())


def rows(scores):
    """The lines for the .csv: always all six, NA if not scored."""
    return [[name, "NA" if scores[name] is None else scores[name], "Score"] for name in names()]
