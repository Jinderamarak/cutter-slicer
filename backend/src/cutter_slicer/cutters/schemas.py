from datetime import datetime
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, model_validator

from ..core.messages import Message
from ..core.schemas import Name
from ..drawings.schemas import Point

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
