# Channel colour and spacing review — 29 October 2026

The channel palette and the discontinuous active-border gradient are updated in the app.
The spacing findings below are proposals for visual judgement; no layout changes were applied.

## Changes to inspect

- [Same eight traces, previous and revised palettes](../../../outputs/colour-spacing-review/channel-comparison.png).
- [App with eight coloured channels](../../../outputs/colour-spacing-review/signals-eight-channels.png).
- [Marked spacing findings](../../../outputs/colour-spacing-review/spacing-findings.png).
- [Active control outlines](../../../outputs/colour-spacing-review/controls-normal.png).

These local review images are generated artifacts under ignored `outputs/`, rather than files
to commit. They use S01R2 at approximately 215 seconds, with the existing S01R1-trained bundle.
The comparison charts use identical samples, limits and line widths in both panels.

## Channel colour findings

The old palette gave some channels more visual weight than others: OKLab lightness ranged from
0.529 to 0.670, and its darkest green had only 2.80:1 contrast against task bands. Orange and
coral were the closest pair by Euclidean OKLab distance (0.071).

The replacement is a categorical palette, with hues spaced by 45 degrees and ordered as four
complementary pairs: blue/amber, sea green/rose, violet/yellow green, cyan/coral. Each starts at
OKLCH lightness 0.76 and chroma 0.13; chroma is reduced only where necessary to remain inside
sRGB. After rounding to hex, lightness is 0.759–0.760. This gives the traces more even visual
weight without implying magnitude or ranking. [OKLab's author explains its lightness, chroma
and hue coordinates](https://bottosson.github.io/posts/oklab/).

| Slot | Previous | Revised | Previous contrast on task band | Revised contrast on task band |
|---|---|---|---:|---:|
| 1 — blue | `#3987e5` | `#7ab4fe` | 3.80:1 | 6.45:1 |
| 2 — amber | `#d95926` | `#e1a447` | 3.56:1 | 6.33:1 |
| 3 — sea green | `#199e70` | `#4fcb9c` | 4.06:1 | 6.83:1 |
| 4 — rose | `#c98500` | `#eb8ec4` | 4.51:1 | 6.06:1 |
| 5 — violet | `#d55181` | `#be9df7` | 3.51:1 | 6.17:1 |
| 6 — yellow green | `#008300` | `#a7bd58` | 2.80:1 | 6.63:1 |
| 7 — cyan | `#9085e9` | `#0ec7de` | 4.43:1 | 6.75:1 |
| 8 — coral | `#e66767` | `#f8907f` | 4.29:1 | 6.12:1 |

All eight now exceed 6:1 against both plot backgrounds. The closest normal-vision pair is now
blue/violet, at OKLab distance 0.098. The overflow context colour is a cooler neutral `#8d8996`,
still drawn with the existing thin context line. Slot allocation and the eight-colour limit
are unchanged; swatches, legends, hover values and Quality rows use the same mapping.

Classify retains its established class colours, rest grey and mismatch colour. Status colours
also retain their existing meanings; only channel identities and overflow context changed.

The 3:1 reference here comes from
[W3C's non-text contrast guidance](https://www.w3.org/WAI/WCAG22/Understanding/non-text-contrast.html).
This is a contrast measurement, not a claim that the whole app meets WCAG. Thin antialiased
traces can appear fainter than their specified colours. The palette has not been validated as
colour-vision-deficiency safe: eight overlapping traces still rely on hue. A follow-up worth
judging is highlighting a selected trace and dimming the others, with an explicit channel label.

## Border-gradient finding and fix

The previous Qt stylesheet gradient restarted in the separate straight-edge and rounded-corner
patches. A pixel regression test reproduced the mismatch near the start of a tab's top edge.

Active outlines now use a single rounded path and a gradient anchored to the full control
bounds. Tabs and buttons retain native Qt text, icons, input, focus and disabled behaviour.
Keyboard focus still uses a solid lavender border. No additional timers or animation were added.

## Spacing findings for judgement

Measurements are logical Qt pixels at 100% scaling, using the normal six-channel selection.
The main review size is 1440×960; additional requests were 1280×800, 1024×768 and 1920×1080.
Numbers identify the marked screenshot.

| Priority / marker | Finding | Suggested adjustment |
|---|---|---|
| P1 / 1 — Pairs grouping | The Pairs heading, count and filter are separated by two 20 px gaps. From the heading top to the filter top is 71 px, despite describing one control group. | Put “Pairs” and “6 of 48” on one heading row, then use an 8 px gap before the filter. This would recover about 48 px in the sidebar. |
| P1 / 2 — Measure checks | HbO, HbR and HbT occupy a 94 px vertical block. Their short labels can fit on one row within the existing 208 px content width. | Use one horizontal row with wrapping when necessary. A single row would recover 64 px and expose roughly two additional pair rows. |
| P1 / 5 — Small-window fit | The main window has a measured minimum hint of 1138×863. Requesting 1280×800 produces 1280×863; requesting 1024×768 produces 1138×863. The header minimum width is 1138 px; the Signals sidebar minimum height is 677 px. | Combine the sidebar compaction above with a scrollable sidebar. Let header chips elide or wrap so smaller windows can fit. Verify the minimum across all tabs before choosing a final supported size. |
| P2 / 3 — Plot height | Both panels remain exactly 200 px high. There are 219 px between the x-axis caption and message bar at 1440×960, increasing to 339 px at 1920×1080. | Let the plot stack take vertical stretch and share it equally, retaining a 200 px minimum per panel. This would use the extra height for the signals. |
| P2 / 4 — Legend spacing | The visible gap from one label's text to the next swatch is about 76–77 px at 1440 px width and 128–129 px at 1920 px. Entries expand to fill the row, beyond their configured 16 px layout spacing. | Pack each swatch/label pair to its content width, align entries left with 16 px gaps and wrap when needed. |
| P3 — Classify balance | Now and Checks are both 326 px tall, although Now contains much less text. This produces considerable empty space in Now. | Keep the aligned card bottoms if calmness is preferred; otherwise try a more compact Now card. This is a visual preference, rather than a clipping defect. |

The 16 px page margins, 14 px card padding, 16 px card gaps and 6 px swatch-to-label spacing
already establish a useful hierarchy. Preserve those while tightening the related sidebar items.
Pipeline and Response remain placeholders, so their empty space is intentional rather than a
spacing defect to fill.

## Review scope and evidence

The measurements are in `outputs/colour-spacing-review/measurements.json`; the accompanying
screenshots show the requested widths. Spacing recommendations remain unapplied for judgement.
The HTML preview retains its existing layout and illustrative data, and now shares the app's
revised channel palette across traces, swatches, legend entries, hover dots and tooltip rows.

Validation: all 1103 tests pass, including local data and LSL tests; Ruff is clean. Outline
and focus/disabled-state checks pass at 100%, 150% and 200% scaling. The new regression tests
check full-control gradient coordinates near corners and after custom theme changes; channel
contrast tests guard both the plain plot background and task bands.
