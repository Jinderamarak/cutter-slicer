import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

# Each entry upgrades the database by one version. Only ever append to this list.
MIGRATIONS = [
    """
    CREATE TABLE drawings (
        id TEXT PRIMARY KEY,
        name TEXT NOT NULL,
        source TEXT NOT NULL CHECK (source IN ('upload', 'scan')),
        image_file TEXT,
        width INTEGER NOT NULL,
        height INTEGER NOT NULL,
        mm_per_px REAL,
        calibration TEXT,
        detection_state TEXT NOT NULL CHECK (detection_state IN ('running', 'done', 'failed')),
        detection_error TEXT,
        outlines_version INTEGER NOT NULL DEFAULT 0,
        created TEXT NOT NULL,
        updated TEXT NOT NULL
    );
    CREATE TABLE outlines (
        drawing_id TEXT NOT NULL REFERENCES drawings(id) ON DELETE CASCADE,
        id TEXT NOT NULL,
        position INTEGER NOT NULL,
        points TEXT NOT NULL,
        closed INTEGER NOT NULL,
        origin TEXT NOT NULL CHECK (origin IN ('detected', 'drawn')),
        edited INTEGER NOT NULL,
        PRIMARY KEY (drawing_id, id)
    );
    """,
    """
    CREATE TABLE cutters (
        id TEXT PRIMARY KEY,
        name TEXT NOT NULL,
        drawing_id TEXT REFERENCES drawings(id) ON DELETE SET NULL,
        points TEXT NOT NULL,
        mm_per_px REAL NOT NULL,
        parameters TEXT NOT NULL,
        model_key TEXT,
        stl_hash TEXT,
        width_mm REAL,
        height_mm REAL,
        warnings TEXT NOT NULL DEFAULT '[]',
        error TEXT,
        created TEXT NOT NULL,
        updated TEXT NOT NULL
    );
    CREATE INDEX cutters_by_drawing ON cutters (drawing_id);
    """,
    """
    CREATE TABLE profiles (
        id TEXT PRIMARY KEY,
        name TEXT NOT NULL,
        is_default INTEGER NOT NULL,
        created TEXT NOT NULL
    );
    CREATE UNIQUE INDEX one_default_profile ON profiles (is_default) WHERE is_default = 1;
    CREATE TABLE profile_revisions (
        id TEXT PRIMARY KEY,
        profile_id TEXT NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
        number INTEGER NOT NULL,
        config TEXT NOT NULL,
        slicer_version TEXT,
        bed_shape TEXT NOT NULL,
        created TEXT NOT NULL,
        UNIQUE (profile_id, number)
    );
    CREATE TABLE slices (
        id TEXT PRIMARY KEY,
        cutter_id TEXT NOT NULL REFERENCES cutters(id) ON DELETE CASCADE,
        stl_hash TEXT NOT NULL,
        revision_id TEXT NOT NULL REFERENCES profile_revisions(id) ON DELETE CASCADE,
        slicer_version TEXT NOT NULL,
        state TEXT NOT NULL CHECK (state IN ('slicing', 'done', 'failed')),
        error TEXT,
        print_seconds INTEGER,
        filament_mm REAL,
        filament_g REAL,
        created TEXT NOT NULL
    );
    CREATE INDEX slices_by_cutter ON slices (cutter_id);
    CREATE INDEX slices_by_revision ON slices (revision_id);
    """,
    """
    ALTER TABLE cutters ADD COLUMN deleted INTEGER NOT NULL DEFAULT 0;
    ALTER TABLE profiles ADD COLUMN deleted INTEGER NOT NULL DEFAULT 0;
    CREATE TABLE prints (
        id TEXT PRIMARY KEY,
        cutter_id TEXT NOT NULL REFERENCES cutters(id),
        slice_id TEXT NOT NULL REFERENCES slices(id),
        state TEXT NOT NULL
            CHECK (state IN ('slicing', 'uploading', 'printing', 'done', 'failed', 'cancelled')),
        octoprint_path TEXT NOT NULL UNIQUE,
        cancel_requested INTEGER NOT NULL DEFAULT 0,
        error TEXT,
        error_details TEXT,
        print_seconds REAL,
        created TEXT NOT NULL,
        started TEXT,
        finished TEXT
    );
    CREATE INDEX prints_by_cutter ON prints (cutter_id);
    CREATE INDEX prints_by_slice ON prints (slice_id);
    """,
    """
    ALTER TABLE cutters ADD COLUMN closed INTEGER NOT NULL DEFAULT 1;
    """,
    """
    ALTER TABLE cutters ADD COLUMN lines TEXT NOT NULL DEFAULT '[]';
    UPDATE cutters SET lines = json_array(json_object(
        'points', json(points), 'closed', json(CASE closed WHEN 0 THEN 'false' ELSE 'true' END)
    ));
    ALTER TABLE cutters DROP COLUMN points;
    ALTER TABLE cutters DROP COLUMN closed;
    """,
    """
    ALTER TABLE outlines ADD COLUMN connector INTEGER NOT NULL DEFAULT 0;
    """,
    # The defaults are only for profiles from before; new ones always say what they are for
    """
    ALTER TABLE profiles ADD COLUMN material TEXT NOT NULL DEFAULT 'PLA';
    ALTER TABLE profiles ADD COLUMN nozzle_mm REAL NOT NULL DEFAULT 0.4;
    DROP INDEX one_default_profile;
    ALTER TABLE profiles DROP COLUMN is_default;
    ALTER TABLE slices ADD COLUMN requested TEXT NOT NULL DEFAULT '';
    UPDATE slices SET requested = created;
    """,
]


class Database:
    def __init__(self, path: Path):
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as con:
            con.execute("PRAGMA journal_mode = WAL")
            version = con.execute("PRAGMA user_version").fetchone()[0]
            if version > len(MIGRATIONS):
                raise RuntimeError("The database was created by a newer version of the app")
            for number, script in enumerate(MIGRATIONS[version:], start=version + 1):
                con.executescript(f"BEGIN; {script} PRAGMA user_version = {number}; COMMIT;")

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        con = sqlite3.connect(self.path, timeout=10, isolation_level=None)
        try:
            con.row_factory = sqlite3.Row
            con.execute("PRAGMA foreign_keys = ON")
            yield con
        finally:
            con.close()

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        with self.connect() as con:
            con.execute("BEGIN IMMEDIATE")
            try:
                yield con
            except BaseException:
                con.execute("ROLLBACK")
                raise
            con.execute("COMMIT")
