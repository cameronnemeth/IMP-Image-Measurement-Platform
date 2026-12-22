# =============================================================================
# drawing.py: draws the measurements, on screen and on the saved picture
# =============================================================================
# The same code draws both, so the saved picture matches what you saw.
# place: turns image positions into drawing positions (the zoom)
# k:     makes everything bigger on the full-size saved picture
# =============================================================================

import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainterPath, QPen, QPolygonF

from .core import lines
from .core import measurements as ms

SHOW = {"lines": True, "points": True, "shading": True}      # everything
SHAPES = ["Open circle", "Target", "Dot", "Cross", "Square", "Diamond", "None"]
CENTERS = ["None", "Dot", "Cross"]
TURNS = ["Off", "Head left", "Head right"]        # turning the whale flat by itself       # what marks the exact spot inside an open shape
OPEN = ("Open circle", "Target", "Square", "Diamond")
DARK = QColor(0, 25, 22)


def _color(name, opacity=100):
    color = QColor(name)
    color.setAlphaF(opacity / 100)
    return color


def _stroke(p, path, color, thickness, outline, dashed=False, edge=2):
    """A line with a thin dark edge, so it shows on both foam and dark skin."""
    p.setBrush(Qt.NoBrush)
    for width, ink in (((thickness + edge, None),) if outline else ()) + ((thickness, color),):
        if ink is None:
            ink = QColor(DARK)
            ink.setAlphaF(0.55 * color.alphaF())
        pen = QPen(ink, width, Qt.SolidLine, Qt.FlatCap, Qt.RoundJoin)
        if dashed:
            pen.setDashPattern([max(1.0, 5 / width), max(1.0, 4 / width)])
        p.setPen(pen)
        p.drawPath(path)


def marker(p, at, shape, r, color, thickness, outline, hollow=False, center="None", center_opacity=None):
    if shape == "None" or r <= 0:
        return
    x, y = at
    path, solid = QPainterPath(), shape == "Dot"
    if shape in ("Dot", "Open circle", "Target"):
        path.addEllipse(QPointF(x, y), r, r)
    elif shape == "Square":
        path.addRect(QRectF(x - r, y - r, 2 * r, 2 * r))
    elif shape == "Diamond":
        path.addPolygon(QPolygonF([QPointF(x, y - r), QPointF(x + r, y), QPointF(x, y + r),
                                   QPointF(x - r, y), QPointF(x, y - r)]))
    if shape in ("Target", "Cross"):
        a, b = (0.6 * r, 1.4 * r) if shape == "Target" else (0.25 * r, r)
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            path.moveTo(x + dx * a, y + dy * a)
            path.lineTo(x + dx * b, y + dy * b)
    if solid and not hollow:
        p.setPen(QPen(DARK, thickness * 0.5) if outline else Qt.NoPen)
        p.setBrush(color)
        p.drawPath(path)
    else:
        _stroke(p, path, color, thickness, outline, dashed=hollow)
    if center_opacity is not None:
        color = QColor(color)
        color.setAlphaF(center_opacity / 100)
    if shape in OPEN and center == "Dot":
        p.setPen(Qt.NoPen)
        p.setBrush(color)
        dot = max(1.0, thickness * 0.6)
        p.drawEllipse(QPointF(x, y), dot, dot)
    elif shape in OPEN and center == "Cross":
        plus = QPainterPath()
        for dx, dy in ((1, 0), (0, 1)):
            plus.moveTo(x - dx * r * 0.45, y - dy * r * 0.45)
            plus.lineTo(x + dx * r * 0.45, y + dy * r * 0.45)
        _stroke(p, plus, color, max(1.0, thickness * 0.5), False)


def add_mark(p, at):
    """The + that shows where a click would add a point."""
    x, y = at
    plus = QPainterPath()
    for dx, dy in ((4, 0), (0, 4)):
        plus.moveTo(x - dx, y - dy)
        plus.lineTo(x + dx, y + dy)
    p.setPen(QPen(QColor("#FFFFFF"), 1.5))
    p.setBrush(QColor("#009782"))
    p.drawEllipse(QPointF(x, y), 8, 8)
    _stroke(p, plus, QColor("#FFFFFF"), 1.8, False)


def _keep_open(p, spots):
    """Stops lines from being drawn inside open shapes, so you can see the
    body edge through them. spots: (position, radius) pairs."""
    everything = QPainterPath()
    everything.addRect(QRectF(-1e5, -1e5, 3e5, 3e5))
    holes = QPainterPath()
    holes.setFillRule(Qt.WindingFill)
    for (x, y), r in spots:
        holes.addEllipse(QPointF(x, y), r, r)
    p.setClipPath(everything.subtracted(holes))


def _path(points, closed=False):
    path = QPainterPath()
    poly = QPolygonF([QPointF(x, y) for x, y in points])
    path.addPolygon(poly)
    if closed:
        path.closeSubpath()
    return path


def _label(p, text, at, size, k):
    font = QFont(p.font())
    font.setPixelSize(max(6, int(size * k)))
    font.setBold(True)
    p.setFont(font)
    m = QFontMetricsF(font)
    box = QRectF(at[0], at[1], m.horizontalAdvance(text) + 10 * k, m.height() + 4 * k)
    back = QColor(DARK)
    back.setAlpha(190)
    p.setPen(Qt.NoPen)
    p.setBrush(back)
    p.drawRoundedRect(box, 3 * k, 3 * k)
    p.setPen(QColor("#FFFFFF"))
    p.drawText(box, Qt.AlignCenter, text)


