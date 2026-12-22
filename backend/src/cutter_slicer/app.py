import json
import logging
import sys
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from .config import Settings
from .core.db import Database
from .core.errors import Conflict, NotFound
from .core.events import EventHub
from .core.messages import Message, UserError, message
from .core.routes import router as core_router
from .cutters.routes import router as cutters_router
from .cutters.service import Cutters
from .drawings.routes import router as drawings_router
from .drawings.service import Drawings
from .printing.octoprint import OctoPrint
from .printing.routes import router as printing_router
from .printing.service import Prints
from .scanning.escl import EsclScanner
from .scanning.routes import router as scanning_router
from .scanning.service import Scans
from .slicing.profiles import Profiles
from .slicing.prusaslicer import Slicer
from .slicing.routes import router as slicing_router
from .slicing.slices import Slices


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

    for router in (
        core_router,
        scanning_router,
        drawings_router,
        cutters_router,
        slicing_router,
        printing_router,
    ):
        app.include_router(router, prefix="/api")
    if settings.static_dir:
        app.mount("/", StaticFiles(directory=settings.static_dir, html=True))
    return app


def _problem(status: int, problem: Message) -> JSONResponse:
    return JSONResponse({"detail": problem.model_dump()}, status)


def write_openapi() -> None:
    """Prints the API description, from which the frontend's types are generated."""
    app = create_app(Settings(data_dir=Path("unused")))
    sys.stdout.write(json.dumps(app.openapi(), indent=2) + "\n")


if __name__ == "__main__":
    write_openapi()
