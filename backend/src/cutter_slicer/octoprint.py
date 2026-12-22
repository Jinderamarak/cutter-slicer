"""Talks to OctoPrint. Works with the API of OctoPrint 1.x, which 2.x still offers."""

import logging
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote

import httpx2

log = logging.getLogger(__name__)

FOLDER = "cutter-slicer"
TIMEOUT = httpx2.Timeout(5)
UPLOAD_TIMEOUT = httpx2.Timeout(120, connect=5)


class OctoPrintError(Exception):
    """The message is shown to the user, with the details to expand."""

    def __init__(self, message: str, details: str | None = None):
        super().__init__(message)
        self.details = details


class UnclearStart(OctoPrintError):
    """The connection broke while starting a print, so it may or may not have started."""


@dataclass(frozen=True)
class Printer:
    connected: bool
    # Printing, paused, or on the way to or from it
    busy: bool = False
    paused: bool = False
    cancelling: bool = False
    # OctoPrint's own words, such as "Offline after error"
    text: str = ""


@dataclass(frozen=True)
class Job:
    path: str | None
    percent: float | None
    elapsed: int | None
    remaining: int | None


@dataclass(frozen=True)
class Outcome:
    success: bool
    seconds: float | None


class OctoPrint:
    def __init__(self, url: str, api_key: str):
        self._key = api_key
        self._problem: str | None = None  # the one that was logged last
        self._client = httpx2.Client(
            base_url=url.rstrip("/") + "/api", headers={"X-Api-Key": api_key}, timeout=TIMEOUT
        )

    def close(self) -> None:
        self._client.close()

    # --- State ---

    def check_ready(self) -> Printer:
        """Raises an error that says why a print can't be sent now.

        A printer that isn't connected is fine, since OctoPrint may turn it on for the print.
        """
        printer = self.printer()
        if printer.busy:
            raise OctoPrintError("The printer is busy with another print.")
        return printer

    def printer(self) -> Printer:
        response = self._request("GET", "/printer?exclude=temperature,sd", allowed={409})
        if response.status_code == 409:
            # The job's state is available without a printer too, and says more
            return Printer(connected=False, text=str(self._json("GET", "/job").get("state") or ""))
        state = _object(_parse(response).get("state"))
        flags = _object(state.get("flags"))
        busy = ("printing", "paused", "pausing", "resuming", "cancelling", "finishing")
        return Printer(
            connected=bool(flags.get("operational")),
            busy=any(flags.get(name) for name in busy),
            paused=bool(flags.get("paused") or flags.get("pausing")),
            cancelling=bool(flags.get("cancelling")),
            text=str(state.get("text") or ""),
        )

    def job(self) -> Job:
        data = self._json("GET", "/job")
        progress = _object(data.get("progress"))
        return Job(
            path=_object(_object(data.get("job")).get("file")).get("path"),
            percent=progress.get("completion"),
            elapsed=progress.get("printTime"),
            remaining=progress.get("printTimeLeft"),
        )

    def outcome(self, path: str) -> Outcome | None:
        """How the last print of a file ended. None if OctoPrint has no record of one."""
        response = self._request("GET", f"/files/local/{quote(path)}", allowed={404})
        if response.status_code == 404:
            return None
        last = _object(_object(_parse(response).get("prints")).get("last"))
        if "success" not in last:
            return None
        return Outcome(success=bool(last["success"]), seconds=last.get("printTime"))

    # --- Actions ---

    def print_file(self, gcode: Path, path: str) -> bool:
        """Uploads a file to print. False if OctoPrint only stored it.

        With the PSU Control plugin, this also turns the printer on. The plugin doesn't wait until
        the printer is connected, and without that OctoPrint doesn't start the print.
        """
        folder, name = path.rsplit("/", 1)
        with gcode.open("rb") as file:
            response = self._request(
                "POST",
                "/files/local",
                data={"path": folder, "print": "true"},
                files={"file": (name, file, "text/x-gcode")},
                timeout=UPLOAD_TIMEOUT,
                unclear=True,
            )
        return bool(_parse(response).get("effectivePrint"))

    def start_file(self, path: str) -> bool:
        """Prints an uploaded file. False if the printer isn't able to start it now."""
        response = self._request(
            "POST",
            f"/files/local/{quote(path)}",
            json={"command": "select", "print": True},
            allowed={409},
            unclear=True,
        )
        return response.status_code != 409

    def cancel(self) -> None:
        """Cancels whatever is printing, so check first what that is."""
        # 409 means that nothing is printing any more
        self._request("POST", "/job", json={"command": "cancel"}, allowed={409})

    # --- Requests ---

    def _json(self, method: str, path: str) -> dict:
        return _parse(self._request(method, path))

    def _request(self, method: str, path: str, allowed: set[int] = frozenset(), **options):
        """Sends a request, and logs when a problem appears, changes or goes away."""
        try:
            response = self._send(method, path, allowed, **options)
        except OctoPrintError as error:
            problem = f"{error} ({error.details})" if error.details else str(error)
            if problem != self._problem:
                log.warning("%s %s%s: %s", method, self._client.base_url.host, path, problem)
            self._problem = problem
            raise
        if self._problem:
            log.info("OctoPrint answers again")
            self._problem = None
        return response

    def _send(self, method: str, path: str, allowed: set[int], unclear: bool = False, **options):
        if not self._key:
            raise OctoPrintError("OCTOPRINT_API_KEY isn't set on the server.")
        try:
            response = self._client.request(method, path, **options)
        except (httpx2.ConnectError, httpx2.ConnectTimeout, httpx2.UnsupportedProtocol) as error:
            message = "OctoPrint can't be reached."
            if "CERTIFICATE_VERIFY_FAILED" in str(error):
                message = "The HTTPS certificate of OctoPrint isn't trusted."
            raise OctoPrintError(message, _describe(error)) from error
        except (httpx2.HTTPError, httpx2.InvalidURL) as error:
            kind = UnclearStart if unclear else OctoPrintError
            raise kind("The connection to OctoPrint failed.", _describe(error)) from error
        if response.is_success or response.status_code in allowed:
            return response
        details = f"HTTP {response.status_code}: {response.text[:500]}"
        if response.status_code in (401, 403):
            raise OctoPrintError("OctoPrint refused the API key, or it lacks permissions.", details)
        raise OctoPrintError("OctoPrint reported a problem.", details)


def _parse(response: httpx2.Response) -> dict:
    try:
        data = response.json()
    except ValueError:
        data = None
    if not isinstance(data, dict):
        raise OctoPrintError(
            "The answer didn't come from OctoPrint. Check OCTOPRINT_URL.", response.text[:200]
        )
    return data


def _object(value: object) -> dict:
    return value if isinstance(value, dict) else {}


def _describe(error: Exception) -> str:
    return f"{type(error).__name__}: {error}"
