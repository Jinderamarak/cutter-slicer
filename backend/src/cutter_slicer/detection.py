"""Finds drawn lines in an image. See docs/image-to-outline.md.

Lengths below are in pixels of a working copy of the image, which is scaled down to
WORKING_SIDE. Results are scaled back to the original image.
"""

from __future__ import annotations

import itertools
import math
from collections import defaultdict
from dataclasses import dataclass

import cv2
import networkx as nx
import numpy as np
from scipy.ndimage import gaussian_filter1d
from shapely import LineString, simplify
from skimage.morphology import skeletonize

WORKING_SIDE = 2400

# Fractions of the image diagonal
GAP_TOLERANCE = 0.02
SPECK_SIZE = 0.008
SPUR_LENGTH = 0.006
MIN_OPEN_LENGTH = 0.012

# Fractions of the longer image side
BORDER_STRIP = 0.015
MAX_STROKE_WIDTH = 0.025

MAX_STRAIGHT_TURN = 50  # degrees a line may turn where it passes through a junction
MAX_GAP_TURN = 150  # total turn allowed when bridging a gap; two parallel lines need 180
CORNER_TURN = 45
SMOOTHING = 2.0
SIMPLIFY_TOLERANCE = 0.7
MAX_PAIRING_TRIALS = 3000


@dataclass
class Path:
    points: np.ndarray  # N x 2, x and y
    closed: bool


@dataclass
class Edge:
    """A stretch of centreline between two nodes (junctions or line ends)."""

    points: np.ndarray
    a: int
    b: int

    def __post_init__(self) -> None:
        self.length = _length(self.points)


# One end of an edge: (edge index, 0 for its start or 1 for its end)
End = tuple[int, int]


def detect(rgb: np.ndarray) -> list[Path]:
    height, width = rgb.shape[:2]
    scale = min(1.0, WORKING_SIDE / max(height, width))
    if scale < 1:
        size = (max(1, round(width * scale)), max(1, round(height * scale)))
        rgb = cv2.resize(rgb, size, interpolation=cv2.INTER_AREA)
    diagonal = math.hypot(*rgb.shape[:2])

    ink = _clean(_find_ink(rgb), diagonal)
    skeleton = skeletonize(ink)
    if not skeleton.any():
        return []
    distance = cv2.distanceTransform(ink.astype(np.uint8), cv2.DIST_L2, 5)
    stroke = max(2.0, 2 * float(np.median(distance[skeleton])))

    edges, paths = _trace(skeleton)
    edges = _drop_spurs(edges, max(SPUR_LENGTH * diagonal, 1.5 * stroke))
    edges = _merge_close_junctions(edges, stroke)
    paths += _connect(edges, stroke)
    paths = _join_gaps(paths, GAP_TOLERANCE * diagonal, stroke)

    result = []
    for path in paths:
        if not path.closed and _length(path.points) < MIN_OPEN_LENGTH * diagonal:
            continue
        points = _smooth(path, stroke)
        if len(points) < (3 if path.closed else 2):
            continue
        # Pixel centres are at +0.5 in image coordinates
        points = (points + 0.5) / [rgb.shape[1] / width, rgb.shape[0] / height]
        result.append(Path(points, path.closed))
    result.sort(key=lambda path: (not path.closed, -_length(path.points)))
    return result


# --- Ink ---------------------------------------------------------------------------------------


