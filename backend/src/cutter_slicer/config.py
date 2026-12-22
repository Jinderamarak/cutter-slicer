import os
from dataclasses import dataclass, field
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    data_dir: Path
    # Built frontend. Not set during development, where Vite serves it.
    static_dir: Path | None = None
    # The command that runs PrusaSlicer
    slicer: tuple[str, ...] = ("prusa-slicer",)
    # Printing is off without it
    octoprint_url: str | None = None
    octoprint_api_key: str = field(default="", repr=False)
    # Scanning is off without it
    scanner_url: str | None = None

    @classmethod
    def from_env(cls) -> "Settings":
        static = os.environ.get("STATIC_DIR")
        return cls(
            data_dir=Path(os.environ.get("DATA_DIR") or "/data"),
            static_dir=Path(static) if static else None,
            slicer=(os.environ.get("PRUSA_SLICER") or "prusa-slicer",),
            octoprint_url=os.environ.get("OCTOPRINT_URL", "").strip() or None,
            octoprint_api_key=os.environ.get("OCTOPRINT_API_KEY", "").strip(),
            scanner_url=os.environ.get("SCANNER_URL", "").strip() or None,
        )
