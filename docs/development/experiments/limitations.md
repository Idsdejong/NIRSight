# Interpretation and limitations

These observations qualify the classifier comparisons, not the runtime guarantees. M9's balanced
accuracies here are the per-second score, graded at `e − D` with D = 5 s.
See the [reference run](reference-run.md), [M9 comparison](classifier-comparison.md), and
[M10.4 preset comparison](preset-comparison.md).

- Only 3 trials per finger per run: 5-class results are noisy. Always report chance level, counts
  and the spread across subjects. A GRU will overfit at this size; compare it with LDA.
- **Subjects differ more than models.** M9's full run (last_run_held_out, 22 subjects): rest vs
  tapping balanced accuracy spans 0.51–0.91 across subjects for every model, an SD of about 0.12,
  while the model means lie within 0.03 of each other (SVM 0.705, LDA 0.729). Which finger spans
  0.03–0.64 (chance 0.20; means 0.27–0.32). Compare models by paired per-subject differences, not by
  their means.
- **Rest decay inflates tapping-vs-rest accuracy.** Every rest block follows a tapping block; in
  S01R1 (S2_D2) mean rest-trial HbO over 3–12 s is −0.20 µM, the previous block's decay. A
  tapping-vs-rest classifier partly learns "rising vs decaying". The prototype gave 0.82–0.86
  balanced accuracy across 22 subjects (last_run_held_out) and 0.23–0.27 for which finger (chance
  0.20); M9 gives 0.71–0.73 and 0.27–0.32 (the model means). Consider rest windows that start later,
  or a label scheme that accounts for it.
- LDA probabilities saturate at 0 and 1, so they read as overconfident.
- A model trained on one device or montage needs the same channel names on another; a mismatch
  blocks it.
