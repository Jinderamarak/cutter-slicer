from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from ..core.messages import Message
from ..core.schemas import Name

Material = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=50)]
NozzleSize = Annotated[float, Field(gt=0, le=5, allow_inf_nan=False)]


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
