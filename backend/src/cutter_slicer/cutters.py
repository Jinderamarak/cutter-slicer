"""The cutter library. A cutter's outline, scale and parameters are the source; its model is
generated from them and can be made again at any time."""

import hashlib
import json
import shutil
import sqlite3
import threading
import uuid
from dataclasses import asdict
from pathlib import Path

from . import geometry
from .db import Database
from .drawings import NotFound, now, read_outlines, read_row
from .events import EventHub
from .geometry import CutterError, Model, Parameters
from .messages import Message
from .schemas import Cutter, Outline


class Cutters:
    def __init__(self, db: Database, data_dir: Path, events: EventHub):
        self.db = db
        self.files = data_dir / "cutters"
        self.files.mkdir(parents=True, exist_ok=True)
        self.events = events
        # Files and their database row change together, one cutter at a time
        self.lock = threading.Lock()

    # --- Reading ---

    def all(self) -> list[Cutter]:
        with self.db.connect() as con:
            rows = con.execute(
                "SELECT * FROM cutters WHERE deleted = 0 ORDER BY created DESC, id"
            ).fetchall()
        return [_to_cutter(row) for row in rows]

    def get(self, cutter_id: str) -> Cutter:
        return _to_cutter(self._current(cutter_id))

    def file(self, cutter_id: str, name: str) -> tuple[Cutter, Path]:
        cutter = self.get(cutter_id)
        path = self.files / cutter_id / name
        if cutter.error is not None:
            raise CutterError(cutter.error)
        return cutter, path

    def model(self, cutter_id: str) -> tuple[str, bytes]:
        """The model and its hash, which belong together even if the cutter is being changed."""
        for _ in range(5):
            cutter, path = self.file(cutter_id, "model.stl")
            stl = path.read_bytes()
            if hashlib.sha256(stl).hexdigest() == cutter.stl_hash:
                return cutter.stl_hash, stl
        raise CutterError("modelDamaged")

    # --- Generating ---

    def preview_outline(
        self, drawing_id: str, outline_id: str, overrides: dict[str, float]
    ) -> Model:
        outline, mm_per_px = self._source(drawing_id, outline_id)
        return geometry.generate(
            outline.points, mm_per_px, Parameters.with_overrides(overrides), outline.closed
        )

    def preview_cutter(self, cutter_id: str, overrides: dict[str, float]) -> Model:
        with self.db.connect() as con:
            row = _row(con, cutter_id)
        return _generate(row, overrides)

    def _source(self, drawing_id: str, outline_id: str) -> tuple[Outline, float]:
        with self.db.connect() as con:
            con.execute("BEGIN")
            drawing = read_row(con, drawing_id)
            outlines = read_outlines(con, drawing_id)
        outline = next((o for o in outlines if o.id == outline_id), None)
        if outline is None:
            raise NotFound
        if drawing["mm_per_px"] is None:
            raise CutterError("drawingWithoutSize")
        return outline, drawing["mm_per_px"]

    def _current(self, cutter_id: str) -> sqlite3.Row:
        """The cutter's row, after making its model again if that is outdated."""
        with self.db.connect() as con:
            row = _row(con, cutter_id)
        if self._is_current(row):
            return row
        with self.lock:
            with self.db.connect() as con:
                row = _row(con, cutter_id)
            if self._is_current(row):  # another request was faster
                return row
            overrides = json.loads(row["parameters"])
            try:
                model, error = _generate(row, overrides), None
            except CutterError as problem:
                model, error = None, problem.message
            if model:
                self._write(cutter_id, model)
            with self.db.transaction() as con:
                _row(con, cutter_id)
                _set_model(con, cutter_id, _model_key(overrides), model, error)
                row = _row(con, cutter_id)
        self._changed(cutter_id)
        return row

    def _is_current(self, row: sqlite3.Row) -> bool:
        if row["model_key"] != _model_key(json.loads(row["parameters"])):
            return False
        folder = self.files / row["id"]
        return row["error"] is not None or (
            (folder / "model.stl").is_file() and (folder / "thumbnail.png").is_file()
        )

    def _write(self, cutter_id: str, model: Model) -> None:
        folder = self.files / cutter_id
        folder.mkdir(exist_ok=True)
        for name, data in [("model.stl", model.stl), ("thumbnail.png", model.thumbnail)]:
            # A download that is still running keeps the old file
            temporary = folder / f"{name}.{uuid.uuid4().hex}.tmp"
            temporary.write_bytes(data)
            temporary.replace(folder / name)

    # --- Changing ---

    def create(
        self, drawing_id: str, outline_id: str, name: str, overrides: dict[str, float]
    ) -> Cutter:
        outline, mm_per_px = self._source(drawing_id, outline_id)
        model = geometry.generate(
            outline.points, mm_per_px, Parameters.with_overrides(overrides), outline.closed
        )
        cutter_id = str(uuid.uuid4())
        created = now()
        try:
            self._write(cutter_id, model)
            with self.db.transaction() as con:
                read_row(con, drawing_id)
                con.execute(
                    "INSERT INTO cutters (id, name, drawing_id, points, closed, mm_per_px,"
                    " parameters, created, updated) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        cutter_id,
                        name,
                        drawing_id,
                        json.dumps(outline.points),
                        outline.closed,
                        mm_per_px,
                        json.dumps(overrides),
                        created,
                        created,
                    ),
                )
                _set_model(con, cutter_id, _model_key(overrides), model, None)
        except BaseException:
            shutil.rmtree(self.files / cutter_id, ignore_errors=True)
            raise
        self._changed(cutter_id)
        return self.get(cutter_id)

    def update(
        self, cutter_id: str, name: str | None, overrides: dict[str, float] | None
    ) -> Cutter:
        with self.lock:
            with self.db.connect() as con:
                row = _row(con, cutter_id)
            # Nothing changes if the new parameters don't work
            model = None if overrides is None else _generate(row, overrides)
            if model:
                self._write(cutter_id, model)
            with self.db.transaction() as con:
                _row(con, cutter_id)
                con.execute(
                    "UPDATE cutters SET name = coalesce(?, name), updated = ? WHERE id = ?",
                    (name, now(), cutter_id),
                )
                if model:
                    con.execute(
                        "UPDATE cutters SET parameters = ? WHERE id = ?",
                        (json.dumps(overrides), cutter_id),
                    )
                    _set_model(con, cutter_id, _model_key(overrides), model, None)
        self._changed(cutter_id)
        return self.get(cutter_id)

    def delete(self, cutter_id: str) -> None:
        with self.lock:
            with self.db.transaction() as con:
                _row(con, cutter_id)
                # Kept out of sight if the print history needs it, but only with the slices in it
                con.execute(
                    "UPDATE cutters SET deleted = 1, drawing_id = NULL WHERE id = ?", (cutter_id,)
                )
                con.execute(
                    "DELETE FROM slices WHERE cutter_id = ?"
                    " AND id NOT IN (SELECT slice_id FROM prints)",
                    (cutter_id,),
                )
                con.execute(
                    "DELETE FROM cutters WHERE id = ? AND id NOT IN (SELECT cutter_id FROM prints)",
                    (cutter_id,),
                )
            shutil.rmtree(self.files / cutter_id, ignore_errors=True)
        self._changed(cutter_id)

    def _changed(self, cutter_id: str) -> None:
        self.events.publish("cutter", id=cutter_id)


