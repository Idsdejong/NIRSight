"""RQ4's job queue: several machines share the sweep's jobs, and a crash loses only running jobs.

Every job has a **claim**: a small record of who runs it and in which state (``running``,
``done`` or ``failed``), kept in a store all machines see: a Cloud Storage bucket (``GcsStore``),
an Azure Blob Storage container (``AzureStore``),
or a folder for one machine (``FolderStore``).

- **Claiming** creates the claim only if it doesn't exist yet (a generation precondition, or
  ``O_EXCL``), so two machines never start the same job. Every machine takes the costliest job
  nobody holds, so a faster machine simply does more and they finish together.
- **Heartbeat**: a machine renews its running claims every ``HEARTBEAT_SECONDS``. A running claim
  not renewed for ``STALE_SECONDS`` belongs to a machine that stopped (a crash, a reboot, a closed
  laptop), and any machine takes it over. A machine restarted under the same ``--name`` takes its
  own claims back at once.
- **Results** are uploaded as each job finishes, before its claim says ``done``: finished work is
  never lost.
- **Failures**: a job that raises is marked ``failed`` with its traceback and isn't retried (a
  bug would fail again) unless ``--retry-failed``; the others go on. A worker process that dies
  (out of memory) is restarted and its jobs are tried once more, then marked failed.
- **One commit**: the store remembers the commit the first machine ran at; a machine at another
  commit, or with a dirty tree, is refused, so ``collect`` reads results of one code.

A machine with nothing left to claim keeps watching until every job is done or failed, so it can
take over the jobs of a machine that stopped.
"""

from __future__ import annotations

import json
import math
import os
import random
import socket
import time
import traceback
from collections.abc import Callable, Sequence
from concurrent.futures import FIRST_COMPLETED, Future, ProcessPoolExecutor, wait
from concurrent.futures.process import BrokenProcessPool
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

RUNNING, DONE, FAILED = "running", "done", "failed"
HEARTBEAT_SECONDS = 300
STALE_SECONDS = 1800
IDLE_POLL_SECONDS = 300
MAX_ATTEMPTS = 3  # per job and machine, when a worker process dies (which stops them all)
REPORT_SECONDS = 600
REFRESH_SECONDS = 10  # at most this often, a failed claim reads every claim again
CLAIMS, RESULTS, META = "claims", "results", "meta"


def now() -> float:
    return datetime.now(UTC).timestamp()


@dataclass(frozen=True, slots=True)
class Claim:
    """A job's claim: its holder, state, last renewal (UTC seconds) and the store's version of it
    (what an update must match)."""

    owner: str
    state: str
    time: float
    version: object
    detail: str = ""

    def stale(self) -> bool:
        return self.state == RUNNING and now() - self.time > STALE_SECONDS


def _content(owner: str, state: str, detail: str = "") -> bytes:
    return json.dumps({"owner": owner, "state": state, "time": now(), "detail": detail}).encode()


def _parse(data: bytes, version: object) -> Claim:
    found = json.loads(data)
    return Claim(found["owner"], found["state"], found["time"], version, found.get("detail", ""))


class GcsStore:
    """Claims and results in a Cloud Storage bucket, with generation preconditions."""

    def __init__(self, bucket: str, prefix: str) -> None:
        from google.cloud import storage  # uv run --with google-cloud-storage

        self._bucket = storage.Client().bucket(bucket)
        self._prefix = prefix.strip("/")

    def _name(self, *parts: str) -> str:
        return "/".join((self._prefix, *parts))

    def claims(self) -> dict[str, Claim]:
        """Return every claim by job key, from one listing: a claim's fields are its metadata."""
        prefix = self._name(CLAIMS) + "/"
        return {
            blob.name.removeprefix(prefix): _from_blob(blob)
            for blob in self._bucket.list_blobs(prefix=prefix)
        }

    def claim_of(self, key: str) -> Claim | None:
        blob = self._bucket.get_blob(self._name(CLAIMS, key))
        return None if blob is None else _from_blob(blob)

    def put(self, key: str, owner: str, state: str, version: object, detail: str = "") -> object:
        """Write the claim if its version is still ``version`` (None: it doesn't exist); return
        the new version, or None when another machine changed it first."""
        from google.api_core.exceptions import PreconditionFailed

        blob = self._bucket.blob(self._name(CLAIMS, key))
        blob.metadata = {"owner": owner, "state": state, "time": str(now())}
        try:
            blob.upload_from_string(
                detail[-20_000:].encode(),
                if_generation_match=0 if version is None else version,
            )
        except PreconditionFailed:
            return None
        return blob.generation

    def upload_result(self, key: str, path: Path) -> None:
        self._bucket.blob(self._name(RESULTS, key)).upload_from_filename(str(path))

    def download_results(self, out: Path) -> int:
        """Copy every result not yet in ``out``; return how many were copied."""
        prefix = self._name(RESULTS) + "/"
        count = 0
        for blob in self._bucket.list_blobs(prefix=prefix):
            target = out / blob.name.removeprefix(prefix)
            if target.exists() and target.stat().st_size == blob.size:
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            blob.download_to_filename(str(target))
            count += 1
        return count

    def commit(self, commit: str) -> str:
        """Return the store's commit, setting it to ``commit`` when it has none."""
        from google.api_core.exceptions import PreconditionFailed

        blob = self._bucket.blob(self._name(META, "commit"))
        try:
            blob.upload_from_string(commit.encode(), if_generation_match=0)
            return commit
        except PreconditionFailed:
            return blob.download_as_bytes().decode()


