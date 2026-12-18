# =============================================================================
# quality_panel.py: the Quality check tab
# =============================================================================
# The questions and their wording are in the species profile. The detailed
# instructions for humpbacks are a web page, resources/quality_guide.html: put pictures in
# the same folder and they show up in it.
# =============================================================================

from PySide6.QtCore import QUrl, Signal
from PySide6.QtWidgets import (
    QDialog, QFrame, QHBoxLayout, QPushButton, QTextBrowser, QVBoxLayout, QWidget)

from . import theme
from .core import quality, species
from .panels import column, label, scrolling


class QualityPanel(QWidget):
    changed = Signal()

    def __init__(self):
        super().__init__()
        self.scores, self.box = {}, None
        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(0, 0, 0, 0)
        self.build()

    def build(self):
        """The checks of the species in use. Scores that still fit are kept."""
        if self.box:
            self.lay.removeWidget(self.box)
            self.box.deleteLater()
        self.scores = quality.clean(self.scores)
        self.buttons, self.cards = {}, {}
        box = column(label("Quality check", "heading"),
                     label("Click a score for each one, or press 1, 2 or 3 for the one outlined in red. Click a score "
                           "again to clear it.", "note"), margin=12)
        for check in quality.checks():
            name, title, question, meanings = (check[k] for k in ("name", "title", "question", "scores"))
            card = QFrame(objectName="card")
            lay = QVBoxLayout(card)
            lay.setContentsMargins(10, 7, 10, 8)
            lay.setSpacing(4)
            top = QHBoxLayout()
            top.addWidget(label(f"<b>{title}</b>"), 1)
            for n in (1, 2, 3):
                b = QPushButton(str(n))
                b.setCheckable(True)
                b.setProperty("score", n)
                b.setFixedWidth(38)
                b.setToolTip(meanings[n - 1].capitalize())
                b.clicked.connect(lambda _=False, name=name, n=n: self.score(name, n))
                top.addWidget(b)
                self.buttons[name, n] = b
            lay.addLayout(top)
            lay.addWidget(label(question))
            lay.addWidget(label("&nbsp;&nbsp; ".join(f"<b>{n}</b>&nbsp;{text}" for n, text in enumerate(meanings, 1)),
                                "note"))
            box.layout().addWidget(card)
            self.cards[name] = card
        self.status = label("", "good")
        guide = QPushButton("Detailed instructions")
        guide.clicked.connect(self.guide)
        box.layout().addWidget(self.status)
        box.layout().addWidget(guide)
        box.layout().addStretch(1)
        self.box = scrolling(box)
        self.lay.addWidget(self.box)
        self.refresh()

    def set(self, scores):
        self.scores = quality.clean(scores)
        self.refresh()

    def score(self, name, n):
        self.scores[name] = None if self.scores[name] == n else n
        self.refresh()
        self.changed.emit()

    def next(self):
        """The first one without a score, or None."""
        return next((name for name in quality.names() if self.scores[name] is None), None)

    def score_next(self, n):
        if self.next():
            self.score(self.next(), n)

    def done(self):
        return self.next() is None

    def refresh(self):
        for (name, n), b in self.buttons.items():
            b.setChecked(self.scores[name] == n)
        for name, card in self.cards.items():
            now = name == self.next()
            if card.property("now") != now:
                card.setProperty("now", now)
                card.style().unpolish(card)
                card.style().polish(card)
        n, total = quality.scored(self.scores), len(quality.names())
        self.status.setText("<b>Quality check done.</b> Save to keep the scores." if n == total
                            else f"{n} of {total} scored")

    def guide(self):
        box = QDialog(self)
        box.setWindowTitle("Quality check: detailed instructions")
        box.resize(760, 760)
        text = QTextBrowser()
        if species.now["id"] == species.HUMPBACK:
            text.setSource(QUrl.fromLocalFile(theme.resource("quality_guide.html")))
        else:                                             # from the wording in its profile
            text.setHtml("<h2>Quality check</h2>" + "".join(
                f"<h3>{c['title']}</h3><p>{c['question']}</p><p>" + "<br>".join(
                    f"<b>{n}</b>&nbsp; {t.capitalize()}" for n, t in enumerate(c["scores"], 1)) + "</p>"
                for c in quality.checks()))
        lay = QVBoxLayout(box)
        lay.addWidget(text)
        box.exec()