def _find_ink(rgb: np.ndarray) -> np.ndarray:
    grey = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    grey = cv2.GaussianBlur(grey, (0, 0), 0.8)

    # Paper brightness around each pixel, estimated on a small copy where lines are erased
    small = cv2.resize(grey, None, fx=0.25, fy=0.25, interpolation=cv2.INTER_AREA)
    size = max(9, max(small.shape) // 15) | 1
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (size, size))
    paper = cv2.morphologyEx(small, cv2.MORPH_CLOSE, kernel)
    paper = cv2.GaussianBlur(paper, (0, 0), size / 4)
    paper = cv2.resize(paper, (grey.shape[1], grey.shape[0]), interpolation=cv2.INTER_LINEAR)

    darkness = 1 - grey.astype(np.float32) / np.maximum(paper.astype(np.float32), 1)
    marks = darkness[darkness > 0.1]
    if marks.size == 0:
        return np.zeros(grey.shape, bool)
    threshold = np.clip(0.5 * np.percentile(marks, 90), 0.12, 0.3)
    ink = darkness > threshold

    # Anything much thicker than a pen line is not a line, such as a table beside the paper
    size = max(9, int(MAX_STROKE_WIDTH * max(grey.shape))) | 1
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (size, size))
    blobs = cv2.morphologyEx(ink.astype(np.uint8), cv2.MORPH_OPEN, kernel)
    if blobs.any():
        ink &= cv2.dilate(blobs, np.ones((9, 9), np.uint8)) == 0
    return ink


def _clean(ink: np.ndarray, diagonal: float) -> np.ndarray:
    """Removes specks, and dark lines that scanners leave along the image border."""
    count, labels, stats, _ = cv2.connectedComponentsWithStats(ink.astype(np.uint8), connectivity=8)
    extent = np.maximum(stats[:, cv2.CC_STAT_WIDTH], stats[:, cv2.CC_STAT_HEIGHT])
    keep = extent >= SPECK_SIZE * diagonal

    strip = max(2, round(BORDER_STRIP * max(ink.shape)))
    inside = np.zeros(ink.shape, bool)
    inside[strip:-strip, strip:-strip] = True
    pixels_inside = np.bincount(labels[inside], minlength=count)
    keep &= pixels_inside > 0.03 * stats[:, cv2.CC_STAT_AREA]
    keep[0] = False
    return keep[labels]


# --- Centrelines to a graph --------------------------------------------------------------------

_ORTHOGONAL = ((0, 1), (1, 0), (0, -1), (-1, 0))
_DIAGONAL = ((1, 1), (1, -1), (-1, 1), (-1, -1))


def _trace(skeleton: np.ndarray) -> tuple[list[Edge], list[Path]]:
    """Returns the edges between nodes, and separately the loops that touch nothing."""
    pixels = {(int(y), int(x)) for y, x in np.argwhere(skeleton)}
    links: dict[tuple[int, int], list[tuple[int, int]]] = {}
    for y, x in pixels:
        near = [(y + dy, x + dx) for dy, dx in _ORTHOGONAL if (y + dy, x + dx) in pixels]
        for dy, dx in _DIAGONAL:
            # A diagonal step only counts when there is no way around it
            if (
                (y + dy, x + dx) in pixels
                and (y + dy, x) not in pixels
                and (y, x + dx) not in pixels
            ):
                near.append((y + dy, x + dx))
        links[y, x] = near

    # Neighbouring junction pixels form one node
    node_of: dict[tuple[int, int], int] = {}
    nodes = 0
    for pixel in sorted(pixels):
        if pixel in node_of or len(links[pixel]) in (0, 2):
            continue
        node_of[pixel] = nodes
        if len(links[pixel]) > 2:
            stack = [pixel]
            while stack:
                for near in links[stack.pop()]:
                    if near not in node_of and len(links[near]) > 2:
                        node_of[near] = nodes
                        stack.append(near)
        nodes += 1

    def follow(start, step) -> list[tuple[int, int]]:
        path = [start, step]
        while path[-1] not in node_of and path[-1] != start:
            a, b = links[path[-1]]
            path.append(b if a == path[-2] else a)
        return path

    edges = []
    used = set()
    seen = set(node_of)
    for pixel, node in node_of.items():
        for near in links[pixel]:
            if node_of.get(near) == node or (pixel, near) in used:
                continue
            path = follow(pixel, near)
            used.add((path[-1], path[-2]))
            seen.update(path)
            edges.append(Edge(_to_points(path), node, node_of[path[-1]]))

    loops = []
    for pixel in sorted(pixels):
        if pixel in seen or len(links[pixel]) != 2:
            continue
        path = follow(pixel, links[pixel][0])
        seen.update(path)
        loops.append(Path(_to_points(path[:-1]), True))
    return edges, loops


