"""The look of the app: color, size and font tokens, the data colors, and the QSS built from them.

Pure: no Qt imports, so view models can pick colors here and be tested without Qt. Widgets never
hard-code a color, size or font; another ``Tokens`` instance is another theme. Fonts are set in
code (``QFont``), not in the stylesheet, so a widget can mix sizes without fighting the QSS.
"""

from __future__ import annotations

from dataclasses import dataclass

# Series identity, in fixed slot order (ui.md "Data colors"); never cycled, never status.
DATA_COLORS = (
    "#3987e5",
    "#d95926",
    "#199e70",
    "#c98500",
    "#d55181",
    "#008300",
    "#9085e9",
    "#e66767",
)
NEUTRAL_CLASS = "#6b6a64"  # a class whose labels are all rest


@dataclass(frozen=True, slots=True)
class Tokens:
    """ui.md "Tokens": colors as hex, sizes in px and font families, fallbacks last."""

    bg_page: str = "#121211"
    bg_card: str = "#1a1a19"
    bg_sidebar: str = "#161615"
    bg_input: str = "#222220"
    bg_selected: str = "#3a3a37"
    bg_track: str = "#232321"
    bg_highlight: str = "#262624"
    border: str = "#2e2e2b"
    text: str = "#f0efec"
    text_secondary: str = "#c3c2b7"
    text_muted: str = "#9a998f"
    tick: str = "#6b6a64"  # trigger ticks on the class strip
    good: str = "#0ca30c"
    warning: str = "#fab219"
    bad: str = "#d03b3b"

    text_fonts: tuple[str, ...] = ("Inter", "Segoe UI")
    mono_fonts: tuple[str, ...] = ("JetBrains Mono", "Consolas")
    body_px: int = 13
    small_px: int = 12
    section_px: int = 11
    app_title_px: int = 15
    page_title_px: int = 16
    card_title_px: int = 13
    tile_px: int = 24
    class_px: int = 30

    page_padding: int = 16
    card_padding: int = 14
    card_radius: int = 8
    card_gap: int = 16
    section_gap: int = 20
    control_height: int = 36
    compact_height: int = 32
    control_radius: int = 6
    sidebar_width: int = 240


TOKENS = Tokens()

# Colors painted by widgets rather than set in the stylesheet: the status icons, the strip ticks.
PAINTED_COLORS = frozenset({"good", "warning", "bad", "tick"})


def stylesheet(tokens: Tokens = TOKENS) -> str:
    """Return the app's QSS: colors, borders, radii and paddings, by object name and property.

    Object names: ``header``, ``transport``, ``card``, ``chip``, ``tile``, ``sidebar``,
    ``segmented``, ``messageBar``, ``page``, ``iconButton``. Label property ``tone``:
    ``secondary`` or ``muted``; button property ``compact``.
    """
    t = tokens
    control = t.control_height - 2  # inside the 1 px border
    compact = t.compact_height - 2
    return f"""
QMainWindow, QWidget#page, QScrollArea, QScrollArea > QWidget > QWidget#page {{
    background: {t.bg_page};
}}
QWidget {{ color: {t.text}; }}
QLabel {{ background: transparent; }}
QLabel[tone="secondary"] {{ color: {t.text_secondary}; }}
QLabel[tone="muted"] {{ color: {t.text_muted}; }}
QFrame#header {{ background: {t.bg_card}; border-bottom: 1px solid {t.border}; }}
QFrame#transport {{ background: {t.bg_page}; border-bottom: 1px solid {t.border}; }}
QFrame#sidebar {{ background: {t.bg_sidebar}; border-right: 1px solid {t.border}; }}
QFrame#card {{
    background: {t.bg_card};
    border: 1px solid {t.border};
    border-radius: {t.card_radius}px;
}}
QFrame#chip {{
    background: {t.bg_input};
    border: 1px solid {t.border};
    border-radius: {t.control_radius}px;
}}
QFrame#tile {{ background: {t.bg_input}; border-radius: {t.control_radius}px; }}
QFrame#messageBar {{ background: {t.bg_card}; border-top: 1px solid {t.border}; }}
QPushButton, QToolButton {{
    background: {t.bg_input};
    color: {t.text};
    border: 1px solid {t.border};
    border-radius: {t.control_radius}px;
    min-height: {control}px;
    padding: 0 12px;
}}
QPushButton[compact="true"] {{ min-height: {compact}px; }}
QToolButton#iconButton {{ padding: 0; }}
QPushButton:hover, QToolButton:hover {{ background: {t.bg_highlight}; }}
QPushButton:disabled, QToolButton:disabled {{ color: {t.text_muted}; }}
QFrame#segmented {{ border: 1px solid {t.border}; border-radius: {t.control_radius}px; }}
QFrame#segmented QToolButton {{
    background: {t.bg_card};
    color: {t.text_secondary};
    border: 0;
    border-radius: 0;
    min-width: 44px;
    padding: 0 10px;
}}
QFrame#segmented QToolButton:checked {{ background: {t.bg_selected}; color: {t.text}; }}
QComboBox, QLineEdit, QSpinBox, QDoubleSpinBox {{
    background: {t.bg_input};
    color: {t.text};
    border: 1px solid {t.border};
    border-radius: {t.control_radius}px;
    min-height: {control}px;
    padding: 0 10px;
}}
QComboBox {{ padding-right: 28px; }}
QComboBox::drop-down {{ border: 0; width: 28px; }}
QComboBox QAbstractItemView {{
    background: {t.bg_card};
    color: {t.text};
    border: 1px solid {t.border};
    selection-background-color: {t.bg_selected};
}}
QTabWidget::pane {{ border: 0; border-top: 1px solid {t.border}; }}
QTabWidget::tab-bar {{ left: 12px; }}
QTabBar {{ background: {t.bg_page}; }}
QTabBar::tab {{
    background: transparent;
    color: {t.text_secondary};
    padding: 12px 14px;
    border: 0;
    border-bottom: 2px solid transparent;
}}
QTabBar::tab:selected {{ color: {t.text}; border-bottom: 2px solid {t.text}; }}
QTableView {{ background: {t.bg_card}; border: 0; gridline-color: {t.bg_card}; }}
QHeaderView::section {{
    background: {t.bg_card};
    color: {t.text_muted};
    border: 0;
    border-bottom: 1px solid {t.border};
    padding: 5px 8px;
}}
QScrollBar:vertical, QScrollBar:horizontal {{ background: {t.bg_track}; border: 0; }}
QScrollBar:vertical {{ width: 10px; }}
QScrollBar:horizontal {{ height: 10px; }}
QScrollBar::handle {{ background: {t.bg_selected}; border-radius: 4px; min-height: 24px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QToolTip {{ background: {t.bg_input}; color: {t.text}; border: 1px solid {t.border}; }}
"""
