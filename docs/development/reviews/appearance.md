# Appearance and design review history

The current [UI guide](../../program/ui.md) owns implemented behavior and tokens. These
records preserve the design provenance, accepted deviations and validation history.

## Design sources

- **Design:** https://claude.ai/artifact/1yRy3wAfhiHKVvkXmDqoS2, one artboard per tab. A copy of
  its files is in [design_files/](../design_files/), one `.dc.html` per artboard plus `canvas.json`
  (the board layout and notes):

  | Tab | File |
  |---|---|
  | Session | `Session.dc.html`, `Session-LSL.dc.html` |
  | Signals | `Main.dc.html` |
  | Pipeline | `Pipeline.dc.html` |
  | Quality | `Quality.dc.html` |
  | Response | `Response.dc.html` |
  | Classify | `Classify.dc.html`, `Classify-warmup.dc.html` |

  This file is the summary. The approved [Signals preview](../design_files/Main.dc.html) is the
  appearance reference for the whole app: cool dark surfaces, thin violet-to-peach active
  outlines and restrained fades. The other artboards retain the earlier palette and remain
  references for layout, wording and plot geometry. Their styles are inline.
- **The design is a guide for layout, visualisation and style, not a contract.** Leave things out
  or change them when the data or Qt suggests something better, and note it in "Changes from the
  design" below.
- Every number in the design came from real S01 data, so a screenshot of the app replaying S01R2
  at 215 s with the S01R1 LDA bundle should look much like the Classify artboard.

## Appearance refresh

- [x] **Firefox-inspired dark theme.** Apply the approved `Main.dc.html` appearance throughout
  the app: cool neutral surfaces, thin violet-to-peach active outlines, static header/progress
  fades and faint checked-pair highlights. Keep data/status colours and interactions unchanged.
  - Extend the pure theme tokens and generated QSS; apply a matching dark Qt palette. Retain
    native tabs/buttons and existing widget interfaces; no dependencies or settings migration.
  - Verify active, focused and disabled rendering and geometry; run the existing app tests and
    full suite. Review all six tabs and control states at 100%, 150% and 200% display scaling.
  - Verified: Ruff clean; 1099 tests pass, including data and local LSL tests (outside the
    network sandbox, with temporary files outside the repository). Offscreen S01R2 screenshots
    and control-state reviews at all three scales are under ignored `outputs/theme-review/`.
    Tabs reserve a 36 px body for the 18 px radius; disabled checks remain distinguishable.

- [x] **Channel palette and outline follow-up.** Fix segmented border gradients by painting
  one path in full control coordinates; give channels their own balanced OKLCH palette without
  changing class/status meanings. Record measured spacing findings for judgement rather than
  applying unreviewed layout changes. Evidence originally referenced `src/fnirs_analyses/docs/appearance-review.md` and ignored review images.
  That review file was already deleted in the working tree before this documentation migration;
  its deletion is preserved. The findings below and the design assets remain available.
  - Verified: 1103 tests pass, including data and local LSL tests; Ruff clean. Outline
    regression checks pass at 100%, 150% and 200% scaling, including custom theme stops.
    Spacing proposals remain unapplied for the user's judgement.
  - Synchronised the Signals HTML preview's six channel slots with the app palette, including
    both plots, channel swatches, legends and hover details; data and geometry are unchanged.
  - Increased Signals trace widths by 25% (2.5 px coloured, 1.25 px context), with matching
    preview traces. Hover dots, crosshairs and trigger markers retain their existing sizes.
    Verified the rendered plots, 14 Signals checks and the full 1103-test suite; Ruff is clean.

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
