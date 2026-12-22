import base64
import io
import json

import pytest
import trimesh
from fastapi.testclient import TestClient
from test_drawings_api import finished, save, upload

from cutter_slicer.app import create_app
from cutter_slicer.config import Settings
from cutter_slicer.cutters import geometry
from cutter_slicer.cutters.geometry import CutterError, Range


def outline(outline_id, points, closed=True):
    return {
        "id": outline_id,
        "points": points,
        "closed": closed,
        "origin": "drawn",
        "edited": False,
        "connector": False,
    }


OUTLINES = [
    outline("square", [[100, 100], [500, 100], [500, 500], [100, 500]]),
    outline("open", [[100, 100], [500, 100], [500, 500]], closed=False),
    outline("crossed", [[0, 0], [400, 400], [400, 0], [0, 400]]),
]


@pytest.fixture
def drawing(client):
    drawing = finished(client, upload(client).json()["id"])
    save(client, drawing, OUTLINES)
    set_scale(client, drawing["id"], 0.1)
    return drawing["id"]


def set_scale(client, drawing_id, mm_per_px):
    body = {"a": [0, 0], "b": [100, 0], "distance_mm": 100 * mm_per_px}
    assert client.put(f"/api/drawings/{drawing_id}/calibration", json=body).status_code == 200


def create(client, drawing_id, *outline_ids, **changes):
    ids = outline_ids or ["square"]
    body = {"drawing_id": drawing_id, "outline_ids": ids, "name": "Box"} | changes
    return client.post("/api/cutters", json=body)


def extents(stl: bytes):
    return list(trimesh.load_mesh(io.BytesIO(stl), file_type="stl").extents)


def stl(client, cutter_id):
    response = client.get(f"/api/cutters/{cutter_id}/model.stl")
    assert response.status_code == 200
    return response.content


def test_defaults(client):
    defaults = client.get("/api/cutters/defaults").json()
    assert defaults["blade_thickness"] == {"default": 1.2, "min": 0.6, "max": 3}
    assert defaults.keys() == geometry.PARAMETERS.keys()


def test_create_and_download(client, drawing):
    response = create(client, drawing, name="Box: big/small", parameters={"total_height": 20})
    assert response.status_code == 201
    cutter = response.json()
    assert (cutter["width_mm"], cutter["height_mm"]) == pytest.approx((40, 40))
    assert cutter["parameters"]["total_height"] == 20
    assert cutter["parameters"]["blade_thickness"] is None
    assert cutter["error"] is None
    assert cutter["warnings"] == []
    url = f"/api/cutters/{cutter['id']}"
    assert client.get(url).json() == cutter
    assert client.get("/api/cutters").json() == [cutter]

    response = client.get(f"{url}/model.stl")
    assert "Box_%20big_small.stl" in response.headers["content-disposition"]
    assert extents(response.content) == pytest.approx([50, 50, 20], abs=0.01)
    assert client.get(f"{url}/thumbnail").headers["content-type"] == "image/png"


@pytest.mark.parametrize(
    ("outline_id", "parameters", "message"),
    [
        ("crossed", {}, "crosses"),
        ("square", {"total_height": 100}, "between 8 and 40"),
        ("square", {"flange_width": 2, "blade_thickness": 3}, "wider"),
    ],
)
def test_what_cant_become_a_cutter(client, tmp_path, drawing, outline_id, parameters, message):
    source = {"drawing_id": drawing, "outline_ids": [outline_id], "parameters": parameters}
    for response in (
        client.post("/api/cutters/preview", json=source),
        create(client, drawing, outline_id, parameters=parameters),
    ):
        assert response.status_code == 422
        assert message in response.json()["detail"]["text"]
    assert client.get("/api/cutters").json() == []
    assert list((tmp_path / "cutters").iterdir()) == []


def test_a_scale_is_needed(client):
    drawing = finished(client, upload(client).json()["id"])
    save(client, drawing, OUTLINES)
    response = create(client, drawing["id"])
    assert response.status_code == 422
    assert "size" in response.json()["detail"]["text"]


