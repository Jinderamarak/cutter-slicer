"""Saved drawings: storage, detection jobs and scale."""

import json
import logging
import math
import shutil
import sqlite3
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

import numpy as np
from shapely import LineString, unary_union

from . import detection, images
from .db import Database
from .events import EventHub
from .messages import UserError, message
from .schemas import Calibration, Drawing, DrawingSummary, Outline

log = logging.getLogger(__name__)

MIN_CALIBRATION_PX = 20
JOIN_DISTANCE = 0.005  # Fraction of the image diagonal


class NotFound(Exception):
    pass


class Conflict(UserError):
    """The request doesn't fit the current state."""


class CalibrationError(UserError):
    """The scale can't be worked out from the two points."""


class Drawings:
    def __init__(self, db: Database, data_dir: Path, events: EventHub):
        self.db = db
        self.files = data_dir / "drawings"
        self.files.mkdir(parents=True, exist_ok=True)
        self.events = events
        self.jobs = ThreadPoolExecutor(max_workers=1, thread_name_prefix="detect")

    def start(self) -> None:
        """Runs detections again that a restart interrupted."""
        with self.db.connect() as con:
            rows = con.execute("SELECT id FROM drawings WHERE detection_state = 'running'")
            for row in rows.fetchall():
                self.jobs.submit(self._run_detection, row["id"])

    def stop(self) -> None:
        self.jobs.shutdown(wait=False, cancel_futures=True)

    # --- Reading ---

    def all(self) -> list[DrawingSummary]:
        with self.db.connect() as con:
            rows = con.execute("SELECT * FROM drawings ORDER BY created DESC, id").fetchall()
        return [DrawingSummary(**dict(row)) for row in rows]

    def get(self, drawing_id: str) -> Drawing:
        with self.db.connect() as con:
            con.execute("BEGIN")  # one consistent view of both tables
            row = read_row(con, drawing_id)
            outlines = read_outlines(con, drawing_id)
        fields = dict(row)
        calibration = fields.pop("calibration")
        return Drawing(
            **fields,
            calibration=json.loads(calibration) if calibration else None,
            outlines=outlines,
            join_distance=join_distance(row),
        )

    def file(self, drawing_id: str, name: str) -> Path:
        with self.db.connect() as con:
            row = read_row(con, drawing_id)
        path = self.files / row["id"] / name
        if not path.is_file():
            raise NotFound
        return path

    # --- Changing ---

    def create(
        self,
        data: bytes,
        name: str,
        source: Literal["upload", "scan"] = "upload",
        mm_per_px: float | None = None,
    ) -> Drawing:
        loaded = images.load_image(data)
        drawing_id = str(uuid.uuid4())
        folder = self.files / drawing_id
        folder.mkdir()
        try:
            image_file = f"original.{loaded.extension}"
            (folder / image_file).write_bytes(data)
            (folder / "display.jpg").write_bytes(images.as_jpeg(loaded.image, images.DISPLAY_SIDE))
            (folder / "thumbnail.jpg").write_bytes(
                images.as_jpeg(loaded.image, images.THUMBNAIL_SIDE, quality=80)
            )
            created = now()
            with self.db.transaction() as con:
                con.execute(
                    "INSERT INTO drawings (id, name, source, image_file, width, height,"
                    " mm_per_px, detection_state, created, updated)"
                    " VALUES (?, ?, ?, ?, ?, ?, ?, 'running', ?, ?)",
                    (
                        drawing_id,
                        name,
                        source,
                        image_file,
                        *loaded.image.size,
                        mm_per_px,
                        created,
                        created,
                    ),
                )
        except BaseException:
            shutil.rmtree(folder, ignore_errors=True)
            raise
        self._changed(drawing_id)
        self.jobs.submit(self._run_detection, drawing_id)
        return self.get(drawing_id)

    def rename(self, drawing_id: str, name: str) -> Drawing:
        self._update(drawing_id, "name = ?", name)
        return self.get(drawing_id)

    def delete(self, drawing_id: str) -> None:
        with self.db.transaction() as con:
            read_row(con, drawing_id)
            cutters = con.execute(
                "SELECT name FROM cutters WHERE drawing_id = ? ORDER BY name", (drawing_id,)
            ).fetchall()
            if cutters:
                names = ", ".join(f'"{row["name"]}"' for row in cutters)
                raise Conflict("drawingHasCutters", names=names)
            con.execute("DELETE FROM drawings WHERE id = ?", (drawing_id,))
        shutil.rmtree(self.files / drawing_id, ignore_errors=True)
        self._changed(drawing_id)

    def calibrate(self, drawing_id: str, calibration: Calibration) -> Drawing:
        distance_px = math.dist(calibration.a, calibration.b)
        if distance_px < MIN_CALIBRATION_PX:
            raise CalibrationError("calibrationTooClose")
        self._update(
            drawing_id,
            "mm_per_px = ?, calibration = ?",
            calibration.distance_mm / distance_px,
            calibration.model_dump_json(),
        )
        return self.get(drawing_id)

    def save_outlines(self, drawing_id: str, version: int, outlines: list[Outline]) -> int:
        with self.db.transaction() as con:
            row = read_row(con, drawing_id)
            if row["detection_state"] == "running":
                raise Conflict("detectionRunning")
            if row["outlines_version"] != version:
                raise Conflict("outlinesChanged")
            _replace_outlines(con, drawing_id, outlines)
        self._changed(drawing_id)
        return version + 1

    def detect(self, drawing_id: str) -> Drawing:
        with self.db.transaction() as con:
            row = read_row(con, drawing_id)
            if row["detection_state"] == "running":
                raise Conflict("detectionAlreadyRunning")
            con.execute(
                "UPDATE drawings SET detection_state = 'running', detection_error = NULL"
                " WHERE id = ?",
                (drawing_id,),
            )
        self._changed(drawing_id)
        self.jobs.submit(self._run_detection, drawing_id)
        return self.get(drawing_id)

    # --- Detection job ---

    def _run_detection(self, drawing_id: str) -> None:
        try:
            with self.db.connect() as con:
                row = read_row(con, drawing_id)
            image = images.load_image((self.files / drawing_id / row["image_file"]).read_bytes())
            found = _to_outlines(detection.detect(np.asarray(image.image)))
            with self.db.transaction() as con:
                read_row(con, drawing_id)
                kept = [
                    o for o in read_outlines(con, drawing_id) if o.origin == "drawn" or o.edited
                ]
                size = math.hypot(row["width"], row["height"])
                _replace_outlines(con, drawing_id, kept + _without_copies(found, kept, size))
                con.execute(
                    "UPDATE drawings SET detection_state = 'done' WHERE id = ?", (drawing_id,)
                )
        except NotFound:
            return  # deleted in the meantime
        except Exception:
            log.exception("Detection failed for drawing %s", drawing_id)
            try:
                with self.db.transaction() as con:
                    con.execute(
                        "UPDATE drawings SET detection_state = 'failed', detection_error = ?"
                        " WHERE id = ?",
                        (message("detectionFailed").model_dump_json(), drawing_id),
                    )
            except sqlite3.Error:
                log.exception("Could not record the failure")
                return
        self._changed(drawing_id)

    # --- Helpers ---

    def _update(self, drawing_id: str, assignments: str, *values: object) -> None:
        with self.db.transaction() as con:
            read_row(con, drawing_id)
            con.execute(
                f"UPDATE drawings SET {assignments}, updated = ? WHERE id = ?",
                (*values, now(), drawing_id),
            )
        self._changed(drawing_id)

    def _changed(self, drawing_id: str) -> None:
        self.events.publish("drawing", id=drawing_id)


