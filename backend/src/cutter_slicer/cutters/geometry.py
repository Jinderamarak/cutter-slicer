"""Turns outlines into a cutter. See docs/cutter-geometry.md."""

import io
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from typing import NamedTuple

import numpy as np
import shapely
import trimesh
from manifold3d import CrossSection, Manifold
from PIL import Image, ImageDraw
from shapely import LineString, MultiPolygon, Polygon
from shapely.geometry.base import BaseGeometry

from ..core.messages import Message, UserError, message

# Raise this when the same outline and parameters would give a different model or warnings, so that
# that saved models are made again.
GENERATOR_VERSION = 2


@dataclass(frozen=True)
class Range:
    default: float
    min: float
    max: float


# All in mm. The frontend reads these from the API.
PARAMETERS = {
    "blade_thickness": Range(default=1.2, min=0.6, max=3),
    "total_height": Range(default=15, min=8, max=40),
    "flange_width": Range(default=5, min=2, max=15),
    "flange_height": Range(default=2, min=1, max=5),
}
LABELS = {
    "blade_thickness": "bladeThickness",
    "total_height": "totalHeight",
    "flange_width": "flangeWidth",
    "flange_height": "flangeHeight",
}

MIN_PART_WIDTH = 3.0
MIN_SIZE = 15.0

GRID = 0.001  # Coordinates are rounded to this, which keeps slivers out of the mesh
ARC_SEGMENTS = 12  # per quarter circle
MIN_OVERLAP = 0.3  # between the end of a connector and the inside of the wall
ROUNDING = 0.02  # Ignored when looking for narrow places, since arcs are made of short lines


@dataclass(frozen=True)
class Parameters:
    blade_thickness: float
    total_height: float
    flange_width: float
    flange_height: float

    @classmethod
    def with_overrides(cls, overrides: dict[str, float]) -> "Parameters":
        return cls(**({name: r.default for name, r in PARAMETERS.items()} | overrides))

    def check(self) -> None:
        for name, value in asdict(self).items():
            allowed = PARAMETERS[name]
            if not allowed.min <= value <= allowed.max:
                raise CutterError(
                    "parameterRange", name=message(LABELS[name]), min=allowed.min, max=allowed.max
                )
        if self.flange_width <= self.blade_thickness:
            raise CutterError("flangeTooNarrow")


class CutterError(UserError):
    """No model can be made."""


class Line(NamedTuple):
    points: Sequence[tuple[float, float]]
    closed: bool
    connector: bool = False  # a strip as high as the flange, without a blade


@dataclass
class Model:
    stl: bytes
    thumbnail: bytes
    width_mm: float  # of the lines, as in the drawing
    height_mm: float
    warnings: list[Message]


def generate(lines: Sequence[Line], mm_per_px: float, parameters: Parameters) -> Model:
    """A closed outline gives a cutter around the shape, an open one a knife along the line.

    Several lines that touch give one cutter around everything they enclose, with knives along the
    rest. Connectors hold lines that don't touch together.
    """
    parameters.check()
    # Image Y points down, so negating it gives the drawing as seen. Negating X mirrors it,
    # because the cutter is turned over before use.
    drawings = [-np.asarray(line.points, float) * mm_per_px for line in lines]
    drawn = drawings[0]
    if all(line.connector for line in lines):
        raise CutterError("onlyConnectors")
    if len(lines) > 1:
        outline, connectors = _network(drawings, lines)
        blade = _walls(outline, parameters.blade_thickness)
        flange = _walls(outline, parameters.flange_width)
        if connectors:
            strips = [_strip(line, parameters.flange_width, outline, flange) for line in connectors]
            flange = shapely.union_all([flange, *strips], grid_size=GRID)
        warnings = _line_warnings(blade, parameters.blade_thickness)
    elif lines[0].closed:
        outline = _piece(drawn)
        blade_outer = _grow(outline, parameters.blade_thickness)
        blade = _ring(blade_outer, outline)
        flange = _ring(_grow(outline, parameters.flange_width), outline)
        warnings = _piece_warnings(outline, blade_outer, parameters.blade_thickness)
    else:
        outline = _line(drawn)
        blade = _grow(outline, parameters.blade_thickness / 2)
        flange = _grow(outline, parameters.flange_width / 2)
        warnings = _line_warnings(blade, parameters.blade_thickness)

    solid = _extrude(blade, parameters.total_height) + _extrude(flange, parameters.flange_height)
    left, bottom, right, top = outline.bounds
    if max(right - left, top - bottom) < MIN_SIZE:
        warnings.insert(0, message("pieceSmall", size=MIN_SIZE))
    return Model(
        stl=_to_stl(solid),
        thumbnail=_draw(blade, flange),
        width_mm=right - left,
        height_mm=top - bottom,
        warnings=warnings,
    )


