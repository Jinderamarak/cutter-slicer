import type { Outline } from "../../../api/client";

export type Point = [number, number];

export const distance = (a: Point, b: Point) => Math.hypot(a[0] - b[0], a[1] - b[1]);

/** The [start, end] point indexes of every segment, with the closing one if there is one. */
export function segments(outline: Pick<Outline, "points" | "closed">): [number, number][] {
  const count = outline.points.length;
  const result: [number, number][] = [];
  for (let i = 0; i + 1 < count; i++) result.push([i, i + 1]);
  if (outline.closed && count > 2) result.push([count - 1, 0]);
  return result;
}

function nearestOnSegment(p: Point, a: Point, b: Point): Point {
  const dx = b[0] - a[0];
  const dy = b[1] - a[1];
  const squared = dx * dx + dy * dy;
  const t = squared === 0 ? 0 : ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / squared;
  const clamped = Math.min(1, Math.max(0, t));
  return [a[0] + clamped * dx, a[1] + clamped * dy];
}

const distanceToSegment = (p: Point, a: Point, b: Point) => distance(p, nearestOnSegment(p, a, b));

export function distanceToOutline(p: Point, outline: Outline): number {
  let nearest = Infinity;
  for (const [i, j] of segments(outline)) {
    nearest = Math.min(nearest, distanceToSegment(p, outline.points[i]!, outline.points[j]!));
  }
  return nearest;
}

/** The nearest place on a line that cuts, or the point itself if there is none close enough. */
export function snapToLines(p: Point, outlines: Outline[], within: number): Point {
  let best = p;
  let nearest = within;
  for (const outline of outlines) {
    if (outline.connector) continue;
    for (const [i, j] of segments(outline)) {
      const place = nearestOnSegment(p, outline.points[i]!, outline.points[j]!);
      const d = distance(p, place);
      if (d <= nearest) {
        nearest = d;
        best = place;
      }
    }
  }
  return best;
}

export function nearestPoint(p: Point, points: Point[], within: number): number | null {
  let best: number | null = null;
  let nearest = within;
  points.forEach((point, i) => {
    const d = distance(p, point);
    if (d <= nearest) {
      nearest = d;
      best = i;
    }
  });
  return best;
}

/** The two points that are farthest from each other. Needs at least one point. */
export function farthestPoints(points: Point[]): [Point, Point] {
  let farthest: [Point, Point] = [points[0]!, points[0]!];
  let longest = 0;
  points.forEach((a, i) => {
    for (const b of points.slice(i + 1)) {
      const d = distance(a, b);
      if (d > longest) {
        longest = d;
        farthest = [a, b];
      }
    }
  });
  return farthest;
}

function bounds(points: Point[]) {
  let [left, top, right, bottom] = [Infinity, Infinity, -Infinity, -Infinity];
  for (const [x, y] of points) {
    left = Math.min(left, x);
    right = Math.max(right, x);
    top = Math.min(top, y);
    bottom = Math.max(bottom, y);
  }
  return { left, top, right, bottom };
}

export function size(points: Point[]): { width: number; height: number } {
  const { left, top, right, bottom } = bounds(points);
  return { width: right - left, height: bottom - top };
}

const crossingsCache = new WeakMap<Outline, Point[]>();

/** Where a closed outline crosses or touches itself. Open ones may do so. */
export function selfCrossings(outline: Outline): Point[] {
  if (!outline.closed) return [];
  let crossings = crossingsCache.get(outline);
  if (!crossings) {
    crossings = findCrossings(outline.points);
    crossingsCache.set(outline, crossings);
  }
  return crossings;
}

function findCrossings(all: Point[]): Point[] {
  const points = all.filter((p, i) => distance(p, all[(i + 1) % all.length]!) > 0);
  const count = points.length;
  const crossings: Point[] = [];
  for (let i = 0; i < count; i++) {
    const a = points[i]!;
    const b = points[(i + 1) % count]!;
    const left = Math.min(a[0], b[0]);
    const right = Math.max(a[0], b[0]);
    const top = Math.min(a[1], b[1]);
    const bottom = Math.max(a[1], b[1]);
    for (let j = i + 2; j < count; j++) {
      if (i === 0 && j === count - 1) continue; // neighbours
      const c = points[j]!;
      const d = points[(j + 1) % count]!;
      if (
        (c[0] < left && d[0] < left) ||
        (c[0] > right && d[0] > right) ||
        (c[1] < top && d[1] < top) ||
        (c[1] > bottom && d[1] > bottom)
      )
        continue;
      const crossing = intersection(a, b, c, d);
      if (crossing) crossings.push(crossing);
    }
  }
  return crossings;
}

function intersection(a: Point, b: Point, c: Point, d: Point): Point | null {
  const rx = b[0] - a[0];
  const ry = b[1] - a[1];
  const sx = d[0] - c[0];
  const sy = d[1] - c[1];
  const cross = rx * sy - ry * sx;
  const qx = c[0] - a[0];
  const qy = c[1] - a[1];
  if (cross === 0) {
    if (qx * ry - qy * rx !== 0) return null; // parallel
    // On one line: they overlap if an end of one lies on the other
    for (const [p, from, to] of [
      [c, a, b],
      [d, a, b],
      [a, c, d],
    ] as const) {
      if (distanceToSegment(p, from, to) === 0) return p;
    }
    return null;
  }
  const t = (qx * sy - qy * sx) / cross;
  const u = (qx * ry - qy * rx) / cross;
  return t >= 0 && t <= 1 && u >= 0 && u <= 1 ? [a[0] + t * rx, a[1] + t * ry] : null;
}

