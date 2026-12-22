"""Scans one page with eSCL, the driverless protocol of network scanners. See docs/scanner.md."""

import io
import logging
import ssl
import threading
import time
from dataclasses import dataclass
from urllib.parse import urlsplit
from xml.etree import ElementTree

import httpx2
from PIL import Image

log = logging.getLogger(__name__)

DPI = 300
# A4. Regions are measured in 1/300 inch, whatever the resolution.
WIDTH, HEIGHT = 2480, 3508
REGION_DPI = 300
TIMEOUT = httpx2.Timeout(10, connect=5)
PAGE_SECONDS = 60
RETRY_SECONDS = 1.0

SETTINGS = """<?xml version="1.0" encoding="UTF-8"?>
<scan:ScanSettings xmlns:scan="http://schemas.hp.com/imaging/escl/2011/05/03" \
xmlns:pwg="http://www.pwg.org/schemas/2010/12/sm">
<pwg:Version>{version}</pwg:Version><scan:Intent>Document</scan:Intent>
<pwg:ScanRegions><pwg:ScanRegion>\
<pwg:ContentRegionUnits>escl:ThreeHundredthsOfInches</pwg:ContentRegionUnits>\
<pwg:XOffset>0</pwg:XOffset><pwg:YOffset>0</pwg:YOffset>\
<pwg:Width>{width}</pwg:Width><pwg:Height>{height}</pwg:Height>\
</pwg:ScanRegion></pwg:ScanRegions>
<pwg:InputSource>Platen</pwg:InputSource><pwg:DocumentFormat>image/jpeg</pwg:DocumentFormat>\
<scan:DocumentFormatExt>image/jpeg</scan:DocumentFormatExt>
<scan:ColorMode>RGB24</scan:ColorMode>\
<scan:XResolution>{dpi}</scan:XResolution><scan:YResolution>{dpi}</scan:YResolution>
</scan:ScanSettings>
"""


class ScannerError(Exception):
    """The message is shown to the user, with the details to expand."""

    def __init__(self, message: str, details: str | None = None):
        super().__init__(message)
        self.details = details


@dataclass(frozen=True)
class Page:
    image: bytes
    # None if it can't be trusted
    dpi: float | None


@dataclass(frozen=True)
class _Region:
    version: str
    width: int
    height: int


