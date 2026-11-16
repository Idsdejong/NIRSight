"""The dataset the Experiment tab draws from: its run designs and its marker map, read again
when another dataset is chosen or on Reload."""

from __future__ import annotations

import logging
from pathlib import Path

from fnirs_analyses.core.events import MarkerMap
from fnirs_analyses.core.stimulus import StimulusConfig
from fnirs_analyses.session.dataset import load_config
from fnirs_analyses.session.stimulus import load_designs

logger = logging.getLogger(__name__)


class DatasetDesigns:
    """The chosen dataset (None for none), its ``stimulus.json`` (``config``, with ``error``
    saying why it couldn't be read) and the marker map of its ``nirsight.json``."""

    def __init__(self) -> None:
        self.dataset: Path | None = None
        self.config = StimulusConfig()
        self.error = ""
        self.markers = MarkerMap()

    @property
    def name(self) -> str | None:
        """Return the dataset's folder name, or None."""
        return None if self.dataset is None else self.dataset.name

    def choose(self, dataset: Path | None) -> None:
        """Use ``dataset`` and read its files."""
        self.dataset = dataset
        self.reload()

    def reload(self) -> None:
        """Read the dataset's designs and marker map again."""
        self.config, self.error, self.markers = StimulusConfig(), "", MarkerMap()
        if self.dataset is None:
            return
        try:
            self.config = load_designs(self.dataset)
        except (OSError, ValueError) as error:
            self.error = str(error)
        try:
            self.markers = load_config(self.dataset).settings.markers
        except (OSError, ValueError) as error:
            logger.warning("No marker map for %s: %s", self.dataset, error)
