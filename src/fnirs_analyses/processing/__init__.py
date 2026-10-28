"""Causal signal processing: optical density, Beer–Lambert and filters, chained by a preset.

Every stage keeps its state between chunks, so its output does not depend on the chunking.
``Pipeline.build(preset, context)`` chains them, with the taps raw, od, hb and filtered.

May import: core. Third-party: numpy, scipy.

To add a stage or a method: a ``Stage`` (a class, or a function returning one) in this package, a
settings dataclass and a factory in ``presets.py``, and an entry in ``STAGES``. A Beer–Lambert
method is an entry in ``BEER_LAMBERT_METHODS``.
"""
