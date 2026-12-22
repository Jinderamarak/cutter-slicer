import base64
import json
import sys
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import asdict
from pathlib import Path

from fastapi import APIRouter, FastAPI, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from .config import Settings
from .cutters import Cutters
from .db import Database
from .drawings import Conflict, Drawings, NotFound
from .events import EventHub
from .geometry import PARAMETERS, CutterError
from .images import MAX_UPLOAD_BYTES, ImageError
from .schemas import (
    Calibration,
    CreateCutterRequest,
    Cutter,
    Drawing,
    DrawingSummary,
    ParameterDefaults,
    Preview,
    PreviewRequest,
    RenameRequest,
    SavedOutlines,
    SaveOutlinesRequest,
    Status,
    UpdateCutterRequest,
)


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings.from_env()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        events = EventHub()
        events.start()
        db = Database(settings.data_dir / "app.db")
        drawings = Drawings(db, settings.data_dir, events)
        app.state.cutters = Cutters(db, settings.data_dir, events)
        app.state.events = events
        app.state.drawings = drawings
        drawings.start()
        yield
        drawings.stop()

    app = FastAPI(
        title="cutter-slicer",
        lifespan=lifespan,
        openapi_url="/api/openapi.json",
        docs_url="/api/docs",
        redoc_url=None,
        generate_unique_id_function=lambda route: route.name,
    )

    @app.exception_handler(NotFound)
    async def not_found(request: Request, error: NotFound) -> JSONResponse:
        return JSONResponse({"detail": "Not found. It may have been deleted."}, 404)

    @app.exception_handler(Conflict)
    async def conflict(request: Request, error: Conflict) -> JSONResponse:
        return JSONResponse({"detail": str(error)}, 409)

    @app.exception_handler(CutterError)
    async def cutter_error(request: Request, error: CutterError) -> JSONResponse:
        return JSONResponse({"detail": str(error)}, 422)

    app.include_router(router, prefix="/api")
    if settings.static_dir:
        app.mount("/", StaticFiles(directory=settings.static_dir, html=True))
    return app


router = APIRouter()


def _drawings(request: Request) -> Drawings:
    return request.app.state.drawings


def _cutters(request: Request) -> Cutters:
    return request.app.state.cutters


@router.get("/status")
def get_status() -> Status:
    return Status(ok=True)


