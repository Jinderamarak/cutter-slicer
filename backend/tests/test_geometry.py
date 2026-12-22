import io
import math

import numpy as np
import pytest
import trimesh
from PIL import Image
from samples import Sheet
from shapely import LineString, Polygon

from cutter_slicer.detection import detect
from cutter_slicer.geometry import PARAMETERS, CutterError, Parameters, generate

DEFAULTS = Parameters.with_overrides({})
SQUARE = [(100, 100), (500, 100), (500, 500), (100, 500)]
# Looks like an L in the drawing: the foot points right, at the bottom
LETTER_L = [(100, 100), (200, 100), (200, 400), (400, 400), (400, 500), (100, 500)]


def mesh(model) -> trimesh.Trimesh:
    return trimesh.load_mesh(io.BytesIO(model.stl), file_type="stl")


def make(points, scale=0.1, **overrides):
    return generate(points, scale, Parameters.with_overrides(overrides))


def hole_at(solid: trimesh.Trimesh, height: float):
    """The opening inside the cutter at a height, in print position"""
    section = solid.section(plane_origin=[0, 0, height], plane_normal=[0, 0, 1])
    loops = sorted((Polygon(loop[:, :2]) for loop in section.discrete), key=lambda p: p.area)
    inner, outer = loops
    assert outer.contains(inner)
    return outer, inner


def test_square_has_the_right_dimensions():
    model = make(SQUARE)
    solid = mesh(model)
    assert (model.width_mm, model.height_mm) == pytest.approx((40, 40))
    assert model.warnings == []
    assert solid.is_watertight
    # Flange on the bed, centred, blade up
    assert solid.bounds == pytest.approx(np.array([[-25, -25, 0], [25, 25, 15]]), abs=0.01)
    for height, outer in [(1, 50), (1.9, 50), (2.1, 42.4), (14.9, 42.4)]:
        polygon, inner = hole_at(solid, height)
        left, bottom, right, top = inner.bounds
        assert (right - left, top - bottom) == pytest.approx((40, 40), abs=0.01)
        left, bottom, right, top = polygon.bounds
        assert (right - left, top - bottom) == pytest.approx((outer, outer), abs=0.01)


def test_volume():
    solid = mesh(make(SQUARE))

    def ring(width):
        return 4 * 40 * width + math.pi * width**2

    expected = ring(5) * 2 + ring(1.2) * 13
    assert solid.volume == pytest.approx(expected, rel=0.002)


def test_print_is_mirrored_and_cuts_the_drawn_shape():
    _, inner = hole_at(mesh(make(LETTER_L)), 10)
    printed = np.array(inner.exterior.coords)
    # Turn it over, left to right, as when pressing it into the clay
    used = printed * [-1, 1]
    # Seen from above, the drawing with Y pointing up
    drawn = np.array(LETTER_L) * [0.1, -0.1]
    drawn -= (drawn.min(axis=0) + drawn.max(axis=0)) / 2
    for corner in drawn:
        assert np.hypot(*(used - corner).T).min() < 0.01
        # and before turning it over it is the mirror image, so not every corner fits
    assert max(np.hypot(*(printed - corner).T).min() for corner in drawn) > 5


def test_thumbnail_matches_the_drawing():
    image = np.asarray(Image.open(io.BytesIO(make(LETTER_L).thumbnail)).convert("L"))
    assert image.shape == (400, 400)
    # Only the top right of an L is empty
    assert image[:130, 270:].min() > 250
    assert image[270:, 270:].min() < 200
    assert image[:130, :130].min() < 200


def test_same_input_gives_the_same_file():
    assert make(LETTER_L).stl == make(LETTER_L).stl


def test_overrides():
    solid = mesh(make(SQUARE, total_height=20, flange_width=8))
    assert solid.extents == pytest.approx([56, 56, 20], abs=0.01)


@pytest.mark.parametrize("name", PARAMETERS)
def test_parameter_limits(name):
    limits = PARAMETERS[name]
    for value in (limits.min - 0.01, limits.max + 0.01):
        with pytest.raises(CutterError, match="must be between"):
            make(SQUARE, **{name: value})
    others = {"flange_width": 4} if name == "blade_thickness" else {}
    for value in (limits.min, limits.max):
        assert mesh(make(SQUARE, **(others | {name: value}))).is_watertight


def test_flange_must_be_wider_than_the_blade():
    with pytest.raises(CutterError, match="wider"):
        make(SQUARE, flange_width=2, blade_thickness=2)


@pytest.mark.parametrize(
    "points",
    [
        [(0, 0), (400, 400), (400, 0), (0, 400)],  # crosses itself
        [(0, 0), (400, 0), (200, 0)],  # flat
        [(0, 0), (400, 0), (400, 400), (200, 0), (0, 400)],  # touches itself
        [(0, 0), (400, 0)],
    ],
)
def test_bad_outlines(points):
    with pytest.raises(CutterError):
        make(points)


def warned(model, text):
    return any(text in warning.text for warning in model.warnings)


def notched(width):
    left, right = 300 - width / 2, 300 + width / 2
    top = [(100, 100), (left, 100), (left, 300), (right, 300), (right, 100), (500, 100)]
    return [*top, (500, 500), (100, 500)]


def test_narrow_notch_warning():
    assert warned(make(notched(20)), "notch")
    assert not warned(make(notched(30)), "notch")
    assert warned(make(notched(30), blade_thickness=2), "notch")


def test_notch_with_a_narrow_mouth():
    points = [(100, 100), (290, 100), (290, 150), (200, 150), (200, 400), (400, 400)]
    points += [(400, 150), (310, 150), (310, 100), (500, 100), (500, 500), (100, 500)]
    model = make(points)
    assert warned(model, "notch")
    assert mesh(model).is_watertight


