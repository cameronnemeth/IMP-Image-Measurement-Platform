# =============================================================================
# main_window.py: the window, the image list, and saving
# =============================================================================

import copy
import csv
import json
import os
import sys
import time

from PySide6.QtCore import QSize, Qt, QTimer, QUrl
from PySide6.QtGui import (
    QActionGroup, QColor, QDesktopServices, QIcon, QImageReader, QKeySequence, QPainter, QPen, QPixmap, QShortcut)
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QDialog, QFileDialog, QFrame, QHBoxLayout, QInputDialog, QLabel, QListWidget,
    QListWidgetItem, QMainWindow, QMenu, QMessageBox, QProgressBar, QPushButton, QSplitter, QTableWidget,
    QTableWidgetItem, QTabWidget, QTextBrowser, QToolButton, QVBoxLayout, QWidget)

from . import APP_NAME, __version__, batch, open_files, preferences, theme, training_dialogs
from .canvas import HINTS, Canvas, tool_for
from .auto_measure import AutoMeasure
from .core import compare, files, flight, model, quality, shape, species
from .core import measurements as ms
from .panels import AgeClass, ImageBar, MeasurePanel, PreferencesPanel, menu_button
from .quality_panel import QualityPanel
from .species_dialog import SpeciesDialog
from .updates import UpdateChecker

TOOLS = [("length", "Length", "L"), ("body", "Body condition", "B"),
         ("area", "Area", "A"), ("fill", "Fill blowhole", "F")]
NAMES = {"length": ["TL"], "body": ["TL"], "area": ["Left", "Right"], "fill": ["Left", "Right"]}

HELP = """
<h2>Measuring automatically</h2>
<p>In <b>Body condition</b> (or <b>Length</b>), the app finds the whale and places the line and the widths. If there are two or
more whales, the day's photogrammetry sheet chooses when it is clear: the calf is the smallest whale, the mother the whale
closest to the calf, and "left" or "right" are the whales' own sides (the way they face, not the screen's). Otherwise, click the
one you want. If it measured the wrong whale, click the right one before changing anything. To draw it
yourself, press <b>Esc</b>. The points are white until you have checked them: drag any that are off, click a white one to lock
it in, or save and choose <b>Mark as checked</b>. The app can be wrong, most often near the tail, under foam, and where a
pectoral fin hides the edge.</p>
<h2>Body condition</h2>
<ol>
<li>Press <b>B</b>. Click the tip of the rostrum, the blowhole and the dorsal fin, then <b>double-click</b>
the fluke notch. If the body is bent, add as many points as you need along the middle.</li>
<li>Choose <b>Calf</b> or <b>Adult or juvenile</b> under Species, on the left. (Set for you when the day's sheet or the file name says.)</li>
<li>The width handles start at the average body shape. Fix the ones that are furthest off first: the others
follow. Handles you have placed turn red and are never moved for you. The two on the fluke (95%) affect nothing
else.</li>
<li><b>Click a white handle</b> that is already right to lock it in. <b>Click a red one</b> to have it guessed again
from the other red ones.</li>
<li><b>Foam, spray or a fin over the edge?</b> First place all the points where you can see the edge. Then do your best to make
a realistic shape through the rest: whales are streamlined, so the outline is smooth, with no rough edges.</li>
<li>To record that an edge could not be seen, <b>right-click</b> a handle to mark it hidden, or hold <b>Ctrl and drag
a box</b> around several. Hidden handles are estimated from the rest of the body and recorded as estimated.</li>
<li><b>Save and next</b>. If some widths are still guesses, it asks whether you have checked them.</li>
</ol>
<h2>Turning the photo</h2>
<p>Preferences → <b>Turn the whale flat</b> (Head left or Head right) turns the view by itself as soon as the whale's line is
there. Or press <b>R</b> to turn the view so the whale lies flat. Press <b>R</b> again to turn it back. <b>[</b> and
<b>]</b> turn it 5° at a time (with Shift: 1°). Only the view turns: the photo and everything saved stay as they are.</p>
<h2>Measuring a whole folder</h2>
<p>⚙ → <b>Measure a whole folder</b>: the model measures every photo of the open folder that is not measured yet, and saves the
four files beside each one. With two or more whales, the day's photogrammetry sheet chooses the same way (calf, mother,
left/right...). Where that isn't clear, the photo is left for you: open it and click the whale.</p>
<p>A ring with a red dot in the list means the model measured it and nobody has checked it yet. Open it, check every point and
save it. <b>Only what is left to do</b> shows just those, and the photos still to measure.</p>
<h2>Training the model</h2>
<p><b>Export for training</b> (settings wheel) gathers the measured whales in a folder, and everything inside it, into one new folder
that you can send. Files belong together when they have the same name, so photos and measurements can be in different folders.
Whoever keeps the training data uses <b>Add to training</b> on that folder. Whales with unchecked points are left out.</p>
<h2>Quality check</h2>
<p>In the <b>Quality check</b> tab, score seven things from 1 (good) to 3 (poor). With that tab open you can just press
<b>1</b>, <b>2</b> or <b>3</b>, and it moves to the next one. The <b>Up</b> and <b>Down</b> arrows move between the checks. The raw scores go at the bottom of the .m.csv, as <i>NA</i> if you
skip them.</p>
<h2>Your name</h2>
<p>The box with your name in the top bar is saved as <i>Processed by</i> in the first row of every .m.csv you save. Click it to
change it. Photos the model measures in a whole folder say "measured by the model, not checked yet" until someone saves them.</p>
<h2>Blowholes</h2>
<p>Press <b>F</b>, zoom in, check the name at the top (Left or Right), and click the dark part. Adjust the edge with
the slider, or drag its points. You can also outline it by hand with <b>A</b>.</p>
<h2>Mouse</h2>
<table cellpadding=4>
<tr><td><b>Scroll</b></td><td>Zoom in and out at the mouse</td></tr>
<tr><td><b>Shift + drag</b></td><td>Move the photo around, never placing or moving a point. Dragging an empty part of
the photo, or holding the middle button, works too</td></tr>
<tr><td><b>Drag a point or handle</b></td><td>Move it, any time, even after saving</td></tr>
<tr><td><b>Click the line</b></td><td>Add a point there, and drag it if you like (a + shows where). Once something is drawn</td></tr>
<tr><td><b>Right-click a point</b></td><td>Remove it (or press Delete with the mouse on it)</td></tr>
<tr><td><b>Click a handle</b></td><td>White: lock it in where it is. Red: have it guessed again</td></tr>
</table>
<h2>Keys</h2>
<table cellpadding=4>
<tr><td><b>L B A F</b></td><td>Length, Body condition, Area, Fill blowhole</td></tr>
<tr><td><b>Ctrl+Z, Ctrl+Y</b></td><td>Undo, redo</td></tr>
<tr><td><b>Arrow keys</b></td><td>Nudge the point under the mouse by 1 pixel (Shift: 0.2)</td></tr>
<tr><td><b>Delete</b></td><td>Remove the point under the mouse, or else the whole selected measurement</td></tr>
<tr><td><b>Page Up, Page Down</b></td><td>Previous, next image</td></tr>
<tr><td><b>Ctrl+S, Ctrl+Enter</b></td><td>Save, save and next</td></tr>
<tr><td><b>R</b></td><td>Turn the view so the whale lies flat. Again: back. <b>[ ]</b>: turn 5° (Shift: 1°)</td></tr>
<tr><td><b>H</b></td><td>Hide or show the markings (the selected measurement, if there are several), to look underneath. Shift+H: all of them (the saved
picture always shows everything)</td></tr>
<tr><td><b>0</b></td><td>Show the whole photo</td></tr>
</table>
<h2>Line types</h2>
<p><b>Smooth</b> passes through every point you click. <b>Bezier</b> only passes near the middle ones,
so it comes out a little short on a bent whale. It is the curve MorphoMetriX uses, so pick it to match older measurements. The panel shows all
three lengths, and the saved points file records all three.</p>
<h2>Drones</h2>
<p>Under the photo, the <b>Drone</b> menu fills in the focal length and pixel size. When the day's sheet is found, it is set for
you. To add yours, type its settings, then choose <b>Save these settings as a new drone</b>. The <i>usual</i> one is used for
photos where nothing is found. If a day has a sheet, the app asks before saving settings that don't match it.</p>
<h2>Other species</h2>
<p>The menu at the top left → <b>New species</b> copies the humpback settings, and you change what is different. Its widths start
from the humpback shape, then quickly learn from the animals you measure. Each saved file remembers its species. To share one,
send its file from <b>Open the species folder</b>.</p>
<h2>Reopening</h2>
<p>Saving makes a small file ending in <b>.imp</b> next to the photo. Double-click it to come straight back
to that photo with every point where you left it, even when the app is closed. Keep it in the same folder as the photo.</p>
<h2>Checking against MorphoMetriX</h2>
<p>If an image was measured in MorphoMetriX, tick <b>Show the difference from MorphoMetriX</b> under the measurement. For
a fair check, leave it off until you have finished that image. When you save, the MorphoMetriX files are
moved to a subfolder, never deleted. Then ⚙ → <b>Compare folder with MorphoMetriX</b> lists every image measured both ways.
If the MorphoMetriX files are in a different folder, use <b>Compare with another folder</b>.</p>
<h2>Learning</h2>
<p>When you save a whale where you placed at least 6 handles yourself, its shape joins the average used for the next
guesses on this computer.</p>
"""