def draw(p, items, style, place, k=1.0, hover=None, selected=None, fine=False, show=SHOW, skip=None):
    """items: the measurements. hover: (item number, part, index) under the
    mouse. selected: the item number being edited. fine: draws small areas
    (blowholes) with thinner lines, so the saved picture does not cover them. show: which parts to draw.
    skip: the number of an item to leave out."""
    outline = style["all"]["outline"]
    for i, m in enumerate(items):
        if len(m["points"]) == 0 or i == skip:
            continue
        on = lambda part, j: hover == (i, part, j)
        if m["kind"] == "area":
            s = style["area"]
            ka = min(k, max(0.2, ms.value(m) ** 0.5 / 40)) if fine else k
            at = place(np.array(m["points"]))
            path = _path(at, closed=True)
            if show["shading"]:
                p.setPen(Qt.NoPen)
                p.setBrush(_color(s["shade"], s["shade_opacity"]))
                p.drawPath(path)
            if show["lines"]:
                _stroke(p, path, _color(s["color"], s["opacity"]), s["thickness"] * ka, outline,
                        edge=2 * ka if fine else 2)
            if show["points"] and not fine and (selected == i or hover and hover[0] == i):
                for j, q in enumerate(at):
                    big = 1.7 if on("point", j) else 1
                    marker(p, q, s["shape"], s["size"] * k * big, _color(s["color"], s["opacity"]),
                           s["thickness"] * k, outline)
            corner = at.max(0)
        else:
            s, w = style["line"], style["widths"]
            at = place(np.array(m["points"]))
            if m["widths"] and ms.value(m) > 0:
                centers, a, b = (place(q) for q in ms.handles(m))
                p.save()
                if w["shape"] in OPEN and show["points"]:
                    _keep_open(p, [(q, w["size"] * k) for q in np.vstack([a, b])])
                if w["contour"] and show["lines"]:
                    tips = place(np.array([m["points"][0], m["points"][-1]]))
                    ring = np.vstack([tips[:1], a, tips[1:], b[::-1]])
                    _stroke(p, _path(ring, closed=True), _color(w["guess"], 70), w["thickness"] * k * 0.6, outline)
                if w["cross"] and show["lines"]:
                    for j in range(len(centers)):
                        _stroke(p, _path([a[j], b[j]]), _color(w["cross_color"], w["cross_opacity"]),
                                max(1.0, w["thickness"] * k * 0.5), False)
                p.restore()
                for j in range(len(centers) if show["points"] else 0):
                    for side, q in enumerate((a[j], b[j])):
                        state = m["widths"]["state"][side][j]
                        big = 1.35 if on("AB"[side], j) else 1
                        marker(p, q, w["shape"], w["size"] * k * big, _color(w["guess" if state == "model" else state], w["opacity"]),
                               w["thickness"] * k, outline, hollow=state == "hidden", center=w["center"],
                               center_opacity=w.get("center_opacity"))
            line = place(lines.trace(m["points"], m["line"]))
            p.save()
            if s["shape"] in OPEN and show["points"]:
                _keep_open(p, [(q, s["size"] * k) for q in at])
            if show["lines"]:
                _stroke(p, _path(line), _color(s["color"], s["opacity"]), s["thickness"] * k, outline)
            p.restore()
            for j, q in enumerate(at if show["points"] else ()):
                big = 1.4 if on("point", j) else 1
                marker(p, q, s["shape"], s["size"] * k * big, _color(s["points"], s["opacity"]),
                       s["thickness"] * k, outline, center=s["center"], center_opacity=s.get("center_opacity"))
            corner = at[-1]
        if style["all"]["labels"] and m["name"]:
            kl = max(0.6, ka) if m["kind"] == "area" and fine else k
            _label(p, m["name"], (corner[0] + 12 * kl, corner[1] + 2 * kl), style["all"]["label_size"], kl)


def role(p, text, at, middle):
    """Which whale to measure, on the photo: a dark label that reads on water
    and foam. It leans toward the middle of the photo, so it stays on it."""
    f = QFont()
    f.setPointSizeF(13)
    f.setBold(True)
    p.setFont(f)
    box = QFontMetricsF(f).boundingRect(text).adjusted(-10, -6, 10, 6)
    x = at[0] - (box.width() if at[0] > middle[0] else 0)
    y = at[1] - (box.height() if at[1] > middle[1] else 0)
    rect = QRectF(x, y, box.width(), box.height())
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(0, 60, 51, 215))
    p.drawRoundedRect(rect, 6, 6)
    p.setPen(QColor("white"))
    p.drawText(rect, Qt.AlignCenter, text)


def whales(p, found):
    """Marks the whales you can choose from, (rostrum, notch) of each, without
    covering them: so you can see which one lies best for measuring. A short
    bar just past each end, and a number past the head."""
    f = QFont()
    f.setPointSizeF(12)
    f.setBold(True)
    p.setFont(f)
    for i, (a, b) in enumerate(found, 1):
        a, b = np.asarray(a, float), np.asarray(b, float)
        size = float(np.hypot(*(b - a))) or 1.0
        along = (b - a) / size
        side = np.array([-along[1], along[0]])
        reach = 0.1 * size + 6                             # a short bar across each end, just past the whale
        for end, out in ((a, -along), (b, along)):
            tip = end + out * (0.03 * size + 8)
            for pen in (QPen(QColor(0, 0, 0, 150), 6, Qt.SolidLine, Qt.RoundCap), QPen(QColor(255, 255, 255, 235), 3, Qt.SolidLine, Qt.RoundCap)):
                p.setPen(pen)
                p.drawLine(QPointF(*(tip + side * reach)), QPointF(*(tip - side * reach)))
        head = a - along * (0.03 * size + 8 + 26)          # the number: past the head, in the water
        rect = QRectF(head[0] - 15, head[1] - 15, 30, 30)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 60, 51, 220))
        p.drawEllipse(rect)
        p.setPen(QColor("white"))
        p.drawText(rect, Qt.AlignCenter, str(i))
