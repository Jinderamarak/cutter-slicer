import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    data_dir: Path
    # Built frontend. Not set during development, where Vite serves it.
    static_dir: Path | None = None

    @classmethod
    def from_env(cls) -> "Settings":
        static = os.environ.get("STATIC_DIR")
        return cls(
            data_dir=Path(os.environ.get("DATA_DIR") or "/data"),
            static_dir=Path(static) if static else None,
        )
