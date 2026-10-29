"""Causal signal processing: optical density, Beer–Lambert and filters, chained by a preset.

Every stage keeps its state between chunks, so its output does not depend on the chunking.
``Pipeline.build(preset, context)`` chains a preset's stages, with the taps raw, od, hb and
filtered.

May import: core. Third-party: numpy, scipy. The methods built on ``per_sample`` (the TS
implementations, the moving averages, the linear detrend and the DSPFilters Butterworth) import
only ``base``, ``params`` and ``per_sample`` of this package, so they never depend on a standard
method (a test checks it).

To add a method: a ``Stage`` (a class, or a function returning one), its params dataclass and its
``Method``, and an entry in its kind's methods in ``registry.py``. To add a kind: an entry in
``STAGES``.
"""
