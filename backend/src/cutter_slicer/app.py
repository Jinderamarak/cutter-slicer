import base64
import json
import logging
import sys
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import asdict
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, FastAPI, Form, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from .config import Settings
from .cutters import Cutters
from .db import Database
from .drawings import Conflict, Drawings, NotFound
from .escl import EsclScanner
from .events import EventHub
from .geometry import PARAMETERS
from .images import MAX_UPLOAD_BYTES
from .messages import Message, UserError, message
from .octoprint import OctoPrint
from .prints import Prints
from .profiles import Profiles
from .scans import Scans
from .schemas import (
    Calibration,
    Connectors,
    ConnectorsRequest,
    CreateCutterRequest,
    Cutter,
    Drawing,
    DrawingSummary,
    Material,
    Name,
    NozzleSize,
    ParameterDefaults,
    Preview,
    PreviewRequest,
    Print,
    PrinterStatus,
    PrintRequest,
    Profile,
    RenameRequest,
    SavedOutlines,
    SaveOutlinesRequest,
    Scan,
    ScannerStatus,
    Slice,
    SliceRequest,
    Status,
    UpdateCutterRequest,
    UpdateProfileRequest,
)
from .slicer import MAX_PROFILE_BYTES, Slicer
from .slices import Slices


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings.from_env()
    logging.basicConfig(format="%(levelname)s: %(name)s: %(message)s")
    logging.getLogger("cutter_slicer").setLevel(logging.INFO)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        events = EventHub()
        events.start()
        db = Database(settings.data_dir / "app.db")
        drawings = Drawings(db, settings.data_dir, events)
        cutters = Cutters(db, settings.data_dir, events)
        slicer = Slicer(settings.slicer)
        slices = Slices(db, settings.data_dir, slicer, cutters, events)
        app.state.cutters = cutters
        app.state.slicer = slicer
        app.state.profiles = Profiles(db, slicer, events)
        app.state.slices = slices
        octoprint = (
            OctoPrint(settings.octoprint_url, settings.octoprint_api_key)
            if settings.octoprint_url
            else None
        )
        prints = Prints(db, slices, octoprint, events)
        app.state.prints = prints
        app.state.events = events
        app.state.drawings = drawings
        scanner = EsclScanner(settings.scanner_url) if settings.scanner_url else None
        scans = Scans(scanner, drawings, events)
        app.state.scans = scans
        drawings.start()
        slices.start()
        prints.start()
        yield
        scans.stop()
        prints.stop()
        slices.stop()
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
        return _problem(404, message("notFound"))

    @app.exception_handler(Conflict)
    async def conflict(request: Request, error: Conflict) -> JSONResponse:
        return _problem(409, error.message)

    @app.exception_handler(UserError)
    async def user_error(request: Request, error: UserError) -> JSONResponse:
        return _problem(422, error.message)

    app.include_router(router, prefix="/api")
    if settings.static_dir:
        app.mount("/", StaticFiles(directory=settings.static_dir, html=True))
    return app


def _problem(status: int, problem: Message) -> JSONResponse:
    return JSONResponse({"detail": problem.model_dump()}, status)


router = APIRouter()


def _drawings(request: Request) -> Drawings:
    return request.app.state.drawings


def _cutters(request: Request) -> Cutters:
    return request.app.state.cutters


def _profiles(request: Request) -> Profiles:
    return request.app.state.profiles


def _prints(request: Request) -> Prints:
    return request.app.state.prints


def _scans(request: Request) -> Scans:
    return request.app.state.scans


def _slices(request: Request) -> Slices:
    return request.app.state.slices


@router.get("/status")
def get_status(request: Request) -> Status:
    return Status(ok=True, slicer_version=request.app.state.slicer.version())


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
    return _drawings(request).create(data, name)


@router.get("/scanner")
def get_scanner(request: Request) -> ScannerStatus:
    return _scans(request).status()


@router.post("/drawings/scan", status_code=202)
def scan_drawing(request: Request) -> Scan:
    return _scans(request).create()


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
    return _drawings(request).calibrate(drawing_id, body)


@router.post("/drawings/{drawing_id}/connectors")
def suggest_connectors(request: Request, drawing_id: str, body: ConnectorsRequest) -> Connectors:
    return Connectors(connectors=_cutters(request).suggest_connectors(drawing_id, body.outline_ids))


@router.get("/cutters/defaults")
def get_cutter_defaults() -> ParameterDefaults:
    return ParameterDefaults(**{name: asdict(limits) for name, limits in PARAMETERS.items()})


