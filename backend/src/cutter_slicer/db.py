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
