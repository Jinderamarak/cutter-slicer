import io
import math

import numpy as np
import pytest
import trimesh
from PIL import Image
from samples import Sheet
from shapely import LineString, Point, Polygon

from cutter_slicer.cutters.geometry import PARAMETERS, CutterError, Line, Parameters, generate
from cutter_slicer.drawings.detection import detect

DEFAULTS = Parameters.with_overrides({})
SQUARE = [(100, 100), (500, 100), (500, 500), (100, 500)]
# Looks like an L in the drawing: the foot points right, at the bottom
LETTER_L = [(100, 100), (200, 100), (200, 400), (400, 400), (400, 500), (100, 500)]


def mesh(model) -> trimesh.Trimesh:
    return trimesh.load_mesh(io.BytesIO(model.stl), file_type="stl")


def make(points, scale=0.1, **overrides):
    return generate([Line(points, True)], scale, Parameters.with_overrides(overrides))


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
    return generate([Line(points, False)], scale, Parameters.with_overrides(overrides))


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


# --- Lines that touch --------------------------------------------------------------------------


def combined(*lines, scale=0.1, **overrides):
    lines = [Line(points, closed) for points, closed in lines]
    return generate(lines, scale, Parameters.with_overrides(overrides))


def circle(x, y, radius):
    angles = np.linspace(0, 2 * np.pi, 72, endpoint=False)
    points = np.column_stack([x + radius * np.cos(angles), y + radius * np.sin(angles)])
    return points, True


def wheel(directions=(0, 120, 240), hub=100, rim=300):
    """Two circles, and a spoke in each direction"""
    spokes = [
        ([(r * math.cos(a), r * math.sin(a)) for r in (hub, rim)], False)
        for a in np.radians(directions)
    ]
    return [circle(0, 0, rim), circle(0, 0, hub), *spokes]


def blade_of(model):
    section = mesh(model).section(plane_origin=[0, 0, 10], plane_normal=[0, 0, 1])
    loops = sorted((Polygon(loop[:, :2]) for loop in section.discrete), key=lambda p: -p.area)
    return Polygon(loops[0].exterior, [loop.exterior for loop in loops[1:]])


def test_a_wheel_is_one_cutter():
    model = combined(*wheel())
    assert (model.width_mm, model.height_mm) == pytest.approx((60, 60), abs=0.1)
    assert model.warnings == []
    solid = mesh(model)
    assert solid.is_watertight
    assert solid.extents == pytest.approx([70, 70, 15], abs=0.1)
    blade = blade_of(model)
    assert len(blade.interiors) == 4
    # The outer blade is outside of its line, and the others are centred
    along = blade.intersection(LineString([(-40, 0), (0, 0)]).buffer(0.001)).bounds
    assert along[0] == pytest.approx(-31.2, abs=0.02)
    openings = sorted((Polygon(hole) for hole in blade.interiors), key=lambda p: p.area)
    assert openings[0].bounds == pytest.approx((-9.4, -9.4, 9.4, 9.4), abs=0.02)
    whole = Polygon(blade.exterior).area - blade.area - sum(p.area for p in openings)
    assert whole == pytest.approx(0, abs=0.01)


def test_a_wheel_is_mirrored():
    # One spoke, pointing right in the drawing
    blade = blade_of(combined(*wheel([0])))
    assert blade.covers(LineString([(-29, 0), (-11, 0)]).buffer(0.55))
    assert not blade.intersects(LineString([(11, 0), (29, 0)]))


def test_a_circle_with_a_tail():
    model = combined(circle(0, 0, 200), ([(200, 0), (500, 0)], False))
    assert model.width_mm == pytest.approx(70, abs=0.1)
    assert model.warnings == []
    blade = blade_of(model)
    (opening,) = blade.interiors
    assert Polygon(opening).area == pytest.approx(math.pi * 20**2, rel=0.01)
    assert blade.covers(LineString([(-14, 0), (-34, 0)]).buffer(0.55))


def test_two_shapes_joined_by_a_line():
    model = combined(circle(0, 0, 150), circle(500, 0, 150), ([(150, 0), (350, 0)], False))
    assert mesh(model).is_watertight
    assert len(blade_of(model).interiors) == 2


def test_overlapping_shapes_are_cut_apart_inside():
    model = combined(circle(0, 0, 200), circle(200, 0, 200))
    assert mesh(model).is_watertight
    assert model.width_mm == pytest.approx(60, abs=0.1)
    assert len(blade_of(model).interiors) == 3