def test_narrow_part_warning():
    def with_arm(width):
        return [(100, 100), (500, 100), (500, 300), (700, 300), (700, 300 + width)] + [
            (500, 300 + width),
            (500, 500),
            (100, 500),
        ]

    assert warned(make(with_arm(25)), "narrower")
    assert not warned(make(with_arm(35)), "narrower")


def test_narrow_neck_warning():
    neck = [(100, 100), (300, 100), (300, 190), (310, 190), (310, 100), (500, 100)]
    neck += [(500, 300), (310, 300), (310, 210), (300, 210), (300, 300), (100, 300)]
    assert warned(make(neck), "narrower")


def test_small_piece_warning():
    assert warned(make(SQUARE, scale=0.03), "smaller")
    assert not warned(make(SQUARE, scale=0.04), "smaller")


def star(tips=5, inner=0.5):
    angles = np.pi * np.arange(2 * tips) / tips
    radius = np.where(np.arange(2 * tips) % 2, inner, 1) * 300
    return np.column_stack([400 + radius * np.sin(angles), 400 - radius * np.cos(angles)])


def test_ordinary_corners_give_no_warning():
    assert make(star()).warnings == []


def test_wobbly_outlines_always_give_a_solid():
    random = np.random.default_rng(5)
    angles = np.linspace(0, 2 * np.pi, 180, endpoint=False)
    for _ in range(40):
        radius = 300 + sum(
            random.uniform(0, 60) * np.sin(k * angles + random.uniform(0, 7)) for k in range(2, 12)
        )
        points = np.column_stack([radius * np.cos(angles), radius * np.sin(angles)])
        thickness = random.uniform(0.6, 3)
        solid = mesh(make(points, scale=random.uniform(0.03, 0.4), blade_thickness=thickness))
        assert solid.is_watertight
        assert solid.bounds[0][2] == 0


def test_from_photo_to_cutter():
    (path,) = detect(Sheet().circle(800, 600, 300).photo())
    model = make(path.points)
    assert (model.width_mm, model.height_mm) == pytest.approx((60, 60), abs=0.3)
    assert model.warnings == []


# --- Open lines --------------------------------------------------------------------------------


def knife(points, scale=0.1, **overrides):
    return generate(points, scale, Parameters.with_overrides(overrides), closed=False)


def spiral(pitch, turns=3):
    """A swirl whose turns are this many mm apart, at 0.1 mm per pixel"""
    angles = np.linspace(0, 2 * np.pi * turns, 100 * turns)
    radius = 60 + 10 * pitch * angles / (2 * np.pi)
    return np.column_stack([radius * np.cos(angles), radius * np.sin(angles)])


def test_the_blade_and_flange_are_centred_on_an_open_line():
    model = knife([(100, 100), (500, 100)])
    assert (model.width_mm, model.height_mm) == pytest.approx((40, 0))
    assert model.warnings == []
    solid = mesh(model)
    assert solid.is_watertight
    expected = np.array([[-22.5, -2.5, 0], [22.5, 2.5, 15]])
    assert solid.bounds == pytest.approx(expected, abs=0.01)
    for height, width in [(1.9, 5), (2.1, 1.2), (14.9, 1.2)]:
        section = solid.section(plane_origin=[0, 0, height], plane_normal=[0, 0, 1])
        assert section.bounds[:, 1] == pytest.approx([-width / 2, width / 2], abs=0.01)
        assert section.bounds[:, 0] == pytest.approx([-20 - width / 2, 20 + width / 2], abs=0.01)


def test_an_open_line_is_mirrored():
    # An L, with its corner at the bottom left of the drawing
    solid = mesh(knife([(100, 100), (100, 500), (300, 500)]))
    section = solid.section(plane_origin=[0, 0, 10], plane_normal=[0, 0, 1])
    (loop,) = section.discrete
    blade = Polygon(loop[:, :2])
    assert blade.buffer(0.01).covers(LineString([(10, 20), (10, -20), (-10, -20)]))


@pytest.mark.parametrize(
    "points",
    [
        spiral(8),
        [(0, 0), (400, 400), (400, 0), (0, 400)],  # crosses itself
        [(0, 0), (400, 0), (400, 400), (0, 400), (0, 0)],  # ends where it starts
        [(0, 0), (100, 300), (200, 0), (300, 300), (400, 0)],
        [(0, 0), (0, 0), (200, 10)],
    ],
)
def test_open_lines_without_problems(points):
    model = knife(points)
    assert mesh(model).is_watertight
    assert model.warnings == []


def test_close_line_warning():
    for pitch in (0.8, 2, 4):  # walls that merge, and walls with a narrow gap
        model = knife(spiral(pitch, turns=4))
        assert mesh(model).is_watertight
        assert warned(model, "apart")
    assert not warned(knife(spiral(4.5)), "apart")
    assert warned(knife(spiral(4.5), blade_thickness=2), "apart")


def test_short_lines():
    assert warned(knife([(0, 0), (100, 0)]), "smaller")
    for points in ([(5, 5), (5, 5)], [(5, 5)]):
        with pytest.raises(CutterError, match="no length"):
            knife(points)


def test_wobbly_lines_always_give_a_solid():
    random = np.random.default_rng(5)
    for _ in range(40):
        steps = random.normal(0, 25, (150, 2))
        points = np.cumsum(np.cumsum(steps, axis=0) * 0.1, axis=0)
        thickness = random.uniform(0.6, 3)
        solid = mesh(knife(points, scale=random.uniform(0.03, 0.4), blade_thickness=thickness))
        assert solid.is_watertight
        assert solid.bounds[0][2] == 0
