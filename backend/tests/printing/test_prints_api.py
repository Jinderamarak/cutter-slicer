import dataclasses
import time

import httpx2
import pytest
from fakes.octoprint import KEY, FakeOctoPrint
from fastapi.testclient import TestClient
from test_cutters_api import create as create_cutter
from test_cutters_api import drawing  # noqa: F401
from test_slicing_api import upload as upload_profile

from cutter_slicer.app import create_app
from cutter_slicer.printing import service as prints
from cutter_slicer.printing.octoprint import OctoPrint, OctoPrintError


@pytest.fixture
def octoprint():
    fake = FakeOctoPrint()
    yield fake
    fake.server.shutdown()
    fake.server.server_close()


@pytest.fixture
def settings(settings, octoprint, monkeypatch):
    monkeypatch.setattr(prints, "POLL_SECONDS", 0.03)
    monkeypatch.setattr(prints, "UNCLEAR_SECONDS", 1.5)
    return dataclasses.replace(settings, octoprint_url=octoprint.url, octoprint_api_key=KEY)


@pytest.fixture
def cutter(client, drawing):  # noqa: F811
    return create_cutter(client, drawing, name="Žlutý kůň / 2").json()["id"]


@pytest.fixture
def profile(client):
    return upload_profile(client).json()["id"]


def start(client, cutter, profile, **changes):
    body = {"cutter_id": cutter, "profile_id": profile, "bed_clear": True} | changes
    return client.post("/api/prints", json=body)


def wait_for(client, print_id, condition):
    if isinstance(condition, str):
        state = condition
        condition = lambda p: p["state"] == state  # noqa: E731
    for _ in range(500):
        found = client.get(f"/api/prints/{print_id}").json()
        if condition(found):
            return found
        time.sleep(0.02)
    raise AssertionError(f"Still {found}")


@pytest.fixture
def printing(client, cutter, profile):
    """The id of a print that is under way."""
    response = start(client, cutter, profile)
    assert response.status_code == 202
    return wait_for(client, response.json()["id"], lambda p: p["percent"] is not None)["id"]


# --- Normal prints ---


def test_print_to_the_end(client, octoprint, printing, cutter):
    shown = client.get(f"/api/prints/{printing}").json()
    assert shown["state"] == "printing"
    assert (shown["percent"], shown["elapsed_seconds"], shown["remaining_seconds"]) == (25, 60, 120)
    assert (shown["cutter_id"], shown["profile_name"]) == (cutter, "PLA")
    assert octoprint.current == f"cutter-slicer/zluty-kun-2-{printing[:8]}.gcode"
    assert "G1 X1" in octoprint.uploads[octoprint.current]

    octoprint.state = "paused"
    assert wait_for(client, printing, lambda p: p["paused"])["state"] == "printing"
    octoprint.state = "printing"
    wait_for(client, printing, lambda p: not p["paused"])

    octoprint.end(success=True)
    done = wait_for(client, printing, "done")
    assert done["print_seconds"] == 1234.5
    assert done["finished"] is not None
    assert done["percent"] is None
    assert client.get("/api/prints").json() == [done]
    assert octoprint.cancels == 0


def test_each_print_has_its_own_file(client, octoprint, printing, cutter, profile):
    octoprint.end(success=True)
    wait_for(client, printing, "done")
    second = start(client, cutter, profile).json()["id"]
    wait_for(client, second, "printing")
    assert len(octoprint.uploads) == 2
    assert [p["id"] for p in client.get("/api/prints").json()] == [second, printing]


# --- When a print can't start ---


@pytest.mark.parametrize("bed_clear", [False, None])
def test_the_bed_must_be_confirmed(client, cutter, profile, bed_clear):
    assert start(client, cutter, profile, bed_clear=bed_clear).status_code == 422
    body = {"cutter_id": cutter, "profile_id": profile}
    assert client.post("/api/prints", json=body).status_code == 422
    assert client.get("/api/prints").json() == []


def set_up(octoprint, problem):
    match problem:
        case "busy":
            octoprint.current, octoprint.state = "other.gcode", "printing"
        case "down":
            octoprint.down = True
        case "proxy":
            octoprint.fail_with = 502


