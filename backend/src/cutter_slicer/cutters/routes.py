import base64
from dataclasses import asdict

from fastapi import APIRouter, Request
from fastapi.responses import FileResponse

from ..core.files import safe_file_name
from ..dependencies import cutters_of, slices_of
from .geometry import PARAMETERS
from .schemas import (
    Connectors,
    ConnectorsRequest,
    CreateCutterRequest,
    Cutter,
    ParameterDefaults,
    Preview,
    PreviewRequest,
    UpdateCutterRequest,
)

router = APIRouter()


@router.post("/drawings/{drawing_id}/connectors")
def suggest_connectors(request: Request, drawing_id: str, body: ConnectorsRequest) -> Connectors:
    return Connectors(
        connectors=cutters_of(request).suggest_connectors(drawing_id, body.outline_ids)
    )


@router.get("/cutters/defaults")
def get_cutter_defaults() -> ParameterDefaults:
    return ParameterDefaults(**{name: asdict(limits) for name, limits in PARAMETERS.items()})


@router.post("/cutters/preview")
def preview_cutter(request: Request, body: PreviewRequest) -> Preview:
    overrides = body.parameters.changed()
    if body.cutter_id is not None:
        model = cutters_of(request).preview_cutter(body.cutter_id, overrides)
    else:
        model = cutters_of(request).preview_outlines(body.drawing_id, body.outline_ids, overrides)
    return Preview(
        stl=base64.b64encode(model.stl).decode(),
        width_mm=model.width_mm,
        height_mm=model.height_mm,
        warnings=model.warnings,
    )


@router.get("/cutters")
def list_cutters(request: Request) -> list[Cutter]:
    return cutters_of(request).all()


@router.post("/cutters", status_code=201)
def create_cutter(request: Request, body: CreateCutterRequest) -> Cutter:
    return cutters_of(request).create(
        body.drawing_id, body.outline_ids, body.name, body.parameters.changed()
    )


@router.get("/cutters/{cutter_id}")
def get_cutter(request: Request, cutter_id: str) -> Cutter:
    return cutters_of(request).get(cutter_id)


@router.patch("/cutters/{cutter_id}")
def update_cutter(request: Request, cutter_id: str, body: UpdateCutterRequest) -> Cutter:
    overrides = None if body.parameters is None else body.parameters.changed()
    return cutters_of(request).update(cutter_id, body.name, overrides)


@router.delete("/cutters/{cutter_id}", status_code=204)
def delete_cutter(request: Request, cutter_id: str) -> None:
    cutters_of(request).delete(cutter_id)
    slices_of(request).remove_unused_files()


# These files change with the parameters, so browsers must ask again
_NO_CACHE = {"Cache-Control": "no-cache"}


@router.get("/cutters/{cutter_id}/model.stl", response_class=FileResponse)
def get_cutter_model(request: Request, cutter_id: str) -> FileResponse:
    cutter, path = cutters_of(request).file(cutter_id, "model.stl")
    name = f"{safe_file_name(cutter.name)}.stl"
    return FileResponse(path, media_type="model/stl", filename=name, headers=_NO_CACHE)


@router.get("/cutters/{cutter_id}/thumbnail", response_class=FileResponse)
def get_cutter_thumbnail(request: Request, cutter_id: str) -> FileResponse:
    return FileResponse(cutters_of(request).file(cutter_id, "thumbnail.png")[1], headers=_NO_CACHE)
