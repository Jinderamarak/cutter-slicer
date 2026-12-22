import io
import time

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image
from samples import Sheet

from cutter_slicer import detection
from cutter_slicer.app import create_app
from cutter_slicer.config import Settings


def png(rgb: np.ndarray) -> bytes:
    return cv2.imencode(".png", rgb)[1].tobytes()


CIRCLE = png(Sheet(800, 600).circle(400, 300, 150).photo())


@pytest.fixture
def client(tmp_path):
    with TestClient(create_app(Settings(data_dir=tmp_path))) as client:
        yield client


def upload(client, data=CIRCLE, name="My circle.png"):
    return client.post("/api/drawings", files={"image": (name, data)})


def finished(client, drawing_id):
    for _ in range(200):
        drawing = client.get(f"/api/drawings/{drawing_id}").json()
        if drawing["detection_state"] != "running":
            return drawing
        time.sleep(0.05)
    raise AssertionError("Detection didn't finish")


def triangle(outline_id="t1", **changes):
    return {
        "id": outline_id,
        "points": [[10, 10], [100, 10], [50, 90]],
        "closed": True,
        "origin": "drawn",
        "edited": False,
    } | changes


def save(client, drawing, outlines):
    return client.put(
        f"/api/drawings/{drawing['id']}/outlines",
        json={"version": drawing["outlines_version"], "outlines": outlines},
    )


def test_upload_and_detect(client):
    response = upload(client)
    assert response.status_code == 201
    drawing = finished(client, response.json()["id"])
    assert drawing["name"] == "My circle"
    assert (drawing["width"], drawing["height"]) == (800, 600)
    assert drawing["mm_per_px"] is None
    assert drawing["detection_state"] == "done"
    assert [(o["closed"], o["origin"], o["edited"]) for o in drawing["outlines"]] == [
        (True, "detected", False)
    ]
    for file in ("image", "thumbnail"):
        response = client.get(f"/api/drawings/{drawing['id']}/{file}")
        assert response.headers["content-type"] == "image/jpeg"
    assert [d["id"] for d in client.get("/api/drawings").json()] == [drawing["id"]]


def test_exif_rotation_is_applied(client):
    image = Image.new("RGB", (400, 200), "white")
    exif = Image.Exif()
    exif[0x0112] = 6  # rotated by 90 degrees
    buffer = io.BytesIO()
    image.save(buffer, "JPEG", exif=exif)
    drawing = upload(client, buffer.getvalue()).json()
    assert (drawing["width"], drawing["height"]) == (200, 400)
    shown = Image.open(io.BytesIO(client.get(f"/api/drawings/{drawing['id']}/image").content))
    assert shown.size == (200, 400)


def test_transparent_png_is_put_on_white(client):
    image = Image.new("RGBA", (300, 300), (0, 0, 0, 0))
    buffer = io.BytesIO()
    image.save(buffer, "PNG")
    drawing = finished(client, upload(client, buffer.getvalue()).json()["id"])
    assert drawing["outlines"] == []
    shown = Image.open(io.BytesIO(client.get(f"/api/drawings/{drawing['id']}/image").content))
    assert shown.getpixel((5, 5)) == (255, 255, 255)


def gif() -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (300, 300)).save(buffer, "GIF")
    return buffer.getvalue()


@pytest.mark.parametrize(
    "data", [b"", b"not an image", gif(), CIRCLE[: len(CIRCLE) // 2], b"x" * (25 * 1024 * 1024 + 1)]
)
def test_bad_uploads_are_rejected(client, tmp_path, data):
    response = upload(client, data)
    assert response.status_code == 422
    assert isinstance(response.json()["detail"], str)
    assert client.get("/api/drawings").json() == []
    assert list((tmp_path / "drawings").iterdir()) == []


def test_rename_and_delete(client, tmp_path):
    drawing_id = upload(client).json()["id"]
    url = f"/api/drawings/{drawing_id}"
    assert client.patch(url, json={"name": "  Star "}).json()["name"] == "Star"
    assert client.patch(url, json={"name": "  "}).status_code == 422
    finished(client, drawing_id)
    assert client.delete(url).status_code == 204
    assert client.get(url).status_code == 404
    assert client.get(f"{url}/image").status_code == 404
    assert client.delete(url).status_code == 404
    assert list((tmp_path / "drawings").iterdir()) == []


def test_calibration(client):
    drawing_id = upload(client).json()["id"]
    url = f"/api/drawings/{drawing_id}/calibration"
    body = {"a": [100, 100], "b": [400, 500], "distance_mm": 100}
    drawing = client.put(url, json=body).json()
    assert drawing["mm_per_px"] == pytest.approx(0.2)
    assert drawing["calibration"] == body
    assert client.put(url, json=body | {"b": [110, 110]}).status_code == 422
    assert client.put(url, json=body | {"distance_mm": 0}).status_code == 422
    assert client.get(f"/api/drawings/{drawing_id}").json()["mm_per_px"] == pytest.approx(0.2)


def test_save_outlines(client):
    drawing = finished(client, upload(client).json()["id"])
    outlines = [triangle("b"), triangle("a", closed=False)]
    response = save(client, drawing, outlines)
    assert response.json() == {"version": drawing["outlines_version"] + 1}
    assert client.get(f"/api/drawings/{drawing['id']}").json()["outlines"] == outlines

    # A second browser that still has the old version must not overwrite this
    assert save(client, drawing, []).status_code == 409


@pytest.mark.parametrize(
    "outlines",
    [
        [triangle(), triangle()],
        [triangle(points=[[0, 0], [1, 1]])],
        [triangle(points=[[0, 0]], closed=False)],
        [triangle(id="../x")],
    ],
)
def test_bad_outlines_are_rejected(client, outlines):
    drawing = finished(client, upload(client).json()["id"])
    assert save(client, drawing, outlines).status_code == 422


def test_detecting_again_keeps_the_users_outlines(client):
    drawing = finished(client, upload(client).json()["id"])
    url = f"/api/drawings/{drawing['id']}"
    detected = drawing["outlines"][0]

    # Untouched detected outlines are replaced
    save(client, drawing, [detected, triangle()])
    assert client.post(f"{url}/detect").status_code == 202
    drawing = finished(client, drawing["id"])
    assert [o["origin"] for o in drawing["outlines"]] == ["drawn", "detected"]
    assert drawing["outlines"][1]["id"] != detected["id"]

    # An edited one stays, and the same line isn't added a second time
    edited = drawing["outlines"][1] | {"edited": True}
    save(client, drawing, [edited])
    client.post(f"{url}/detect")
    assert finished(client, drawing["id"])["outlines"] == [edited]


def test_failed_detection_is_reported(client, monkeypatch):
    def fail(image):
        raise RuntimeError("boom")

    monkeypatch.setattr(detection, "detect", fail)
    drawing = finished(client, upload(client).json()["id"])
    assert drawing["detection_state"] == "failed"
    assert "by hand" in drawing["detection_error"]
    assert save(client, drawing, [triangle()]).status_code == 200


def test_saving_during_detection_is_refused_and_restart_resumes(tmp_path, monkeypatch):
    app = create_app(Settings(data_dir=tmp_path))
    with TestClient(app) as client:
        monkeypatch.setattr(app.state.drawings.jobs, "submit", lambda *args: None)
        drawing = upload(client).json()
        assert drawing["detection_state"] == "running"
        assert save(client, drawing, []).status_code == 409
        assert client.post(f"/api/drawings/{drawing['id']}/detect").status_code == 409
    with TestClient(create_app(Settings(data_dir=tmp_path))) as client:
        assert len(finished(client, drawing["id"])["outlines"]) == 1
