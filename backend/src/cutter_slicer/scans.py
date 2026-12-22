"""Runs scans in the background and saves each as a drawing."""

import logging
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from typing import Protocol

from .drawings import Conflict, Drawings
from .escl import Page, ScannerError
from .events import EventHub
from .images import ImageError
from .schemas import Scan, ScannerStatus

log = logging.getLogger(__name__)

MM_PER_INCH = 25.4


class Scanner(Protocol):
    def scan(self) -> Page: ...

    def stop(self) -> None: ...


class Scans:
    """Only the latest scan is known, and only until a restart. Its result is a normal drawing."""

    def __init__(self, scanner: Scanner | None, drawings: Drawings, events: EventHub):
        self.scanner = scanner
        self.drawings = drawings
        self.events = events
        self.latest: Scan | None = None
        self.lock = threading.Lock()
        self.jobs = ThreadPoolExecutor(max_workers=1, thread_name_prefix="scan")

    def stop(self) -> None:
        self.jobs.shutdown(wait=False, cancel_futures=True)
        if self.scanner:
            self.scanner.stop()

    def status(self) -> ScannerStatus:
        return ScannerStatus(configured=self.scanner is not None, scan=self.latest)

    def create(self) -> Scan:
        if self.scanner is None:
            raise Conflict("No scanner is set up on this server.")
        with self.lock:
            if self.latest and self.latest.state == "running":
                raise Conflict("A scan is already running.")
            scan = Scan(id=str(uuid.uuid4()), state="running")
            self.latest = scan
        self.events.publish("scan", id=scan.id)
        self.jobs.submit(self._run, scan)
        return scan

    def _run(self, scan: Scan) -> None:
        try:
            page = self.scanner.scan()
            drawing = self.drawings.create(
                page.image,
                "Scan",
                source="scan",
                mm_per_px=MM_PER_INCH / page.dpi if page.dpi else None,
            )
            changes = {"state": "done", "drawing_id": drawing.id}
        except ScannerError as error:
            details = f" ({error.details})" if error.details else ""
            log.warning("The scan failed: %s%s", error, details)
            changes = {"state": "failed", "error": str(error), "details": error.details}
        except ImageError as error:
            log.warning("The scanned image can't be used: %s", error)
            changes = {"state": "failed", "error": str(error)}
        except Exception:
            log.exception("The scan failed")
            changes = {"state": "failed", "error": "The scan couldn't be saved."}
        self.latest = scan.model_copy(update=changes)
        self.events.publish("scan", id=scan.id)
