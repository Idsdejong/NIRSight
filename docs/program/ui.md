# User interface

Current Qt layout, visual tokens and interaction rules. The approved Signals artboard is
the appearance reference: cool dark surfaces, thin violet-to-peach active outlines and
restrained fades. The [design files](../development/design_files/) retain the artboards.
Illustrative numbers below originated in the prototype artboards; the
[reference report](../development/experiments/reference-run.md) owns current regression
numbers and explains the differences. Current behavior takes precedence over the artboards.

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
| `tick` | `#938d9f` | marker ticks on the class strip |
| `plot_band` / `plot_grid` / `plot_zero` | `#2e2b37` / `#34323e` / `#5c5869` | scientific overlays, independent of decorative selection colours |
| `hbo` / `hbr` / `hbt` | `#f8907f` / `#7ab4fe` / `#be9df7` | haemoglobin species in Response (warm, cool, violet from the channel hues) |
| `fill_alpha` | `0.22` | a spread band's opacity over its curve's colour |
| `map_neutral` | `#4a4754` | a map channel below the threshold or without a value |
| `map_positive_low` / `map_positive_high` | `#c4553f` / `#f6d55c` | positive statistic, from the minimum to the maximum (warm) |
| `map_negative_low` / `map_negative_high` | `#3f6fd1` / `#5fd3e6` | negative statistic, from the minimum to the maximum (cool) |
| `good` / `warning` / `bad` | `#0ca30c` / `#fab219` / `#d03b3b` | status only, always with an icon and words |
| `stimulus_bg` / `stimulus_text` / `stimulus_px` | `#000000` / `#ffffff` / 96 | the Experiment tab's cue screen (`QFrame#stimulus`): white words on black, the same for every condition |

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
  button get gradient outlines. Restart, Stop, Discard, cards and chips keep neutral borders.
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
`#8d8996`.

Class identities keep the established `DATA_COLORS` slots: `#3987e5`, `#d95926`, `#199e70`,
`#c98500`, `#d55181`, `#008300`, `#9085e9`, `#e66767`.

