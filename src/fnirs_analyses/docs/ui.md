# fnirs_analyses: UI guide

How the Qt app looks and what each tab shows. It translates the design canvas into Qt terms.

- **Design:** https://claude.ai/artifact/1yRy3wAfhiHKVvkXmDqoS2, one artboard per tab. A copy of
  its files is in [design_files/](design_files/), one `.dc.html` per artboard plus `canvas.json`
  (the board layout and notes):

  | Tab | File |
  |---|---|
  | Session | `Session.dc.html`, `Session-LSL.dc.html` |
  | Signals | `Main.dc.html` |
  | Pipeline | `Pipeline.dc.html` |
  | Quality | `Quality.dc.html` |
  | Response | `Response.dc.html` |
  | Classify | `Classify.dc.html`, `Classify-warmup.dc.html` |

  This file is the summary. For exact sizes, wording or plot geometry, read the tab's file: the
  styles are inline. The copy is a snapshot; if the canvas changes, copy its files again.
- **The design is a guide for layout, visualisation and style, not a contract.** Leave things out
  or change them when the data or Qt suggests something better, and note it in "Changes from the
  design" below.
- Every number in the design came from real S01 data, so a screenshot of the app replaying S01R2
  at 215 s with the S01R1 LDA bundle should look much like the Classify artboard.

## Tokens

All colors, fonts and sizes live in `app/theme.py`; widgets never hard-code them. One QSS
stylesheet is generated from the tokens.

| Token | Value | Use |
|---|---|---|
| `bg_page` | `#121211` | window background |
| `bg_card` | `#1a1a19` | cards, header, plot background |
| `bg_sidebar` | `#161615` | left sidebar of a tab |
| `bg_input` | `#222220` | inputs, chips, tiles, buttons |
| `bg_selected` | `#3a3a37` | selected segment of a segmented control |
| `bg_track` | `#232321` | empty strip track, scroll bar track |
| `bg_highlight` | `#262624` | highlighted table row, button hover |
| `border` | `#2e2e2b` | every 1 px border and divider |
| `text` | `#f0efec` | primary text |
| `text_secondary` | `#c3c2b7` | secondary text, unselected tabs |
| `text_muted` | `#9a998f` | labels, captions, axes |
| `tick` | `#6b6a64` | trigger ticks on the class strip |
| `good` / `warning` / `bad` | `#0ca30c` / `#fab219` / `#d03b3b` | status only, always with an icon and words |

**Data colors.** Series identity uses the categorical slots in fixed order (from the existing
monitor palette): `#3987e5`, `#d95926`, `#199e70`, `#c98500`, `#d55181`, `#008300`, `#9085e9`,
`#e66767`.

- **Pairs (Signals):** a pair keeps its slot while selected; at most 8 get a color.
- **Classes (Classify):** a class whose labels all have role `rest` is neutral `#6b6a64`; other
  classes take slots in bundle order (rest vs tapping: rest gray, tapping blue).
- **"Differs from expected"** uses the first slot no class uses (orange for rest vs tapping).
- Status colors are never used for series.

**Type.**
- Inter for text; JetBrains Mono for file names, times and numbers in tables. Falls back to
  Segoe UI and Consolas; bundling the fonts (OFL) under `app/assets/fonts` is optional.
- Use pixel sizes: 13 px body, 12 px small, 11 px section labels (uppercase, weight 600, letter
  spacing 0.06 em), 15 px app title, 16 px page title, 13 px card titles (600), 24 px tile
  numbers, 30 px the predicted class.
- Numbers use tabular figures and are right-aligned in tables.

**Spacing and shape.**
- 16 px page padding; cards have a 14 px padding, 8 px radius and a 1 px border.
- Gaps are 12–16 px between cards and 20 px between sidebar sections.
- Controls are 36 px high (32 px when compact), with a 6 px radius.
- The sidebar is 240 px wide.

## Window structure

```
┌ header (bg_card) ─────────────────────────────────────────────────────────────┐
│ ~ fNIRS analyses  [Source File · S01R2_TRIM.nirs  96 channels · 3.91 Hz · …]   │
│                   [Protocol Finger tapping 2025]            View preset [▾]   │
├ transport row ────────────────────────────────────────────────────────────────┤
│ [❚❚] [1×|2×|10×|Max]  ━━━━━━━━━━━━━━━━━━━━━━━━──────── 215.0 / 349.7 s  Playing · backlog 0.0 s │
├ tabs ─────────────────────────────────────────────────────────────────────────┤
│ Session  Signals  Pipeline  Quality  Response  Classify                       │
├ sidebar (240 px) ┬ main (scrolls) ─────────────────────────────────────────────┤
│ settings for     │ page title + context line                                  │
│ this tab         │ cards                                                      │
└──────────────────┴────────────────────────────────────────────────────────────┘
```

- **Header:**
  - The source chip shows the kind and name, then channels · rate · where triggers come from
    ("triggers from file", "triggers from marker stream", "no marker stream").
  - The protocol chip shows the name or "none".
  - The view preset is a combo with groups "Built in" and "Saved".