def _piece(drawn: np.ndarray) -> Polygon:
    """The piece that will be cut, centred on the origin."""
    piece = shapely.set_precision(_centred(_polygon(drawn)), GRID)
    if not isinstance(piece, Polygon) or piece.is_empty:
        raise CutterError("outlineTooThin")
    return Polygon(piece.exterior)


def _line(drawn: np.ndarray) -> LineString:
    """The line that will be cut, centred on the origin. It may cross itself."""
    return _centred(_line_string(drawn))


def _network(
    drawings: list[np.ndarray], lines: Sequence[Line]
) -> tuple[BaseGeometry, list[BaseGeometry]]:
    """All lines that cut together, split where they meet and centred on the origin, and the
    connectors, which go with them."""
    cutting = shapely.GeometryCollection(
        [
            _polygon(drawn).exterior if line.closed else _line_string(drawn)
            for drawn, line in zip(drawings, lines, strict=True)
            if not line.connector
        ]
    )
    middle = _middle(cutting)
    connectors = [
        _moved(_line_string(drawn), middle)
        for drawn, line in zip(drawings, lines, strict=True)
        if line.connector
    ]
    return shapely.union_all(_moved(cutting, middle).geoms, grid_size=GRID), connectors


def _polygon(drawn: np.ndarray) -> Polygon:
    if len(drawn) < 3:
        raise CutterError("outlineTooFewPoints")
    polygon = Polygon(drawn)
    if not polygon.is_valid or polygon.area < GRID:
        raise CutterError("outlineCrosses")
    return polygon


def _line_string(drawn: np.ndarray) -> LineString:
    if len(drawn) < 2 or (line := LineString(drawn)).length < GRID:
        raise CutterError("lineTooShort")
    return line


def _walls(network: BaseGeometry, thickness: float) -> Polygon | MultiPolygon:
    """Outside of everything that lines which touch enclose, so that it's cut to size, and centred
    on the other lines."""
    walls = []
    for lines in _touching_parts(network):
        piece = shapely.union_all(shapely.polygonize([lines]).geoms)
        edge = shapely.MultiLineString([part.exterior for part in _polygons(piece)])
        others = lines.difference(edge)
        walls += [_ring(_grow(piece, thickness), piece), _grow(others, thickness / 2)]
    return shapely.union_all(walls, grid_size=GRID)


def _strip(
    connector: LineString, width: float, network: BaseGeometry, flange: BaseGeometry
) -> BaseGeometry:
    """Doesn't stick out into the opening behind a line that the connector holds on to."""
    strip = _grow(connector, width / 2)
    lines = shapely.union_all([strip.boundary, network.intersection(strip)], grid_size=GRID)
    parts = shapely.get_parts(shapely.polygonize(shapely.get_parts(lines)))
    behind = [
        part
        for part in parts
        if part.intersection(connector).length < 0.05 and part.difference(flange).area > 0.01
    ]
    # Ends inside the wall, since an edge right on the blade's edge would leave slivers
    return strip.difference(shapely.union_all(behind).buffer(MIN_OVERLAP))


def _touching_parts(network: BaseGeometry) -> list[BaseGeometry]:
    """The lines in groups that touch, give or take the rounding to the grid."""
    areas = _polygons(network.buffer(GRID))
    if len(areas) == 1:
        return [network]
    lines = shapely.get_parts(network)
    return [shapely.MultiLineString(list(lines[shapely.intersects(area, lines)])) for area in areas]


def _centred[Shape: BaseGeometry](shape: Shape) -> Shape:
    return _moved(shape, _middle(shape))


def _middle(shape: BaseGeometry) -> list[float]:
    left, bottom, right, top = shape.bounds
    return [(left + right) / 2, (bottom + top) / 2]


def _moved[Shape: BaseGeometry](shape: Shape, origin: list[float]) -> Shape:
    return shapely.transform(shape, lambda p: p - origin)


def _grow(outline: BaseGeometry, distance: float) -> Polygon | MultiPolygon:
    return shapely.set_precision(outline.buffer(distance, quad_segs=ARC_SEGMENTS), GRID)


