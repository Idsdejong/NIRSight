"""RQ4's job queue: claims, results, failures and taking over a stopped machine's jobs."""

from __future__ import annotations

import json
from pathlib import Path

from tools.experiments import rq4_queue as queue


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def broken(path: Path, text: str) -> None:
    raise RuntimeError("a bug")


def tasks(out: Path, count: int, function=write) -> list[queue.Task]:
    return [
        queue.Task(
            f"u/sub-01/{i}.npz", float(i), function, (out / f"{i}.npz", str(i)), out / f"{i}.npz"
        )
        for i in range(count)
    ]


def test_every_job_runs_once_and_its_result_is_stored(tmp_path: Path) -> None:
    store = queue.FolderStore(tmp_path / "store")

    finished, failed = queue.run_queue(
        tasks(tmp_path / "work", 5), store, "a", 2, report=lambda _: None
    )

    assert (finished, failed) == (5, 0)
    assert {claim.state for claim in store.claims().values()} == {queue.DONE}
    assert (tmp_path / "store" / "results" / "u" / "sub-01" / "3.npz").read_text() == "3"
    # A second machine finds nothing left to do.
    assert queue.run_queue(tasks(tmp_path / "b", 5), store, "b", 2, report=lambda _: None) == (0, 0)


def test_a_failing_job_is_marked_and_the_others_go_on(tmp_path: Path) -> None:
    store = queue.FolderStore(tmp_path / "store")
    found = [
        *tasks(tmp_path, 2),
        queue.Task("u/sub-01/x.npz", 9.0, broken, (tmp_path / "x", ""), tmp_path / "x"),
    ]

    assert queue.run_queue(found, store, "a", 2, report=lambda _: None) == (2, 1)
    claim = store.claims()["u/sub-01/x.npz"]
    assert claim.state == queue.FAILED


def test_a_stale_claim_of_a_stopped_machine_is_taken_over(tmp_path: Path) -> None:
    store = queue.FolderStore(tmp_path / "store")
    path = tmp_path / "store" / "claims" / "u" / "sub-01" / "0.npz"
    path.parent.mkdir(parents=True)
    old = queue.now() - queue.STALE_SECONDS - 60
    path.write_text(json.dumps({"owner": "gone", "state": "running", "time": old}))
    fresh = tmp_path / "store" / "claims" / "u" / "sub-01" / "1.npz"
    fresh.write_text(json.dumps({"owner": "a", "state": "running", "time": queue.now()}))

    # "a" restarted: its own claim is taken back at once, the stale one taken over.
    assert queue.run_queue(tasks(tmp_path / "w", 2), store, "a", 1, report=lambda _: None) == (2, 0)
    assert {key: c.owner for key, c in store.claims().items()} == {
        "u/sub-01/0.npz": "a",
        "u/sub-01/1.npz": "a",
    }


def test_the_store_keeps_the_first_commit(tmp_path: Path) -> None:
    store = queue.FolderStore(tmp_path)
    assert store.commit("abc") == "abc"
    assert store.commit("def") == "abc"


class LateStore(queue.FolderStore):
    """Its first listing misses every claim, as a machine starting among many sees it; counts the
    claims refused because another machine made them first."""

    def __init__(self, folder: Path) -> None:
        super().__init__(folder)
        self.listings = 0
        self.refused = 0

    def claims(self) -> dict[str, queue.Claim]:
        self.listings += 1
        return {} if self.listings == 1 else super().claims()

    def put(self, key: str, owner: str, state: str, version: object, detail: str = "") -> object:
        found = super().put(key, owner, state, version, detail)
        self.refused += found is None
        return found


def test_a_machine_with_an_old_snapshot_reads_the_claims_again_not_one_by_one(
    tmp_path: Path,
) -> None:
    store = LateStore(tmp_path / "store")
    for task in tasks(tmp_path / "other", 40)[1:]:  # another machine holds all but the cheapest
        store.put(task.key, "other", queue.DONE, None)

    finished, failed = queue.run_queue(
        tasks(tmp_path / "work", 40), store, "late", 2, report=lambda _: None
    )

    assert (finished, failed) == (1, 0)
    assert store.refused == 1  # then it read every claim again and skipped the taken ones