def _row(con: sqlite3.Connection, cutter_id: str) -> sqlite3.Row:
    row = con.execute("SELECT * FROM cutters WHERE id = ? AND deleted = 0", (cutter_id,)).fetchone()
    if row is None:
        raise NotFound
    return row


def _generate(row: sqlite3.Row, overrides: dict[str, float]) -> Model:
    points = json.loads(row["points"])
    return geometry.generate(
        points, row["mm_per_px"], Parameters.with_overrides(overrides), bool(row["closed"])
    )


def _model_key(overrides: dict[str, float]) -> str:
    """Changes whenever the model must be made again, also when a default changes."""
    return json.dumps(
        [geometry.GENERATOR_VERSION, asdict(Parameters.with_overrides(overrides))], sort_keys=True
    )


def _set_model(
    con: sqlite3.Connection, cutter_id: str, key: str, model: Model | None, error: Message | None
) -> None:
    con.execute(
        "UPDATE cutters SET model_key = ?, error = ?, stl_hash = ?, warnings = ? WHERE id = ?",
        (
            key,
            error.model_dump_json() if error else None,
            hashlib.sha256(model.stl).hexdigest() if model else None,
            json.dumps([warning.model_dump() for warning in model.warnings] if model else []),
            cutter_id,
        ),
    )
    if model:
        con.execute(
            "UPDATE cutters SET width_mm = ?, height_mm = ? WHERE id = ?",
            (model.width_mm, model.height_mm, cutter_id),
        )


def _to_cutter(row: sqlite3.Row) -> Cutter:
    fields = dict(row)
    return Cutter(
        **{name: fields[name] for name in Cutter.model_fields if name in fields}
        | {
            "parameters": json.loads(row["parameters"]),
            "warnings": json.loads(row["warnings"]),
        }
    )