def _to_points(path: list[tuple[int, int]]) -> np.ndarray:
    return np.array(path, float)[:, ::-1]


def _degrees(edges: list[Edge]) -> dict[int, int]:
    degree: dict[int, int] = defaultdict(int)
    for edge in edges:
        degree[edge.a] += 1
        degree[edge.b] += 1
    return degree


def _drop_spurs(edges: list[Edge], max_length: float) -> list[Edge]:
    """Removes short dead ends, but never so many that the line they sit on is broken."""
    degree = _degrees(edges)
    kept = []
    for edge in sorted(edges, key=lambda edge: edge.length):
        loose = [node for node in (edge.a, edge.b) if degree[node] == 1]
        if edge.length < max_length and len(loose) == 1:
            junction = edge.b if loose[0] == edge.a else edge.a
            if degree[junction] >= 3:
                degree[junction] -= 1
                degree[loose[0]] -= 1
                continue
        kept.append(edge)
    return kept


def _merge_close_junctions(edges: list[Edge], stroke: float) -> list[Edge]:
    """Where two lines cross, thinning often leaves two junctions with a short link between."""
    degree = _degrees(edges)
    parent: dict[int, int] = {}

    def find(node: int) -> int:
        while node in parent:
            node = parent[node]
        return node

    kept = []
    for edge in sorted(edges, key=lambda edge: edge.length):
        a, b = find(edge.a), find(edge.b)
        if edge.length < 2 * stroke and a != b and degree[edge.a] > 1 and degree[edge.b] > 1:
            parent[a] = b
        else:
            kept.append(edge)
    merged = [Edge(edge.points, find(edge.a), find(edge.b)) for edge in kept]
    return [edge for edge in merged if edge.a != edge.b or edge.length >= 3 * stroke]


# --- Graph to paths ----------------------------------------------------------------------------


def _connect(edges: list[Edge], stroke: float) -> list[Path]:
    """Decides which edges continue into each other at every node.

    Edges that are part of some loop are connected first, so that a closed shape stays closed
    whatever lines touch it. The rest continue as straight as possible.
    """
    if not edges:
        return []
    ends_at: dict[int, list[End]] = defaultdict(list)
    for index, edge in enumerate(edges):
        ends_at[edge.a].append((index, 0))
        ends_at[edge.b].append((index, 1))
    direction = {
        (index, side): _end_direction(edge.points, side, stroke)
        for index, edge in enumerate(edges)
        for side in (0, 1)
    }

    graph = nx.MultiGraph()
    graph.add_nodes_from(ends_at)
    graph.add_edges_from((edge.a, edge.b) for edge in edges if edge.a != edge.b)
    bridges = {frozenset(bridge) for bridge in nx.bridges(graph)}
    in_loop = {i for i, edge in enumerate(edges) if frozenset((edge.a, edge.b)) not in bridges}

    pairs: dict[End, End] = {}
    loops = nx.Graph()
    loops.add_edges_from((edges[i].a, edges[i].b) for i in in_loop)
    for component in nx.connected_components(loops):
        ends = {node: [end for end in ends_at[node] if end[0] in in_loop] for node in component}
        pairs |= _pair_loops(edges, ends, direction)

    for ends in ends_at.values():
        free = [end for end in ends if end not in pairs]
        pairs |= _pair_straightest(free, direction, MAX_STRAIGHT_TURN)

    return [
        Path(_chain_points(edges, chain), closed)
        for chain, closed in _chains(range(len(edges)), pairs)
    ]


def _pair_straightest(ends: list[End], direction: dict, max_turn: float = 180) -> dict[End, End]:
    pairs: dict[End, End] = {}
    candidates = [
        (_turn(direction[a], direction[b]), a, b) for a, b in itertools.combinations(ends, 2)
    ]
    for turn, a, b in sorted(candidates):
        if turn <= max_turn and a not in pairs and b not in pairs:
            pairs[a], pairs[b] = b, a
    return pairs


