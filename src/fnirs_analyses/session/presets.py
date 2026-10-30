"""Presets for ``app/``: the preset types and files, the stage registry, preset editing and the
frequency responses.

``app/`` may import only ``core`` and ``session``, so this module re-exports (``__all__``) what
the Pipeline tab and the header need from ``processing``. A preset reaches the session through
``SetViewPreset``.
"""

from __future__ import annotations

from fnirs_analyses.processing.base import Method, PipelineContext, Status
from fnirs_analyses.processing.frequency_response import StageGain, chain_gain, stage_gains
from fnirs_analyses.processing.params import ParamSpec, param_specs
from fnirs_analyses.processing.preset_editing import (
    can_move,
    copy_preset,
    domain_at,
    insert_stage,
    insertable_kinds,
    move_stage,
    remove_stage,
    rename_preset,
    set_enabled,
    set_method,
    set_param,
)
from fnirs_analyses.processing.presets import (
    BUILT_IN_PRESETS,
    REFERENCE,
    Preset,
    StageSettings,
    load_preset,
    save_preset,
)
from fnirs_analyses.processing.registry import STAGES, StageKind

__all__ = [
    "BUILT_IN_PRESETS",
    "REFERENCE",
    "STAGES",
    "Method",
    "ParamSpec",
    "PipelineContext",
    "Preset",
    "StageGain",
    "StageKind",
    "StageSettings",
    "Status",
    "can_move",
    "chain_gain",
    "copy_preset",
    "domain_at",
    "insert_stage",
    "insertable_kinds",
    "load_preset",
    "move_stage",
    "param_specs",
    "remove_stage",
    "rename_preset",
    "save_preset",
    "set_enabled",
    "set_method",
    "set_param",
    "stage_gains",
]
