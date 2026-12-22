import dataclasses
import shutil
import ssl
import subprocess
import time

import pytest
from fakes.scanner import FakeScanner, page
from fastapi.testclient import TestClient
from test_drawings_api import finished

from cutter_slicer.app import create_app
from cutter_slicer.scanning import escl

A4_SCALE = 25.4 / 300


@pytest.fixture
def scanner():
    fake = FakeScanner()
    yield fake
    fake.close()


@pytest.fixture
def settings(settings, scanner, monkeypatch):
    monkeypatch.setattr(escl, "RETRY_SECONDS", 0.02)
    monkeypatch.setattr(escl, "FIRST_ASK_SECONDS", 0)
    return dataclasses.replace(settings, scanner_url=scanner.url)


def scan(client):
    """Scans to the end and returns the result."""
    response = client.post("/api/drawings/scan")
    assert response.status_code == 202
    assert response.json()["state"] == "running"
    for _ in range(500):
        latest = client.get("/api/scanner").json()["scan"]
        assert latest["id"] == response.json()["id"]
        if latest["state"] != "running":
            return latest
        time.sleep(0.02)
    raise AssertionError("The scan didn't finish")


def fails(client, message):
    result = scan(client)
    assert result["state"] == "failed"
    assert message in result["error"]["text"]
    assert result["drawing_id"] is None
    assert client.get("/api/drawings").json() == []
    return result


def test_scan_becomes_a_drawing_with_scale(client, scanner):
    assert client.get("/api/scanner").json() == {"configured": True, "scan": None}
    result = scan(client)
    assert (result["state"], result["error"]) == ("done", None)

    drawing = finished(client, result["drawing_id"])
    assert (drawing["name"], drawing["source"]) == ("Scan", "scan")
    assert (drawing["width"], drawing["height"]) == (2480, 3508)
    assert drawing["mm_per_px"] == pytest.approx(A4_SCALE)
    assert drawing["calibration"] is None
    assert [o["closed"] for o in drawing["outlines"]] == [True]
    xs = [x for x, _ in drawing["outlines"][0]["points"]]
    assert (max(xs) - min(xs)) * drawing["mm_per_px"] == pytest.approx(600 * A4_SCALE, abs=0.6)

    sent = scanner.settings
    assert (sent["Version"], sent["InputSource"], sent["ColorMode"]) == ("2.63", "Platen", "RGB24")
    assert (sent["Width"], sent["Height"], sent["XResolution"]) == ("2480", "3508", "300")
    # The page is fetched once, and a finished job is left alone
    assert (scanner.fetched, scanner.cancelled) == (1, [])


def test_calibration_overrides_the_scale(client):
    drawing_id = scan(client)["drawing_id"]
    body = {"a": [0, 0], "b": [100, 0], "distance_mm": 50}
    drawing = client.put(f"/api/drawings/{drawing_id}/calibration", json=body).json()
    assert drawing["mm_per_px"] == 0.5


@pytest.mark.parametrize(
    ("image", "scale"),
    [
        (page(dpi=None), A4_SCALE),
        (page(dpi=72), A4_SCALE),  # a meaningless default in the file
        (page((1240, 1754), dpi=150), 25.4 / 150),  # the scanner chose another resolution
        (page((1240, 1754), dpi=300), None),  # contradicts itself
        (page((2480, 2480)), None),
    ],
)
def test_scale_is_only_set_if_the_size_confirms_it(client, scanner, image, scale):
    scanner.image = image
    drawing = client.get(f"/api/drawings/{scan(client)['drawing_id']}").json()
    assert drawing["mm_per_px"] == (scale and pytest.approx(scale))


def test_smaller_scanner_area(client, scanner):
    scanner.capabilities = scanner.capabilities.replace(">3508<", ">3300<")
    scanner.image = page((2480, 3300))
    drawing = client.get(f"/api/drawings/{scan(client)['drawing_id']}").json()
    assert scanner.settings["Height"] == "3300"
    assert drawing["mm_per_px"] == pytest.approx(A4_SCALE)


