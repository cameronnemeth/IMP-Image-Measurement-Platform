# =============================================================================
# panels.py: the panel on the right (Measure and Preferences), and
#            the bar under the photo
# =============================================================================

from PySide6.QtCore import QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QCheckBox, QColorDialog, QComboBox, QDoubleSpinBox, QFormLayout, QFrame, QGridLayout, QHBoxLayout,
    QInputDialog, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMenu, QPushButton, QRadioButton, QScrollArea,
    QSlider, QSpinBox, QStyle, QStyleOptionButton, QStylePainter, QToolButton, QVBoxLayout, QWidget, QWidgetAction)

from . import drawing, preferences, theme
from .core import compare, lines
from .core import measurements as ms


def label(text, role=None, wrap=True):
    w = QLabel(text)
    w.setWordWrap(wrap)
    if role:
        w.setProperty("role", role)
    return w


class MenuButton(QPushButton):
    """Qt ignores the left padding of a button with a menu, so the text is drawn here."""
    def paintEvent(self, e):
        p, o = QStylePainter(self), QStyleOptionButton()
        self.initStyleOption(o)
        o.text = ""
        p.drawControl(QStyle.CE_PushButton, o)
        p.setPen(self.palette().buttonText().color())
        room = self.rect().adjusted(9, 0, -24, 0)
        p.drawText(room, Qt.AlignVCenter | Qt.AlignLeft,
                   self.fontMetrics().elidedText(self.text(), Qt.ElideRight, room.width()))


def menu_button():
    """A button that shows the current choice and opens a menu."""
    b = MenuButton()
    b.setFocusPolicy(Qt.NoFocus)
    b.setProperty("picker", True)
    b.setMenu(QMenu(b))
    return b


def column(*widgets, margin=0):
    box = QWidget()
    lay = QVBoxLayout(box)
    lay.setContentsMargins(margin, margin, margin, margin)
    lay.setSpacing(7)
    for w in widgets:
        lay.addWidget(w)
    return box


def scrolling(box):
    area = QScrollArea()
    area.setWidgetResizable(True)
    area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    area.setWidget(box)
    return area


class NoWheel:
    """Scrolling the panel must not change a setting by accident."""
    def wheelEvent(self, event):
        event.ignore()


class Combo(NoWheel, QComboBox):
    pass


class Spin(NoWheel, QSpinBox):
    pass


class DoubleSpin(NoWheel, QDoubleSpinBox):
    pass


class Slider(NoWheel, QSlider):
    def __init__(self, low, high, value):
        super().__init__(Qt.Horizontal)
        self.setRange(low, high)
        self.setValue(value)


def preference(canvas, owner, part, key):
    """The right control for one drawing preference: a tick box, color,
    shape, slider or number. Changes show at once and are remembered."""
    value = canvas.style_[part][key]

    def put(v):
        canvas.style_[part][key] = v
        canvas.style_changed_by = owner              # the other panel catches up when it is next shown
        preferences.put("style", canvas.style_)
        canvas.update()

    if isinstance(value, bool):
        w = QCheckBox()
        w.setChecked(value)
        w.toggled.connect(put)
    elif isinstance(value, str) and value.startswith("#"):
        w = ColorButton(value)
        w.chosen.connect(put)
    elif isinstance(value, str):
        w = Combo()
        w.addItems(drawing.CENTERS if key == "center" else drawing.TURNS if key == "turn" else drawing.SHAPES)
        w.setCurrentText(value)
        w.currentTextChanged.connect(put)
    elif "opacity" in key:
        w = Slider(0, 100, int(value))
        w.valueChanged.connect(put)
    elif key == "thickness":
        w = DoubleSpin()
        w.setRange(0.5, 12)
        w.setSingleStep(0.5)
        w.setDecimals(1)
        w.setValue(value)
        w.valueChanged.connect(put)
    else:
        w = Spin()
        w.setRange(1, 40)
        w.setValue(int(value))
        w.valueChanged.connect(put)
    return w


