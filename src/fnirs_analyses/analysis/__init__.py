"""Analyses of the signals: channel quality (quality.py, quality_tracker.py), and later the Response
tab's GLM and event averages.

May import: core, processing. Third-party: numpy, scipy.

To add a quality metric: a pure function of one window in quality.py, a field in QualityMetrics and
a line in measure_quality(); then a column in the snapshot and the Quality view.
"""
