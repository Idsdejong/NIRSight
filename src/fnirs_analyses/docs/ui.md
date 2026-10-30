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

  This file is the summary. The approved [Signals preview](design_files/Main.dc.html) is the
  appearance reference for the whole app: cool dark surfaces, thin violet-to-peach active
  outlines and restrained fades. The other artboards retain the earlier palette and remain
  references for layout, wording and plot geometry. Their styles are inline.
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
| `bg_page` | `#1c1b22` | window background |
| `bg_card` | `#23222b` | cards and plot background |
| `bg_sidebar` | `#201e27` | left sidebar of a tab |
| `bg_input` | `#2b2a33` | inputs, chips, tiles, buttons |
| `bg_selected` | `#403b4b` | pressed controls, popup selections, scroll bar handles |
| `bg_track` | `#2e2b37` | empty strip track, scroll bar track |
| `bg_highlight` | `#302e3b` | highlighted table row, button hover |
| `bg_popup` | `#2b2a33` | hover boxes, tooltips and combo popups |
| `border` / `divider` | `#41404b` / `#32313b` | 1 px borders / neutral separators |
| `focus` | `#bba6e4` | keyboard focus and checked indicators |
| `text` | `#fbfbfe` | primary text |
| `text_secondary` | `#c6c3ce` | secondary text, unselected tabs |
| `text_muted` | `#aaa6b5` | labels, captions, axes |
| `tick` | `#938d9f` | trigger ticks on the class strip |
| `plot_band` / `plot_grid` / `plot_zero` | `#2e2b37` / `#34323e` / `#5c5869` | scientific overlays, independent of decorative selection colours |
| `good` / `warning` / `bad` | `#0ca30c` / `#fab219` / `#d03b3b` | status only, always with an icon and words |

**Gradients and states.** Gradient tokens are immutable `(position, colour)` tuples, shared by
the stylesheet and Qt brushes; `app/theme.py` stays free of Qt imports.

| Token | Stops from left to right | Use |
|---|---|---|
| `header_gradient` | `#352d40` at 0, `#2b2934` at 0.48, `#29282f` at 1 | restrained header fade |
| `active_gradient` | `#302a3c` at 0, `#25232d` at 0.58, `#25242a` at 1 | dark interiors of selected tabs, checked segments and outlined actions |
| `outline_gradient` | `#ad90ee` at 0, `#c59ac8` at 0.56, `#e8aa85` at 1 | 1 px active outline |
| `progress_gradient` | `#8f80a9` at 0, `#c2bacf` at 1 | seek and progress fills |
| `pair_gradient` | violet at 7% opacity, fading to transparent at 0.85 | checked pair rows |

- The appearance applies throughout the app, with a matching dark `QPalette` for unstyled Qt
  surfaces. There is no theme selector or change to stored settings.
- Only selected tabs, checked segments, primary actions and the pause/resume or freeze/resume
  button get gradient outlines. Restart, reconnect, cards and chips keep neutral borders.
- Hover gently brightens controls; pressed controls use `bg_selected`. Keyboard focus uses a
  solid lavender border, retaining the same 1 px space and geometry in every state. Invalid
  inputs retain their red border. Disabled controls use muted text and neutral surfaces/borders.
- These are static spatial fades; no animation or repaint timers are added. Active border
  outlines are painted as one rounded path in widget coordinates: Qt's stylesheet border
  gradients otherwise restart on separate edges and corners. Native Qt controls still draw
  text, icons and interaction states.

**Data colors.** Channel identities use `CHANNEL_COLORS` in fixed slot order: `#7ab4fe`,
`#e1a447`, `#4fcb9c`, `#eb8ec4`, `#be9df7`, `#a7bd58`, `#0ec7de`, `#f8907f`. The categorical
hues form four complementary pairs at OKLCH lightness 0.76 and chroma up to 0.13; each exceeds
6:1 contrast on the plot background and task bands. Context beyond eight slots is cool neutral
`#8d8996`. See [appearance-review.md](appearance-review.md) for measurements and spacing findings.