def _from_blob(blob: object) -> Claim:
    metadata = blob.metadata or {}
    return Claim(
        metadata.get("owner", ""),
        metadata.get("state", RUNNING),
        float(metadata.get("time", 0.0)),
        blob.generation,
    )


class FolderStore:
    """Claims and results in a folder: one machine, or several sharing a file system."""

    def __init__(self, folder: Path) -> None:
        self._folder = folder

    def _path(self, *parts: str) -> Path:
        return self._folder.joinpath(*parts)

    def claims(self) -> dict[str, Claim]:
        root = self._path(CLAIMS)
        found = {}
        for path in root.rglob("*") if root.exists() else ():
            if path.is_file() and not path.name.endswith(".tmp"):
                key = path.relative_to(root).as_posix()
                claim = self.claim_of(key)
                if claim is not None:
                    found[key] = claim
        return found

    def claim_of(self, key: str) -> Claim | None:
        path = self._path(CLAIMS, key)
        try:
            data = path.read_bytes()
        except FileNotFoundError:
            return None
        return _parse(data, data)

    def put(self, key: str, owner: str, state: str, version: object, detail: str = "") -> object:
        path = self._path(CLAIMS, key)
        path.parent.mkdir(parents=True, exist_ok=True)
        content = _content(owner, state, detail)
        if version is None:
            try:
                with open(path, "xb") as file:
                    file.write(content)
            except FileExistsError:
                return None
            return content
        current = self.claim_of(key)
        if current is None or current.version != version:
            return None
        temporary = path.with_name(path.name + f".{os.getpid()}.tmp")
        temporary.write_bytes(content)
        os.replace(temporary, path)
        return content

    def upload_result(self, key: str, path: Path) -> None:
        target = self._path(RESULTS, key)
        if Path(path).resolve() != target.resolve():
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(Path(path).read_bytes())

    def download_results(self, out: Path) -> int:
        root = self._path(RESULTS)
        count = 0
        for path in root.rglob("*.npz") if root.exists() else ():
            target = out / path.relative_to(root)
            if target.resolve() == path.resolve() or target.exists():
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(path.read_bytes())
            count += 1
        return count

    def commit(self, commit: str) -> str:
        path = self._path(META, "commit")
        path.parent.mkdir(parents=True, exist_ok=True)
        try:
            with open(path, "x", encoding="utf-8") as file:
                file.write(commit)
            return commit
        except FileExistsError:
            return path.read_text(encoding="utf-8")


