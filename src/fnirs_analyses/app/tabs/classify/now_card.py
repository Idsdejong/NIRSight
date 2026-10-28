"""The Now card: the predicted class with its swatch, probability and hold, the expected class,
and the warm-up or blocked states."""

from __future__ import annotations

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPaintEvent
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QLabel, QWidget

from fnirs_analyses.app.theme import TOKENS
from fnirs_analyses.app.views.classify.now import ExpectedLine, NowKind, NowView
from fnirs_analyses.app.widgets.card import Card
from fnirs_analyses.app.widgets.labels import SEMIBOLD, font, label, rich_text, set_tone
from fnirs_analyses.app.widgets.progress import ThinProgress
from fnirs_analyses.app.widgets.status import StatusIcon

PROBABILITY_PX = 18
STATE_HEADLINE_PX = 26
MAX_DEFINITIONS = 3


class Swatch(QWidget):
    """A small rounded square in a class color."""

    def __init__(self, size_px: int = 14, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedSize(size_px, size_px)
        self._color = ""

    def set_color(self, color: str) -> None:
        """Paint in ``color``; ``""`` paints nothing."""
        if color != self._color:
            self._color = color
            self.update()

    def paintEvent(self, event: QPaintEvent) -> None:
        if not self._color:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(self._color))
        painter.drawRoundedRect(QRectF(self.rect()), 3, 3)
        painter.end()


class NowCard(Card):
    """The Now card, rendering a ``NowView``."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__("Now", context_mono=True, parent=parent)
        self._view: NowView | None = None
        self.body.addLayout(self._build_headline())
        self._subline = label(wrap=True)
        self._progress = ThinProgress()
        self.body.addWidget(self._subline)
        self.body.addWidget(self._progress)
        self._grid = QGridLayout()
        self._grid.setHorizontalSpacing(14)
        self._grid.setVerticalSpacing(8)
        self._grid.setColumnStretch(1, 1)
        self._build_expected()
        self._rows = [self._add_row(row) for row in range(1, MAX_DEFINITIONS + 1)]
        self.body.addLayout(self._grid)
        self._note = label(tone="muted", px=TOKENS.small_px, wrap=True)
        self.body.addWidget(self._note)
        self.body.addStretch(1)

    @property
    def view(self) -> NowView | None:
        """Return the view shown."""
        return self._view

    def update_view(self, view: NowView) -> None:
        """Show ``view``."""
        if view == self._view:
            return
        self._view = view
        self.set_context(view.time)
        predicting = view.kind is NowKind.PREDICTING
        self._swatch.set_color(view.color)
        self._swatch.setVisible(predicting)
        self._headline.setText(view.headline)
        if predicting:
            self._headline.setFont(font(TOKENS.class_px, weight=SEMIBOLD))
            set_tone(self._headline, "")
        else:
            self._headline.setFont(font(STATE_HEADLINE_PX, weight=SEMIBOLD))
            set_tone(self._headline, "secondary")
        self._probability.setText(view.probability)
        self._since.setText(view.since)
        self._probability.setVisible(predicting)
        self._since.setVisible(predicting)
        self._subline.setText(view.subline)
        self._subline.setVisible(bool(view.subline))
        self._progress.setVisible(view.progress is not None)
        self._progress.set_fraction(view.progress or 0.0)
        self._show_expected(view.expected)
        for index, (term, text) in enumerate(self._rows):
            shown = index < len(view.definitions)
            term.setVisible(shown)
            text.setVisible(shown)
            if shown:
                definition = view.definitions[index]
                term.setText(definition.term)
                text.setText(rich_text(definition.text, muted_note=definition.note))
        self._note.setText(view.note)
        self._note.setVisible(bool(view.note))

    def _build_headline(self) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setSpacing(16)
        named = QHBoxLayout()
        named.setSpacing(10)
        self._swatch = Swatch()
        self._headline = label(px=TOKENS.class_px, weight=SEMIBOLD)
        named.addWidget(self._swatch)
        named.addWidget(self._headline)
        row.addLayout(named)
        self._probability = label(px=PROBABILITY_PX, mono=True)
        self._since = label(tone="secondary")
        row.addWidget(self._probability, 0, Qt.AlignmentFlag.AlignBaseline)
        row.addWidget(self._since, 0, Qt.AlignmentFlag.AlignBaseline)
        row.addStretch(1)
        return row

    def _build_expected(self) -> None:
        self._expected_term = label(tone="muted", px=TOKENS.small_px)
        self._expected = QWidget()
        row = QHBoxLayout(self._expected)
        self._expected_row = row
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(8)
        self._expected_class = label(px=TOKENS.small_px)
        self._expected_detail = label(tone="muted", px=TOKENS.small_px)
        self._expected_icon = StatusIcon(14)
        self._expected_verdict = label(px=TOKENS.small_px)
        row.addWidget(self._expected_class)
        row.addWidget(self._expected_detail)
        row.addWidget(self._expected_icon)
        row.addWidget(self._expected_verdict)
        row.addStretch(1)
        self._grid.addWidget(self._expected_term, 0, 0, Qt.AlignmentFlag.AlignTop)
        self._grid.addWidget(self._expected, 0, 1)

    def _add_row(self, row: int) -> tuple[QLabel, QLabel]:
        term = label(tone="muted", px=TOKENS.small_px)
        text = label(px=TOKENS.small_px, wrap=True, rich=True)
        self._grid.addWidget(term, row, 0, Qt.AlignmentFlag.AlignTop)
        self._grid.addWidget(text, row, 1)
        return term, text

    def _show_expected(self, expected: ExpectedLine | None) -> None:
        self._expected_term.setVisible(expected is not None)
        self._expected.setVisible(expected is not None)
        if expected is None:
            return
        self._expected_term.setText(expected.term)
        self._expected_class.setText(expected.class_name)
        self._expected_detail.setText(expected.detail)
        # A scored line is short and keeps its verdict next to it; a "scoring off" reason wraps.
        wraps = expected.status is None
        self._expected_detail.setWordWrap(wraps)
        self._expected_row.setStretchFactor(self._expected_detail, int(wraps))
        self._expected_row.setStretch(self._expected_row.count() - 1, int(not wraps))
        self._expected_icon.set_status(expected.status)
        self._expected_icon.setVisible(expected.status is not None)
        self._expected_verdict.setText(expected.verdict)