class EsclScanner:
    def __init__(self, url: str):
        # Some scanners redirect from HTTP to HTTPS
        self._client = httpx2.Client(
            base_url=url.rstrip("/").removesuffix("/eSCL"),
            verify=_tls(),
            follow_redirects=True,
            timeout=TIMEOUT,
        )
        self._job: str | None = None
        self._stopped = threading.Event()

    def scan(self) -> Page:
        """Takes about 15 seconds. One call at a time."""
        region = self._supported_region()
        state = _text(self._xml("/eSCL/ScannerStatus"), "State")
        if state in ("Stopped", "Down"):
            raise ScannerError(
                "The scanner reports a problem. Check the scanner itself.", f"State: {state}"
            )
        if state != "Idle":
            raise ScannerError(
                "The scanner is busy. Try again in a moment.", f"State: {state or 'unknown'}"
            )
        self._job = self._start(region)
        try:
            image = self._fetch(self._job)
        except BaseException:
            self._cancel_job()
            raise
        # The job ends with its only page, so there is nothing left to cancel
        self._job = None
        return Page(image, _dpi(image, region))

    def stop(self) -> None:
        """Abandons a running scan, from any thread, so that the scanner is free again."""
        self._stopped.set()
        self._cancel_job()

    # --- Steps ---

    def _supported_region(self) -> _Region:
        capabilities = self._xml("/eSCL/ScannerCapabilities")
        flatbed = capabilities.find(".//{*}Platen/{*}PlatenInputCaps")
        if flatbed is None:
            raise ScannerError("The scanner has no flatbed that the app can use.")
        for name, wanted, listed in (
            ("resolution", str(DPI), _texts(flatbed, "DiscreteResolution/{*}XResolution")),
            ("colour mode", "RGB24", _texts(flatbed, "ColorMode")),
            (
                "format",
                "image/jpeg",
                _texts(flatbed, "DocumentFormat") | _texts(flatbed, "DocumentFormatExt"),
            ),
        ):
            # A scanner may describe its settings in another way, and then it has the last word
            if listed and wanted not in listed:
                raise ScannerError(
                    "The scanner doesn't offer the settings that the app needs.",
                    f"Needed {name}: {wanted}. Offered: {', '.join(sorted(listed))}",
                )
        return _Region(
            version=_text(capabilities, "Version") or "2.0",
            width=min(WIDTH, _number(flatbed, "MaxWidth") or WIDTH),
            height=min(HEIGHT, _number(flatbed, "MaxHeight") or HEIGHT),
        )

    def _start(self, region: _Region) -> str:
        body = SETTINGS.format(
            version=region.version, width=region.width, height=region.height, dpi=DPI
        )
        response = self._request(
            "POST",
            "/eSCL/ScanJobs",
            content=body.encode(),
            headers={"Content-Type": "text/xml"},
        )
        if response.status_code == 503:
            raise ScannerError("The scanner is busy. Try again in a moment.", _describe(response))
        if response.status_code == 409:
            raise ScannerError("The scanner refused the scan settings.", _describe(response))
        _check(response)
        # The address may name another host than the one we reach the scanner by
        job = urlsplit(response.headers.get("Location", "")).path.rstrip("/")
        if not job.startswith("/"):
            raise ScannerError("The scanner's answer wasn't understood.", "No Location for the job")
        return job

    def _fetch(self, job: str) -> bytes:
        deadline = time.monotonic() + PAGE_SECONDS
        while (left := deadline - time.monotonic()) > 0 and not self._stopped.is_set():
            response = self._request(
                "GET", f"{job}/NextDocument", timeout=httpx2.Timeout(left, connect=5)
            )
            if response.status_code in (404, 410):
                raise ScannerError(
                    "The scan was cancelled at the scanner, or it returned no page.",
                    _describe(response),
                )
            if response.status_code != 503:
                _check(response)
                return response.content
            # The page isn't ready yet
            self._stopped.wait(RETRY_SECONDS)
        if self._stopped.is_set():
            raise ScannerError("The scan was stopped.")
        raise ScannerError("The scanner took too long.", f"No page after {PAGE_SECONDS} seconds")

    def _cancel_job(self) -> None:
        job, self._job = self._job, None
        if job is None:
            return
        try:
            self._client.delete(job)
        except httpx2.HTTPError as error:
            log.warning("The scan job couldn't be cancelled: %s", _name(error))

    # --- Requests ---

    def _xml(self, path: str) -> ElementTree.Element:
        response = self._request("GET", path)
        if response.status_code == 503:
            raise ScannerError("The scanner is busy. Try again in a moment.", _describe(response))
        _check(response)
        try:
            return ElementTree.fromstring(response.content)
        except ElementTree.ParseError as error:
            raise ScannerError(
                "The answer didn't come from an eSCL scanner. Check SCANNER_URL.",
                response.text[:200],
            ) from error

    def _request(self, method: str, path: str, **options) -> httpx2.Response:
        try:
            return self._client.request(method, path, **options)
        except (httpx2.ConnectError, httpx2.ConnectTimeout, httpx2.UnsupportedProtocol) as error:
            message = "The scanner can't be reached. Check that it's turned on."
            if "SSL" in str(error):
                message = "The scanner answered, but a secure connection couldn't be made."
            raise ScannerError(message, _name(error)) from error
        except (httpx2.HTTPError, httpx2.InvalidURL) as error:
            raise ScannerError("The connection to the scanner failed.", _name(error)) from error


def _tls() -> ssl.SSLContext:
    """For scanners only: they have self-signed certificates, and often old encryption."""
    context = ssl.create_default_context()
    context.check_hostname = False
    context.verify_mode = ssl.CERT_NONE
    # OpenSSL's own list. Python's is shorter and leaves out the RSA key exchange, which is
    # all that the target scanner offers.
    context.set_ciphers("DEFAULT")
    return context


def _check(response: httpx2.Response) -> None:
    if response.status_code == 404:
        raise ScannerError(
            "The scanner doesn't support eSCL, or SCANNER_URL is wrong.", _describe(response)
        )
    if not response.is_success:
        raise ScannerError("The scanner reported a problem.", _describe(response))


def _dpi(data: bytes, region: _Region) -> float | None:
    """The resolution, if the size of the image confirms it. A wrong scale is worse than none."""
    try:
        with Image.open(io.BytesIO(data)) as image:
            size, header = image.size, image.info.get("dpi")
    except Exception as error:
        raise ScannerError("The scanner sent an image that can't be read.", _name(error)) from error
    for dpi in (DPI, *(header or ())[:1]):
        expected = (region.width * dpi / REGION_DPI, region.height * dpi / REGION_DPI)
        if all(abs(a - b) <= 0.02 * b for a, b in zip(size, expected, strict=True)):
            return float(dpi)
    log.warning("The scan has an unexpected size, so it gets no scale: %s px, %s DPI", size, header)
    return None


def _texts(element: ElementTree.Element, path: str) -> set[str]:
    return {(found.text or "").strip() for found in element.iterfind(f".//{{*}}{path}")}


def _text(element: ElementTree.Element, name: str) -> str:
    return (element.findtext(f".//{{*}}{name}") or "").strip()


def _number(element: ElementTree.Element, name: str) -> int | None:
    text = _text(element, name)
    return int(text) if text.isdecimal() else None


def _describe(response: httpx2.Response) -> str:
    return f"HTTP {response.status_code}: {response.text[:500]}".rstrip(": ")


def _name(error: Exception) -> str:
    return f"{type(error).__name__}: {error}"