- **Pairs (Signals):** a pair keeps its slot while selected; at most 8 get a color.
- **Classes (Classify):** a class whose labels all have role `rest` is neutral `#6b6a64`; other
  classes take slots in the model's class order (rest vs tapping: rest gray, tapping blue).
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
│ ~ fNIRS analyses  [Source File · tapping · sub-01_task-tapping_run-02  96 …]  │
│                   [Markers 8 mapped]                                          │
├ transport row ────────────────────────────────────────────────────────────────┤
│ [❚❚] [↺] [1×|2×|10×|Max]  ━━━━━━━━━━━━━━━━━━━━━━──────── 215.0 / 349.7 s  Playing · backlog 0.0 s │
├ tabs ─────────────────────────────────────────────────────────────────────────┤
│ Session  Signals  Pipeline  Quality  Response  Classify  Experiment           │
├ sidebar (240 px, ┬ main (scrolls) ─────────────────────────────────────────────┤
│ scrolls)         │                                                            │
│ settings for     │ page title + context line                                  │
│ this tab         │ cards                                                      │
└──────────────────┴────────────────────────────────────────────────────────────┘
```

- **Header:**
  - The source chip shows the kind and name (for a recording, the dataset and the recording
    without its suffix), then channels · rate · where markers come from ("markers from file",
    "markers from marker stream", "no marker stream").
  - The markers chip shows how many values the marker map names ("8 mapped") or "none". The view
    preset is chosen in Pipeline only.
- **Transport row:**
  - File: pause, restart, the speed segments, the seek bar, "t / length s", and the state with
    the backlog ("Seeking to 215.0 s · backlog 3.0 s" while a seek catches up).
  - Restart is an icon button like pause, 8 px from it, with a circular arrow and the tooltip
    "Restart: replay this file from the start with the current settings". It starts a new session
    on the same file at the current speed, carrying the marker map, baseline rule, view preset and
    model; it works after the replay has finished or failed too.
  - The seek bar is the progress bar made draggable (file replays only). On hover the track grows
    to 8 px and a 12 px handle shows the position. Dragging previews the target in the position
    label ("→ 120.0 / 349.7 s"); the seek starts on release, Esc cancels. A click seeks to where
    it lands; with focus, ← and → move 10 s. Forward, the running session processes every sample
    up to the target fast, and a muted tick marks the target until it is reached. Back, a new
    session replays the file up to the target at the current speed and pause state, so nothing
    after it is known; the window shows a wait cursor meanwhile.
  - LSL: the freeze/resume icon button, **Stop** and **Discard**; received rate, clock offset
    and backlog; "No data for 7.2 s" with a warning while stalled; "Frozen at 141.0 s · receiving
    …" while frozen; "Failed: OSError: disk full" with a cross when a capture write failed (the
    run stopped). Freeze holds every analysis tab's snapshot; Session, the header and messages stay
    live. The play tooltip is "Resume the live display". Opening another source unfreezes.
  - Stop ("close the stream and finalize the capture into its recording, then open it") opens the
    finalized recording at its end; a failed finalization says so in the message bar ("…; the
    capture stays in sourcedata/nirsight"). Discard ("close the stream and delete the capture;
    its run stays free") says "Capture of … discarded". Both stay enabled after a failed run and
    are off once the capture has ended. Opening another source or closing the window while
    capturing counts as Stop. The current mne-lsl version pauses 0.5 s per inlet when opening;
    Connect therefore shows the wait cursor for about one second. Live updates remain under the
    50 ms target outside deliberate opening.
  - Capture: "Capturing 05:12 · 1 220 samples · 10 markers · sub-01_task-motor_run-03", or
    "Capture ended".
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
| Plot | generic `PlotView` rendered by pyqtgraph: `bg_card`, muted axes without SI prefixes, faint horizontal grid, zero line, antialiased series (Signals: 2.5 px coloured traces, 1.25 px context; other plots default to 2 px), peak downsampling, clipped visible data, linked x axes and fixed window; y fits the visible data, or with a `y_scope` (Signals) only grows while the scope holds; bands and marker marks ignore y bounds |
| Legend | shared swatches, series bars and gradients; used by Classify and Signals |
| Pair list | filter, compact All/None over matching pairs, checkable 32 px mono rows with a faint checked-row fade and filled/outline swatches |
| Hover box | floating nearest-sample table for coloured pairs, synchronized dashed crosshairs and 9 px dots with a 2 px card-colour ring |
| Class strip | custom `QWidget.paintEvent` (see Classify) |

A widget gets data only through `update_view(view)`, where `view` is a frozen view model from
`app/views/`. It sends user actions as commands through a `submit` callable it was given.

## Text conventions

- A marker name always appears with its raw value: `3 · thumb`, `2 · rest`. Panels that show
  names say where they come from: "names from the marker map". An unmapped value shows alone.
- Times: seconds with one decimal and a unit (`215.0 s`). Probabilities: two decimals (`P 1.00`).
  Counts as "16 of 19".
- An unknown value shows `–`, never a made-up number and never `0`.
- Explain once, in muted text, why something is off or empty ("No markers: scoring off").

## Tabs

Every tab is implemented. Milestone identifiers below refer to the
[development roadmap](../development/roadmap.md).

### Classify (M6.2)

One model at a time. The view below is for a run with markers; "Classify without markers"
follows. Built from `app/views/classify/` (one view module per card) and `app/tabs/classify/` (one
widget module per card).

**Sidebar "Model":**
- A combo of the dataset's models (the recording's, or a live stream's capture's;
  `derivatives/nirsight/models/*.json`, listed again each time it opens) with None first; choosing one sends `LoadModel`, None stops a running model. Off for
  a source in no dataset. Then the model name, or "No model loaded".
- A definition list: classes with their labels (`rest ← rest`, `tapping ← thumb, index, …`),
  trained on (a line per recording: "sport2 sub-Sub5 task-Motor run-01, 35.5–250.0 s", or "–"),
  window and step, label delay, algorithm, preset.
- Stop, and the state ("Running", "Between trials", "Blocked: …").
- **Predict:** a segmented switch "During trials | Always" (`SetPredictAlways`), with a muted line
  on what it means. During trials (the default) predicts only while a trial's marker is in force,
  and every window without markers; Always predicts every window, for a live test without an
  experiment running. Scores count trials either way. It lasts for the session, also for a model
  loaded later. With Always, a connected robotic hand taps the predicted class's fingers
  ([robotic hand](specification.md#robotic-hand)); the message bar says when the hand connects or
  is lost.
- Muted text: "One model at a time, from the dataset's derivatives/nirsight/models. Models are
  fitted outside the program for now."
- A Scoring note: the markers, named by the marker map, and the expected-class rule: the class of
  the marker in force, every score timed from its onset. "Markers are never model input."

**Main**, top to bottom:

1. **Title:** "Live classification" and the context line "sub-01_task-tapping_run-02_nirs.snirf
   at 215.0 s · model trained on finger-tapping-2025 sub-01 task-tapping run-01" (without
   training data, no "model trained on").
2. **Now** card:
   - The predicted class in 30 px with its color swatch, `P 1.00` and `since 214.0 s`.
   - **Expected:** the class, with "marker 7 · little at 209.9 s", and a status icon
     with "matches" or "differs".
   - **Predicting:** "every 1 s since 30.5 s · after the baseline (0.0–20.0 s) and the first 10 s
     window"; on a recording the model was trained on, "every 1 s since 260.5 s · after the time
     trained on and a 10 s window". With markers it reads "every 1 s during trials since 30.5 s".
   - **Warm-up state:** "Warming up", "first prediction at 30.5 s", a progress bar towards it,
     "Baseline 12.0 of 20.0 s · baseline markers, 1 · initial rest", "First window fills from
     20.5 to 30.5 s". Under the baseline-markers rule, before the baseline ends: "first prediction
     once the baseline ends at the next other marker", without a time estimate. On a recording
     the model was trained on, the first prediction and the first window come after the time
     trained on ("first prediction at 260.5 s", "First window fills from 250.5 to 260.5 s"), and
     the note reads "The model was trained on this recording: no prediction until a 10 s window
     after the time trained on is full."
   - **Waiting state** (the baseline became unknown after predictions began): "Waiting for the
     baseline", why ("no marker has the baseline role: map one in Session, or use first N s"),
     "Last prediction
     tapping P 1.00 at 212.0 s · 186 predictions", and the note "The baseline window is unknown,
     so nothing is predicted; earlier predictions and scores stay." The sidebar state reads
     "Waiting for the baseline".
   - **Between trials** (with markers, past the warm-up, and the marker in force is in no class):
     "Between trials", "marker 2 · rest at 305.0 s is in no class; predicts again at the next
     trial" (or why no marker name matches the model's labels), "Last prediction tapping P 0.83
     at 302.5 s · 186 predictions", and the note "The model predicts only during trials, the
     windows it was trained on." The sidebar state reads "Between trials"; the strip has no cells
     there.
3. **Checks** card:
   - One status line per model check, with a check, a warning or a cross: "Channels 48 of 48
     matched", "Rate 3.91 Hz, as trained", "Baseline rule baseline markers, as trained", "Preset
     Reference, as trained", "Processing rate the source rate, as trained", "Training data not
     trained on this recording" (or "trained on 35.5–250.0 s; predicts after it"); a warning such
     as "Preset Mine is shown; trained with Reference".
   - Then "Bad channels none in use · flags from the baseline", and a warning line per check
     channel ("To check S3_D3 · SCI 0.80, kept").
   - Lag in ms and backlog in s.
   - Muted note: "A failed model check stops the run; a warning means the run differs from
     training, which may weaken the result. A bad channel is filled from training statistics,
     which weakens it too."
   - Failed checks come first, then warnings, then the passed ones. When blocked, the Now card
     says "Blocked".
4. **Last 2 minutes** card: the class strip.
   - Title: "Last 2 minutes · one cell per second". A legend gives the
     class swatches and "differs from expected".
   - Rows: **Markers** (a tick and `value · name` at each onset), **Predicted** (26 px), **Differs**
     (6 px), **Expected** (26 px; the class of the marker in force at the cell's end; empty `bg_track` where no marker's name is in a class).
   - Each cell is 1 s, separated by a 1 px `bg_card` gap. The label column is 90 px and the cells
     fill the remaining width. Axis labels every 20 s; a "now" line and "now 215 s" at the right.
   - Under it: "Prediction changed 6 times · differs from expected in 35 of 120 s".
   - Geometry is a pure function in the view model (cells → rectangles), tested without Qt.
5. **Scores so far** card ("up to 215.0 s"):
   - Three tiles:
     - "0.75 chance 0.50 / balanced accuracy / mean over t = 1–10 s since onset, up to 19 trials",
       the objective experiments select by, so the app and a paper show one number;
     - "16 of 19 / blocks right / mean P(expected) over the block > 0.5";
     - "5.0 s / median switch delay / from marker, over the 13 blocks that switched".
   - **Confusion** table, pooled from the trial-locked predictions over t = 1–10 s: rows are the
     expected class, then a recall column.
   - **Completed blocks**, newest first: onset, marker name, expected, predicted, mean P(expected),
     switched after. Wrong blocks are highlighted; six rows, then "13 earlier blocks".
   - **Since onset:** the balanced accuracy against the time since a trial's onset (−5 … 15 s), on
     a fixed 0–1 axis with chance dashed. A trial is scored only while it runs, so the curve is
     empty before 0 s and after the trials' length. A muted note gives the most trials any time has.
   - When scoring is off the card holds one muted line saying why.
   - **Behaviour** follows, with or without scores (see below).

### Classify without markers (M6.3)

Designed in planning, no artboard. When scoring is off (no markers, or none whose name is one of
the model's labels) the layout stays the same; what changes:

- **Strip rows:**
  - **Markers:** ticks if there are markers (raw values when unmapped), else "no marker
    stream".
  - **Predicted** (26 px).
  - **Confidence** (6 px): P(predicted) shaded from `bg_track` at chance (1/k) to `text_secondary`
    at 1.00, linear and clipped.
- **Legend:** the class swatches and a "confidence, chance → P 1.00" gradient.
- **Under the strip:** "Prediction changed 6 times · mean P 0.93 · uncertain 4 of 120 s".
- **Now card:** the Expected line becomes "– ⟨why scoring is off⟩".
- **Scores so far:** the line saying why scoring is off, then **Behaviour** (which also follows the
  blocks table when scoring is on): three tiles (switches per minute over N predictions, median
  hold over N completed holds, uncertain share "P(predicted) < 0.60") and a table with a row per
  class (swatch and name, share, mean P when predicted, median hold). Numbers only: no stuck or
  flicker warnings.

### Session (M6.4 file, M8.2 LSL)

Built from `app/views/session/` (the sidebar, `markers` with the `draft`, `baseline`) and
`app/tabs/session/` (sidebar, Markers card and editor, `MarkersEditing`, the New dataset and
import dialogs with their `TargetFields`, the other cards). `SessionInputs` contains the source,
the marker-map draft, discovery and choices, and the datasets with the chosen one's recordings
(M13.11, through `session.dataset`). The import form's view model is
`app/views/session/import_form.py` (M13.12).

- **Sidebar:**
  - Source: enabled File | LSL stream segments.
  - For both kinds: "Dataset", a combo of the datasets under `data/bids` (the open recording's
    or capture's chosen), and **New dataset…** (a dialog with a name and a task; an invalid one
    shows why and stays open). A stream is captured into the chosen dataset.
  - For a file: the path of the open recording; "Recordings", the chosen dataset's recordings
    (`sub-01_task-motor_run-01`, mono), the open one selected; **Open**, enabled while one is
    selected (a double click also opens); and **Open file…** (`.nirs`, `.snirf`, starting in
    `data`). Without any dataset a note says New dataset… makes one. Choosing a dataset only lists its recordings; Open starts the session.
    Before anything is open, the combo says "Choose a dataset", none is chosen, a note says
    "Nothing is open: choose a dataset and a recording, then Open, or Open file….", and the
    cards are hidden. Open file…
    opens a recording of a dataset under `data/bids` and shows the import dialog for any other
    file; a file it can't read is reported in the message bar.
  - **Import dialog** ("Import recording"): the file (read-only, mono); "Dataset", a combo with
    **New dataset…** beside it; then the new recording's fields, shared with the stream capture:
    - Subject (placeholder `01`) and Run (1 to 99, the next free run for that subject and task
      until changed; choosing another dataset or subject goes back to it).
    - Age ("not set" at 0, in years) with a muted note: "Optional; written to participants.tsv",
      or, for a participant with a row, the field off and "From participants.tsv: 30 years".
    - Positions: "From sub-01's optodes.tsv", "From the file; written as the subject's
      optodes.tsv", or, with neither, "None: set them in Session once open" (the Positions card;
      M12.7 removed the form's optode-file row).
    - Recording: `sub-01_task-motor_run-03` (mono), and in the warning color what is missing:
      "Choose a dataset", "Enter a subject label", "A subject label has only letters and digits
      (BIDS)", the dataset's read error, or "Run 02 of sub-01 exists; run 03 is free".
    - A muted note on what Import does, then Cancel and **Import**, enabled while nothing is
      missing. Import runs `session.dataset.import_file` and opens the new recording; an error
      (an existing recording, an unreadable file) shows in the message bar.
  - For LSL: the marker-stream choice (the Experiment tab's triggers, same host, pick from the
    table, none). The Experiment tab's triggers are the default for a dataset with run designs,
    same host for one without, until the user picks one; choosing them opens the trigger stream
    named in `stimulus.json`, and Connect reads it without a discovery.
  - "What the source provides": channels ("96 · 48 pairs at 760 and 850 nm"), for a stream the
    columns ignored when present ("97 stream columns that are not raw wavelengths"), rate, length,
    positions ("48 pairs", or "none: no Hb"), participant age ("30 years" or "unknown"), markers
    ("21 so far, values 1, 3, 2", "none yet" or "no marker stream").
- **Main:** the Markers card beside a column of the other cards from 920 px, stacked below.
  - LSL: a Streams card above the cards row, with Discover and a selectable table (Used as, Name,
    Type, Host, Channels, Rate). Discovery runs off the GUI thread, the first time LSL is chosen,
    and again on Discover. Context says "Discovering?", the number found, or the error. Selecting
    a regular row chooses data; in Pick mode an irregular row chooses markers. It never opens a
    source. The program's trigger stream is "Marker stream · this program" when listed. Below the
    table, the new recording's fields, as in the import dialog (subject, run, age, where
    positions come from, the recording's name and what is missing), then a muted note and
    **Connect**, enabled once a data stream (in Pick mode a marker stream, with the Experiment
    tab's triggers an open trigger stream) is chosen
    and the recording can be made. Connect starts a new session that captures the stream into
    that recording (`LslSpec` with its path and the age for a new participant); the run moves on
    to the next free one. A stream without positions gets them on the Positions card.
  - **Markers** ("Names and roles for marker values"; M13.7): the marker map is edited here, and
    there are no files or file buttons.
    - With a cross, while the draft isn't a valid map: "Not applied: 2 problems · the session keeps
      the last valid map".
    - The editor: Value, Name and Role (a combo) inputs, 30 px high (the value in mono), and a ×
      per row. "+ Add value" adds the next whole number; "Add unmapped values 9, rest" adds the
      marker values seen that have no row ("marker 9", role ignore). Below: one line per problem
      ("Row 2 Value 3 is used twice"), "Unmapped values: none" and the note.
    - A finished edit (Enter, leaving the cell, a role chosen, a row added or removed) applies to
      the session at once when the draft is a valid map (`SetMarkers`); a wrong cell gets a `bad`
      border and its problem as a tooltip, and nothing is sent. A valid draft follows the session's
      map; nothing is ever unsaved, so closing never asks.
  - **Baseline:** "Baseline markers (1 · initial rest): 0.0–20.0 s" (or why it can't be used: "no
    marker has the baseline role", "needs markers, and this source has no marker stream") or "First
    N s after start" with N.
  - **Method settings:** "Processing sample rate" (Hz, six decimals, "source's 10.1725 Hz" at 0),
    sent when editing ends (`SetProcessingSampleRate`). A restart icon next to it resets it to the
    source's ("Reset to the source's rate (10.1725 Hz)"), enabled while a rate is set. The note
    says the per-sample methods count samples at the rate and a change recomputes the history.
    The participant's age is a fact of the recording (`participants.tsv`), shown in the sidebar.
  - **Positions** (M12.7), below the cards row, for any source of a dataset recording, file or
    stream (`app/views/session/positions.py`, `app/tabs/session/positions_card.py`):
    - Where they come from: "From sub-01's optodes.tsv · 3D, in mm", "From the source; saving
      writes them as the subject's optodes.tsv", or "None: Hb is unavailable. From file… sets
      them, e.g. a preset in data/montages"; in the warning colour, "No positions for S3_D4, …"
      when they miss pairs.
    - The montage map (as on Response) with each channel in `CONTEXT_SERIES` grey and labelled
      with its distance in mm; hover shows "S1_D1 · 30.0 mm".
    - A muted note (positions belong to the subject; saving recomputes Hb at once, also during a
      capture) and **From file…**: a picker for `*optodes.tsv`, starting in `data/montages/`
      (created when missing). The file is checked first: one that misses pairs, numbers its
      optodes with gaps, or has no `coordsystem.json` with its units is refused in the message bar
      ("Could not use x_optodes.tsv: x_optodes.tsv has no positions for S2_D2, …") and nothing is
      written. When the subject has positions, a question asks first: "Replaces sub-01's
      positions, used by its 3 runs. Go ahead?". Then the files are copied as the subject's
      (`session.dataset.save_positions`) and `SetPositions` recomputes the session.
    - **Edit on map…** (M12.8; off without positions, with "Start from a file: the editor needs a
      layout"): the dialog "Positions of sub-01" (`app/views/session/positions_editor.py`,
      `app/tabs/session/positions_editor.py`).
      - The map with each channel's distance, and beside it a table (Channel, Distance (mm),
        Changed from; scrolls beyond 13 rows; footer "3 of 48 changed · median 32.2 mm").
      - A click on a channel, on the map or in the table, chooses it (outlined, in `focus`): its
        distance field (mm) and "Move source | Move detector", defaulting to the end with fewer
        other channels (the detector on a tie).
      - Typing previews: the moved optode's other channels are highlighted, labelled
        "old → new", and a line says "Moves D3: S3_D3 28.9 → 35.0 mm; S1_D3 25.9 → 25.7 mm".
        Enter or Apply puts it in the draft; Enter never saves.
      - "Median N mm" with **Scale all**: each patch scales about its centroid so its median
        channel distance is N.
      - In the warning colour, distances outside 10–50 mm: "Outside 10–50 mm: S1_D1 55.0 (saved
        anyway)".
      - Reset (back to the positions opened), Cancel and **Save** (both off while nothing
        changed). Save asks the same question as From file…, then saves the positions in mm as the
        subject's and sends `SetPositions`.
### Signals (M7.1–M7.2)

- **Sidebar:**
  - Signal: raw intensity, optical density, hemoglobin (µM), filtered by preset.
  - Show: HbO, HbR, HbT (or the wavelengths).
  - Pairs: a filter box, All and None, and a list with color swatches. "Up to 8 pairs get a
    colour; a pair keeps its colour while selected; more draw as grey context lines."
    Six pairs are chosen on the first snapshot. A new source restricts the selection, defaulting
    again if it loses every selected pair; an intentional None stays empty. This app-only
    selection is shared with Quality and Response.
- **Main:**
  - One pyqtgraph panel per measure, sharing the x axis ("Seconds since the session's first
    sample").
  - Task-role blocks are shaded in a faint neutral band; each lasts until the next marker, and the
    newest until the newest sample.
  - Window: 10, 30, 60, 120 s or the whole run. While data arrive, the window glides at the
    data's rate between snapshots (`views/signals/scroll.py`) instead of jumping a sample at a
    time. A frame timer redraws only when the window moved at least a pixel, at most every 16 ms
    and at least three times a frame's drawing time apart, so input keeps most of the GUI thread.
    The window runs about 1.5 data steps behind the newest sample (0.4 s at 3.9 Hz,
    at most 1 s) so the curves reach the right edge. It never passes the newest sample, shows it
    once the data pause or end, and jumps on a seek or restart.
  - The y axis only grows as data arrive; it starts over when the signal, measure, pairs,
    window, baseline, preset or source changes, or the run restarts.
  - Hover shows the nearest sample's time, marker value and name, and the coloured
    pairs' values across all shown measures. Crosshairs and ringed dots are synchronized across
    panels, and refresh under a stationary cursor as the window advances. NaN is “–”.
  - The caption names the unit, baseline, preset when filtered, and exact displayed time window.
    Hb falls back to OD without positions, keeping the Hb choice and explaining its unavailability.
    Pending OD/Hb explains when the baseline will finish. Paused unchanged data skip redraws.
- **Markers** card: “Values from the file · names from the marker map · newest first”, or the
  marker stream's name and “no marker map”. The newest ten rows retain raw values alongside names,
  with an earlier count; no marker stream and no markers yet have explicit empty states.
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

Built from `app/views/pipeline/` (`draft`, `sidebar`, `stages`, `frequency_response`) and
`app/tabs/pipeline/` (`PresetEditing`, the sidebar, the stage card). There are no preset files
(M13.5).

- **The draft** starts as the session's view preset. Nothing reaches the session until "Apply and
  recompute" (`SetViewPreset`), which recomputes the history. Revert goes back to the view preset.
  The first edit that changes a built-in's stages names it "<name> (edited)".
- **Sidebar:** "Start from" lists the built-in presets (Reference, TS-inspired, Sweep preset), each with a muted
  detail ("3 stages · view preset", "1 unverified"); the one the draft equals is outlined.
  Choosing one replaces the draft. A note says that applying recomputes the history. The design's "Open in TS" box is dropped: the exports answered its questions, and each stage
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
    context, and a muted line per stage without a response. Under the plot, a table gives the group
    delay of each stage and of the preset, at 0.1 Hz and over 0.01–0.2 Hz: what the preset costs in
    time. A stage without a response shows `–`, and so does the preset, with a muted line saying
    so and what the other stages add up to.
  - **Preset:** the state ("Draft · the view preset" or "not applied"; "1 field not used" with a
    warning), the last refused edit ("Not changed"), Revert (while the draft differs from the view
    preset or has fields typed wrong) and the primary "Apply and recompute" (disabled, with the
    reason as a tooltip, for the view preset itself or a placeholder).

### Response (M12.2, M12.5, M12.6)

Built from `app/views/response/` (`choice`, `averages`, `channels`, `statistics`),
`app/views/montage.py` (the map's layout), `app/widgets/montage_map.py` and
`app/tabs/response/`. The event averages come from `core/epochs.py`, the GLM from the snapshot
(M12.3); its weights, pages and settings are session settings, sent as `SetResponse` and saved
in `nirsight.json` ([M12 plan](../development/plans/response.md)).

**Sidebar "Map":** the statistic (Beta, t-Test, Ch.-Corr., Anti-Corr.; default t-Test), the
measure (HbO, HbR, HbT), the minimum and maximum (remembered per statistic; defaults Beta 0.1–1,
t 2–8, correlations 0.3–1; the maximum always stays larger), and t's correction (None, p < α,
Bonferroni, FDR) with its α (q for FDR, default 0.05). A correction sets t's minimum, so the
minimum field is off then; for the other statistics the correction is off.

**Sidebar "Conditions":** like TS's contrasts table, a row per condition: a show box (its event
average; task conditions on, rest values off by default) and its weight on the page shown, a
button that cycles `+`, `−` and `off`; rest values say "rest" (the GLM's baseline). Then "‹ Page
1 of 2 ›", "Add page" (every condition at +), "Remove" (the last page stays) and "Conjunction"
(t's minimum over the pages; off with one page). Until the first edit there is one page with
every condition at +; once written out, a condition first seen later is off on the pages there
are. The weights are shown at once, before the session carries them out.

**Sidebar "Event average":** pre-onset window and full window in s (defaults 10 and 30, as in
TS; the full window always stays longer), the band (SD, SE or None), "Earlier trials" and "HbT".
These, the show boxes, the page shown, conjunction and the map's choices are GUI-only.

**Sidebar "GLM":** "Linear trend", "High-pass" with its cutoff (Hz) and the expected run length
(s), "Refit every" (s) and "Serial correlation (AR)" (defaults: TS's export settings). A change
refits; a weight only re-tests the latest fit.

**Main:**
- Title "Response" and the context: "at 215.0 s · filtered Hb (preset Reference) · ROI 6 pairs ·
  names from the marker map".
- **Event averages** card: one panel per condition (two per row from 760 px), titled
  `3 · thumb · 7 trials` (`· live` while a trial runs). A condition is a marker value with the
  task role, or an unmapped value once seen.
  - Signal: the view preset's filtered Hb, else Hb. Per trial, the ROI's mean per species,
    corrected by its mean over the pre-onset window.
  - HbO and HbR (and HbT when chosen) as the mean over the counted trials with the band, which
    shows from 3 trials on. The live trial is drawn lighter and bolder up to the newest sample;
    between trials the last counted one stays highlighted. Earlier trials are thin faint lines.
  - Every panel shares one y range; x runs from −pre to the window's end, with an "onset" line.
  - A muted line counts trials that never count: "Not counted: 1 with missing values" (a window
    starting in the baseline, where Hb has no value yet) or "before the first sample".
- A row of the **Map** card (3 parts) and the **Channels** card (2 parts), stacked below 820 px.
  - Map: a muted line on what it shows ("t-Test · page 1", or why there are no values: "Waiting
    for the first fit"); each patch of connected optodes on its own plane seen from outside the
    head, superior up, patches left to right; channels as thick segments in the statistic's
    colour, ROI channels outlined in `text`; sources as filled dots, detectors as rings, both
    labelled. Hover shows "S1_D1 · HbO t-Test 3.55". The legend: negative (cool), below
    (`map_neutral`) and positive (warm) with the threshold, e.g. "HbO |t| ≥ 3.12 · FDR q 0.05" or
    "HbO no channel passes FDR q 0.05". Without positions: "Needs optode positions: set them in
    Session".
  - Channels: a row per pair of the signal, with its selection swatch, "in ROI", then the
    statistic per measure (HbO, HbR, HbT; mono, right-aligned) with a swatch of its map colour
    when it passes. It shows 10 rows and scrolls. The footer counts the ROI ("6 of 20 in the
    ROI").
  - A click on a channel in either card, or Enter on a row, toggles the pair in the selection
    shared with Signals and Quality; the selected pairs are the ROI.
- **Empty states**, in order: "Waiting for data"; "Needs optode positions for Hb: …" with "Set
  them in Session"; "Needs markers: …"; "No task markers: give a marker value the task role in
  Session" with "Set them in Session"; "Waiting for the baseline: …". Without ROI pairs each panel
  says "Select channels in the Channels table".

### Experiment (M14)

Built from `app/views/experiment.py` and `app/tabs/experiment/` (the sidebar, the setup and
operator pages, the cue panel, the dataset's designs and the run player). The tab doesn't freeze
and works without a session. Behaviour and timing: [specification](specification.md#stimulus);
files: [formats](formats.md#file-formats).

- **Sidebar:**
  - Dataset: a combo of the datasets; it follows the open source's dataset.
  - Design: the dataset's designs, a mono summary with the trial order ("49 steps · 11:08 ·
    shuffled rounds"; "listed order", "all trials shuffled") and **Reload designs**
    (reads `stimulus.json` again; there is no editor).
  - Draw: Seed, Run and Runs in session; **Next balanced seed** (off for a listed order) and a
    muted line: "Balanced: all 30 pairs of conditions occur in runs 1–3 of seed 10" or "Not
    balanced: 2 of 30 pairs never occur …" (30 pairs for six conditions in rounds, 36 for a
    shuffle that allows a repeat; [formats](formats.md#file-formats)).
  - Show cues on: "This tab" or a monitor ("Monitor 2: DISPLAY2 · 1920×1080", Qt's screen name).
  - Trigger stream: the name (from `stimulus.json`, read-only; it opens once the dataset has run
    designs, with no button), a status line ("closed"; "closed: <why it couldn't open>" with a
    cross; "open · no reader yet" with a warning; "open · a reader is connected" with a check),
    the test value (1–255) and **Send test trigger**, off while a capture runs with "No test while
    a capture runs: an unmapped marker would end the baseline."
  - Recording, from the session and never typed again: without a capture one warning, "No
    capture is running: the triggers go out but are not recorded here" (a dry run still starts);
    with one, "Capture sub-01_task-tapping_run-03" and "the session reads Trigger", or "The
    session is not reading the trigger stream" with a cross. A muted note says subject and run
    are set on Session.
- **Main:** the title "Experiment" with "cue words from the marker map", the primary **Start**
  with "Countdown" and a seconds box beside it (0–600 s, 0 by default: the run starts at once), and
  a muted line on why it is off ("Choose a dataset.", the designs' or the draw's error, "name
  condition 9 in the marker map (Session)", "the trigger stream is closed", or "the capture is
  not reading the trigger stream Trigger. Discard it on the Session tab, then Connect again with
  markers set to the Experiment tab's triggers.") or "Esc on the cue screen stops the run, or
  cancels its countdown."; after
  a run, "Last run completed: 49 of 49 triggers sent · log … · the
  session received 49 of 49"; then the **Order** card: Onset (s), Marker (`3 · thumb`), Screen
  (`THUMB` bold, a phase's text such as `INITIAL REST`, or `+`) and Seconds per step, the summary
  as context.
- **Countdown.** With a countdown, Start shows the cue screen with the whole seconds left ("5",
  "4", …); on a monitor the tab shows "Starts in 5 s · no trigger sent yet". Nothing is sent or
  logged until the run starts; Esc and Stop cancel it at once and return to the setup.
- **During a run** the setup is hidden. In the tab, the cue screen fills it: `QFrame#stimulus`,
  one centred label at `stimulus_px`, no cursor. On a monitor, the cue screen is a full-screen
  window there, and the tab shows "Running", a mono line ("Step 12 of 49 · 2:31 of 11:08 · last
  trigger 3 · thumb", once a second) and **Stop**. Esc on the cue screen and Stop ask "Stop the run
  now? Its log will say it was aborted." The run's end returns to the setup.

## States when information is missing

| Missing | What shows |
|---|---|
| Positions (e.g. LSL) | Signals falls back from Hb to OD with the reason; Response says "Needs optode positions for Hb" and links to Session; Quality's map comes later |
| Marker map | Raw marker values; no task shading; Classify scores only markers already named like a class label, else "No marker name matches the model's labels (…): scoring off; …"; baseline can only be first N s |
| Markers | No marker list; Classify shows what each prediction refers to and its behaviour: "No markers: scoring off" |
| Baseline not complete | OD, Hb and filtered are empty; header and Quality say "flags pending"; Classify shows warm-up |
| Model check failed | Classify: Now card "Blocked", failed check first, no predictions |
| A session (at start) | The app opens on Session with no dataset chosen and its cards hidden; the header chips are empty and the other tabs stay empty until a source is opened |