class AzureStore:
    """Claims and results in an Azure Blob Storage container, with ETag preconditions. The
    container's URL holds no secret; its SAS token comes from the ``RQ4_SAS`` environment
    variable, so it stays out of command lines and logs."""

    def __init__(self, url: str, prefix: str) -> None:
        from azure.storage.blob import ContainerClient  # uv run --with azure-storage-blob

        self._container = ContainerClient.from_container_url(
            f"{url.rstrip('/')}?{os.environ['RQ4_SAS'].lstrip('?')}"
        )
        self._prefix = prefix.strip("/")

    def _name(self, *parts: str) -> str:
        return "/".join((self._prefix, *parts))

    def claims(self) -> dict[str, Claim]:
        prefix = self._name(CLAIMS) + "/"
        return {
            blob.name.removeprefix(prefix): _from_metadata(blob.metadata, _etag(blob.etag))
            for blob in self._container.list_blobs(name_starts_with=prefix, include=["metadata"])
        }

    def claim_of(self, key: str) -> Claim | None:
        from azure.core.exceptions import ResourceNotFoundError

        try:
            found = self._container.get_blob_client(self._name(CLAIMS, key)).get_blob_properties()
        except ResourceNotFoundError:
            return None
        return _from_metadata(found.metadata, _etag(found.etag))

    def put(self, key: str, owner: str, state: str, version: object, detail: str = "") -> object:
        from azure.core import MatchConditions
        from azure.core.exceptions import ResourceExistsError, ResourceModifiedError

        blob = self._container.get_blob_client(self._name(CLAIMS, key))
        metadata = {"owner": owner, "state": state, "time": str(now())}
        data = detail[-20_000:].encode()
        try:
            if version is None:
                written = blob.upload_blob(data, overwrite=False, metadata=metadata)
            else:
                written = blob.upload_blob(
                    data,
                    overwrite=True,
                    metadata=metadata,
                    etag=f'"{version}"',
                    match_condition=MatchConditions.IfNotModified,
                )
        except ResourceExistsError, ResourceModifiedError:
            return None
        return _etag(written["etag"])

    def upload_result(self, key: str, path: Path) -> None:
        with open(path, "rb") as file:
            self._container.upload_blob(self._name(RESULTS, key), file, overwrite=True)

    def download_results(self, out: Path) -> int:
        prefix = self._name(RESULTS) + "/"
        count = 0
        for blob in self._container.list_blobs(name_starts_with=prefix):
            target = out / blob.name.removeprefix(prefix)
            if target.exists() and target.stat().st_size == blob.size:
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(self._container.download_blob(blob.name).readall())
            count += 1
        return count

    def commit(self, commit: str) -> str:
        from azure.core.exceptions import ResourceExistsError

        name = self._name(META, "commit")
        try:
            self._container.upload_blob(name, commit.encode(), overwrite=False)
            return commit
        except ResourceExistsError:
            return self._container.download_blob(name).readall().decode()


def _etag(value: str) -> str:
    """Return an ETag without its quotes: a listing and an upload quote it differently."""
    return value.strip('"')


def _from_metadata(metadata: dict | None, version: object) -> Claim:
    metadata = metadata or {}
    return Claim(
        metadata.get("owner", ""),
        metadata.get("state", RUNNING),
        float(metadata.get("time", 0.0)),
        version,
    )


def open_store(bucket: str, prefix: str) -> GcsStore | AzureStore:
    """Return the store a ``--bucket`` names: an Azure container's ``https://`` URL, else a Cloud
    Storage bucket."""
    if bucket.startswith("https://"):
        return AzureStore(bucket, prefix)
    return GcsStore(bucket, prefix)


Store = GcsStore | AzureStore | FolderStore


@dataclass(frozen=True, slots=True)
class Task:
    """A job for the queue: its key in the store, its estimated cost, and how to run it."""

    key: str
    cost: float
    function: Callable[..., object]
    arguments: tuple[object, ...]
    result: Path  # where ``function`` writes the result file


def default_name() -> str:
    return socket.gethostname().split(".")[0].lower()


def cost_band(cost: float) -> int:
    """Return the cost's band: costs within a factor √2 share one."""
    return math.floor(2 * math.log2(max(cost, 1e-9)))


