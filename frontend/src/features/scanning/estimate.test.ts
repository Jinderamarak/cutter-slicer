import { expect, test } from "vitest";
import { estimateProgress } from "./estimate";

test.each([
  [0, 0, "About 15 s left (estimate)"],
  [7.5, 50, "About 8 s left (estimate)"],
  [14.9, 95, "About 1 s left (estimate)"],
  [15, 95, "Almost done…"],
  [40, 95, "Almost done…"],
])("after %d of 15 seconds", (elapsed, percent, text) => {
  expect(estimateProgress(elapsed, 15)).toEqual({ percent, text });
});