@pytest.mark.parametrize(
    ("problem", "message"),
    [
        ("busy", "busy"),
        ("down", "connection to OctoPrint failed"),
        ("proxy", "reported a problem"),
    ],
)
def test_not_ready(client, octoprint, cutter, profile, problem, message):
    ready = {"configured": True, "ready": True, "message": None, "details": None}
    assert client.get("/api/printer").json() == ready
    set_up(octoprint, problem)
    status = client.get("/api/printer").json()
    assert not status["ready"]
    assert message in status["message"]["text"]
    response = start(client, cutter, profile)
    assert response.status_code == 409
    assert message in response.json()["detail"]["text"]
    assert client.get("/api/prints").json() == []
    assert client.get(f"/api/cutters/{cutter}/slices").json() == []


def test_wrong_key_and_address(settings):
    for changes, message in [
        ({"octoprint_api_key": "wrong"}, "refused the API key"),
        ({"octoprint_api_key": ""}, "OCTOPRINT_API_KEY"),
        ({"octoprint_url": "http://127.0.0.1:1"}, "can't be reached"),
        ({"octoprint_url": "octopi.local"}, "can't be reached"),
    ]:
        with TestClient(create_app(dataclasses.replace(settings, **changes))) as client:
            response = client.get("/api/printer")
            assert message in response.json()["message"]["text"]
            assert "wrong" not in response.text


def test_problems_are_explained_and_logged_once(client, octoprint, caplog):
    octoprint.fail_with = 502
    for _ in range(3):
        assert "HTTP 502" in client.get("/api/printer").json()["details"]
    octoprint.fail_with = None
    assert client.get("/api/printer").json()["ready"]
    logged = [
        r.getMessage() for r in caplog.records if r.name == "cutter_slicer.printing.octoprint"
    ]
    assert len(logged) == 2
    assert "HTTP 502" in logged[0]
    assert "again" in logged[1]
    assert KEY not in caplog.text


def test_untrusted_certificate(monkeypatch):
    def fail(*args, **options):
        raise httpx2.ConnectError("[SSL: CERTIFICATE_VERIFY_FAILED] certificate verify failed")

    octoprint = OctoPrint("https://octopi.local", KEY)
    monkeypatch.setattr(octoprint._client, "request", fail)
    with pytest.raises(OctoPrintError, match="certificate of OctoPrint isn't trusted"):
        octoprint.check_ready()


def test_without_octoprint(settings, cutter, profile):
    with TestClient(create_app(dataclasses.replace(settings, octoprint_url=None))) as client:
        assert client.get("/api/printer").json()["configured"] is False
        assert start(client, cutter, profile).status_code == 409


def test_one_print_at_a_time(client, printing, cutter, profile):
    response = start(client, cutter, profile)
    assert response.status_code == 409
    assert "Another print" in response.json()["detail"]["text"]


def test_missing_things(client, cutter, profile):
    assert start(client, "nope", profile).status_code == 404
    assert start(client, cutter, "nope").status_code == 404
    assert client.get("/api/prints/nope").status_code == 404
    assert client.post("/api/prints/nope/cancel").status_code == 404


def test_slicing_fails(client, octoprint, cutter, profile, slicer_behaviour):
    slicer_behaviour.write_text("message")
    result = wait_for(client, start(client, cutter, profile).json()["id"], "failed")
    assert "Something is wrong with the settings" in result["error"]["text"]
    assert octoprint.uploads == {}


def test_printer_taken_while_slicing(client, octoprint, cutter, profile, slicer_behaviour):
    slicer_behaviour.write_text("wait")
    print_id = start(client, cutter, profile).json()["id"]
    set_up(octoprint, "busy")
    slicer_behaviour.write_text("work")
    result = wait_for(client, print_id, "failed")
    assert "busy" in result["error"]["text"]
    assert octoprint.uploads == {}
    # The G-code is ready for the next attempt
    (slice_,) = client.get(f"/api/cutters/{cutter}/slices").json()
    assert slice_["state"] == "done"


def test_octoprint_doesnt_start_it(client, octoprint, cutter, profile):
    octoprint.refuse_print = True
    result = wait_for(client, start(client, cutter, profile).json()["id"], "failed")
    assert "didn't start the print" in result["error"]["text"]