const near = (a: ReturnType<typeof bounds>, b: ReturnType<typeof bounds>, within: number) =>
  a.left <= b.right + within &&
  b.left <= a.right + within &&
  a.top <= b.bottom + within &&
  b.top <= a.bottom + within;

/** Whether two outlines cross, or an open one ends at the other. */
function touch(a: Outline, b: Outline, within: number): boolean {
  const endsAt = (line: Outline, other: Outline) =>
    !line.closed && ends(line.points).some((end) => distanceToOutline(end, other) <= within);
  if (endsAt(a, b) || endsAt(b, a)) return true;
  const box = bounds(b.points);
  return segments(a).some(([i, j]) => {
    const [p, q] = [a.points[i]!, a.points[j]!];
    return (
      near(bounds([p, q]), box, 0) &&
      segments(b).some(([k, l]) => intersection(p, q, b.points[k]!, b.points[l]!))
    );
  });
}

/** Groups the outlines that touch, directly or through others. Each group makes one cutter. */
export function connectedShapes(outlines: Outline[], within: number): Outline[][] {
  const boxes = outlines.map((outline) => bounds(outline.points));
  const left = new Set(outlines.keys());
  const shapes: Outline[][] = [];
  for (const first of left) {
    left.delete(first);
    const shape = [first];
    // The shape grows while this goes through it
    for (const i of shape) {
      for (const j of left) {
        if (!near(boxes[i]!, boxes[j]!, within)) continue;
        if (!touch(outlines[i]!, outlines[j]!, within)) continue;
        left.delete(j);
        shape.push(j);
      }
    }
    shapes.push(shape.sort((a, b) => a - b).map((i) => outlines[i]!));
  }
  return shapes;
}

/** Removes points that lie within the tolerance of a straight line (Douglas-Peucker). */
export function simplify(points: Point[], tolerance: number): Point[] {
  const keep = new Set([0, points.length - 1]);
  const stack: [number, number][] = [[0, points.length - 1]];
  while (stack.length) {
    const [from, to] = stack.pop()!;
    let farthest = tolerance;
    let index = -1;
    for (let i = from + 1; i < to; i++) {
      const d = distanceToSegment(points[i]!, points[from]!, points[to]!);
      if (d > farthest) {
        farthest = d;
        index = i;
      }
    }
    if (index > 0) {
      keep.add(index);
      stack.push([from, index], [index, to]);
    }
  }
  return points.filter((_, i) => keep.has(i));
}

const ends = (points: Point[]) => [points[0]!, points[points.length - 1]!] as const;

/** Drops the last points while they are practically at the start. */
function withoutOverlap(points: Point[]): Point[] {
  let count = points.length;
  while (count > 1 && distance(points[count - 1]!, points[0]!) < 0.5) count--;
  return points.slice(0, count);
}

export const canClose = (outline: Outline) =>
  !outline.closed && withoutOverlap(outline.points).length >= 3;

export function closeOutline(outline: Outline): Outline {
  return { ...outline, points: withoutOverlap(outline.points), closed: true, edited: true };
}

/** Connects two open outlines at the two ends that are nearest to each other. */
export function joinOutlines(a: Outline, b: Outline): Outline {
  const [aStart, aEnd] = ends(a.points);
  const [bStart, bEnd] = ends(b.points);
  const options: [number, () => Point[]][] = [
    [distance(aEnd, bStart), () => [...a.points, ...b.points]],
    [distance(aEnd, bEnd), () => [...a.points, ...b.points.toReversed()]],
    [distance(aStart, bStart), () => [...a.points.toReversed(), ...b.points]],
    [distance(aStart, bEnd), () => [...b.points, ...a.points]],
  ];
  options.sort((x, y) => x[0] - y[0]);
  return {
    id: a.id,
    points: options[0]![1](),
    closed: false,
    origin: a.origin === "drawn" || b.origin === "drawn" ? "drawn" : "detected",
    edited: true,
    connector: false,
  };
}

/** Holds the shapes at its ends together as one cutter, without cutting. */
export const newConnector = (a: Point, b: Point): Outline => ({
  id: newId(),
  points: [a, b],
  closed: false,
  origin: "drawn",
  edited: false,
  connector: true,
});

/** A new outline from drawn points, closed if it ends near its start. Null if too small. */
export function drawnOutline(points: Point[], closeWithin: number): Outline | null {
  const [start, end] = points.length ? ends(points) : [];
  if (!start || !end || Math.max(...Object.values(size(points))) < closeWithin / 2) return null;
  const closed = points.length > 3 && distance(start, end) <= closeWithin;
  const kept = closed ? points.slice(0, -1) : points;
  if (kept.length < 2) return null;
  return { id: newId(), points: kept, closed, origin: "drawn", edited: false, connector: false };
}

/** crypto.randomUUID needs HTTPS, which a home server usually doesn't have. */
export function newId(): string {
  return Array.from(crypto.getRandomValues(new Uint8Array(16)), (byte) =>
    byte.toString(16).padStart(2, "0"),
  ).join("");
}
