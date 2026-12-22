from typing import Literal

from pydantic import BaseModel, ConfigDict

from ..core.messages import Message


class Scan(BaseModel):
    model_config = ConfigDict(json_schema_serialization_defaults_required=True)

    id: str
    state: Literal["running", "done", "failed"]
    # While running: until the scanner is free, or the scan itself
    phase: Literal["waiting", "scanning"] | None = None
    # While scanning. The expected time is an estimate, and the scan can take longer.
    elapsed_seconds: float | None = None
    expected_seconds: float | None = None
    # The result
    drawing_id: str | None = None
    # Why it failed, and the technical cause if there is one
    error: Message | None = None
    details: str | None = None


class ScannerStatus(BaseModel):
    # False if scanning isn't set up on this server
    configured: bool
    # The latest one since the server started
    scan: Scan | None