Class identities keep the established `DATA_COLORS` slots: `#3987e5`, `#d95926`, `#199e70`,
`#c98500`, `#d55181`, `#008300`, `#9085e9`, `#e66767`.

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
┌ header (fade)    ─────────────────────────────────────────────────────────────┐
│ ~ fNIRS analyses  [Source File · S01R2_TRIM.nirs  96 channels · 3.91 Hz · …]   │
│                   [Protocol Finger tapping 2025]            View preset [▾]   │
├ transport row ────────────────────────────────────────────────────────────────┤
│ [❚❚] [↺] [1×|2×|10×|Max]  ━━━━━━━━━━━━━━━━━━━━━━──────── 215.0 / 349.7 s  Playing · backlog 0.0 s │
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
  - The view preset is a combo with groups "Built in" and "Saved" (the files of `presets/`, the
    same list as the Pipeline tab's), and "In use" for a view preset that is neither.
- **Transport row:**
  - File: pause, restart, the speed segments, the seek bar, "t / length s", and the state with
    the backlog ("Seeking to 215.0 s · backlog 3.0 s" while a seek catches up).
  - Restart is an icon button like pause, 8 px from it, with a circular arrow and the tooltip
    "Restart: replay this file from the start with the current settings". It starts a new session
    on the same file at the current speed, carrying the protocol, baseline rule, view preset and
    bundle; it works after the replay has finished or failed too.
  - The seek bar is the progress bar made draggable (file replays only). On hover the track grows
    to 8 px and a 12 px handle shows the position. Dragging previews the target in the position
    label ("→ 120.0 / 349.7 s"); the seek starts on release, Esc cancels. A click seeks to where
    it lands; with focus, ← and → move 10 s. Forward, the running session processes every sample
    up to the target fast, and a muted tick marks the target until it is reached. Back, a new
    session replays the file up to the target at the current speed and pause state, so nothing
    after it is known; the window shows a wait cursor meanwhile.
  - LSL: freeze/resume and reconnect icon buttons; received rate, clock offset and backlog;
    "No data for 7.2 s" with a warning while stalled; "Frozen at 141.0 s ? receiving ?" while
    frozen. Freeze holds every analysis tab's snapshot; Session, the header and messages stay live.
    The play tooltip is "Resume the live display"; reconnect starts a new session with the latest
    recording root when recording is on. Opening another source unfreezes. The current mne-lsl
    version pauses 0.5 s per inlet when opening; Connect/Reconnect therefore show the wait cursor
    for about one second. Live updates remain under the 50 ms target outside deliberate opening.
  - Recording: "Recording 05:12", "Not recording", or "Recording stopped: ?" with a cross.
- **Tabs:** dark rounded pills with an 18 px radius and 6 px spacing. The selected one has a
  1 px violet-to-peach outline and dark gradient interior. Its 36 px body fits the radius;
  the navigation row keeps its existing height.

## Components

Each is a small class in `app/widgets/`, styled only through theme tokens.

| Component | Qt |
|---|---|
| Card | `QFrame` with object name `card`; a title row (title left, muted context right) |
| Chip | `QFrame` + labels, `bg_input`, 6 px radius |
| Status line | icon (check, warning triangle, cross) + label + value; color only on the icon |
| Tile | optional status icon left of the big number, muted suffix, caption and sub-caption |
| Segmented control | `QButtonGroup` of checkable `QToolButton`s |
| Thin progress bar | custom paint, 6 px, `border` track, `progress_gradient` fill |
| Seek bar | the thin progress bar in a 20 px widget, draggable; a `text` handle on hover |
| Table | `QTableView` + a small `QAbstractTableModel`; mono numbers, swatches and optional status icons; two-line headers; selectable rows use `bg_highlight`, focus and click/Enter activation |
| Plot | generic `PlotView` rendered by pyqtgraph: `bg_card`, muted axes without SI prefixes, faint horizontal grid, zero line, antialiased series (Signals: 2.5 px coloured traces, 1.25 px context; other plots default to 2 px), peak downsampling, clipped visible data, linked x axes and fixed window; bands and trigger marks ignore y bounds |
| Legend | shared swatches, series bars and gradients; used by Classify and Signals |
| Pair list | filter, compact All/None over matching pairs, checkable 32 px mono rows with a faint checked-row fade and filled/outline swatches |
| Hover box | floating nearest-sample table for coloured pairs, synchronized dashed crosshairs and 9 px dots with a 2 px card-colour ring |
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

Built in this order: Classify and Session (M6), Signals (M7.1–M7.2), Quality (M7.3), Pipeline (M10),
Response (M12). Until a tab is built it says what it will show and when.

### Classify (M6.2)

One model at a time. The view below is for a run with triggers; "Classify without triggers"
follows. Built from `app/views/classify/` (one view module per card) and `app/tabs/classify/` (one
widget module per card).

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
   - **Predicting:** "every 1 s since 30.5 s · after the baseline (0.0–20.0 s) and the first 10 s
     window".
   - **Warm-up state:** "Warming up", "first prediction at 30.5 s", a progress bar towards it,
     "Baseline 12.0 of 20.0 s · protocol baseline, 1 · initial rest", "First window fills from
     20.5 to 30.5 s".
   - **Waiting state** (the baseline became unknown after predictions began): "Waiting for the
     baseline", why ("needs a protocol: add one in Session, or use first N s"), "Last prediction
     tapping P 1.00 at 212.0 s · 186 predictions", and the note "The baseline window is unknown,
     so nothing is predicted; earlier predictions and scores stay." The sidebar state reads
     "Waiting for the baseline".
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
   - **Behaviour** follows, with or without scores (see below).

### Classify without triggers (M6.3)

Designed in planning, no artboard. When scoring is off (no marker stream, no protocol, or a
protocol that can't score the task) the layout stays the same; what changes:

- **Strip rows:**
  - **Triggers:** ticks if there are triggers (raw values without a protocol), else "no marker
    stream".
  - **Time** (10 px): each cell has the hue of its own second on a 2-minute cycle, so a second
    keeps its hue while the strip scrolls. The cells follow the model's grid across the whole
    window, also before the first prediction.
  - **Predicted** (26 px).
  - **Confidence** (6 px): P(predicted) shaded from `bg_track` at chance (1/k) to `text_secondary`
    at 1.00, linear and clipped.
  - **Refers to** (26 px): each prediction in the hue of `e − D`, the moment it was trained to
    describe: the Time row shifted right by the label delay.
- **Hue cycle** (`theme.time_color`): OKLCH at L 0.72 and C 0.09, muted so it never competes with
  the class colors, and never used for classes. A cyclic rainbow fits here because it encodes a
  cyclic identity (the second), not an amount.
- **Legend:** the class swatches, a "confidence, chance → P 1.00" gradient and a "time" rainbow.
- **Under the strip:** "Prediction changed 6 times · mean P 0.93 · uncertain 4 of 120 s" and
  "Refers to: each prediction describes the moment 5 s before it (the label delay)".
- **Now card:** the Expected line becomes "Refers to 210.0 s · 5 s label delay · ⟨why scoring is
  off⟩".
- **Scores so far:** the line saying why scoring is off, then **Behaviour** (which also follows the
  blocks table when scoring is on): three tiles (switches per minute over N predictions, median
  hold over N completed holds, uncertain share "P(predicted) < 0.60") and a table with a row per
  class (swatch and name, share, mean P when predicted, median hold). Numbers only: no stuck or
  flicker warnings.

### Session (M6.4 file, M8.2 LSL)

Built from `app/views/session/` (the sidebar, `protocol` with the `draft`, `baseline`) and
`app/tabs/session/` (sidebar, protocol card and editor, `ProtocolEditing`, the other cards).
Protocol files are read, saved and deleted by `app/protocol_files.py`; montage files by
`app/montage_files.py`. `SessionInputs` contains source, file lists, draft, discovery and choices.

- **Sidebar:**
  - Source: enabled File | LSL stream segments.
  - For a file: the path, Open… and a note.
  - For LSL: the marker-stream choice (same host, pick from the table, none).
  - "What the source provides": channels ("96 · 48 pairs at 760 and 850 nm"), rate, length,
    positions, triggers ("21 so far, values 1–7", "none yet" or "no marker stream").
- **Main:** the protocol card beside a column of the other cards from 920 px, stacked below.
  - LSL: a Streams card above the cards row, with Discover and a selectable table (Used as, Name,
    Type, Host, Channels, Rate). Discovery runs off the GUI thread, the first time LSL is chosen,
    and again on Discover. Context says "Discovering?", the number found, or the error. Selecting
    a regular row chooses data; in Pick mode an irregular row chooses markers. It never opens a
    source. Connect (Reconnect for the connected choice) deliberately starts the new session.
  - **Protocol:** the protocol is edited here; JSON files only store protocols and load them.
    - A combo of the protocol files ("Finger tapping 2025 · protocols/finger_tapping_2025.json"),
      then None and Other file…. The draft's file is selected, "· edited" while the draft differs
      from it; a draft in no file shows as "Finger tapping 2025 · not saved". A file that can't be
      read shows why and changes nothing.
    - Buttons New, Save, Save as…, Revert and Delete (compact). New starts "New protocol" with a
      row per trigger value seen so far ("trigger 3", role ignore). Save writes the draft's file;
      Save as… suggests a free `<name>.json` in `protocols/`. Delete asks first and removes the
      file; the session keeps the protocol, which becomes "not saved". Revert goes back to the
      saved version. A failed save or delete shows on the error line ("Not saved", "Not
      deleted").
    - The state: "Unsaved changes · in use by the session", or, with a cross, "Not applied: 2
      problems · the session keeps the last valid version".
    - A Name field, then the editor: Value, Name, Role (a combo), Duration (s) and Group inputs,
      30 px high (value and duration in mono), and a × per row. A group cell takes several names,
      separated by commas. "+ Add value" adds the next value; "Add unlabelled values 9, 10" adds
      the trigger values seen that have no row. Below: one line per problem ("Row 2 Use a positive
      number of seconds, or none"), "Groups: tapping (3–7)", the unlabelled values and the note.
    - A finished edit (Enter, leaving the cell, a role chosen, a row added or removed) applies to
      the session at once when the draft is a valid protocol; a wrong cell gets a `bad` border and
      its problem as a tooltip, and nothing is sent. While the draft has no unsaved changes it
      follows the session's protocol. Choosing another protocol, None or New with unsaved changes
      asks first, and so does closing the window.
  - **Montage:** "From the file" when source positions exist; otherwise a combo of montage JSON
    files, None and Other file?. Match count says "48 of 48 channel names match", with a warning
    for partial coverage. Choosing sends SetMontage immediately. A broken file shows its error
    and changes nothing. Source positions take precedence.
  - **Baseline:** "Protocol baseline trigger (1 · initial rest): 0.0–20.0 s" (or why it can't be
    used) or "First N s after start" with N.
  - **Method settings:** "Participant age" (whole years, "not set" at the bottom of the range) and
    "Processing sample rate" (Hz, six decimals, "source's 10.1725 Hz" at 0), each sent when editing
    ends (`SetParticipantAge`, `SetProcessingSampleRate`). A restart icon next to the rate resets it
    to the source's ("Reset to the source's rate (10.1725 Hz)"), enabled while a rate is set. While
    the age is not set, a muted line says "Age not set: Beer–Lambert's TS implementation uses 0
    years." The note says the age goes into Beer–Lambert's TS implementation, the per-sample methods
    count samples at the rate, and a change recomputes the history.
  - **Recording (LSL):** "Record this session" (on by default for a new connection), root folder
    and Choose?, status with the full recording folder, mm:ss and sample count, and the note about
    SNIRF, sidecars and every prediction. Before connecting it sets the next connection's preference;
    while connected it sends Start/Stop. Starting mid-session includes all history. A file says
    "Not needed when replaying a file."

### Signals (M7.1–M7.2)

- **Sidebar:**
  - Signal: raw intensity, optical density, hemoglobin (µM), filtered by preset.
  - Show: HbO, HbR, HbT (or the wavelengths).
  - Pairs: a filter box, All and None, and a list with color swatches. "Up to 8 pairs get a
    colour; a pair keeps its colour while selected; more draw as grey context lines."
    Six pairs are chosen on the first snapshot. A new source restricts the selection, defaulting
    again if it loses every selected pair; an intentional None stays empty. This app-only
    selection is shared with Quality, and later Response.
- **Main:**
  - One pyqtgraph panel per measure, sharing the x axis ("Seconds since the session's first
    sample").
  - Task blocks from the protocol are shaded in a faint neutral band.
  - Window: 10, 30, 60, 120 s or the whole run.
  - Hover shows the nearest sample's time, trigger value and protocol name, and the coloured
    pairs' values across all shown measures. Crosshairs and ringed dots are synchronized across
    panels, and refresh under a stationary cursor as the window advances. NaN is “–”.
  - The caption names the unit, baseline, preset when filtered, and exact displayed time window.
    Hb falls back to OD without positions, keeping the Hb choice and explaining its unavailability.
    Pending OD/Hb explains when the baseline will finish. Paused unchanged data skip redraws.
- **Triggers** card: “Values from the file · names from protocol … · newest first”, or the marker
  stream's name and “no protocol”. The newest ten rows retain raw values alongside names, with
  an earlier count; missing markers and no triggers have explicit empty states.
- **Stream** card: samples, rate (nominal and received), gaps, backlog, queue, baseline.

### Quality (M7.3)

- **Sidebar:**
  - "Flags from: Session baseline …" with "Change in Session".
  - Thresholds (SCI good ≥, SCI bad <, CV check >, CV bad >).
  - The exclusion note: a model keeps its channels and fills bad ones.
- **Main:**
  - Counts ("47 good", "1 check · kept", "0 bad · excluded").
  - The channel table, lowest baseline SCI first: channel, flag, SCI, CV per wavelength, cardiac
    % per wavelength, SCI now over the last 60 s. Every pair is listed. NaN sorts first, ties
    retain stream order, and pending flags sort by SCI now. A click or Enter toggles the pair
    in the shared selection while staying on Quality; selected pairs show their colour swatch.
  - Counts stay hidden while pending or unavailable. The context gives the freeze time and
    baseline sample count, the pending baseline window, or the unavailable reason. Thresholds
    come from the frozen flags, or the current settings before freezing.
  - The montage map comes later.
  - Numeric cells align within the full available cell width. Fractional font metrics must not
    shorten values such as `0.80` or `43.9` to an ellipsis when the column has room.

### Pipeline (M10.5–M10.6)

Built from `app/views/pipeline/` (`draft`, `sidebar`, `stages`, `response`) and
`app/tabs/pipeline/` (`PresetEditing`, the sidebar, the stage card). Preset files are read, saved
and deleted by `app/preset_files.py`; `app/saved_presets.py` shares them with the header.

- **The draft** starts as the session's view preset. Editing a built-in makes an unsaved copy
  ("TS-inspired copy", noting where it came from). Nothing reaches the session until "Apply and
  recompute" or "Use as view preset" (`SetViewPreset`), which recomputes the history. Choosing
  another preset or "+ New preset" with unsaved changes asks first, and so does closing the
  window.
- **Sidebar:** "+ New preset" (optical density and Beer–Lambert only); the presets in two groups,
  "Built in · read-only" and "Saved · presets/*.json", each with a muted detail ("3 stages ·
  view preset", "1 unverified", "not saved", "unsaved edits", "Copied from TS-inspired"); the
  draft is outlined. A file that can't be read says so and shows why as a tooltip. Rename
  (refused for a name another preset has), Delete (asks; the draft stays, not saved) and "Use as
  view preset" (for a preset without unsaved changes); a note on copies, files and recomputing.
  The design's "Open in TS" box is dropped: the exports answered its questions, and each stage
  card shows its assumed parts.
- **Main:** the preset's name and "stages run top to bottom · each stage picks a method"; then the
  stage cards beside the frequency response and the actions (stacked below 980 px).
  - **A stage card:** an on/off box (fixed for optical density and Beer–Lambert), the kind, what it
    takes and gives ("raw intensities → OD", "on Hb"), a status badge with an icon and words
    (standard; verified with a check; unverified with a warning; placeholder with a cross; the
    tooltip gives the method's source), ↑ and ↓ where the chain allows and × for filters. Then
    the method combo and the parameters from the method's `ParamSpec`s: checkboxes, combos and
    mono fields in three columns ("Low-pass cutoff (Hz)"; DPF as "760: 6, 850: 6"). A field typed
    wrong keeps its text with a `bad` border and its problem as a tooltip, and the preset keeps
    the last valid value. Muted lines give the assumed parts and, for optical density, the
    baseline from Session.
  - **"+ Add stage"** opens a menu of the kinds that may follow the last stage and appends one
    with its standard method.
  - **Frequency response:** the gain against frequency on a log axis from 0.001 Hz to Nyquist:
    one coloured curve per filter stage, the chain in white, and the view preset's chain dashed
    when it differs. Two legend rows (the stages, the chains), the input and processing rates as
    context, and a muted line per stage without a response.
  - **Preset:** the state ("Built in", "Not saved", "Unsaved changes" or "Saved", then "the view
    preset" or "not applied"; "1 field not used" with a warning), the last failed file action
    ("Not saved", "Not deleted", "Not renamed"), and Revert, Save as… (suggests a free name in
    `presets/`; a built-in is saved as a copy), Save and the primary "Apply and recompute"
    (disabled, with the reason as a tooltip, for the view preset itself or a placeholder).

### Response (M12)

The GLM map with a top-channels table, plus the selected channel's model fit and event average.
Contrasts come from protocol labels and groups. Empty state: "Needs events" or "Add a protocol".

## States when information is missing

| Missing | What shows |
|---|---|
| Positions (e.g. LSL) | Signals falls back from Hb to OD with the reason; choose positions in Session; Quality's map comes later |
| Protocol | Raw trigger values; Response off; Classify scores: "Add a protocol in Session to score"; baseline can only be first N s |
| Marker stream | No trigger list; Classify shows what each prediction refers to and its behaviour: "No marker stream: scoring off" |
| Baseline not complete | OD, Hb and filtered are empty; header and Quality say "flags pending"; Classify shows warm-up |
| Bundle check failed | Classify: Now card "Blocked", failed check first, no predictions |

## Changes from the design

- The approved Signals artboard's Firefox-inspired appearance is shared by all tabs; the older
  artboards' warm palette and underlined tabs are superseded. Layout and data colours stay intact.
- Montages come from `montages/*.json` files, not from code (keeps the app data-agnostic).
- Stream rows select without connecting; Connect is explicit because it starts a new session and recording.
- Live freeze belongs to the transport row and holds all analysis tabs; acquisition and Session stay live.
- Session has no "Restart session" button; replay restart and live reconnect use the transport row.
- Quality's montage map comes later (M7 does without).
- Signals has no “Top response” action until M12. Pairs beyond eight draw as thin grey context
  lines. Plots do not pan or zoom; the window control sets the range.
- Quality has no “earlier run” option or exclusion checkbox: flags come from the session baseline,
  and a note explains model imputation. Thresholds are read-only. Cardiac % is shown per wavelength,
  and every channel is listed instead of collapsing a tail.
- The view preset combo lists the built-ins, then the saved presets, then a preset in use that
  is neither (M10.5).
- Pipeline (M10.6): no GLM card (Response, M12), no "Open in TS" box and no note on stage order.
  Optical density has a method combo too. The frequency response compares with the view
  preset's chain, not with Reference, and has no task-frequency line or cardiac band: the app
  knows no task frequency. "+ Add stage" appends, and ↑/↓ move a stage. "Use as view preset"
  applies a preset as saved, "Apply and recompute" the draft as edited.
- Response stays a placeholder tab until M12.
- A message bar at the bottom of the window shows the session's newest message (an icon for
  warnings and errors, the text, the session time); its tooltip lists the 20 newest. Without it a
  refused command or "Could not load bundle …" would be invisible. A source that can't be opened
  shows there too, and the old session keeps running.
- The app opens on the Classify tab.
- Session: the protocol and the baseline rule apply to the running session at once, not on
  restart. Open… starts a new session at once, carrying the protocol, baseline rule, view preset,
  speed and bundle.
- Restart moved from the Session tab ("Restart session") to the transport row, beside pause.
- The transport row's progress bar is a seek bar. At Max speed a seek forward runs on to the end
  once caught up, as Max does; pause first to stay at the target.
- Session: the protocol card's note says a protocol change can move the protocol baseline (the
  design said nothing is recomputed).
- Session: the protocol editor adds a Name field, Revert and Delete next to New, Save and Save
  as…, "+ Add value", "Add unlabelled values", a × per row and an editable value. The design's
  Value column was plain text. Edits apply to the session as soon as they are valid, and Save only
  writes the file.
- Classify: the Checks card lists six bundle checks, not four (Wavelengths and Processing are real
  checks); the failed ones come first. Lag is measured, in ms.
- Classify: the batch-replay footer of the Scores card is dropped; the app has no batch result.
- Classify: under the protocol baseline the window ends only at the next trigger, so until then the
  warm-up shows "about" times from the protocol's baseline duration (or says it waits for the
  next trigger). Before the baseline trigger it says which trigger it waits for.
- Classify: the Now card's subline ("first prediction at 30.5 s", the blocked reason) sits under
  the headline, not beside it, so a long reason can wrap.
- Classify: the strip legend lists the classes in class order (rest, then tapping).
- The bundle name in the Classify sidebar uses the card-title size (13 px), as the type scale has
  no 14 px.

Signals' S01R1 hover at 118.0 s uses the nearest actual sample, 118.016 s, with the protocol
baseline and the causal Reference chain. Its regression values are:

| Pair | HbO µM | HbR µM |
|---|---|---|
| S2_D2 | 0.059 | −0.014 |
| S2_D4 | 0.059 | −0.019 |
| S1_D1 | 0.036 | −0.013 |
| S2_D1 | 0.070 | −0.046 |
| S13_D15 | 0.085 | −0.029 |
| S6_D4 | 0.022 | 0.005 |

These differ slightly from the artboard (for example S2_D2 HbO 0.060 and S6_D4 HbO 0.020).
The artboard came from the prototype; M5.6 found that its OD was already finite during the
baseline, so its filters started earlier. The app retains the specified causal chain and samples
at the nearest acquired time; no adjustment was made to match the drawing. A seek to 141.0 s
includes 551 samples and ends the plotted history at 140.8 s (last sample 140.800 s), whereas
the transport can show the requested 141.0 s. The ten trigger rows and “4 earlier” match the
artboard. Quality at 60 s gives 47/1/0, 78 baseline samples and S3_D3 first at SCI 0.69.
