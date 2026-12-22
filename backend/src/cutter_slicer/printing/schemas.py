from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from ..core.messages import Message


class Print(BaseModel):
    model_config = ConfigDict(json_schema_serialization_defaults_required=True)

    id: str
    # None if the cutter was deleted since
    cutter_id: str | None
    cutter_name: str
    profile_name: str
    profile_revision: int
    state: Literal["slicing", "uploading", "printing", "done", "failed", "cancelled"]
    # Asked for, but not confirmed by OctoPrint yet
    cancelling: bool
    # Live values while printing, None if unknown
    percent: float | None
    elapsed_seconds: int | None
    remaining_seconds: int | None
    paused: bool
    progress_updated: datetime | None
    connection_problem: Message | None
    # Total time, once done
    print_seconds: float | None
    error: Message | None
    error_details: str | None
    created: datetime
    finished: datetime | None


class PrintRequest(BaseModel):
    cutter_id: str
    profile_id: str
    bed_clear: Annotated[Literal[True], Field(description="The user has checked the bed")]


class PrinterStatus(BaseModel):
    # False if printing isn't set up on this server
    configured: bool
    # Whether a print can be sent. The printer itself may still be off.
    ready: bool
    # Why the printer isn't ready or is off, and the technical cause if there is one
    message: Message | None
    details: str | None
