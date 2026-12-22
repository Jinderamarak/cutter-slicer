from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse

from .schemas import Status

router = APIRouter()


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