@pytest.mark.parametrize(("moment", "state"), [("before", "failed"), ("after", "printing")])
def test_connection_breaks_during_upload(client, octoprint, cutter, profile, moment, state):
    octoprint.break_upload = moment
    result = wait_for(client, start(client, cutter, profile).json()["id"], state)
    if state == "failed":
        assert "Check the printer" in result["error"]["text"]


# --- When the printer is off ---


def test_a_printer_that_is_off_is_ready(client, octoprint):
    octoprint.connected = False
    status = client.get("/api/printer").json()
    assert status["ready"]
    assert "off or disconnected" in status["message"]["text"]
    assert status["details"] == "Offline after error"


@pytest.mark.parametrize("checks", [0, 4])
def test_octoprint_turns_the_printer_on(client, octoprint, cutter, profile, checks):
    octoprint.connected = False
    octoprint.connects_after = checks
    print_id = start(client, cutter, profile).json()["id"]
    wait_for(client, print_id, lambda p: p["percent"] is not None)
    assert octoprint.starts == 1
    assert len(octoprint.uploads) == 1
    octoprint.end(success=True)
    wait_for(client, print_id, "done")


def test_the_printer_stays_off(client, octoprint, cutter, profile, monkeypatch):
    monkeypatch.setattr(prints, "CONNECT_SECONDS", 0.2)
    octoprint.connected = False
    result = wait_for(client, start(client, cutter, profile).json()["id"], "failed")
    assert "didn't connect" in result["error"]["text"]
    assert result["error_details"] == "Offline after error"


@pytest.fixture
def turning_on(client, octoprint, cutter, profile):
    """The id of a print that was uploaded and waits for the printer."""
    octoprint.connected = False
    print_id = start(client, cutter, profile).json()["id"]
    for _ in range(500):
        if octoprint.uploads:
            return print_id
        time.sleep(0.02)
    raise AssertionError("Nothing was uploaded")


def test_cancel_while_the_printer_turns_on(client, octoprint, turning_on):
    client.post(f"/api/prints/{turning_on}/cancel")
    wait_for(client, turning_on, "cancelled")
    octoprint.connected = True
    assert octoprint.starts == 0


def test_printer_taken_while_it_turns_on(client, octoprint, turning_on):
    octoprint.current, octoprint.state = "other.gcode", "printing"
    octoprint.connected = True
    assert "busy" in wait_for(client, turning_on, "failed")["error"]["text"]
    assert octoprint.starts == 0


def test_octoprint_is_away_while_the_printer_turns_on(client, octoprint, turning_on):
    octoprint.down = True
    time.sleep(0.1)
    octoprint.connected = True
    octoprint.down = False
    wait_for(client, turning_on, "printing")
    assert octoprint.starts == 1


def test_connection_breaks_while_starting(client, octoprint, turning_on):
    octoprint.break_start = True
    octoprint.connected = True
    wait_for(client, turning_on, "printing")
    assert octoprint.starts == 1


# --- Cancelling ---


def test_cancel(client, octoprint, printing):
    response = client.post(f"/api/prints/{printing}/cancel")
    assert response.status_code == 202
    result = wait_for(client, printing, "cancelled")
    assert octoprint.cancels == 1
    assert not result["cancelling"]
    assert client.post(f"/api/prints/{printing}/cancel").status_code == 409


def test_cancel_while_slicing(client, octoprint, cutter, profile, slicer_behaviour):
    slicer_behaviour.write_text("wait")
    print_id = start(client, cutter, profile).json()["id"]
    client.post(f"/api/prints/{print_id}/cancel")
    wait_for(client, print_id, "cancelled")
    slicer_behaviour.write_text("work")
    assert octoprint.uploads == {}


def test_cancel_while_octoprint_is_away(client, octoprint, printing):
    octoprint.down = True
    wait_for(client, printing, lambda p: p["connection_problem"])
    assert client.post(f"/api/prints/{printing}/cancel").json()["cancelling"]
    octoprint.down = False
    wait_for(client, printing, "cancelled")
    assert octoprint.cancels == 1


def test_somebody_elses_print_is_never_cancelled(client, octoprint, printing):
    octoprint.down = True
    wait_for(client, printing, lambda p: p["connection_problem"])
    client.post(f"/api/prints/{printing}/cancel")
    octoprint.end(success=True)
    octoprint.current, octoprint.state = "other.gcode", "printing"
    octoprint.down = False
    wait_for(client, printing, "done")
    assert octoprint.cancels == 0


