from pathlib import Path

from fastapi import APIRouter, Request, UploadFile
from fastapi.responses import FileResponse

from ..dependencies import drawings_of
from .images import MAX_UPLOAD_BYTES
from .schemas import (
    Calibration,
    Drawing,
    DrawingSummary,
    RenameRequest,
    SavedOutlines,
    SaveOutlinesRequest,
)

router = APIRouter()


@router.get("/drawings")
def list_drawings(request: Request) -> list[DrawingSummary]:
    return drawings_of(request).all()


@router.post("/drawings", status_code=201)
def upload_drawing(request: Request, image: UploadFile) -> Drawing:
    data = image.file.read(MAX_UPLOAD_BYTES + 1)
    name = Path((image.filename or "").replace("\\", "/")).stem.strip()[:200] or "Drawing"
    return drawings_of(request).create(data, name)


@router.get("/drawings/{drawing_id}")
def get_drawing(request: Request, drawing_id: str) -> Drawing:
    return drawings_of(request).get(drawing_id)


@router.patch("/drawings/{drawing_id}")
def rename_drawing(request: Request, drawing_id: str, body: RenameRequest) -> Drawing:
    return drawings_of(request).rename(drawing_id, body.name)


@router.delete("/drawings/{drawing_id}", status_code=204)
def delete_drawing(request: Request, drawing_id: str) -> None:
    drawings_of(request).delete(drawing_id)


# A drawing's image never changes, so browsers can keep it
_CACHE = {"Cache-Control": "private, max-age=31536000, immutable"}


@router.get("/drawings/{drawing_id}/image", response_class=FileResponse)
def get_drawing_image(request: Request, drawing_id: str) -> FileResponse:
    return FileResponse(drawings_of(request).file(drawing_id, "display.jpg"), headers=_CACHE)


@router.get("/drawings/{drawing_id}/thumbnail", response_class=FileResponse)
def get_drawing_thumbnail(request: Request, drawing_id: str) -> FileResponse:
    return FileResponse(drawings_of(request).file(drawing_id, "thumbnail.jpg"), headers=_CACHE)


@router.post("/drawings/{drawing_id}/detect", status_code=202)
def detect_outlines(request: Request, drawing_id: str) -> Drawing:
    return drawings_of(request).detect(drawing_id)


@router.put("/drawings/{drawing_id}/outlines")
def save_outlines(request: Request, drawing_id: str, body: SaveOutlinesRequest) -> SavedOutlines:
    version = drawings_of(request).save_outlines(drawing_id, body.version, body.outlines)
    return SavedOutlines(version=version)


@router.put("/drawings/{drawing_id}/calibration")
def set_calibration(request: Request, drawing_id: str, body: Calibration) -> Drawing:
    return drawings_of(request).calibrate(drawing_id, body)
