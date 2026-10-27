"""Causal signal processing: optical density, Beer–Lambert and filters, chained by a preset.

Every stage keeps its state between chunks, so its output does not depend on the chunking.

May import: core. Third-party: numpy, scipy.

To add a stage or a method: a class with output_channels, output_unit and process, a settings
dataclass, and an entry in the STAGES registry.
"""
