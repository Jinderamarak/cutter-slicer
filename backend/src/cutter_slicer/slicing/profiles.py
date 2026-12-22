"""PrusaSlicer profiles. Replacing one adds a revision, so that slices keep the one they used."""

import json
import sqlite3
import tempfile
import uuid
from pathlib import Path

from ..core.clock import now
from ..core.db import Database
from ..core.errors import NotFound
from ..core.events import EventHub
from ..core.messages import Message, message
from ..cutters import geometry
from ..cutters.geometry import Line, Parameters
from .prusaslicer import TEST_SECONDS, Slicer, SlicerError, check_fits, read_profile
from .prusaslicer import Profile as CheckedProfile
from .schemas import Profile, UpdateProfileRequest

# Profiles joined with their current revision
CURRENT = """
    SELECT p.id, p.name, p.material, p.nozzle_mm, p.created,
           r.id AS revision_id, r.number AS revision, r.config, r.slicer_version, r.bed_shape,
           r.created AS updated
    FROM profiles p JOIN profile_revisions r ON r.profile_id = p.id
    WHERE r.number = (SELECT max(number) FROM profile_revisions WHERE profile_id = p.id)
      AND p.deleted = 0
"""


class Profiles:
    def __init__(self, db: Database, slicer: Slicer, events: EventHub):
        self.db = db
        self.slicer = slicer
        self.events = events

    def all(self) -> list[Profile]:
        with self.db.connect() as con:
            rows = con.execute(
                f"{CURRENT} ORDER BY p.material COLLATE NOCASE, p.nozzle_mm,"
                " p.name COLLATE NOCASE, p.id"
            ).fetchall()
        return [self._to_profile(row) for row in rows]

    def get(self, profile_id: str) -> Profile:
        with self.db.connect() as con:
            return self._to_profile(read_profile_row(con, profile_id))

    def create(self, name: str, material: str, nozzle_mm: float, data: bytes) -> Profile:
        checked = self._check(data)
        profile_id = str(uuid.uuid4())
        with self.db.transaction() as con:
            con.execute(
                "INSERT INTO profiles (id, name, material, nozzle_mm, created)"
                " VALUES (?, ?, ?, ?, ?)",
                (profile_id, name, material, nozzle_mm, now()),
            )
            _add_revision(con, profile_id, 1, checked)
        self._changed(profile_id)
        return self.get(profile_id)

    def replace(self, profile_id: str, data: bytes) -> Profile:
        self.get(profile_id)
        checked = self._check(data)
        with self.db.transaction() as con:
            row = read_profile_row(con, profile_id)
            # The same file again changes nothing, so existing slices stay usable
            if (row["config"], row["slicer_version"]) != (checked.config, checked.slicer_version):
                _add_revision(con, profile_id, row["revision"] + 1, checked)
        self._changed(profile_id)
        return self.get(profile_id)

    def update(self, profile_id: str, changes: UpdateProfileRequest) -> Profile:
        """Not a new revision, because the config and the G-code made with it stay the same."""
        with self.db.transaction() as con:
            read_profile_row(con, profile_id)
            con.execute(
                "UPDATE profiles SET name = coalesce(?, name), material = coalesce(?, material),"
                " nozzle_mm = coalesce(?, nozzle_mm) WHERE id = ?",
                (changes.name, changes.material, changes.nozzle_mm, profile_id),
            )
        self._changed(profile_id)
        return self.get(profile_id)

    def delete(self, profile_id: str) -> None:
        with self.db.transaction() as con:
            read_profile_row(con, profile_id)
            # Kept out of sight if the print history needs it, but only with the slices in it
            con.execute("UPDATE profiles SET deleted = 1 WHERE id = ?", (profile_id,))
            con.execute(
                "DELETE FROM slices WHERE id NOT IN (SELECT slice_id FROM prints) AND revision_id"
                " IN (SELECT id FROM profile_revisions WHERE profile_id = ?)",
                (profile_id,),
            )
            con.execute(
                "DELETE FROM profiles WHERE id = ? AND id NOT IN (SELECT r.profile_id FROM prints p"
                " JOIN slices s ON s.id = p.slice_id JOIN profile_revisions r"
                " ON r.id = s.revision_id)",
                (profile_id,),
            )
        self._changed(profile_id)

    def _check(self, data: bytes) -> CheckedProfile:
        """Reads the file, and slices a small cutter to see that it works."""
        profile = read_profile(data)
        self.slicer.require_version()
        square = [(0, 0), (20, 0), (20, 20), (0, 20)]
        model = geometry.generate([Line(square, closed=True)], 1, Parameters.with_overrides({}))
        try:
            check_fits(model.stl, profile.bed)
            with tempfile.TemporaryDirectory() as folder:
                output = Path(folder) / "test.gcode"
                self.slicer.slice(model.stl, profile.config, output, TEST_SECONDS)
        except SlicerError as error:
            raise SlicerError("configTestFailed", reason=error.message) from error
        return profile

    def _changed(self, profile_id: str) -> None:
        self.events.publish("profile", id=profile_id)

    def _to_profile(self, row: sqlite3.Row) -> Profile:
        bed = json.loads(row["bed_shape"])
        xs, ys = zip(*bed, strict=True)
        return Profile(
            id=row["id"],
            name=row["name"],
            material=row["material"],
            nozzle_mm=row["nozzle_mm"],
            revision=row["revision"],
            slicer_version=row["slicer_version"],
            bed_width_mm=max(xs) - min(xs),
            bed_depth_mm=max(ys) - min(ys),
            warning=_version_warning(row["slicer_version"], self.slicer.version()),
            created=row["created"],
            updated=row["updated"],
        )


def read_profile_row(con: sqlite3.Connection, profile_id: str) -> sqlite3.Row:
    row = con.execute(f"{CURRENT} AND p.id = ?", (profile_id,)).fetchone()
    if row is None:
        raise NotFound
    return row


def _add_revision(
    con: sqlite3.Connection, profile_id: str, number: int, profile: CheckedProfile
) -> None:
    con.execute(
        "INSERT INTO profile_revisions"
        " (id, profile_id, number, config, slicer_version, bed_shape, created)"
        " VALUES (?, ?, ?, ?, ?, ?, ?)",
        (
            str(uuid.uuid4()),
            profile_id,
            number,
            profile.config,
            profile.slicer_version,
            json.dumps(profile.bed),
            now(),
        ),
    )


def _version_warning(exported: str | None, server: str | None) -> Message | None:
    if server is None:
        return None  # nothing can be sliced at all, which the page says once
    if exported is None:
        return message("configVersionUnknown")
    if exported.split(".")[:2] == server.split(".")[:2]:
        return None
    return message("configVersionDiffers", exported=exported, server=server)
