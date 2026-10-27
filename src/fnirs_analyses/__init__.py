"""fNIRS analyses: a Qt app and headless tools to view fNIRS signals and run classifiers live.

Layers, from the bottom: core; formats; sources and processing; analysis; classify; session and
recorder; then batch and app. Each imports only what the table in docs/plan.md (Layers) allows;
tests/fnirs_analyses/test_layers.py enforces it. Working rules are in CLAUDE.md.

The Textual monitor (realtime/, monitor/, stream_monitor.py, live_plot.py) is legacy and goes in
plan.md M8.4.
"""