def now() -> str:
    return datetime.now(UTC).isoformat()


def read_row(con: sqlite3.Connection, drawing_id: str) -> sqlite3.Row:
    row = con.execute("SELECT * FROM drawings WHERE id = ?", (drawing_id,)).fetchone()
    if row is None:
        raise NotFound
    return row


def read_outlines(con: sqlite3.Connection, drawing_id: str) -> list[Outline]:
    rows = con.execute(
        "SELECT * FROM outlines WHERE drawing_id = ? ORDER BY position", (drawing_id,)
    )
    return [
        Outline(
            id=row["id"],
            points=json.loads(row["points"]),
            closed=row["closed"],
            origin=row["origin"],
            edited=row["edited"],
            connector=row["connector"],
        )
        for row in rows
    ]


def join_distance(drawing: sqlite3.Row) -> float:
    return JOIN_DISTANCE * math.hypot(drawing["width"], drawing["height"])


def _replace_outlines(con: sqlite3.Connection, drawing_id: str, outlines: list[Outline]) -> None:
    con.execute("DELETE FROM outlines WHERE drawing_id = ?", (drawing_id,))
    con.executemany(
        "INSERT INTO outlines (drawing_id, id, position, points, closed, origin, edited,"
        " connector) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        [
            (
                drawing_id,
                o.id,
                i,
                json.dumps(o.points),
                o.closed,
                o.origin,
                o.edited,
                o.connector,
            )
            for i, o in enumerate(outlines)
        ],
    )
    con.execute(
        "UPDATE drawings SET outlines_version = outlines_version + 1, updated = ? WHERE id = ?",
        (now(), drawing_id),
    )


def _to_outlines(paths: list[detection.Path]) -> list[Outline]:
    return [
        Outline(
            id=str(uuid.uuid4()),
            points=[(round(float(x), 2), round(float(y), 2)) for x, y in path.points],
            closed=path.closed,
            origin="detected",
            edited=False,
        )
        for path in paths
    ]


def _without_copies(found: list[Outline], kept: list[Outline], diagonal: float) -> list[Outline]:
    """Leaves out lines that the user already has as a detected and then edited outline."""
    lines = [outline_line(outline) for outline in kept if outline.origin == "detected"]
    if not lines:
        return found
    area = unary_union([line.buffer(0.005 * diagonal) for line in lines])
    return [
        outline
        for outline in found
        if (line := outline_line(outline)).intersection(area).length < 0.8 * line.length
    ]


def outline_line(outline: Outline) -> LineString:
    return LineString(outline.points + outline.points[:1] if outline.closed else outline.points)