def _pair_loops(edges: list[Edge], ends: dict[int, list[End]], direction: dict) -> dict[End, End]:
    """Finds the pairing whose closed paths enclose the most area.

    That keeps the silhouette when a line runs through a shape. Overlapping shapes enclose the
    same area either way, and then the straightest pairing wins, giving each shape on its own.
    """
    indexes = sorted({index for node_ends in ends.values() for index, _ in node_ends})
    # Shoelace sums per edge, so that a trial doesn't need to visit every point
    twice_area = {i: _shoelace(edges[i].points) for i in indexes}
    everything = np.concatenate([edges[i].points for i in indexes])
    box = float(np.prod(np.maximum(np.ptp(everything, axis=0), 1)))

    def score(choice: dict[int, dict[End, End]]) -> float:
        pairs = {a: b for pairing in choice.values() for a, b in pairing.items()}
        area = 0.0
        for chain, closed in _chains(indexes, pairs):
            if not closed:
                continue
            total = 0.0
            for (index, side), (next_index, next_side) in zip(
                chain, chain[1:] + chain[:1], strict=True
            ):
                total += twice_area[index] if side == 0 else -twice_area[index]
                p = edges[index].points[-1 if side == 0 else 0]
                q = edges[next_index].points[0 if next_side == 0 else -1]
                total += p[0] * q[1] - q[0] * p[1]
            area += abs(total) / 2
        turns = [_turn(direction[a], direction[b]) / 180 for a, b in pairs.items()]
        return area / box - 0.02 * (sum(turns) / len(turns) if turns else 0)

    options = {
        node: _pairings(node_ends) if len(node_ends) <= 6
        else [_pair_straightest(node_ends, direction)]
        for node, node_ends in ends.items()
    }  # fmt: skip
    if math.prod(len(option) for option in options.values()) <= MAX_PAIRING_TRIALS:
        trials = (
            dict(zip(options, combination, strict=True))
            for combination in itertools.product(*options.values())
        )
        best = max(trials, key=score)
    else:
        # Too many combinations: start from the straightest and improve one node at a time
        best = {node: _pair_straightest(node_ends, direction) for node, node_ends in ends.items()}
        best_score = score(best)
        trials_left = MAX_PAIRING_TRIALS
        improved = True
        while improved and trials_left > 0:
            improved = False
            for node, node_options in options.items():
                for option in node_options:
                    trials_left -= 1
                    trial = best | {node: option}
                    trial_score = score(trial)
                    if trial_score > best_score + 1e-9:
                        best, best_score, improved = trial, trial_score, True
                if trials_left <= 0:
                    break
    return {a: b for pairing in best.values() for a, b in pairing.items()}


def _pairings(ends: list[End]) -> list[dict[End, End]]:
    """All ways to pair the ends up, leaving one over if their number is odd."""
    if len(ends) < 2:
        return [{}]
    first, rest = ends[0], ends[1:]
    result = []
    for i, other in enumerate(rest):
        for pairing in _pairings(rest[:i] + rest[i + 1 :]):
            result.append({first: other, other: first} | pairing)
    if len(ends) % 2:
        result += _pairings(rest)
    return result


def _chains(indexes, pairs: dict[End, End]) -> list[tuple[list[End], bool]]:
    """Follows the pairs. Each chain lists edges by the end where they are entered."""
    chains = []
    seen = set()
    for index in indexes:
        if index in seen:
            continue
        # Walk back to the beginning, or around a loop to where we started
        entry = (index, 0)
        while (before := pairs.get(entry)) is not None:
            entry = (before[0], 1 - before[1])
            if entry == (index, 0):
                break
        closed = before is not None
        chain = []
        start = entry
        while True:
            chain.append(entry)
            seen.add(entry[0])
            after = pairs.get((entry[0], 1 - entry[1]))
            if after is None or after == start:
                break
            entry = after
        chains.append((chain, closed))
    return chains


