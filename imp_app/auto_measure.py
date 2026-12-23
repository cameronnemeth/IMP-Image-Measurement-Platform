# =============================================================================
# auto_measure.py: measures the whale by itself in Length and Body condition
# =============================================================================
# When one of those tools is chosen and the photo has no length yet:
#   one whale found       it is measured straight away
#   two or more found     the day's sheet chooses when it is clear (core/choose.py:
#                         calf, mother, left/right...) and that one is measured;
#                         otherwise they are marked, and you click the one you want
#   none found            you click the whale
# Esc at any time: draw it by hand. If it took the wrong whale, click the right
# one (until you have changed something).
#
# The model works in the background, so the window never freezes. What it does
# is in core/model.py.
# =============================================================================

from concurrent.futures import ThreadPoolExecutor

import numpy as np
from PySide6.QtCore import QObject, QTimer, Signal

from . import preferences
from .core import measurements as ms
from .core import model, species
from .core.choose import choose, wants_calf

WAIT = 300                   # ms on a photo before it starts, so you can page through photos quickly


class AutoMeasure(QObject):
    done = Signal(int, object)                             # job number, result
    said = Signal(str)                                     # a line for above the photo

    def __init__(self, canvas):
        super().__init__(canvas)
        self.canvas, self.job = canvas, 0
        self.worker = ThreadPoolExecutor(1)
        self.timer = QTimer(self, singleShot=True, interval=WAIT)
        self.timer.timeout.connect(self._look_for_whales)
        self.done.connect(self._finished)
        self.new_photo()

    def new_photo(self):
        self.stop()
        self.found = self.seen = self.about = None         # whales in the photo, and the last one measured
        self.picked = ""                                   # why the sheet chose this whale, if it did
        self.by_hand = self.tried = False

    def stop(self):
        """Whatever the model is doing no longer matters."""
        self.job += 1
        self.timer.stop()
        self._show("")

    def close(self):
        self.stop()
        self.worker.shutdown(wait=False, cancel_futures=True)

    def _show(self, state, text=""):
        self.state, self.text = state, text
        self.canvas.marks = (self.found or []) if state == "choose" else []
        self.canvas.picking = bool(state)
        self.canvas.update()
        if text:
            self.said.emit(text)

    # ---- Starting ------------------------------------------------------------------
    def start(self, tool):
        """Length or Body condition was chosen."""
        self.stop()
        c = self.canvas
        lengths = [i for i, m in enumerate(c.items) if m["kind"] == "length"]
        if c.image is None or self.by_hand or model.why_not(preferences.model_folders()):
            return
        if lengths:
            bare = [i for i in lengths if not c.items[i].get("widths") and c.items[i]["name"].strip().upper() == "TL"]
            if tool == "body" and bare:
                c.select(bare[0])
                self.widths(c.options["segments"], c.options["group"])
            return
        if self.found is not None or self.tried:
            self._choose()
        else:
            self._show("looking", "Looking for the whale...  You can also click it.  Esc: draw it by hand.")
            self.timer.start()

    def cancel(self):
        """Esc: you draw it yourself."""
        self.stop()
        self.by_hand = True
        self.said.emit("")

    def _choose(self):
        n = len(self.found or [])
        self._show("choose", (f"There are {n} whales here.  Click the one to measure.  " if n > 1 else
                              "Click the middle of the whale to measure.  ") + "Esc: draw it by hand.")

    def _run(self, work):
        self.job += 1
        job, folders = self.job, preferences.model_folders()

        def go():
            try:
                result = work(model.load(folders), lambda: job != self.job)
            except Exception as error:
                result = error
            if job == self.job:
                self.done.emit(job, result)
        self.worker.submit(go)

    def _look_for_whales(self):
        photo, sheet = self.canvas.colors(), getattr(self.canvas, "sheet", None) or {}

        def work(about, stop):
            found = model.whales(photo, about, stop, calf=wants_calf(sheet.get("role", ""), sheet.get("which", "")))
            which, why = choose(found, sheet.get("role", ""), sheet.get("which", "")) if found else (None, "")
            seen = model.look(photo, found[which].mean(0), about) if which is not None and not stop() else None
            return {"about": about, "found": found, "seen": seen, "picked": why if len(found) > 1 and seen is not None else ""}
        self._run(work)

    # ---- Clicking a whale --------------------------------------------------------------
    def click(self, spot):
        """True if the click was for choosing a whale."""
        if not self.state:
            m = self.canvas.current() or (self.canvas.items[0] if len(self.canvas.items) == 1 else None)
            if not self.canvas.resting or not m or not untouched(m) or model.why_not(preferences.model_folders()):
                return False
        self.timer.stop()
        photo = self.canvas.colors()
        self._show("measuring", "Measuring the whale you clicked...")
        self._run(lambda about, stop: {"about": about, "seen": model.look(photo, spot, about), "clicked": True})
        return True

    # ---- The model is done -----------------------------------------------------------------
    def _finished(self, job, result):
        if job != self.job:
            return                                         # another photo or tool by now
        if isinstance(result, Exception):
            self.cancel()
            return self.said.emit(f"It could not be measured automatically ({result}). Draw it by hand: "
                                  + species.how_to_click())
        self.about = result["about"]
        self.found = result.get("found", self.found)
        self.picked = result.get("picked", "") if "found" in result else ""
        seen = result["seen"]
        if "widths" in result:
            self._show("")
            self.seen = seen
            return self._place_widths(*result["widths"])
        if seen is None:
            if self.canvas.resting:
                self._show("")
                return self.said.emit("No whale was found there. Click near the middle of its body.")
            return self._choose()
        self._put(seen)

    def _put(self, seen):
        c, o = self.canvas, self.canvas.options
        old = next((m for m in c.items if m["kind"] == "length" and untouched(m)), None)
        with_widths = bool(old["widths"]) if old else c.tool != "length"
        if old and self.seen is not None and model.same_whale(seen, self.seen):
            self._show("")
            return self.said.emit("That is the whale already measured. " + self._advice(old))
        m = model.measurement(seen, old["name"] if old else c.namer(c.tool), o["segments"], o["group"], self.about, with_widths,
                              o["line"])
        self.seen, self.tried = seen, True
        self._show("")
        c.put(m, old)
        self.said.emit(self._advice(m))

    def _advice(self, m):
        text = "Check every point and drag any that are off.  Wrong whale? Click the right one."
        if self.picked:
            text = f"{len(self.found)} whales: measured {self.picked}.  " + text
        if m["model"]["sure"] < model.NOT_SURE or m["model"]["strays"]:
            text = "It is not sure about part of this whale, so check closely.  " + text
        if self.about["species"] != species.now["id"]:
            text = (f"Species is set to {species.now['name']}, but the model learned from "
                    f"{self.about['species'].replace('_', ' ')}s.  ") + text
        return text

    # ---- Widths for a length that is already there ---------------------------------------------
    def widths(self, segments, group):
        """Adds widths to the selected length, or starts them again."""
        c, m = self.canvas, self.canvas.current()
        if self.by_hand or model.why_not(preferences.model_folders()):
            return self._place_widths(segments, group)
        if self.seen is not None and model.fits(m, self.seen):
            return self._place_widths(segments, group)
        photo, middle = c.colors(), np.array(m["points"]).mean(0)
        self._show("measuring", "Finding the edges of the body...")
        self._run(lambda about, stop: {"about": about, "seen": model.look(photo, middle, about), "widths": (segments, group)})

    def _place_widths(self, segments, group):
        c = self.canvas
        if c.current() is None or c.current()["kind"] != "length":
            return
        if self.seen is not None and not self.by_hand and model.fits(c.current(), self.seen):
            c.edit(lambda m: model.add_widths(m, self.seen, segments, group, self.about))
        else:
            c.edit(lambda m: ms.add_widths(m, c.shape, segments, group))
        c.tool_done.emit()
        self.said.emit("Check every point and drag any that are off.")


def untouched(m):
    """Measured by the model, and nothing changed since."""
    made, w = m.get("model"), m.get("widths")
    return bool(made) and np.array_equal(m["points"], made["points"]) and \
        (not w or (np.array(w["state"]) == "model").all())
