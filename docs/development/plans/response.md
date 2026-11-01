# Response tab plan (M12)

Not implemented: the program currently exposes a placeholder tab. These requirements
were previously mixed into the runtime specification and UI guide. Open TS questions
are tracked in [replication evidence](../turbosatori/replication.md#open-questions-and-future-comparisons).

## Response (built later)

Answers "where and how strongly does the task show up?", to check that a preset keeps the
response, to choose channels and to compare with TS's map by eye. Needs events and a protocol.

- **GLM:** each channel regressed on the expected response to each task label, plus drift terms;
  refit on all data so far every N seconds.
  - Intercept included. One predictor per protocol label with role `task`: the boxcar (duration
    from the protocol, else until the next trigger) convolved with a two-gamma HRF normalised to
    peak 1, so a beta is the response amplitude in µM. Labels with role `rest` are the implicit
    baseline.
  - Confounds: linear trend and DCT high-pass; optional AR(1) correction.
  - Early in a run only labels with an onset get a predictor; a beta is NaN until estimable (no
    rank-deficient fits).
  - On the filtered signal (TS's "use fully preprocessed signal") the same causal filter is
    applied to the design columns.
  - Contrasts: each task label vs rest, and each protocol group vs rest.
  - t-values are trusted only after validation on synthetic data with autocorrelated noise.
- **Event average** for the selected channel, per label: from 5 s before onset to 10 s after the
  block ends, baseline-corrected on the pre-onset mean, mean ± SE, updated as blocks complete.

## Response (M12)

The GLM map with a top-channels table, plus the selected channel's model fit and event average.
Contrasts come from protocol labels and groups. Empty state: "Needs events" or "Add a protocol".
