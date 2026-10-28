"""Table: a read-only QTableView over a ``TableView``, sized to its rows, with a muted footer.

A delegate paints each cell: the swatch, the muted prefix, then the text in bold or mono as the
cell says, aligned per cell, on the highlight color for highlighted rows.
"""

from __future__ import annotations

from PySide6.QtCore import QAbstractTableModel, QModelIndex, QPersistentModelIndex, QRect, QSize, Qt
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QResizeEvent
from PySide6.QtWidgets import (
    QAbstractItemView,
    QHeaderView,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QTableView,
    QVBoxLayout,
    QWidget,
)

from fnirs_analyses.app.theme import TOKENS
from fnirs_analyses.app.views.common import Align, TableCell, TableView
from fnirs_analyses.app.widgets.labels import MEDIUM, SEMIBOLD, font, label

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
        if index.data(HIGHLIGHT_ROLE):
            painter.fillRect(rect, QColor(TOKENS.bg_highlight))
        inner = rect.adjusted(CELL_PADDING_PX, 0, -CELL_PADDING_PX, 0)
        prefix_font = font(TOKENS.small_px)
        text_font = _cell_font(cell)
        prefix_width = QFontMetrics(prefix_font).horizontalAdvance(cell.muted_prefix)
        text_width = QFontMetrics(text_font).horizontalAdvance(cell.text)
        total = text_width + (prefix_width + PREFIX_GAP_PX if cell.muted_prefix else 0)
        total += SWATCH_PX + SWATCH_GAP_PX if cell.swatch else 0
        x = inner.left() if cell.align is Align.LEFT else inner.right() - total
        vertical = Qt.AlignmentFlag.AlignVCenter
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
        elided = QFontMetrics(text_font).elidedText(
            cell.text, Qt.TextElideMode.ElideRight, max(inner.right() - x, 0)
        )
        painter.drawText(QRect(x, rect.top(), inner.right() - x, rect.height()), vertical, elided)
        painter.restore()

    def sizeHint(self, option: QStyleOptionViewItem, index: _Index) -> QSize:
        cell: TableCell = index.data(CELL_ROLE)
        width = QFontMetrics(_cell_font(cell)).horizontalAdvance(cell.text)
        if cell.muted_prefix:
            width += QFontMetrics(font(TOKENS.small_px)).horizontalAdvance(cell.muted_prefix)
            width += PREFIX_GAP_PX
        if cell.swatch:
            width += SWATCH_PX + SWATCH_GAP_PX
        return QSize(width + 2 * CELL_PADDING_PX, ROW_HEIGHT_PX)


def _cell_font(cell: TableCell) -> QFont:
    return font(TOKENS.small_px, weight=SEMIBOLD if cell.bold else None, mono=cell.mono)


class Table(QWidget):
    """A ``TableView`` as a read-only table that shows every row, with its footer below."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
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
        self._model.set_view(view)
        header = self._table.horizontalHeader()
        self._content_widths = [
            max(self._table.sizeHintForColumn(column), header.sectionSizeHint(column))
            for column in range(len(view.columns))
        ]
        self._table.setMinimumWidth(sum(self._content_widths) + 2)
        self._table.setFixedHeight(header.sizeHint().height() + ROW_HEIGHT_PX * len(view.rows) + 2)
        self._fit_columns()
        self._footer.setText(view.footer)
        self._footer.setVisible(bool(view.footer))

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self._fit_columns()

    def _fit_columns(self) -> None:
        """Give each column its content width plus an equal share of the room left."""
        widths = self._content_widths
        if not widths:
            return
        extra = max(self._table.viewport().width() - sum(widths), 0) / len(widths)
        header = self._table.horizontalHeader()
        for column, width in enumerate(widths):
            header.resizeSection(column, int(width + extra))