- **Transport row:**
  - File: pause, the speed segments, a thin progress bar, "t / length s", and the state with the
    backlog.
  - LSL: connection state, clock offset, received rate, backlog, and recording time.
- **Tabs:** text tabs; the selected one has primary text, weight 500 and a 2 px underline.

## Components

Each is a small class in `app/widgets/`, styled only through theme tokens.

| Component | Qt |
|---|---|
| Card | `QFrame` with object name `card`; a title row (title left, muted context right) |
| Chip | `QFrame` + labels, `bg_input`, 6 px radius |
| Status line | icon (check, warning triangle, cross) + label + value; color only on the icon |
| Tile | big number + optional muted suffix ("chance 0.50"), caption, muted sub-caption |
| Segmented control | `QButtonGroup` of checkable `QToolButton`s |
| Thin progress bar | custom paint, 6 px, `border` track, `text_secondary` fill |
| Table | `QTableView` + a small `QAbstractTableModel`; mono numbers; highlighted rows use `bg_track` |
| Time-series plot | pyqtgraph `PlotWidget` themed once: `bg_card` background, `text_muted` axes, faint grid, 2 px lines |
| Class strip | custom `QWidget.paintEvent` (see Classify) |

A widget gets data only through `update_view(view)`, where `view` is a frozen view model from
`app/views/`. It sends user actions as commands through a `submit` callable it was given.

## Text conventions

- A protocol name always appears with its raw value: `3 · thumb`, `2 · rest`. Panels that show
  names say where they come from: "names from protocol Finger tapping 2025". Without a protocol,
  values only.
- Times: seconds with one decimal and a unit (`215.0 s`). Probabilities: two decimals (`P 1.00`).
  Counts as "16 of 19".