def test_missing_things(client, drawing):
    assert create(client, "nope").status_code == 404
    assert create(client, drawing, "nope").status_code == 404
    assert create(client, drawing, "square", "nope").status_code == 404
    assert create(client, drawing, "square", "square").status_code == 422
    assert create(client, drawing, outline_ids=[]).status_code == 422
    assert client.get("/api/cutters/nope").status_code == 404
    assert client.get("/api/cutters/nope/model.stl").status_code == 404
    assert client.delete("/api/cutters/nope").status_code == 404
    assert create(client, drawing, parameters={"colour": 1}).status_code == 422
    assert client.post("/api/cutters/preview", json={"drawing_id": drawing}).status_code == 422


def test_preview_saves_nothing(client, drawing):
    body = {"drawing_id": drawing, "outline_ids": ["square"], "parameters": {"flange_width": 8}}
    preview = client.post("/api/cutters/preview", json=body).json()
    assert extents(base64.b64decode(preview["stl"])) == pytest.approx([56, 56, 15], abs=0.01)
    assert client.get("/api/cutters").json() == []

    cutter = create(client, drawing).json()
    body = {"cutter_id": cutter["id"], "parameters": {"flange_width": 8}}
    again = client.post("/api/cutters/preview", json=body).json()
    assert again == preview
    assert client.get(f"/api/cutters/{cutter['id']}").json() == cutter


def test_change_and_reset_parameters(client, drawing):
    cutter = create(client, drawing, parameters={"total_height": 20}).json()
    url = f"/api/cutters/{cutter['id']}"
    before = stl(client, cutter["id"])

    # Renaming leaves the model alone
    renamed = client.patch(url, json={"name": "Crate"}).json()
    assert (renamed["name"], renamed["stl_hash"]) == ("Crate", cutter["stl_hash"])

    changed = client.patch(url, json={"parameters": {"flange_width": 8}}).json()
    assert changed["name"] == "Crate"
    assert changed["stl_hash"] != cutter["stl_hash"]
    assert extents(stl(client, cutter["id"])) == pytest.approx([56, 56, 15], abs=0.01)

    # Parameters that don't work change nothing
    assert client.patch(url, json={"parameters": {"flange_width": 99}}).status_code == 422
    assert client.get(url).json() == changed

    client.patch(url, json={"parameters": {"total_height": 20}})
    assert stl(client, cutter["id"]) == before


def test_a_cutter_keeps_its_own_outline_and_scale(client, drawing):
    cutter = create(client, drawing).json()
    current = client.get(f"/api/drawings/{drawing}").json()
    save(client, current, [])
    set_scale(client, drawing, 0.5)
    url = f"/api/cutters/{cutter['id']}"
    client.patch(url, json={"parameters": {"total_height": 30}})
    assert extents(stl(client, cutter["id"])) == pytest.approx([50, 50, 30], abs=0.01)


def test_an_open_line_becomes_a_knife(client, tmp_path, drawing):
    body = {"drawing_id": drawing, "outline_ids": ["open"]}
    preview = client.post("/api/cutters/preview", json=body).json()
    # Half the flange on each side of the 40 mm line
    assert extents(base64.b64decode(preview["stl"])) == pytest.approx([45, 45, 15], abs=0.01)

    cutter = create(client, drawing, "open").json()
    assert (cutter["width_mm"], cutter["height_mm"]) == pytest.approx((40, 40))
    before = stl(client, cutter["id"])
    assert before == base64.b64decode(preview["stl"])
    (tmp_path / "cutters" / cutter["id"] / "model.stl").unlink()
    assert stl(client, cutter["id"]) == before

    changes = {"parameters": {"flange_width": 8}}
    client.patch(f"/api/cutters/{cutter['id']}", json=changes)
    assert extents(stl(client, cutter["id"])) == pytest.approx([48, 48, 15], abs=0.01)


