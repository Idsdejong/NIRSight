# Interpretation and limitations

These observations qualify the classifier comparisons, not the runtime guarantees. M9's balanced
accuracies here are the trial-locked mean over t = 1–10 s since onset.
See the [reference run](reference-run.md), [M9 comparison](classifier-comparison.md), and
[M10.4 preset comparison](preset-comparison.md).

- Only 3 trials per finger per run: 5-class results are noisy. Always report chance level, counts
  and the spread across subjects. A GRU will overfit at this size; compare it with LDA.
- **The blocks' timing can stand in for the response.** Rest and tapping alternate every 10 s in all
  67 runs (gaps of 9.98–10.04 s), so the two classes are two halves of one fixed 20 s cycle. These
  models are trained on the class at a window's end, with no label delay, so they switch near each
  onset, early for a haemodynamic response. In [run to run](run-to-run.md) S13, S14 and S17 cross 0.5
  at least 3 s before onset, which can't be a response to that block. These scores can't separate
  reading the response from knowing the phase of the cycle; blocks of varying length could.
- **The mean depends on the label delay.** A model trained with no delay is right across the block and
  near chance at t = 10 s, the next onset (M9: 0.659–0.715 on the mean, 0.729–0.806 at 6 s, 0.527–0.575 at
  10 s). Read the mean with the curve, and compare models at one label delay.
- **Subjects differ more than models.** M9's full run (last run held out, 22 subjects): rest vs
  tapping balanced accuracy spans 0.47–0.87 across subjects, an SD of about 0.10, while the
  model means lie within 0.06 of each other (XGBoost 0.659, LDA 0.715). Which finger spans
  0.07–0.65 (chance 0.20; means 0.28–0.31). Compare models by paired per-subject differences, not by
  their means.
- **Rest decay inflates tapping-vs-rest accuracy.** Every rest block follows a tapping block; in
  S01R1 (S2_D2) mean rest-trial HbO over 3–12 s is −0.20 µM, the previous block's decay. A
  tapping-vs-rest classifier partly learns "rising vs decaying". Consider rest windows that start
  later, or a label scheme that accounts for it.
- LDA probabilities saturate at 0 and 1, so they read as overconfident.
- A model trained on one device or montage needs the same channel names on another; a mismatch
  blocks it.
