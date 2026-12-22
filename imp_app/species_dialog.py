# =============================================================================
# species_dialog.py: the window to make a new species, or change one
# =============================================================================
# The quality checks are copied from humpback. Their wording can be changed in
# the species' own file (the species menu in the left panel, Open the species folder).
# =============================================================================

import copy

from PySide6.QtWidgets import QDialog, QDialogButtonBox, QFormLayout, QLineEdit, QVBoxLayout

from .core import species
from .panels import DoubleSpin, label


def _split(text):
    return [t.strip() for t in text.split(",") if t.strip()]


class SpeciesDialog(QDialog):
    def __init__(self, parent, profile=None):
        super().__init__(parent)
        self.old = profile
        d = profile or species.blank("x")
        self.setWindowTitle("Change species" if profile else "New species")
        self.setMinimumWidth(560)
        self.name = QLineEdit(d["name"] if profile else "")
        self.name.setPlaceholderText("For example: Spinner dolphin")
        self.landmarks = QLineEdit(", ".join(d["landmarks"]))
        self.groups = QLineEdit(", ".join(g["name"] for g in d["groups"]))
        self.tail = DoubleSpin()
        self.tail.setDecimals(0)
        self.tail.setRange(50, 100)
        self.tail.setValue(d.get("tail_from", 100))
        self.tail.setSuffix(" %")
        form = QFormLayout()
        form.setSpacing(8)
        for text, w, note in (
                ("Name", self.name, ""),
                ("Landmarks", self.landmarks, "What to click along the body, in order, separated by commas. Length runs from "
                                              "the first to the last."),
                ("Groups", self.groups, "Animals with different body shapes, separated by commas. The first is the usual one. "
                                        "Leave empty for none."),
                ("Body ends at", self.tail, "Widths past this point cross the tail fin (95% on a humpback), so they are left "
                                            "alone: moving one doesn't move the body's handles, and moving the body's handles "
                                            "doesn't move it.")):
            form.addRow(text, w)
            if note:
                form.addRow("", label(note, "note"))
        self.buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        self.ok = self.buttons.button(QDialogButtonBox.Save)
        lay = QVBoxLayout(self)
        lay.setSpacing(12)
        lay.addWidget(label("Everything starts as a copy of humpback, so only change what is different. Settle the landmarks "
                            "and groups before you measure many animals." if not profile else
                            "Changing landmarks or groups after you have measured animals makes the older ones "
                            "inconsistent.", "good" if not profile else "warning"))
        lay.addLayout(form)
        lay.addWidget(self.buttons)
        for w in (self.name, self.landmarks):
            w.textChanged.connect(self._check)
        self._check()

    def _check(self):
        self.ok.setEnabled(bool(self.name.text().strip()) and len(_split(self.landmarks.text())) >= 2)

    def profile(self):
        name = self.name.text().strip()
        d = copy.deepcopy(self.old) if self.old else species.blank(name)
        d.update(name=name, landmarks=_split(self.landmarks.text()), tail_from=self.tail.value(),
                 groups=species.make_groups(_split(self.groups.text()), d["groups"]))
        return d
