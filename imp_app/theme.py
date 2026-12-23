# =============================================================================
# theme.py: how the app looks
# =============================================================================
# Palette (Cameron's choice, the Liverpool FC colors):
#   white  #FFFFFF   the background and panels
#   red    #D01317   the top bar, headings, the open tab
#   teal   #009782   accents: measured images, progress, thin lines
#   dark green #003C33   the tool in use, Save and next, the bottom bar, text; chosen things in dark mode
#   dark red   #5E1208   pressed or switched-off buttons on the red bar, warnings in dark mode
# Dark mode is near-black (#0B0B0B), as light mode is white.
# Colors drawn ON the whale images are separate: see STYLE in preferences.py.
#
#   label.setProperty("role", "note")      gray explanation text
#   label.setProperty("role", "warning")   red-edged box
#   button.setProperty("primary", True)    red main button
# =============================================================================

import os

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QGuiApplication, QIcon, QPainter, QPalette, QPen, QPixmap, QPolygonF

WHITE, RED, TEAL = "#FFFFFF", "#D01317", "#009782"
GREEN, DARK_RED = "#003C33", "#5E1208"

# The quick choices when picking a color (Preferences tab)
THEME_COLORS = [("White", WHITE), ("Red", RED), ("Dark green", GREEN), ("Teal", TEAL), ("Dark red", DARK_RED)]

COLORS = {
    "light": dict(window=WHITE, base=WHITE, text=GREEN, note="#51716C", button="#F3F7F6",
                  border="#C4D4D1", disabled="#93A8A4", image="#E3EBE9", teal="#007D6C", pick="#D9EFEC", heading=RED, tool=GREEN,
                  choice=GREEN, warn="#FBEAEA", warn_text=DARK_RED, tool_edge=GREEN, panel="#D9EFEC"),
    # Dark mode: near-black, as light mode is white, with the dark green and dark red as the
    # second colors (chosen rows, the tool in use, boxes) and teal and red as accents
    "dark": dict(window="#0B0B0B", base="#151515", text="#F2F2F2", note="#A8A8A8", button="#1E1E1E",
                 border="#333333", disabled="#6E6E6E", image="#000000", teal="#2CC4AE", pick=GREEN, heading=WHITE, tool=GREEN,
                 choice=TEAL, warn=DARK_RED, warn_text=WHITE, tool_edge=TEAL, panel="#1E1E1E"),
}
_current = "light"


def resource(name):
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "resources", name)


def app_icon():
    icon = QIcon(resource("icon.png"))
    icon.addFile(resource("icon_1024.png"))
    return icon


def current():
    return _current


def c(name):
    return COLORS[_current][name]


