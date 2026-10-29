"""A floating signal hover table; its formatted values come from the pure hover view."""

from __future__ import annotations

from html import escape

from PySide6.QtCore import QPoint, Qt
from PySide6.QtWidgets import QFrame, QVBoxLayout, QWidget

from fnirs_analyses.app.theme import TOKENS
from fnirs_analyses.app.views.signals.hover import HoverView
from fnirs_analyses.app.widgets.labels import label


class HoverBox(QFrame):
    """Render a tooltip table and place it beside the cursor, within the current screen."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent, Qt.WindowType.ToolTip)
        self.setObjectName("hoverBox")
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 10, 12, 10)
        self._text = label(rich=True)
        layout.addWidget(self._text)
        self._view: HoverView | None = None

    def update_view(self, view: HoverView | None, cursor: QPoint) -> None:
        """Show a hover beside ``cursor`` in global pixels, or hide it for None."""
        if view is None:
            self.hide()
            self._view = None
            return
        if view != self._view:
            self._view = view
            head = "".join(f'<th align="right">{escape(column)}</th>' for column in view.columns)
            rows = []
            for row in view.rows:
                values = "".join(f'<td align="right">{escape(value)}</td>' for value in row.values)
                rows.append(
                    f'<tr><td><span style="color:{row.color}">━</span> '
                    f"{escape(row.pair)}</td>{values}</tr>"
                )
            self._text.setText(
                f'<b>{escape(view.title)}</b><br><span style="color:{TOKENS.text_muted}">'
                f'{escape(view.unit)}</span><table cellspacing="7"><tr><th></th>{head}'
                f"</tr>{''.join(rows)}</table>"
            )
            self.adjustSize()
        bounds = self.screen().availableGeometry()
        x, y = cursor.x() + 18, cursor.y() + 18
        if x + self.width() > bounds.right():
            x = cursor.x() - self.width() - 18
        if y + self.height() > bounds.bottom():
            y = cursor.y() - self.height() - 18
        self.move(max(bounds.left(), x), max(bounds.top(), y))
        self.show()