class Looks(QWidget):
    """The most useful preferences for whatever is selected, beside it in the
    Measure tab, two to a row."""
    ROWS = {
        "area": [("Outline", "area", "color"), ("Thickness", "area", "thickness"),
                 ("Shading", "area", "shade"), ("Opacity", "area", "shade_opacity"),
                 ("Points", "area", "shape"), ("Size", "area", "size")],
        "length": [("Line", "line", "color"), ("Thickness", "line", "thickness"),
                   ("Points", "line", "points"), ("Size", "line", "size")],
        "widths": [("Handles", "widths", "shape"), ("Size", "widths", "size"),
                   ("Guessed", "widths", "guess"), ("Placed", "widths", "placed"),
                   ("Thickness", "widths", "thickness"), ("Cross lines", "widths", "cross")],
    }

    def __init__(self, canvas):
        super().__init__()
        self.canvas, self.kinds, self.box = canvas, None, None
        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(0, 8, 0, 0)

    def show_for(self, kinds):
        if kinds == self.kinds and self.canvas.style_changed_by in (None, self):
            return
        self.kinds = kinds
        if self.canvas.style_changed_by is not self:
            self.canvas.style_changed_by = None
        if self.box:
            self.lay.removeWidget(self.box)
            self.box.deleteLater()
        self.box = QWidget()
        grid = QGridLayout(self.box)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.addWidget(label("How it looks", "heading"), 0, 0, 1, 4)
        for c in (1, 3):
            grid.setColumnStretch(c, 1)
        n = 0
        for kind in kinds:
            for text, part, key in self.ROWS[kind]:
                w = preference(self.canvas, self, part, key)
                w.setMinimumWidth(60)
                grid.addWidget(label(text, wrap=False), 1 + n // 2, n % 2 * 2)
                grid.addWidget(w, 1 + n // 2, n % 2 * 2 + 1)
                n += 1
        self.lay.addWidget(self.box)


class AgeClass(QFrame):
    """Calf or adult (or the groups of another species), under the species menu."""
    picked = Signal(str)

    def __init__(self):
        super().__init__(objectName="ageclass")
        self.lay = QGridLayout(self)
        self.lay.setContentsMargins(10, 8, 8, 8)
        self.lay.addWidget(label("Age class", "heading"), 0, 0, 1, 2)
        self.note = label("", "note")
        self.lay.addWidget(self.note, 50, 0, 1, 2)
        self.buttons = {}

    def build(self, groups):
        for b in self.buttons.values():
            self.lay.removeWidget(b)
            b.deleteLater()
        self.buttons = {}
        for n, g in enumerate(groups):
            b = QPushButton(g["name"], checkable=True, autoExclusive=True)
            b.setFocusPolicy(Qt.NoFocus)
            b.clicked.connect(lambda _=False, k=g["id"]: self.picked.emit(k))
            self.lay.addWidget(b, 1 + n // 2, n % 2)
            self.buttons[g["id"]] = b
        self.setVisible(len(groups) > 1)

    def now(self):
        return next((k for k, b in self.buttons.items() if b.isChecked()), None)

    def show_group(self, group):
        if group in self.buttons:
            self.buttons[group].setChecked(True)


class MeasurePanel(QWidget):
    """The list of measurements, and the settings of the selected one."""

    def __init__(self, canvas):
        super().__init__()
        self.canvas, self._busy = canvas, False
        self.list = QListWidget()
        self.list.setMaximumHeight(130)
        self.name = QLineEdit()
        self.name.setPlaceholderText("Name")
        self.delete = QPushButton("Delete")
        row = QWidget()
        lay = QHBoxLayout(row)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(label("Name", wrap=False))
        lay.addWidget(self.name, 1)
        lay.addWidget(self.delete)
        self.name_row = row

        # ---- Length: the line types side by side
        self.line_box = QWidget()
        grid = QGridLayout(self.line_box)
        grid.setContentsMargins(0, 8, 0, 0)
        grid.setColumnStretch(0, 1)
        grid.addWidget(label("Line (same points, three ways)", "heading"), 0, 0, 1, 3)
        self.lines = {}
        for r, (kind, text) in enumerate(lines.LINE_TYPES.items(), 1):
            button, size, gap = QRadioButton(text), QLabel(), QLabel()
            for w in (size, gap):
                w.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            gap.setProperty("role", "note")
            gap.setMinimumWidth(50)
            grid.addWidget(button, r, 0)
            grid.addWidget(size, r, 1)
            grid.addWidget(gap, r, 2)
            self.lines[kind] = (button, size, gap)
            button.clicked.connect(lambda _=False, k=kind: self._line(k))

        # ---- Widths
        self.width_box = QWidget()
        form = QGridLayout(self.width_box)
        form.setContentsMargins(0, 8, 0, 0)
        form.setColumnStretch(1, 1)
        form.addWidget(label("Widths", "heading"), 0, 0, 1, 2)
        self.segments = Spin()
        self.segments.setRange(2, 100)
        self.segments.setKeyboardTracking(False)
        self.follow = QCheckBox("Others follow when I move a handle")
        self.follow.setToolTip("Handles you have placed yourself are never moved.")
        self.restart = QPushButton("Start widths again")
        self.add = QPushButton("Add widths to this length")
        self.count = label("", "note")
        form.addWidget(label("Segments", wrap=False), 2, 0)
        form.addWidget(self.segments, 2, 1)
        form.addWidget(self.follow, 3, 0, 1, 2)
        form.addWidget(self.count, 4, 0, 1, 2)
        form.addWidget(self.restart, 5, 0, 1, 2)
        form.addWidget(self.add, 6, 0, 1, 2)

        # ---- Blowhole fill
        self.fill_box = QWidget()
        form = QGridLayout(self.fill_box)
        form.setContentsMargins(0, 8, 0, 0)
        form.setColumnStretch(1, 1)
        self.level = Slider(10, 90, 50)
        self.level_text = QLabel("50%")
        self.level_text.setMinimumWidth(34)
        self.bridge = QCheckBox("Draw across dents (glare, drops)")
        form.addWidget(label("Blowhole edge", "heading"), 0, 0, 1, 2)
        form.addWidget(label("Tighter", "note", False), 1, 0)
        form.addWidget(self.level, 1, 1)
        form.addWidget(label("Wider", "note", False), 1, 2)
        self.level_text.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        form.addWidget(self.level_text, 0, 2)
        self.smooth = Slider(0, 10, 0)
        form.addWidget(label("Jagged", "note", False), 3, 0)
        form.addWidget(self.smooth, 3, 1)
        form.addWidget(label("Smooth", "note", False), 3, 2)
        form.addWidget(self.bridge, 4, 0, 1, 3)
        form.addWidget(label("50% puts the edge halfway in brightness between the dark opening and the skin. "
                             "Smoothing keeps the area the same.", "note"), 6, 0, 1, 3)

        # ---- Show or hide parts, and how they look
        self.show_box = QWidget()
        form = QGridLayout(self.show_box)
        form.setContentsMargins(0, 8, 0, 0)
        form.addWidget(label("Show on the photo", "heading"), 0, 0, 1, 3)
        self.shows = {}
        for i, (part, text) in enumerate((("lines", "Outline"), ("points", "Points"), ("shading", "Shading"))):
            w = QCheckBox(text)
            w.setChecked(True)
            w.toggled.connect(lambda on, p=part: self._busy or canvas.set_shown(p, on))
            form.addWidget(w, 1, i)
            self.shows[part] = w
        self.hide_button = QPushButton("Hide (H)")
        self.hide_button.setToolTip("Only the selected one. Shift+H hides everything.")
        self.hide_button.setCheckable(True)
        self.hide_button.clicked.connect(lambda on: canvas.set_hidden("one" if on else False))
        form.addWidget(self.hide_button, 2, 0, 1, 3)
        self.looks = Looks(canvas)

        # ---- Against MorphoMetriX
        self.compare_box = QWidget()
        form = QVBoxLayout(self.compare_box)
        form.setContentsMargins(0, 8, 0, 0)
        self.compare_on = QCheckBox("Show the difference from MorphoMetriX")
        self.compare_on.setChecked(preferences.get("compare", False))
        self.compare_on.toggled.connect(lambda on: (preferences.put("compare", on), self.numbers()))
        self.compare_text = label("", "note")
        for w in (label("Old measurement found", "heading"), self.compare_on, self.compare_text):
            form.addWidget(w)
        self.old = {}                     # set by main_window.py when an image opens

        self.empty = label("Pick a tool above the photo to start measuring.", "note")
        box = column(label("Measurements", "heading"), self.list, self.name_row, self.empty, self.line_box,
                     self.width_box, self.fill_box, self.show_box, self.looks, self.compare_box, margin=12)
        box.layout().addStretch(1)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(scrolling(box))

        self.list.currentRowChanged.connect(lambda i: i >= 0 and not self._busy and canvas.select(i))
        self.name.editingFinished.connect(self._rename)
        self.delete.clicked.connect(lambda: canvas.selected is not None and canvas.remove(canvas.selected))
        self.segments.valueChanged.connect(self._segments)
        self.follow.toggled.connect(self._follow)
        self.restart.clicked.connect(self._restart)
        self.add.clicked.connect(self._restart)
        self.level.valueChanged.connect(self._fill)
        self.smooth.valueChanged.connect(self._fill)
        for s in (self.level, self.smooth):
            s.sliderPressed.connect(lambda: setattr(self, "_first", True))
        self.bridge.toggled.connect(self._fill)
        self._first = True
        canvas.changed.connect(self.refresh)
        canvas.picked.connect(self.refresh)
        canvas.moving.connect(self.numbers)
        canvas.shown.connect(self.refresh)
        self.refresh()

    # ---- Showing -----------------------------------------------------------------
    def refresh(self):
        self._busy = True
        items, m = self.canvas.items, self.canvas.current()
        if m is not None and not self.canvas.fits(m):
            m = None                                   # from before the tool was changed
        if self.list.count() != len(items):
            self.list.clear()
            for _ in items:
                self.list.addItem(QListWidgetItem())
        self.list.setCurrentRow(-1 if m is None else self.canvas.selected)
        if m is not None and self.name.text() != m["name"]:
            self.name.setText(m["name"])
        # Each tool has its own settings here. Once something is measured, they are those of the selected one.
        tool, resting = self.canvas.tool, self.canvas.resting
        if self.canvas.image is None:
            tool = None
        elif resting and m:
            tool = "fill" if m.get("fill") else "area" if m["kind"] == "area" else "body"
        is_length = tool in ("length", "body")
        has = bool(m) and bool(m.get("widths"))
        self.name_row.setVisible(bool(m))
        self.empty.setVisible(tool is None)
        self.line_box.setVisible(is_length)
        self.width_box.setVisible(tool == "body")
        for w in (self.restart, self.count):
            w.setVisible(has)
        self.follow.setVisible(has and not m.get("model"))             # the model's points always stay put
        self.add.setVisible(bool(m) and not has)
        self.fill_box.setVisible(tool == "fill")
        self.show_box.setVisible(tool is not None)
        self.looks.setVisible(tool is not None)
        if tool:
            plain = resting and not has         # a length without widths
            self.looks.show_for(["area"] if not is_length else
                                ["length"] if tool == "length" or plain else ["length", "widths"])
            self.shows["lines"].setText("Line" if is_length else "Outline")
            self.shows["shading"].setVisible(not is_length)
        for part, w in self.shows.items():
            w.setChecked(self.canvas.show_[part])
        self.hide_button.setChecked(bool(self.canvas.hidden))
        self.hide_button.setText("Show markings (H)" if self.canvas.hidden else "Hide markings (H)")
        self.compare_box.setVisible(bool(m) and m["name"].strip().lower() in self.old)
        o = self.canvas.options
        self.follow.setChecked(o["follow"])
        self.segments.setValue(m["widths"]["segments"] if has else o["segments"])
        if is_length:
            self.lines[m["line"] if m else o["line"]][0].setChecked(True)
        if tool == "fill":
            f = m["fill"] if m else o                  # nothing filled yet: the settings for the next one
            self.level.setValue(int(f["level"]))
            self.bridge.setChecked(f["bridge"])
            self.smooth.setValue(int(f.get("smooth", 0)))
            self.level_text.setText(f"{f['level']}%")
        self._busy = False
        self.numbers()

    def numbers(self):
        """The sizes, updated while you draw or drag."""
        for i, m in enumerate(self.canvas.items):
            if i < self.list.count():
                unit = "px\u00b2" if m["kind"] == "area" else "px"
                extra = " + widths" if m.get("widths") else ""
                self.list.item(i).setText(f"{m['name'] or '(no name)'}:  {ms.value(m):,.1f} {unit}{extra}")
        m = self.canvas.current()
        if m:
            self._compare(m)
        if not m or m["kind"] != "length":
            for _, size, gap in self.lines.values():
                size.clear()
                gap.clear()
            return
        sizes = lines.all_lengths(m["points"])
        for kind, (_, size, gap) in self.lines.items():
            size.setText(f"{sizes[kind]:,.1f} px")
            diff = 100 * (sizes[kind] / sizes[m["line"]] - 1) if sizes[m["line"]] else 0
            gap.setText("" if kind == m["line"] else "same" if abs(diff) < 0.005 else f"{diff:+.2f}%")
        if m["widths"]:
            states = sum(m["widths"]["state"], [])
            n, placed, hidden = len(states), states.count("placed"), states.count("hidden")
            by_model = states.count("model")
            rest = [f"{k} {what}" for k, what in ((by_model, "not checked yet"), (n - placed - hidden - by_model, "guessed"))
                    if k or what == "guessed" and not by_model]
            self.count.setText(f"{placed} of {n} handles placed by you, {', '.join(rest)}"
                               + (f", {hidden} hidden (estimated)" if hidden else ""))

    def _compare(self, m):
        result = compare.compare(m, self.old) if self.compare_on.isChecked() else None
        self.compare_text.setVisible(result is not None)
        if result is None:
            return
        unit = "px\u00b2" if m["kind"] == "area" else "px"
        px, percent = compare.apart(result["old"], result["new"])
        text = (f"<b>{m['name']}</b>: {result['old']:,.1f} before, {result['new']:,.1f} {unit} now. "
                f"Difference: {px:.1f} {unit} (<b>{percent:.2f}%</b>)")
        widths = compare.widths_apart(result)
        if widths:
            text += (f"<br><b>Widths</b>, average difference: {widths[0]:.1f} px (<b>{widths[1]:.2f}%</b>), "
                     "without the fluke")
        self.compare_text.setText(text)

    # ---- Changing ------------------------------------------------------------------
    def _rename(self):
        m = self.canvas.current()
        if m and not self._busy and self.name.text().strip() != m["name"]:
            name = self.name.text().strip()
            self.canvas.edit(lambda m: m.update(name=name))

    def _line(self, kind):
        self.canvas.options["line"] = kind
        preferences.put("line", kind)
        self.canvas.edit(lambda m: m.update(line=kind))

    def set_group(self, group):
        """Calf or adult, for this photo's whale."""
        self.canvas.options["group"] = group
        m = self.canvas.current()
        if not m or not m.get("widths"):
            m = next((m for m in self.canvas.items if m.get("widths")), None)
        if m and m["widths"]["group"] != group:
            self.canvas.remember()
            m["widths"]["group"] = group
            ms.reguess(m, self.canvas.shape)
            self.canvas._tell()

    def _segments(self, n):
        if self._busy:
            return
        self.canvas.options["segments"] = n
        preferences.put("segments", n)
        m = self.canvas.current()
        if m and m.get("widths") and m["widths"]["segments"] != n:
            self._restart()

    def _follow(self, on):
        if not self._busy:
            self.canvas.options["follow"] = on
            preferences.put("follow", on)

    def _restart(self):
        m, how = self.canvas.current(), (self.segments.value(), self.canvas.options["group"])
        if self.canvas.auto and (m.get("model") or not m.get("widths")):
            self.canvas.auto.widths(*how)                          # from the trained model
        else:
            self.canvas.edit(lambda m: ms.add_widths(m, self.canvas.shape, *how))

    def _fill(self):
        if self._busy:
            return
        level, bridge, smooth = self.level.value(), self.bridge.isChecked(), self.smooth.value()
        self.canvas.options.update(level=level, bridge=bridge, smooth=smooth)
        sliding = self.level.isSliderDown() or self.smooth.isSliderDown()
        remember = self._first or not sliding                       # one undo step per slide
        self._first = not sliding
        if not self.canvas.refill(level, bridge, smooth, remember):
            self.refresh()


def swatch(color, w, h, chosen=False):
    """A small picture of a color, ringed in teal if it is the one in use."""
    pix = QPixmap(w * 2, h * 2)                       # drawn at double size: sharp on any screen
    pix.setDevicePixelRatio(2)
    pix.fill(Qt.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(QPen(QColor(theme.TEAL if chosen else "#7C9490"), 3 if chosen else 1))
    p.setBrush(QColor(color))
    p.drawRoundedRect(QRectF(1.5, 1.5, w - 3, h - 3), 3, 3)
    p.end()
    return QIcon(pix)


class ColorButton(QPushButton):
    chosen = Signal(str)

    def __init__(self, color):
        super().__init__()
        self.setIconSize(QSize(44, 16))
        self.show_color(color)
        self.clicked.connect(self._choose)

    def show_color(self, color):
        self.color = color
        self.setIcon(swatch(color, 44, 16))

    def _choose(self):
        """The theme colors first, then any other color."""
        menu, row = QMenu(self), QWidget()
        lay = QHBoxLayout(row)
        lay.setContentsMargins(10, 4, 10, 8)
        for name, color in theme.THEME_COLORS:
            b = QToolButton()
            b.setIcon(swatch(color, 30, 30, color == self.color.upper()))
            b.setIconSize(QSize(30, 30))
            b.setToolTip(f"{name}  {color}")
            b.setAutoRaise(True)
            b.clicked.connect(lambda _=False, c=color: (menu.close(), self._set(c)))
            lay.addWidget(b)
        for w in (column(label("Theme colors", "heading", False), margin=8), row):
            action = QWidgetAction(menu)
            action.setDefaultWidget(w)
            menu.addAction(action)
        menu.addSeparator()
        menu.addAction("More colors...", self._more)
        menu.exec(self.mapToGlobal(self.rect().bottomLeft()))

    def _more(self):
        for i, (_, color) in enumerate(theme.THEME_COLORS):      # also ready in the full window
            QColorDialog.setCustomColor(i, QColor(color))
        new = QColorDialog.getColor(QColor(self.color), self, "Choose a color")
        if new.isValid():
            self._set(new.name())

    def _set(self, color):
        self.show_color(color.upper())
        self.chosen.emit(self.color)


class PreferencesPanel(QWidget):
    """Colors, shapes and sizes. Every change shows straight away and is
    remembered on this computer."""

    ROWS = [
        ("Length line", "line", [("Color", "color"), ("Thickness", "thickness"), ("Opacity", "opacity"),
                                 ("Point shape", "shape"), ("Center mark", "center"), ("Center mark opacity", "center_opacity"), ("Point size", "size"),
                                 ("Point color", "points")]),
        ("Width handles", "widths", [("Shape", "shape"), ("Center mark", "center"), ("Center mark opacity", "center_opacity"), ("Size", "size"), ("Thickness", "thickness"),
                                     ("Opacity", "opacity"), ("Guessed", "guess"), ("Placed by you", "placed"),
                                     ("Hidden", "hidden"), ("Show cross lines", "cross"),
                                     ("Cross line color", "cross_color"), ("Cross line opacity", "cross_opacity"),
                                     ("Show body outline", "contour")]),
        ("Areas", "area", [("Outline color", "color"), ("Thickness", "thickness"), ("Opacity", "opacity"),
                           ("Shading color", "shade"), ("Shading opacity", "shade_opacity"),
                           ("Point shape", "shape"), ("Point size", "size")]),
        ("Everything", "all", [("Dark edge around lines", "outline"), ("Grow when zoomed in", "grow"), ("Turn the whale flat", "turn"), ("Show names", "labels"),
                               ("Name size", "label_size")]),
    ]

    def __init__(self, canvas):
        super().__init__()
        self.canvas = canvas
        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(0, 0, 0, 0)
        self.area = None
        self.build()

    def build(self):
        box = QWidget()
        outer = QVBoxLayout(box)
        outer.setContentsMargins(12, 12, 12, 12)
        for title, part, rows in self.ROWS:
            outer.addWidget(label(title, "heading"))
            form = QFormLayout()
            form.setContentsMargins(0, 0, 0, 10)
            for text, key in rows:
                form.addRow(text, preference(self.canvas, self, part, key))
            outer.addLayout(form)
        reset = QPushButton("Back to the original look")
        reset.clicked.connect(self._reset)
        outer.addWidget(reset)
        outer.addStretch(1)
        if self.area:
            self.lay.removeWidget(self.area)
            self.area.deleteLater()
        self.area = scrolling(box)
        self.lay.addWidget(self.area)

    def showEvent(self, event):
        """Catches up with changes made in the Measure tab."""
        if self.canvas.style_changed_by not in (None, self):
            self.canvas.style_changed_by = None
            self.build()
        super().showEvent(event)

    def _reset(self):
        preferences.put("style", {})
        self.canvas.style_ = preferences.style()
        self.canvas.style_changed_by = self
        self.build()
        self.canvas.update()


class ImageBar(QFrame):
    """The bar under the photo: the details MorphoMetriX writes at the top of
    its .csv, and where the camera settings came from."""
    changed = Signal()

    def __init__(self):
        super().__init__(objectName="imagebar")
        self.camera, self.how = None, ""             # how: "" (assumed), "chosen" or "typed"
        self.drones = menu_button()
        self.drones.menu().aboutToShow.connect(self._drone_menu)
        self.id, self.notes = QLineEdit(), QLineEdit()
        self.notes.setPlaceholderText("Optional")
        self.focal, self.altitude, self.pixel = DoubleSpin(), DoubleSpin(), DoubleSpin()
        for w, top, decimals in ((self.focal, 2000, 4), (self.altitude, 5000, 3), (self.pixel, 10, 6)):
            w.setRange(0, top)
            w.setDecimals(decimals)
            w.setKeyboardTracking(False)
            w.setButtonSymbols(QDoubleSpinBox.NoButtons)
        self.focal.setMinimum(0.1)
        self.altitude.setToolTip("Leave this at 0 to convert pixels to meters later")
        fields = QHBoxLayout()
        fields.setSpacing(12)
        for name, w, width in (("Drone", self.drones, 168), ("Focal length (mm)", self.focal, 82), ("Pixel size (mm)", self.pixel, 88),
                               ("Altitude (m)", self.altitude, 72),
                               ("Image ID", self.id, 66), ("Notes", self.notes, 0)):
            part = QVBoxLayout()
            part.setSpacing(2)
            part.addWidget(label(name, "field", wrap=False))
            part.addWidget(w)
            if width:
                w.setFixedWidth(width)
            fields.addLayout(part, 0 if width else 1)
        self.source, self.size = label("", "good"), label("", "note", wrap=False)
        self.use = QPushButton("")
        self.use.setProperty("use", True)
        self.use.clicked.connect(self.use_expected)
        below = QHBoxLayout()
        below.setSpacing(10)
        below.addWidget(self.source, 1)
        below.addWidget(self.use)
        below.addWidget(self.size)
        self.warning = label("", "warning")                 # only for photos of an unusual size
        self.warning.hide()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 8, 12, 9)
        lay.setSpacing(7)
        lay.addLayout(fields)
        lay.addLayout(below)
        lay.addWidget(self.warning)
        self.set(preferences.details())
        for s in (self.id.textEdited, self.altitude.valueChanged, self.notes.textEdited):
            s.connect(self._edited)
        for s in (self.focal.valueChanged, self.pixel.valueChanged):
            s.connect(self._typed)

    def _edited(self):
        self._show_source()
        self.changed.emit()

    def set(self, d):
        for w in (self.id, self.focal, self.altitude, self.pixel, self.notes):
            w.blockSignals(True)
        self.id.setText(str(d["id"]))
        self.focal.setValue(float(d["focal"]))
        self.altitude.setValue(float(d["altitude"]))
        self.pixel.setValue(float(d["pixel"]))
        self.notes.setText(" ".join(d["notes"].splitlines()))
        for w in (self.id, self.focal, self.altitude, self.pixel, self.notes):
            w.blockSignals(False)
        self._show_source()

    def get(self):
        return {"id": self.id.text(), "focal": self.focal.value(), "altitude": self.altitude.value(),
                "pixel": round(self.pixel.value(), 6), "notes": self.notes.text()}

    def show_size(self, w, h):
        self.size.setText(f"{w} \u00d7 {h} pixels")
        usual = (w, h) == (3840, 2160)
        self.warning.setVisible(not usual)
        same_shape = abs(w / h - 16 / 9) < 0.01
        self.warning.setText(
            f"This is not the usual 3840 \u00d7 2160. It looks {'enlarged' if w > 3840 else 'shrunk'} (about "
            f"{w / 3840:.2f} times), so multiply the pixel size by {3840 / w:.4f} when converting to meters."
            if same_shape else "This is not the usual 3840 \u00d7 2160, and it has a different shape, so it was probably "
            "cropped. That is fine, as long as it was not also enlarged or shrunk.")

    # ---- The drone, and where the focal length and pixel size came from -------------
    def _now(self):
        return self.focal.value(), round(self.pixel.value(), 6)

    def drone(self):
        """The name of the setup these settings belong to, or ''."""
        return next((name for name, *both in preferences.drones() if tuple(both) == self._now()), "")

    def _drone_menu(self):
        menu, usual, current = self.drones.menu(), preferences.usual_drone()[0], self.drone()
        menu.clear()
        for name, focal, pixel in preferences.drones():
            a = menu.addAction(f"{name}:  {focal:g} mm, {pixel:g} mm" + ("   (usual)" if name == usual else ""),
                               lambda f=focal, p=pixel: self._choose(f, p))
            a.setCheckable(True)
            a.setChecked(name == current)
        menu.addSeparator()
        if current and current != usual:
            menu.addAction(f"Make {current} the usual one", lambda: self._make_usual(current))
        if current and len(preferences.drones()) > 1:
            menu.addAction(f"Remove {current} from this list", lambda: self._remove_drone(current))
        if not current:
            menu.addAction("Save these settings as a new drone...", self._ask_drone)
        else:
            a = menu.addAction("To add a drone, type its settings first")
            a.setEnabled(False)

    def _choose(self, focal, pixel):
        for w, value in ((self.focal, focal), (self.pixel, pixel)):
            w.blockSignals(True)
            w.setValue(value)
            w.blockSignals(False)
        self.how = "chosen"
        self._edited()

    def _ask_drone(self):
        name, ok = QInputDialog.getText(self, "New drone", "Name, for example Phantom 4:")
        if ok and name.strip():
            self.add_drone(name.strip())

    def add_drone(self, name):
        others = [d for d in preferences.drones() if d[0] != name]
        preferences.put("drones", others + [[name, *self._now()]])
        self.how = "chosen"
        self._edited()

    def _make_usual(self, name):
        preferences.put("usual_drone", name)
        self._show_source()

    def _remove_drone(self, name):
        preferences.put("drones", [d for d in preferences.drones() if d[0] != name])
        self._show_source()

    def _typed(self):
        self.how = "chosen" if self.drone() else "typed"
        self._edited()

    def show_camera(self, camera, saved=""):
        """camera: found in the day's files, or None. saved: how the settings
        were set when the photo was last saved."""
        self.camera = camera
        self.how = "chosen" if saved.startswith("chosen") else "typed" if saved == "typed in" else ""
        self._show_source()

    def _expected(self):
        return (self.camera["focal"], self.camera["pixel"]) if self.camera else tuple(preferences.usual_drone()[1:])

    def settings_from(self):
        """Saved in the points file, so it can be checked later."""
        if self.camera and self._now() == self._expected():
            return self.camera["source"]
        if self.how == "chosen" and self.drone():
            return "chosen: " + self.drone()
        if not self.how and self._now() == self._expected():
            return f"{self.drone()} assumed (not looked up)"
        return "typed in"

    def look_again(self, camera):
        if camera != self.camera:
            self.camera = camera
            self._show_source()

    def differs(self):
        """True if the day's files say something else."""
        return bool(self.camera) and self._now() != self._expected()

    def _show_source(self):
        focal, pixel = self._expected()
        same, name, good = self._now() == (focal, pixel), self.drone(), True
        if self.camera and same:
            text = f"<b>{self.camera['camera']}</b>, from {self.camera['source']}"
        elif self.camera:
            text, good = f"Check these: {self.camera['source']} says {focal:g} mm and {pixel:g} mm.", False
        elif self.how == "chosen" and name:
            text = f"<b>{name}</b>, chosen by you"
        elif self.how:
            text = "Typed in by you. To use them again, save them as a drone in the Drone menu."
        elif same:
            text, good = (f"<b>{name}</b> assumed, because nothing was found for this photo. If that is right, choose it in the "
                          "Drone menu to confirm."), False
        else:
            text, good = (f"Check these: they don't match your usual drone ({preferences.usual_drone()[0]}: {focal:g} mm and "
                          f"{pixel:g} mm)."), False
        self.drones.setText(name or "Other")
        self.source.setText(text)
        role = "good" if good else "warning"
        if self.source.property("role") != role:
            self.source.setProperty("role", role)
            self.source.style().unpolish(self.source)
            self.source.style().polish(self.source)
        self.use.setVisible(not good and not same)
        self.use.setText(f"Use {focal:g} and {pixel:g}")

    def use_expected(self):
        self._choose(*self._expected())
