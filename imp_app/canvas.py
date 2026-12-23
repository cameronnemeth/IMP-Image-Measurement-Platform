# =============================================================================
# canvas.py: the image, and everything you do on it with the mouse and keys
# =============================================================================
# Positions: "image" = pixels of the photo, "screen" = pixels of the window.
#     screen = image * scale + shift
# The photo itself is never changed: lines are drawn on top of it each time.
# =============================================================================

import copy
import math

import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QWidget

from . import drawing, theme
from .core import areas, lines
from .core import measurements as ms

REACH = 13               # how close (screen pixels) the mouse must be to grab a point
DRAG = 4                 # moving less than this counts as a click, not a drag
MAX_ZOOM = 60.0
MAX_UNDO = 200

HINTS = {
    "": "Drag a point or handle to move it.  Click the line to add a point.  Right-click a point to remove "
            "it.  Click a white handle to lock it in, or a placed one to have it guessed again.  Right-click a handle if its "
            "edge is hidden.",
    "length": "Click along the body.  Double-click, right-click or Enter to finish.  Backspace: undo a "
              "point.  Esc: cancel.",
    "body": "Add more points if the body is bent. The widths then appear.",      # after the species' landmarks
    "area": "Click around the edge.  Double-click, right-click or Enter to close the shape.  Backspace: undo "
            "a point.  Esc: cancel.",
    "fill": "Click the dark part of a blowhole.  Click its outline to add a point, right-click a point to remove "
            "it, or drag points to move them.",
}


def tool_for(m):
    """The tool a measurement belongs to."""
    return ("fill" if m.get("fill") else "area") if m["kind"] == "area" else "body" if m.get("widths") else "length"