# --- Things that happen at the printer ---


def test_cancelled_in_octoprint(client, octoprint, printing):
    octoprint.end(success=False)
    assert wait_for(client, printing, "cancelled")["error"] is None


def test_printer_disconnects(client, octoprint, printing):
    octoprint.end(success=False)
    octoprint.connected = False
    # The two changes above can fall on either side of a check
    result = wait_for(client, printing, lambda p: p["finished"])
    assert result["state"] in ("failed", "cancelled")


def test_printer_error_is_explained(client, octoprint, printing):
    octoprint.down = True
    wait_for(client, printing, lambda p: p["connection_problem"])
    octoprint.end(success=False)
    octoprint.connected = False
    octoprint.down = False
    result = wait_for(client, printing, "failed")
    assert "problem with the printer" in result["error"]["text"]
    assert result["error_details"] == "Offline after error"


def test_no_trace_of_the_print(client, octoprint, printing):
    octoprint.end(success=False, record=False)
    octoprint.current = None
    assert "Outcome unknown" in wait_for(client, printing, "failed")["error"]["text"]


def test_octoprint_goes_away_and_returns(client, octoprint, printing):
    octoprint.down = True
    away = wait_for(client, printing, lambda p: p["connection_problem"])
    assert away["state"] == "printing"
    assert away["percent"] is None
    assert away["progress_updated"] is not None
    octoprint.down = False
    back = wait_for(client, printing, lambda p: p["percent"] is not None)
    assert back["connection_problem"] is None


# --- Restarting the app ---


def restarted(settings, client):
    client.__exit__(None, None, None)
    return TestClient(create_app(settings))


def test_restart_while_printing(settings, client, octoprint, printing):
    with restarted(settings, client) as again:
        wait_for(again, printing, lambda p: p["percent"] is not None)
        octoprint.end(success=True)
        wait_for(again, printing, "done")
    client.__enter__()


def test_print_ends_while_the_app_is_off(settings, client, octoprint, printing):
    again = restarted(settings, client)
    octoprint.end(success=True)
    octoprint.current, octoprint.state = "other.gcode", "printing"
    with again:
        assert wait_for(again, printing, "done")["print_seconds"] == 1234.5
    client.__enter__()


def test_restart_while_slicing(settings, client, octoprint, cutter, profile, slicer_behaviour):
    slicer_behaviour.write_text("wait")
    print_id = start(client, cutter, profile).json()["id"]
    with restarted(settings, client) as again:
        assert "restarted" in wait_for(again, print_id, "failed")["error"]["text"]
    slicer_behaviour.write_text("work")
    client.__enter__()


@pytest.mark.parametrize("started", [True, False])
def test_restart_while_uploading(settings, client, octoprint, printing, started):
    again = restarted(settings, client)
    from cutter_slicer.core.db import Database

    with Database(settings.data_dir / "app.db").transaction() as con:
        con.execute("UPDATE prints SET state = 'uploading'")
    if not started:
        octoprint.end(success=False, record=False)
        octoprint.current = None
    with again:
        wait_for(again, printing, "printing" if started else "failed")
    client.__enter__()


# --- Deleting ---


def test_deleted_cutters_and_profiles_stay_in_the_history(
    client,
    tmp_path,
    octoprint,
    printing,
    cutter,
    profile,
    drawing,  # noqa: F811
):
    octoprint.end(success=True)
    wait_for(client, printing, "done")
    slicer_files = tmp_path / "slices"
    assert client.delete(f"/api/profiles/{profile}").status_code == 204
    assert client.get("/api/profiles").json() == []
    other = upload_profile(client, "Other").json()
    assert client.delete(f"/api/cutters/{cutter}").status_code == 204
    assert client.get("/api/cutters").json() == []
    assert client.get(f"/api/cutters/{cutter}").status_code == 404
    assert start(client, cutter, other["id"]).status_code == 404

    (shown,) = client.get("/api/prints").json()
    assert (shown["cutter_name"], shown["cutter_id"]) == ("Žlutý kůň / 2", None)
    assert shown["profile_name"] == "PLA"
    assert len(list(slicer_files.iterdir())) == 1
    assert client.delete(f"/api/drawings/{drawing}").status_code == 204