@router.get("/events", response_class=StreamingResponse)
async def get_events(request: Request) -> StreamingResponse:
    return StreamingResponse(
        request.app.state.events.stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.get("/drawings")
def list_drawings(request: Request) -> list[DrawingSummary]:
    return _drawings(request).all()


@router.post("/drawings", status_code=201)
def upload_drawing(request: Request, image: UploadFile) -> Drawing:
    data = image.file.read(MAX_UPLOAD_BYTES + 1)
    name = Path((image.filename or "").replace("\\", "/")).stem.strip()[:200] or "Drawing"
    try:
        return _drawings(request).create(data, name)
    except ImageError as error:
        raise HTTPException(422, str(error)) from error


@router.get("/drawings/{drawing_id}")
def get_drawing(request: Request, drawing_id: str) -> Drawing:
    return _drawings(request).get(drawing_id)


@router.patch("/drawings/{drawing_id}")
def rename_drawing(request: Request, drawing_id: str, body: RenameRequest) -> Drawing:
    return _drawings(request).rename(drawing_id, body.name)


@router.delete("/drawings/{drawing_id}", status_code=204)
def delete_drawing(request: Request, drawing_id: str) -> None:
    _drawings(request).delete(drawing_id)


# A drawing's image never changes, so browsers can keep it
_CACHE = {"Cache-Control": "private, max-age=31536000, immutable"}


@router.get("/drawings/{drawing_id}/image", response_class=FileResponse)
def get_drawing_image(request: Request, drawing_id: str) -> FileResponse:
    return FileResponse(_drawings(request).file(drawing_id, "display.jpg"), headers=_CACHE)


@router.get("/drawings/{drawing_id}/thumbnail", response_class=FileResponse)
def get_drawing_thumbnail(request: Request, drawing_id: str) -> FileResponse:
    return FileResponse(_drawings(request).file(drawing_id, "thumbnail.jpg"), headers=_CACHE)


@router.post("/drawings/{drawing_id}/detect", status_code=202)
def detect_outlines(request: Request, drawing_id: str) -> Drawing:
    return _drawings(request).detect(drawing_id)


@router.put("/drawings/{drawing_id}/outlines")
def save_outlines(request: Request, drawing_id: str, body: SaveOutlinesRequest) -> SavedOutlines:
    version = _drawings(request).save_outlines(drawing_id, body.version, body.outlines)
    return SavedOutlines(version=version)


@router.put("/drawings/{drawing_id}/calibration")
def set_calibration(request: Request, drawing_id: str, body: Calibration) -> Drawing:
    try:
        return _drawings(request).calibrate(drawing_id, body)
    except ValueError as error:
        raise HTTPException(422, str(error)) from error


@router.get("/cutters/defaults")
def get_cutter_defaults() -> ParameterDefaults:
    return ParameterDefaults(**{name: asdict(limits) for name, limits in PARAMETERS.items()})


@router.post("/cutters/preview")
def preview_cutter(request: Request, body: PreviewRequest) -> Preview:
    overrides = body.parameters.changed()
    if body.cutter_id is not None:
        model = _cutters(request).preview_cutter(body.cutter_id, overrides)
    else:
        model = _cutters(request).preview_outline(body.drawing_id, body.outline_id, overrides)
    return Preview(
        stl=base64.b64encode(model.stl).decode(),
        width_mm=model.width_mm,
        height_mm=model.height_mm,
        warnings=model.warnings,
    )


@router.get("/cutters")
def list_cutters(request: Request) -> list[Cutter]:
    return _cutters(request).all()


@router.post("/cutters", status_code=201)
def create_cutter(request: Request, body: CreateCutterRequest) -> Cutter:
    return _cutters(request).create(
        body.drawing_id, body.outline_id, body.name, body.parameters.changed()
    )


@router.get("/cutters/{cutter_id}")
def get_cutter(request: Request, cutter_id: str) -> Cutter:
    return _cutters(request).get(cutter_id)


@router.patch("/cutters/{cutter_id}")
def update_cutter(request: Request, cutter_id: str, body: UpdateCutterRequest) -> Cutter:
    overrides = None if body.parameters is None else body.parameters.changed()
    return _cutters(request).update(cutter_id, body.name, overrides)


@router.delete("/cutters/{cutter_id}", status_code=204)
def delete_cutter(request: Request, cutter_id: str) -> None:
    _cutters(request).delete(cutter_id)


# These files change with the parameters, so browsers must ask again
_NO_CACHE = {"Cache-Control": "no-cache"}


@router.get("/cutters/{cutter_id}/model.stl", response_class=FileResponse)
def get_cutter_model(request: Request, cutter_id: str) -> FileResponse:
    cutter, path = _cutters(request).file(cutter_id, "model.stl")
    name = "".join("_" if c in '<>:"/\\|?*' or ord(c) < 32 else c for c in cutter.name)
    return FileResponse(path, media_type="model/stl", filename=f"{name}.stl", headers=_NO_CACHE)


@router.get("/cutters/{cutter_id}/thumbnail", response_class=FileResponse)
def get_cutter_thumbnail(request: Request, cutter_id: str) -> FileResponse:
    return FileResponse(_cutters(request).file(cutter_id, "thumbnail.png")[1], headers=_NO_CACHE)


def write_openapi() -> None:
    """Prints the API description, from which the frontend's types are generated."""
    app = create_app(Settings(data_dir=Path("unused")))
    sys.stdout.write(json.dumps(app.openapi(), indent=2) + "\n")


if __name__ == "__main__":
    write_openapi()
