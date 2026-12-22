"""Turns a closed outline into a cutter. See docs/cutter-geometry.md."""

import io
from collections.abc import Sequence
from dataclasses import asdict, dataclass

import numpy as np
import shapely
import trimesh
from manifold3d import CrossSection, Manifold
from PIL import Image, ImageDraw
from shapely import MultiPolygon, Polygon

# Raise this when the same outline and parameters would give a different model, so that
# saved models are made again.
GENERATOR_VERSION = 1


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
    "blade_thickness": "Blade thickness",
    "total_height": "Total height",
    "flange_width": "Flange width",
    "flange_height": "Flange height",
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
                    f"{LABELS[name]} must be between {allowed.min:g} and {allowed.max:g} mm."
                )
        if self.flange_width <= self.blade_thickness:
            raise CutterError("The flange must be wider than the blade is thick.")


class CutterError(ValueError):
    """No model can be made. The message is shown to the user."""


@dataclass
class Model:
    stl: bytes
    thumbnail: bytes
    width_mm: float  # of the cut piece, as in the drawing
    height_mm: float
    warnings: list[str]


def generate(
    points: Sequence[tuple[float, float]], mm_per_px: float, parameters: Parameters
) -> Model:
    parameters.check()
    piece = _piece(points, mm_per_px)
    blade_outer = _grow(piece, parameters.blade_thickness)
    flange_outer = _grow(piece, parameters.flange_width)
    blade = _ring(blade_outer, piece)
    flange = _ring(flange_outer, piece)

    solid = _extrude(blade, parameters.total_height) + _extrude(flange, parameters.flange_height)
    left, bottom, right, top = piece.bounds
    return Model(
        stl=_to_stl(solid),
        thumbnail=_draw(blade, flange),
        width_mm=right - left,
        height_mm=top - bottom,
        warnings=_warnings(piece, blade_outer, parameters.blade_thickness),
    )


def _piece(points: Sequence[tuple[float, float]], mm_per_px: float) -> Polygon:
    """The piece that will be cut, in mm and in print position, centred on the origin."""
    drawn = np.asarray(points, float) * mm_per_px
    if len(drawn) < 3:
        raise CutterError("The outline needs at least 3 points.")
    # Image Y points down, so negating it gives the drawing as seen. Negating X mirrors it,
    # because the cutter is turned over before use.
    piece = Polygon(-drawn)
    if not piece.is_valid or piece.area < GRID:
        raise CutterError("The outline crosses or touches itself. Correct it in the drawing.")
    left, bottom, right, top = piece.bounds
    piece = shapely.transform(piece, lambda p: p - [(left + right) / 2, (bottom + top) / 2])
    piece = shapely.set_precision(piece, GRID)
    if not isinstance(piece, Polygon) or piece.is_empty:
        raise CutterError("Part of the outline is too thin. Correct it in the drawing.")
    return Polygon(piece.exterior)


def _grow(piece: Polygon, distance: float) -> Polygon:
    return shapely.set_precision(piece.buffer(distance, quad_segs=ARC_SEGMENTS), GRID)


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
    failure = CutterError("No solid model can be made from this outline. Try to simplify it.")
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


def _warnings(piece: Polygon, blade_outer: Polygon, blade: float) -> list[str]:
    warnings = []
    left, bottom, right, top = piece.bounds
    if max(right - left, top - bottom) < MIN_SIZE:
        warnings.append(
            f"The cut piece is smaller than {MIN_SIZE:g} mm. Check the size set in the drawing."
        )
    notches = blade_outer.buffer(-blade - ROUNDING).difference(piece)
    if blade_outer.interiors or _is_long(notches, blade):
        warnings.append(
            "The outline has a notch so narrow that the blade walls on its two sides merge."
        )
    radius = MIN_PART_WIDTH / 2
    core = piece.buffer(-radius)
    strips = piece.difference(core.buffer(radius + ROUNDING))
    if len(_polygons(core)) != 1 or _is_long(strips, radius):
        warnings.append(
            f"Part of the shape is narrower than {MIN_PART_WIDTH:g} mm, so the material may "
            "get stuck or tear there."
        )
    return warnings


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
