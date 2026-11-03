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

# Class identities keep their established slots; never used for status.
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
# Categorical channel hues alternate complementary pairs at OKLCH lightness 0.76,
# chroma up to 0.13 (reduced only to stay inside sRGB); no magnitude is implied.
CHANNEL_COLORS = (
    "#7ab4fe",  # blue, 255 degrees
    "#e1a447",  # amber, 75 degrees
    "#4fcb9c",  # sea green, 165 degrees
    "#eb8ec4",  # rose, 345 degrees
    "#be9df7",  # violet, 300 degrees
    "#a7bd58",  # yellow green, 120 degrees
    "#0ec7de",  # cyan, 210 degrees
    "#f8907f",  # coral, 30 degrees
)
NEUTRAL_CLASS = "#6b6a64"  # a class whose labels are all rest
CONTEXT_SERIES = "#8d8996"  # cool neutral context, never a series identity

TIME_PERIOD_SECONDS = 120.0
TIME_LIGHTNESS = 0.72  # OKLCH
TIME_CHROMA = 0.09

type GradientStops = tuple[tuple[float, str], ...]


@dataclass(frozen=True, slots=True)
class Tokens:
    """docs/program/ui.md "Tokens": colors as hex, sizes in px and font families, fallbacks last."""

    bg_page: str = "#1c1b22"
    bg_card: str = "#23222b"
    bg_sidebar: str = "#201e27"
    bg_input: str = "#2b2a33"
    bg_selected: str = "#403b4b"
    bg_track: str = "#2e2b37"
    bg_highlight: str = "#302e3b"
    bg_popup: str = "#2b2a33"
    border: str = "#41404b"
    divider: str = "#32313b"
    focus: str = "#bba6e4"
    text: str = "#fbfbfe"
    text_secondary: str = "#c6c3ce"
    text_muted: str = "#aaa6b5"
    tick: str = "#938d9f"  # marker ticks on the class strip
    good: str = "#0ca30c"
    warning: str = "#fab219"
    bad: str = "#d03b3b"

    header_gradient: GradientStops = ((0.0, "#352d40"), (0.48, "#2b2934"), (1.0, "#29282f"))
    active_gradient: GradientStops = ((0.0, "#302a3c"), (0.58, "#25232d"), (1.0, "#25242a"))
    outline_gradient: GradientStops = ((0.0, "#ad90ee"), (0.56, "#c59ac8"), (1.0, "#e8aa85"))
    progress_gradient: GradientStops = ((0.0, "#8f80a9"), (1.0, "#c2bacf"))
    pair_gradient: GradientStops = ((0.0, "#12ad90ee"), (0.85, "#00ad90ee"), (1.0, "#00ad90ee"))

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
    cell_height: int = 30  # the marker editor's inputs
    control_radius: int = 6
    tab_radius: int = 18
    tab_gap: int = 6
    tab_vertical_margin: int = 4
    sidebar_width: int = 240
    plot_height: int = 200
    signal_line_px: float = 2.5
    context_line_px: float = 1.25
    plot_zero: str = "#5c5869"
    plot_band: str = "#2e2b37"
    plot_grid: str = "#34323e"
    fill_alpha: float = 0.22  # a spread band's opacity over its curve's colour
    # Haemoglobin series: warm, cool and violet from the channel hues (Response).
    hbo: str = "#f8907f"
    hbr: str = "#7ab4fe"
    hbt: str = "#be9df7"
    # The map's two-sided statistic scale (Response): warm for positive, cool for negative, each
    # from its low color at the minimum to its high one at the maximum; neutral below it.
    map_neutral: str = "#4a4754"
    map_positive_low: str = "#c4553f"
    map_positive_high: str = "#f6d55c"
    map_negative_low: str = "#3f6fd1"
    map_negative_high: str = "#5fd3e6"


TOKENS = Tokens()

# Colors painted by widgets rather than set in the stylesheet: the status icons, the strip ticks.
PAINTED_COLORS = frozenset(
    {
        "good",
        "warning",
        "bad",
        "tick",
        "plot_zero",
        "plot_band",
        "plot_grid",
        "hbo",
        "hbr",
        "hbt",
        "map_neutral",
        "map_positive_low",
        "map_positive_high",
        "map_negative_low",
        "map_negative_high",
    }
)


