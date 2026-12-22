import math

import cv2
import numpy as np
import pytest
from samples import H, Sheet, W
from shapely import LineString, Polygon

from cutter_slicer.drawings.detection import detect


def found(sheet: Sheet):
    paths = detect(sheet.photo())
    closed = [Polygon(p.points) for p in paths if p.closed]
    opened = [LineString(p.points) for p in paths if not p.closed]
    return closed, opened


def circle_area(r):
    return math.pi * r * r


def test_circle_has_the_right_size_and_few_points():
    paths = detect(Sheet().circle(800, 600, 300).photo())
    assert [p.closed for p in paths] == [True]
    x, y = paths[0].points.T
    assert np.ptp(x) == pytest.approx(600, abs=3)
    assert np.ptp(y) == pytest.approx(600, abs=3)
    assert (x.max() + x.min()) / 2 == pytest.approx(800, abs=1.5)
    assert 15 < len(paths[0].points) < 100


def test_square_keeps_sharp_corners():
    corners = [(400, 300), (1000, 300), (1000, 900), (400, 900)]
    closed, opened = found(Sheet().line(*corners, closed=True))
    assert (len(closed), len(opened)) == (1, 0)
    for corner in corners:
        nearest = min(math.dist(corner, p) for p in closed[0].exterior.coords)
        assert nearest < 2
    assert len(closed[0].exterior.coords) == 5  # the first point is repeated


@pytest.mark.parametrize("pen", [3, 7, 14])
def test_triangle_has_three_points(pen):
    corners = [(800, 250), (1100, 900), (450, 900)]
    (path,) = detect(Sheet(pen=pen).line(*corners, closed=True).photo())
    assert len(path.points) == 3
    for corner in corners:
        assert min(math.dist(corner, p) for p in path.points) < 3


def test_open_line():
    closed, opened = found(Sheet().line((300, 300), (700, 600), (1200, 400)))
    assert (len(closed), len(opened)) == (0, 1)
    assert opened[0].length == pytest.approx(500 + math.hypot(500, 200), rel=0.03)


def test_small_gap_is_joined():
    closed, opened = found(Sheet().circle(800, 600, 300, 0, 356))
    assert (len(closed), len(opened)) == (1, 0)


def test_large_gap_is_left_open():
    closed, opened = found(Sheet().circle(800, 600, 300, 0, 330))
    assert (len(closed), len(opened)) == (0, 1)


def test_gap_at_a_corner_is_joined():
    sheet = Sheet().line((400, 325), (400, 900), (1000, 900), (1000, 300), (400, 300))
    closed, opened = found(sheet)
    assert (len(closed), len(opened)) == (1, 0)


def test_parallel_lines_are_not_joined():
    sheet = Sheet().line((300, 400), (1200, 400)).line((300, 425), (1200, 425))
    closed, opened = found(sheet)
    assert (len(closed), len(opened)) == (0, 2)


def test_circle_with_a_tail():
    closed, opened = found(Sheet().circle(700, 600, 250).line((950, 600), (1300, 650)))
    assert (len(closed), len(opened)) == (1, 1)
    assert closed[0].area == pytest.approx(circle_area(250), rel=0.03)


def test_square_with_a_line_continuing_a_side():
    square = [(400, 300), (1000, 300), (1000, 900), (400, 900)]
    closed, opened = found(Sheet().line(*square, closed=True).line((1000, 300), (1400, 300)))
    assert (len(closed), len(opened)) == (1, 1)
    assert closed[0].area == pytest.approx(600 * 600, rel=0.03)


def test_circle_with_a_line_through_it():
    closed, opened = found(Sheet().circle(800, 600, 250).line((300, 550), (1300, 650)))
    assert (len(closed), len(opened)) == (1, 1)
    assert closed[0].area == pytest.approx(circle_area(250), rel=0.03)
    assert opened[0].length == pytest.approx(math.hypot(1000, 100), rel=0.05)


def test_square_with_a_diagonal():
    square = [(400, 300), (1000, 300), (1000, 900), (400, 900)]
    closed, opened = found(Sheet().line(*square, closed=True).line((400, 300), (1000, 900)))
    assert (len(closed), len(opened)) == (1, 1)
    assert closed[0].area == pytest.approx(600 * 600, rel=0.03)


def test_overlapping_circles_stay_separate():
    closed, opened = found(Sheet().circle(650, 600, 250).circle(950, 600, 250))
    assert (len(closed), len(opened)) == (2, 0)
    for shape in closed:
        assert shape.area == pytest.approx(circle_area(250), rel=0.03)
        assert shape.is_valid


def test_nested_shapes():
    closed, opened = found(Sheet().circle(800, 600, 400).circle(800, 600, 150))
    assert (len(closed), len(opened)) == (2, 0)


def test_two_shapes_linked_by_a_line():
    sheet = Sheet().circle(400, 600, 200).circle(1200, 600, 200).line((600, 600), (1000, 600))
    closed, opened = found(sheet)
    assert (len(closed), len(opened)) == (2, 1)


def test_overshooting_corners_are_trimmed():
    sheet = Sheet()
    sheet.line((390, 300), (1010, 300)).line((390, 900), (1010, 900))
    sheet.line((400, 290), (400, 910)).line((1000, 290), (1000, 910))
    closed, opened = found(sheet)
    assert (len(closed), len(opened)) == (1, 0)


def test_faint_pencil():
    closed, _ = found(Sheet(pen=3, ink=175).circle(800, 600, 300))
    assert len(closed) == 1


def test_thick_marker():
    closed, opened = found(Sheet(pen=22).circle(800, 600, 300))
    assert (len(closed), len(opened)) == (1, 0)


def test_blank_paper():
    assert detect(Sheet().photo()) == []


def test_specks_and_scanner_border_are_ignored():
    sheet = Sheet().circle(800, 600, 300)
    for x, y in [(200, 200), (1400, 250), (300, 1000)]:
        cv2.circle(sheet.image, (x, y), 4, 40, -1)
    cv2.line(sheet.image, (W - 4, 0), (W - 9, H), 30, 5)
    closed, opened = found(sheet)
    assert (len(closed), len(opened)) == (1, 0)


def test_dark_table_around_the_paper_does_not_hide_the_drawing():
    sheet = Sheet().circle(800, 600, 250)
    sheet.image[:, :200] = 60
    sheet.image[:120] = 60
    closed, _ = found(sheet)
    assert any(shape.area == pytest.approx(circle_area(250), rel=0.03) for shape in closed)


def test_large_image_is_scaled_back():
    sheet = Sheet(4800, 3600, pen=12).circle(2400, 1800, 900)
    (path,) = detect(sheet.photo())
    assert np.ptp(path.points[:, 0]) == pytest.approx(1800, abs=8)
    assert (path.points[:, 0].max() + path.points[:, 0].min()) / 2 == pytest.approx(2400, abs=3)


def test_dense_scribble_finishes():
    random = np.random.default_rng(3)
    sheet = Sheet(pen=3).line(*random.uniform([100, 100], [W - 100, H - 100], (60, 2)))
    assert detect(sheet.photo())
