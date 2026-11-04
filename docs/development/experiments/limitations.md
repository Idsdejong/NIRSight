# Interpretation and limitations

These observations qualify the classifier comparisons, not the runtime guarantees. M9's balanced
accuracies here are the trial-locked mean over t = 1–10 s since onset.
See the [reference run](reference-run.md), [M9 comparison](classifier-comparison.md), and
[M10.4 preset comparison](preset-comparison.md).

- Only 3 trials per finger per run: 5-class results are noisy. Always report chance level, counts
  and the spread across subjects. A GRU will overfit at this size; compare it with LDA.
- **A lagging model scores near chance on the mean.** These models are trained with a 5 s label delay,
  so on alternating blocks they go on naming the previous block for about 5 s after each onset. That
  is worse than chance, and it pulls the mean over t = 1–10 s of rest vs tapping to about 0.5, however
  good the model is by t = 10 s (M9: 0.51–0.54 on the mean, 0.81–0.84 at 10 s). Read the
  mean with the curve, and compare models at one label delay.
- **Subjects differ more than models.** M9's full run (last run held out, 22 subjects): rest vs
  tapping balanced accuracy spans 0.37–0.70 across subjects, an SD of about 0.07, while the
  model means lie within 0.03 of each other (SVM 0.510, XGBoost 0.537). Which finger spans
  0.01–0.60 (chance 0.20; means 0.25–0.30). Compare models by paired per-subject differences, not by
  their means.
- **Rest decay inflates tapping-vs-rest accuracy.** Every rest block follows a tapping block; in
  S01R1 (S2_D2) mean rest-trial HbO over 3–12 s is −0.20 µM, the previous block's decay. A
  tapping-vs-rest classifier partly learns "rising vs decaying". Consider rest windows that start
  later, or a label scheme that accounts for it.
- LDA probabilities saturate at 0 and 1, so they read as overconfident.
- A model trained on one device or montage needs the same channel names on another; a mismatch
  blocks it.
