from typing import Annotated

from pydantic import BaseModel, StringConstraints

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]


class Status(BaseModel):
    ok: bool
    # None if PrusaSlicer isn't available
    slicer_version: str | None
