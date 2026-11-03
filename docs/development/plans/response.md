# Response and positions plan (M12)

* **Status:** Re-planned with the user on 2026-11-03, after M13. M12.0–M12.8 done: the event
  averages, the GLM engine on the snapshot and its TS comparison, the map and its statistics,
  the contrasts and GLM settings, the Positions card with From file and Edit on map. Open: TS's
  HbR sign and beta scale (the GLM stays unverified). Tasks:
  [M12](implementation.md#m12-response-tab-and-positions).
* **Replaces** the pre-M13 plan, which modelled protocols, configured durations and groups (all
  removed in M13) and put the map's GLM next to a single selected channel.
* **Turbo-Satori:** where Response follows TS, the evidence and the open questions are in
  [TS replication](../turbosatori/replication.md#response-m12). Nothing TS-dependent is guessed:
  open points are settled from the exports or asked (M12.4).

## Goals

1. **Response** answers "where and how strongly does the task show up?" while data arrive: an event
   average per condition, a statistics map and channel table as TS offers them, and a region of
   interest (ROI) the user builds by switching channels on and off.
2. **Positions** get one place for file replays and LSL streams alike: choose a montage from a
   preset or file, or correct channel distances on the map. Hb follows at once.

## Decisions

| Topic | Decision |
|---|---|
| Event average | Mean ± SD of the completed trials, with the live trial drawn over it as it arrives. SD, not SE: the band then shows where a single trial usually falls, which is what the live trial is compared with. |
| Conditions | Small multiples: one panel per condition, shared axes, HbO and HbR in the same panel. Not all conditions overlaid. |
| Channels | The selected pairs are pooled into one ROI curve per chromophore. Selecting is done on the map or in the channel table. |
| Map statistic | What TS offers: Beta, t-Test, Ch.-Corr. and Anti-Corr.; HbO, HbR or HbT; a min/max threshold; uncorrected p, Bonferroni or FDR for t; contrasts with +/−/off weights, contrast pages and conjunction. |
| Map location | Response, for selecting and showing. Editing positions is on Session, so each tab keeps one purpose. One map widget serves both (and Quality later). |
| Positions | One Positions card in Session, for files and streams: the map, **From file…** (opens in the preset folder `data/montages/`) and **Edit on map…**. The import and Connect forms stop asking for an optode file. |
| Editing | Type a channel's distance in mm; no dragging. The chosen end moves along the channel line. Positions stay the single truth (BIDS, MNE), so that optode's other channels change too, previewed before saving. "Scale all to N mm" fits a preset to a head. |
| Applying | Saving positions recomputes the running session (`SetPositions`), also during a capture, so a stream connected without positions gets Hb. |

## Response tab

### Layout

- **Sidebar** (scrolls):
  - Statistic: Beta, t-Test, Ch.-Corr., Anti-Corr.
  - Chromophore: HbO, HbR, HbT.
  - Threshold: min and max, remembered per statistic.
  - Correction (t-Test only): none, p < α, Bonferroni α, FDR q.
  - **Conditions** table, like TS's contrasts table: per condition a show box (its panel in the
    event averages) and a weight that cycles +, −, off on click. Below it the contrast page
    ("‹ 1 of 2 ›", add, remove) and **Conjunction**.
  - Event average: pre-onset window and full window in s, band (SD, SE, none), earlier trials as
    faint lines, HbT.
  - GLM: linear confound, high-pass confound (cutoff, expected run length), serial correlation,
    refit every N s.
- **Main:**
  - Title "Response" and the context line: "S01R2 at 215.0 s · ROI 6 pairs · names from the marker
    map".
  - A row of the **Map** card (colour legend for the statistic and threshold) and the **Channels**
    card: a table with the ROI toggle and swatch, the pair, then the statistic for HbO, HbR and HbT,
    cells coloured as on the map. A click on a channel in either card toggles it in the shared pair
    selection (`SharedPairs`, also used by Signals and Quality).
  - The **Event averages** card: one panel per shown condition, titled `3 · thumb · 7 trials`.
- Display choices (statistic, chromophore, thresholds, correction, event-average window and band)
  are GUI-only, like Signals' choices. GLM settings and contrasts are session settings (below).

### Conditions

- A marker value with role `task` is a condition, and so is an unmapped value once seen (shown
  raw). Each gets a GLM predictor, a weight and a panel.
- `rest` and `baseline` are the GLM's implicit baseline: no predictor and no weight. Rest's event
  average can still be shown, off by default, as a control.
- `ignore` is left out.
- Order: marker-map order, then unmapped values by value.

### Event averages

Computed in the app's views from the snapshot, by a pure `core/epochs.py`. It lives in `core`
because the ROI is GUI-only state and `app` may import only `core` and `session`.

- **Signal:** the view preset's filtered Hb (`filtered` tap), else `hb`, so the averages show what
  Signals shows.
- **Trials:** one per marker of the condition. The window runs from `onset − pre` to
  `onset − pre + full` (defaults 10 and 30 s, TS's), aligned to the nearest sample.
- **Baseline:** each trial minus its mean over the pre-onset window, per channel.
- **Complete:** a trial counts once data cover its window without NaN. Others are counted as
  excluded with the reason ("2 before the baseline ended").
- **ROI:** per trial, the mean over the selected pairs per chromophore; then the mean and SD
  (ddof 1) or SE over trials. The band shows from 3 trials on.
- **Live trial:** the newest onset whose window is not yet complete, drawn up to the newest
  sample, bold. Between trials the last completed one stays highlighted.
- **Earlier trials** (optional): thin faint lines.
- **Plot:** `PlotView` gains `fills` (x, lower, upper, colour) for the band and an optional fixed
  `y_range`, so the panels share a scale. HbO, HbR and HbT get theme tokens.
- **Cost:** memoised on the tap's identity and length, the markers' identity, the window and the
  ROI; trials × samples × pairs is small enough to recompute.

### GLM

`analysis/response/` (`hrf`, `design`, `ar`, `glm`, `tracker`). Status unverified until the TS
comparison (M12.4).

- **Predictors:** one per condition: the block-rule boxcar (`core/events.blocks`) convolved with a
  two-gamma HRF. A condition gets its column once it has an onset; its betas are NaN until
  estimable (no rank-deficient fits).
- **Confounds:** a constant, a linear trend and a high-pass sine/cosine set defined over the
  expected run length, so the columns don't change as data arrive. TS's export settings: linear on,
  high-pass cutoff 0.006 Hz, expected run length 600 s.
- **Serial correlation:** per channel, an AR(p) model of the OLS residuals with the order chosen
  by BIC and fitted with Burg's method; data and design prewhitened, then refitted. t and p
  two-sided.
- **Input:** the view preset's filtered Hb. TS's GLM results change with its Hb filters (see the
  replication evidence), so TS fits the filtered signal. Whether TS also filters the design columns
  is open.
- **Live:** refit on all data so far every N s (default 5 s) on one worker thread, newest data
  winning; the snapshot carries the latest finished fit and the time it covers. Tests fit
  synchronously. The worker joins the threads listed in contributing.
- **Settings:** `ResponseSettings` in `SessionSettings` (contrast pages as weights per marker value;
  linear; high-pass cutoff and run length; serial correlation; refit interval), saved in
  `nirsight.json` under `"response"`, changed by `SetResponse`, like the quality thresholds. A
  weight change re-evaluates the latest fit; it doesn't refit. The default is one page with every
  task condition at +.
- **Snapshot:** `Snapshot.response: ResponseStatus`: the conditions; per chromophore the betas and,
  per contrast page, the beta (mean of the signed betas of its enabled conditions, as in TS), t and
  p; the degrees of freedom; the AR orders; the fit's end time; and why it is unavailable.
- **Open, settled in M12.4:** the HRF's parameters and scaling, the high-pass set's size, the AR
  order limit, design filtering, the export's 15 predictor columns, and conjunction with negative
  t.

### Statistics

A pure view module (`views/response/statistics.py`) turns the snapshot into one value per pair
and chromophore:

- **Beta, t-Test:** from `ResponseStatus` for the current page. **Conjunction** takes, per pair,
  the minimum t over the pages, as TS does (how TS treats negative t is open); it has no effect on
  Beta.
- **Ch.-Corr.:** Pearson r of each pair's time course with the ROI average over the run (TS's
  correlation with the average of the selected channels).
- **Anti-Corr.:** Pearson r of HbO with HbR per pair; the same value in every chromophore column,
  as in TS.
- The correlations come from the taps, at most once per second of data.
- **Correction** (t only) turns the p-values into the min |t|: p < α, Bonferroni α/N over the pairs
  with a value, or Benjamini–Hochberg q. The legend says "t ≥ 3.12 · FDR q 0.05".
- **Colour:** two-sided. Positive values warm and negative cool, from neutral below the min
  threshold to saturated at the max. NaN is `–` and neutral.

### Empty states

- "Needs markers": no marker stream, or no markers yet.
- "No task markers: give a marker value the task role in Session".
- "Needs positions for Hb", with a button to Session's Positions card.
- "Waiting for the baseline (ends at 20.0 s)".

## Map widget

- **Layout** (pure, `app/views/montage.py`):
  - Patches are the connected components of the source–detector graph.
  - Each patch is projected onto its own best-fit plane (PCA), seen from outside the head (normal
    away from the montage's centroid, superior up). A flat `z = 0` layout is one plane.
  - Patches sit left to right by centroid x, all in mm at one scale.
- **Widget** (`app/widgets/montage_map.py`, painted like the class strip):
  - Each channel is a thick source–detector segment in its statistic's colour, as in TS's layout
    view. ROI channels get an outline.
  - Sources and detectors are small labelled dots. Hover shows the pair and its value.
  - `channel_clicked(pair)`; optional per-channel labels (distances) and highlights for the editor.

## Positions (Session)

### Positions card

Shown whenever a source of a dataset subject is open, file or stream:

- The map with each channel's distance.
- Where positions come from ("From sub-01's optodes.tsv · 3D mm", or "None: Hb is unavailable"),
  and pairs without positions, if any.
- **From file…** and **Edit on map…**. Edit on map is off without positions: "Start from a file:
  the editor needs a layout".

### From file and presets

- A picker for `*optodes.tsv` with its `coordsystem.json`, opening in `data/montages/`
  (`AppFolders.montages`, created when missing).
- The file must cover every pair of the source, without gaps and with units. Otherwise it is
  refused with the reason (the missing pairs named), and nothing is written. This also ends today's
  silent failure, where a bad optode file read as no positions and could never be replaced.
- Presets are BIDS pairs `<name>_optodes.tsv` and `<name>_coordsystem.json`. `data/` is
  git-ignored, so `tools/datasets/export_montages.py` writes the first ones (finger-tapping-2025,
  sport2) from those datasets' optode files.

### Edit on map

A dialog, "Positions of sub-01":

- The map, each channel labelled with its distance, and beside it a table: channel, distance,
  changed from. Distances can be typed in either.
- Clicking a channel opens a distance field (mm) and "Move: source | detector". The default is the
  end with fewer other channels.
- A typed distance is previewed before Enter applies it to the draft: the moved optode's other
  channels are highlighted with "old → new" mm.
- **Scale all to N mm:** each patch scales about its centroid so the median channel distance is N.
- Distances outside 10–50 mm get a warning, never a block (short channels are legitimate).
- Reset, Cancel and Save.
- **Math** (pure, `core/montage.py`): moving end q of pair (p, q) to distance d sets
  `q = p + d·(q − p)/|q − p|`; scaling is `x = c + s·(x − c)` per patch.

### Saving

- If the subject has positions, Save asks first: "Replaces sub-01's positions, used by its 3 runs".
- Writes `sub-XX_optodes.tsv` and `coordsystem.json` through a replace path in
  `formats/bids/write.py` (today's path writes only when none exist). A chosen file is copied as
  given; edits are written in mm, keeping the other `coordsystem.json` fields.
- Then submits **`SetPositions(montage)`**: the session replaces `SourceInfo.montage` (so the
  snapshot's source shows it), recomputes the view pipeline from the raw history like the other
  recomputing settings, rebuilds the GLM, and says "Positions of sub-01; recomputed N samples".
- During a capture, finalising already keeps existing optode files, so the saved ones stay. The
  capture's SNIRF probe is updated when that is safe mid-write; the program never reads SNIRF
  positions of a BIDS recording anyway.

### Forms

The import dialog and the Connect form lose the optode-file row (`TargetFields`, `LslSpec.optodes`,
the optode argument of `import_file`). They keep the line saying where positions will come from:
"From sub-01's optodes.tsv", "From the file", or "None: set them in Session once open". An import
still writes a SNIRF's own positions.

## Not in M12

- Signals' "Top response" pair action: the Channels table and the map replace it.
- The old plan's model-fit plot and top-channels table; TS's "Show avg." statistics row; heartbeat
  and channel confound predictors; the channel mask.
- Dragging optodes, adding or removing optodes, and 10-10 template positions.
- Quality's map (later; it reuses the widget) and single-trial GLM betas as features (re-planned
  with M11).