def test_job_address_forms(client, scanner):
    for location in ("/eSCL/ScanJobs/7", "http://10.0.0.1:80/eSCL/ScanJobs/7/"):
        scanner.location, scanner.fetched = location, 0
        assert scan(client)["state"] == "done"


# --- Problems ---


def test_busy(client, scanner, monkeypatch):
    monkeypatch.setattr(escl, "IDLE_SECONDS", 0.1)
    monkeypatch.setattr(escl, "REFUSED_SECONDS", 0.1)
    scanner.state = "Processing"
    assert "Processing" in fails(client, "busy")["details"]
    assert scanner.settings is None

    scanner.state, scanner.start_status = "Idle", 503
    fails(client, "busy")

    # It works again without a restart
    scanner.start_status = 201
    assert scan(client)["state"] == "done"


def test_waits_until_the_scanner_is_free(client, scanner):
    scanner.states = ["Processing"] * 3
    assert scan(client)["state"] == "done"
    assert scanner.states == []


def test_idle_scanner_that_still_refuses_jobs(client, scanner):
    scanner.refusals = 3
    assert scan(client)["state"] == "done"
    assert (scanner.refusals, scanner.started) == (0, 1)


def test_stopping_while_waiting(settings, scanner):
    scanner.state = "Processing"
    with TestClient(create_app(settings)) as client:
        client.post("/api/drawings/scan")
        time.sleep(0.1)
        latest = client.get("/api/scanner").json()["scan"]
        assert (latest["phase"], latest["elapsed_seconds"]) == ("waiting", None)
        scans = client.app.state.scans
    for _ in range(100):
        if scans.latest.state != "running":
            break
        time.sleep(0.02)
    assert "stopped" in scans.latest.error.text
    assert scanner.settings is None


def test_scanner_stopped(client, scanner):
    scanner.state = "Stopped"
    fails(client, "reports a problem")


def test_unreachable(client, scanner, caplog):
    scanner.close()
    assert "Connect" in fails(client, "can't be reached")["details"]
    assert "can't be reached" in caplog.text


def test_no_secure_connection(settings):
    # The fake speaks plain HTTP here
    url = settings.scanner_url.replace("http:", "https:")
    with TestClient(create_app(dataclasses.replace(settings, scanner_url=url))) as client:
        assert "SSL" in fails(client, "secure connection")["details"]


def test_unsupported_settings(client, scanner):
    scanner.capabilities = scanner.capabilities.replace(">300<", ">600<")
    assert "200, 600" in fails(client, "doesn't offer")["details"]
    scanner.capabilities = "<html><body>Hello</body></html>"
    fails(client, "no flatbed")
    scanner.capabilities = "Hello"
    fails(client, "SCANNER_URL")


def test_refused_settings(client, scanner):
    scanner.start_status = 409
    fails(client, "refused")


def test_no_job_address(client, scanner):
    scanner.location = None
    fails(client, "wasn't understood")


@pytest.mark.parametrize(("status", "message"), [(404, "cancelled"), (500, "reported a problem")])
def test_failure_while_scanning_cancels_the_job(client, scanner, status, message):
    scanner.page_status = status
    fails(client, message)
    assert len(scanner.cancelled) == 1


@pytest.mark.parametrize(
    ("state", "job_state"), [("Processing", "Processing"), ("Processing", None), ("Idle", None)]
)
def test_page_is_wrongly_reported_as_missing(client, scanner, caplog, state, job_state):
    scanner.states, scanner.state, scanner.job_state = ["Idle"], state, job_state
    scanner.page_statuses = [404, 503, 410]
    assert scan(client)["state"] == "done"
    assert len(client.get("/api/drawings").json()) == 1
    assert (scanner.fetched, scanner.cancelled) == (1, [])
    assert f"scanner: {state}, job: {job_state or 'not listed'}" in caplog.text


def test_long_running_job_outlasts_many_missing_answers(client, scanner):
    scanner.job_state, scanner.page_statuses = "Processing", [404] * 10
    assert scan(client)["state"] == "done"


