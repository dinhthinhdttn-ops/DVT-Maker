"""Small reusable widgets: (i) help button, flow layout, cards, chips, responsive rows."""
from __future__ import annotations

from PySide6.QtCore import QPoint, QRect, QSize, Qt, Signal
from PySide6.QtWidgets import (QBoxLayout, QButtonGroup, QFrame, QHBoxLayout, QLabel, QLayout, QPushButton,
                               QScrollArea, QSizePolicy, QToolButton, QToolTip, QVBoxLayout, QWidget)


class InfoButton(QToolButton):
    """ⓘ: hover shows the help text, a click keeps it on screen."""

    def __init__(self, text: str, parent=None):
        super().__init__(parent)
        self.setObjectName("Info")
        self.setText("ⓘ")
        self.setToolTip(text)
        self.setCursor(Qt.PointingHandCursor)
        self.clicked.connect(lambda: QToolTip.showText(self.mapToGlobal(QPoint(0, self.height())), text, self))


class FlowLayout(QLayout):
    """Puts widgets in rows and wraps them to the next row when the window is narrow."""

    def __init__(self, parent=None, spacing: int = 8):
        super().__init__(parent)
        self._items = []
        self._sp = spacing
        self.setContentsMargins(0, 0, 0, 0)

    def addItem(self, item):
        self._items.append(item)

    def count(self):
        return len(self._items)

    def itemAt(self, i):
        return self._items[i] if 0 <= i < len(self._items) else None

    def takeAt(self, i):
        return self._items.pop(i) if 0 <= i < len(self._items) else None

    def expandingDirections(self):
        return Qt.Orientations(0)

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, w):
        return self._do(QRect(0, 0, w, 0), True)

    def setGeometry(self, rect):
        super().setGeometry(rect)
        self._do(rect, False)

    def sizeHint(self):
        return self.minimumSize()

    def minimumSize(self):
        s = QSize()
        for it in self._items:
            s = s.expandedTo(it.minimumSize())
        m = self.contentsMargins()
        return s + QSize(m.left() + m.right(), m.top() + m.bottom())

    def _do(self, rect, test):
        """Lay items in rows, wrapping when a row is full; items in a row are centred vertically."""
        x, y, line_h = rect.x(), rect.y(), 0
        line: list = []

        def flush(items, top, h):
            if not test:
                for it, px, hint in items:
                    it.setGeometry(QRect(QPoint(px, top + (h - hint.height()) // 2), hint))

        for it in self._items:
            if it.widget() and it.widget().isHidden():
                continue
            hint = it.sizeHint()
            if x > rect.x() and x + hint.width() > rect.right() + 1:
                flush(line, y, line_h)
                line = []
                x = rect.x()
                y += line_h + self._sp
                line_h = 0
            line.append((it, x, hint))
            x += hint.width() + self._sp
            line_h = max(line_h, hint.height())
        flush(line, y, line_h)
        return y + line_h - rect.y()


class Card(QFrame):
    def __init__(self, title: str = "", info: str = "", parent=None):
        super().__init__(parent)
        self.setObjectName("Card")
        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(18, 14, 18, 16)
        self.lay.setSpacing(10)
        if title:
            row = QHBoxLayout()
            lb = QLabel(title)
            lb.setObjectName("H2")
            row.addWidget(lb)
            if info:
                row.addWidget(InfoButton(info))
            row.addStretch(1)
            self.head = row
            self.lay.addLayout(row)


class ChipGroup(QWidget):
    """Toggle buttons in a wrapping row. exclusive=True behaves like radio buttons."""
    changed = Signal()

    def __init__(self, options: list[tuple[str, str]], exclusive: bool = True, parent=None):
        super().__init__(parent)
        self.flow = FlowLayout(self, 6)
        self.group = QButtonGroup(self)
        self.group.setExclusive(exclusive)
        self.buttons: dict[str, QPushButton] = {}
        for key, label in options:
            b = QPushButton(label)
            b.setObjectName("Chip")
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            self.group.addButton(b)
            self.flow.addWidget(b)
            self.buttons[key] = b
            b.toggled.connect(lambda _=False: self.changed.emit())

    def value(self):
        sel = [k for k, b in self.buttons.items() if b.isChecked()]
        if self.group.exclusive():
            return sel[0] if sel else None
        return sel

    def set_value(self, v):
        vals = v if isinstance(v, (list, tuple)) else [v]
        for k, b in self.buttons.items():
            b.setChecked(k in vals)


class ResponsiveRow(QWidget):
    """Side by side when wide, stacked when narrow."""

    def __init__(self, breakpoint: int = 820, parent=None):
        super().__init__(parent)
        self.bp = breakpoint
        self.box = QBoxLayout(QBoxLayout.LeftToRight, self)
        self.box.setContentsMargins(0, 0, 0, 0)
        self.box.setSpacing(14)

    def add(self, w: QWidget, stretch: int = 1):
        self.box.addWidget(w, stretch)

    def resizeEvent(self, e):
        d = QBoxLayout.LeftToRight if e.size().width() >= self.bp else QBoxLayout.TopToBottom
        if self.box.direction() != d:
            self.box.setDirection(d)
        super().resizeEvent(e)


def field(label: str, w: QWidget, info: str = "") -> QWidget:
    """A label above a control (works at every width)."""
    box = QWidget()
    v = QVBoxLayout(box)
    v.setContentsMargins(0, 0, 0, 0)
    v.setSpacing(4)
    row = QHBoxLayout()
    row.setSpacing(2)
    lb = QLabel(label)
    lb.setObjectName("Muted")
    row.addWidget(lb)
    if info:
        row.addWidget(InfoButton(info))
    row.addStretch(1)
    v.addLayout(row)
    v.addWidget(w)
    box.setMinimumWidth(int(130 * em_scale(box)))
    box.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
    return box


class CenteredScroll(QScrollArea):
    """Scrolls vertically; on very wide windows keeps the content at a readable width, centred."""
    MAX_EM = 78          # about 1250 px at 100% scaling

    def __init__(self, inner: QWidget):
        super().__init__()
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.wrap = QWidget()
        self.h = QHBoxLayout(self.wrap)
        self.h.setContentsMargins(0, 0, 0, 0)
        self.h.addWidget(inner)
        self.setWidget(self.wrap)

    def resizeEvent(self, e):
        maxw = int(self.fontMetrics().height() * self.MAX_EM)
        side = max(0, (e.size().width() - maxw) // 2)
        self.h.setContentsMargins(side, 0, side, 0)
        super().resizeEvent(e)


def em_scale(w: QWidget) -> float:
    """1.0 at the default type size; grows with the font so px sizes follow it."""
    return max(0.8, w.fontMetrics().height() / 17.0)


def scroll_page(inner: QWidget) -> QScrollArea:
    return CenteredScroll(inner)


class FieldGrid(QWidget):
    """Equal-width fields that reflow into as many columns as fit (1 to `cols`)."""

    def __init__(self, cols: int = 4, min_w: int = 190, parent=None):
        super().__init__(parent)
        from PySide6.QtWidgets import QGridLayout
        self.grid = QGridLayout(self)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setHorizontalSpacing(14)
        self.grid.setVerticalSpacing(10)
        self.max_cols = cols
        self.min_w = min_w
        self.items: list[QWidget] = []
        self._cols = 0

    def add(self, w: QWidget):
        self.items.append(w)
        self._relayout(max(1, self.width()))

    def _relayout(self, width: int):
        cols = max(1, min(self.max_cols, int(width // (self.min_w * em_scale(self)))))
        if cols == self._cols and all(self.grid.indexOf(w) >= 0 for w in self.items):
            return
        self._cols = cols
        for w in self.items:
            self.grid.removeWidget(w)
        for i, w in enumerate(self.items):
            self.grid.addWidget(w, i // cols, i % cols)
        for c in range(self.max_cols):
            self.grid.setColumnStretch(c, 1 if c < cols else 0)

    def resizeEvent(self, e):
        self._relayout(e.size().width())
        super().resizeEvent(e)
