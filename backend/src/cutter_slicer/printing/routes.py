from fastapi import APIRouter, Request

from ..dependencies import prints_of
from .schemas import Print, PrinterStatus, PrintRequest

router = APIRouter()


@router.get("/printer")
def get_printer(request: Request) -> PrinterStatus:
    return prints_of(request).printer()


@router.get("/prints")
def list_prints(request: Request) -> list[Print]:
    return prints_of(request).all()


@router.post("/prints", status_code=202)
def start_print(request: Request, body: PrintRequest) -> Print:
    return prints_of(request).create(body.cutter_id, body.profile_id)


@router.get("/prints/{print_id}")
def get_print(request: Request, print_id: str) -> Print:
    return prints_of(request).get(print_id)


@router.post("/prints/{print_id}/cancel", status_code=202)
def cancel_print(request: Request, print_id: str) -> Print:
    return prints_of(request).cancel(print_id)
