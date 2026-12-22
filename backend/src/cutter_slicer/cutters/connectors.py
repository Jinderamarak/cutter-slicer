"""Suggests where to connect lines that don't touch, so that they become one cutter.

See docs/cutter-geometry.md.
"""

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np
import shapely
from shapely import LineString, MultiLineString
from shapely.geometry.base import BaseGeometry

from ..drawings.schemas import Point
from .geometry import Line

SAMPLES = 360  # Places to start from, along the lines of one part
TOUCHING = 1e-6
GRID = 0.01  # px
SECTOR = 120  # degrees between connectors around an inner part
MAX_OFFSET = 45  # degrees from the middle of a sector


@dataclass
class _Part:
    """Lines that touch, or that are already connected"""

    cutting: BaseGeometry
    area: BaseGeometry  # everything the lines enclose


def suggest(lines: Sequence[Line], flange_width: float) -> list[tuple[Point, Point]]:
    """The ends of new connectors that join all lines, in the units of the lines."""
    parts = _parts(lines)
    if len(parts) < 2:
        return []
    everything = shapely.union_all([part.cutting for part in parts])
    found = []
    outermost = []
    for part in parts:
        around = [
            other
            for other in parts
            if other is not part
            and other.area.contains(shapely.Point(shapely.get_coordinates(part.cutting)[0]))
        ]
        if around:
            parent = min(around, key=lambda other: other.area.area)
            options = _options(part, parent, everything)
            found += _spread_around(options, part, 2 * flange_width)
        else:
            outermost.append(part)
    for a, b in _shortest_tree(outermost):
        found += _side_by_side(_options(a, b, everything), 2 * flange_width)
    return [
        tuple((round(float(x), 2), round(float(y), 2)) for x, y in line.coords) for line in found
    ]


def _parts(lines: Sequence[Line]) -> list[_Part]:
    shapes = np.array(
        [LineString([*line.points, line.points[0]] if line.closed else line.points)
         for line in lines]
    )  # fmt: skip
    touching: list[list[int]] = [[] for _ in lines]
    pairs = shapely.STRtree(shapes).query(shapes, predicate="dwithin", distance=TOUCHING)
    for a, b in pairs.T:
        touching[a].append(b)
    parts = []
    left = set(range(len(lines)))
    while left:
        group = [left.pop()]
        for i in group:  # grows meanwhile
            new = left.intersection(touching[i])
            left -= new
            group += new
        cutting = [shapes[i] for i in sorted(group) if not lines[i].connector]
        if cutting:
            network = shapely.union_all(cutting, grid_size=GRID)
            area = shapely.union_all(shapely.polygonize([network]).geoms)
            parts.append(_Part(MultiLineString(cutting), area))
    return parts


def _options(a: _Part, b: _Part, everything: BaseGeometry) -> np.ndarray:
    """Short lines from one part to the other, starting with the shortest."""
    # From both, since most of an inner part is nearest to the same side of the outer one
    options = np.concatenate(
        [
            shapely.shortest_line(_places(a), b.cutting),
            shapely.reverse(shapely.shortest_line(_places(b), a.cutting)),
            [shapely.shortest_line(a.cutting, b.cutting)],
        ]
    )
    options = options[shapely.length(options) > 0]
    options = options[np.argsort(shapely.length(options), kind="stable")]
    # Without the ends, which are always on a line
    ends = shapely.get_coordinates(options).reshape(-1, 2, 2)
    inner = shapely.linestrings(
        np.stack([ends[:, 0] * 0.99 + ends[:, 1] * 0.01, ends[:, 0] * 0.01 + ends[:, 1] * 0.99], 1)
    )
    shapely.prepare(everything)
    free = options[~shapely.intersects(everything, inner)]
    # Crossing another line is still better than no connection
    return free if len(free) else options[:1]


def _places(part: _Part) -> np.ndarray:
    lines = shapely.get_parts(part.cutting)
    along = np.linspace(0, 1, SAMPLES // len(lines) + 2)
    return shapely.line_interpolate_point(lines[:, None], along, normalized=True).ravel()


def _spread_around(options: np.ndarray, part: _Part, spacing: float) -> list[LineString]:
    """Up to three, spread around a part that lies inside another one."""
    centre = shapely.get_coordinates(part.cutting.convex_hull.centroid)[0]
    ends = shapely.get_coordinates(options).reshape(-1, 2, 2)[:, 1]
    angles = np.degrees(np.arctan2(*(ends - centre).T[::-1]))
    chosen = [0]
    for direction in (SECTOR, -SECTOR):
        offsets = np.abs((angles - angles[0] - direction + 180) % 360 - 180)
        apart = np.min([np.linalg.norm(ends - ends[i], axis=1) for i in chosen], axis=0)
        # Up to twice as long is fine if it's in the middle of the sector
        scores = shapely.length(options) * (1 + offsets / MAX_OFFSET)
        scores[(offsets > MAX_OFFSET) | (apart < spacing)] = np.inf
        best = int(np.argmin(scores))
        if np.isfinite(scores[best]):
            chosen.append(best)
    return [options[i] for i in chosen]


def _side_by_side(options: np.ndarray, spacing: float) -> list[LineString]:
    """The shortest, and another one far from it if there is room."""
    lengths = shapely.length(options)
    middles = shapely.get_coordinates(options).reshape(-1, 2, 2).mean(axis=1)
    apart = np.linalg.norm(middles - middles[0], axis=1)
    allowed = (apart >= spacing) & (lengths <= 2 * lengths[0])
    if not allowed.any():
        return [options[0]]
    return [options[0], options[int(np.argmax(np.where(allowed, apart / lengths, 0)))]]


def _shortest_tree(parts: list[_Part]) -> list[tuple[_Part, _Part]]:
    """The pairs to connect so that all parts hang together, over the shortest distances."""
    if not parts:
        return []
    shapes = np.array([part.cutting for part in parts])
    distances = shapely.distance(shapes, shapes[0])
    nearest = np.zeros(len(parts), int)
    left = set(range(1, len(parts)))
    pairs = []
    while left:
        new = min(left, key=lambda i: distances[i])
        left.remove(new)
        pairs.append((parts[new], parts[nearest[new]]))
        to_new = shapely.distance(shapes, shapes[new])
        nearest[to_new < distances] = new
        distances = np.minimum(distances, to_new)
    return pairs
