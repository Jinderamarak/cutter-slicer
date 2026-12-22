import math

import numpy as np
import pytest
from shapely import LineString, Point
from test_geometry import circle, mesh

from cutter_slicer.cutters.connectors import suggest
from cutter_slicer.cutters.geometry import Line, Parameters, generate

FLANGE = 50  # px, at 0.1 mm per px


def connect(*lines):
    return suggest([Line(*line) for line in lines], FLANGE)


def whole(lines, scale=0.1):
    """The cutter made with the suggested connectors"""
    lines = [Line(*line) for line in lines]
    found = [Line(ends, False, True) for ends in suggest(lines, 5 / scale)]
    return generate(lines + found, scale, Parameters.with_overrides({}))


def radius(point):
    return math.hypot(*point)


def test_three_around_an_inner_circle():
    found = connect(circle(0, 0, 300), circle(0, 0, 100))
    assert len(found) == 3
    for inner, outer in found:
        assert (radius(inner), radius(outer)) == pytest.approx((100, 300), abs=1)
    angles = sorted(math.degrees(math.atan2(y, x)) % 360 for _, (x, y) in found)
    assert np.diff(angles) == pytest.approx([120, 120], abs=8)


def test_an_inner_circle_that_isnt_in_the_middle():
    found = connect(circle(0, 0, 300), circle(150, 0, 100))
    assert len(found) == 3
    assert min(math.dist(*ends) for ends in found) == pytest.approx(50, abs=1)


def test_an_open_line_inside():
    found = connect(circle(0, 0, 300), ([(-100, 0), (100, 0)], False))
    assert len(found) >= 2
    assert mesh(whole([circle(0, 0, 300), ([(-100, 0), (100, 0)], False)])).is_watertight


def test_two_side_by_side():
    first, second = connect(circle(0, 0, 200), circle(500, 0, 200))
    assert math.dist(*first) == pytest.approx(100, abs=1)
    assert math.dist(*second) <= 200
    assert LineString(first).distance(LineString(second)) >= FLANGE


def test_no_room_for_a_second_one():
    assert len(connect(circle(0, 0, 30), circle(80, 0, 30))) == 1


def test_lines_in_the_way_are_not_crossed():
    # The shortest way from the right circle to the rim is blocked by the bar
    lines = [circle(0, 0, 500), circle(300, 0, 60), ([(420, -100), (420, 100)], False)]
    found = connect(*lines)
    for ends in found:
        path = LineString(ends)
        for points, closed in lines:
            line = LineString([*points, points[0]] if closed else points)
            assert path.intersection(line).length < 1
            crossing = path.intersection(line)
            assert crossing.is_empty or crossing.distance(Point(ends[0])) < 1 or (
                crossing.distance(Point(ends[1])) < 1
            )  # fmt: skip
    assert mesh(whole(lines)).is_watertight


def test_nested_and_separate_parts_together():
    lines = [
        circle(0, 0, 300),
        circle(0, 0, 200),
        circle(0, 0, 80),
        circle(700, 0, 200),
        circle(1200, 0, 200),
    ]
    assert len(connect(*lines)) == 3 + 3 + 2 + 2
    model = whole(lines)
    assert mesh(model).is_watertight


def test_only_what_is_missing():
    rim, hub, other = circle(0, 0, 300), circle(0, 0, 100), circle(700, 0, 200)
    link = ([(100, 0), (300, 0)], False, True)
    assert connect(rim) == []
    assert connect(rim, hub, link) == []
    assert connect(rim, hub, ([(100, 0), (300, 0)], False)) == []
    assert len(connect(rim, hub, link, other)) == 2
    # A connector that belongs to nothing is ignored
    assert connect(rim, ([(1000, 0), (1100, 0)], False, True)) == []


def test_random_drawings_always_give_one_solid():
    random = np.random.default_rng(3)
    for _ in range(25):
        lines = []
        for x, y in np.ndindex(3, 2):
            middle = np.array([x, y]) * 700 + random.uniform(-60, 60, 2)
            size = random.uniform(120, 280)
            angles = np.sort(random.uniform(0, 2 * np.pi, 24))
            if np.diff(angles, append=angles[0] + 2 * np.pi).max() > 1.5:
                continue
            around = np.column_stack([np.cos(angles), np.sin(angles)])
            star = around * size * random.uniform(0.7, 1, (24, 1))
            lines.append((middle + star, True))
            for shrink in random.uniform(0.1, 0.4, random.integers(0, 2)):
                lines.append((middle + star * shrink, bool(random.integers(2))))
        assert mesh(whole(lines, scale=random.uniform(0.05, 0.3))).is_watertight
