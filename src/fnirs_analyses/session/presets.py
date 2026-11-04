"""Presets for ``app/``: the preset types, the built-in presets, the stage registry, preset
editing, the frequency responses and the group delays.

``app/`` may import only ``core`` and ``session``, so this module re-exports (``__all__``) what
the Pipeline tab needs from ``processing``. A preset reaches the session through
``SetViewPreset``.
"""

from __future__ import annotations

from fnirs_analyses.processing.base import Method, PipelineContext, Status
from fnirs_analyses.processing.frequency_response import (
    DELAY_REFERENCE_HZ,
    HAEMODYNAMIC_BAND_HZ,
    DelaySummary,
    PresetDelays,
    StageGain,
    chain_gain,
    preset_delays,
    stage_gains,
)
from fnirs_analyses.processing.params import ParamSpec, param_specs
from fnirs_analyses.processing.preset_editing import (
    can_move,
    domain_at,
    insert_stage,
    insertable_kinds,
    move_stage,
    remove_stage,
    set_enabled,
    set_method,
    set_param,
)
from fnirs_analyses.processing.presets import (
    BUILT_IN_PRESETS,
    REFERENCE,
    Preset,
    StageSettings,
)
from fnirs_analyses.processing.registry import STAGES, StageKind

__all__ = [
    "BUILT_IN_PRESETS",
    "DELAY_REFERENCE_HZ",
    "HAEMODYNAMIC_BAND_HZ",
    "REFERENCE",
    "STAGES",
    "DelaySummary",
    "Method",
    "ParamSpec",
    "PipelineContext",
    "Preset",
    "PresetDelays",
    "StageGain",
    "StageKind",
    "StageSettings",
    "Status",
    "can_move",
    "chain_gain",
    "domain_at",
    "insert_stage",
    "insertable_kinds",
    "move_stage",
    "param_specs",
    "preset_delays",
    "remove_stage",
    "set_enabled",
    "set_method",
    "set_param",
    "stage_gains",
]