- An unknown value shows `–`, never a made-up number and never `0`.
- Explain once, in muted text, why something is off or empty ("Add a protocol in Session to
  score").

## Tabs

Built in this order: Classify and Session (M6), Signals and Quality (M7), Pipeline (M10),
Response (M12). Until a tab is built it says what it will show and when.

### Classify (M6.2)

One model at a time. The view is for a run with triggers; the view without triggers is designed
in M6.3 (plan.md). Built from `app/views/classify/` (one view module per card) and
`app/tabs/classify/` (one widget module per card).

**Sidebar "Model":**
- Load bundle… and the bundle name.
- A definition list: classes with their labels (`rest ← 2 · rest`,
  `tapping ← 3 · thumb … 7 · little`), trained on, window and step, label delay, preset.
- Stop, and the state ("Running", "Blocked: …").
- Muted text: "One model at a time. Load another bundle to switch task. Bundles are trained in
  Python."
- A Scoring note: which triggers and protocol are used and the expected-class rule. "Triggers are
  never model input."

**Main**, top to bottom:

1. **Title:** "Live classification" and the context line "S01R2 at 215.0 s · model trained on
   S01R1".
2. **Now** card:
   - The predicted class in 30 px with its color swatch, `P 1.00` and `since 214.0 s`.
   - **Expected:** the class, with "trigger 7 · little at 209.9 s + 5 s delay", and a status icon
     with "matches" or "differs".
   - **Predicting:** "every 1 s since 30.0 s · after the baseline (0.0–20.0 s) and the first 10 s
     window".
   - **Warm-up state:** "Warming up", "first prediction at 30.0 s", a progress bar towards it,
     "Baseline 12.0 of 20.0 s · protocol baseline, 1 · initial rest", "First window fills from
     20.0 to 30.0 s".
3. **Checks** card:
   - One status line per bundle check: "Channels 48 of 48 matched", "Rate 3.91 Hz, as trained",
     "Baseline rule protocol baseline, as trained", "Preset Reference, as trained".
   - Then "Bad channels none in use · flags from the baseline", and a warning line per check
     channel ("To check S3_D3 · SCI 0.80, kept").
   - Lag in ms and backlog in s.
   - Muted note: "A failed bundle check stops the run. A bad channel is filled from training
     statistics, which weakens the result."
   - When blocked, the failed check is first and the Now card says "Blocked".
4. **Last 2 minutes** card: the class strip.
   - Title: "Last 2 minutes · one cell per second · names from protocol …". A legend gives the
     class swatches and "differs from expected".
   - Rows: **Triggers** (a tick and `value · name` at each onset), **Predicted** (26 px), **Differs**
     (6 px), **Expected** (26 px; empty `bg_track` where the second is not scored).
   - Each cell is 1 s, separated by a 1 px `bg_card` gap. The label column is 90 px and the cells
     fill the remaining width. Axis labels every 20 s; a "now" line and "now 215 s" at the right.
   - Under it: "Prediction changed 6 times · differs from expected in 35 of 120 s" and "Expected
     switches 5 s after each trigger (the label delay)".
   - Geometry is a pure function in the view model (cells → rectangles), tested without Qt.
5. **Scores so far** card ("up to 215.0 s"):
   - Three tiles:
     - "0.75 chance 0.50 / balanced accuracy / over 186 scored seconds";
     - "16 of 19 / blocks right / mean P(expected) over the block > 0.5";
     - "5.0 s / median switch delay / from trigger, over the 13 blocks that switched".
   - **Per second** confusion table: rows are the expected class, then a recall column.
   - **Completed blocks**, newest first: onset, trigger, expected, predicted, mean P(expected),
     switched after. Wrong blocks are highlighted; six rows, then "13 earlier blocks".
   - Without a protocol or markers the card holds one muted line saying why scoring is off.

### Session (M6.4 file, M8.2 LSL)

- **Sidebar:**
  - Source: File | LSL stream.
  - For a file: Open… and a note.
  - For LSL: the marker-stream choice (same host, pick from the table, none).
  - "What the source provides": channels, rate, length, positions, triggers.
- **Main:**
  - LSL: a streams table (used as, name, type, host, channels, rate) and Discover.
  - **Protocol:** a file picker; a table of value, name, role, duration and group; the unlabelled
    values. Read-only until editing is built.
  - **Montage:** "From the file", or a montage-file picker with "48 of 48 channel names match".
  - **Baseline:** "Protocol baseline trigger (1 · initial rest): 0.0–20.0 s" or "First N s after
    start".
  - **Recording (LSL):** record this session, the folder, and what gets saved.
  - "Restart session": source, montage and baseline changes apply on restart.

### Signals (M7.1)

- **Sidebar:**
  - Signal: raw intensity, optical density, hemoglobin (µM), filtered by preset.
  - Show: HbO, HbR, HbT (or the wavelengths).
  - Pairs: a filter box, All and None, and a list with color swatches. "Up to 8 pairs get a
    color; a pair keeps its color while selected."
- **Main:**
  - One pyqtgraph panel per measure, sharing the x axis ("Seconds since the session's first
    sample").
  - Task blocks from the protocol are shaded in a faint neutral band.
  - Window: 10, 30, 60, 120 s or the whole run.
  - Hover shows the time and each pair's value.
- **Triggers** card: "Values from the file · names from protocol … · newest first".
- **Stream** card: samples, rate (nominal and received), gaps, backlog, queue, baseline.

### Quality (M7.2)

- **Sidebar:**
  - "Flags from: Session baseline …" with "Change in Session".
  - Thresholds (SCI good ≥, SCI bad <, CV check >, CV bad >).
  - The exclusion note: a model keeps its channels and fills bad ones.
- **Main:**
  - Counts ("47 good", "1 check · kept", "0 bad · excluded").
  - The channel table, lowest baseline SCI first: channel, flag, SCI, CV per wavelength, cardiac
    %, SCI now. Selecting a row selects the pair.
  - The montage map comes later.

### Pipeline (M10.3)

- **Sidebar:** the preset list (built in, saved), "+ New preset", Rename, Delete, "Use as view
  preset", and "Open in TS" questions.
- **Main:** one card per stage in order (OD, Beer–Lambert, filters), each with a method and
  parameters, an "unverified" badge for TS placeholders and "+ Add stage"; a frequency response
  plot; Revert, Save as…, Save, "Apply and recompute".

### Response (M12)

The GLM map with a top-channels table, plus the selected channel's model fit and event average.
Contrasts come from protocol labels and groups. Empty state: "Needs events" or "Add a protocol".

## States when information is missing

| Missing | What shows |
|---|---|
| Positions (e.g. LSL) | Session asks for a montage file; Quality hides the map |
| Protocol | Raw trigger values; Response off; Classify scores: "Add a protocol in Session to score"; baseline can only be first N s |
| Marker stream | No trigger list; Classify predicts only: "No marker stream: scoring off" |
| Baseline not complete | OD, Hb and filtered are empty; header and Quality say "flags pending"; Classify shows warm-up |
| Bundle check failed | Classify: Now card "Blocked", failed check first, no predictions |

## Changes from the design

- Montages come from `montages/*.json` files, not from code (keeps the app data-agnostic).
- The protocol table is read-only until editing is built.
- Quality's montage map and Pipeline's frequency response come later (M7 and M10 do without).
- The view preset combo lists built-ins only until saved presets exist (M10).
- Response stays a placeholder tab until M12.
- A message bar at the bottom of the window shows the session's newest message (an icon for
  warnings and errors, the text, the session time); its tooltip lists the 20 newest. Without it a
  refused command or "Could not load bundle …" would be invisible. A source that can't be opened
  shows there too, and the old session keeps running.
- The app opens on the Classify tab.
- Classify: the Checks card lists six bundle checks, not four (Wavelengths and Processing are real
  checks); the failed ones come first. Lag is measured, in ms.
- Classify: the batch-replay footer of the Scores card is dropped; the app has no batch result.
- Classify: under the protocol baseline the window ends only at the next trigger, so until then the
  warm-up shows "about" times from the protocol's baseline duration (or says it waits for the
  next trigger). Before the baseline trigger it says which trigger it waits for.
- Classify: the Now card's subline ("first prediction at 30.0 s", the blocked reason) sits under
  the headline, not beside it, so a long reason can wrap.
- Classify: the strip legend lists the classes in class order (rest, then tapping).
- The bundle name in the Classify sidebar uses the card-title size (13 px), as the type scale has
  no 14 px.