def test_page_is_not_asked_for_right_away(client, scanner, monkeypatch):
    monkeypatch.setattr(escl, "FIRST_ASK_SECONDS", 0.3)
    assert scan(client)["state"] == "done"
    assert scanner.asked_after >= 0.3


def test_job_that_ends_without_a_page_is_started_again(client, scanner):
    scanner.empty_jobs = 1
    assert scan(client)["state"] == "done"
    assert (scanner.started, scanner.cancelled) == (2, [])
    assert len(client.get("/api/drawings").json()) == 1


def test_only_one_new_attempt(client, scanner):
    scanner.empty_jobs = 10
    assert "job: Completed" in fails(client, "returned no page")["details"]
    assert scanner.started == 2


def test_cancelled_at_the_scanner(client, scanner):
    scanner.job_state, scanner.page_statuses = "Canceled", [410] * 5
    assert "job: Canceled" in fails(client, "cancelled")["details"]
    assert len(scanner.page_statuses) == 4


def test_progress(client, scanner):
    scanner.not_ready = 10_000
    started = client.post("/api/drawings/scan").json()
    assert (started["phase"], started["expected_seconds"]) == ("waiting", None)
    while scanner.not_ready == 10_000:
        time.sleep(0.01)
    first, second = (client.get("/api/scanner").json()["scan"] for _ in range(2))
    assert (first["phase"], first["expected_seconds"]) == ("scanning", 15)
    assert 0 <= first["elapsed_seconds"] < second["elapsed_seconds"] < 10

    scanner.not_ready = 0
    while (done := client.get("/api/scanner").json()["scan"])["state"] == "running":
        time.sleep(0.01)
    assert (done["state"], done["phase"], done["elapsed_seconds"]) == ("done", None, None)
    # The next scan is expected to take as long as this one
    assert 0 < client.app.state.scans.expected < 10


def test_page_never_ready(client, scanner, monkeypatch):
    monkeypatch.setattr(escl, "PAGE_SECONDS", 0.2)
    scanner.not_ready = 10_000
    fails(client, "too long")
    assert len(scanner.cancelled) == 1


@pytest.mark.parametrize("image", [b"", b"not an image", page()[:5000]])
def test_damaged_image(client, scanner, image):
    scanner.image = image
    fails(client, "can't be read")


def test_one_scan_at_a_time_and_stopping_frees_the_scanner(settings, scanner):
    scanner.not_ready = 10_000
    with TestClient(create_app(settings)) as client:
        assert client.post("/api/drawings/scan").status_code == 202
        response = client.post("/api/drawings/scan")
        assert response.status_code == 409
        assert "already running" in response.json()["detail"]["text"]
        while scanner.not_ready == 10_000:
            time.sleep(0.01)
    for _ in range(100):
        if scanner.cancelled:
            break
        time.sleep(0.02)
    assert len(scanner.cancelled) == 1


def test_without_a_scanner(settings):
    with TestClient(create_app(dataclasses.replace(settings, scanner_url=None))) as client:
        assert client.get("/api/scanner").json() == {"configured": False, "scan": None}
        assert client.post("/api/drawings/scan").status_code == 409


@pytest.mark.skipif(not shutil.which("openssl"), reason="needs openssl to make a certificate")
@pytest.mark.parametrize("ciphers", [None, "AES256-GCM-SHA384"])
def test_self_signed_certificate(settings, tmp_path, ciphers):
    cert, key = tmp_path / "cert.pem", tmp_path / "key.pem"
    subprocess.run(
        ["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "2"]
        + ["-subj", "/CN=scanner", "-keyout", str(key), "-out", str(cert)],
        check=True,
        capture_output=True,
    )
    tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    tls.load_cert_chain(cert, key)
    if ciphers:  # like the target scanner, which only offers the old RSA key exchange
        tls.maximum_version = ssl.TLSVersion.TLSv1_2
        tls.set_ciphers(ciphers)
    fake = FakeScanner(tls)
    try:
        app = create_app(dataclasses.replace(settings, scanner_url=f"{fake.url}/"))
        with TestClient(app) as client:
            assert scan(client)["state"] == "done"
    finally:
        fake.close()
