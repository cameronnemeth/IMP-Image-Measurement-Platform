# =============================================================================
# held.py: keeps the photos of model_performance out of training, always
# =============================================================================
# Every photo in D:\IMP\checks\model_performance (and the folders in it)
# is for testing the model, so it must never learn from them. They are
# recognized by what is in the photo, so another name, size or file type makes
# no difference. Used twice:
#   add_to_training.py        doesn't add them. Other photos of the same flight
#                             may show the same whales, so they go to 3_test
#   train_body_condition.py   looks once more before training, and takes out
#                             any that got into 2_train
# =============================================================================

import os
import re
import sys

import cv2
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from read_morphometrix import open_image  # noqa: E402

FOLDER = os.path.join("checks", "model_performance")
OLD_FOLDER = "model_performance"            # where it was before 1.0.1, still looked in
SAME_PHOTO = 1.5                  # photos that differ less than this (gray levels, 0-255) are the same
OTHER_PHOTO = 4                   # and more than this, with the same name, are different photos


def seen_as(image):
    """A tiny gray copy, to recognize the photo whatever its size or file type."""
    return cv2.resize(cv2.cvtColor(image, cv2.COLOR_BGR2GRAY), (96, 54), interpolation=cv2.INTER_AREA)


def flight_of(name):
    """2026.01.28.03 from 2026.01.28.03.04. Blank for other names."""
    found = re.match(r"(\d{4}\.\d\d\.\d\d\.\d+)\.\d+", name)
    return found[1] if found else ""


class Held:
    """The photos that are kept for testing."""
    def __init__(self, training):
        self.looks, self.names = [], []
        home = os.path.dirname(os.path.normpath(training))
        walks = [w for f in (FOLDER, OLD_FOLDER) for w in os.walk(os.path.join(home, f))]
        for here, _, files in walks:
            for n in sorted(files):
                stem, kind = os.path.splitext(n)
                if kind.lower() not in (".png", ".jpg", ".jpeg", ".tif", ".tiff") or re.search(r"-measure(d|ments)(_\d+)?$", stem):
                    continue
                if stem in self.names and os.path.basename(here) != "manual_measurements":
                    continue                               # the same photos are in every automated_measurements folder
                image = open_image(os.path.join(here, n))
                if image is None:
                    raise OSError(f"This test photo can't be read, so training can't be kept apart from it: {os.path.join(here, n)}")
                self.names.append(stem)
                self.looks.append(seen_as(image).ravel().astype(float))
        self.flights = {flight_of(n) for n in self.names} - {""}

    def __contains__(self, photo):
        """photo: (name, its tiny copy)."""
        name, look = photo
        if not self.looks:
            return False
        off = np.abs(np.array(self.looks) - np.asarray(look, float).ravel()).mean(1)
        return bool(off.min() < SAME_PHOTO or any(o < OTHER_PHOTO for n, o in zip(self.names, off) if n == name))
