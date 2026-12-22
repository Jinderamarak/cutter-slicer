from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from ..core.messages import Message
from ..core.schemas import Name

Coordinate = Annotated[float, Field(ge=-1e6, le=1e6, allow_inf_nan=False)]
Point = tuple[Coordinate, Coordinate]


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
