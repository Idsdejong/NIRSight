"""Table: a read-only QTableView over a ``TableView``, sized to its rows, with a muted footer.

A delegate paints each cell: the swatch, the muted prefix, then the text in bold or mono as the
cell says, aligned per cell, on the highlight color for highlighted rows.
"""

from __future__ import annotations

import math

from PySide6.QtCore import (
    QAbstractTableModel,
    QEvent,
    QModelIndex,
    QObject,
    QPersistentModelIndex,
    QRect,
    QRectF,
    QSize,
    Qt,
    Signal,
)
from PySide6.QtGui import QColor, QFont, QFontMetrics, QFontMetricsF, QPainter, QResizeEvent
from PySide6.QtWidgets import (
    QAbstractItemView,
    QHeaderView,
    QStyle,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QTableView,
    QVBoxLayout,
    QWidget,
)

from fnirs_analyses.app.theme import TOKENS
from fnirs_analyses.app.views.common import Align, TableCell, TableView
from fnirs_analyses.app.widgets.icons import paint_icon
from fnirs_analyses.app.widgets.labels import MEDIUM, SEMIBOLD, font, label
from fnirs_analyses.app.widgets.status import STATUS_ICONS

CELL_ROLE = Qt.ItemDataRole.UserRole
HIGHLIGHT_ROLE = Qt.ItemDataRole.UserRole + 1
ROW_HEIGHT_PX = 28
CELL_PADDING_PX = 8
PREFIX_GAP_PX = 4
SWATCH_PX = 10
SWATCH_GAP_PX = 6

_Index = QModelIndex | QPersistentModelIndex
_ROOT = QModelIndex()
_ALIGN = {Align.LEFT: Qt.AlignmentFlag.AlignLeft, Align.RIGHT: Qt.AlignmentFlag.AlignRight}