def mark_icon(kind):
    """The dot beside each image: filled teal = measured here, ring = measured
    somewhere else (a .csv exists), ring with a dot = measured by the model and
    not checked yet, empty = not measured."""
    pix = QPixmap(32, 32)
    pix.fill(Qt.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.Antialiasing)
    teal = QColor(theme.TEAL)
    if kind == "app":
        p.setBrush(teal)
        p.setPen(Qt.NoPen)
        p.drawEllipse(4, 4, 24, 24)
        p.setPen(QPen(QColor("white"), 4, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawLine(10, 17, 14, 21)
        p.drawLine(14, 21, 22, 12)
    else:
        p.setPen(QPen(teal if kind in ("csv", "unchecked") else QColor(theme.c("border")), 4))
        p.drawEllipse(6, 6, 20, 20)
        if kind == "unchecked":
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(theme.RED))
            p.drawEllipse(11, 11, 10, 10)
    p.end()
    return QIcon(pix)


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowIcon(theme.app_icon())
        self.setAcceptDrops(True)
        self.image_path, self.base, self.saved, self.names = None, None, None, {}
        species.folder = preferences.species_folder()
        if not species.use(preferences.get("species", species.HUMPBACK)):
            species.use(species.HUMPBACK)
        self.shape = shape.ShapeModel(preferences.learned_file())
        self.canvas = Canvas(self.shape, preferences.style())
        self.canvas.options.update(line=preferences.get("line", "smooth"), segments=preferences.get("segments", 20),
                                   follow=preferences.get("follow", True))
        self.canvas.namer = self._take_name
        self.canvas.on_arrow = lambda step: self._arrow(step)
        self.measure, self.looks_panel = MeasurePanel(self.canvas), PreferencesPanel(self.canvas)
        self.details, self.quality = ImageBar(), QualityPanel()
        self._build()
        self._show_species()
        self._shortcuts()
        self.canvas.changed.connect(self._changed)
        self.canvas.moving.connect(self._title)
        self.canvas.message.connect(self._hint)
        self.canvas.auto = AutoMeasure(self.canvas)
        self.canvas.auto.said.connect(self._hint)
        self.canvas.tool_done.connect(lambda: self.choose_tool(self.canvas.tool, True))
        self.canvas.tool_done.connect(self.canvas.auto_turn)
        self.canvas.switch.connect(lambda tool: self.choose_tool(tool, True))
        self.details.changed.connect(self._changed)
        self.quality.changed.connect(self._changed)
        self.choose_tool(preferences.open_in())
        self._changed()
        geometry = preferences.window_geometry()
        if geometry:
            self.restoreGeometry(geometry)
        else:
            self.resize(1440, 860)

    # ---- Building the window --------------------------------------------------------
    def _button(self, text, action, tip="", primary=False):
        b = QPushButton(text)
        b.setFocusPolicy(Qt.NoFocus)
        b.setToolTip(tip)
        b.clicked.connect(lambda: action())
        if primary:
            b.setProperty("primary", True)
        return b

    def _build(self):
        # Top bar
        top = QFrame(objectName="topbar")
        lay = QHBoxLayout(top)
        lay.setContentsMargins(12, 9, 12, 9)
        self.filename = QLabel("No image open", objectName="filename")
        self.filename.setMinimumWidth(80)
        self.b_prev = self._button("\u25c0  Previous", lambda: self.step(-1), "Page Up")
        self.b_next = self._button("Next  \u25b6", lambda: self.step(1), "Page Down")
        self.b_undo = self._button("Undo", self.canvas.undo, "Ctrl+Z")
        self.b_redo = self._button("Redo", self.canvas.redo, "Ctrl+Y")
        self.b_save = self._button("Save", self.save, "Ctrl+S")
        self.b_save_next = self._button("Save and next", self.save_next, "Ctrl+Enter", primary=True)
        self.b_person = self._button("", self.ask_name, "Your name: saved as \"Processed by\" in each .csv. Click to change it")
        self.b_person.setObjectName("person")
        self.updates = UpdateChecker(self)
        self.b_update = self._button(f"v{__version__}  ·  Check for updates", self._check_updates,
                                     "Looks on GitHub for a newer version of IMP. Goes online only when you "
                                     "click; nothing is installed.")
        self.b_update.setObjectName("update")
        self.updates.finished.connect(lambda: (self.b_update.setEnabled(True),
                                               self.b_update.setText(f"v{__version__}  ·  Check for updates")))
        self._show_person()
        self.gear = QToolButton()
        self.gear.setFocusPolicy(Qt.NoFocus)
        self.gear.setPopupMode(QToolButton.InstantPopup)
        self.gear.setMenu(self._menu())
        for w in (self._button("Open folder", self.open_folder), self._button("Open image", self.open_image),
                  self.b_prev, self.b_next):
            lay.addWidget(w)
        lay.addSpacing(10)
        lay.addWidget(self.filename, 1)
        for w in (self.b_update, self.b_person, self.b_undo, self.b_redo, self.b_save, self.b_save_next, self.gear):
            lay.addWidget(w)

        self.gear.setIcon(theme.tool_icon("gear", theme.GREEN))
        self.gear.setIconSize(QSize(20, 20))

        # Tools
        tools = QFrame(objectName="tools")
        lay = QHBoxLayout(tools)
        lay.setContentsMargins(12, 6, 12, 6)
        self.tools = {}
        for name, text, key in TOOLS:
            b = QToolButton(text=text, checkable=True, autoExclusive=True)
            b.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
            b.setIconSize(QSize(20, 20))
            b.setFocusPolicy(Qt.NoFocus)
            b.setToolTip(f"{text} ({key})")
            b.clicked.connect(lambda _=False, n=name: self.choose_tool(n))
            lay.addWidget(b)
            self.tools[name] = b
        lay.addSpacing(14)
        self.name_label = QLabel("Name")
        self.name = QComboBox(editable=True)
        self.name.setMinimumWidth(110)
        self.name.setInsertPolicy(QComboBox.NoInsert)
        self.name.lineEdit().textEdited.connect(self._typed_name)
        self.name.activated.connect(lambda: (self._typed_name(self.name.currentText()), self.canvas.setFocus()))
        self.name.lineEdit().returnPressed.connect(self.canvas.setFocus)
        lay.addWidget(self.name_label)
        lay.addWidget(self.name)
        self.whale = QLabel("")
        self.whale.setProperty("role", "chip")
        self.whale.setToolTip("From the day's photogrammetry sheet")
        self.whale.hide()
        lay.addSpacing(8)
        lay.addWidget(self.whale)
        lay.addStretch(1)
        self.zoom_label = QLabel("")
        self.zoom_label.setProperty("role", "note")
        lay.addWidget(self.zoom_label)
        for text, action, tip in (("\u2212", lambda: self.canvas.zoom(1 / 1.5), "Zoom out"),
                                  ("+", lambda: self.canvas.zoom(1.5), "Zoom in"),
                                  ("Fit", self.canvas.fit, "Show the whole photo (0)")):
            lay.addWidget(self._button(text, action, tip))
        timer = QTimer(self, interval=150)                   # keeps the zoom % up to date
        timer.timeout.connect(lambda: self.zoom_label.setText(
            f"{self.canvas.scale * self.devicePixelRatioF() * 100:.0f}%" if self.canvas.image is not None else ""))
        timer.start()

        # Image list
        self.list = QListWidget()
        self.list.setFocusPolicy(Qt.NoFocus)
        self.list.setTextElideMode(Qt.ElideMiddle)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.list.itemClicked.connect(lambda item: self.go_to(item.data(Qt.UserRole)))
        self.only = QCheckBox("Only what is left to do")
        self.only.setFocusPolicy(Qt.NoFocus)
        self.only.toggled.connect(self._filter)
        self.progress, self.bar = QLabel(""), QProgressBar()
        self.bar.setTextVisible(False)
        left = QWidget()
        lay = QVBoxLayout(left)
        lay.setContentsMargins(10, 10, 6, 10)
        self.species = menu_button()
        self.species.menu().aboutToShow.connect(lambda: self._species_menu(self.species.menu()))
        heading = QLabel("Species")
        heading.setProperty("role", "heading")
        self.age = AgeClass()
        self.age.picked.connect(self._picked_age)
        for w in (heading, self.species, self.age):
            lay.addWidget(w)
        lay.addSpacing(6)
        for w in (self.progress, self.bar, self.only):
            lay.addWidget(w)
        lay.addWidget(self.list, 1)
        keeps = training_dialogs.keeps_training()
        self.training = QPushButton("Add to training..." if keeps else "Export for training...")
        self.training.setToolTip("Adds the measured whales in a folder to the training data." if keeps else
                                 "Gathers the measured whales in a folder into one new folder, to send to whoever trains the model.")
        self.training.setFocusPolicy(Qt.NoFocus)
        self.training.clicked.connect(self.add_to_training if keeps else self.export_for_training)
        lay.addWidget(self.training)

        self.hint = QLabel("", objectName="hint")
        self.hint.setWordWrap(True)
        self.hint.setAlignment(Qt.AlignCenter)
        self.hint.setMinimumHeight(48)                       # always room for two lines, so the photo never jumps
        middle = QWidget()
        lay = QVBoxLayout(middle)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        lay.addWidget(self.hint)
        lay.addWidget(self.canvas, 1)
        lay.addWidget(self.details)

        self.tabs = QTabWidget()
        self.tabs.addTab(self.measure, "Measure")
        self.tabs.addTab(self.quality, "Quality check")
        self.tabs.addTab(self.looks_panel, "Preferences")
        self.tabs.currentChanged.connect(lambda i: i == 0 and self.measure.refresh())
        self.tabs.setMinimumWidth(365)

        split = QSplitter()
        for w in (left, middle, self.tabs):
            split.addWidget(w)
        split.setStretchFactor(1, 1)
        split.setSizes([250, 830, 370])
        split.setChildrenCollapsible(False)
        box = QWidget()
        lay = QVBoxLayout(box)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        lay.addWidget(top)
        lay.addWidget(tools)
        lay.addWidget(split, 1)
        self.setCentralWidget(box)

    def _menu(self):
        menu = QMenu(self)
        menu.addAction("How to use", self.help)
        menu.addSeparator()
        group, mode = QActionGroup(self), preferences.get("theme", "light")
        for name, text in (("light", "Light"), ("dark", "Dark"), ("system", "Match my computer")):
            a = menu.addAction(text, lambda n=name: self.set_theme(n))
            a.setCheckable(True)
            a.setChecked(mode == name)
            group.addAction(a)
        menu.addSeparator()
        inside, start = menu.addMenu("Open photos in"), QActionGroup(self)
        for name, text, _ in TOOLS:
            a = inside.addAction(text, lambda n=name: preferences.put("open_in", n))
            a.setCheckable(True)
            a.setChecked(preferences.open_in() == name)
            start.addAction(a)
        menu.addSeparator()
        menu.addAction("Measure a whole folder...", self.measure_folder)
        menu.addSeparator()
        if training_dialogs.keeps_training():
            menu.addAction("Add to training...", self.add_to_training)
        menu.addAction("Export for training...", self.export_for_training)
        menu.addSeparator()
        menu.addAction("Compare folder with MorphoMetriX...", lambda: self.compare_folder())
        menu.addAction("Compare with another folder...", self.compare_elsewhere)
        menu.addAction("Learned body shapes...", self.learned)
        menu.addAction("About", lambda: QMessageBox.information(self, "About", f"{APP_NAME} {__version__}"))
        return menu

    def _shortcuts(self):
        for keys, action in ((QKeySequence.Undo, self.canvas.undo), ("Ctrl+Y", self.canvas.redo),
                             ("Ctrl+Shift+Z", self.canvas.redo), ("Ctrl+S", self.save),
                             ("Ctrl+Return", self.save_next), ("Ctrl+Enter", self.save_next),
                             ("PgUp", lambda: self.step(-1)), ("PgDown", lambda: self.step(1)),
                             ("0", self.canvas.fit), ("H", lambda: self.canvas.set_hidden(False if self.canvas.hidden else "one")),
                             ("Shift+H", lambda: self.canvas.set_hidden(False if self.canvas.hidden else "all")),
                             ("+", lambda: self.canvas.zoom(1.5)),
                             ("-", lambda: self.canvas.zoom(1 / 1.5)), ("Ctrl+O", self.open_folder), ("F1", self.help)):
            QShortcut(QKeySequence(keys), self, action)
        for n in (1, 2, 3):
            QShortcut(QKeySequence(str(n)), self, lambda n=n: self._press_score(n))
        for name, _, key in TOOLS:
            QShortcut(QKeySequence(key), self, lambda n=name: self.choose_tool(n))

    def _check_updates(self):
        self.b_update.setEnabled(False)
        self.b_update.setText("Checking...")
        self.updates.check()

    def _show_person(self):
        name = preferences.get("name", "")
        self.b_person.setText(f"\u270e  {name}" if name else "\u270e  Your name?")

    def ask_name(self, first=False):
        """Who is measuring: saved as "Processed by" at the top of each .csv."""
        text = ("Welcome to IMP! What is your name? It is saved as \"Processed by\" at the top of every "
                ".csv you save, and shown in the top bar, where you can change it." if first else
                "Your name, saved as \"Processed by\" at the top of every .csv you save:")
        name, ok = QInputDialog.getText(self, "Your name", text, text=preferences.get("name", ""))
        if ok:
            preferences.put("name", name.strip())
        self._show_person()

    def first_time(self):
        """Asks for your name the first time the app opens."""
        if not preferences.get("asked_name", False):
            preferences.put("asked_name", True)
            if not preferences.get("name", ""):
                self.ask_name(first=True)

    def _arrow(self, step):
        """Up/Down move through the quality check when it is showing."""
        return bool(self.tabs.currentWidget() is self.quality and self.image_path and self.quality.move(step))

    def _press_score(self, n):
        if self.tabs.currentWidget() is self.quality and self.image_path:
            self.quality.score_now(n)

    # ---- Species ------------------------------------------------------------------------
    def _species_menu(self, menu):
        menu.clear()
        for key, d in species.every().items():
            a = menu.addAction(d["name"], lambda k=key: self.set_species(k))
            a.setCheckable(True)
            a.setChecked(key == species.now["id"])
        menu.addSeparator()
        menu.addAction("New species...", lambda: self.edit_species(True))
        a = menu.addAction(f"Edit {species.now['name']}...", lambda: self.edit_species(False))
        a.setEnabled(species.now["id"] != species.HUMPBACK)
        menu.addAction("Open the species folder", self.open_species_folder)

    def open_species_folder(self):
        os.makedirs(species.folder, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(species.folder))

    def edit_species(self, new):
        box = SpeciesDialog(self, None if new else species.now)
        if box.exec():
            d = box.profile()
            try:
                species.save(d)
            except (OSError, ValueError) as error:
                QMessageBox.warning(self, "Not saved", str(error))
                return
            self.set_species(d["id"])

    def set_species(self, key):
        """Switches the whole app to a species, and the photo that is open."""
        untouched = not self.canvas.items and not self.unsaved()
        if not species.use(key):
            return
        preferences.put("species", key)
        self._show_species()
        self._set_age(*self._group_of(self.image_path or "", self.details.camera))
        self._fit_groups(self.canvas.items)
        for m in self.canvas.items:
            if m.get("widths"):
                ms.reguess(m, self.shape)
        if untouched:                                         # nothing measured yet: nothing to save
            self.saved = self._state()
        self.measure.refresh()
        self.canvas.update()
        self._changed()
        self._hint("")

    def _show_species(self):
        """Everything on screen that depends on the species."""
        self.shape.open(preferences.learned_file())
        self.age.build(species.now["groups"])
        self.age.show_group(self.canvas.options["group"])
        self.quality.build()
        self.species.setText(species.now["name"])

    @staticmethod
    def _fit_groups(items):
        """Measurements in a group this species doesn't have go in its usual one."""
        for m in items:
            if m.get("widths") and m["widths"]["group"] not in species.group_ids():
                m["widths"]["group"] = species.group_ids()[0]

    @staticmethod
    def _group_of(path, camera):
        """From the file name, else the day's sheet, else the usual group. Never
        carried over from the photo before. And where it came from."""
        name, role = species.group_for(os.path.basename(path)), (camera or {}).get("role") or ""
        if name:
            return name, "From the file name"
        if species.group_for(role):
            return species.group_for(role), f"From the day's sheet ({role})"
        return species.group_ids()[0], "Not in a sheet: check this" if path else ""

    def _set_age(self, group, note=""):
        self.canvas.options["group"] = group
        self.age.show_group(group)
        self.age.note.setText(note)
        self.age.note.setVisible(bool(note))

    def _picked_age(self, group):
        self.measure.set_group(group)
        self._set_age(group, "Chosen by you")

    def set_theme(self, mode):
        preferences.put("theme", mode)
        theme.apply(QApplication.instance(), mode)
        self._tool_icons()
        self._marks()
        self.canvas.update()

    def _tool_icons(self):
        for name, b in self.tools.items():
            b.setIcon(theme.tool_icon(name, theme.WHITE if b.isChecked() else theme.c("text")))

    # ---- Tools and names ----------------------------------------------------------------
    def choose_tool(self, tool, rest=None):
        """rest: clicks change what is there instead of drawing something new.
        Body condition does that by itself once there is a length."""
        chosen = rest is None
        if chosen:
            rest = tool == "body" and any(m["kind"] == "length" for m in self.canvas.items)
        self.tools[tool].setChecked(True)
        self.canvas.set_tool(tool, rest)
        self._tool_icons()
        self._show_name()
        self._hint("")
        if chosen and tool in ("length", "body"):
            self.canvas.auto.start(tool)
        else:
            self.canvas.auto.stop()

    def _hint(self, text):
        if not text and self.canvas.auto.text:
            text = self.canvas.auto.text
        if not text and self.canvas.tool == "body" and not self.canvas.resting and model.why_not(preferences.model_folders()) == "no library":
            text = "To have whales measured automatically, close the app and double-click update.bat.  " + species.how_to_click()
        tool, resting = self.canvas.tool, self.canvas.resting
        if not text and resting:
            text = HINTS[""] + ("" if tool == "body" else f"  To draw another, choose {self.tools[tool].text()} again.")
        self.hint.setText(text or (species.how_to_click() + " " if tool == "body" else "") + HINTS[tool])

    def _settle(self):
        """After undo, redo or delete: ready to measure again when the length is
        gone, and to change it when it is back."""
        c = self.canvas
        if c.tool not in ("length", "body") or c.drawing or c.auto.state == "measuring":
            return
        lengths = any(m["kind"] == "length" for m in c.items)
        if c.resting and not lengths:
            self.choose_tool(c.tool)
        elif not c.resting and lengths and (c.tool == "body" or c.auto.state):
            self.choose_tool(c.tool, True)

    def _next_name(self, tool):
        """The first usual name not used yet in this image."""
        used = {m["name"].lower() for m in self.canvas.items}
        for name in NAMES[tool]:
            if name.lower() not in used:
                return name
        if tool == "fill":
            return ""                                  # a whale has two blowholes: no third name
        word, n = ("Area" if tool == "area" else "Length"), 2
        if word.lower() not in used:
            return word
        while f"{word}{n}".lower() in used:
            n += 1
        return f"{word}{n}"

    def _show_name(self):
        tool = self.canvas.tool
        for w in (self.name, self.name_label):
            w.setVisible(not self.canvas.resting)
        if not self.canvas.resting:
            self.name.clear()
            self.name.addItems(NAMES[tool])
            self.name.setCurrentText(self.names.get(tool) or self._next_name(tool))

    def _typed_name(self, text):
        self.names[self.canvas.tool] = text.strip()

    def _take_name(self, tool, peek=False):
        """The name for the next measurement. peek: only look, don't use it up."""
        name = self.names.get(tool) or self._next_name(tool)
        if not peek:
            self.names.pop(tool, None)
        return name

    # ---- Opening ---------------------------------------------------------------------------
    def open_folder(self):
        folder = QFileDialog.getExistingDirectory(self, "Choose a folder of images", preferences.get("folder", ""))
        if folder:
            self.load_folder(folder)

    def open_image(self):
        kinds = " ".join("*" + t for t in files.IMAGE_TYPES)
        path, _ = QFileDialog.getOpenFileName(self, "Choose an image", preferences.get("folder", ""),
                                              f"Images ({kinds})")
        if path:
            self.load_folder(os.path.dirname(path), path)

    def open_path(self, path):
        """Opens a folder, a photo or a saved points file."""
        if os.path.isdir(path):
            self.load_folder(path)
        elif path.lower().endswith(files.IMAGE_TYPES):
            self.load_folder(os.path.dirname(path), path)
        elif path.lower().endswith((files.ENDING, *files.OLD_ENDINGS)):
            if not os.path.isfile(path):
                QMessageBox.warning(self, "Can't find this file", path)
                return
            image = files.image_of(path)
            if image is None:
                QMessageBox.warning(self, "Can't find the photo", f"{os.path.basename(path)} only holds the points. Put "
                                    "the photo it belongs to in the same folder, then open it again.")
            elif self.image_path is None or not _same(self.base, files.points_base(path)):
                self.load_folder(os.path.dirname(path), image, path)

    def load_folder(self, folder, start=None, points=None):
        """Lists a folder's images and opens one (the first not measured yet).
        points: the saved points to open with it, if not the usual ones."""
        if not self.can_leave():
            return
        try:
            found = files.list_images(folder)
        except OSError as error:
            QMessageBox.warning(self, "Can't open this folder", str(error))
            return
        if start:
            start = os.path.abspath(start)
            if files.is_distorted(start):
                QMessageBox.warning(self, "Distorted Mavic image", "This image still has lens distortion. Undistort "
                                    "it in AragoJ and measure the undistorted one (without _distorted in its name).")
                return
        paths = [os.path.abspath(f) for f in found]
        if start and start not in paths:
            paths.append(start)
        if not paths:
            QMessageBox.information(self, "No images", "There are no images to measure in this folder.\n\n"
                                    "(Pictures ending in -measurements and Mavic images ending in _distorted are left out.)")
            return
        if flight.is_aerial_id(start or paths[0]):
            day = os.path.dirname(os.path.abspath(folder))
            measure = next((p for p in (os.path.join(day, "measurement_files"), day) if os.path.isdir(p) and files.list_images(p)), None)
            answer = self._ask_aerial_id(measure)
            if answer == "measure":
                return self.load_folder(measure)
            if answer == "cancel":
                return
        preferences.put("folder", folder)
        self.list.clear()
        for path in paths:
            item = QListWidgetItem(os.path.basename(path))
            item.setData(Qt.UserRole, path)
            item.setToolTip(os.path.basename(path))
            self.list.addItem(item)
        self._marks()
        self._load(start or next((p for p in paths if not files.status(p)), paths[0]), points)

    def _paths(self, visible=True):
        rows = [self.list.item(i) for i in range(self.list.count())]
        return [r.data(Qt.UserRole) for r in rows if not (visible and r.isHidden())]

    def go_to(self, path):
        if path != self.image_path:
            if self.can_leave():
                self._load(path)
            else:
                self._select_row()

    def step(self, by):
        every, shown = self._paths(False), set(self._paths())
        if self.image_path in every:
            i = every.index(self.image_path) + by
            while 0 <= i < len(every):
                if every[i] in shown:
                    return self.go_to(every[i])
                i += by
        self._hint("That was the last image." if by > 0 else "This is the first image.")

    def _load(self, path, points=None):
        reader = QImageReader(path)
        reader.setAllocationLimit(2048)
        image = reader.read()
        if image.isNull():
            QMessageBox.warning(self, "Can't open this image", f"{os.path.basename(path)}\n\n{reader.errorString()}")
            self._select_row()
            return
        points = points or files.find_points(path)
        items, note, scores, data = [], "", {}, None
        try:
            data = files.read_points(points) if points else None
            kind = data.get("species", {"id": species.HUMPBACK}) if data else species.now
            if kind["id"] != species.now["id"]:
                if species.use(kind["id"]):
                    preferences.put("species", kind["id"])
                    self._show_species()
                    note = f"This photo was measured as {species.now['name']}, so the app switched to that."
                else:
                    note = (f"This was measured as {kind.get('name', kind['id'])}, which is not set up on this computer. "
                            f"It is shown as {species.now['name']}.")
        except Exception:
            pass                                       # damaged: reported below
        details, camera = preferences.details(), flight.find(path)
        if camera:
            details.update(focal=camera["focal"], pixel=camera["pixel"])
        try:
            if points:
                data = data or files.read_points(points)
                items = data["measurements"]
                for m in items:                        # fails here, not later, if a file is damaged
                    m.pop("results", None)             # worked out again when saving
                    ms.value(m)
                    if m.get("widths"):
                        ms.handles(m)
                self._fit_groups(items)
                details.update(data.get("details", {}))
                scores = data.get("quality", {})
                size = data.get("image_size")
                if size and size != [image.width(), image.height()]:
                    note = "This photo is a different size than when it was measured, so the points may be off."
            elif files.status(path) == "csv":
                note = ("Already measured (there is a .csv), but not in this app, so its points can't be shown. "
                        "Saving will ask before replacing it.")
        except Exception:
            items = []
            QMessageBox.warning(self, "Can't read the saved points", f"{os.path.basename(points)} is damaged. "
                                "The image opens without its measurements. The files have not been changed.")
        self.image_path, self.names = path, {}
        self.base = files.points_base(points) if points else files.stem(path)     # where its files are saved
        old = compare.old_file(path)
        try:
            self.measure.old = compare.read_csv(old) if old else {}
        except OSError:
            self.measure.old = {}
        self.canvas.hidden = False
        self._set_age(*self._group_of(path, camera))
        saved = next((m["widths"]["group"] for m in items if m.get("widths")), None)
        if saved:
            self._set_age(saved, "Saved with this whale")
        self.details.set(details)
        self.quality.set(scores)
        self.details.show_size(image.width(), image.height())
        self.details.show_camera(camera, str((data or {}).get("camera_settings_from", "")))
        self.whale.setText(self._which_whale(camera))
        self.canvas.role = self.whale.text()
        self.canvas.sheet = camera or {}                     # role and which whale, for choosing among several
        self.whale.setVisible(False)                         # shown on the photo instead (canvas.role)
        self.canvas.show_image(image, items)
        self.canvas.auto.new_photo()
        self.saved = self._state()
        self.measure.refresh()
        self._select_row()
        tool = preferences.open_in()
        if tool in ("length", "body") and items:             # measured before: ready to change, nothing is measured by itself
            first = next((m for m in items if m["kind"] == "length"), items[0])
            self.canvas.selected = next(i for i, m in enumerate(items) if m is first)
            self.choose_tool(tool_for(first), True)
        else:
            self.choose_tool(tool)
        self._changed()
        self._hint(note)
        self.canvas.auto_turn()                              # measured before: turned at once
        self.canvas.setFocus()

    @staticmethod
    def _which_whale(camera):
        """What the day's sheet says about the whale to measure in this photo."""
        if not camera or not camera.get("role"):
            return ""
        which = camera["which"]
        return f"Measure: {camera['role']}" + (f" ({which})" if which and which.lower() != camera["role"] else "")

    def _select_row(self):
        for i in range(self.list.count()):
            if self.list.item(i).data(Qt.UserRole) == self.image_path:
                self.list.setCurrentRow(i)
                self.list.scrollToItem(self.list.item(i))

    def _marks(self):
        icons, done, check = {k: mark_icon(k) for k in ("", "csv", "app", "unchecked")}, 0, 0
        for i in range(self.list.count()):
            item = self.list.item(i)
            status = files.status(item.data(Qt.UserRole))
            item.setIcon(icons[status])
            item.setData(Qt.UserRole + 1, status)
            item.setToolTip(os.path.basename(item.data(Qt.UserRole)) + ("   (measured by the model: not checked yet)" if status == "unchecked" else ""))
            done += bool(status)
            check += status == "unchecked"
        n = self.list.count()
        self.progress.setText((f"{done} of {n} measured" + (f", {check} not checked" if check else "")) if n else "No folder open")
        self.bar.setRange(0, max(1, n))
        self.bar.setValue(done)
        self._filter()

    def _filter(self):
        for i in range(self.list.count()):
            item = self.list.item(i)
            item.setHidden(self.only.isChecked() and item.data(Qt.UserRole + 1) not in ("", "unchecked")
                           and item.data(Qt.UserRole) != self.image_path)

    # ---- Saving --------------------------------------------------------------------------------
    def _state(self):
        return copy.deepcopy((self.canvas.items, self.details.get(), self.details.settings_from(), self.quality.scores,
                              species.now["id"]))

    def unsaved(self):
        return self.image_path is not None and (bool(self.canvas.drawing) or self._state() != self.saved)

    def can_leave(self):
        """Asks about unsaved changes. True if it is fine to move on."""
        if not self.unsaved():
            return True
        answer = QMessageBox.question(
            self, "Save your measurements?", f"{os.path.basename(self.image_path)} has changes that are not saved.",
            QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel, QMessageBox.Save)
        return answer == QMessageBox.Discard or (answer == QMessageBox.Save and self.save())

    def _ask_replace(self, found):
        """'replace', 'copy' or 'cancel'."""
        box = QMessageBox(QMessageBox.Warning, "Replace existing files?",
                          "This image already has measurement files:\n\n" + "\n".join(map(os.path.basename, found)),
                          parent=self)
        ours = any(f.endswith((files.ENDING, *files.OLD_ENDINGS)) for f in found)
        box.setInformativeText("Replace updates them with what is on screen." if ours else
                               "These were not made by this app. If you replace them, the old ones are moved to a "
                               f"folder called {files.OLD_FOLDER}.")
        replace = box.addButton("Replace", QMessageBox.DestructiveRole)
        both = box.addButton("Keep both", QMessageBox.AcceptRole)
        cancel = box.addButton(QMessageBox.Cancel)
        box.setDefaultButton(cancel)
        box.setEscapeButton(cancel)
        box.exec()
        return {replace: "replace", both: "copy"}.get(box.clickedButton(), "cancel")

    def _ask_guesses(self, n, total):
        """'checked', 'guesses' (save as they are) or 'back'."""
        box = QMessageBox(QMessageBox.Question, "Some widths are still guesses",
                          f"{n} of {total} body widths are still guesses (white handles).", parent=self)
        box.setInformativeText("Have you checked that they sit on the edge of the body? The .m.csv doesn't show which "
                               "ones are guesses.")
        back = box.addButton("Go back", QMessageBox.RejectRole)
        checked = box.addButton("Mark as checked and save", QMessageBox.AcceptRole)
        guesses = box.addButton("Save as guesses", QMessageBox.DestructiveRole)
        box.setDefaultButton(back)
        box.setEscapeButton(back)
        box.exec()
        return {checked: "checked", guesses: "guesses"}.get(box.clickedButton(), "back")

    def _ask_aerial_id(self, measure):
        """'measure' (go to those photos), 'open' or 'cancel'."""
        box = QMessageBox(QMessageBox.Warning, "These are aerial ID photos",
                          "This is the aerial_ID folder. Its photos are headshots, not the ones to measure.", parent=self)
        box.setInformativeText("They have the same names as the photos to measure, so they are easy to mix up.")
        go = box.addButton(f"Open {os.path.basename(measure)}", QMessageBox.AcceptRole) if measure else None
        anyway = box.addButton("Open these anyway", QMessageBox.DestructiveRole)
        cancel = box.addButton(QMessageBox.Cancel)
        box.setDefaultButton(go or cancel)
        box.setEscapeButton(cancel)
        box.exec()
        clicked = box.clickedButton()
        return "measure" if go and clicked is go else "open" if clicked is anyway else "cancel"

    def _ask_settings(self, sheet):
        """Before saving, if the camera settings are not the ones in the day's
        files: 'use' (theirs), 'save' (as they are) or 'back'."""
        now, camera = self.details.get(), self.details.camera
        mine = f"{now['focal']:g} mm and {now['pixel']:g} mm"
        if camera:
            box = QMessageBox(QMessageBox.Warning, "Camera settings don't match",
                              "The camera settings are not the ones for this photo.", parent=self)
            theirs = f"{camera['focal']:g} mm and {camera['pixel']:g} mm"
            box.setInformativeText(f"{camera['source']} says: {theirs}\n({camera['camera']})\n\nYou have: {mine}")
            use = box.addButton(f"Use {camera['focal']:g} and {camera['pixel']:g}", QMessageBox.AcceptRole)
        else:
            box = QMessageBox(QMessageBox.Warning, "Camera settings not checked",
                              f"This photo's settings were not found in {sheet}.", parent=self)
            box.setInformativeText(f"You have: {mine}\n\nSave only if you are sure they are right for this photo.")
            use = None
        save = box.addButton(f"Save with {now['focal']:g} and {now['pixel']:g}", QMessageBox.DestructiveRole)
        back = box.addButton(QMessageBox.Cancel)
        box.setDefaultButton(use or back)
        box.setEscapeButton(back)
        box.exec()
        clicked = box.clickedButton()
        return "use" if use and clicked is use else "save" if clicked is save else "back"

    def _ask_quality(self, n):
        """'check' (go there first), 'save' (without it) or 'back'."""
        box = QMessageBox(QMessageBox.Question, "Quality check not finished",
                          "The quality check hasn't been done for this photo." if n == 0 else
                          f"Only {n} of {len(quality.names())} quality scores have been filled in.", parent=self)
        box.setInformativeText("Any that are missing are saved as NA.")
        check = box.addButton("Go to quality check", QMessageBox.AcceptRole)
        save = box.addButton("Save without", QMessageBox.DestructiveRole)
        back = box.addButton(QMessageBox.Cancel)
        box.setDefaultButton(check)
        box.setEscapeButton(back)
        box.exec()
        return {check: "check", save: "save"}.get(box.clickedButton(), "back")

    def save(self):
        """Writes the .csv, the picture and the points file. True if saved."""
        if self.image_path is None:
            return False
        if self.measure.name.hasFocus():
            self.measure.name.clearFocus()                 # takes in a name still being typed
        if self.canvas.drawing:
            self._hint("Finish the measurement you are drawing first (double-click or Enter), or press Esc.")
            return False
        items = self.canvas.items
        problem = ms.problem(items)
        if problem:
            QMessageBox.information(self, "Not saved yet", problem)
            return False
        if self.saved == self._state() and os.path.isfile(files.output_paths(self.base)["points"]) \
                and os.path.isfile(files.output_paths(self.base)["csv"]):
            self._hint("Already saved.")
            return True
        sheet = flight.sheet(self.image_path)
        self.details.look_again(flight.find(self.image_path))       # the sheet may be newer than this photo
        if self.details.differs() or (sheet and not self.details.camera):
            answer = self._ask_settings(sheet)
            if answer == "back":
                return False
            if answer == "use":
                self.details.use_expected()
        if not self.quality.done() and any(m["kind"] == "length" for m in items):     # not for blowholes alone
            answer = self._ask_quality(quality.scored(self.quality.scores))
            if answer == "check":
                self.tabs.setCurrentWidget(self.quality)
                self._hint("Score each one from 1 (good) to 3 (poor), then save again.")
            if answer != "save":
                return False
        n, total = ms.guessed(items)
        if n:
            widths_are = self._ask_guesses(n, total)
            if widths_are == "back":
                self.canvas.select(next(i for i, m in enumerate(items) if ms.guessed([m])[0]))
                self._hint("White handles are still guesses. Click one to lock it in, or drag it to the edge of the body.")
                return False
        base, moved = self.base, []
        found = files.existing(base)
        own = files.own_files(base)
        if found and (os.path.isfile(own[2]) or os.path.isfile(own[3])) and {os.path.normcase(f) for f in found} <= {os.path.normcase(f) for f in own}:
            found = []                                     # only this app's own files of this photo: just updated
        if found:
            choice = self._ask_replace(found)
            if choice == "cancel":
                return False
            if choice == "copy":
                base = files.free_base(base)
        if n and widths_are == "checked":
            self.canvas.accept_guesses()
            items = self.canvas.items
        paths, details = files.output_paths(base), self.details.get()
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            text = files.csv_text(self.image_path, dict(details, processed_by=preferences.get("name", "")),
                                  ms.results(items), quality.rows(self.quality.scores))
            points = self._points_file(items, details)
            picture = self.canvas.picture()
            # The picture is the slow one: write it under another name, then swap them in together
            temporary = paths["picture"] + ".tmp"
            if not picture.save(temporary, "PNG", 80):
                raise OSError("The picture could not be written. Is the drive full or read-only?")
            if os.path.exists(paths["csv"]):
                with open(paths["csv"], "a"):              # stops here if it is open in Excel
                    pass
            if not (found and choice == "copy"):
                moved = files.set_aside(base)
            files.write_text(paths["csv"], text)
            files.write_text(paths["points"], points)
            os.replace(temporary, paths["picture"])
        except OSError as error:
            QApplication.restoreOverrideCursor()
            locked = isinstance(error, PermissionError)
            QMessageBox.warning(self, "Not saved", ("One of the files is open in another program (Excel?), or you "
                                "can't write to this folder. Close it and save again.\n\n" if locked else "")
                                + str(error))
            return False
        finally:
            if os.path.exists(paths["picture"] + ".tmp"):
                os.remove(paths["picture"] + ".tmp")
        QApplication.restoreOverrideCursor()
        self.base = base
        self._learn(items)
        self.saved = self._state()
        self._marks()
        self._changed()
        self._hint(f"Saved {os.path.basename(paths['csv'])}, its picture and its points. Double-click {os.path.basename(paths['points'])} to come back to it."
                   + (f" The old files are in {files.OLD_FOLDER}." if moved else ""))
        return True

    def _points_file(self, items, details):
        return json.dumps({
            "app": APP_NAME, "version": __version__, "saved": time.strftime("%Y-%m-%d %H:%M:%S"),
            "image": os.path.basename(self.image_path),
            "image_size": [self.canvas.image.width(), self.canvas.image.height()],
            "details": details, "camera_settings_from": self.details.settings_from(),
            "quality": self.quality.scores,
            "species": {"id": species.now["id"], "name": species.now["name"]},
            "measurements": [ms.full(m) for m in items]}, indent=1)

    def _learn(self, items):
        for m in items:
            w = m.get("widths")
            if m["name"].upper() == "TL" and w and w["segments"] == 20 \
                    and ms.placed_on_body(m) >= shape.MIN_PLACED and not m.get("model"):
                try:
                    self.shape.learn(os.path.normcase(self.image_path), w["group"], ms.widths(m) / ms.value(m))
                except OSError:
                    pass                                  # learning is a bonus: never stops a save

    def save_next(self):
        if self.save():
            self.step(1)

    # ---- Keeping the window up to date --------------------------------------------------------------
    def _changed(self):
        self._settle()
        self._show_name()
        self._title()
        self.tabs.setTabText(self.tabs.indexOf(self.quality), "Quality check" + (" \u2713" if self.quality.done() else ""))

    def _title(self):
        is_open = self.image_path is not None
        unsaved = self.unsaved()
        name = os.path.basename(self.image_path) if is_open else "No image open"
        self.filename.setText(name + ("   \u2022 not saved" if unsaved else ""))
        self.setWindowTitle(f"{name} - {APP_NAME}" if is_open else APP_NAME)
        for b in (self.b_prev, self.b_next, self.b_save, self.b_save_next):
            b.setEnabled(is_open)
        self.b_undo.setEnabled(bool(self.canvas.done or self.canvas.drawing))
        self.b_redo.setEnabled(bool(self.canvas.undone))

    def help(self):
        box = QDialog(self)
        box.setWindowTitle("How to use")
        box.resize(680, 720)
        text = QTextBrowser()
        text.setHtml(HELP)
        lay = QVBoxLayout(box)
        lay.addWidget(text)
        box.exec()

    def learned(self):
        n = self.shape.count()
        box = QMessageBox(QMessageBox.Information, "Learned body shapes",
                          f"{n} whale{'' if n == 1 else 's'} you corrected on this computer "
                          f"{'has' if n == 1 else 'have'} been added to the average {species.now['name'].lower()} shape.",
                          parent=self)
        forget = box.addButton("Forget them", QMessageBox.DestructiveRole) if n else None
        box.addButton(QMessageBox.Ok)
        box.exec()
        if forget is not None and box.clickedButton() is forget:
            self.shape.forget()

    def compare_elsewhere(self):
        """The same, with the MorphoMetriX files in a different folder."""
        folder = QFileDialog.getExistingDirectory(self, "Choose the folder with the MorphoMetriX files (it can have "
                                                  "folders inside)", preferences.get("compare_folder", ""))
        if folder:
            preferences.put("compare_folder", folder)
            self.compare_folder(folder)

    def measure_folder(self, folder=None):
        """The model measures every photo in the folder that is not measured yet."""
        if not self.can_leave():
            return None
        folder = folder or (os.path.dirname(self.image_path) if self.image_path else "") or QFileDialog.getExistingDirectory(
            self, "Choose the folder of photos to measure", preferences.get("folder", ""))
        if not folder:
            return None
        results = batch.run(self, folder)
        if results is not None:
            self.load_folder(folder)
            self.only.setChecked(any(r["status"] != "measured" for r in results.values()))
        return results

    def add_to_training(self):
        if self.can_leave():                             # the open whale has to be saved to be added
            return training_dialogs.add(self)

    def export_for_training(self):
        if self.can_leave():
            return training_dialogs.export(self)

    def compare_folder(self, other=None):
        """A table of every image in this folder measured both ways."""
        rows = compare.folder(self._paths(visible=False), other)
        if not rows:
            QMessageBox.information(self, "Nothing to compare yet", "No image in this folder has been measured in both "
                                    "MorphoMetriX and this app yet.")
            return
        head = ["Image", "Name", "MorphoMetriX (px)", "This app (px)", "Difference (px)", "Difference (%)",
                "Widths difference (px)", "Widths difference (%)"]
        lines_, sizes = [], []
        for image, r in rows:
            px, percent = compare.apart(r["old"], r["new"])
            w = compare.widths_apart(r)
            lines_.append([image, r["name"], f"{r['old']:.1f}", f"{r['new']:.1f}", f"{px:.1f}", f"{percent:.2f}"]
                          + ([f"{w[0]:.1f}", f"{w[1]:.2f}"] if w else ["", ""]))

        def average(name, pairs, unit="px"):
            n = len(pairs)
            px, percent = (sum(p[k] for p in pairs) / n for k in (0, 1))
            sizes.append(f"<b>{name}</b>: {percent:.2f}% ({px:.1f} {unit}), from {n} whale{'' if n == 1 else 's'}")
        for name in dict.fromkeys(r["name"].upper() for _, r in rows):
            same = [r for _, r in rows if r["name"].upper() == name]
            average(same[0]["name"] + (" (length)" if same[0]["kind"] == "length" else " (area)"),
                    [compare.apart(r["old"], r["new"]) for r in same],
                    "px" if same[0]["kind"] == "length" else "px\u00b2")
        widths = [w for w in (compare.widths_apart(r) for _, r in rows) if w]
        if widths:
            average("Widths", widths)
        box = QDialog(self)
        box.setWindowTitle("Compared with MorphoMetriX")
        box.resize(1060, 560)
        table = QTableWidget(len(lines_), len(head))
        table.setHorizontalHeaderLabels(head)
        table.setEditTriggers(QTableWidget.NoEditTriggers)
        table.verticalHeader().hide()
        for i, line in enumerate(lines_):
            for j, text in enumerate(line):
                table.setItem(i, j, QTableWidgetItem(text))
        table.resizeColumnsToContents()
        summary = QLabel("Average absolute difference from MorphoMetriX:<br><br>" + "<br>".join(sizes) +
                         "<br><br>Bigger and smaller count the same. Widths are averaged over the whole body, without the "
                         "fluke (95%).")
        summary.setWordWrap(True)
        lay = QVBoxLayout(box)
        lay.addWidget(summary)
        lay.addWidget(table, 1)
        lay.addWidget(self._button("Save as .csv, with every width",
                                   lambda: self._save_table(compare.every_measurement(rows))))
        box.exec()

    def _save_table(self, rows):
        path, _ = QFileDialog.getSaveFileName(self, "Save the table", os.path.join(
            os.path.dirname(self.image_path), "comparison_with_MorphoMetriX.csv"), "CSV (*.csv)")
        if path:
            try:
                with open(path, "w", newline="", encoding="utf-8-sig") as f:
                    csv.writer(f).writerows(rows)
            except OSError as error:
                QMessageBox.warning(self, "Not saved", f"Is the file open in Excel?\n\n{error}")

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event):
        self.open_path(event.mimeData().urls()[0].toLocalFile())

    def closeEvent(self, event):
        if self.can_leave():
            preferences.set_window_geometry(self.saveGeometry())
            self.canvas.auto.close()
            event.accept()
        else:
            event.ignore()


def _same(a, b):
    return os.path.normcase(os.path.abspath(a)) == os.path.normcase(os.path.abspath(b))


def run():
    path = os.path.abspath(sys.argv[1]) if len(sys.argv) > 1 and os.path.exists(sys.argv[1]) else ""
    if sys.platform == "win32":                           # shows the app's own icon in the taskbar
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_NAME)
    app = QApplication.instance() or QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    if path and open_files.send(path):                    # already open: it opens the file there
        return
    theme.apply(app, preferences.get("theme", "light"))
    window = MainWindow()
    window.show()
    QTimer.singleShot(400, window.first_time)              # the first time: asks for your name
    open_files.listen(window)
    try:
        if open_files.register():
            open_files.refresh_icons()
    except OSError:
        pass                                              # only double-clicking needs it
    if path:
        QTimer.singleShot(0, lambda: window.open_path(path))
    sys.exit(app.exec())
