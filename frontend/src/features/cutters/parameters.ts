import type { ParameterDefaults, ParameterOverrides } from "../../api/client";

export type ParameterName = keyof ParameterDefaults;
export type Overrides = Partial<Record<ParameterName, number>>;
/** What the user typed, for the parameters that were touched */
export type ParameterTexts = Partial<Record<ParameterName, string>>;

export const NAMES: ParameterName[] = [
  "blade_thickness",
  "total_height",
  "flange_width",
  "flange_height",
];

/** The changed parameters, or null if something isn't a number. */
export function parseParameters(
  texts: ParameterTexts,
  defaults: ParameterDefaults,
): Overrides | null {
  const overrides: Overrides = {};
  for (const name of NAMES) {
    const text = texts[name];
    if (text === undefined) continue;
    const value = Number(text.trim().replace(",", "."));
    if (!text.trim() || !Number.isFinite(value)) return null;
    // Going back to the default means following it again
    if (value !== defaults[name].default) overrides[name] = value;
  }
  return overrides;
}

export function toTexts(overrides: ParameterOverrides): ParameterTexts {
  const texts: ParameterTexts = {};
  for (const name of NAMES) {
    const value = overrides[name];
    if (value != null) texts[name] = String(value);
  }
  return texts;
}

export const sameOverrides = (a: Overrides, b: Overrides) =>
  NAMES.every((name) => a[name] === b[name]);