def _chain_points(edges: list[Edge], chain: list[End]) -> np.ndarray:
    return np.concatenate(
        [edges[index].points if side == 0 else edges[index].points[::-1] for index, side in chain]
    )


# --- Gaps --------------------------------------------------------------------------------------


def _join_gaps(paths: list[Path], tolerance: float, stroke: float) -> list[Path]:
    done = [path for path in paths if path.closed]
    lines = [path.points for path in paths if not path.closed]
    if not lines:
        return done

    ends = [(i, side) for i in range(len(lines)) for side in (0, 1)]
    position = {(i, side): lines[i][-side] for i, side in ends}
    outward = {(i, side): -_end_direction(lines[i], side, stroke) for i, side in ends}
    tiny = max(2 * stroke, 0.15 * tolerance)

    candidates = []
    for a, b in itertools.combinations(ends, 2):
        gap = position[b] - position[a]
        distance = float(np.hypot(*gap))
        if distance > tolerance:
            continue
        if min(_length(lines[a[0]]), _length(lines[b[0]])) < 4 * distance:
            continue
        turn = 0.0
        if distance > tiny:
            turn = _angle(outward[a], gap) + _angle(outward[b], -gap)
            if turn > MAX_GAP_TURN:
                continue
        elif a[0] == b[0] and _length(lines[a[0]]) < 6 * stroke:
            continue
        candidates.append((distance * (1 + turn / 180), a, b))

    pairs: dict[End, End] = {}
    for _, a, b in sorted(candidates):
        if a not in pairs and b not in pairs:
            pairs[a], pairs[b] = b, a

    edges = [Edge(points, 0, 0) for points in lines]
    for chain, closed in _chains(range(len(edges)), pairs):
        done.append(Path(_chain_points(edges, chain), closed))
    return done


# --- Smoothing ---------------------------------------------------------------------------------


def _smooth(path: Path, stroke: float) -> np.ndarray:
    points = _resample(path.points, path.closed)
    count = len(points)
    reach = max(6, round(2.5 * stroke))
    if count < 2 * reach + 2:
        return _simplify(points)

    corners = _corners(points, path.closed, reach)
    if path.closed:
        if not corners:
            smooth = gaussian_filter1d(points, SMOOTHING, axis=0, mode="wrap")
            # Two halves, because simplifying keeps both ends of a line where they are
            half = count // 2
            first = _simplify(smooth[: half + 1])
            second = _simplify(np.concatenate([smooth[half:], smooth[:1]]))
            return np.concatenate([first[:-1], second[:-1]])
        points = np.roll(points, -corners[0], axis=0)
        points = np.concatenate([points, points[:1]])
        cuts = [corner - corners[0] for corner in corners] + [count]
    else:
        cuts = [0, *corners, count - 1]

    # Thinning rounds corners off, so rebuild them from the lines on both sides
    skip = round(stroke)
    ends = {cut: points[cut] for cut in cuts}
    trimmed = set(cuts if path.closed else corners)
    for cut in trimmed:
        around = np.arange(skip, skip + reach + 1)
        before, after = cut - around, cut + around
        if path.closed:
            before, after = before % count, after % count
        elif before.min() < 0 or after.max() >= count:
            continue
        ends[cut] = _sharp_corner(points[cut], points[before], points[after], 2 * stroke)

    result = []
    for start, end in itertools.pairwise(cuts):
        first = start + skip if start in trimmed else start + 1
        last = end - skip if end in trimmed else end - 1
        middle = _smooth_between(points[first : last + 1]) if last - first > 2 else points[:0]
        part = np.concatenate([[ends[start]], middle, [ends[end]]])
        result.append(_simplify(part)[:-1])
    if not path.closed:
        result.append(points[-1:])
    result = np.concatenate(result)
    if path.closed and len(result) < 3:
        return _simplify(points[:-1])
    return result


