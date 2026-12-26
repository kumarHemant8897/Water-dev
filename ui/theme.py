"""Shared pastel look."""
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPen

INK, SOFT, FAINT = "#5b4a6b", "#8d7c9e", "#b7a9c4"
PINK, PINK_DEEP, PINK_PALE = "#ff8fb4", "#ef6f9c", "#fff0f5"
LAVENDER, LAV_PALE, BLUE, BLUE_PALE = "#b9a6f2", "#f4f0ff", "#8fd0f7", "#eaf6ff"
LINE = "#f0e6f3"


def font(px, weight=QFont.Medium):
    f = QFont()
    f.setFamilies(["Segoe UI Variable Text", "Segoe UI", "Segoe UI Emoji"])
    f.setPixelSize(px)
    f.setWeight(weight)
    return f


def soft_card(p: QPainter, rect: QRectF, radius=20, fill=None, shadow=8):
    """Rounded white card with a hand-painted soft shadow (cheaper than a blur effect)."""
    p.setPen(Qt.NoPen)
    for i in range(shadow, 0, -1):
        p.setBrush(QColor(130, 96, 160, int(3 + 14 * (1 - i / shadow) ** 2)))
        p.drawRoundedRect(rect.adjusted(-i, -i + 3, i, i + 3), radius + i, radius + i)
    p.setBrush(fill or QColor("white"))
    p.setPen(QPen(QColor("#f6dbe8"), 1.2))
    p.drawRoundedRect(rect, radius, radius)


MENU = f"""
QMenu {{ background: white; border: 1px solid #f3d9e6; border-radius: 12px; padding: 6px; color: {INK};
        font: 13px "Segoe UI Variable Text","Segoe UI"; }}
QMenu::item {{ padding: 7px 26px 7px 14px; border-radius: 8px; }}
QMenu::item:selected {{ background: {PINK_PALE}; color: {PINK_DEEP}; }}
QMenu::item:disabled {{ color: {FAINT}; }}
QMenu::separator {{ height: 1px; background: {LINE}; margin: 5px 10px; }}
"""

BUTTONS = f"""
QPushButton {{ font: 600 13px "Segoe UI Variable Text","Segoe UI"; border-radius: 15px; padding: 8px 18px; border: 1px solid #eadff0;
              background: white; color: {INK}; }}
QPushButton:hover {{ background: {PINK_PALE}; border-color: #ffc6da; }}
QPushButton:pressed {{ background: #ffe0ec; }}
QPushButton:focus {{ border: 2px solid {LAVENDER}; }}
QPushButton[kind="primary"] {{ background: qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 #f2719f, stop:1 #a184ea);
              color: white; border: none; }}
QPushButton[kind="primary"]:hover {{ background: qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 #ea6293, stop:1 #9374e2); }}
QPushButton[kind="primary"]:focus {{ border: 2px solid #6f52c4; }}
QPushButton[kind="quiet"] {{ background: transparent; border: none; color: {SOFT}; padding: 8px 10px; }}
QPushButton[kind="quiet"]:hover {{ color: {PINK_DEEP}; }}
"""
