"""The Classify sidebar: the model combo (the dataset's models, or None), the model's summary,
Stop and the state, when it predicts (during trials or always), and the scoring rule."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import QSignalBlocker
from PySide6.QtWidgets import QFrame, QHBoxLayout, QVBoxLayout, QWidget

from fnirs_analyses.app.tabs.base import TabContext, sidebar_layout
from fnirs_analyses.app.theme import TOKENS
from fnirs_analyses.app.views.classify.sidebar import PREDICT_CHOICES, SidebarView, model_choices
from fnirs_analyses.app.widgets.combo import ComboBox
from fnirs_analyses.app.widgets.definitions import Definitions
from fnirs_analyses.app.widgets.labels import SEMIBOLD, label, section_label
from fnirs_analyses.app.widgets.outlined import PushButton as QPushButton
from fnirs_analyses.app.widgets.segmented import Segmented
from fnirs_analyses.session.commands import LoadModel, SetPredictAlways, StopModel
from fnirs_analyses.session.dataset import dataset_of, model_path, models
from fnirs_analyses.session.factory import FileSpec
from fnirs_analyses.session.snapshot import ModelState, Snapshot


class ModelCombo(ComboBox):
    """A combo that lists the models again each time it opens."""

    def __init__(self, refresh: Callable[[], None], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._refresh = refresh

    def showPopup(self) -> None:
        self._refresh()
        super().showPopup()


class ClassifySidebar(QFrame):
    """The sidebar, rendering a ``SidebarView``; choosing a model, Stop or when to predict sends a
    command."""

    def __init__(self, context: TabContext, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._context = context
        self._view: SidebarView | None = None
        self._snapshot: Snapshot | None = None
        self._dataset: Path | None = None
        self._names: tuple[str, ...] = ()
        layout = sidebar_layout(self)
        layout.addLayout(self._build_model())
        layout.addLayout(self._build_scoring())
        layout.addStretch(1)

    @property
    def model_combo(self) -> ModelCombo:
        """Return the model combo, for tests."""
        return self._models

    @property
    def stop_button(self) -> QPushButton:
        """Return the Stop button, for tests."""
        return self._stop

    @property
    def predict_switch(self) -> Segmented:
        """Return the During trials / Always switch, for tests."""
        return self._predict

    def show_models(self, snapshot: Snapshot) -> None:
        """List the current dataset's models (again when the dataset changed) and show the one in
        use."""
        self._snapshot = snapshot
        source = self._context.source()
        dataset = dataset_of(source.path) if isinstance(source, FileSpec) else self._dataset
        if dataset != self._dataset:
            self._dataset = dataset
            self._names = () if dataset is None else tuple(models(dataset))
        items, current = model_choices(self._names, snapshot)
        with QSignalBlocker(self._models):
            if [self._models.itemText(i) for i in range(self._models.count())] != list(items):
                self._models.clear()
                self._models.addItems(items)
            self._models.setCurrentIndex(current)
        self._models.setEnabled(self._dataset is not None)

    def update_view(self, view: SidebarView) -> None:
        """Show ``view``."""
        if view == self._view:
            return
        self._view = view
        self._name.setText(view.model_name)
        self._definitions.update_view(view.definitions)
        self._definitions.setVisible(bool(view.definitions))
        self._stop.setEnabled(view.can_stop)
        self._stop.setVisible(bool(view.state))
        self._state.setText(view.state)
        shown = view.predict is not None
        self._predict_label.setVisible(shown)
        self._predict.setVisible(shown)
        self._predict_note.setVisible(shown)
        self._predict.set_selected(view.predict)
        self._predict_note.setText(view.predict_note)
        self._note.setText(view.note)
        self._scoring.setText(view.scoring)
        self._scoring_note.setText(view.scoring_note)

    def _build_model(self) -> QVBoxLayout:
        section = QVBoxLayout()
        section.setSpacing(10)
        section.addWidget(section_label("Model"))
        self._models = ModelCombo(self._refresh)
        self._models.activated.connect(self._choose)
        section.addWidget(self._models)
        self._name = label(px=TOKENS.card_title_px, weight=SEMIBOLD, wrap=True)
        section.addWidget(self._name)
        self._definitions = Definitions()
        section.addWidget(self._definitions)
        state = QHBoxLayout()
        state.setSpacing(10)
        self._stop = QPushButton("Stop")
        self._stop.clicked.connect(lambda: self._context.submit(StopModel()))
        self._state = label(tone="secondary", wrap=True)
        state.addWidget(self._stop)
        state.addWidget(self._state, 1)
        section.addLayout(state)
        predict = QHBoxLayout()
        predict.setSpacing(10)
        self._predict_label = label("Predict", tone="secondary")
        self._predict = Segmented(PREDICT_CHOICES)
        self._predict.selected.connect(
            lambda index: self._context.submit(SetPredictAlways(index == 1))
        )
        predict.addWidget(self._predict_label)
        predict.addWidget(self._predict)
        predict.addStretch(1)
        section.addLayout(predict)
        self._predict_note = label(tone="muted", px=TOKENS.small_px, wrap=True)
        section.addWidget(self._predict_note)
        self._note = label(tone="muted", px=TOKENS.small_px, wrap=True)
        section.addWidget(self._note)
        return section

    def _build_scoring(self) -> QVBoxLayout:
        section = QVBoxLayout()
        section.setSpacing(8)
        section.addWidget(section_label("Scoring"))
        self._scoring = label(tone="secondary", px=TOKENS.small_px, wrap=True)
        self._scoring_note = label(tone="muted", px=TOKENS.small_px, wrap=True)
        section.addWidget(self._scoring)
        section.addWidget(self._scoring_note)
        return section

    def _refresh(self) -> None:
        if self._dataset is not None and self._snapshot is not None:
            self._names = tuple(models(self._dataset))
            self.show_models(self._snapshot)

    def _choose(self, index: int) -> None:
        if self._dataset is None or self._snapshot is None:
            return
        model = self._snapshot.model
        if index == 0:
            if model is not None and model.state is not ModelState.STOPPED:
                self._context.submit(StopModel())
        elif 0 < index <= len(self._names):
            self._context.submit(LoadModel(model_path(self._dataset, self._names[index - 1])))
