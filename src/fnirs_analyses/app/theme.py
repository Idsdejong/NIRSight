"""The look of the app: color, size and font tokens, the data colors, and the QSS built from them.

Pure: no Qt imports, so view models can pick colors here and be tested without Qt. Widgets never
hard-code a color, size or font; another ``Tokens`` instance is another theme. Fonts are set in
code (``QFont``), not in the stylesheet, so a widget can mix sizes without fighting the QSS.

``time_color`` gives each second a hue on a cycle, for marking moments rather than amounts; it is
muted (fixed OKLCH lightness and chroma) and never used for classes.
"""

from __future__ import annotations

import math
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
CONTEXT_SERIES = "#77766f"  # context, never a series identity

TIME_PERIOD_SECONDS = 120.0
TIME_LIGHTNESS = 0.72  # OKLCH
TIME_CHROMA = 0.09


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
    cell_height: int = 30  # the protocol editor's inputs
    control_radius: int = 6
    sidebar_width: int = 240
    plot_height: int = 200
    plot_zero: str = "#45443f"


TOKENS = Tokens()

# Colors painted by widgets rather than set in the stylesheet: the status icons, the strip ticks.
PAINTED_COLORS = frozenset({"good", "warning", "bad", "tick", "plot_zero"})


def time_color(seconds: float, period_seconds: float = TIME_PERIOD_SECONDS) -> str:
    """Return the hue of ``seconds`` on a cycle of ``period_seconds``, as hex: OKLCH at fixed
    lightness and chroma, so ``t`` and ``t + period`` give the same color."""
    hue = 2 * math.pi * ((seconds / period_seconds) % 1.0)
    a, b = TIME_CHROMA * math.cos(hue), TIME_CHROMA * math.sin(hue)
    return _hex(_oklab_to_linear_srgb(TIME_LIGHTNESS, a, b))


def mix(color_a: str, color_b: str, fraction: float) -> str:
    """Return the color ``fraction`` of the way from ``color_a`` to ``color_b`` in sRGB, as hex;
    ``fraction`` is clipped to 0–1."""
    f = min(max(fraction, 0.0), 1.0)
    a, b = _rgb(color_a), _rgb(color_b)
    return "#" + "".join(f"{round(x + (y - x) * f):02x}" for x, y in zip(a, b, strict=True))


def _rgb(color: str) -> tuple[int, int, int]:
    value = int(color.removeprefix("#"), 16)
    return (value >> 16) & 0xFF, (value >> 8) & 0xFF, value & 0xFF


def _oklab_to_linear_srgb(lightness: float, a: float, b: float) -> tuple[float, float, float]:
    """Björn Ottosson's OKLab to linear sRGB."""
    l_ = (lightness + 0.3963377774 * a + 0.2158037573 * b) ** 3
    m_ = (lightness - 0.1055613458 * a - 0.0638541728 * b) ** 3
    s_ = (lightness - 0.0894841775 * a - 1.2914855480 * b) ** 3
    return (
        4.0767416621 * l_ - 3.3077115913 * m_ + 0.2309699292 * s_,
        -1.2684380046 * l_ + 2.6097574011 * m_ - 0.3413193965 * s_,
        -0.0041960863 * l_ - 0.7034186147 * m_ + 1.7076147010 * s_,
    )


def _hex(linear: tuple[float, float, float]) -> str:
    """Return linear sRGB as hex, gamma-encoded and clipped to the gamut."""

    def encode(x: float) -> int:
        x = min(max(x, 0.0), 1.0)
        x = 12.92 * x if x <= 0.0031308 else 1.055 * x ** (1 / 2.4) - 0.055
        return round(x * 255)

    return "#" + "".join(f"{encode(x):02x}" for x in linear)


def stylesheet(tokens: Tokens = TOKENS) -> str:
    """Return the app's QSS: colors, borders, radii and paddings, by object name and property.

    Object names: ``header``, ``transport``, ``card``, ``chip``, ``tile``, ``sidebar``,
    ``segmented``, ``messageBar``, ``page``, ``iconButton``. Label property ``tone``:
    ``secondary`` or ``muted``; button properties ``compact`` and ``primary`` (light on dark, for
    the one main action of a page). Inputs and icon buttons with ``cell`` are the protocol editor's
    compact cells; an input with ``invalid`` has a ``bad`` border.
    """
    t = tokens
    control = t.control_height - 2  # inside the 1 px border
    compact = t.compact_height - 2
    cell = t.cell_height - 2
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
QPushButton[primary="true"] {{ background: {t.text}; color: {t.bg_page}; border: 0; }}
QPushButton[primary="true"]:hover {{ background: {t.text_secondary}; }}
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
QLineEdit[cell="true"], QComboBox[cell="true"], QToolButton#iconButton[cell="true"] {{
    min-height: {cell}px;
}}
QLineEdit[cell="true"] {{ padding: 0 8px; }}
QLineEdit[invalid="true"] {{ border-color: {t.bad}; }}
QLineEdit[readOnly="true"] {{ color: {t.text_secondary}; }}
QAbstractSpinBox QLineEdit {{ background: transparent; border: 0; min-height: 0; padding: 0 9px; }}
QAbstractSpinBox::up-button, QAbstractSpinBox::down-button {{
    subcontrol-origin: border;
    width: 0;
    border: 0;
}}
QRadioButton {{ spacing: 8px; min-height: {compact}px; }}
QRadioButton:disabled {{ color: {t.text_muted}; }}
QRadioButton::indicator {{
    width: 14px;
    height: 14px;
    border: 1px solid {t.text_muted};
    border-radius: 8px;
    background: {t.bg_input};
}}
QRadioButton::indicator:checked {{
    width: 8px;
    height: 8px;
    border: 4px solid {t.text_secondary};
    background: {t.bg_page};
}}
QRadioButton::indicator:disabled {{ border-color: {t.border}; }}
QCheckBox {{ spacing: 8px; min-height: {compact}px; }}
QCheckBox:disabled {{ color: {t.text_muted}; }}
QCheckBox::indicator {{
    width: 14px; height: 14px; border: 1px solid {t.text_muted};
    border-radius: 3px; background: {t.bg_input};
}}
QCheckBox::indicator:checked {{ background: {t.text_secondary}; border-color: {t.text_secondary}; }}
QListWidget {{ background: {t.bg_card}; border: 1px solid {t.border}; }}
QListWidget::item {{ height: 32px; padding: 0 4px; }}
QListWidget::item:selected {{ background: {t.bg_highlight}; }}
QPushButton[link="true"] {{ background: transparent; border: 0; padding: 0; text-align: left; }}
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
