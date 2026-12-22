import { expect, test } from "vitest";
import { change, redo, startHistory, undo } from "./history";

test("undo and redo", () => {
  let history = change(change(startHistory("a"), "b"), "c");
  history = undo(undo(history));
  expect(history.present).toBe("a");
  expect(undo(history)).toBe(history);
  history = redo(history);
  expect(history.present).toBe("b");
  history = change(history, "d");
  expect(redo(history)).toBe(history);
  expect(undo(history).present).toBe("b");
});