def run_queue(
    tasks: Sequence[Task],
    store: Store,
    owner: str,
    n_jobs: int,
    *,
    retry_failed: bool = False,
    report: Callable[[str], None] = print,
) -> tuple[int, int]:
    """Run tasks from the shared queue on ``n_jobs`` processes until every task is done or
    failed; return how many this machine finished and how many failed here."""
    # Costliest first, in bands of a factor √2; within a band each machine has its own order,
    # so machines starting together don't all race for the same next task.
    shuffle = random.Random(owner)
    ordered = sorted(tasks, key=lambda task: (-cost_band(task.cost), shuffle.random()))
    by_key = {task.key: task for task in ordered}
    total_cost = sum(task.cost for task in ordered)
    held: dict[str, object] = {}  # key → version of our claim
    attempts: dict[str, int] = {}
    running: dict[Future, Task] = {}
    retry: list[Task] = []
    finished = failed = 0
    start = time.monotonic()
    last_heartbeat = last_report = time.monotonic()
    last_refresh = float("-inf")
    snapshot = store.claims()
    executor = ProcessPoolExecutor(max_workers=n_jobs)

    def claimable(task: Task) -> object | bool:
        """Return the claim's version to take over, None to create it, or False."""
        claim = snapshot.get(task.key)
        if claim is None:
            return None
        if claim.state == DONE:
            return False
        if claim.state == FAILED:
            return claim.version if retry_failed and claim.owner == owner else False
        if task.key in held:
            return False
        if claim.owner == owner or claim.stale():
            return claim.version
        return False

    def heartbeat() -> None:
        """Renew our running claims when ``HEARTBEAT_SECONDS`` have passed."""
        nonlocal last_heartbeat
        if time.monotonic() - last_heartbeat <= HEARTBEAT_SECONDS:
            return
        for task in running.values():
            version = store.put(task.key, owner, RUNNING, held.get(task.key))
            if version is not None:
                held[task.key] = version
        last_heartbeat = time.monotonic()

    def take() -> Task | None:
        """Claim the costliest claimable task. A claim someone else made first means the
        snapshot is old: read every claim again (at most every ``REFRESH_SECONDS``) rather than
        read task after task, and keep renewing our claims meanwhile."""
        nonlocal snapshot, last_refresh
        for task in ordered:
            heartbeat()
            if task.key in held:
                continue
            version = claimable(task)
            if version is False:
                continue
            new = store.put(task.key, owner, RUNNING, version)
            if new is None:  # someone else was first: theirs until the next reading says
                snapshot[task.key] = Claim("", RUNNING, now(), None)
                if time.monotonic() - last_refresh > REFRESH_SECONDS:
                    snapshot = store.claims()
                    last_refresh = time.monotonic()
                continue
            held[task.key] = new
            return task
        return None

    def submit(task: Task) -> None:
        attempts[task.key] = attempts.get(task.key, 0) + 1
        running[executor.submit(task.function, *task.arguments)] = task

    def settle(task: Task, state: str, detail: str = "") -> None:
        version = store.put(task.key, owner, state, held.pop(task.key, None), detail)
        if version is None:  # taken over meanwhile; record ours anyway, the result is the same
            current = store.claim_of(task.key)
            store.put(task.key, owner, state, None if current is None else current.version, detail)
        snapshot[task.key] = Claim(owner, state, now(), None, detail)

    try:
        while True:
            while len(running) < n_jobs:
                task = take()
                if task is None:
                    break
                submit(task)
            if not running:
                snapshot = store.claims()
                states = [snapshot.get(key) for key in by_key]
                open_ = [claim for claim in states if claim is None or claim.state == RUNNING]
                if not open_:
                    break
                if any(claim is None or claim.stale() for claim in open_):
                    continue
                report(f"[{owner}] nothing to claim; {len(open_)} jobs run elsewhere, watching")
                time.sleep(IDLE_POLL_SECONDS)
                snapshot = store.claims()
                continue
            done, _ = wait(running, timeout=60, return_when=FIRST_COMPLETED)
            broken = False
            for future in done:
                task = running.pop(future)
                try:
                    future.result()
                except BrokenProcessPool:
                    broken = True
                    if attempts[task.key] < MAX_ATTEMPTS:
                        retry.append(task)
                    else:
                        settle(task, FAILED, "its worker process died twice (out of memory?)")
                        failed += 1
                    continue
                except Exception:  # a bug in this job: record it, keep going
                    settle(task, FAILED, traceback.format_exc())
                    failed += 1
                    report(f"[{owner}] FAILED {task.key}")
                    continue
                store.upload_result(task.key, task.result)
                settle(task, DONE)
                finished += 1
            if broken:
                executor.shutdown(wait=False, cancel_futures=True)
                executor = ProcessPoolExecutor(max_workers=n_jobs)
                again = [*running.values(), *retry]
                running.clear()
                retry.clear()
                for task in again:
                    submit(task)
            heartbeat()
            if time.monotonic() - last_report > REPORT_SECONDS:
                snapshot = store.claims()
                done_here = sum(
                    by_key[key].cost
                    for key, claim in snapshot.items()
                    if key in by_key and claim.state == DONE
                )
                hours = (time.monotonic() - start) / 3600
                report(
                    f"[{owner}] {finished} done here, {failed} failed here, {len(running)} "
                    f"running; all machines: {100 * done_here / total_cost:.1f} % of the work "
                    f"done; {hours:.2f} h so far"
                )
                last_report = time.monotonic()
    finally:
        executor.shutdown(wait=False, cancel_futures=True)
    return finished, failed