class Canvas(QWidget):
    changed = Signal()               # a measurement was added, moved or removed
    picked = Signal()                # a different measurement was selected
    moving = Signal()                # something is being dragged (update the numbers)
    message = Signal(str)            # a short note for the bottom bar
    shown = Signal()                 # parts were hidden or shown
    tool_done = Signal()             # a length was finished: now clicks change things instead of drawing
    switch = Signal(str)             # something that belongs to another tool was picked

    def __init__(self, shape, style):
        super().__init__()
        self.shape, self.style_ = shape, style
        self.style_changed_by = None             # which panel last changed the look
        self.options = {"line": "smooth", "segments": 20, "group": "adult", "follow": True,
                        "level": 50, "bridge": True, "smooth": 0}
        self.auto, self.picking, self.marks = None, False, []      # see auto_measure.py
        self.namer = lambda tool, peek=False: "TL"           # main_window.py sets how names are chosen
        self.tool, self.resting = "body", False              # resting: clicks change what is there, and draw nothing
        self.show_, self.hidden = dict(drawing.SHOW), False      # parts ticked on; hidden: see set_hidden
        self.pixmaps, self.image, self._gray = [], None, None
        self.scale, self.shift = 1.0, np.zeros(2)
        self.angle, self._turned = 0.0, None             # turned on screen only (R): the photo and its files never are
        self.role = ""                                   # which whale to measure, from the day's sheet
        self.sheet = {}                                  # the day's sheet row for this photo (role, which)
        self.on_arrow = None                             # Up/Down when no point is under the mouse (quality check)
        self.mouse, self.inside = np.zeros(2), False      # where the mouse is, and if it is over the photo
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setMinimumSize(380, 300)
        self._zoom = QTimer(self, interval=15)
        self._zoom.timeout.connect(self._zoom_step)
        self._goal, self._anchor = 1.0, np.zeros(2)
        self.clear()

    # ---- The image -----------------------------------------------------------
    def clear(self):
        self.items, self.selected, self.drawing = [], None, None
        self.undone, self.done = [], []
        self.hover = self.grab = self.box = self.ghost = None      # ghost: where a click would add a point
        self._space = self._skip = self._fitted = False

    def show_image(self, image, items):
        self.clear()
        self.image, self.items, self._gray = image, items, None
        self.angle, self._turned = 0.0, None             # _turned: the whale's ends when it was last turned by itself
        self.selected = 0 if items else None
        # Smaller copies make zoomed-out views sharp and quick to draw
        self.pixmaps = [QPixmap.fromImage(image)]
        while min(self.pixmaps[-1].width(), self.pixmaps[-1].height()) > 700:
            last = self.pixmaps[-1]
            self.pixmaps.append(last.scaled(last.width() // 2, last.height() // 2,
                                            Qt.IgnoreAspectRatio, Qt.SmoothTransformation))
        self.fit()
        self.update()

    def close_image(self):
        self.clear()
        self.image, self.pixmaps, self._gray = None, [], None
        self.update()

    def gray(self):
        """The photo's brightness, as numbers (worked out when first needed)."""
        if self._gray is None:
            g = self.image.convertToFormat(QImage.Format_Grayscale8)
            flat = np.frombuffer(g.constBits(), np.uint8, g.bytesPerLine() * g.height())
            self._gray = flat.reshape(g.height(), g.bytesPerLine())[:, :g.width()].copy()
        return self._gray

    def colors(self):
        """The photo as numbers: height x width x (red, green, blue)."""
        g = self.image.convertToFormat(QImage.Format_RGB888)
        flat = np.frombuffer(g.constBits(), np.uint8, g.bytesPerLine() * g.height())
        return flat.reshape(g.height(), g.bytesPerLine())[:, :g.width() * 3].reshape(g.height(), g.width(), 3).copy()

    def put(self, m, old=None):
        """Adds a finished length, in place of an old one if given."""
        self.remember()
        i = next((i for i, x in enumerate(self.items) if x is old), len(self.items))
        self.items[i:i + 1] = [m]
        self.selected = i
        self._tell()
        self.tool_done.emit()

    # ---- Zoom and move ---------------------------------------------------------
    def _turn(self, p, back=False):
        a = math.radians(-self.angle if back else self.angle)
        c, s = math.cos(a), math.sin(a)
        p = np.asarray(p, float)
        return p @ np.array([[c, s], [-s, c]])

    def to_screen(self, p):
        return self._turn(p) * self.scale + self.shift

    def to_image(self, p):
        return self._turn((np.asarray(p, float) - self.shift) / self.scale, back=True)

    def _size(self):
        return np.array([self.image.width(), self.image.height()], float)

    def _bounds(self):
        """The turned photo's corners: (smallest x and y, width and height)."""
        w, h = self._size()
        corners = self._turn(np.array([[0, 0], [w, 0], [0, h], [w, h]], float))
        return corners.min(0), corners.max(0) - corners.min(0)

    def _fit_scale(self):
        size = self._bounds()[1]
        return float(min(self.width() / size[0], self.height() / size[1]) * 0.98)

    def fit(self):
        if self.image is None:
            return
        self._zoom.stop()
        self.scale = self._goal = self._fit_scale()
        low, size = self._bounds()
        self.shift = (np.array([self.width(), self.height()]) - size * self.scale) / 2 - low * self.scale
        self._fitted = True
        self.update()

    def flat(self):
        """The turn that lays the whale flat, head left or right as set in
        Preferences (left if turning by itself is off). None if no whale yet."""
        ends = self._whale_ends()
        if ends is None:
            return None
        d = ends[1] - ends[0]
        return -math.degrees(math.atan2(d[1], d[0])) + (180 if self.style_["all"].get("turn") == "Head right" else 0)

    def auto_turn(self):
        """Once the whale's line is there, turns the view by itself (Preferences:
        Turn the whale flat). Again only when another whale is measured, so R
        can still turn it back."""
        if self.style_["all"].get("turn", "Off") == "Off" or self.image is None:
            return
        ends = self._whale_ends()
        if ends is None:
            return
        if self._turned is not None:
            length = np.hypot(*(ends[1] - ends[0]))
            if np.hypot(*(ends - self._turned).T).max() < 0.15 * length:
                return                                     # the same whale: already turned for it
        self._turned = ends
        self.turn(self.flat())

    def turn(self, angle=None):
        """Turns the view (R): the whale lies flat. Again: back to how the photo
        is. The spot in the middle stays in the middle."""
        if self.image is None:
            return
        if angle is None:
            flat = self.flat()
            angle = 0.0 if self.angle or flat is None else flat
        middle = np.array([self.width() / 2, self.height() / 2])
        spot = self.to_image(middle)
        self.angle = float(angle) % 360
        if self._fitted:
            return self.fit()
        self.shift = middle - self._turn(spot) * self.scale
        self._goal = self.scale = max(self.scale, self._fit_scale())
        self._keep_in_view()
        self.update()

    def _whale_ends(self):
        """Rostrum and fluke notch of the whale being measured, if known."""
        m = self.current() or next((m for m in self.items if m["kind"] == "length"), None)
        if m is not None and m["kind"] == "length" and len(m["points"]) > 1:
            return np.array([m["points"][0], m["points"][-1]], float)
        if self.drawing and len(self.drawing) > 1:
            return np.array([self.drawing[0], self.drawing[-1]], float)
        if len(self.marks) == 1:
            return np.asarray(self.marks[0], float)
        return None

    def zoom(self, factor, at=None):
        """Glides to the new zoom, keeping the spot under the mouse still."""
        if self.image is None:
            return
        self._anchor = np.array([self.width() / 2, self.height() / 2]) if at is None else np.asarray(at, float)
        self._goal = float(np.clip(self._goal * factor, self._fit_scale(), MAX_ZOOM))
        self._fitted = self._goal == self._fit_scale()      # all the way out: the whole photo, centered
        self._zoom.start()

    def _zoom_step(self):
        new = self.scale * (self._goal / self.scale) ** 0.35
        if abs(self._goal / new - 1) < 0.004:
            new = self._goal
            self._zoom.stop()
        spot = self.to_image(self._anchor)
        self.scale = new
        self.shift = self._anchor - self._turn(spot) * new
        self._keep_in_view()
        self.update()

    def _keep_in_view(self):
        """The photo always covers the middle of the window. In a direction
        where all of it fits, it is centered."""
        low, size = self._bounds()
        view, size = np.array([self.width(), self.height()], float), size * self.scale
        middle = (view - size) / 2 - low * self.scale
        room = np.where(size > view, (size - view) / 2 + view * 0.35, 0)
        self.shift = np.clip(self.shift, middle - room, middle + room)

    def resizeEvent(self, event):
        if self._fitted:
            self.fit()

    def wheelEvent(self, event):
        steps = event.angleDelta().y() / 120 or event.pixelDelta().y() / 60
        at = event.position()
        self.zoom(1.28 ** steps, (at.x(), at.y()))

    # ---- Hiding lines ---------------------------------------------------------------
    def accept_guesses(self):
        """Every body handle that is still a guess counts as placed by you."""
        self.remember()
        ms.accept(self.items)
        self._tell()

    def set_hidden(self, hidden):
        """Hides what is drawn on the photo, to look underneath. "one" hides
        the selected measurement (until you change it or pick another), "all"
        hides everything, False shows it again. Only on screen: the saved
        picture always shows everything."""
        self.hidden = "all" if hidden == "one" and self.current() is None else hidden
        self.hover = self.ghost = None
        self._cursor()
        self.update()
        self.shown.emit()

    def set_shown(self, part, on):
        self.show_[part] = on
        self.hidden = False
        self.hover = None
        self.update()
        self.shown.emit()

    # ---- Undo --------------------------------------------------------------------
    def remember(self, state=None):
        """Call just BEFORE a change (or pass the state from before it)."""
        self.done = (self.done + [state if state is not None else copy.deepcopy(self.items)])[-MAX_UNDO:]
        self.undone = []

    def undo(self):
        if self.drawing:
            self._drop_last()
        elif self.done:
            self.undone.append(self.items)
            self._restore(self.done.pop())

    def redo(self):
        if self.undone and not self.drawing:
            self.done.append(self.items)
            self._restore(self.undone.pop())

    def _restore(self, items):
        self.items, self.hover, self.grab, self.ghost = items, None, None, None
        if not items:
            self.selected = None
        elif self.selected is None or self.selected >= len(items):
            self.selected = len(items) - 1
        self._match()
        self._tell()

    def _show_one(self):
        if self.hidden == "one":
            self.hidden = False

    def _tell(self):
        self._show_one()
        self.update()
        self.changed.emit()

    # ---- Changing measurements -----------------------------------------------------
    def current(self):
        return self.items[self.selected] if self.selected is not None else None

    def fits(self, m):
        """Can this be picked and changed now? While nothing is being drawn, anything can."""
        return self.resting or self.belongs(m)

    def belongs(self, m):
        """Does this measurement belong to the tool in use?"""
        return {"length": m["kind"] == "length", "body": m["kind"] == "length",
                "area": m["kind"] == "area", "fill": bool(m.get("fill"))}[self.tool]

    def _match(self):
        """Selects something that belongs to the tool in use, or nothing."""
        m = self.current()
        if m is None or not self.belongs(m):
            fitting = [i for i, m in enumerate(self.items) if self.belongs(m)]
            with_widths = [i for i in fitting if self.tool == "body" and self.items[i].get("widths")]
            self.selected = (with_widths or fitting or [None])[-1]

    def select(self, i):
        if i != self.selected:
            self.selected = i
            self._show_one()
            self.update()
            self.picked.emit()
            if not self.belongs(self.items[i]):
                self.switch.emit(tool_for(self.items[i]))

    def edit(self, change):
        """Runs change(measurement) on the selected one, with undo. For a
        length, handles you placed stay on the body edge."""
        m = self.current()
        if m is None:
            return
        self.remember()
        before = ms.handles(m) if m.get("widths") and ms.value(m) > 0 else None
        line = (m["points"], m.get("line"))
        change(m)
        if before is not None and m["widths"] and (m["points"], m.get("line")) != line:
            ms.line_changed(m, before, self.shape, self.options["follow"])
        self._tell()

    def remove(self, i):
        self.remember()
        del self.items[i]
        self.hover = None
        self.selected = min(i, len(self.items) - 1) if self.items else None
        self._match()
        self._tell()

    def refill(self, level, bridge, smooth=0, remember=True):
        """Finds a filled blowhole's edge again with new settings."""
        m = self.current()
        if not m or not m.get("fill"):
            return False
        edge = areas.fill(self.gray(), m["fill"]["click"], level, bridge, smooth)
        if edge is None:
            self.message.emit("No closed edge at that setting. Try a lower one.")
            return False
        if m["fill"].get("edited"):
            self.message.emit("The edge was drawn again, which replaced points you had changed. Undo brings them back.")
        if remember:
            self.remember()
        m["points"] = edge.tolist()
        m["fill"].update(level=level, bridge=bridge, smooth=smooth, edited=False)
        self._tell()
        return True

    def set_tool(self, tool, resting=False):
        self.cancel()
        self.tool, self.resting, self.hover, self.ghost = tool, resting, None, None
        self._show_one()
        self._match()
        self.message.emit("")
        self._cursor()
        self.update()
        self.picked.emit()                         # the panel on the right follows the tool

    def cancel(self):
        if self.drawing:
            self.drawing = None
            self.update()
            self.moving.emit()

    def _drop_last(self):
        self.drawing.pop()
        if not self.drawing:
            self.drawing = None
        self.update()
        self.moving.emit()

    def finish(self):
        """Ends the line or outline being drawn."""
        if not self.drawing:
            return
        points = lines.clean(self.drawing).tolist()
        need = 3 if self.tool == "area" else 2
        if len(points) < need:
            self.message.emit(f"At least {need} points are needed.")
            return
        self.remember()
        self.drawing = None
        name = self.namer(self.tool)
        if self.tool == "area":
            self.items.append(ms.new_area(name, points))
        else:
            m = ms.new_length(name, points, self.options["line"])
            if self.tool == "body":
                ms.add_widths(m, self.shape, self.options["segments"], self.options["group"])
            self.items.append(m)
        self.selected = len(self.items) - 1
        self._tell()
        if self.tool != "area":
            self.tool_done.emit()

    def _fill(self, at):
        edge = areas.fill(self.gray(), at, self.options["level"], self.options["bridge"],
                          self.options["smooth"])
        if edge is None:
            self.message.emit(f"Couldn't find the edge of {self.namer('fill', True)} there. Click its darkest part, or "
                              "outline it with the Area tool.")
            return
        self.remember()
        settings = {"click": list(map(float, at)), "level": self.options["level"],
                    "bridge": self.options["bridge"], "smooth": self.options["smooth"], "edited": False}
        self.items.append(ms.new_area(self.namer("fill"), edge, settings))
        self.selected = len(self.items) - 1
        self._tell()

    # ---- What is under the mouse -----------------------------------------------------
    def _find(self, at):
        """(item number, part, index): part is point, A or B. None if nothing."""
        if self.hidden == "all" or not self.show_["points"]:
            return None                            # can't be seen, so can't be moved by accident
        best, found = self._reach(), None

        def look(points, i, part):
            nonlocal best, found
            gaps = np.hypot(*(self.to_screen(points) - at).T)
            j = int(np.argmin(gaps))
            if gaps[j] < best:
                best, found = gaps[j], (i, part, j)

        order = sorted(range(len(self.items)), key=lambda i: i != self.selected)
        for i in order:
            m = self.items[i]
            if not self.fits(m) or m["kind"] == "area" and i != self.selected or (
                    self.hidden and i == self.selected):
                continue                           # its points only show when selected
            look(np.array(m["points"]), i, "point")
            if m.get("widths") and ms.value(m) > 0:
                _, a, b = ms.handles(m)
                look(a, i, "A")
                look(b, i, "B")
            if found and i == self.selected:
                break                              # the selected one goes first
        return found

    def _reach(self):
        """How close the mouse must be to grab a point: anywhere on its circle,
        and a little around it."""
        s, w, k = self.style_["line"], self.style_["widths"], self.grow()
        return max(REACH, max(s["size"], w["size"]) * k + max(s["thickness"], w["thickness"]) * k + 5)

    def _near_drawing(self, at):
        if not self.drawing:
            return None
        gaps = np.hypot(*(self.to_screen(self.drawing) - at).T)
        j = int(np.argmin(gaps))
        return j if gaps[j] < REACH else None

    def _touching(self, at):
        """The measurement whose line or shape is at this spot, or None."""
        spot = self.to_image(at)
        for i in reversed(range(len(self.items))):
            m = self.items[i]
            if m["kind"] == "area":
                if areas.inside(m["points"], spot):
                    return i
            else:
                line = self.to_screen(lines.trace(m["points"], m["line"]))
                if np.hypot(*(line - at).T).min() < REACH:
                    return i
        return None

    def _new_point(self, at):
        """Where a click would add a point to the selected line or outline:
        (position on it, place in the list of points), or None."""
        m = self.current()
        area_tool = self.tool in ("area", "fill") and m is not None and m["kind"] == "area"
        if not (self.resting or area_tool) or m is None or self.drawing or self.hidden or not self.show_["lines"]:
            return None
        spot, pts = self.to_image(at), np.array(m["points"])
        if m["kind"] == "area":
            a, d = pts, np.roll(pts, -1, axis=0) - pts
            t = np.clip(np.sum((spot - a) * d, 1) / np.maximum(np.sum(d * d, 1), 1e-9), 0, 1)
            on = a + t[:, None] * d
            k = int(np.argmin(np.hypot(*(spot - on).T)))
            near, where = on[k], k + 1
        else:
            line = lines.trace(pts, m["line"])
            closest = lambda q: int(np.argmin(np.hypot(*(line - q).T)))
            k = closest(spot)
            near = line[k]
            where = int(np.clip(np.searchsorted([closest(q) for q in pts], k), 1, len(pts) - 1))
        return (near, where) if np.hypot(*(near - spot)) * self.scale < REACH * 0.75 else None

    # ---- Mouse -------------------------------------------------------------------------
    @staticmethod
    def _at(event):
        return np.array([event.position().x(), event.position().y()])

    def mousePressEvent(self, event):
        if self.image is None:
            return
        at = self._at(event)
        self.mouse, self.inside = at, True
        self._skip = False
        if event.button() == Qt.MiddleButton or (event.button() == Qt.LeftButton and (
                self._space or event.modifiers() & Qt.ShiftModifier)):      # only moves the photo
            self.grab = {"what": "pan", "from": at, "shift": self.shift.copy(), "moved": True}
        elif event.button() == Qt.RightButton:
            self._right_click(at)
        elif event.button() == Qt.LeftButton:
            base = {"from": at, "shift": self.shift.copy(), "moved": False}
            near = self._near_drawing(at)
            hit = None if self.drawing else self._find(at)
            if event.modifiers() & Qt.ControlModifier and not self.drawing:
                self.grab = {**base, "what": "box"}
            elif near is not None:
                self.grab = {**base, "what": "drawing", "index": near}
            elif hit:
                self.select(hit[0])
                m = self.items[hit[0]]
                start = {"point": lambda: np.array(m["points"]), "A": lambda: ms.handles(m)[1],
                         "B": lambda: ms.handles(m)[2]}[hit[1]]()[hit[2]]
                self.grab = {**base, "what": "item", "hit": hit, "start": np.array(start),
                             "before": copy.deepcopy(self.items), "base": copy.deepcopy(self.items[hit[0]])}
            elif self._new_point(at):                  # a new point, which can be dragged straight away
                spot, where = self._new_point(at)
                before, m = copy.deepcopy(self.items), self.current()
                m["points"].insert(where, [float(v) for v in spot])
                if m.get("fill"):
                    m["fill"]["edited"] = True
                if m.get("widths"):
                    ms.line_changed(m, ms.handles(before[self.selected]), self.shape, self.options["follow"])
                self.hover, self.ghost = (self.selected, "point", where), None
                self.grab = {**base, "what": "item", "hit": self.hover, "start": np.array(spot), "added": True,
                             "before": before, "base": copy.deepcopy(m)}
                self.update()
            else:
                self.grab = {**base, "what": "empty"}
        self._cursor()

    def mouseMoveEvent(self, event):
        if self.image is None:
            return
        at = self._at(event)
        self.mouse, self.inside = at, True
        g = self.grab
        if g is None:
            hover = None if self.drawing else self._find(at)
            ghost = None if hover or self.drawing else self._new_point(at)
            if hover != self.hover or ghost or self.ghost or self._aiming():
                self.hover, self.ghost = hover, ghost
                self.update()
            self._cursor()
            if self.drawing:
                self.update()
                self.moving.emit()
            return
        if not g["moved"] and np.hypot(*(at - g["from"])) < (1.5 if g["what"] == "item" else DRAG):
            return
        g["moved"] = True
        step = self._turn((at - g["from"]) / self.scale, back=True)
        if g["what"] in ("pan", "empty"):
            self._zoom.stop()
            self._goal, self._fitted = self.scale, self._fitted and self.scale == self._fit_scale()
            self.shift = g["shift"] + at - g["from"]
            self._keep_in_view()
        elif g["what"] == "box":
            self.box = QRectF(QPointF(*g["from"]), QPointF(*at)).normalized()
        elif g["what"] == "drawing":
            g.setdefault("start", np.array(self.drawing[g["index"]]))
            self.drawing[g["index"]] = (g["start"] + step).tolist()
            self.moving.emit()
        else:
            self._move(g, g["start"] + step)
            self.moving.emit()
        self.update()
        self._cursor()

    def _move(self, g, to):
        """Moves the grabbed point or handle to an image position."""
        i, part, j = g["hit"]
        m, old = self.items[i], g["base"]
        if part == "point":
            m["points"] = copy.deepcopy(old["points"])
            m["points"][j] = [float(to[0]), float(to[1])]
            if m.get("fill"):
                m["fill"]["edited"] = True
            if m.get("widths"):
                m["widths"] = copy.deepcopy(old["widths"])
                ms.line_changed(m, ms.handles(old), self.shape, self.options["follow"])
        else:
            side = "AB".index(part)
            centers, sideways = lines.stations(m["points"], ms.fractions(m), m["line"])
            out = float(np.dot(to - centers[j], sideways[j])) * (1 if side == 0 else -1)
            m["widths"]["out"][side][j] = max(0.0, out)
            m["widths"]["state"][side][j] = "placed"
            if self.options["follow"]:
                ms.reguess(m, self.shape)

    def mouseReleaseEvent(self, event):
        g, self.grab = self.grab, None
        if self.image is None or g is None:
            return
        at = self._at(event)
        if g["what"] == "box":
            box, self.box = self.box, None
            if box is not None:
                self._hide_box(box)
        elif g["what"] == "item" and (g["moved"] or g.get("added")):
            self.remember(g["before"])
            self._tell()
        elif g["what"] == "item" and g["hit"][1] != "point":
            self._swap(g["hit"])
        elif g["what"] == "drawing" and not g["moved"]:
            if self.tool == "area" and g["index"] == 0 and len(self.drawing) > 2:
                self.finish()
        elif g["what"] == "empty" and not g["moved"] and event.button() == Qt.LeftButton and not self._skip:
            self._click(at)
        self._cursor()
        self.update()

    def _swap(self, hit):
        """Clicking a handle swaps it. A guess is locked in right where it is.
        One you placed goes back to the app, which puts it where the other
        handles you placed suggest. (Hidden ones only change by right-click.)"""
        i, part, j = hit
        m, side = self.items[i], "AB".index(part)
        new = {"placed": "guess", "guess": "placed", "model": "placed"}.get(m["widths"]["state"][side][j])
        if new is None:
            self.message.emit("That handle is marked hidden. Right-click it to bring it back.")
            return
        self.remember()
        if new == "guess":
            ms.give_back(m, side, j)
        else:
            m["widths"]["state"][side][j] = new
        if new == "guess" or self.options["follow"]:
            ms.reguess(m, self.shape, self.options["follow"])
        self._tell()

    def _click(self, at):
        spot = self.to_image(at)
        if self.hidden == "all":
            self.message.emit("Everything is hidden. Press H to show it again.")
            return
        if self.hidden and (self.resting or self.tool == "fill") and self._touching(at) == self.selected:
            self.message.emit("The markings are hidden. Press H to show them again.")
            return
        in_photo = np.all(spot >= 0) and np.all(spot <= self._size())
        if self.resting:
            found = self._touching(at)
            if found is not None:
                self.select(found)
            elif in_photo and self.auto:
                self.auto.click(spot)                  # the wrong whale was measured: this one instead
        elif not in_photo:
            self.message.emit("Click inside the photo.")
        elif self.picking and self.auto.click(spot):
            pass                                       # you chose a whale to measure
        elif self.tool == "fill":
            inside = next((i for i, m in enumerate(self.items)
                           if m["kind"] == "area" and areas.inside(m["points"], spot)), None)
            if inside is not None:                     # already filled: pick it, don't fill it twice
                self.select(inside)
            elif not self.namer("fill", True):
                self.message.emit("Left and Right are both done. To do one again, select it and press Delete. "
                                  "For something else, type a name at the top first.")
            else:
                self._fill(spot)
        else:
            self.drawing = (self.drawing or []) + [spot.tolist()]
            self.message.emit("")
            self.moving.emit()

    def mouseDoubleClickEvent(self, event):
        if self.image is None or event.button() != Qt.LeftButton:
            return
        self._skip = True                          # its release must not add another point
        if self.drawing:
            self.finish()

    def _right_click(self, at):
        if self.drawing:
            self.finish()
            return
        hit = self._find(at)
        if hit is None:
            return
        i, part, j = hit
        self.select(i)
        m = self.items[i]
        if part == "point":
            self._remove_point(m, j)
        else:
            self._set_hidden(m, [("AB".index(part), j)])
        self.hover = None

    def _remove_point(self, m, j):
        if len(m["points"]) <= (3 if m["kind"] == "area" else 2):
            self.message.emit("It needs at least this many points. Drag this one instead.")
            return
        self.edit(lambda m: m.update(points=m["points"][:j] + m["points"][j + 1:]))

    def _set_hidden(self, m, which):
        """Marks handles as hidden (estimated), or back if they all are already."""
        self.remember()
        state = m["widths"]["state"]
        new = "guess" if all(state[s][j] == "hidden" for s, j in which) else "hidden"
        for s, j in which:
            if new == "guess":
                ms.give_back(m, s, j)
            else:
                state[s][j] = new
        ms.reguess(m, self.shape)
        self._tell()

    def _hide_box(self, box):
        m = self.current()
        if not m or not m.get("widths"):
            return
        _, a, b = ms.handles(m)
        which = [(s, j) for s, side in enumerate((a, b)) for j, q in enumerate(self.to_screen(side))
                 if box.contains(QPointF(*q))]
        if which:
            self._set_hidden(m, which)

    def _aiming(self):
        """True when the next point's shape follows the mouse, in place of the
        usual mouse arrow."""
        if self.image is None or self.resting or self.picking or self.hidden == "all" or self._space or not self.inside:
            return False
        if (self.hover or self.ghost) and not self.drawing or self.grab and self.grab["moved"]:
            return False
        s = self.style_["area" if self.tool == "area" and len(self.drawing or ()) > 1 else "line"]
        return s["shape"] != "None" and s["size"] > 0

    def _cursor(self):
        if self.image is None:
            self.unsetCursor()
        elif self.grab and self.grab["moved"] and self.grab["what"] in ("pan", "empty") or self._space:
            self.setCursor(Qt.ClosedHandCursor if self.grab else Qt.OpenHandCursor)
        elif (self.hover or self.ghost or self.picking) and not self.drawing:
            self.setCursor(Qt.PointingHandCursor)
        elif self._aiming():
            self.setCursor(Qt.BlankCursor)
        else:
            self.setCursor(Qt.ArrowCursor if self.resting else Qt.CrossCursor)

    def enterEvent(self, event):
        self.mouse, self.inside = self._at(event), True
        self._cursor()
        self.update()

    def leaveEvent(self, event):
        self.hover = self.ghost = None
        self.inside = False
        self.update()

    # ---- Keys ----------------------------------------------------------------------------
    def keyPressEvent(self, event):
        key = event.key()
        step = {Qt.Key_Left: (-1, 0), Qt.Key_Right: (1, 0), Qt.Key_Up: (0, -1), Qt.Key_Down: (0, 1)}.get(key)
        if key == Qt.Key_Space and not event.isAutoRepeat():
            self._space = True
            self._cursor()
            self.update()
        elif key in (Qt.Key_Return, Qt.Key_Enter):
            self.finish()
        elif key == Qt.Key_R and not event.isAutoRepeat() and not event.modifiers() & (Qt.ControlModifier | Qt.AltModifier):
            self.turn()
        elif key in (Qt.Key_BracketLeft, Qt.Key_BracketRight) and self.image is not None:
            self.turn(self.angle + (-5 if key == Qt.Key_BracketLeft else 5) * (0.2 if event.modifiers() & Qt.ShiftModifier else 1))
        elif key == Qt.Key_Escape and self.picking:
            self.auto.cancel()
        elif key == Qt.Key_Escape:
            self.cancel()
        elif key == Qt.Key_Backspace and self.drawing:
            self._drop_last()
        elif key in (Qt.Key_Delete, Qt.Key_Backspace) and self.hover and not self.drawing:
            if self.hover[1] == "point":               # the point under the mouse, not the whole thing
                self.select(self.hover[0])
                self._remove_point(self.current(), self.hover[2])
                self.hover = None
        elif key in (Qt.Key_Delete, Qt.Key_Backspace) and self.selected is not None and not self.drawing:
            self.remove(self.selected)
        elif key in (Qt.Key_Up, Qt.Key_Down) and not self.hover and self.on_arrow and \
                self.on_arrow(-1 if key == Qt.Key_Up else 1):
            pass                                          # moved through the quality check
        elif step and self.hover and not self.grab:       # nudge the point under the mouse
            i, part, j = self.hover
            before = copy.deepcopy(self.items)
            m = self.items[i]
            start = (np.array(m["points"]) if part == "point" else ms.handles(m)[1 + "AB".index(part)])[j]
            size = 0.2 if event.modifiers() & Qt.ShiftModifier else 1.0
            self._move({"hit": self.hover, "base": before[i]}, start + np.array(step) * size)
            self.remember(before)
            self._tell()
        else:
            super().keyPressEvent(event)

    def keyReleaseEvent(self, event):
        if event.key() == Qt.Key_Space and not event.isAutoRepeat():
            self._space = False
            self._cursor()
            self.update()

    def focusOutEvent(self, event):
        self._space = False
        super().focusOutEvent(event)

    # ---- Drawing ----------------------------------------------------------------------------
    def preview(self):
        """The line being drawn, ending at the mouse, or None."""
        if not self.drawing:
            return None
        points = list(self.drawing)
        if not self.grab or not self.grab["moved"]:
            points.append(self.to_image(self.mouse).tolist())
        if self.tool == "area" and len(points) > 2:
            return ms.new_area("", points)
        return ms.new_length("", points, "straight" if self.tool == "area" else self.options["line"])

    def grow(self):
        """Points and handles grow a little as you zoom in, up to twice their size."""
        if not self.style_["all"].get("grow", True) or self.image is None:
            return 1.0
        return float(np.clip((self.scale / self._fit_scale()) ** 0.3, 1, 2))

    def _role_spot(self):
        """Where the role goes on the photo: the corner furthest from the whales."""
        w, h = self._size()
        spots = np.array([[0.04, 0.06], [0.96, 0.06], [0.04, 0.94], [0.96, 0.94], [0.5, 0.06], [0.5, 0.94]]) * (w, h)
        near = [np.asarray(m["points"], float) for m in self.items if len(m["points"])] + [np.asarray(q, float) for q in self.marks]
        if not near:
            return spots[0]
        near = np.vstack(near)
        return spots[np.argmax([np.hypot(*(near - s).T).min() for s in spots])]

    def paintEvent(self, event):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(theme.c("image")))
        if self.image is None:
            p.setPen(QColor(theme.c("note")))
            p.drawText(self.rect(), Qt.AlignCenter, "Open a folder or an image to start\n\n"
                                                    "(you can also drop one here)")
            return
        level = 0                                   # which smaller copy to draw from
        real = self.scale * self.devicePixelRatioF()    # true screen pixels per photo pixel
        while level + 1 < len(self.pixmaps) and real * 2 ** (level + 1) <= 1.0:
            level += 1
        p.setRenderHint(QPainter.SmoothPixmapTransform, real < 3)            # zoomed in: show true pixels
        pix = self.pixmaps[level]
        p.save()
        p.translate(*self.shift)
        p.scale(self.scale, self.scale)
        p.rotate(self.angle)
        p.drawPixmap(QRectF(0, 0, *self._size()), pix, QRectF(pix.rect()))
        p.restore()
        p.setRenderHint(QPainter.Antialiasing)
        if self.role and self.hidden != "all":
            drawing.role(p, self.role, self.to_screen(self._role_spot()), self.to_screen(self._size() / 2))
        if self.hidden != "all":
            drawing.draw(p, self.items, self.style_, self.to_screen, k=self.grow(), hover=self.hover, selected=self.selected,
                         show=self.show_, skip=self.selected if self.hidden else None)
        if self.marks:
            drawing.whales(p, [self.to_screen(q) for q in self.marks])
        if self.ghost:
            drawing.add_mark(p, self.to_screen(self.ghost[0]))
        unfinished = self.preview()
        if unfinished is not None and self.hidden != "all":
            drawing.draw(p, [unfinished], self.style_, self.to_screen, k=self.grow(), selected=0)
        elif self._aiming():                        # before the first click
            s = self.style_["line"]
            color = self.style_["area"]["color"] if self.tool in ("area", "fill") else s["points"]
            drawing.marker(p, self.mouse, s["shape"], s["size"], drawing._color(color, s["opacity"]),
                           s["thickness"], self.style_["all"]["outline"], center=s["center"])
        if self.box is not None:
            p.setPen(QPen(QColor(theme.RED), 2, Qt.DashLine))
            p.setBrush(Qt.NoBrush)
            p.drawRect(self.box)

    def picture(self):
        """The full-size photo with everything drawn on it."""
        image = self.image.convertToFormat(QImage.Format_RGB32)
        p = QPainter(image)
        p.setRenderHint(QPainter.Antialiasing)
        k = math.sqrt(image.width() * image.height()) / 1500
        drawing.draw(p, self.items, self.style_, lambda q: np.asarray(q, float), k=max(0.5, k), fine=True)
        p.end()
        return image
