import json
import sys
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import APIRouter, FastAPI, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from .config import Settings
from .db import Database
from .drawings import Conflict, Drawings, NotFound
from .events import EventHub
from .images import MAX_UPLOAD_BYTES, ImageError
from .schemas import (
    Calibration,
    Drawing,
    DrawingSummary,
    RenameRequest,
    SavedOutlines,
    SaveOutlinesRequest,
    Status,
)


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings.from_env()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        events = EventHub()
        events.start()
        drawings = Drawings(Database(settings.data_dir / "app.db"), settings.data_dir, events)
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

    app.include_router(router, prefix="/api")
    if settings.static_dir:
        app.mount("/", StaticFiles(directory=settings.static_dir, html=True))
    return app


router = APIRouter()


def _drawings(request: Request) -> Drawings:
    return request.app.state.drawings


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


def write_openapi() -> None:
    """Prints the API description, from which the frontend's types are generated."""
    app = create_app(Settings(data_dir=Path("unused")))
    sys.stdout.write(json.dumps(app.openapi(), indent=2) + "\n")


if __name__ == "__main__":
    write_openapi()
