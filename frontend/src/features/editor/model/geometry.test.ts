import { describe, expect, test } from "vitest";
import type { Outline } from "../../../api/client";
import {
  canClose,
  closeOutline,
  connectedShapes,
  distanceToOutline,
  drawnOutline,
  farthestPoints,
  joinOutlines,
  newConnector,
  type Point,
  segments,
  selfCrossings,
  simplify,
  size,
  snapToLines,
} from "./geometry";

const outline = (points: Point[], closed = false, id = "a"): Outline => ({
  id,
  points,
  closed,
  origin: "detected",
  edited: false,
  connector: false,
});

describe("farthestPoints", () => {
  test("the ends of a line", () => {
    expect(farthestPoints([[0, 0], [10, 5]])).toEqual([[0, 0], [10, 5]]);
  });
  test("a slightly bent line with extra points, in either direction", () => {
    const line: Point[] = [[0, 0], [30, 1], [60, 2], [62, 2], [100, 0]];
    expect(farthestPoints(line)).toEqual([[0, 0], [100, 0]]);
    expect(farthestPoints(line.toReversed())).toEqual([[100, 0], [0, 0]]);
  });
  test("a line whose end hooks back", () => {
    expect(farthestPoints([[5, 3], [0, 0], [100, 0], [96, 3]])).toEqual([[0, 0], [100, 0]]);
  });
  test("a closed shape", () => {
    expect(farthestPoints([[0, 0], [30, 0], [30, 40]])).toEqual([[0, 0], [30, 40]]);
  });
});

describe("selfCrossings", () => {
  test("a square is fine", () => {
    expect(selfCrossings(outline([[0, 0], [10, 0], [10, 10], [0, 10]], true))).toEqual([]);
  });
  test("a triangle is fine", () => {
    expect(selfCrossings(outline([[0, 0], [10, 0], [5, 10]], true))).toEqual([]);
  });
  test("a bow tie crosses in the middle", () => {
    expect(selfCrossings(outline([[0, 0], [10, 10], [10, 0], [0, 10]], true))).toEqual([[5, 5]]);
  });
  test("repeated points aren't crossings", () => {
    const points: Point[] = [[0, 0], [10, 0], [10, 0], [10, 10], [0, 10], [0, 0]];
    expect(selfCrossings(outline(points, true))).toEqual([]);
  });
  test("overlapping parallel sides are found", () => {
    const points: Point[] = [[0, 0], [10, 0], [10, 5], [8, 0], [2, 0], [0, 5]];
    expect(selfCrossings(outline(points, true)).length).toBeGreaterThan(0);
  });
  test("open outlines aren't checked", () => {
    expect(selfCrossings(outline([[0, 0], [10, 10], [10, 0], [0, 10]]))).toEqual([]);
  });
});

test("the closing segment counts only for closed outlines", () => {
  const points: Point[] = [[0, 0], [10, 0], [10, 10]];
  expect(segments(outline(points))).toHaveLength(2);
  expect(segments(outline(points, true))).toHaveLength(3);
  expect(distanceToOutline([5, 5], outline(points, true))).toBeCloseTo(0);
  expect(distanceToOutline([5, 5], outline(points))).toBeCloseTo(5);
});

test("closing drops a last point that sits on the first", () => {
  const open = outline([[0, 0], [10, 0], [10, 10], [0, 0.1]]);
  expect(closeOutline(open)).toMatchObject({
    points: [[0, 0], [10, 0], [10, 10]],
    closed: true,
    edited: true,
  });
  expect(canClose(outline([[0, 0], [10, 0], [0, 0]]))).toBe(false);
});

test.each<[string, Point[], Point[], Point[]]>([
  ["end to start", [[0, 0], [1, 0]], [[2, 0], [3, 0]], [[0, 0], [1, 0], [2, 0], [3, 0]]],
  ["end to end", [[0, 0], [1, 0]], [[3, 0], [2, 0]], [[0, 0], [1, 0], [2, 0], [3, 0]]],
  ["start to start", [[1, 0], [0, 0]], [[2, 0], [3, 0]], [[0, 0], [1, 0], [2, 0], [3, 0]]],
  ["start to end", [[2, 0], [3, 0]], [[0, 0], [1, 0]], [[0, 0], [1, 0], [2, 0], [3, 0]]],
])("joins %s", (_, a, b, expected) => {
  const joined = joinOutlines(outline(a), outline(b, false, "b"));
  expect(joined).toMatchObject({ id: "a", points: expected, closed: false, edited: true });
});

