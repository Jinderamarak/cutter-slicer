"""Prints: slicing, sending to OctoPrint, and following them to the end.

One background thread takes a print through all its states. Other threads only create prints and
ask for them to be cancelled.
"""

import logging
import re
import sqlite3
import threading
import time
import unicodedata
import uuid
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime

from .db import Database
from .drawings import Conflict, NotFound, now
from .events import EventHub
from .octoprint import FOLDER, OctoPrint, OctoPrintError, UnclearStart
from .schemas import Print, PrinterStatus
from .slices import Slices

log = logging.getLogger(__name__)

POLL_SECONDS = 2
# How many times to look for a trace of a print that OctoPrint says nothing about
UNKNOWN_POLLS = 5
# How long to wait for OctoPrint when it isn't clear whether a print started
UNCLEAR_SECONDS = 120
# How long a printer that was off may take to connect to OctoPrint
CONNECT_SECONDS = 60

SELECT = """
    SELECT p.*, c.name AS cutter_name, c.deleted AS cutter_deleted,
           f.name AS profile_name, r.number AS profile_revision
    FROM prints p
    JOIN cutters c ON c.id = p.cutter_id
    JOIN slices s ON s.id = p.slice_id
    JOIN profile_revisions r ON r.id = s.revision_id
    JOIN profiles f ON f.id = r.profile_id
"""
ACTIVE = "('slicing', 'uploading', 'printing')"


@dataclass(frozen=True)
class Progress:
    """What OctoPrint said last. Kept in memory only."""

    percent: float | None = None
    elapsed: int | None = None
    remaining: int | None = None
    paused: bool = False
    updated: str | None = None
    # Why there is no news from OctoPrint
    problem: str | None = None


class Stopped(Exception):
    """The app is shutting down. The print goes on and is picked up again after the restart."""


