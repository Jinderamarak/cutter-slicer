import { expect, test } from "vitest";
import { formatDuration } from "./format";

test.each([
  [42, "42 s"],
  [2360, "39 min"],
  [3599, "1 h 0 min"],
  [3723, "1 h 2 min"],
  [93784, "26 h 3 min"],
])("%d seconds are shown as %s", (seconds, text) => {
  expect(formatDuration(seconds)).toBe(text);
});