class ViewTableModel(QAbstractTableModel):
    """A read-only model over a ``TableView``; cells come out under ``CELL_ROLE``."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._view = TableView((), ())

    @property
    def view(self) -> TableView:
        """Return the view shown."""
        return self._view

    def set_view(self, view: TableView) -> None:
        """Show ``view``; tables are small, so the model resets."""
        if view == self._view:
            return
        self.beginResetModel()
        self._view = view
        self.endResetModel()

    def rowCount(self, parent: _Index = _ROOT) -> int:
        return 0 if parent.isValid() else len(self._view.rows)

    def columnCount(self, parent: _Index = _ROOT) -> int:
        return 0 if parent.isValid() else len(self._view.columns)

    def data(self, index: _Index, role: int = Qt.ItemDataRole.DisplayRole) -> object:
        if not index.isValid():
            return None
        row = self._view.rows[index.row()]
        cell = row.cells[index.column()]
        if role == Qt.ItemDataRole.DisplayRole:
            return f"{cell.muted_prefix} {cell.text}" if cell.muted_prefix else cell.text
        if role == CELL_ROLE:
            return cell
        if role == HIGHLIGHT_ROLE:
            return row.highlighted
        return None

    def headerData(
        self, section: int, orientation: Qt.Orientation, role: int = Qt.ItemDataRole.DisplayRole
    ) -> object:
        if orientation != Qt.Orientation.Horizontal or section >= len(self._view.columns):
            return None
        column = self._view.columns[section]
        if role == Qt.ItemDataRole.DisplayRole:
            return column.text
        if role == Qt.ItemDataRole.TextAlignmentRole:
            return _ALIGN[column.align] | Qt.AlignmentFlag.AlignVCenter
        return None


class CellDelegate(QStyledItemDelegate):
    """Paints a ``TableCell``: swatch, muted prefix, text, alignment, bold and mono, row
    highlight."""

    def paint(self, painter: QPainter, option: QStyleOptionViewItem, index: _Index) -> None:
        cell: TableCell = index.data(CELL_ROLE)
        rect: QRect = option.rect
        painter.save()
        if index.data(HIGHLIGHT_ROLE) or option.state & QStyle.StateFlag.State_Selected:
            painter.fillRect(rect, QColor(TOKENS.bg_highlight))
        inner = rect.adjusted(CELL_PADDING_PX, 0, -CELL_PADDING_PX, 0)
        prefix_font = font(TOKENS.small_px)
        text_font = _cell_font(cell)
        prefix_width = math.ceil(
            QFontMetricsF(prefix_font, painter.device()).horizontalAdvance(cell.muted_prefix)
        )
        text_width = math.ceil(
            QFontMetricsF(text_font, painter.device()).horizontalAdvance(cell.text)
        )
        total = text_width + (prefix_width + PREFIX_GAP_PX if cell.muted_prefix else 0)
        total += SWATCH_PX + SWATCH_GAP_PX if cell.swatch else 0
        total += 14 + SWATCH_GAP_PX if cell.status is not None else 0
        x = inner.left()
        if cell.align is Align.RIGHT and (cell.swatch or cell.muted_prefix or cell.status):
            x = max(inner.left(), inner.right() - total + 1)
        vertical = Qt.AlignmentFlag.AlignVCenter
        if cell.status is not None:
            icon, color = STATUS_ICONS[cell.status]
            paint_icon(painter, icon, color, QRectF(x, rect.center().y() - 7, 14, 14))
            x += 14 + SWATCH_GAP_PX
        if cell.swatch:
            top = rect.top() + (rect.height() - SWATCH_PX) // 2
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(cell.swatch))
            painter.drawRoundedRect(QRect(x, top, SWATCH_PX, SWATCH_PX), 2, 2)
            x += SWATCH_PX + SWATCH_GAP_PX
        if cell.muted_prefix:
            painter.setFont(prefix_font)
            painter.setPen(QColor(TOKENS.text_muted))
            painter.drawText(
                QRect(x, rect.top(), prefix_width, rect.height()), vertical, cell.muted_prefix
            )
            x += prefix_width + PREFIX_GAP_PX
        painter.setFont(text_font)
        painter.setPen(QColor(TOKENS.text))
        # Align inside the available cell, rather than eliding to a rounded glyph advance.
        # Fractional font metrics otherwise turn values such as 0.80 into 0… in wide columns.
        text_rect = QRect(x, rect.top(), max(inner.right() - x + 1, 0), rect.height())
        elided = QFontMetrics(text_font, painter.device()).elidedText(
            cell.text, Qt.TextElideMode.ElideRight, text_rect.width()
        )
        painter.drawText(text_rect, vertical | _ALIGN[cell.align], elided)
        painter.restore()

    def sizeHint(self, option: QStyleOptionViewItem, index: _Index) -> QSize:
        cell: TableCell = index.data(CELL_ROLE)
        width = math.ceil(QFontMetricsF(_cell_font(cell)).horizontalAdvance(cell.text))
        if cell.muted_prefix:
            width += math.ceil(
                QFontMetricsF(font(TOKENS.small_px)).horizontalAdvance(cell.muted_prefix)
            )
            width += PREFIX_GAP_PX
        if cell.swatch:
            width += SWATCH_PX + SWATCH_GAP_PX
        if cell.status is not None:
            width += 14 + SWATCH_GAP_PX
        return QSize(width + 2 * CELL_PADDING_PX, ROW_HEIGHT_PX)


def _cell_font(cell: TableCell) -> QFont:
    return font(TOKENS.small_px, weight=SEMIBOLD if cell.bold else None, mono=cell.mono)


class Table(QWidget):
    """A ``TableView`` as a read-only table that shows every row, or ``max_rows`` of them with a
    scroll bar, with its footer below."""

    row_activated = Signal(int)

    def __init__(
        self,
        parent: QWidget | None = None,
        *,
        selectable: bool = False,
        max_rows: int | None = None,
    ) -> None:
        super().__init__(parent)
        self._max_rows = max_rows
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        self._model = ViewTableModel(self)
        self._table = QTableView()
        self._table.setModel(self._model)
        self._table.setItemDelegate(CellDelegate(self._table))
        self._table.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self._table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self._table.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        if selectable:
            self._table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
            self._table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
            self._table.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
            self._table.setCursor(Qt.CursorShape.PointingHandCursor)
            self._table.clicked.connect(lambda index: self.row_activated.emit(index.row()))
            self._table.installEventFilter(self)
            self.setFocusProxy(self._table)
        self._table.setShowGrid(False)
        self._table.setWordWrap(False)
        self._table.verticalHeader().hide()
        self._table.verticalHeader().setDefaultSectionSize(ROW_HEIGHT_PX)
        self._table.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._table.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        header = self._table.horizontalHeader()
        header.setFont(font(TOKENS.small_px, weight=MEDIUM))
        header.setSectionResizeMode(QHeaderView.ResizeMode.Fixed)
        header.setStretchLastSection(True)
        header.setHighlightSections(False)
        self._footer = label(tone="muted", px=TOKENS.small_px)
        self._footer.hide()
        self._content_widths: list[int] = []
        layout.addWidget(self._table)
        layout.addWidget(self._footer)

    @property
    def view(self) -> TableView:
        """Return the view shown."""
        return self._model.view

    @property
    def table(self) -> QTableView:
        """Return the QTableView, for tests."""
        return self._table

    def update_view(self, view: TableView) -> None:
        """Show ``view``."""
        if view == self._model.view:
            return
        current = self._table.currentIndex().row()
        self._model.set_view(view)
        if 0 <= current < len(view.rows):
            self._table.setCurrentIndex(self._model.index(current, 0))
        header = self._table.horizontalHeader()
        lines = max((cell.text.count("\n") + 1 for cell in view.columns), default=1)
        header.setFixedHeight(lines * header.fontMetrics().height() + 10)
        self._content_widths = [
            max(self._table.sizeHintForColumn(column), header.sectionSizeHint(column))
            for column in range(len(view.columns))
        ]
        self._table.setMinimumWidth(sum(self._content_widths) + 2)
        shown = len(view.rows) if self._max_rows is None else min(len(view.rows), self._max_rows)
        self._table.setVerticalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAsNeeded
            if shown < len(view.rows)
            else Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )
        self._table.setFixedHeight(header.height() + ROW_HEIGHT_PX * shown + 2)
        self._fit_columns()
        self._footer.setText(view.footer)
        self._footer.setVisible(bool(view.footer))

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self._fit_columns()

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if watched is self._table and event.type() == QEvent.Type.KeyPress:
            if event.key() in (Qt.Key.Key_Enter, Qt.Key.Key_Return):
                row = self._table.currentIndex().row()
                if row >= 0:
                    self.row_activated.emit(row)
                    return True
        return super().eventFilter(watched, event)

    def _fit_columns(self) -> None:
        """Give each column its content width plus an equal share of the room left."""
        widths = self._content_widths
        if not widths:
            return
        extra = max(self._table.viewport().width() - sum(widths), 0) / len(widths)
        header = self._table.horizontalHeader()
        for column, width in enumerate(widths):
            header.resizeSection(column, int(width + extra))
