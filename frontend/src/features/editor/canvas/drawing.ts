import type { Point } from "../model/geometry";

export const COLORS = {
  closed: "#1d5fd1",
  open: "#d9480f",
  invalid: "#c2185b",
  connector: "#7048e8",
  selected: "#ffd43b",
  calibration: "#0b7a4b",
};

export const flat = (points: Point[]) => points.flat();