def qss_gradient(stops: GradientStops) -> str:
    """Return a horizontal Qt stylesheet gradient from immutable normalized stops."""
    colors = ", ".join(f"stop:{position:g} {color}" for position, color in stops)
    return f"qlineargradient(x1:0, y1:0, x2:1, y2:0, {colors})"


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
    ``segmented``, ``messageBar``, ``page``, ``iconButton``, ``hoverBox``. Label property ``tone``:
    ``secondary`` or ``muted``; button properties ``compact``, ``primary`` and ``emphasis``
    (outlined main actions). Inputs and icon buttons with ``cell`` are the marker editor's
    compact cells; an input with ``invalid`` keeps its ``bad`` border even when focused.
    """
    t = tokens
    control = t.control_height - 2  # inside the 1 px border
    compact = t.compact_height - 2
    cell = t.cell_height - 2
    active = qss_gradient(t.active_gradient)
    hover = qss_gradient(
        tuple((stop, mix(color, t.text, 0.04)) for stop, color in t.active_gradient)
    )
    return f"""
QMainWindow, QWidget#page, QScrollArea, QScrollArea > QWidget > QWidget#page {{
    background: {t.bg_page};
}}
QWidget {{ color: {t.text}; }}
QLabel {{ background: transparent; }}
QLabel[tone="secondary"] {{ color: {t.text_secondary}; }}
QLabel[tone="muted"] {{ color: {t.text_muted}; }}
QFrame#header {{
    background: {qss_gradient(t.header_gradient)}; border-bottom: 1px solid {t.border};
}}
QFrame#transport {{ background: {t.bg_page}; border-bottom: 1px solid {t.divider}; }}
QFrame#sidebar {{ background: {t.bg_sidebar}; border-right: 1px solid {t.border}; }}
QFrame#card, QFrame#hoverBox {{
    background: {t.bg_card};
    border: 1px solid {t.border};
    border-radius: {t.card_radius}px;
}}
QFrame#hoverBox {{ background: {t.bg_popup}; }}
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
QPushButton:hover:enabled, QToolButton:hover:enabled {{ background: {t.bg_highlight}; }}
QPushButton:pressed:enabled, QToolButton:pressed:enabled {{ background: {t.bg_selected}; }}
QPushButton[primary="true"]:enabled, QToolButton[emphasis="true"]:enabled {{
    background: {active}; border-color: transparent;
}}
QPushButton[primary="true"]:hover:enabled, QToolButton[emphasis="true"]:hover:enabled {{
    background: {hover};
}}
QPushButton[primary="true"]:pressed:enabled, QToolButton[emphasis="true"]:pressed:enabled {{
    background: {t.bg_selected};
}}
QFrame#segmented {{ border: 1px solid {t.border}; border-radius: {t.control_radius}px; }}
QFrame#segmented QToolButton {{
    background: {t.bg_card};
    color: {t.text_secondary};
    border: 1px solid transparent;
    border-radius: {t.control_radius}px;
    min-height: {control - 2}px;
    min-width: 44px;
    padding: 0 9px;
}}
QFrame#segmented QToolButton:hover:enabled {{ background: {t.bg_highlight}; }}
QFrame#segmented QToolButton:pressed:enabled {{ background: {t.bg_selected}; }}
QFrame#segmented QToolButton:checked:enabled {{
    background: {active}; border-color: transparent; color: {t.text};
}}
QFrame#segmented QToolButton:checked:hover:enabled {{ background: {hover}; }}
QFrame#segmented QToolButton:checked:pressed:enabled {{ background: {t.bg_selected}; }}
QPushButton:focus:enabled, QToolButton:focus:enabled,
QFrame#segmented QToolButton:focus:enabled {{ border-color: {t.focus}; }}
QPushButton:disabled, QToolButton:disabled, QFrame#segmented QToolButton:disabled {{
    background: {t.bg_input}; border-color: {t.border}; color: {t.text_muted};
}}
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
QComboBox:hover:enabled, QLineEdit:hover:enabled,
QSpinBox:hover:enabled, QDoubleSpinBox:hover:enabled {{ border-color: {t.bg_selected}; }}
QComboBox:focus:enabled, QLineEdit:focus:enabled,
QSpinBox:focus:enabled, QDoubleSpinBox:focus:enabled {{ border-color: {t.focus}; }}
QComboBox:disabled, QLineEdit:disabled, QSpinBox:disabled, QDoubleSpinBox:disabled {{
    border-color: {t.border}; color: {t.text_muted};
}}
QLineEdit[invalid="true"], QLineEdit[invalid="true"]:focus {{ border-color: {t.bad}; }}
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
    border: 4px solid {t.focus};
    background: {t.bg_page};
}}
QRadioButton::indicator:hover:enabled {{ border-color: {t.focus}; }}
QRadioButton::indicator:focus:enabled {{ border-color: {t.focus}; }}
QRadioButton::indicator:disabled {{ border-color: {t.border}; }}
QCheckBox {{ spacing: 8px; min-height: {compact}px; }}
QCheckBox:disabled {{ color: {t.text_muted}; }}
QCheckBox::indicator {{
    width: 14px; height: 14px; border: 1px solid {t.text_muted};
    border-radius: 3px; background: {t.bg_input};
}}
QCheckBox::indicator:checked {{ background: {t.focus}; border-color: {t.focus}; }}
QCheckBox::indicator:hover:enabled, QCheckBox::indicator:focus:enabled {{
    border-color: {t.focus};
}}
QCheckBox::indicator:disabled {{ background: {t.bg_input}; border-color: {t.border}; }}
QCheckBox::indicator:checked:disabled {{
    background: {t.text_muted}; border-color: {t.text_muted};
}}
QListWidget {{ background: {t.bg_card}; border: 1px solid {t.border}; }}
QListWidget::item {{ height: 32px; padding: 0 4px; }}
QListWidget::item:selected {{ background: {t.bg_highlight}; }}
QPushButton[link="true"] {{
    background: transparent; border: 1px solid transparent; padding: 0; text-align: left;
}}
QPushButton[link="true"]:focus:enabled {{ border-color: {t.focus}; }}
QComboBox::drop-down {{ border: 0; width: 28px; }}
QComboBox QAbstractItemView {{
    background: {t.bg_popup};
    color: {t.text};
    border: 1px solid {t.border};
    selection-background-color: {t.bg_selected};
}}
QTabWidget::pane {{ border: 0; border-top: 1px solid {t.divider}; }}
QTabWidget::tab-bar {{ left: 12px; }}
QTabBar {{ background: {t.bg_page}; }}
QTabBar::tab {{
    background: transparent;
    color: {t.text_secondary};
    min-height: {t.control_height - 16}px;
    padding: 7px 14px;
    margin: {t.tab_vertical_margin}px {t.tab_gap // 2}px;
    border: 1px solid transparent;
    border-radius: {t.tab_radius}px;
}}
QTabBar::tab:hover:enabled {{ background: {t.bg_highlight}; }}
QTabBar::tab:selected:enabled {{
    background: {active}; border-color: transparent; color: {t.text};
}}
QTabBar::tab:selected:hover:enabled {{ background: {hover}; }}
QTabBar::tab:selected:focus:enabled {{ border-color: {t.focus}; }}
QTabBar::tab:disabled {{
    background: {t.bg_input}; border-color: {t.border}; color: {t.text_muted};
}}
QTableView {{ background: {t.bg_card}; border: 0; gridline-color: {t.bg_card}; }}
QHeaderView::section {{
    background: {t.bg_card};
    color: {t.text_muted};
    border: 0;
    border-bottom: 1px solid {t.divider};
    padding: 5px 8px;
}}
QScrollBar:vertical, QScrollBar:horizontal {{ background: {t.bg_track}; border: 0; }}
QScrollBar:vertical {{ width: 10px; }}
QScrollBar:horizontal {{ height: 10px; }}
QScrollBar::handle {{ background: {t.bg_selected}; border-radius: 4px; min-height: 24px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QToolTip {{ background: {t.bg_popup}; color: {t.text}; border: 1px solid {t.border}; }}
"""
