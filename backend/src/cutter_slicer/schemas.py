from datetime import datetime
from typing import Annotated, Literal

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    model_validator,
)

from .messages import Message

Coordinate = Annotated[float, Field(ge=-1e6, le=1e6, allow_inf_nan=False)]
Point = tuple[Coordinate, Coordinate]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Material = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=50)]
NozzleSize = Annotated[float, Field(gt=0, le=5, allow_inf_nan=False)]


class Outline(BaseModel):
    id: Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9-]{1,64}$")]
    points: Annotated[list[Point], Field(min_length=2, max_length=20_000)]
    closed: bool
    origin: Literal["detected", "drawn"]
    edited: bool
    # Holds the shapes it touches together as one cutter, without cutting
    connector: bool = False

    @model_validator(mode="after")
    def check_closed(self) -> "Outline":
        if self.closed and len(self.points) < 3:
            raise ValueError("A closed outline needs at least 3 points")
        if self.closed and self.connector:
            raise ValueError("A connector can't be closed")
        return self


class Calibration(BaseModel):
    a: Point
    b: Point
    distance_mm: Annotated[float, Field(gt=0, le=100_000, allow_inf_nan=False)]


class DrawingSummary(BaseModel):
    model_config = ConfigDict(json_schema_serialization_defaults_required=True)

    id: str
    name: str
    source: Literal["upload", "scan"]
    width: int
    height: int
    mm_per_px: float | None
    detection_state: Literal["running", "done", "failed"]
    detection_error: Message | None
    created: datetime
    updated: datetime


class Drawing(DrawingSummary):
    calibration: Calibration | None
    outlines: list[Outline]
    # In px. Lines whose ends are this close to another one are taken as touching it.
    join_distance: float
    # Goes up whenever the outlines change. Sent back when saving them.
    outlines_version: int


class RenameRequest(BaseModel):
    name: Name


class SaveOutlinesRequest(BaseModel):
    version: int
    outlines: Annotated[list[Outline], Field(max_length=5000)]

    @model_validator(mode="after")
    def check_ids(self) -> "SaveOutlinesRequest":
        if len({outline.id for outline in self.outlines}) != len(self.outlines):
            raise ValueError("Outline ids must be unique")
        return self


class SavedOutlines(BaseModel):
    version: int


Millimetres = Annotated[float, Field(allow_inf_nan=False)]


class ParameterOverrides(BaseModel):
    """Only the parameters the user changed. The others follow the defaults."""

    model_config = ConfigDict(extra="forbid")

    blade_thickness: Millimetres | None = None
    total_height: Millimetres | None = None
    flange_width: Millimetres | None = None
    flange_height: Millimetres | None = None

    def changed(self) -> dict[str, float]:
        return self.model_dump(exclude_none=True)


class ParameterRange(BaseModel):
    default: float
    min: float
    max: float


class ParameterDefaults(BaseModel):
    blade_thickness: ParameterRange
    total_height: ParameterRange
    flange_width: ParameterRange
    flange_height: ParameterRange


class Cutter(BaseModel):
    model_config = ConfigDict(json_schema_serialization_defaults_required=True)

    id: str
    name: str
    drawing_id: str | None
    parameters: ParameterOverrides
    # Size of the cut piece
    width_mm: float | None
    height_mm: float | None
    stl_hash: str | None
    warnings: list[Message]
    error: Message | None
    created: datetime
    updated: datetime


def _unique(ids: list[str]) -> list[str]:
    if len(set(ids)) != len(ids):
        raise ValueError("Outline ids must be unique")
    return ids


# Several outlines become one cutter
OutlineIds = Annotated[list[str], Field(min_length=1, max_length=5000), AfterValidator(_unique)]


class PreviewRequest(BaseModel):
    """From outlines of a drawing, or from an existing cutter."""

    drawing_id: str | None = None
    outline_ids: OutlineIds | None = None
    cutter_id: str | None = None
    parameters: ParameterOverrides = ParameterOverrides()

    @model_validator(mode="after")
    def check_source(self) -> "PreviewRequest":
        given = (self.drawing_id is not None, self.outline_ids is not None)
        if given != ((self.cutter_id is None,) * 2):
            raise ValueError("Give either drawing_id and outline_ids, or cutter_id")
        return self


class ConnectorsRequest(BaseModel):
    outline_ids: OutlineIds


class Connectors(BaseModel):
    """Suggested connectors that would make one cutter of the outlines, from end to end."""

    connectors: list[tuple[Point, Point]]


class Preview(BaseModel):
    stl: Annotated[str, Field(description="Binary STL in print position, as base64")]
    width_mm: float
    height_mm: float
    warnings: list[Message]


class CreateCutterRequest(BaseModel):
    drawing_id: str
    outline_ids: OutlineIds
    name: Name
    parameters: ParameterOverrides = ParameterOverrides()


class UpdateCutterRequest(BaseModel):
    name: Name | None = None
    # Replaces all changed parameters, so leaving one out resets it to its default
    parameters: ParameterOverrides | None = None


class Profile(BaseModel):
    model_config = ConfigDict(json_schema_serialization_defaults_required=True)

    id: str
    name: str
    # What the profile is for, as entered by the user
    material: str
    nozzle_mm: float
    # Goes up each time the profile is replaced
    revision: int
    # The PrusaSlicer that exported it
    slicer_version: str | None
    bed_width_mm: float
    bed_depth_mm: float
    warning: Message | None
    created: datetime
    updated: datetime


class UpdateProfileRequest(BaseModel):
    name: Name | None = None
    material: Material | None = None
    nozzle_mm: NozzleSize | None = None


class Slice(BaseModel):
    model_config = ConfigDict(json_schema_serialization_defaults_required=True)

    id: str
    cutter_id: str
    profile_id: str
    profile_name: str
    profile_revision: int
    state: Literal["slicing", "done", "failed"]
    # The cutter, profile or PrusaSlicer changed since then
    outdated: bool
    error: Message | None
    print_seconds: int | None
    filament_mm: float | None
    filament_g: float | None
    created: datetime


class SliceRequest(BaseModel):
    cutter_id: str
    profile_id: str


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


class Status(BaseModel):
    ok: bool
    # None if PrusaSlicer isn't available
    slicer_version: str | None