def test_lines_that_almost_touch_become_one_cutter(client, tmp_path, drawing):
    current = client.get(f"/api/drawings/{drawing}").json()
    gap = 0.9 * current["join_distance"]
    lines = [
        outline("rim", [[100, 100], [500, 100], [500, 500], [100, 500]]),
        outline("bar", [[100 + gap, 300], [500 - gap, 300]], closed=False),
    ]
    save(client, current, lines)
    body = {"drawing_id": drawing, "outline_ids": ["rim", "bar"]}
    preview = client.post("/api/cutters/preview", json=body).json()

    cutter = create(client, drawing, "rim", "bar").json()
    assert (cutter["width_mm"], cutter["height_mm"]) == pytest.approx((40, 40))
    assert cutter["warnings"] == []
    before = stl(client, cutter["id"])
    assert before == base64.b64decode(preview["stl"])
    # The bar reaches the walls, so it cuts the opening in two
    section = trimesh.load_mesh(io.BytesIO(before), file_type="stl").section(
        plane_origin=[0, 0, 10], plane_normal=[0, 0, 1]
    )
    assert len(section.discrete) == 3

    # It has its own copy of all lines
    save(client, client.get(f"/api/drawings/{drawing}").json(), [])
    (tmp_path / "cutters" / cutter["id"] / "model.stl").unlink()
    assert stl(client, cutter["id"]) == before


def test_connecting_separate_shapes(client, tmp_path, drawing):
    current = client.get(f"/api/drawings/{drawing}").json()
    rim = outline("rim", [[100, 100], [600, 100], [600, 600], [100, 600]])
    hub = outline("hub", [[300, 300], [400, 300], [400, 400], [300, 400]])
    save(client, current, [rim, hub])
    assert create(client, drawing, "rim", "hub").status_code == 422

    url = f"/api/drawings/{drawing}/connectors"
    found = client.post(url, json={"outline_ids": ["rim", "hub"]}).json()["connectors"]
    assert len(found) == 3
    assert client.post(url, json={"outline_ids": ["rim"]}).json() == {"connectors": []}
    assert client.post(url, json={"outline_ids": ["rim", "nope"]}).status_code == 404
    links = [
        outline(f"link{i}", ends, closed=False) | {"connector": True}
        for i, ends in enumerate(found)
    ]
    # An end that almost touches is extended, and other lines aren't extended to a connector
    (x, y), end = found[0]
    links[0]["points"] = [[x + 0.1 * (end[0] - x) / 5, y + 0.1 * (end[1] - y) / 5], end]
    current = client.get(f"/api/drawings/{drawing}").json()
    assert save(client, current, [rim, hub, *links]).status_code == 200
    saved = client.get(f"/api/drawings/{drawing}").json()["outlines"]
    assert [o["connector"] for o in saved] == [False, False, True, True, True]

    cutter = create(client, drawing, "rim", "hub", "link0", "link1", "link2").json()
    assert (cutter["width_mm"], cutter["height_mm"]) == pytest.approx((50, 50))
    before = stl(client, cutter["id"])
    (tmp_path / "cutters" / cutter["id"] / "model.stl").unlink()
    assert stl(client, cutter["id"]) == before

    only = create(client, drawing, "link0")
    assert only.json()["detail"]["code"] == "onlyConnectors"

    # Detecting again keeps them
    client.post(f"/api/drawings/{drawing}/detect")
    kept = finished(client, drawing)["outlines"]
    assert [o["id"] for o in kept if o["connector"]] == ["link0", "link1", "link2"]


def test_outlines_from_before_connectors(tmp_path, monkeypatch):
    from cutter_slicer.core import db

    with monkeypatch.context() as patch:
        patch.setattr(db, "MIGRATIONS", db.MIGRATIONS[:6])
        with db.Database(tmp_path / "app.db").connect() as con:
            con.execute(
                "INSERT INTO drawings (id, name, source, width, height, detection_state, created,"
                " updated) VALUES ('old', 'Old', 'upload', 100, 100, 'done',"
                " '2026-01-01T00:00:00Z', '2026-01-01T00:00:00Z')"
            )
            con.execute(
                "INSERT INTO outlines VALUES ('old', 'a', 0, '[[0, 0], [9, 9]]', 0, 'drawn', 0)"
            )
    with TestClient(create_app(Settings(data_dir=tmp_path))) as client:
        (line,) = client.get("/api/drawings/old").json()["outlines"]
        assert line["connector"] is False


def test_deleting(client, tmp_path, drawing):
    cutter = create(client, drawing).json()
    response = client.delete(f"/api/drawings/{drawing}")
    assert response.status_code == 409
    assert '"Box"' in response.json()["detail"]["text"]
    assert client.delete(f"/api/cutters/{cutter['id']}").status_code == 204
    assert list((tmp_path / "cutters").iterdir()) == []
    assert client.delete(f"/api/drawings/{drawing}").status_code == 204