def _ring(outer: Polygon | MultiPolygon, piece: Polygon | MultiPolygon) -> Polygon | MultiPolygon:
    return outer.difference(piece)


def _polygons(shape: Polygon | MultiPolygon) -> list[Polygon]:
    return [part for part in shapely.get_parts(shape) if isinstance(part, Polygon)]


def _extrude(shape: Polygon | MultiPolygon, height: float) -> Manifold:
    contours = []
    for polygon in _polygons(shape):
        polygon = shapely.orient_polygons(polygon)  # holes must run the other way
        for ring in (polygon.exterior, *polygon.interiors):
            contours.append(np.asarray(ring.coords)[:-1])
    return CrossSection(contours).extrude(height)


def _to_stl(solid: Manifold) -> bytes:
    failure = CutterError("noSolidModel")
    if solid.is_empty() or len(solid.decompose()) != 1:
        raise failure
    mesh = solid.to_mesh()
    stl = trimesh.Trimesh(mesh.vert_properties[:, :3], mesh.tri_verts, process=False).export(
        file_type="stl"
    )
    # Check the file itself, since its rounded numbers are what the slicer gets
    written = trimesh.load_mesh(io.BytesIO(stl), file_type="stl")
    if not written.is_watertight or not written.is_winding_consistent or written.volume <= 0:
        raise failure
    return stl


# --- Warnings ----------------------------------------------------------------------------------


def _piece_warnings(piece: Polygon, blade_outer: Polygon, blade: float) -> list[Message]:
    warnings = []
    notches = blade_outer.buffer(-blade - ROUNDING).difference(piece)
    if blade_outer.interiors or _is_long(notches, blade):
        warnings.append(message("notchNarrow"))
    radius = MIN_PART_WIDTH / 2
    core = piece.buffer(-radius)
    strips = piece.difference(core.buffer(radius + ROUNDING))
    if len(_polygons(core)) != 1 or _is_long(strips, radius):
        warnings.append(message("partNarrow", width=MIN_PART_WIDTH))
    return warnings


def _line_warnings(blade: Polygon | MultiPolygon, thickness: float) -> list[Message]:
    merged = blade.buffer(-thickness / 2 - ROUNDING)
    radius = MIN_PART_WIDTH / 2
    gaps = blade.buffer(radius).buffer(-radius - ROUNDING).difference(blade)
    if _is_long(merged, thickness / 2) or _is_long(gaps, radius):
        return [message("lineClose", width=MIN_PART_WIDTH)]
    return []


def _is_long(remains: Polygon | MultiPolygon, radius: float) -> bool:
    """Tells a narrow slot or strip from what an ordinary corner leaves behind.

    The remains are where a circle of the given radius doesn't fit. In a corner sharper than
    about 30 degrees they are as long as in a slot.
    """
    return any(part.length / 2 > 4 * radius for part in _polygons(remains))


# --- Library picture ---------------------------------------------------------------------------

THUMBNAIL_SIZE = 400
_FLANGE_COLOR = "#a9c3ee"
_BLADE_COLOR = "#1d5fd1"


def _draw(blade: Polygon | MultiPolygon, flange: Polygon | MultiPolygon) -> bytes:
    """The cutter from above in the position of use, so that it matches the drawing."""
    smooth = 3
    size = THUMBNAIL_SIZE * smooth
    left, bottom, right, top = flange.bounds
    scale = 0.9 * size / max(right - left, top - bottom)
    centre = np.array([left + right, bottom + top]) / 2
    image = Image.new("RGB", (size, size), "white")
    pen = ImageDraw.Draw(image)

    def fill(shape: Polygon | MultiPolygon, color: str) -> None:
        mask = Image.new("1", (size, size))
        for polygon in _polygons(shape):
            part = Image.new("1", (size, size))
            for ring, value in [(polygon.exterior, 1), *((r, 0) for r in polygon.interiors)]:
                pixels = size / 2 - (np.asarray(ring.coords) - centre) * scale
                ImageDraw.Draw(part).polygon([tuple(p) for p in pixels], fill=value)
            mask.paste(1, mask=part)
        pen.bitmap((0, 0), mask, fill=color)

    fill(flange, _FLANGE_COLOR)
    fill(blade, _BLADE_COLOR)
    buffer = io.BytesIO()
    image.resize((THUMBNAIL_SIZE, THUMBNAIL_SIZE), Image.Resampling.LANCZOS).save(buffer, "PNG")
    return buffer.getvalue()