def _sharp_corner(
    corner: np.ndarray, before: np.ndarray, after: np.ndarray, max_shift: float
) -> np.ndarray:
    """Where the lines on both sides of a corner meet, if that is close to the corner."""
    (p, d), (q, e) = (
        (side.mean(axis=0), np.linalg.svd(side - side.mean(axis=0))[2][0])
        for side in (before, after)
    )
    cross = d[0] * e[1] - d[1] * e[0]
    if abs(cross) < 0.1:
        return corner
    along = ((q[0] - p[0]) * e[1] - (q[1] - p[1]) * e[0]) / cross
    sharp = p + along * d
    return sharp if np.hypot(*(sharp - corner)) <= max_shift else corner


def _smooth_between(points: np.ndarray) -> np.ndarray:
    """Smooths a line without moving its two ends."""
    pad = min(len(points) - 1, math.ceil(4 * SMOOTHING))
    if pad < 1:
        return points
    padded = np.pad(points, ((pad, pad), (0, 0)), mode="reflect", reflect_type="odd")
    return gaussian_filter1d(padded, SMOOTHING, axis=0)[pad:-pad]


def _corners(points: np.ndarray, closed: bool, reach: int) -> list[int]:
    if closed:
        before, after = np.roll(points, reach, axis=0), np.roll(points, -reach, axis=0)
    else:
        index = np.arange(len(points))
        before = points[np.maximum(index - reach, 0)]
        after = points[np.minimum(index + reach, len(points) - 1)]
    incoming, outgoing = points - before, after - points
    cross = incoming[:, 0] * outgoing[:, 1] - incoming[:, 1] * outgoing[:, 0]
    dot = (incoming * outgoing).sum(axis=1)
    turn = np.degrees(np.abs(np.arctan2(cross, dot)))
    if not closed:
        turn[:reach] = turn[-reach:] = 0

    corners: list[int] = []
    count = len(points)
    for i in np.argsort(-turn, kind="stable"):
        if turn[i] < CORNER_TURN:
            break
        gaps = [abs(int(i) - corner) for corner in corners]
        if closed:
            gaps = [min(gap, count - gap) for gap in gaps]
        if all(gap > reach for gap in gaps):
            corners.append(int(i))
    return sorted(corners)


def _resample(points: np.ndarray, closed: bool) -> np.ndarray:
    """Spreads the points evenly, about one pixel apart."""
    if closed:
        points = np.concatenate([points, points[:1]])
    steps = np.hypot(*np.diff(points, axis=0).T)
    points = points[np.concatenate([[True], steps > 0])]
    along = np.concatenate([[0], np.cumsum(steps[steps > 0])])
    count = max(2, round(along[-1])) + 1
    at = np.linspace(0, along[-1], count)
    even = np.column_stack([np.interp(at, along, points[:, axis]) for axis in (0, 1)])
    return even[:-1] if closed else even


def _simplify(points: np.ndarray) -> np.ndarray:
    if len(points) < 3:
        return points
    line = simplify(LineString(points), SIMPLIFY_TOLERANCE, preserve_topology=False)
    return np.array(line.coords)


# --- Small helpers -----------------------------------------------------------------------------


def _length(points: np.ndarray) -> float:
    return float(np.hypot(*np.diff(points, axis=0).T).sum())


def _shoelace(points: np.ndarray) -> float:
    x, y = points.T
    return float((x[:-1] * y[1:] - x[1:] * y[:-1]).sum())


def _end_direction(points: np.ndarray, side: int, stroke: float) -> np.ndarray:
    """Points from the end of a line into the line."""
    if side == 1:
        points = points[::-1]
    # Skip the first few pixels, which thinning bends near a junction
    skip = min(round(stroke / 2), len(points) // 3)
    reach = min(skip + max(8, round(3 * stroke)), len(points) - 1)
    return points[reach] - points[skip]


def _angle(a: np.ndarray, b: np.ndarray) -> float:
    return math.degrees(abs(math.atan2(a[0] * b[1] - a[1] * b[0], a[0] * b[0] + a[1] * b[1])))


def _turn(a: np.ndarray, b: np.ndarray) -> float:
    """How much a line turns when it comes in along a and leaves along b. 0 is straight on."""
    return 180 - _angle(a, b)
