from fastapi import APIRouter, Request

from ..dependencies import scans_of
from .schemas import Scan, ScannerStatus

router = APIRouter()


@router.get("/scanner")
def get_scanner(request: Request) -> ScannerStatus:
    return scans_of(request).status()


@router.post("/drawings/scan", status_code=202)
def scan_drawing(request: Request) -> Scan:
    return scans_of(request).create()