test("drawing closes near the start", () => {
  const points: Point[] = [[0, 0], [100, 0], [100, 100], [0, 100], [3, 4]];
  expect(drawnOutline(points, 10)).toMatchObject({ closed: true, points: points.slice(0, 4) });
  expect(drawnOutline(points, 2)).toMatchObject({ closed: false, points });
  expect(drawnOutline([[0, 0], [1, 1]], 10)).toBeNull();
  expect(drawnOutline([], 10)).toBeNull();
});

test("simplify keeps corners and drops the rest", () => {
  const points: Point[] = [[0, 0], [5, 0.1], [10, 0], [10, 5], [10, 10]];
  expect(simplify(points, 1)).toEqual([[0, 0], [10, 0], [10, 10]]);
});

test("size", () => {
  expect(size([[2, 3], [12, 5], [4, 30]])).toEqual({ width: 10, height: 27 });
});

test("snapToLines", () => {
  const lines = [outline([[0, 0], [100, 0]]), outline([[0, 10], [100, 10]], false, "b")];
  expect(snapToLines([40, 3], lines, 5)).toEqual([40, 0]);
  expect(snapToLines([40, 7], lines, 5)).toEqual([40, 10]);
  expect(snapToLines([40, 30], lines, 5)).toEqual([40, 30]);
  // Connectors hold on to lines, not to each other
  expect(snapToLines([40, 3], [newConnector([0, 0], [100, 0])], 5)).toEqual([40, 3]);
});

describe("connectedShapes", () => {
  const square = (at: number, side: number, id: string) =>
    outline([[at, at], [at + side, at], [at + side, at + side], [at, at + side]], true, id);
  const shapes = (...outlines: Outline[]) =>
    connectedShapes(outlines, 2).map((shape) => shape.map(({ id }) => id).join(""));

  test("lines between two shapes connect all of them", () => {
    const spoke = outline([[1, 50], [39, 50]], false, "c");
    const other = outline([[61, 50], [101, 50]], false, "d");
    expect(shapes(square(0, 100, "a"), square(40, 20, "b"), spoke, other)).toEqual(["abcd"]);
  });
  test("an end that is too far away doesn't", () => {
    expect(shapes(square(0, 100, "a"), outline([[3, 50], [50, 50]], false, "b"))).toEqual(["a", "b"]);
  });
  test("crossing outlines", () => {
    expect(shapes(square(0, 100, "a"), square(50, 100, "b"))).toEqual(["ab"]);
    const cross = outline([[-50, 50], [150, 50]], false, "b");
    expect(shapes(square(0, 100, "a"), cross)).toEqual(["ab"]);
  });
  test("closed shapes that are nested or only close to each other stay apart", () => {
    expect(shapes(square(0, 100, "a"), square(1, 98, "b"), square(101, 50, "c"))).toEqual([
      "a",
      "b",
      "c",
    ]);
  });
  test("a connector joins shapes that don't touch", () => {
    const connector = { ...newConnector([0, 50], [40, 50]), id: "c" };
    expect(shapes(square(0, 100, "a"), square(40, 20, "b"), connector)).toEqual(["abc"]);
    const short = { ...connector, points: [[0, 50], [30, 50]] as Point[] };
    expect(shapes(square(0, 100, "a"), square(40, 20, "b"), short)).toEqual(["ac", "b"]);
  });
  test("the order doesn't matter for what is connected", () => {
    const lines = [[0, 10], [30, 40], [10, 20], [20, 30]].map(([from, to], i) =>
      outline([[from!, 0], [to!, 0]], false, "abcd"[i]),
    );
    expect(shapes(...lines, square(500, 10, "e"))).toEqual(["abcd", "e"]);
  });
});