@router.post("/cutters/preview")
def preview_cutter(request: Request, body: PreviewRequest) -> Preview:
    overrides = body.parameters.changed()
    if body.cutter_id is not None:
        model = _cutters(request).preview_cutter(body.cutter_id, overrides)
    else:
        model = _cutters(request).preview_outlines(body.drawing_id, body.outline_ids, overrides)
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
        body.drawing_id, body.outline_ids, body.name, body.parameters.changed()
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
    _slices(request).remove_unused_files()


# These files change with the parameters, so browsers must ask again
_NO_CACHE = {"Cache-Control": "no-cache"}


@router.get("/cutters/{cutter_id}/model.stl", response_class=FileResponse)
def get_cutter_model(request: Request, cutter_id: str) -> FileResponse:
    cutter, path = _cutters(request).file(cutter_id, "model.stl")
    name = f"{_file_name(cutter.name)}.stl"
    return FileResponse(path, media_type="model/stl", filename=name, headers=_NO_CACHE)


def _file_name(name: str) -> str:
    return "".join("_" if c in '<>:"/\\|?*' or ord(c) < 32 else c for c in name)


@router.get("/cutters/{cutter_id}/thumbnail", response_class=FileResponse)
def get_cutter_thumbnail(request: Request, cutter_id: str) -> FileResponse:
    return FileResponse(_cutters(request).file(cutter_id, "thumbnail.png")[1], headers=_NO_CACHE)


@router.get("/profiles")
def list_profiles(request: Request) -> list[Profile]:
    return _profiles(request).all()


@router.post("/profiles", status_code=201)
def upload_profile(
    request: Request,
    name: Annotated[Name, Form()],
    material: Annotated[Material, Form()],
    nozzle_mm: Annotated[NozzleSize, Form()],
    config: UploadFile,
) -> Profile:
    data = config.file.read(MAX_PROFILE_BYTES + 1)
    return _profiles(request).create(name, material, nozzle_mm, data)


@router.put("/profiles/{profile_id}")
def replace_profile(request: Request, profile_id: str, config: UploadFile) -> Profile:
    return _profiles(request).replace(profile_id, config.file.read(MAX_PROFILE_BYTES + 1))


@router.patch("/profiles/{profile_id}")
def update_profile(request: Request, profile_id: str, body: UpdateProfileRequest) -> Profile:
    return _profiles(request).update(profile_id, body)


@router.delete("/profiles/{profile_id}", status_code=204)
def delete_profile(request: Request, profile_id: str) -> None:
    _profiles(request).delete(profile_id)
    _slices(request).remove_unused_files()


@router.get("/cutters/{cutter_id}/slices")
def list_slices(request: Request, cutter_id: str) -> list[Slice]:
    return _slices(request).for_cutter(cutter_id)


@router.post("/slices", status_code=202)
def create_slice(request: Request, body: SliceRequest) -> Slice:
    return _slices(request).create(body.cutter_id, body.profile_id)


@router.get("/slices/{slice_id}")
def get_slice(request: Request, slice_id: str) -> Slice:
    return _slices(request).get(slice_id)


@router.get("/slices/{slice_id}/gcode", response_class=FileResponse)
def get_slice_gcode(request: Request, slice_id: str) -> FileResponse:
    name, path = _slices(request).gcode(slice_id)
    return FileResponse(path, media_type="text/x-gcode", filename=f"{_file_name(name)}.gcode")


@router.get("/printer")
def get_printer(request: Request) -> PrinterStatus:
    return _prints(request).printer()


@router.get("/prints")
def list_prints(request: Request) -> list[Print]:
    return _prints(request).all()


@router.post("/prints", status_code=202)
def start_print(request: Request, body: PrintRequest) -> Print:
    return _prints(request).create(body.cutter_id, body.profile_id)


@router.get("/prints/{print_id}")
def get_print(request: Request, print_id: str) -> Print:
    return _prints(request).get(print_id)


@router.post("/prints/{print_id}/cancel", status_code=202)
def cancel_print(request: Request, print_id: str) -> Print:
    return _prints(request).cancel(print_id)


def write_openapi() -> None:
    """Prints the API description, from which the frontend's types are generated."""
    app = create_app(Settings(data_dir=Path("unused")))
    sys.stdout.write(json.dumps(app.openapi(), indent=2) + "\n")


if __name__ == "__main__":
    write_openapi()
