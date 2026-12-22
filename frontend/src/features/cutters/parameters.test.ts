import { expect, test } from "vitest";
import type { ParameterDefaults } from "../../api/client";
import { parseParameters, sameOverrides, toTexts } from "./parameters";

const range = (value: number) => ({ default: value, min: 0, max: 100 });
const defaults: ParameterDefaults = {
  blade_thickness: range(1.2),
  total_height: range(15),
  flange_width: range(5),
  flange_height: range(2),
};

test("only changed parameters are kept", () => {
  expect(parseParameters({}, defaults)).toEqual({});
  expect(parseParameters({ blade_thickness: "0,8", total_height: "15.0" }, defaults)).toEqual({
    blade_thickness: 0.8,
  });
});

test("text that isn't a number is refused", () => {
  expect(parseParameters({ total_height: "" }, defaults)).toBeNull();
  expect(parseParameters({ total_height: "abc" }, defaults)).toBeNull();
});

test("saved parameters survive a round trip", () => {
  const saved = { blade_thickness: 0.8, total_height: null, flange_width: null, flange_height: 3 };
  const parsed = parseParameters(toTexts(saved), defaults)!;
  expect(parsed).toEqual({ blade_thickness: 0.8, flange_height: 3 });
  expect(sameOverrides(parsed, { flange_height: 3, blade_thickness: 0.8 })).toBe(true);
  expect(sameOverrides(parsed, { blade_thickness: 0.8 })).toBe(false);
});
