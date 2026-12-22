from typing import Annotated

from fastapi import APIRouter, Form, Request, UploadFile
from fastapi.responses import FileResponse

from ..core.files import safe_file_name
from ..core.schemas import Name
from ..dependencies import profiles_of, slices_of
from .prusaslicer import MAX_PROFILE_BYTES
from .schemas import Material, NozzleSize, Profile, Slice, SliceRequest, UpdateProfileRequest

router = APIRouter()


@router.get("/profiles")
def list_profiles(request: Request) -> list[Profile]:
    return profiles_of(request).all()


@router.post("/profiles", status_code=201)
def upload_profile(
    request: Request,
    name: Annotated[Name, Form()],
    material: Annotated[Material, Form()],
    nozzle_mm: Annotated[NozzleSize, Form()],
    config: UploadFile,
) -> Profile:
    data = config.file.read(MAX_PROFILE_BYTES + 1)
    return profiles_of(request).create(name, material, nozzle_mm, data)


@router.put("/profiles/{profile_id}")
def replace_profile(request: Request, profile_id: str, config: UploadFile) -> Profile:
    return profiles_of(request).replace(profile_id, config.file.read(MAX_PROFILE_BYTES + 1))


@router.patch("/profiles/{profile_id}")
def update_profile(request: Request, profile_id: str, body: UpdateProfileRequest) -> Profile:
    return profiles_of(request).update(profile_id, body)


@router.delete("/profiles/{profile_id}", status_code=204)
def delete_profile(request: Request, profile_id: str) -> None:
    profiles_of(request).delete(profile_id)
    slices_of(request).remove_unused_files()


@router.get("/cutters/{cutter_id}/slices")
def list_slices(request: Request, cutter_id: str) -> list[Slice]:
    return slices_of(request).for_cutter(cutter_id)


@router.post("/slices", status_code=202)
def create_slice(request: Request, body: SliceRequest) -> Slice:
    return slices_of(request).create(body.cutter_id, body.profile_id)


@router.get("/slices/{slice_id}")
def get_slice(request: Request, slice_id: str) -> Slice:
    return slices_of(request).get(slice_id)


@router.get("/slices/{slice_id}/gcode", response_class=FileResponse)
def get_slice_gcode(request: Request, slice_id: str) -> FileResponse:
    name, path = slices_of(request).gcode(slice_id)
    return FileResponse(path, media_type="text/x-gcode", filename=f"{safe_file_name(name)}.gcode")