def test_a_new_default_applies_to_saved_cutters(client, drawing, monkeypatch):
    follows = create(client, drawing).json()
    chosen = create(client, drawing, parameters={"total_height": 20}).json()
    monkeypatch.setitem(geometry.PARAMETERS, "total_height", Range(default=12, min=8, max=40))
    assert extents(stl(client, follows["id"]))[2] == pytest.approx(12)
    assert extents(stl(client, chosen["id"]))[2] == pytest.approx(20)
    assert client.get(f"/api/cutters/{follows['id']}").json()["stl_hash"] != follows["stl_hash"]
    assert client.get(f"/api/cutters/{chosen['id']}").json() == chosen


def test_a_cutter_that_fails_later_stays_in_the_library(client, drawing, monkeypatch):
    cutter = create(client, drawing).json()

    def fail(*args):
        raise CutterError("noSolidModel")

    with monkeypatch.context() as patch:
        patch.setattr(geometry, "GENERATOR_VERSION", 999)
        patch.setattr(geometry, "generate", fail)
        response = client.get(f"/api/cutters/{cutter['id']}/model.stl")
        assert response.status_code == 422
        assert response.json()["detail"]["code"] == "noSolidModel"
        (listed,) = client.get("/api/cutters").json()
        assert listed["error"] == response.json()["detail"]
        assert listed["width_mm"] == pytest.approx(40)
    # A later version that can make it again clears the error
    assert client.get(f"/api/cutters/{cutter['id']}").json() == cutter


def test_a_lost_model_file_is_made_again(client, tmp_path, drawing):
    cutter = create(client, drawing).json()
    path = tmp_path / "cutters" / cutter["id"] / "model.stl"
    before = path.read_bytes()
    path.unlink()
    assert stl(client, cutter["id"]) == before


def test_a_milestone_1_database_is_upgraded(tmp_path, monkeypatch):
    from cutter_slicer.core import db

    with monkeypatch.context() as patch:
        patch.setattr(db, "MIGRATIONS", db.MIGRATIONS[:1])
        db.Database(tmp_path / "app.db")
    with TestClient(create_app(Settings(data_dir=tmp_path))) as client:
        assert client.get("/api/cutters").json() == []


def test_cutters_from_before_open_lines_stay_closed(tmp_path, monkeypatch):
    from cutter_slicer.core import db

    with monkeypatch.context() as patch:
        patch.setattr(db, "MIGRATIONS", db.MIGRATIONS[:4])
        with db.Database(tmp_path / "app.db").connect() as con:
            con.execute(
                "INSERT INTO cutters (id, name, points, mm_per_px, parameters, created, updated)"
                " VALUES ('old', 'Old', '[[0, 0], [400, 0], [400, 400], [0, 400]]', 0.1, '{}',"
                " '2026-01-01T00:00:00Z', '2026-01-01T00:00:00Z')"
            )
    with TestClient(create_app(Settings(data_dir=tmp_path))) as client:
        assert extents(stl(client, "old")) == pytest.approx([50, 50, 15], abs=0.01)


def test_cutters_from_before_several_lines_stay_the_same(tmp_path, client, drawing, monkeypatch):
    from cutter_slicer.core import db

    expected = {
        name: create(client, drawing, name).json()["stl_hash"] for name in ("square", "open")
    }
    old = tmp_path / "old"
    with monkeypatch.context() as patch:
        patch.setattr(db, "MIGRATIONS", db.MIGRATIONS[:5])
        with db.Database(old / "app.db").connect() as con:
            for shape in OUTLINES[:2]:
                con.execute(
                    "INSERT INTO cutters (id, name, points, closed, mm_per_px, parameters, created,"
                    " updated) VALUES (?, 'Old', ?, ?, 0.1, '{}', '2026-01-01T00:00:00Z',"
                    " '2026-01-01T00:00:00Z')",
                    (shape["id"], json.dumps(shape["points"]), shape["closed"]),
                )
    with TestClient(create_app(Settings(data_dir=old))) as upgraded:
        for name, stl_hash in expected.items():
            assert upgraded.get(f"/api/cutters/{name}").json()["stl_hash"] == stl_hash
