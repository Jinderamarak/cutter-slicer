"""Slicing jobs and the G-code they made."""

import json
import logging
import shutil
import sqlite3
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from ..core.clock import now
from ..core.db import Database
from ..core.errors import NotFound
from ..core.events import EventHub
from ..core.messages import message
from ..cutters.service import Cutters
from .profiles import read_profile_row
from .prusaslicer import Estimates, Slicer, SlicerError, check_fits, read_estimates
from .schemas import Slice

log = logging.getLogger(__name__)

# `outdated` tells whether slicing the cutter with that profile now would need a new slice
SELECT = """
    SELECT s.*, r.profile_id, p.name AS profile_name, r.number AS profile_revision,
           c.name AS cutter_name,
           s.stl_hash IS NOT c.stl_hash
             OR s.slicer_version IS NOT ?
             OR r.number < (SELECT max(number) FROM profile_revisions WHERE profile_id = p.id)
             AS outdated
    FROM slices s
    JOIN cutters c ON c.id = s.cutter_id
    JOIN profile_revisions r ON r.id = s.revision_id
    JOIN profiles p ON p.id = r.profile_id
"""


class Slices:
    def __init__(
        self, db: Database, data_dir: Path, slicer: Slicer, cutters: Cutters, events: EventHub
    ):
        self.db = db
        self.files = data_dir / "slices"
        self.files.mkdir(parents=True, exist_ok=True)
        self.slicer = slicer
        self.cutters = cutters
        self.events = events
        self.lock = threading.Lock()  # for creating slices and removing their files
        self.jobs = ThreadPoolExecutor(max_workers=1, thread_name_prefix="slice")

    def start(self) -> None:
        # Not started again by itself: slicing may be the reason for the restart
        with self.db.transaction() as con:
            con.execute(
                "UPDATE slices SET state = 'failed', error = ? WHERE state = 'slicing'",
                (message("slicingRestarted").model_dump_json(),),
            )
        self.remove_unused_files()

    def stop(self) -> None:
        self.jobs.shutdown(wait=False, cancel_futures=True)
        self.slicer.stop()

    # --- Reading ---

    def for_cutter(self, cutter_id: str) -> list[Slice]:
        """The last requested first, also if it was made earlier and used again."""
        self.cutters.get(cutter_id)  # also makes sure that the model's hash is up to date
        with self.db.connect() as con:
            rows = con.execute(
                f"{SELECT} WHERE s.cutter_id = ? ORDER BY s.requested DESC, s.rowid DESC",
                (self.slicer.version(), cutter_id),
            ).fetchall()
        return [_to_slice(row) for row in rows]

    def get(self, slice_id: str) -> Slice:
        with self.db.connect() as con:
            return _to_slice(self._row(con, slice_id))

    def gcode(self, slice_id: str) -> tuple[str, Path]:
        """A name for the download, and the file."""
        with self.db.connect() as con:
            row = self._row(con, slice_id)
        path = self._path(slice_id)
        if row["state"] != "done" or not path.is_file():
            raise NotFound
        return f"{row['cutter_name']} - {row['profile_name']}", path

    def _row(self, con: sqlite3.Connection, slice_id: str) -> sqlite3.Row:
        row = con.execute(f"{SELECT} WHERE s.id = ?", (self.slicer.version(), slice_id)).fetchone()
        if row is None:
            raise NotFound
        return row

    def _path(self, slice_id: str) -> Path:
        return self.files / slice_id / "cutter.gcode"

    # --- Changing ---

    def create(self, cutter_id: str, profile_id: str) -> Slice:
        """Starts slicing, or returns a slice that was already made from the same things."""
        version = self.slicer.require_version()
        stl_hash, stl = self.cutters.model(cutter_id)
        with self.lock:
            with self.db.transaction() as con:
                profile = read_profile_row(con, profile_id)
                same = con.execute(
                    "SELECT id, state FROM slices WHERE cutter_id = ? AND stl_hash = ?"
                    " AND revision_id = ? AND slicer_version = ? AND state != 'failed'",
                    (cutter_id, stl_hash, profile["revision_id"], version),
                ).fetchall()
                for row in same:
                    if row["state"] == "slicing" or self._path(row["id"]).is_file():
                        con.execute(
                            "UPDATE slices SET requested = ? WHERE id = ?", (now(), row["id"])
                        )
                        return _to_slice(self._row(con, row["id"]))
                if not con.execute(
                    "SELECT 1 FROM cutters WHERE id = ? AND deleted = 0", (cutter_id,)
                ).fetchone():
                    raise NotFound
                slice_id = str(uuid.uuid4())
                con.execute(
                    "INSERT INTO slices (id, cutter_id, stl_hash, revision_id, slicer_version,"
                    " state, created, requested) VALUES (?, ?, ?, ?, ?, 'slicing', ?, ?)",
                    (slice_id, cutter_id, stl_hash, profile["revision_id"], version, *[now()] * 2),
                )
        self.jobs.submit(self._run, slice_id, stl, profile["config"], profile["bed_shape"])
        self._changed(slice_id)
        return self.get(slice_id)

    def remove_unused_files(self) -> None:
        """Slices disappear from the database together with their cutter or profile."""
        with self.lock:
            with self.db.connect() as con:
                used = {row["id"] for row in con.execute("SELECT id FROM slices")}
            for folder in self.files.iterdir():
                if folder.name not in used:
                    shutil.rmtree(folder, ignore_errors=True)

    # --- Slicing job ---

    def _run(self, slice_id: str, stl: bytes, config: str, bed_shape: str) -> None:
        path = self._path(slice_id)
        estimates, error = Estimates(None, None, None), None
        try:
            with self.db.connect() as con:
                self._row(con, slice_id)
            path.parent.mkdir(exist_ok=True)
            check_fits(stl, json.loads(bed_shape))
            self.slicer.slice(stl, config, path)
            estimates = read_estimates(path)
        except NotFound:
            return  # deleted before its turn
        except SlicerError as problem:
            error = problem.message
        except Exception:
            log.exception("Slicing failed for slice %s", slice_id)
            error = message("slicingFailed")
        try:
            with self.db.transaction() as con:
                con.execute(
                    "UPDATE slices SET state = ?, error = ?, print_seconds = ?, filament_mm = ?,"
                    " filament_g = ? WHERE id = ?",
                    (
                        "failed" if error else "done",
                        error.model_dump_json() if error else None,
                        estimates.print_seconds,
                        estimates.filament_mm,
                        estimates.filament_g,
                        slice_id,
                    ),
                )
            self.remove_unused_files()  # it may have been deleted while slicing
        except (sqlite3.Error, OSError):
            log.exception("Could not record the result of slice %s", slice_id)
        self._changed(slice_id)

    def _changed(self, slice_id: str) -> None:
        self.events.publish("slice", id=slice_id)


def _to_slice(row: sqlite3.Row) -> Slice:
    fields = dict(row)
    return Slice(**{name: fields[name] for name in Slice.model_fields})
