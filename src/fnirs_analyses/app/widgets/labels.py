"""Fonts and labels: the type scale from the theme, label tones, and rich text for mixed runs
(a mono channel name, a muted note)."""

from __future__ import annotations

from html import escape

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QLabel, QWidget

from fnirs_analyses.app.theme import TOKENS

SECTION_LETTER_SPACING_PERCENT = 106.0  # 0.06 em
SEMIBOLD = QFont.Weight.DemiBold
MEDIUM = QFont.Weight.Medium


def font(px: int | None = None, *, weight: QFont.Weight | None = None, mono: bool = False) -> QFont:
    """Return the text (or mono) font at ``px`` (default: body size) and ``weight``."""
    result = QFont()
    result.setFamilies(list(TOKENS.mono_fonts if mono else TOKENS.text_fonts))
    result.setPixelSize(px or TOKENS.body_px)
    if mono:
        result.setStyleHint(QFont.StyleHint.Monospace)
    if weight is not None:
        result.setWeight(weight)
    return result


def set_tone(widget: QWidget, tone: str) -> None:
    """Give ``widget`` the text tone ``""`` (primary), ``"secondary"`` or ``"muted"``."""
    if widget.property("tone") == tone:
        return
    widget.setProperty("tone", tone)
    widget.style().unpolish(widget)
    widget.style().polish(widget)


def label(
    text: str = "",
    *,
    tone: str = "",
    px: int | None = None,
    weight: QFont.Weight | None = None,
    mono: bool = False,
    wrap: bool = False,
    rich: bool = False,
) -> QLabel:
    """Return a label in the theme's type scale; ``rich`` labels take ``rich_text`` output."""
    result = QLabel(text)
    result.setFont(font(px, weight=weight, mono=mono))
    result.setTextFormat(Qt.TextFormat.RichText if rich else Qt.TextFormat.PlainText)
    result.setWordWrap(wrap)
    if tone:
        set_tone(result, tone)
    return result


def section_label(text: str) -> QLabel:
    """Return a sidebar section label: muted, uppercase, 11 px semibold, spaced."""
    result = label(text.upper(), tone="muted", px=TOKENS.section_px, weight=SEMIBOLD)
    spaced = result.font()
    spaced.setLetterSpacing(QFont.SpacingType.PercentageSpacing, SECTION_LETTER_SPACING_PERCENT)
    result.setFont(spaced)
    return result


def page_title(text: str) -> QLabel:
    """Return a page title: 16 px semibold."""
    return label(text, px=TOKENS.page_title_px, weight=SEMIBOLD)


def rich_text(text: str, *, mono_prefix: str = "", muted_note: str = "", color: str = "") -> str:
    """Return HTML for a label: ``mono_prefix`` in the mono font, then ``text`` (in ``color``
    when given), then ``muted_note`` muted, e.g. ``S3_D3 · SCI 0.80, kept``."""
    parts = []
    if mono_prefix:
        families = ", ".join(f"'{family}'" for family in TOKENS.mono_fonts)
        parts.append(f'<span style="font-family: {families};">{escape(mono_prefix)}</span>')
    if text:
        styled = escape(text)
        parts.append(f'<span style="color: {color};">{styled}</span>' if color else styled)
    if muted_note:
        parts.append(f'<span style="color: {TOKENS.text_muted};">{escape(muted_note)}</span>')
    return " ".join(parts)