def test_open_lines_can_enclose_a_shape():
    left = ([(200, 0), (0, 0), (0, 400), (200, 400)], False)
    right = ([(200, 0), (400, 0), (400, 400), (200, 400)], False)
    model = combined(left, right)
    assert model.warnings == []
    (opening,) = blade_of(model).interiors
    assert Polygon(opening).bounds == pytest.approx((-20, -20, 20, 20), abs=0.01)


def test_open_lines_that_enclose_nothing():
    model = combined(([(0, 0), (400, 0)], False), ([(200, 0), (200, 300)], False))
    assert mesh(model).is_watertight
    assert model.warnings == []
    assert not blade_of(model).interiors


def test_walls_that_are_too_close():
    assert warned(combined(*wheel([0, 5])), "apart")
    assert warned(combined(*wheel([0], hub=290)), "apart")


def test_lines_that_dont_touch_are_refused():
    with pytest.raises(CutterError, match="No solid model"):
        combined(circle(0, 0, 100), circle(500, 0, 100))


def test_a_bad_line_among_others():
    with pytest.raises(CutterError, match="crosses"):
        combined(circle(0, 0, 100), ([(0, 0), (90, 90), (90, 0), (0, 90)], True))
    with pytest.raises(CutterError, match="no length"):
        combined(circle(0, 0, 100), ([(100, 0), (100, 0)], False))


def test_random_wheels_always_give_a_solid():
    random = np.random.default_rng(6)
    for _ in range(60):
        directions = random.uniform(0, 360, random.integers(1, 9))
        lines = [
            (np.asarray(points) + random.normal(0, 1, np.shape(points)), closed)
            for points, closed in wheel(directions, hub=random.uniform(40, 250))
        ]
        scale, thickness = random.uniform(0.05, 0.4), random.uniform(0.6, 3)
        assert mesh(combined(*lines, scale=scale, blade_thickness=thickness)).is_watertight


def test_from_a_drawn_wheel_to_one_cutter():
    sheet = Sheet().circle(800, 600, 400).circle(800, 600, 130)
    for angle in np.radians([90, 200, 330]):
        ends = [(800 + r * math.cos(angle), 600 + r * math.sin(angle)) for r in (130, 400)]
        sheet.line(*ends)
    paths = detect(sheet.photo())
    assert len(paths) == 5
    model = combined(*((path.points, path.closed) for path in paths))
    assert (model.width_mm, model.height_mm) == pytest.approx((80, 80), abs=0.4)
    assert model.warnings == []
    assert len(blade_of(model).interiors) == 4


# --- Connectors --------------------------------------------------------------------------------


def test_connectors_hold_shapes_together_without_cutting():
    rim, hub, *spokes = wheel()
    lines = [Line(*rim), Line(*hub), *(Line(points, False, True) for points, _ in spokes)]
    model = generate(lines, 0.1, DEFAULTS)
    assert (model.width_mm, model.height_mm) == pytest.approx((60, 60), abs=0.1)
    assert model.warnings == []
    solid = mesh(model)
    assert solid.is_watertight
    assert solid.extents == pytest.approx([70, 70, 15], abs=0.1)

    def rings(height):
        section = solid.section(plane_origin=[0, 0, height], plane_normal=[0, 0, 1])
        return sorted(Polygon(loop[:, :2]).bounds[2] for loop in section.discrete)

    # Two separate blades, both outside of their lines
    assert rings(2.1) == pytest.approx([10, 11.2, 30, 31.2], abs=0.02)
    # The flange has the inside of the hub and three openings between the connectors
    assert len(rings(1)) == 5
    # The connectors don't stick out into the inside of the hub
    assert rings(1)[0] == pytest.approx(10, abs=0.02)
    section = solid.section(plane_origin=[0, 0, 1], plane_normal=[0, 0, 1])
    loops = [Polygon(loop[:, :2]) for loop in section.discrete]
    hole = min(loops, key=lambda loop: loop.exterior.hausdorff_distance(Point(0, 0)))
    assert hole.area == pytest.approx(math.pi * 10**2, rel=0.01)


def test_a_connector_doesnt_change_the_size():
    lines = [Line(*circle(0, 0, 100)), Line(*circle(400, 0, 100))]
    model = generate([*lines, Line([(50, 0), (400, 300)], False, True),
                      Line([(100, 0), (300, 0)], False, True)], 0.1, DEFAULTS)  # fmt: skip
    assert (model.width_mm, model.height_mm) == pytest.approx((60, 20), abs=0.1)


def test_connectors_that_dont_work():
    connector = Line([(100, 0), (200, 0)], False, True)
    with pytest.raises(CutterError, match="don't cut"):
        generate([connector], 0.1, DEFAULTS)
    with pytest.raises(CutterError, match="No solid model"):
        generate([Line(*circle(0, 0, 100)), Line(*circle(500, 0, 100)), connector], 0.1, DEFAULTS)
