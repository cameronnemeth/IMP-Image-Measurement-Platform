# =============================================================================
# quality_panel.py: the Quality check tab
# =============================================================================
# One check is open at a time, with its example photos and definitions. The
# wording and the names of the pictures are in the species profile.
# =============================================================================

from html import escape

from PySide6.QtCore import Qt, QUrl, Signal
from PySide6.QtGui import QPainter, QPixmap
from PySide6.QtWidgets import (
    QDialog, QFrame, QHBoxLayout, QPushButton, QTextBrowser, QVBoxLayout, QWidget)

from .core import quality, species
from .panels import column, label, scrolling

GRADES = ("good", "medium", "poor")


class Picture(QWidget):
    """The example photos, as wide as the panel. Click to see them larger."""
    clicked = Signal()

    def __init__(self, path):
        super().__init__()
        self.picture, self.drawn = QPixmap(path), QPixmap()
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip("Click to see them larger")

    def resizeEvent(self, e):
        if not self.picture.isNull():
            self.setFixedHeight(round(self.width() * self.picture.height() / self.picture.width()))

    def paintEvent(self, e):
        size = self.size() * self.devicePixelRatioF()
        if self.drawn.size() != size:
            self.drawn = self.picture.scaled(size, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
        QPainter(self).drawPixmap(self.rect(), self.drawn)

    def mouseReleaseEvent(self, e):
        self.clicked.emit()


class Card(QFrame):
    """One check. Click it to open it."""
    clicked = Signal()

    def __init__(self):
        super().__init__(objectName="card")
        self.setCursor(Qt.PointingHandCursor)

    def mouseReleaseEvent(self, e):
        self.clicked.emit()


class QualityPanel(QWidget):
    changed = Signal()

    def __init__(self):
        super().__init__()
        self.scores, self.box, self.chosen = {}, None, None
        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(0, 0, 0, 0)
        self.build()

    def build(self):
        """The checks of the species in use. Scores that still fit are kept."""
        if self.box:
            self.lay.removeWidget(self.box)
            self.box.deleteLater()
        self.scores, self.chosen = quality.clean(self.scores), None
        self.buttons, self.cards, self.bodies = {}, {}, {}
        box = column(label("Quality check", "heading"),
                     label("Score the open one: click, or press 1, 2 or 3. Up and Down arrows move between checks. Click a score again to clear it.", "note"),
                     margin=12)
        for check in quality.checks():
            name, card = check["name"], Card()
            card.clicked.connect(lambda name=name: self.open(name))
            lay = QVBoxLayout(card)
            lay.setContentsMargins(10, 7, 10, 8)
            lay.setSpacing(6)
            top = QHBoxLayout()
            top.addWidget(label(f"<b>{escape(check['title'])}</b>"), 1)
            for n, text in enumerate(check["scores"], 1):
                b = QPushButton(str(n))
                b.setCheckable(True)
                b.setProperty("score", n)
                b.setFixedWidth(38)
                b.setToolTip(f"<p>{escape(text)}</p>")
                b.clicked.connect(lambda _=False, name=name, n=n: self.score(name, n))
                top.addWidget(b)
                self.buttons[name, n] = b
            lay.addLayout(top)
            body = column()
            path = species.picture(check.get("picture"))
            if path:
                picture = Picture(path)
                picture.clicked.connect(lambda name=name: self.guide(name))
                body.layout().addWidget(picture)
            for n, text in enumerate(check["scores"], 1):
                body.layout().addWidget(label(f"<b>{n} ({GRADES[n - 1]})</b>&nbsp; {escape(text)}"))
            lay.addWidget(body)
            box.layout().addWidget(card)
            self.cards[name], self.bodies[name] = card, body
        self.status = label("", "good")
        guide = QPushButton("See all definitions and photos")
        guide.clicked.connect(lambda: self.guide())
        box.layout().addWidget(self.status)
        box.layout().addWidget(guide)
        if species.now.get("quality_source"):
            box.layout().addWidget(label("From " + escape(species.now["quality_source"]), "note"))
        box.layout().addStretch(1)
        self.box = scrolling(box)
        self.lay.addWidget(self.box)
        self.refresh()

    def set(self, scores):
        self.scores, self.chosen = quality.clean(scores), None
        self.refresh()

    def open(self, name):
        self.chosen = name
        self.refresh()

    def score(self, name, n):
        self.scores[name], self.chosen = None if self.scores[name] == n else n, None
        self.refresh()
        self.changed.emit()

    def now(self):
        """The open one: the one clicked, or else the first without a score."""
        return self.chosen or next((name for name in quality.names() if self.scores[name] is None), None)

    def move(self, step):
        """Up or Down: open the check above or below."""
        names = quality.names()
        if not names:
            return False
        now = self.now()
        i = names.index(now) if now in names else (-1 if step > 0 else len(names))
        self.chosen = names[max(0, min(len(names) - 1, i + step))]
        self.refresh()
        return True

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Up, Qt.Key_Down):
            self.move(-1 if e.key() == Qt.Key_Up else 1)
        else:
            super().keyPressEvent(e)

    def score_now(self, n):
        if self.now():
            self.score(self.now(), n)

    def done(self):
        return quality.scored(self.scores) == len(quality.names())

    def refresh(self):
        now = self.now()
        for (name, n), b in self.buttons.items():
            b.setChecked(self.scores[name] == n)
        for name, card in self.cards.items():
            self.bodies[name].setVisible(name == now)
            if card.property("now") != (name == now):
                card.setProperty("now", name == now)
                card.style().unpolish(card)
                card.style().polish(card)
        n, total = quality.scored(self.scores), len(quality.names())
        self.status.setText("<b>Quality check done.</b> Save to keep the scores." if self.done()
                            else f"{n} of {total} scored")

    @staticmethod
    def guide_html():
        """Every check: its photos, with each definition under its photo."""
        parts = []
        for c in quality.checks():
            path = species.picture(c.get("picture"))
            photo = f'<img src="{QUrl.fromLocalFile(path).toString()}" width="780">' if path else ""
            parts.append(f'<h3><a name="{c["name"]}"></a>{escape(c["title"])}</h3>{photo}'
                         '<table width="780" cellpadding="8"><tr>' + "".join(
                             f'<td width="33%"><b>Score {n} ({g})</b><br>{escape(t)}</td>'
                             for n, (g, t) in enumerate(zip(GRADES, c["scores"]), 1)) + "</tr></table>")
        source = species.now.get("quality_source")
        return "<h2>Quality check</h2>" + (f"<p>From {escape(source)}</p>" if source else "") + "".join(parts)

    def guide(self, name=None):
        box = QDialog(self)
        box.setWindowTitle("Quality check: definitions and example photos")
        box.resize(850, 780)
        text = QTextBrowser()
        text.setHtml(self.guide_html())
        lay = QVBoxLayout(box)
        lay.addWidget(text)
        box.show()
        if name:
            text.scrollToAnchor(name)
        box.exec()
