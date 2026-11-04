# M9: classifier comparison

The training and batch tools that produced these results were removed in M13.3; their contract
and code are in commit `0ccb1cf` ([development tools](../tools.md#batch-and-experiments-removed)).
These are the measured results recorded with M9.2/M9.3. The
[limitations](limitations.md) explain subject variation and rest-decay effects. Every balanced accuracy here is the per-second score, graded at `e − D` with D = 5 s.

## S01–S03 batch

- S01–S03 (10 runs, 2 schemes, 4 candidates) takes about 10 s; reruns are byte-identical.
  Rest vs tapping, balanced accuracy: LDA 0.83, 0.83, 0.57 (S01–S03); SVM 0.75, 0.77, 0.59;
  logistic regression 0.76, 0.81, 0.65; XGBoost 0.88, 0.84, 0.56. Which finger (chance 0.20):
  0.29–0.49.

## Full dataset comparison

- Full run over S01–S24 (67 runs, 22 folds; S15 and S23 have no fold; S25 excluded): 176
  results, no errors, 86 s, 123 MB in `outputs/` (not committed). Smallest label margin 0.308 s.
  Two bundles from it, loaded in a headless Session on their test runs, gave exactly the
  balanced accuracy and blocks right of their results rows (S07 with 20 filled-in pairs).
- Rest vs tapping, balanced accuracy, mean ± SD over 22 subjects: LDA 0.729 ± 0.126, SVM
  0.705 ± 0.125, logistic regression 0.724 ± 0.118, XGBoost 0.723 ± 0.126 (range 0.51–0.91).
  Against the SVM: LDA +0.024 (15 better, 7 worse, p 0.046), logistic regression +0.020 (18 / 4,
  p 0.003), XGBoost +0.018 (13 / 9, p 0.42); blocks right 0.75 (SVM) to 0.80 (LDA, XGBoost).
- Which finger (chance 0.20): LDA 0.309 ± 0.131, SVM 0.315 ± 0.164, logistic regression
  0.315 ± 0.158, XGBoost 0.272 ± 0.137 (range 0.03–0.64); only XGBoost differs from the SVM
  (−0.043, 5 better, 17 worse, p 0.039).

## Validation

**M9 verification:** Ruff is clean; the whole suite passes, `data` tests included. The S01 batch
equals the Session's predictions and the re-frozen reference numbers; a synthetic batch bundle in
a Session gives the batch's predictions exactly; reruns give byte-identical tables. The app GUI
was not driven: the Session it runs on was checked instead (above).