def tool_icon(name, color):
    """The small pictures on the tool buttons, drawn here so they can change
    color with the theme."""
    size = 64
    pix = QPixmap(size, size)
    pix.fill(Qt.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.Antialiasing)
    ink = QColor(color)
    p.setPen(QPen(ink, 5, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    if name in ("length", "body"):
        p.drawLine(8, 32, 56, 32)
        if name == "length":
            p.drawLine(8, 22, 8, 42)
            p.drawLine(56, 22, 56, 42)
        else:
            for x, r in ((18, 11), (30, 18), (42, 12)):
                p.drawLine(x, 32 - r, x, 32 + r)
    elif name == "area":
        shape = QPolygonF([QPointF(*q) for q in ((12, 40), (22, 14), (48, 12), (54, 38), (32, 54))])
        light = QColor(ink)
        light.setAlpha(70)
        p.setBrush(light)
        p.drawPolygon(shape)
    elif name == "fill":
        p.setBrush(ink)
        p.drawEllipse(QRectF(10, 16, 18, 32))
        p.drawEllipse(QRectF(36, 16, 18, 32))
    elif name == "gear":
        p.setPen(Qt.NoPen)
        p.setBrush(ink)
        p.translate(32, 32)
        for _ in range(8):
            p.drawRoundedRect(QRectF(-5, -29, 10, 16), 3, 3)
            p.rotate(45)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(ink, 11))
        p.drawEllipse(QPointF(0, 0), 14.5, 14.5)
    p.end()
    return QIcon(pix)


def _stylesheet(k):
    tick = resource("tick.png").replace("\\", "/")
    return f"""
    QWidget {{ color: {k['text']}; font-size: 13px; }}
    QMainWindow, QDialog {{ background: {k['window']}; }}
    QScrollArea, QScrollArea > QWidget > QWidget {{ background: {k['window']}; border: none; }}

    #topbar {{ background: {RED}; border-bottom: 4px solid {TEAL}; }}
    #topbar QLabel {{ color: {WHITE}; background: transparent; }}
    #topbar #filename {{ font-size: 15px; font-weight: bold; }}
    #topbar QPushButton, #topbar QToolButton {{ background: {WHITE}; color: {GREEN}; border: none;
        border-radius: 4px; padding: 7px 12px; font-weight: bold; }}
    #topbar QPushButton:hover, #topbar QToolButton:hover {{ background: #D9EFEC; }}
    #topbar QPushButton:disabled {{ background: #A91014; color: #E9A6A8; }}
    #topbar QPushButton[primary="true"] {{ background: {GREEN}; color: {WHITE}; }}
    #topbar QPushButton[primary="true"]:hover {{ background: {TEAL}; }}
    #topbar QPushButton[primary="true"]:disabled {{ background: {DARK_RED}; color: #C98F8C; }}
    #topbar QToolButton::menu-indicator {{ image: none; }}
    #topbar QPushButton#person {{ background: {TEAL}; color: {WHITE}; }}
    #topbar QPushButton#update {{ background: transparent; color: {WHITE}; border: 1px solid {WHITE}; }}
    #topbar QPushButton#update:hover {{ background: rgba(255, 255, 255, 40); }}
    #topbar QPushButton#person:hover {{ background: {GREEN}; }}

    #tools {{ background: {k['window']}; border-bottom: 1px solid {k['border']}; }}
    #tools QToolButton {{ background: transparent; border: 1px solid transparent; border-radius: 5px;
        padding: 5px 11px; font-weight: bold; }}
    #tools QToolButton:hover {{ background: {k['button']}; border-color: {k['border']}; }}
    #tools QToolButton:checked {{ background: {k['tool']}; color: {WHITE}; border-color: {k['tool_edge']}; }}
    #hint {{ background: {GREEN}; color: {WHITE}; padding: 6px 12px; }}
    #imagebar {{ background: {k['window']}; border-top: 3px solid {TEAL}; }}
    #imagebar QPushButton[use="true"] {{ background: {RED}; color: {WHITE}; border: none; font-weight: bold; }}
    #imagebar QPushButton[use="true"]:hover {{ background: #E5282C; }}

    QPushButton {{ background: {k['button']}; border: 1px solid {k['border']}; border-radius: 4px;
                   padding: 6px 11px; }}
    QPushButton:hover {{ border-color: {TEAL}; }}
    QPushButton:pressed {{ background: {k['pick']}; }}
    QPushButton:disabled {{ color: {k['disabled']}; }}
    QPushButton[picker="true"] {{ background: {k['base']}; text-align: left; font-weight: bold; padding: 5px 20px 5px 8px; }}
    QPushButton[picker="true"]::menu-indicator {{ subcontrol-position: right center; subcontrol-origin: padding; right: 7px; }}
    QPushButton[primary="true"] {{ background: {RED}; color: {WHITE}; border: none; font-weight: bold; }}
    QPushButton[primary="true"]:hover {{ background: #E5282C; }}
    QPushButton[primary="true"]:pressed {{ background: {DARK_RED}; }}

    QTabWidget::pane {{ border: none; border-top: 1px solid {k['border']}; }}
    QTabBar::tab {{ background: transparent; padding: 8px 13px; border-bottom: 3px solid transparent;
                    font-weight: bold; color: {k['note']}; }}
    QTabBar::tab:selected {{ color: {k['text']}; border-bottom: 3px solid {RED}; }}
    QLineEdit {{ background: {k['base']};
        border: 1px solid {k['border']}; border-radius: 4px; padding: 4px 6px;
        selection-background-color: {TEAL}; selection-color: {WHITE}; }}
    QLineEdit:focus {{
        border: 2px solid {TEAL}; }}
    QListWidget, QTableWidget {{ background: {k['base']}; border: 1px solid {k['border']};
        border-radius: 4px; outline: none; }}
    QListWidget::item {{ padding: 5px 4px; }}
    QListWidget::item:selected, QTableWidget::item:selected {{ background: {k['pick']}; color: {k['text']}; }}
    QSpinBox, QDoubleSpinBox, QComboBox {{ min-height: 24px; }}
    QSpinBox QLineEdit, QDoubleSpinBox QLineEdit, QComboBox QLineEdit {{ border: none; padding: 0 2px; }}
    QCheckBox::indicator, QRadioButton::indicator {{ width: 15px; height: 15px; background: {k['base']};
        border: 1px solid {k['note']}; border-radius: 3px; }}
    QRadioButton::indicator {{ border-radius: 8px; }}
    QCheckBox::indicator:hover, QRadioButton::indicator:hover {{ border-color: {TEAL}; }}
    QCheckBox::indicator:checked {{ background: {k['choice']}; border-color: {k['choice']}; image: url("{tick}"); }}
    QRadioButton::indicator:checked {{ background: {k['base']}; border: 5px solid {k['choice']}; width: 7px; height: 7px; }}
    QScrollBar:vertical {{ background: transparent; width: 11px; margin: 0; border: none; }}
    QScrollBar::handle:vertical {{ background: {k['border']}; border-radius: 4px; min-height: 30px; margin: 2px; }}
    QScrollBar::handle:vertical:hover {{ background: {TEAL}; }}
    QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page {{
        background: transparent; border: none; height: 0; width: 0; }}
    QHeaderView::section {{ background: {GREEN}; color: {WHITE}; border: none; border-right: 1px solid {TEAL};
        padding: 6px; font-weight: bold; }}
    QSlider::groove:horizontal {{ height: 4px; background: {k['border']}; border-radius: 2px; }}
    QSlider::sub-page:horizontal {{ background: {k['choice']}; border-radius: 2px; }}
    QSlider::handle:horizontal {{ background: {k['choice']}; width: 14px; margin: -5px 0; border-radius: 7px; }}
    QProgressBar {{ background: {k['button']}; border: none; border-radius: 3px; max-height: 6px; }}
    QProgressBar::chunk {{ background: {TEAL}; border-radius: 3px; }}
    QToolTip {{ background: {k['base']}; color: {k['text']}; border: 1px solid {TEAL}; padding: 4px; }}
    QMenu {{ background: {k['base']}; border: 1px solid {k['border']}; }}
    QMenu::item {{ padding: 6px 22px; }}
    QMenu::item:selected {{ background: {k['pick']}; }}

    QLabel[role="heading"] {{ font-size: 14px; font-weight: bold; color: {k['heading']}; }}
    QLabel[role="field"] {{ font-weight: bold; color: {k['heading']}; }}
    QLabel[role="note"] {{ color: {k['note']}; }}
    QLabel[role="chip"] {{ background: {k['tool']}; color: {WHITE}; border-radius: 4px; padding: 5px 10px; font-weight: bold; }}
    QLabel[role="good"] {{ background: {k['pick']}; border-left: 4px solid {TEAL}; padding: 7px; }}
    QLabel[role="warning"] {{ background: {k['warn']}; color: {k['warn_text']}; border-left: 4px solid {RED}; padding: 7px; }}

    #ageclass {{ background: {k['panel']}; border: none; border-left: 4px solid {TEAL}; border-radius: 4px; }}
    #ageclass QLabel {{ background: transparent; }}
    #ageclass QPushButton {{ background: {k['base']}; padding: 6px 4px; font-weight: bold; }}
    #ageclass QPushButton:checked {{ background: {k['tool']}; border-color: {k['tool_edge']}; color: {WHITE}; }}
    #card {{ background: {k['button']}; border: 2px solid transparent; border-radius: 6px; }}
    #card[now="true"] {{ border-color: {RED}; }}
    QPushButton[score="1"], QPushButton[score="2"], QPushButton[score="3"] {{ background: {k['base']};
        padding: 5px 0; font-size: 14px; font-weight: bold; }}
    QPushButton[score="1"]:checked {{ background: {k['tool']}; border-color: {k['tool_edge']}; color: {WHITE}; }}
    QPushButton[score="2"]:checked {{ background: {DARK_RED}; border-color: {DARK_RED}; color: {WHITE}; }}
    QPushButton[score="3"]:checked {{ background: {RED}; border-color: {RED}; color: {WHITE}; }}
    """


def apply(app, mode):
    """mode: light, dark or system (match the computer)."""
    global _current
    if mode == "system":
        dark = QGuiApplication.styleHints().colorScheme() == Qt.ColorScheme.Dark
        mode = "dark" if dark else "light"
    _current = mode if mode in COLORS else "light"
    k = COLORS[_current]
    app.setStyle("Fusion")                       # the same look on Windows and Mac
    pal = QPalette()
    for role, color in ((QPalette.Window, k["window"]), (QPalette.Base, k["base"]),
                        (QPalette.AlternateBase, k["button"]), (QPalette.Text, k["text"]),
                        (QPalette.WindowText, k["text"]), (QPalette.Button, k["button"]),
                        (QPalette.ButtonText, k["text"]), (QPalette.Highlight, TEAL),
                        (QPalette.HighlightedText, WHITE), (QPalette.PlaceholderText, k["disabled"]),
                        (QPalette.ToolTipBase, k["base"]), (QPalette.ToolTipText, k["text"])):
        pal.setColor(role, QColor(color))
    for role in (QPalette.Text, QPalette.WindowText, QPalette.ButtonText):
        pal.setColor(QPalette.Disabled, role, QColor(k["disabled"]))
    app.setPalette(pal)
    app.setStyleSheet(_stylesheet(k))
