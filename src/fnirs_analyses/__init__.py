"""fNIRS analyses: a Qt app and headless tools to view fNIRS signals and run classifiers live.

Layers, from the bottom: core; formats; sources and processing; analysis; classify; session and
recorder; then app. Each imports only what docs/program/architecture.md (Layers) allows;
tests/fnirs_analyses/test_layers.py enforces it. Working rules are linked from CLAUDE.md.

Training, batch evaluation, dataset helpers and development audits live in tools/ and import
these runtime algorithms. The program does not import repository tools.

The Textual monitor (realtime/, monitor/, stream_monitor.py, live_plot.py) was retired in
M8.4; see docs/development/plans/implementation.md.
"""