class Prints:
    def __init__(self, db: Database, slices: Slices, octoprint: OctoPrint | None, events: EventHub):
        self.db = db
        self.slices = slices
        self.octoprint = octoprint
        self.events = events
        self.lock = threading.Lock()  # for starting prints
        self.jobs = ThreadPoolExecutor(max_workers=1, thread_name_prefix="print")
        self.progress: dict[str, Progress] = {}
        self._wake = threading.Event()
        self._stopping = False

    def start(self) -> None:
        with self.db.connect() as con:
            rows = con.execute(f"SELECT id, state FROM prints WHERE state IN {ACTIVE}").fetchall()
        for row in rows:
            if row["state"] == "slicing":
                self._finish(row["id"], "failed", "The server was restarted while slicing.")
            elif self.octoprint is None:
                self._finish(
                    row["id"], "failed", "OctoPrint isn't set up any more. Outcome unknown."
                )
            else:
                self.jobs.submit(self._run, row["id"], resumed=row["state"])

    def stop(self) -> None:
        self._stopping = True
        self._wake.set()
        self.jobs.shutdown(wait=True, cancel_futures=True)
        if self.octoprint:
            self.octoprint.close()

    # --- Reading ---

    def printer(self) -> PrinterStatus:
        """Whether a print could be sent now."""
        if self.octoprint is None:
            return PrinterStatus(configured=False, ready=False, message=None, details=None)
        try:
            printer = self.octoprint.check_ready()
        except OctoPrintError as error:
            return PrinterStatus(
                configured=True, ready=False, message=str(error), details=error.details
            )
        if not printer.connected:
            return PrinterStatus(
                configured=True,
                ready=True,
                message="The printer is off or disconnected. OctoPrint will try to turn it on.",
                details=printer.text or None,
            )
        return PrinterStatus(configured=True, ready=True, message=None, details=None)

    def all(self) -> list[Print]:
        with self.db.connect() as con:
            rows = con.execute(f"{SELECT} ORDER BY p.rowid DESC").fetchall()
        return [self._to_print(row) for row in rows]

    def get(self, print_id: str) -> Print:
        with self.db.connect() as con:
            return self._to_print(_row(con, print_id))

    # --- Starting and cancelling ---

    def create(self, cutter_id: str, profile_id: str) -> Print:
        if self.octoprint is None:
            raise Conflict("OctoPrint isn't set up on the server.")
        with self.lock:
            with self.db.connect() as con:
                if con.execute(f"SELECT 1 FROM prints WHERE state IN {ACTIVE}").fetchone():
                    raise Conflict("Another print is still running.")
            try:
                self.octoprint.check_ready()
            except OctoPrintError as error:
                raise Conflict(str(error)) from error
            slice_ = self.slices.create(cutter_id, profile_id)
            print_id = str(uuid.uuid4())
            with self.db.transaction() as con:
                cutter = con.execute(
                    "SELECT name FROM cutters WHERE id = ? AND deleted = 0", (cutter_id,)
                ).fetchone()
                if cutter is None:
                    raise NotFound
                if not con.execute("SELECT 1 FROM slices WHERE id = ?", (slice_.id,)).fetchone():
                    raise NotFound  # the profile was deleted just now
                con.execute(
                    "INSERT INTO prints (id, cutter_id, slice_id, state, octoprint_path, created)"
                    " VALUES (?, ?, ?, 'slicing', ?, ?)",
                    (print_id, cutter_id, slice_.id, _path(cutter["name"], print_id), now()),
                )
        self.jobs.submit(self._run, print_id)
        self._changed(print_id)
        return self.get(print_id)

    def cancel(self, print_id: str) -> Print:
        """The background thread does the cancelling, and keeps trying if OctoPrint is away."""
        with self.db.transaction() as con:
            _row(con, print_id)
            changed = con.execute(
                f"UPDATE prints SET cancel_requested = 1 WHERE id = ? AND state IN {ACTIVE}",
                (print_id,),
            ).rowcount
        if not changed:
            raise Conflict("This print has already ended.")
        self._wake.set()
        self._changed(print_id)
        return self.get(print_id)

    # --- The background thread ---

    def _run(self, print_id: str, resumed: str | None = None) -> None:
        try:
            with self.db.connect() as con:
                row = _row(con, print_id)
            path = row["octoprint_path"]
            if resumed is None and not self._send(print_id, row["slice_id"], path):
                return
            if resumed == "uploading" and not self._has_started(print_id, path):
                return
            self._follow(print_id, path)
        except Stopped:
            pass
        except OctoPrintError as error:
            self._finish(print_id, "failed", str(error), error.details)
        except Exception as error:
            log.exception("Print %s failed", print_id)
            self._finish(
                print_id,
                "failed",
                "A problem on the server interrupted this. Check the printer.",
                f"{type(error).__name__}: {error}",
            )
        finally:
            self.progress.pop(print_id, None)

    def _send(self, print_id: str, slice_id: str, path: str) -> bool:
        """Slices and uploads. False if the print has ended before it began."""
        while (slice_ := self.slices.get(slice_id)).state == "slicing":
            if self._cancel_requested(print_id):
                self._finish(print_id, "cancelled")
                return False
            self._wait(0.25)
        if self._stopping:
            raise Stopped
        if slice_.state == "failed":
            self._finish(print_id, "failed", slice_.error)
            return False
        # Slicing takes a while, so the printer may have been used for something else
        printer = self.octoprint.check_ready()
        with self.db.transaction() as con:
            going = con.execute(
                "UPDATE prints SET state = 'uploading' WHERE id = ? AND cancel_requested = 0",
                (print_id,),
            ).rowcount
        if not going:
            self._finish(print_id, "cancelled")
            return False
        self._changed(print_id)
        try:
            if not self.octoprint.print_file(self.slices.gcode(slice_id)[1], path):
                if printer.connected:
                    raise OctoPrintError(
                        "OctoPrint received the file but didn't start the print. The printer may"
                        " have become busy or disconnected, or the API key may not be allowed to"
                        " print."
                    )
                if not self._start_when_connected(print_id, path):
                    self._finish(print_id, "cancelled")
                    return False
        except UnclearStart:
            return self._has_started(print_id, path)
        self._printing(print_id)
        return True

    def _start_when_connected(self, print_id: str, path: str) -> bool:
        """Starts an uploaded file once the printer is on. False if it was cancelled before."""
        deadline = time.monotonic() + CONNECT_SECONDS
        while True:
            try:
                printer = self.octoprint.printer()
                ours = printer.busy and self.octoprint.job().path == path
                details = printer.text
            except OctoPrintError as error:
                printer, details = None, str(error)
            if printer and printer.busy:
                if ours:
                    return True
                raise OctoPrintError("The printer is busy with another print.")
            if self._cancel_requested(print_id):
                return False
            if printer and printer.connected and self.octoprint.start_file(path):
                return True
            if time.monotonic() >= deadline:
                raise OctoPrintError(
                    "The printer didn't connect to OctoPrint. Check that it has power, and that"
                    " PSU Control turns it on for uploads.",
                    details or None,
                )
            self._wait(POLL_SECONDS)

    def _has_started(self, print_id: str, path: str) -> bool:
        """Finds out whether an interrupted request led to a print."""
        attempts = 0
        waited = 0.0
        while attempts < UNKNOWN_POLLS and waited < UNCLEAR_SECONDS:
            try:
                if self._is_printing(path) or self.octoprint.outcome(path):
                    self._printing(print_id)
                    return True
                attempts += 1
            except OctoPrintError as error:
                self._report(print_id, Progress(problem=str(error)))
            self._wait(POLL_SECONDS)
            waited += POLL_SECONDS
        if self._cancel_requested(print_id) and attempts == UNKNOWN_POLLS:
            self._finish(print_id, "cancelled")
        else:
            self._finish(
                print_id,
                "failed",
                "Sending the print to OctoPrint was interrupted, and it doesn't seem to have"
                " started. Check the printer.",
            )
        return False

    def _is_printing(self, path: str) -> bool:
        return self.octoprint.printer().busy and self.octoprint.job().path == path

    def _follow(self, print_id: str, path: str) -> None:
        """Watches a started print until it ends."""
        unknown = 0
        progress = Progress()
        while True:
            try:
                printer, job = self.octoprint.printer(), self.octoprint.job()
                if printer.busy and job.path == path:
                    unknown = 0
                    if not printer.cancelling and self._cancel_requested(print_id):
                        self.octoprint.cancel()
                    progress = Progress(
                        job.percent, job.elapsed, job.remaining, printer.paused, now()
                    )
                elif outcome := self.octoprint.outcome(path):
                    self._ended(print_id, outcome.success, outcome.seconds, printer)
                    return
                else:
                    # The record can be a moment late, and so can the start of the print
                    unknown += 1
                    if unknown >= UNKNOWN_POLLS:
                        self._finish(print_id, "failed", "Outcome unknown. Check the printer.")
                        return
            except OctoPrintError as error:
                # The printer is probably still working
                progress = Progress(updated=progress.updated, problem=str(error))
            self._report(print_id, progress)
            self._wait(POLL_SECONDS)

    def _ended(self, print_id: str, success: bool, seconds: float | None, printer) -> None:
        if success:
            self._finish(print_id, "done", seconds=seconds)
        elif self._cancel_requested(print_id) or printer.connected:
            # Without a problem at the printer, somebody cancelled it in OctoPrint
            self._finish(print_id, "cancelled")
        else:
            self._finish(
                print_id,
                "failed",
                "The print stopped because of a problem with the printer or its connection.",
                printer.text or None,
            )

    def _wait(self, seconds: float) -> None:
        """Returns early when a print should be cancelled."""
        self._wake.wait(seconds)
        self._wake.clear()
        if self._stopping:
            raise Stopped

    # --- Changes ---

    def _cancel_requested(self, print_id: str) -> bool:
        with self.db.connect() as con:
            return bool(_row(con, print_id)["cancel_requested"])

    def _printing(self, print_id: str) -> None:
        with self.db.transaction() as con:
            con.execute(
                "UPDATE prints SET state = 'printing', started = ? WHERE id = ?", (now(), print_id)
            )
        self._changed(print_id)

    def _finish(
        self,
        print_id: str,
        state: str,
        error: str | None = None,
        details: str | None = None,
        seconds: float | None = None,
    ) -> None:
        with self.db.transaction() as con:
            con.execute(
                "UPDATE prints SET state = ?, error = ?, error_details = ?, print_seconds = ?,"
                " finished = ? WHERE id = ?",
                (state, error, details, seconds, now(), print_id),
            )
        self.progress.pop(print_id, None)
        if state == "failed":
            log.warning("Print %s failed: %s %s", print_id, error, details or "")
        else:
            log.info("Print %s: %s", print_id, state)
        self._changed(print_id)

    def _report(self, print_id: str, progress: Progress) -> None:
        self.progress[print_id] = progress
        self._changed(print_id)

    def _changed(self, print_id: str) -> None:
        self.events.publish("print", id=print_id)

    def _to_print(self, row: sqlite3.Row) -> Print:
        progress = self.progress.get(row["id"], Progress())
        return Print(
            id=row["id"],
            cutter_id=None if row["cutter_deleted"] else row["cutter_id"],
            cutter_name=row["cutter_name"],
            profile_name=row["profile_name"],
            profile_revision=row["profile_revision"],
            state=row["state"],
            cancelling=row["cancel_requested"] and row["finished"] is None,
            percent=progress.percent,
            elapsed_seconds=progress.elapsed,
            remaining_seconds=progress.remaining,
            paused=progress.paused,
            progress_updated=progress.updated and datetime.fromisoformat(progress.updated),
            connection_problem=progress.problem,
            print_seconds=row["print_seconds"],
            error=row["error"],
            error_details=row["error_details"],
            created=row["created"],
            finished=row["finished"],
        )


def _row(con: sqlite3.Connection, print_id: str) -> sqlite3.Row:
    row = con.execute(f"{SELECT} WHERE p.id = ?", (print_id,)).fetchone()
    if row is None:
        raise NotFound
    return row


def _path(cutter_name: str, print_id: str) -> str:
    """A unique file name, in plain letters so that OctoPrint keeps it as it is."""
    plain = unicodedata.normalize("NFKD", cutter_name).encode("ascii", "ignore").decode().lower()
    words = re.sub(r"[^a-z0-9]+", "-", plain).strip("-")[:40].strip("-") or "cutter"
    return f"{FOLDER}/{words}-{print_id[:8]}.gcode"
