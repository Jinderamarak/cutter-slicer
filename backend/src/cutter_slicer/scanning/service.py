"""Runs scans in the background and saves each as a drawing."""

import logging
import threading
import time
import uuid
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from typing import Protocol

from ..core.errors import Conflict
from ..core.events import EventHub
from ..core.messages import message
from ..drawings.images import ImageError
from ..drawings.service import Drawings
from .escl import Page, Phase, ScannerError
from .schemas import Scan, ScannerStatus

log = logging.getLogger(__name__)

MM_PER_INCH = 25.4
# Until a scan has shown how long it really takes
EXPECTED_SECONDS = 15.0


class Scanner(Protocol):
    def scan(self, on_phase: Callable[[Phase], None]) -> Page: ...

    def stop(self) -> None: ...


class Scans:
    """Only the latest scan is known, and only until a restart. Its result is a normal drawing."""

    def __init__(self, scanner: Scanner | None, drawings: Drawings, events: EventHub):
        self.scanner = scanner
        self.drawings = drawings
        self.events = events
        self.latest: Scan | None = None
        # eSCL has no progress, so the last scan's duration serves as an estimate
        self.expected = EXPECTED_SECONDS
        self.scanning_since: float | None = None
        self.lock = threading.Lock()
        self.jobs = ThreadPoolExecutor(max_workers=1, thread_name_prefix="scan")

    def stop(self) -> None:
        self.jobs.shutdown(wait=False, cancel_futures=True)
        if self.scanner:
            self.scanner.stop()

    def status(self) -> ScannerStatus:
        with self.lock:
            scan = self.latest
            if scan and scan.phase == "scanning":
                elapsed = time.monotonic() - self.scanning_since
                scan = scan.model_copy(
                    update={"elapsed_seconds": elapsed, "expected_seconds": self.expected}
                )
        return ScannerStatus(configured=self.scanner is not None, scan=scan)

    def create(self) -> Scan:
        if self.scanner is None:
            raise Conflict("scannerNotSetUp")
        with self.lock:
            if self.latest and self.latest.state == "running":
                raise Conflict("scanRunning")
            scan = Scan(id=str(uuid.uuid4()), state="running", phase="waiting")
            self.latest = scan
        self.events.publish("scan", id=scan.id)
        self.jobs.submit(self._run)
        return scan

    def _run(self) -> None:
        try:
            page = self.scanner.scan(self._entered)
            self.expected = time.monotonic() - self.scanning_since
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
            changes = {"state": "failed", "error": error.message, "details": error.details}
        except ImageError as error:
            log.warning("The scanned image can't be used: %s", error)
            changes = {"state": "failed", "error": error.message}
        except Exception:
            log.exception("The scan failed")
            changes = {"state": "failed", "error": message("scanNotSaved")}
        self._update(phase=None, **changes)

    def _entered(self, phase: Phase) -> None:
        if phase == "scanning":
            self.scanning_since = time.monotonic()
        self._update(phase=phase)

    def _update(self, **changes: object) -> None:
        with self.lock:
            self.latest = self.latest.model_copy(update=changes)
        self.events.publish("scan", id=self.latest.id)
