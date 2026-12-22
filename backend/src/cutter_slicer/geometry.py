"""Turns an outline into a cutter. See docs/cutter-geometry.md."""

import io
from collections.abc import Sequence
from dataclasses import asdict, dataclass

import numpy as np
import shapely
import trimesh
from manifold3d import CrossSection, Manifold
from PIL import Image, ImageDraw
from shapely import LineString, MultiPolygon, Polygon

from .messages import Message, UserError, message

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


@dataclass
class Model:
    stl: bytes
    thumbnail: bytes
    width_mm: float  # of the outline, as in the drawing
    height_mm: float
    warnings: list[Message]


def generate(
    points: Sequence[tuple[float, float]],
    mm_per_px: float,
    parameters: Parameters,
    closed: bool = True,
) -> Model:
    """A closed outline gives a cutter around the shape, an open one a knife along the line."""
    parameters.check()
    # Image Y points down, so negating it gives the drawing as seen. Negating X mirrors it,
    # because the cutter is turned over before use.
    drawn = -np.asarray(points, float) * mm_per_px
    if closed:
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
    if len(drawn) < 3:
        raise CutterError("outlineTooFewPoints")
    piece = Polygon(drawn)
    if not piece.is_valid or piece.area < GRID:
        raise CutterError("outlineCrosses")
    piece = shapely.set_precision(_centred(piece), GRID)
    if not isinstance(piece, Polygon) or piece.is_empty:
        raise CutterError("outlineTooThin")
    return Polygon(piece.exterior)


def _line(drawn: np.ndarray) -> LineString:
    """The line that will be cut, centred on the origin. It may cross itself."""
    if len(drawn) < 2 or (line := LineString(drawn)).length < GRID:
        raise CutterError("lineTooShort")
    return _centred(line)


def _centred[Shape: (Polygon, LineString)](shape: Shape) -> Shape:
    left, bottom, right, top = shape.bounds
    return shapely.transform(shape, lambda p: p - [(left + right) / 2, (bottom + top) / 2])


def _grow(outline: Polygon | LineString, distance: float) -> Polygon:
    return shapely.set_precision(outline.buffer(distance, quad_segs=ARC_SEGMENTS), GRID)


def _ring(outer: Polygon, piece: Polygon) -> Polygon | MultiPolygon:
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


def _line_warnings(blade: Polygon, thickness: float) -> list[Message]:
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
