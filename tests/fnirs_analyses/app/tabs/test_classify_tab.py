"""Tests for app/tabs/classify: each state renders, the sidebar sends its commands, and the strip
paints at any width."""

from __future__ import annotations

import dataclasses
from pathlib import Path

import numpy as np
import pytest
from PySide6.QtWidgets import QApplication
from pytestqt.qtbot import QtBot

from fnirs_analyses.app.tabs.base import AppFolders, TabContext
from fnirs_analyses.app.tabs.classify import ClassifyTab
from fnirs_analyses.app.tabs.classify import sidebar as sidebar_module
from fnirs_analyses.app.views.classify import classify_view
from fnirs_analyses.app.views.classify.now import NowKind
from fnirs_analyses.app.widgets.class_strip import ClassStrip
from fnirs_analyses.classify.bundle import save_bundle
from fnirs_analyses.core.baseline import FirstSeconds, ProtocolBaseline
from fnirs_analyses.core.recording import Recording
from fnirs_analyses.session.commands import Command, LoadBundle, SetProtocol, StopModel
from fnirs_analyses.session.factory import FileSpec
from fnirs_analyses.session.settings import SessionSettings
from fnirs_analyses.session.snapshot import Snapshot
from tests.fnirs_analyses import helpers

pytestmark = pytest.mark.qt

FIRST_20 = SessionSettings(helpers.SYNTHETIC_PROTOCOL, FirstSeconds(20.0))


@pytest.fixture(scope="module")
def recording() -> Recording:
    return helpers.classify_recording(np.random.default_rng(1))


@pytest.fixture(scope="module")
def bundle(tmp_path_factory: pytest.TempPathFactory, recording: Recording) -> Path:
    folder = tmp_path_factory.mktemp("bundle") / "bundle"
    save_bundle(helpers.synthetic_bundle(recording), folder)
    return folder


def snapshots(recording: Recording, bundle: Path) -> dict[str, Snapshot]:
    load = [LoadBundle(bundle)]
    return {
        "no model": helpers.session_at(recording, 50.0, FIRST_20),
        "warming up": helpers.session_at(recording, 12.0, FIRST_20, load),
        "running": helpers.session_at(recording, 60.0, FIRST_20, load),
        "blocked": helpers.session_at(
            recording, 60.0, SessionSettings(helpers.SYNTHETIC_PROTOCOL, ProtocolBaseline()), load
        ),
        "no protocol": helpers.session_at(recording, 60.0, SessionSettings(None), load),
        "no marker stream": helpers.session_at(
            dataclasses.replace(recording, triggers=()), 60.0, FIRST_20, load
        ),
    }


@pytest.fixture
def submitted() -> list[Command]:
    return []


@pytest.fixture
def tab(qtbot: QtBot, themed: QApplication, folders: AppFolders, submitted: list) -> ClassifyTab:
    context = TabContext(submitted.append, lambda source: None, lambda: FileSpec("x.nirs"), folders)
    tab = ClassifyTab(context)
    qtbot.addWidget(tab)
    tab.resize(1200, 900)
    return tab


STATES = ["no model", "warming up", "running", "blocked", "no protocol", "no marker stream"]


@pytest.mark.parametrize("state", STATES)
def test_each_state_renders(
    tab: ClassifyTab, recording: Recording, bundle: Path, state: str
) -> None:
    snapshot = snapshots(recording, bundle)[state]

    tab.update_snapshot(snapshot)

    assert tab.view == classify_view(snapshot)
    assert not tab.grab().isNull()
    assert tab.checks.isHidden() == (state == "no model")


def test_a_waiting_model_renders(tab: ClassifyTab, tmp_path: Path, recording: Recording) -> None:
    folder = tmp_path / "protocol_bundle"
    save_bundle(helpers.synthetic_bundle(recording, rule=ProtocolBaseline()), folder)
    settings = SessionSettings(helpers.SYNTHETIC_PROTOCOL, ProtocolBaseline())
    session = helpers.session_until(recording, 60.0, settings, [LoadBundle(folder)])
    session.step([SetProtocol(None)])

    tab.update_snapshot(session.snapshot())

    assert tab.view.now.kind is NowKind.WAITING
    assert tab.now.view == tab.view.now
    assert not tab.grab().isNull()


def test_the_running_tab_shows_the_scores(
    tab: ClassifyTab, recording: Recording, bundle: Path
) -> None:
    tab.update_snapshot(snapshots(recording, bundle)["running"])

    assert tab.scores.tiles[0].view.suffix == "chance 0.50"
    assert tab.strip.strip.view.rows[0].label == "Predicted"
    assert tab.checks.lines.view[0].label == "Channels"


def test_without_triggers_the_tab_shows_the_behaviour(
    tab: ClassifyTab, recording: Recording, bundle: Path
) -> None:
    tab.update_snapshot(snapshots(recording, bundle)["no marker stream"])

    assert tab.strip.strip.view.rows[0].label == "Time"
    assert tab.scores.behaviour.isVisibleTo(tab.scores)
    assert tab.scores.behaviour.tiles[0].view.caption == "switches per minute"
    assert not tab.scores.tiles[0].isVisibleTo(tab.scores)


def test_load_bundle_sends_the_chosen_folder(
    tab: ClassifyTab, monkeypatch: pytest.MonkeyPatch, submitted: list, tmp_path: Path
) -> None:
    monkeypatch.setattr(sidebar_module, "choose_bundle_folder", lambda parent, start: "chosen")

    tab.sidebar.load_button.click()

    assert submitted == [LoadBundle("chosen")]


def test_a_cancelled_load_sends_nothing(
    tab: ClassifyTab, monkeypatch: pytest.MonkeyPatch, submitted: list
) -> None:
    monkeypatch.setattr(sidebar_module, "choose_bundle_folder", lambda parent, start: "")

    tab.sidebar.load_button.click()

    assert submitted == []


def test_stop_sends_stop_model(
    tab: ClassifyTab, recording: Recording, bundle: Path, submitted: list
) -> None:
    tab.update_snapshot(snapshots(recording, bundle)["running"])

    tab.sidebar.stop_button.click()

    assert submitted == [StopModel()]


@pytest.mark.parametrize("width", [400, 1400])
def test_the_strip_paints_at_any_width(
    qtbot: QtBot, themed: QApplication, recording: Recording, bundle: Path, width: int
) -> None:
    view = classify_view(snapshots(recording, bundle)["running"]).strip
    strip = ClassStrip()
    qtbot.addWidget(strip)

    strip.update_view(view)
    strip.resize(width, strip.height())

    assert not strip.grab().isNull()
    assert strip.height() == 120
