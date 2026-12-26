"""Multi-monitor geometry helpers. Everything is in Qt logical pixels, so DPI scaling is handled by Qt."""
from __future__ import annotations

from PySide6.QtCore import QPoint, QRect
from PySide6.QtGui import QGuiApplication


def work_areas() -> list[QRect]:
    return [s.availableGeometry() for s in QGuiApplication.screens()]


def screen_area(point: QPoint, areas=None) -> QRect:
    """Work area holding the point, or the nearest one."""
    areas = areas or work_areas()
    for a in areas:
        if a.contains(point):
            return a

    def dist(a: QRect):
        dx = max(a.left() - point.x(), 0, point.x() - a.right())
        dy = max(a.top() - point.y(), 0, point.y() - a.bottom())
        return dx * dx + dy * dy
    return min(areas, key=dist)


def clamp_feet(point: QPoint, size: int, areas=None) -> QPoint:
    """Keep a cat standing at `point` (bottom centre) fully inside a work area."""
    a = screen_area(point, areas)
    half = int(size * .42)
    return QPoint(max(a.left() + half, min(a.right() - half, point.x())),
                  max(a.top() + int(size * .9), min(a.bottom() + 1, point.y())))


def default_feet(size: int) -> QPoint:
    a = QGuiApplication.primaryScreen().availableGeometry()
    return QPoint(a.right() - int(size * .75), a.bottom() + 1)
